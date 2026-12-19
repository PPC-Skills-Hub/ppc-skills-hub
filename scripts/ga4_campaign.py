#!/usr/bin/env python3
"""
Kampaň pohľadom GA4: čo sa deje po kliku
========================================

ÚČEL
    Google Ads ukáže kliky a konverzie, nie to, kde na webe sa ľudia stratili. Skript spojí kampane s GA4 cez ID
    kampane a porovná ich medzi sebou.
      Prehľad (bez --campaign): každá kampaň s klikmi, koľko z nich GA4 vidí ako relácie, zapojenie, konverzie a miera
      konverzie oproti ostatným kampaniam, s označením, čo je mimo náhody.
      Detail (--campaign "časť názvu"):
        1. profil kampane oproti ostatným kampaniam a zvyšku webu,
        2. lievik po krokoch a krok, v ktorom kampaň stráca viac než ostatné (e-shop),
        3. mobil, počítač, tablet,
        4. vstupné stránky,
        5. noví a vracajúci sa návštevníci,
        6. čo sa z kampane kúpilo (e-shop).
    Porovnanie je s ostatnými kampaňami Google Ads bez brandu (brand konvertuje inak a skreslil by základ), alebo
    s kampaňou z --vs.

    Skript LEN ČÍTA a odporúčania nerobí.

POUŽITIE
    python3 scripts/ga4_campaign.py --client <klient>
    python3 scripts/ga4_campaign.py --client <klient> --campaign reflektory [--vs ziarovky]
    --days N      dĺžka okna (default 30)      --end D   posledný deň (default dnes − 3; GA4 dni do 48 h dopočítava)
    --event X     konverzná udalosť (opakovateľné); default nákup pri e-shope, inak kľúčové udalosti okrem kliknutí
    --top N       riadkov v tabuľkách (default 10)

AKO ČÍTAŤ
    - „Relácie ÷ kliky“ býva 70–100 %. Nízky podiel: odmietnuté cookies, pomalá stránka, presmerovanie, ktoré zahodí
      gclid, alebo stránka bez merania. Keď je nízky len pri jednej kampani, príčina je v jej stránke alebo formáte.
    - Konverzie sú podľa GA4 (posledný nepriamy kanál relácie), preto nesedia s Google Ads. Porovnávaj kampane medzi
      sebou, nie GA4 s Ads; smer rozdielu vysvetľuje ppc-audit, krok 7.
    - „Mimo náhody“: počet konverzií oproti očakávaniu z miery ostatných (Poisson), zapojenie a kroky lievika testom
      dvoch podielov, hranica 5 %. Pod MIN_SESSIONS reláciami a MIN_EXPECTED očakávanými konverziami sa nehodnotí.
    - Drahý tovar (záhradná brána oproti žiarovky) má nižšiu mieru aj bez chyby na webe. Pri porovnaní rôznych kategórií
      čítaj, na ktorom kroku sa líšia, nie samotný rozdiel.
    - Studená kampaň (Demand Gen, Display, video) má mať nižšiu mieru konverzie než Shopping. Porovnávaj ju s kampaňou
      rovnakého typu cez --vs.

OBMEDZENIA
    - Potrebuje `ga4_property` účtu a prepojené Google Ads s GA4. Relácie Google Ads bez ID kampane uvádza zvlášť.
    - Miera po hodinách a dňoch sa neráta: pri našich počtoch konverzií je to šum.
    - Zvyšok webu môže obsahovať botov (veľa relácií, málo zapojených); výstup na to upozorní.
"""
from __future__ import annotations

import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import math
import os
import re
import sys
from collections import defaultdict
from datetime import date, timedelta

os.environ.setdefault("GRPC_VERBOSITY", "ERROR")     # gcloud (token GA4) spustený po pripojení na Ads inak vypisuje hlášky gRPC
NOT_SET = "(not set)"
MIN_SESSIONS = 100             # relácií kampane, od ktorých sa hodnotí zapojenie a lievik
MIN_PAGE_SESSIONS = 30         # … a vstupná stránka
MIN_EXPECTED = 5.0             # očakávaných konverzií, od ktorých sa hodnotí miera konverzie
SIGNIFICANT = 0.05
LOW_MATCH = 0.6                # relácie ÷ kliky, pod ktorými výstup varuje
BOT_ENGAGED = 0.25             # zapojenie zvyšku webu, pod ktorým je podozrenie na botov
CLICK_RE = re.compile(r"click|klik", re.I)
STEPS = [("view_item", "produkt"), ("add_to_cart", "košík"), ("begin_checkout", "pokladňa"), ("purchase", "nákup")]
DEVICES = {"mobile": "mobil", "desktop": "počítač", "tablet": "tablet"}
BASE = ["sessions", "engagedSessions", "userEngagementDuration"]


# ---------- výpočty (bez API, testované v tests/test_ga4_campaign.py) ----------

def blank() -> dict:
    return {"sessions": 0.0, "engaged": 0.0, "time": 0.0, "conv": 0.0, "steps": defaultdict(float)}


def total(rows) -> dict:
    out = blank()
    for r in rows:
        for k in ("sessions", "engaged", "time", "conv"):
            out[k] += r[k]
        for s, v in r["steps"].items():
            out["steps"][s] += v
    return out


def rate(a: float, b: float) -> float | None:
    return a / b if b else None


def two_shares_p(a: float, n: float, b: float, m: float) -> float | None:
    """Obojstranný test dvoch podielov (a z n oproti b z m). None, keď je niektorá strana prázdna alebo bez rozptylu."""
    if n <= 0 or m <= 0:
        return None
    p = (a + b) / (n + m)
    if not 0 < p < 1:
        return None
    z = (a / n - b / m) / math.sqrt(p * (1 - p) * (1 / n + 1 / m))
    return math.erfc(abs(z) / math.sqrt(2))


def judge_conv(row: dict, rest: dict) -> str:
    """Konverzie oproti očakávaniu z miery ostatných: „nižšia“, „vyššia“, „v norme“ alebo „málo dát“."""
    from stat_models import poisson_cdf
    base = rate(rest["conv"], rest["sessions"])
    if not base or row["sessions"] * base < MIN_EXPECTED:
        return "málo dát"
    expected = row["sessions"] * base
    if poisson_cdf(row["conv"], expected) < SIGNIFICANT / 2:
        return "nižšia"
    if 1 - poisson_cdf(row["conv"] - 1, expected) < SIGNIFICANT / 2:
        return "vyššia"
    return "v norme"


def judge_engaged(row: dict, rest: dict, floor: int = MIN_SESSIONS) -> str:
    if row["sessions"] < floor or rest["sessions"] < floor:
        return "málo dát"
    p = two_shares_p(row["engaged"], row["sessions"], rest["engaged"], rest["sessions"])
    if p is None or p >= SIGNIFICANT:
        return "v norme"
    return "nižšie" if row["engaged"] / row["sessions"] < rest["engaged"] / rest["sessions"] else "vyššie"


def verdict(row: dict, rest: dict, floor: int = MIN_SESSIONS) -> str:
    """Jedna veta k riadku: čo je mimo náhody, inak či sa vôbec dalo hodnotiť."""
    eng, cr = judge_engaged(row, rest, floor), judge_conv(row, rest)
    marks = [f"zapojenie {eng}"] if eng in ("nižšie", "vyššie") else []
    marks += [f"miera konverzie {cr}"] if cr in ("nižšia", "vyššia") else []
    if marks:
        return ", ".join(marks)
    if eng == "málo dát":
        return "málo dát"
    return "v norme" if cr == "v norme" else "zapojenie v norme, konverzií málo"


def funnel(row: dict, rest: dict) -> list[dict]:
    """Kroky lievika v reláciách: podiel z predchádzajúceho kroku pri kampani a pri ostatných. Krok, ktorý web
    nemeria (nula v oboch), sa vynechá. Test len pri dosť veľkom predchádzajúcom kroku."""
    present = [("sessions", "relácia")] + [(k, n) for k, n in STEPS if row["steps"].get(k) or rest["steps"].get(k)]
    get = lambda d, k: d["sessions"] if k == "sessions" else d["steps"].get(k, 0.0)                 # noqa: E731
    out = []
    for (a, an), (b, bn) in zip(present, present[1:]):
        x, y, rx, ry = get(row, a), get(row, b), get(rest, a), get(rest, b)
        # zlomok nad 100 % (nákup bez zaznamenaného košíka) nie je podiel, taký krok sa netestuje
        ok = y <= x and ry <= rx
        p = two_shares_p(y, x, ry, rx) if ok and x >= MIN_PAGE_SESSIONS and rx >= MIN_PAGE_SESSIONS else None
        expected = x * ry / rx if rx else 0.0
        out.append({"from": an, "to": bn, "now": rate(y, x), "rest": rate(ry, rx), "count": y, "p": p,
                    "missing": max(0.0, expected - y) if p is not None and p < SIGNIFICANT and expected > y else 0.0})
    return out


def worst_step(steps: list[dict]) -> dict | None:
    """Krok, v ktorom kampaň mimo náhody zaostáva najviac (podľa pomeru podielov)."""
    weak = [s for s in steps if s["missing"] and s["rest"]]
    return min(weak, key=lambda s: s["now"] / s["rest"], default=None)


def pick(names: dict[str, str], text: str) -> tuple[str | None, list[str]]:
    """Kampaň podľa ID, presného názvu alebo časti názvu: (id, kandidáti pri nejednoznačnosti)."""
    if text in names:
        return text, []
    exact = [i for i, n in names.items() if n.lower() == text.lower()]
    found = exact or [i for i, n in names.items() if text.lower() in n.lower()]
    return (found[0], []) if len(found) == 1 else (None, [names[i] for i in found])


def conv_events(events: dict[str, bool], metric: str | None, wanted: list[str]) -> list[str]:
    """Konverzné udalosti: zadané, pri e-shope nákup, inak kľúčové okrem kliknutí (tie kvalitu návštevy nehovoria)."""
    if wanted:
        return wanted
    if metric == "value" or (metric is None and "purchase" in events):
        return ["purchase"]
    return sorted(e for e, key in events.items() if key and e != "purchase" and not CLICK_RE.search(e))


# ---------- čítanie ----------

def load(report, dims: list[str], conv: list[str], equals: dict | None = None) -> dict[tuple, dict]:
    """Riadky GA4 podľa `dims`: relácie, zapojenie a relácie s udalosťami lievika a konverzie.
    Konverzia = relácia, v ktorej udalosť nastala, aby dva nákupy v jednej relácii nerobili mieru nad 100 %.
    Pri viacerých konverzných udalostiach sa relácie po udalostiach nesčítajú (relácia s dvomi by sa rátala dvakrát):
    počet relácií s aspoň jednou z nich vráti samostatný dotaz bez členenia podľa udalosti."""
    out: dict[tuple, dict] = defaultdict(blank)
    for r in report(dims, BASE, equals):
        row, (s, e, t) = out[r[:len(dims)]], r[len(dims):]
        row["sessions"] += float(s)
        row["engaged"] += float(e)
        row["time"] += float(t)
    names = dict.fromkeys([k for k, _ in STEPS] + conv)
    for r in report(dims + ["eventName"], ["sessions"], equals):
        key, event, n = r[:len(dims)], r[len(dims)], float(r[-1])
        if event in names:
            if event in dict(STEPS):
                out[key]["steps"][event] += n
            if event in conv and len(conv) == 1:
                out[key]["conv"] += n
    if len(conv) > 1:
        for r in report(dims, ["sessions"], equals, {"eventName": conv}):
            out[r[:len(dims)]]["conv"] += float(r[-1])
    return out


def reference(by_key: dict[tuple, dict], keep) -> dict[tuple, dict]:
    """Porovnávacie riadky rezu: riadky (ID kampane, rez…) kampaní, ktoré prejdú `keep`, sčítané po reze."""
    groups: dict[tuple, list] = defaultdict(list)
    for k, v in by_key.items():
        if keep(k[0]):
            groups[k[1:]].append(v)
    return {k: total(v) for k, v in groups.items()}


# ---------- výpis ----------

def main() -> int:
    ap = argparse.ArgumentParser(description="Kampaň pohľadom GA4: relácie, lievik, zariadenia, vstupné stránky")
    ap.add_argument("--client", required=True)
    ap.add_argument("--campaign")
    ap.add_argument("--vs", help="porovnať s jednou kampaňou namiesto ostatných")
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--end", type=date.fromisoformat, default=date.today() - timedelta(days=3))
    ap.add_argument("--event", action="append", default=[])
    ap.add_argument("--top", type=int, default=10)
    args = ap.parse_args()
    if not 7 <= args.days <= 180:
        print("--days je 7 až 180.")
        return 1
    import budget_advisor as ba
    from landing_page_priority import ga4_report, is_brand_campaign
    from search_structure import load_accounts
    account = next((a for a in load_accounts() if a["client"] == args.client), None)
    if not account:
        print(f"Klient '{args.client}' nie je v konfigurácii.")
        return 1
    prop = account.get("ga4_property")
    if not prop:
        print("Účet nemá `ga4_property` v operations/daily-check-config.json (doplní ho /pripojenie).")
        return 1
    start, end = args.end - timedelta(days=args.days - 1), args.end
    meta: dict = {}
    report = lambda dims, metrics, equals=None, any_of=None: ga4_report(                          # noqa: E731
        prop, start.isoformat(), end.isoformat(), dims, metrics, equals, meta=meta, any_of=any_of)
    num, pct, cell = ba.sk_num, ba.sk_pct, ba.cell
    share = lambda x, d=1: "—" if x is None else f"{num(x * 100, d)} %"                          # noqa: E731
    secs = lambda r: "—" if not r["sessions"] or not r["time"] else f"{num(r['time'] / r['sessions'])} s"          # noqa: E731

    flags = report(["eventName", "isKeyEvent"], ["eventCount"])
    events = {e: False for e, _, _ in flags} | {e: True for e, key, _ in flags if key == "true"}
    conv = conv_events(events, account.get("metric"), args.event)
    shop = conv == ["purchase"]
    label = "Nákupy" if shop else "Konverzie"

    ga = ba.build_client(str(account.get("login_customer_id") or os.environ.get("GOOGLE_ADS_CUSTOMER_ID", ""))).get_service("GoogleAdsService")
    prefix = account.get("campaign_prefix")
    ads = {str(r.campaign.id): {"name": r.campaign.name, "channel": r.campaign.advertising_channel_type.name,
                                "clicks": r.metrics.clicks, "cost": r.metrics.cost_micros / 1e6}
           for r in ga.search(customer_id=str(account["customer_id"]), query=f"""
               SELECT campaign.id, campaign.name, campaign.advertising_channel_type, metrics.clicks, metrics.cost_micros
               FROM campaign WHERE segments.date BETWEEN '{start}' AND '{end}' AND campaign.experiment_type = 'BASE'
                 AND metrics.clicks > 0""") if not prefix or r.campaign.name.startswith(prefix)}
    by_id = load(report, ["sessionGoogleAdsCampaignId"], conv)
    rows = {i: by_id.get((i,), blank()) for i in ads}
    lost = load(report, ["sessionGoogleAdsCampaignId"], conv, {"sessionSourceMedium": "google / cpc"}).get((NOT_SET,), blank())
    ours = total(rows.values())
    web = total(by_id.values())
    other = {k: web[k] - ours[k] for k in ("sessions", "engaged", "time", "conv")} | {
        "steps": defaultdict(float, {s: v - ours["steps"].get(s, 0.0) for s, v in web["steps"].items()})}

    print(f"# {account['name']} — {'kampaň' if args.campaign else 'kampane'} pohľadom GA4\n")
    print(f"{start.strftime('%-d. %-m.')} – {end.strftime('%-d. %-m. %Y')} · konverzia: {', '.join(f'`{c}`' for c in conv) or 'žiadna'} "
          "(relácie s udalosťou, podľa GA4)\n")
    if not ads:
        print("Žiadna kampaň nemala v tomto období kliky.")
        return 0
    if not ours["sessions"]:
        print("GA4 nemá k týmto kampaniam žiadne relácie: over prepojenie Google Ads s GA4 a automatické značkovanie.")
        return 1
    notes = []
    if not conv:
        notes.append("GA4 nemá kľúčovú udalosť okrem kliknutí; zadaj ju cez `--event`, inak sa hodnotí len zapojenie.")
    if lost["sessions"] >= 0.05 * (ours["sessions"] + lost["sessions"]):
        notes.append(f"{num(lost['sessions'])} relácií Google Ads nemá v GA4 kampaň ({share(lost['sessions'] / (ours['sessions'] + lost['sessions']))}): "
                     "chýbajúci gclid, odmietnuté cookies alebo iný účet Google Ads.")
    if other["sessions"] and other["engaged"] / other["sessions"] < BOT_ENGAGED:
        notes.append(f"Zvyšok webu má zapojených len {share(other['engaged'] / other['sessions'])} relácií, pravdepodobne boti; "
                     "na porovnanie ho nepoužívaj.")
    if meta.get("subjectToThresholding"):
        notes.append("GA4 skryla časť riadkov s málo používateľmi (Google signals), malé čísla môžu chýbať.")

    nonbrand = [i for i in ads if not is_brand_campaign(ads[i]["name"], account.get("brand") or [])]

    def rest_of(cid: str) -> dict:
        return total(rows[i] for i in nonbrand if i != cid)

    if not args.campaign:
        print(f"| Kampaň | Kliky | Relácie ÷ kliky | Zapojené | Čas | {label} | Miera | Oproti ostatným |\n|---|---:|---:|---:|---:|---:|---:|---|")
        for i in sorted(ads, key=lambda i: -ads[i]["clicks"])[:max(args.top, 10)]:
            r, rest, marks = rows[i], rest_of(i), []
            match = rate(r["sessions"], ads[i]["clicks"])
            if match is not None and match < LOW_MATCH and ads[i]["clicks"] >= MIN_SESSIONS:
                marks.append("málo relácií na klik")
            marks.append("brand" if i not in nonbrand else verdict(r, rest))
            print(f"| {cell(ads[i]['name'])} | {num(ads[i]['clicks'])} | {share(match, 0)} | {share(rate(r['engaged'], r['sessions']), 0)} "
                  f"| {secs(r)} | {num(r['conv'])} | {share(rate(r['conv'], r['sessions']), 2)} | {', '.join(marks)} |")
        if shop or conv:
            print(f"| **Zvyšok webu** | — | — | {share(rate(other['engaged'], other['sessions']), 0)} | {secs(other)} | {num(other['conv'])} "
                  f"| {share(rate(other['conv'], other['sessions']), 2)} | — |")
        print("\nPorovnanie je s ostatnými kampaňami bez brandu. Studené kampane (Demand Gen, Display) majú mať mieru nižšiu. "
              "Detail kampane: `--campaign \"časť názvu\"`.")
        for n in notes:
            print(f"- ⚠️ {n}")
        return 0

    names = {i: a["name"] for i, a in ads.items()}
    ids = {}
    for key, value in (("campaign", args.campaign), ("vs", args.vs)):
        if value:
            ids[key], options = pick(names, value)
            if not ids[key]:
                print(f"„{value}“: " + ("sedí viac kampaní: " + "; ".join(options) if options else "žiadna kampaň s klikmi. Na výber: " + "; ".join(sorted(names.values()))))
                return 1
    cid = ids["campaign"]
    base_ids = [ids["vs"]] if args.vs else [i for i in nonbrand if i != cid]
    row, rest = rows[cid], total(rows[i] for i in base_ids)
    base_name = names[ids["vs"]] if args.vs else "Ostatné kampane bez brandu"
    if not rest["sessions"]:
        base_ids, rest, base_name = [], other, "Zvyšok webu"
        why = f"Kampaň „{names[ids['vs']]}“ nemá v GA4 relácie" if args.vs else "Účet nemá inú nebrandovú kampaň s reláciami v GA4"
        notes.append(f"{why}, porovnáva sa so zvyškom webu (iné kanály, iný zámer).")
    # rezy sa porovnávajú s tým istým základom ako súhrn: s vybranými kampaňami, inak so zvyškom webu mimo kampaní Google Ads
    in_base = (lambda i: i in base_ids) if base_ids else (lambda i: i not in ads)

    print(f"**{names[cid]}** oproti: {base_name}\n")
    print("## 1. Profil\n")
    print(f"| | Kampaň | {cell(base_name)} | Zvyšok webu | Hodnotenie |\n|---|---:|---:|---:|---|")
    base_clicks = sum(ads[i]["clicks"] for i in base_ids)
    trio = (row, rest, other)
    print(f"| Kliky | {num(ads[cid]['clicks'])} | {num(base_clicks) if base_ids else '—'} | — | |")
    match = rate(row["sessions"], ads[cid]["clicks"])
    print(f"| Relácie ÷ kliky | {share(match, 0)} | {share(rate(rest['sessions'], base_clicks), 0) if base_ids else '—'} | — "
          f"| {'málo relácií na klik' if match is not None and match < LOW_MATCH else ''} |")
    print("| Relácie | " + " | ".join(num(r["sessions"]) for r in trio) + " | |")
    print("| Zapojené relácie | " + " | ".join(share(rate(r["engaged"], r["sessions"]), 0) for r in trio) + f" | {judge_engaged(row, rest)} |")
    print("| Čas zapojenia na reláciu | " + " | ".join(secs(r) for r in trio) + " | |")
    print(f"| {label} | " + " | ".join(num(r["conv"]) for r in trio) + " | |")
    print("| Miera konverzie | " + " | ".join(share(rate(r["conv"], r["sessions"]), 2) for r in trio) + f" | {judge_conv(row, rest)} |")

    if shop:
        print(f"\n## 2. Lievik (podiel relácií z predchádzajúceho kroku)\n\n| Krok | Relácií | Kampaň | {cell(base_name)} | Hodnotenie |\n|---|---:|---:|---:|---|")
        steps = funnel(row, rest)
        for s in steps:
            note = ("málo dát" if s["p"] is None else "v rámci náhody" if s["p"] >= SIGNIFICANT else
                       f"slabší, chýba asi {num(s['missing'])} relácií" if s["missing"] else "silnejší")
            print(f"| {s['from']} → {s['to']} | {num(s['count'])} | {share(s['now'])} | {share(s['rest'])} | {note} |")
        bad = worst_step(steps)
        if bad:
            where = {"produkt": "vstupná stránka kampane (kategória alebo úvod namiesto produktu)", "košík": "cena, dostupnosť, varianty a obsah stránky produktu",
                     "pokladňa": "košík: doprava, minimálna objednávka", "nákup": "pokladňa: doprava, platba, formulár"}[bad["to"]]
            print(f"\nNajviac oproti porovnaniu stráca na kroku **{bad['from']} → {bad['to']}**. Pozri: {where}.")
        else:
            print("\nŽiadny krok nie je mimo náhody slabší než pri porovnaní.")
        missing = [n for k, n in STEPS if not web["steps"].get(k)]
        if missing:
            print(f"GA4 na tomto webe nemeria krok: {', '.join(missing)}.")

    def split(title: str, dims: list[str], rename=lambda k: k, floor: int = MIN_SESSIONS, pages: bool = False) -> None:
        mine = {k: v for k, v in load(report, dims, conv, {"sessionGoogleAdsCampaignId": cid}).items()}
        theirs = {} if pages else reference(load(report, ["sessionGoogleAdsCampaignId"] + dims, conv), in_base)
        print(f"\n## {title}\n")
        print(f"| | Podiel relácií | Zapojené | {label} | Miera | " + ("Oproti celej kampani |" if pages else f"Miera: {cell(base_name)} | Hodnotenie |"))
        print("|---|---:|---:|---:|---:|---" + ("|" if pages else ":|---|"))
        order = sorted(mine, key=lambda k: -mine[k]["sessions"])
        for k in order[:args.top]:
            r = mine[k]
            # stránka sa porovná so zvyškom tej istej kampane, zariadenie a návštevník s tým istým rezom inde
            ref = total(v for j, v in mine.items() if j != k) if pages else theirs.get(k, blank())
            middle = "" if pages else f"{share(rate(ref['conv'], ref['sessions']), 2)} | "
            print(f"| {cell(rename(k[0]))} | {share(rate(r['sessions'], row['sessions']), 0)} | {share(rate(r['engaged'], r['sessions']), 0)} "
                  f"| {num(r['conv'])} | {share(rate(r['conv'], r['sessions']), 2)} | {middle}{verdict(r, ref, floor)} |")
        if order[args.top:]:
            left = total(mine[k] for k in order[args.top:])
            print(f"| Ostatné ({len(order) - args.top}) | {share(rate(left['sessions'], row['sessions']), 0)} | {share(rate(left['engaged'], left['sessions']), 0)} "
                  f"| {num(left['conv'])} | {share(rate(left['conv'], left['sessions']), 2)} | " + ("|" if pages else "| |"))

    split("3. Zariadenia", ["deviceCategory"], lambda k: DEVICES.get(k, k))
    split("4. Vstupné stránky", ["landingPage"], lambda k: "/ (úvodná stránka)" if k == "/" else k if k and k != NOT_SET else "(nezistená)", MIN_PAGE_SESSIONS, pages=True)
    split("5. Noví a vracajúci sa", ["newVsReturning"], lambda k: {"new": "noví", "returning": "vracajúci sa"}.get(k, "nezistené"))

    if shop:
        print("\n## 6. Čo sa z kampane kúpilo\n")
        items = [r for r in report(["itemName"], ["itemsPurchased", "itemRevenue"], {"sessionGoogleAdsCampaignId": cid}) if float(r[1]) > 0]
        if items:
            revenue = sum(float(r[2]) for r in items)
            print(f"| Produkt | Kusov | Tržby {meta.get('currencyCode', '')} | Podiel |\n|---|---:|---:|---:|")
            for name, n, v in sorted(items, key=lambda r: -float(r[2]))[:args.top]:
                print(f"| {cell(name)} | {num(float(n))} | {num(float(v), 2)} | {share(rate(float(v), revenue), 0)} |")
            if len(items) > args.top:
                print(f"\nSpolu {len(items)} produktov.")
        else:
            print("V tomto období GA4 k tejto kampani nemá kúpené položky.")
    if notes:
        print("\n## Na čo si dať pozor\n")
        for n in notes:
            print(f"- {n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
