#!/usr/bin/env python3
"""
Termíny rozbehnutých vecí: čo treba skontrolovať, vyhodnotiť alebo vykonať k dátumu
====================================================================================

ÚČEL
    Jedno miesto pre všetko, čo má termín a inak by ostalo len v logu klienta: vyhodnotenie zmeny po 14 a 30 dňoch,
    plánovaná zmena rozpočtu od 1. v mesiaci, overenie pilotu, koniec dočasného nástroja. Zoznam je verzovaný
    (`operations/terminy.csv`), takže ho vidí aj kolega. Skript ukáže, čo je po termíne, dnes a v najbližších dňoch.

    A/B testy Shoppingu (`operations/shopping-ab-test/<klient>/*.json`) dopĺňa sám, netreba ich zapisovať:
      - test bez dátumu začiatku (návrh uložený, `start` chýba) → „zapísať začiatok“ 2 dni po vytvorení návrhu,
      - test so začiatkom → „vyhodnotiť“ deň po konci plánovaného okna.

    Výpis je súčasťou dennej kontroly (sekcia „Termíny“ v latest.md, notifikácia pri termíne dnes alebo po termíne)
    a weekly checku. Skript nič nemení v účtoch; zapisuje len do `operations/terminy.csv` (príkazy add a done).

    TERMÍN PO LEHOTE A HISTÓRIA ZMIEN: pri termínoch po lehote, ktoré žiadajú zmenu v účte, skript pozrie
    `change_event` účtu klienta (účet z daily-check-config.json, jeden dotaz na klienta) od dátumu v stĺpci `zdroj`,
    inak od termínu mínus 14 dní, najviac 30 dní dozadu. Zmenu v účte žiada termín so zápisovým príkazom v stĺpci
    `ako` (--apply, ads_write, skript v scripts/archive/, upload fronty), alebo keď prvé sloveso v texte je zmena
    (znížiť, pozastaviť, zapnúť, nastaviť…) a nie vyhodnotenie (vyhodnotiť, kontrola, overiť…). Vyhodnotenie po
    zmene sa zmenou v účte nevybaví, preto ho história nehlási. Pod termín dopíše riadok „↳ …“:
      - „možno vybavené v účte“: termín sa týka konkrétnych kampaní (ID alebo celý názov kampane v texte, alebo ID
        v skripte zo stĺpca `ako`) a na nich je zmena od človeka (rozhranie, Editor, aplikácia, API, Ads skript),
      - „ručné zmeny v účte, over…“: kampane sa z termínu určiť nedajú a v účte sú ručné zmeny (rozhranie, Editor,
        aplikácia, hromadné nahranie); zápisy cez API sú v operations/api-zapisy/ a tu sa nehlásia.
    Riadok je upozornenie na overenie, termín sa sám neuzatvára. Bez prístupu k API (kolega) alebo s `--no-account`
    sa história nekontroluje a výpis to povie jednou vetou. Automatiku Googlu (odporúčania použité automaticky,
    automatické pravidlá, interné nástroje) nepočíta.

POUŽITIE
    python3 scripts/terminy.py                         # po termíne, dnes a najbližších 7 dní, všetci klienti
    python3 scripts/terminy.py --client svetloshop --days 30
    python3 scripts/terminy.py --all                   # aj vybavené a zrušené
    python3 scripts/terminy.py add --date 2026-11-01 --client klimaservis --what "Meranie QS po 14 dňoch" \\
        --how "python3 scripts/quality_score.py --client klimaservis --measure 2026-10-18" --source "clients/klimaservis/log.md 2026-10-19"
    python3 scripts/terminy.py done --id klimaservis-2026-11-01-meranie-qs --note "QS 1 → 3"

    Kedy zapisovať (CLAUDE.md): vždy, keď sa v logu klienta objaví niečo s dátumom do budúcnosti (vyhodnotiť,
    zmeniť od, overiť po). Po vybavení `done` s poznámkou; výsledok patrí do logu klienta.

STĹPCE operations/terminy.csv (oddeľovač ;)
    id;datum;klient;co;ako;zdroj;stav;vybavene
    stav = otvorené | hotové | zrušené; vybavene = dátum a krátka poznámka.
"""

from __future__ import annotations
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import csv
import json
import re
import sys
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TERMS_PATH = ROOT / "operations" / "terminy.csv"
AB_DIR = ROOT / "operations" / "shopping-ab-test"
COLS = ["id", "datum", "klient", "co", "ako", "zdroj", "stav", "vybavene"]
OPEN = "otvorené"
AB_START_GRACE = 2        # dni po uložení návrhu, keď už má byť začiatok testu zapísaný


def slug(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:40]


def read_terms(path: Path = TERMS_PATH) -> list[dict]:
    if not path.exists():
        return []
    with open(path, encoding="utf-8-sig", newline="") as f:
        return [dict(r) for r in csv.DictReader(f, delimiter=";")]


def write_terms(rows: list[dict], path: Path = TERMS_PATH) -> None:
    rows = sorted(rows, key=lambda r: (r["datum"], r["klient"], r["id"]))
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS, delimiter=";", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    tmp.replace(path)


def ab_test_terms(ab_dir: Path = AB_DIR) -> list[dict]:
    """Termíny z návrhov A/B testov: chýbajúci začiatok alebo vyhodnotenie po konci okna."""
    out = []
    for p in sorted(ab_dir.glob("*/*.json")):
        try:
            t = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(t, dict) or "test" not in t or t.get("evaluated"):
            continue
        client, test = t.get("client") or p.parent.name, t["test"]
        rel = str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p)
        if not t.get("start"):
            created = date.fromisoformat(t.get("created") or date.today().isoformat())
            out.append({"id": f"ab-{client}-{test}-start", "datum": (created + timedelta(days=AB_START_GRACE)).isoformat(),
                        "klient": client, "co": f"A/B test `{test}` nemá zapísaný začiatok: over v Ads, odkedy sa "
                        f"zobrazujú nové titulky, a zapíš ho", "ako": f"python3 scripts/shopping_ab_test.py start "
                        f"--client {client} --test {test} --date <prvý deň>", "zdroj": rel, "stav": OPEN, "vybavene": ""})
        else:
            end = date.fromisoformat(t["start"]) + timedelta(days=int(t.get("length") or 28) - 1)
            out.append({"id": f"ab-{client}-{test}-evaluate", "datum": (end + timedelta(days=1)).isoformat(),
                        "klient": client, "co": f"A/B test `{test}`: koniec okna {end.strftime('%-d. %-m.')}, vyhodnotiť "
                        f"(pri oneskorených konverziách radšej o pár dní neskôr)", "ako": f"/shopping-ab-test {client} "
                        f"(python3 scripts/shopping_ab_test.py evaluate --client {client} --test {test})",
                        "zdroj": rel, "stav": OPEN, "vybavene": ""})
    return out


def due(rows: list[dict], today: date, days: int, client: str | None = None) -> dict[str, list[dict]]:
    """Otvorené termíny rozdelené na po termíne, dnes a najbližších `days` dní (bez dátumu nič neprepadne)."""
    out = {"po_termine": [], "dnes": [], "coskoro": []}
    for r in rows:
        if r.get("stav", OPEN) != OPEN or (client and r["klient"] not in (client, "všetci")):
            continue
        try:
            d = date.fromisoformat(r["datum"])
        except ValueError:
            continue
        if d < today:
            out["po_termine"].append(r)
        elif d == today:
            out["dnes"].append(r)
        elif d <= today + timedelta(days=days):
            out["coskoro"].append(r)
    for k in out:
        out[k].sort(key=lambda r: (r["datum"], r["klient"]))
    return out


def all_terms(client: str | None = None) -> list[dict]:
    rows = read_terms() + ab_test_terms()
    return [r for r in rows if not client or r["klient"] in (client, "všetci")]


# --- Termín po lehote: nie je už vybavený v účte? --------------------------------------------------------------------
# Zmena urobená ručne v rozhraní nie je v zázname zápisov cez API a termín ostane otvorený; preto sa pozerá change_event.
CONFIG_PATH = ROOT / "operations" / "daily-check-config.json"
LOOKBACK_DAYS = 14        # bez dátumu v stĺpci zdroj: zmeny od termínu mínus toľko dní
CHANGE_EVENT_DAYS = 29    # change_event siaha 30 dní dozadu
# Zmeny, ktoré urobil človek (aj cez náš skript); automatiku Googlu a pravidlá nepočítame.
HUMAN_VIA = {"GOOGLE_ADS_WEB_CLIENT": "rozhranie", "GOOGLE_ADS_EDITOR": "Editor", "GOOGLE_ADS_MOBILE_APP": "aplikácia",
             "GOOGLE_ADS_BULK_UPLOAD": "hromadné nahranie", "GOOGLE_ADS_RECOMMENDATIONS": "odporúčanie",
             "GOOGLE_ADS_SCRIPTS": "Ads skript", "GOOGLE_ADS_API": "API"}
MANUAL_VIA = {"GOOGLE_ADS_WEB_CLIENT", "GOOGLE_ADS_EDITOR", "GOOGLE_ADS_MOBILE_APP", "GOOGLE_ADS_BULK_UPLOAD"}
WHAT_SK = {("CAMPAIGN_BUDGET", "amount_micros"): "rozpočet", ("CAMPAIGN", "status"): "stav kampane"}
RESOURCE_SK = {"CAMPAIGN": "kampaň", "CAMPAIGN_BUDGET": "rozpočet", "AD_GROUP": "skupina", "AD_GROUP_AD": "reklama",
               "AD_GROUP_CRITERION": "slová a cielenie skupiny", "CAMPAIGN_CRITERION": "cielenie kampane",
               "ASSET_GROUP": "skupina podkladov", "ASSET_GROUP_ASSET": "podklady", "AD_GROUP_BID_MODIFIER": "úpravy ponúk",
               "CAMPAIGN_ASSET": "podklady kampane", "ASSET": "podklady", "FEED_ITEM": "rozšírenia"}
ID_RE = re.compile(r"(?<!\d)\d{9,12}(?!\d)")
SCRIPT_RE = re.compile(r"scripts/[\w/.-]+\.py")
# Termín, ktorý žiada zmenu v účte (nie vyhodnotenie): zápisový príkaz v stĺpci ako, alebo prvé sloveso v texte.
WRITE_HOW_RE = re.compile(r"--apply|ads_write|scripts/archive/|pending_changes\.py upload")
ACTION_RE = re.compile(r"\b(zníž(?:iť|enie)|zvýš(?:iť|enie)|pozastav(?:iť|enie)|zapn(?:úť|utie)|vypn(?:úť|utie)|"
                       r"spust(?:iť|enie)|nastav(?:iť|enie)|prepn(?:úť|utie)|zmeniť|zapísať|nahrať|premenovať|"
                       r"odstrániť|vymeniť|zníži|zvýši|pozastaví|zapne|nastaví|zmení|vymení)\b", re.IGNORECASE)
EVAL_RE = re.compile(r"\b(vyhodnoti(?:ť|enie)|kontrol(?:a|ovať)|skontrolovať|overiť|retrospektíva|porovnať|"
                     r"vyžiadať|zistiť|ujasniť|posúdiť|po \d+ dňoch|po dozretí)\b", re.IGNORECASE)


def is_action(row: dict) -> bool:
    """Termín na zmenu v účte. Vyhodnotenie po zmene sa ňou nevybaví, tam by história zmien bola len šum."""
    if WRITE_HOW_RE.search(row.get("ako", "")):
        return True
    act, ev = ACTION_RE.search(row.get("co", "")), EVAL_RE.search(row.get("co", ""))
    return bool(act) and (not ev or act.start() < ev.start())


def window_start(row: dict, today: date) -> date:
    """Odkedy hľadať zmeny: dátum v stĺpci zdroj (spravidla deň návrhu či schválenia), inak termín mínus
    LOOKBACK_DAYS; nikdy pred hranicou change_event."""
    m = re.search(r"\d{4}-\d{2}-\d{2}", row.get("zdroj", ""))
    try:
        start = date.fromisoformat(m.group(0)) if m else date.fromisoformat(row["datum"]) - timedelta(days=LOOKBACK_DAYS)
    except ValueError:
        start = today - timedelta(days=LOOKBACK_DAYS)
    return max(start, today - timedelta(days=CHANGE_EVENT_DAYS))


def term_campaigns(row: dict, names: dict[str, str], root: Path = ROOT) -> set[str]:
    """ID kampaní, ktorých sa termín týka: čísla v texte, celé názvy kampaní účtu v texte a ID v skripte,
    ktorý termín spúšťa (stĺpec ako). Len ID, ktoré účet má, aby sa nechytili ID rozpočtov či skupín."""
    text = f"{row.get('co', '')} {row.get('ako', '')}"
    found = set(ID_RE.findall(text))
    for rel in SCRIPT_RE.findall(row.get("ako", "")):
        try:
            found |= set(ID_RE.findall((root / rel).read_text(encoding="utf-8")))
        except OSError:
            continue
    low = text.lower()
    found |= {cid for cid, name in names.items() if len(name) >= 8 and name.lower() in low}
    return {cid for cid in found if cid in names}


def change_hint(row: dict, events: list[dict], names: dict[str, str], today: date, root: Path = ROOT) -> str:
    """Riadok pod termínom po lehote, keď história zmien naznačuje, že je vybavený; inak prázdny reťazec.
    `events`: {when (datetime), via (client_type), who, resource, fields (list), campaign (ID)} z change_event."""
    since = window_start(row, today)
    recent = [e for e in events if e["when"].date() >= since and e["via"] in HUMAN_VIA]
    targets = term_campaigns(row, names, root)
    if targets:
        hits = [e for e in recent if e["campaign"] in targets]
        lead = "možno vybavené v účte"
    else:
        hits = [e for e in recent if e["via"] in MANUAL_VIA]
        lead = "ručné zmeny v účte, over, či nesúvisia s termínom"
    if not hits:
        return ""
    what: dict[str, int] = {}
    for e in hits:
        fields = e["fields"] or [""]
        label = next((WHAT_SK[(e["resource"], f)] for f in fields if (e["resource"], f) in WHAT_SK),
                     RESOURCE_SK.get(e["resource"], e["resource"].lower()))
        what[label] = what.get(label, 0) + 1
    last = max(hits, key=lambda e: e["when"])
    camps = sorted({names.get(e["campaign"], e["campaign"]) for e in hits if e["campaign"]})
    camp_txt = ", ".join(camps[:3]) + (f" a ďalšie {len(camps) - 3}" if len(camps) > 3 else "")
    vias = ", ".join(sorted({HUMAN_VIA[e["via"]] for e in hits}))
    who = ", ".join(sorted({e["who"].split("@")[0] for e in hits if e["who"]})) or "neznámy autor"
    parts = ", ".join(f"{k} ×{v}" if v > 1 else k for k, v in sorted(what.items(), key=lambda kv: -kv[1]))
    return (f"↳ {lead}: od {since.strftime('%-d. %-m.')} {parts} ({vias}, {who}; posledná "
            f"{last['when'].strftime('%-d. %-m. %H:%M')})" + (f" · {camp_txt}" if camp_txt else "")
            + f" → ak je hotové: `python3 scripts/terminy.py done --id {row['id']} --note \"…\"`")


def fetch_account(account: dict, since: date, today: date) -> tuple[list[dict], dict[str, str]]:
    """change_event od `since` a názvy kampaní účtu (pri zdieľanom účte len kampane s campaign_prefix)."""
    import os
    from google.ads.googleads.client import GoogleAdsClient
    client = GoogleAdsClient.load_from_dict({
        "client_id": os.environ["GOOGLE_ADS_CLIENT_ID"], "client_secret": os.environ["GOOGLE_ADS_CLIENT_SECRET"],
        "refresh_token": os.environ["GOOGLE_ADS_REFRESH_TOKEN"],
        "login_customer_id": account.get("login_customer_id") or account["customer_id"], "use_proto_plus": True})
    svc, cid, prefix = client.get_service("GoogleAdsService"), account["customer_id"], account.get("campaign_prefix")
    names = {str(r.campaign.id): r.campaign.name for r in svc.search(customer_id=cid, query=
             "SELECT campaign.id, campaign.name FROM campaign WHERE campaign.status != 'REMOVED'")
             if not prefix or r.campaign.name.startswith(prefix)}
    q = ("SELECT change_event.change_date_time, change_event.user_email, change_event.client_type, "
         "change_event.change_resource_type, change_event.changed_fields, change_event.campaign FROM change_event "
         f"WHERE change_event.change_date_time >= '{since.isoformat()}' "
         f"AND change_event.change_date_time <= '{(today + timedelta(days=1)).isoformat()}' LIMIT 10000")
    events = []
    for r in svc.search(customer_id=cid, query=q):
        e = r.change_event
        camp = e.campaign.rsplit("/", 1)[-1] if e.campaign else ""
        if prefix and camp not in names:
            continue
        events.append({"when": datetime.fromisoformat(e.change_date_time[:19]), "via": e.client_type.name,
                       "who": e.user_email, "resource": e.change_resource_type.name,
                       "fields": list(e.changed_fields.paths), "campaign": camp})
    return events, names


def account_hints(late: list[dict], today: date, fetch=fetch_account) -> tuple[dict[str, str], list[str]]:
    """Pre termíny po lehote: {id termínu: riadok} a poznámky o tom, čo sa skontrolovať nedalo. Jeden dotaz na
    účet; účet sa berie z daily-check-config.json. Chyba ani chýbajúci prístup výpis nezastavia."""
    try:
        accounts = {a["client"]: a for a in json.loads(CONFIG_PATH.read_text(encoding="utf-8"))["accounts"]}
    except (OSError, ValueError, KeyError):
        return {}, ["História zmien v účtoch sa nekontrolovala: chýba operations/daily-check-config.json."]
    by_client: dict[str, list[dict]] = {}
    for r in late:
        if r["klient"] in accounts and is_action(r):
            by_client.setdefault(r["klient"], []).append(r)
    hints, notes = {}, []
    for client, rows in sorted(by_client.items()):
        try:
            events, names = fetch(accounts[client], min(window_start(r, today) for r in rows), today)
        except KeyError as exc:       # chýba premenná prostredia (kolega bez prístupu k API)
            return hints, [f"História zmien v účtoch sa nekontrolovala: chýba {exc} v prostredí."]
        except Exception as exc:      # noqa: BLE001 — výpis termínov musí dobehnúť
            notes.append(f"{client}: históriu zmien sa nepodarilo načítať ({type(exc).__name__}).")
            continue
        for r in rows:
            line = change_hint(r, events, names, today)
            if line:
                hints[r["id"]] = line
    return hints, notes


def render(groups: dict[str, list[dict]], today: date, heading: str = "## Termíny",
           hints: dict[str, str] | None = None, notes: list[str] | None = None) -> str:
    """Markdown sekcia; prázdny reťazec, keď nič nie je po termíne, dnes ani čoskoro. `hints` = riadky z histórie
    zmien pod termínmi po lehote (account_hints)."""
    hints = hints or {}
    if not any(groups.values()):
        return ""
    lines = [heading, ""]
    labels = {"po_termine": "⛔ Po termíne", "dnes": "📌 Dnes", "coskoro": "Najbližšie dni"}
    for key, label in labels.items():
        if not groups[key]:
            continue
        lines.append(f"**{label}**\n")
        for r in groups[key]:
            d = date.fromisoformat(r["datum"])
            late = f" (o {(today - d).days} d)" if key == "po_termine" else ""
            how = f" · `{r['ako']}`" if r.get("ako") and not r["ako"].startswith("/") else (f" · {r['ako']}" if r.get("ako") else "")
            lines.append(f"- {d.strftime('%-d. %-m.')}{late} · **{r['klient']}**: {r['co']}{how}")
            if r["id"] in hints:
                lines.append(f"  - {hints[r['id']]}")
        lines.append("")
    if notes:
        lines += [f"_{n}_" for n in notes] + [""]
    return "\n".join(lines)


def daily_section(today: date, client: str | None = None, days: int = 3,
                  check_account: bool = True) -> tuple[str, int]:
    """Pre dennú kontrolu: (markdown, počet termínov dnes a po termíne). Chyba v zozname dennú kontrolu nezastaví."""
    groups = due(all_terms(client), today, days, client)
    hints, notes = account_hints(groups["po_termine"], today) if check_account and groups["po_termine"] else ({}, [])
    return render(groups, today, hints=hints, notes=notes), len(groups["po_termine"]) + len(groups["dnes"])


def cmd_list(args) -> int:
    today = date.fromisoformat(args.today) if args.today else date.today()
    rows = all_terms(args.client)
    if args.all:
        print("| Dátum | Klient | Čo | Stav | Vybavené |\n|---|---|---|---|---|")
        for r in sorted(rows, key=lambda r: r["datum"]):
            print(f"| {r['datum']} | {r['klient']} | {r['co']} | {r.get('stav', OPEN)} | {r.get('vybavene', '')} |")
        return 0
    groups = due(rows, today, args.days, args.client)
    hints, notes = (account_hints(groups["po_termine"], today) if groups["po_termine"] and not args.no_account
                    else ({}, []))
    text = render(groups, today, f"# Termíny — {today.strftime('%-d. %-m. %Y')}", hints, notes)
    print(text or f"Nič po termíne, dnes ani v najbližších {args.days} dňoch.")
    later = [r for r in rows if r.get("stav", OPEN) == OPEN and r["datum"] > (today + timedelta(days=args.days)).isoformat()]
    if later:
        print(f"\nĎalej otvorených: {len(later)} (najbližší {min(r['datum'] for r in later)}; `--days 60` ich ukáže).")
    return 0


def upsert_review(client: str, key: str, day: date, what: str, how: str, source: str, today: date,
                  path: Path | None = None) -> dict:
    """Kontrola po nahratej zmene; `key` = kampaň alebo zoznam, ktorého sa týka. Keď pre ten istý kľúč už čaká
    kontrola, ktorá ešte neprišla na rad, doplní sa do nej a platí neskorší dátum (čaká sa od poslednej zmeny).
    Termín po termíne sa nemení, aby sa neodkladal donekonečna. Vracia riadok a či vznikol nový."""
    path = path or TERMS_PATH
    rows = read_terms(path)
    prefix = f"zmena-{client}-{slug(key)}-"
    for r in rows:
        if r["id"].startswith(prefix) and r["stav"] == OPEN and r["datum"] > today.isoformat():
            if what not in r["co"]:
                r["co"] = f"{r['co']}; potom {today.strftime('%-d. %-m.')} {what}"[:700]
            r["datum"], r["ako"] = max(r["datum"], day.isoformat()), how
            write_terms(rows, path)
            return {"datum": r["datum"], "co": r["co"], "novy": False}
    rid, n = prefix + today.isoformat(), 2
    while any(r["id"] == rid for r in rows):
        rid, n = f"{prefix}{today.isoformat()}-{n}", n + 1
    row = {"id": rid, "datum": day.isoformat(), "klient": client, "co": f"Kontrola po zmene {today.strftime('%-d. %-m.')}: {what}"[:700],
           "ako": how, "zdroj": source, "stav": OPEN, "vybavene": ""}
    write_terms(rows + [row], path)
    return {"datum": row["datum"], "co": row["co"], "novy": True}


def cmd_add(args) -> int:
    rows = read_terms()
    date.fromisoformat(args.date)
    rid = args.id or f"{args.client}-{args.date}-{slug(args.what)}"
    if any(r["id"] == rid for r in rows):
        print(f"Termín {rid} už existuje.")
        return 1
    rows.append({"id": rid, "datum": args.date, "klient": args.client, "co": args.what, "ako": args.how or "",
                 "zdroj": args.source or "", "stav": OPEN, "vybavene": ""})
    write_terms(rows)
    print(f"Pridané: {rid}")
    return 0


def cmd_done(args) -> int:
    rows = read_terms()
    for r in rows:
        if r["id"] == args.id:
            r["stav"] = "zrušené" if args.cancel else "hotové"
            r["vybavene"] = f"{date.today().isoformat()} {args.note or ''}".strip()
            write_terms(rows)
            print(f"{r['stav'].capitalize()}: {args.id}")
            return 0
    print(f"Termín {args.id} v {TERMS_PATH.relative_to(ROOT)} nie je (A/B testy sa uzatvárajú v ich návrhu).")
    return 1


def main() -> int:
    ap = argparse.ArgumentParser(description="Termíny rozbehnutých vecí (operations/terminy.csv + A/B testy)")
    ap.add_argument("--client")
    ap.add_argument("--days", type=int, default=7, help="koľko dní dopredu ukázať (default 7)")
    ap.add_argument("--all", action="store_true", help="všetky termíny vrátane vybavených")
    ap.add_argument("--no-account", action="store_true",
                    help="bez kontroly histórie zmien v účtoch pri termínoch po lehote (bez API)")
    ap.add_argument("--today", help=argparse.SUPPRESS)
    sub = ap.add_subparsers(dest="cmd")
    a = sub.add_parser("add", help="pridať termín")
    a.add_argument("--date", required=True)
    a.add_argument("--client", required=True)
    a.add_argument("--what", required=True)
    a.add_argument("--how")
    a.add_argument("--source")
    a.add_argument("--id")
    d = sub.add_parser("done", help="označiť termín ako vybavený")
    d.add_argument("--id", required=True)
    d.add_argument("--note")
    d.add_argument("--cancel", action="store_true", help="zrušený namiesto vybavený")
    args = ap.parse_args()
    if args.cmd == "add":
        return cmd_add(args)
    if args.cmd == "done":
        return cmd_done(args)
    return cmd_list(args)


if __name__ == "__main__":
    sys.exit(main())
