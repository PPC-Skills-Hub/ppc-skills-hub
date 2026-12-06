#!/usr/bin/env python3
"""
Vyhodnotenie kvality dopytov (lead review)
==========================================

ÚČEL
    Spojí evidenciu dopytov klienta (export zdieľanej tabuľky alebo CRM do CSV) s nákladmi kampaní
    v Google Ads. Pre každú kampaň ukáže, koľko dopytov priniesla, koľko z nich bolo kvalifikovaných,
    koľko skončilo zákazkou a čo stál dopyt, kvalifikovaný dopyt a zákazka.

    Je to ručný most pre klientov bez importu offline konverzií: Google Ads vidí odoslaný formulár,
    nie to, čo z neho bolo. Postup, pravidlá čítania a šablóna tabuľky sú v
    `operations/playbooks/lead-review-skill.md`.

    Skript len číta. Do účtu ani do tabuľky nič nezapisuje.

VSTUP (CSV)
    Jeden riadok = jeden dopyt. Hlavička sa hľadá podľa začiatku názvu, bez ohľadu na diakritiku
    a veľkosť písmen. Oddeľovač čiarka, bodkočiarka alebo tabulátor.

        Dátum dopytu      povinný; 2026-10-03 alebo 3.10.2026
        Kanál             formulár / telefón / e-mail / formulár Google / iné (len informatívne)
        Zdroj             napr. „google / cpc", „facebook", „organic", „odporúčanie"
        Kampaň            hodnota utm_campaign (názov kampane) alebo utm_id (ID kampane)
        ID kampane        nepovinné; hodnota utm_id. Má prednosť pred názvom, prežije premenovanie kampane
        Kľúčové slovo     hodnota utm_term (nepovinné)
        GCLID             nepovinné; vyplnený znamená dopyt z Google Ads
        Kvalita           kvalifikovaný / nekvalifikovaný / spam / duplicita / prázdne = neposúdené
        Stav              nový / v riešení / ponuka / zákazka / stratený
        Hodnota zákazky   číslo v mene účtu, vypĺňa sa pri stave „zákazka"
        Reakcia (min)     nepovinné; minúty od dopytu po prvý kontakt

    Dopyt sa priradí ku Google Ads, ak sa Kampaň zhoduje s kampaňou v účte (názov alebo ID),
    ak má GCLID, alebo ak Zdroj obsahuje „google" a zároveň „cpc", „ads" alebo „ppc".
    Duplicity sa nerátajú vôbec. Spam sa ráta medzi dopyty (zaplatili sme zaň), nie medzi kvalifikované.
    Zákazka sa ráta ako kvalifikovaný dopyt aj bez vyplnenej kvality.

POUŽITIE
    python3 scripts/lead_review.py --customer-id 1234567890 --leads /cesta/dopyty.csv
    python3 scripts/lead_review.py --customer-id 1234567890 --leads dopyty.csv --from 2026-07-01 --to 2026-09-30
    python3 scripts/lead_review.py --customer-id 1234567890 --login-customer-id 1234567890 --leads dopyty.csv

    --customer-id        ID účtu bez pomlčiek (povinné)
    --login-customer-id  MCC, cez ktoré sa k účtu pristupuje (default: GOOGLE_ADS_CUSTOMER_ID = hlavné MCC)
    --leads              cesta k CSV s dopytmi (povinné)
    --from, --to         obdobie podľa dátumu dopytu (default: celý minulý kalendárny mesiac)
    --campaign-contains  filter na podreťazec v názve kampane (zdieľané účty). Platí pre náklady aj dopyty:
                         dopyt z inej kampane účtu sa vynechá, dopyt z Google Ads bez určenej kampane
                         sa vypíše, ale do cien nevstupuje
    --json               ulož kompletný výstup aj ako JSON

NASTAVENIE
    Prihlasovacie údaje sa berú z premenných prostredia (viď CLAUDE.md):
    GOOGLE_ADS_CLIENT_ID, GOOGLE_ADS_CLIENT_SECRET,
    GOOGLE_ADS_REFRESH_TOKEN, GOOGLE_ADS_CUSTOMER_ID.
"""

import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)
import argparse
import csv
import datetime as dt
import json
import os
import re
import statistics
import sys
import unicodedata
from collections import defaultdict
from urllib.parse import unquote_plus

from google.ads.googleads.client import GoogleAdsClient

# Pod týmto počtom sú podiely len orientačné (pracovný prah, nie číslo Googlu).
MIN_LEADS_FOR_RATES = 10
# Nad týmto podielom neposúdených dopytov sa závery o kvalite neoplatí robiť.
MAX_UNRATED_SHARE = 0.20

# Nesúlad „konverzie v Ads vs. dopyty v evidencii“ sa hlási od tohto násobku a rozdielu (pracovné prahy).
MISMATCH_RATIO = 2
MISMATCH_MIN_DIFF = 3

ADS_UNKNOWN = "Google Ads, kampaň neurčená"
NON_ADS = "Mimo Google Ads"

# Začiatok normalizovanej hlavičky -> interný názov stĺpca.
COLUMNS = [
    ("datum", "date"), ("kanal", "channel"), ("zdroj", "source"), ("kampan", "campaign"),
    ("id kampan", "campaign_id"), ("utm_id", "campaign_id"),
    ("klucove", "keyword"), ("gclid", "gclid"), ("kvalita", "quality"), ("stav", "status"),
    ("hodnota", "value"), ("reakcia", "response"),
]


def norm(text: str) -> str:
    """Malé písmená, bez diakritiky, zjednotené medzery."""
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", text).strip().lower()


def norm_campaign(text: str) -> str:
    """Hodnota utm_campaign býva URL-enkódovaná, preto ju najprv dekóduj."""
    return norm(unquote_plus(text or ""))


def parse_date(text: str):
    text = (text or "").strip().replace(" ", "")
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%d.%m.%y"):
        try:
            return dt.datetime.strptime(text[:10] if fmt == "%Y-%m-%d" else text, fmt).date()
        except ValueError:
            continue
    return None


def parse_number(text: str):
    text = re.sub(r"[^\d,.\-]", "", (text or "").replace("\xa0", ""))
    if not text:
        return None
    if re.fullmatch(r"-?\d{1,3}([.,]\d{3})+", text):
        text = re.sub(r"[.,]", "", text)
    elif "," in text and "." in text:
        # Posledný oddeľovač je desatinný, druhý oddeľuje tisíce.
        dec = "," if text.rfind(",") > text.rfind(".") else "."
        text = text.replace("." if dec == "," else ",", "").replace(dec, ".")
    else:
        text = text.replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return None


def classify_quality(text: str) -> str:
    t = norm(text)
    if t.startswith("kvalif"):
        return "qualified"
    if t.startswith("nekvalif"):
        return "unqualified"
    if t.startswith("spam"):
        return "spam"
    if t.startswith("dupl"):
        return "duplicate"
    return "unrated"


def classify_status(text: str) -> str:
    t = norm(text)
    if t.startswith(("zakaz", "vyhr", "uzavret")):
        return "won"
    if t.startswith("strat"):
        return "lost"
    return "open"


def read_leads(path: str):
    """Vráti (zoznam dopytov, zoznam chýbajúcich stĺpcov, počet riadkov bez platného dátumu)."""
    with open(path, encoding="utf-8-sig", newline="") as fh:
        sample = fh.read(4096)
        fh.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        rows = list(csv.reader(fh, dialect))
    if not rows:
        return [], ["datum"], 0
    header = [norm(h) for h in rows[0]]
    index = {}
    for prefix, name in COLUMNS:
        for i, h in enumerate(header):
            if h.startswith(prefix) and name not in index:
                index[name] = i
    missing = [p for p, n in COLUMNS if n in ("date",) and n not in index]
    if not any(n in index for n in ("campaign", "gclid", "source")):
        missing.append("kampan / gclid / zdroj (aspoň jeden)")

    def cell(row, name):
        i = index.get(name)
        return row[i].strip() if i is not None and i < len(row) else ""

    leads, bad_dates = [], 0
    for row in rows[1:]:
        if not any(c.strip() for c in row):
            continue
        day = parse_date(cell(row, "date"))
        if day is None:
            bad_dates += 1
            continue
        leads.append({
            "date": day,
            "channel": cell(row, "channel"),
            "source": cell(row, "source"),
            "campaign_raw": cell(row, "campaign"),
            "campaign_id_raw": cell(row, "campaign_id"),
            "keyword": cell(row, "keyword"),
            "gclid": cell(row, "gclid"),
            "quality": classify_quality(cell(row, "quality")),
            "status": classify_status(cell(row, "status")),
            "value": parse_number(cell(row, "value")),
            "response": parse_number(cell(row, "response")),
        })
    return leads, missing, bad_dates


def build_client(login_customer_id: str) -> GoogleAdsClient:
    return GoogleAdsClient.load_from_dict({
        "client_id": os.environ["GOOGLE_ADS_CLIENT_ID"],
        "client_secret": os.environ["GOOGLE_ADS_CLIENT_SECRET"],
        "refresh_token": os.environ["GOOGLE_ADS_REFRESH_TOKEN"],
        "login_customer_id": login_customer_id,
        "use_proto_plus": True,
    })


def fetch_campaigns(ga, customer_id: str, start: dt.date, end: dt.date):
    """Náklady a konverzie kampaní za obdobie + všetky názvy kampaní na párovanie."""
    names = {}
    for row in ga.search(customer_id=customer_id, query="""
            SELECT campaign.id, campaign.name, campaign.experiment_type
            FROM campaign
            WHERE campaign.experiment_type = 'BASE'"""):
        names[row.campaign.id] = row.campaign.name
    stats = {}
    for row in ga.search(customer_id=customer_id, query=f"""
            SELECT campaign.id, campaign.name, campaign.experiment_type,
                   metrics.cost_micros, metrics.clicks, metrics.conversions
            FROM campaign
            WHERE segments.date BETWEEN '{start}' AND '{end}'
              AND campaign.experiment_type = 'BASE'"""):
        stats[row.campaign.id] = {
            "cost": row.metrics.cost_micros / 1e6,
            "clicks": row.metrics.clicks,
            "ads_conversions": row.metrics.conversions,
        }
    return names, stats


def is_paid_google(source: str) -> bool:
    s = norm(source)
    return "google" in s and any(k in s for k in ("cpc", "ads", "ppc"))


def assign_leads(leads: list[dict], names: dict[int, str], selected: set[int] | None = None):
    """Priradí dopyty ku kampaniam. `names` sú VŠETKY kampane účtu, `selected` výber z --campaign-contains.

    Páruje sa vždy proti celému účtu: dopyt z kampane mimo výberu sa tak spozná a ide do `outside`, namiesto
    toho, aby cez GCLID alebo zdroj skončil ako „kampaň neurčená“ a znížil cenu za dopyt vybraných kampaní.
    Vracia (skupiny, hodnoty Kampane bez zhody pri dopytoch z Ads, to isté mimo Ads, dopyty mimo výberu)."""
    by_name = {norm(n): cid for cid, n in names.items()}
    groups = defaultdict(list)
    unmatched_values = defaultdict(int)   # dopyt je z Google Ads, ale kampaň sa nenašla
    other_values = defaultdict(int)       # hodnota kampane bez zhody, dopyt zaradený mimo Google Ads
    outside = []
    for lead in leads:
        raw = lead["campaign_raw"]
        cid = None
        for candidate in (lead["campaign_id_raw"], raw):
            if candidate.isdigit() and int(candidate) in names:
                cid = int(candidate)
                break
        if cid is None and raw:
            cid = by_name.get(norm_campaign(raw))
        if cid is not None and selected is not None and cid not in selected:
            outside.append(lead)
        elif cid is not None:
            groups[cid].append(lead)
        elif lead["gclid"] or is_paid_google(lead["source"]):
            groups[ADS_UNKNOWN].append(lead)
            if raw:
                unmatched_values[raw] += 1
        else:
            groups[NON_ADS].append(lead)
            if raw:
                other_values[raw] += 1
    return groups, unmatched_values, other_values, outside


def money(x, currency):
    return "—" if x is None else f"{x:,.0f} {currency}".replace(",", " ")


def per(cost, n):
    return cost / n if n else None


def num(x, digits=1):
    """Číslo so slovenskou desatinnou čiarkou."""
    return f"{x:.{digits}f}".replace(".", ",")


def main() -> int:
    parser = argparse.ArgumentParser(description="Vyhodnotenie kvality dopytov podľa kampaní")
    parser.add_argument("--customer-id", required=True)
    parser.add_argument("--login-customer-id", default=os.environ.get("GOOGLE_ADS_CUSTOMER_ID"))
    parser.add_argument("--leads", required=True)
    parser.add_argument("--from", dest="start")
    parser.add_argument("--to", dest="end")
    parser.add_argument("--campaign-contains")
    parser.add_argument("--json")
    args = parser.parse_args()

    first_of_month = dt.date.today().replace(day=1)
    end = dt.date.fromisoformat(args.end) if args.end else first_of_month - dt.timedelta(days=1)
    start = dt.date.fromisoformat(args.start) if args.start else end.replace(day=1)
    if start > end:
        print("CHYBA: --from je neskôr než --to.", file=sys.stderr)
        return 2

    leads, missing, bad_dates = read_leads(args.leads)
    if missing:
        print("CHYBA: v CSV chýbajú stĺpce: " + ", ".join(missing), file=sys.stderr)
        return 2
    in_period = [l for l in leads if start <= l["date"] <= end]
    duplicates = sum(1 for l in in_period if l["quality"] == "duplicate")
    in_period = [l for l in in_period if l["quality"] != "duplicate"]

    ga = build_client(args.login_customer_id).get_service("GoogleAdsService")
    currency = next(iter(ga.search(
        customer_id=args.customer_id, query="SELECT customer.currency_code FROM customer"))).customer.currency_code
    names, stats = fetch_campaigns(ga, args.customer_id, start, end)
    selected = None
    if args.campaign_contains:
        selected = {cid for cid, n in names.items() if args.campaign_contains.lower() in n.lower()}
        stats = {cid: s for cid, s in stats.items() if cid in selected}
    groups, unmatched_values, other_values, outside = assign_leads(in_period, names, selected)
    # Pri výbere kampaní sa nedá povedať, či dopyt bez určenej kampane patrí do výberu: do cien nejde.
    unassigned = len(groups.get(ADS_UNKNOWN, [])) if selected is not None else 0

    def summarize(items):
        won = [l for l in items if l["status"] == "won"]
        return {
            "leads": len(items),
            "qualified": sum(1 for l in items if l["quality"] == "qualified" or l["status"] == "won"),
            "spam": sum(1 for l in items if l["quality"] == "spam"),
            "unrated": sum(1 for l in items if l["quality"] == "unrated" and l["status"] != "won"),
            "open": sum(1 for l in items if l["status"] == "open"),
            "won": len(won),
            "won_value": sum(l["value"] or 0 for l in won),
            "won_without_value": sum(1 for l in won if not l["value"]),
        }

    rows = []
    for cid in set(stats) | {k for k in groups if isinstance(k, int)}:
        s = stats.get(cid, {"cost": 0.0, "clicks": 0, "ads_conversions": 0.0})
        if s["cost"] <= 0 and cid not in groups:
            continue
        rows.append({"campaign_id": cid, "campaign": names.get(cid, str(cid)), **s, **summarize(groups.get(cid, []))})
    rows.sort(key=lambda r: -r["cost"])
    extra = [{"campaign": k, **summarize(groups[k])} for k in (ADS_UNKNOWN, NON_ADS) if groups.get(k)]

    ads_leads = [l for k, items in groups.items()
                 if k != NON_ADS and not (selected is not None and k == ADS_UNKNOWN) for l in items]
    total = summarize(ads_leads)
    total_cost = sum(r["cost"] for r in rows)
    total_ads_conv = sum(r["ads_conversions"] for r in rows)
    matched = sum(r["leads"] for r in rows)

    print(f"# Vyhodnotenie dopytov {start} až {end} (účet {args.customer_id}, mena {currency})\n")
    print(f"- Dopyty v evidencii za obdobie: {len(in_period)} (vynechané duplicity: {duplicates})")
    if selected is None:
        print(f"- Z Google Ads: {total['leads']}, z toho s určenou kampaňou: {matched}")
    else:
        print(f"- Výber kampaní „{args.campaign_contains}“ (počet kampaní: {len(selected)}): dopytov {matched}. "
              f"Z iných kampaní účtu: {len(outside)}, z Google Ads bez určenej kampane: {unassigned} "
              f"(ani jedny do súčtov a cien nevstupujú)")
    print(f"- Náklady {'vybraných kampaní' if selected is not None else 'Google Ads'} za obdobie: "
          f"{money(total_cost, currency)}, konverzie podľa Ads: {num(total_ads_conv)}")
    if total["leads"]:
        print(f"- Kvalifikované: {total['qualified']} z {total['leads']}, spam: {total['spam']}, "
              f"neposúdené: {total['unrated']}, ešte otvorené: {total['open']}")
        print(f"- Zákazky: {total['won']}, hodnota {money(total['won_value'], currency)}")
        print(f"- Cena za dopyt {money(per(total_cost, total['leads']), currency)}, "
              f"za kvalifikovaný {money(per(total_cost, total['qualified']), currency)}, "
              f"za zákazku {money(per(total_cost, total['won']), currency)}")
        if total["won"]:
            valued = total["won"] - total["won_without_value"]
            avg = total["won_value"] / valued if valued else None
            rate = total["won"] / total["leads"]
            note = "" if total["won"] >= MIN_LEADS_FOR_RATES else f" (orientačne, menej než {MIN_LEADS_FOR_RATES} zákaziek)"
            print(f"- Miera uzatvorenia {num(rate * 100, 0)} %, priemerná hodnota zákazky {money(avg, currency)}, "
                  f"hodnota dopytu {money(avg * rate if avg else None, currency)}{note}")
    responses = [l["response"] for l in ads_leads if l["response"] is not None]
    if responses:
        print(f"- Reakcia na dopyt: medián {statistics.median(responses):.0f} min (dopyty s údajom: {len(responses)})")

    print("\n| Kampaň | Náklady | Konv. v Ads | Dopyty | Kvalif. | Zákazky | Hodnota zákaziek "
          "| Cena / dopyt | Cena / kvalif. | Cena / zákazka | Návratnosť |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        roi = f"{num(r['won_value'] / r['cost'])}×" if r["cost"] > 0 and r["won_value"] else "—"
        print(f"| {r['campaign']} | {money(r['cost'], currency)} | {num(r['ads_conversions'])} | {r['leads']} "
              f"| {r['qualified']} | {r['won']} | {money(r['won_value'], currency) if r['won'] else '—'} "
              f"| {money(per(r['cost'], r['leads']), currency)} | {money(per(r['cost'], r['qualified']), currency)} "
              f"| {money(per(r['cost'], r['won']), currency)} | {roi} |")
    for r in extra:
        print(f"| *{r['campaign']}* | — | — | {r['leads']} | {r['qualified']} | {r['won']} "
              f"| {money(r['won_value'], currency) if r['won'] else '—'} | — | — | — | — |")

    warnings = []
    if bad_dates:
        warnings.append(f"Riadky bez platného dátumu, do vyhodnotenia nevstúpili: {bad_dates}.")
    if total["leads"] and total["unrated"] / total["leads"] > MAX_UNRATED_SHARE:
        warnings.append(f"Dopyty z Google Ads bez posúdenej kvality: {total['unrated']} z {total['leads']}. "
                        "Závery o kvalite kampaní počkajú, kým ich klient doplní.")
    if total["leads"] and matched < total["leads"]:
        warnings.append(f"Dopyty z Google Ads bez určenej kampane: {total['leads'] - matched} "
                        "(chýba utm_campaign alebo sa nezhoduje s účtom).")
    if unassigned:
        warnings.append(f"Dopyty z Google Ads bez určenej kampane: {unassigned}. Pri výbere kampaní sa nedajú "
                        "priradiť, preto v cene za dopyt nie sú; ak patria vybraným kampaniam, skutočná cena "
                        "je nižšia. Doplň im utm_campaign alebo utm_id.")
    for raw, n in sorted(unmatched_values.items(), key=lambda x: -x[1])[:10]:
        warnings.append(f"Hodnota „{raw}“ v stĺpci Kampaň ({n}×) sa nezhoduje so žiadnou kampaňou v účte "
                        "(premenovaná kampaň alebo iný kanál?).")
    if other_values:
        listed = ", ".join(f"„{raw}“ ({n}×)" for raw, n in sorted(other_values.items(), key=lambda x: -x[1])[:10])
        warnings.append("Hodnoty v stĺpci Kampaň bez zhody v účte, zaradené mimo Google Ads: " + listed
                        + ". Over, či medzi nimi nie je premenovaná kampaň.")
    for r in rows:
        conv, n = r["ads_conversions"], r["leads"]
        if (n == 0 and conv >= 1) or (n > 0 and conv >= MISMATCH_RATIO * n and conv - n >= MISMATCH_MIN_DIFF):
            warnings.append(f"{r['campaign']}: konverzie podľa Ads {num(conv)}, dopyty v evidencii {n}. "
                            "Buď konverzia nie je dopyt (klik na telefón či e-mail), alebo dopyty v evidencii "
                            "chýbajú či nemajú kampaň.")
    if total["won_without_value"]:
        warnings.append(f"Zákazky bez vyplnenej hodnoty: {total['won_without_value']}.")
    small = [r["campaign"] for r in rows if 0 < r["leads"] < MIN_LEADS_FOR_RATES]
    if small:
        warnings.append(f"Kampane s menej než {MIN_LEADS_FOR_RATES} dopytmi hodnoť slovne, nie percentami: "
                        + "; ".join(small) + ".")
    if total["open"]:
        warnings.append(f"Otvorené dopyty: {total['open']}. Počet zákaziek za toto obdobie môže ešte narásť.")
    if warnings:
        print("\n## Upozornenia\n")
        for w in warnings:
            print(f"- {w}")

    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump({"from": str(start), "to": str(end), "currency": currency, "campaigns": rows,
                       "other": extra, "total_ads": {**total, "cost": total_cost, "ads_conversions": total_ads_conv},
                       "campaign_filter": args.campaign_contains, "leads_outside_filter": len(outside),
                       "warnings": warnings}, fh, ensure_ascii=False, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
