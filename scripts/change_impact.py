#!/usr/bin/env python3
"""
Zmena a čo po nej nasledovalo (Google Ads)
==========================================

ÚČEL
    Pre každú zmenu rozpočtu alebo cieľa (tROAS/tCPA) z archívu zmien (`scripts/change_archive.py`) porovná
    výkon kampane v rovnako dlhom okne pred zmenou a po nej. Aby jedno číslo „pred vs. po“ nezvádzalo k záveru,
    ukazuje popri ňom tri veci:

      1. BEŽNÉ KOLÍSANIE tej istej kampane: rovnaké porovnanie pred/po urobené na dátumoch v minulosti, keď sa
         nič nemenilo (posunuté o celé týždne). Ak je zmena po zásahu vnútri tohto pásma, od náhody sa nedá odlíšiť.
      2. KONTROLU: ostatné kampane účtu, v ktorých sa v tom čase nič nemenilo. Odčíta sezónu a výkyvy trhu.
      3. ÚČET SPOLU: či sa útrata a výkon nepresunuli len do inej kampane.

    Okná majú rovnaké zloženie dní v týždni (14, 13, 7 alebo 6 dní) a neprekrývajú inú zmenu v tej istej kampani.
    Deň zmeny sa nepočíta. Ak sú zmeny príliš blízko seba alebo je po zmene málo dní, skript zmenu nevyhodnotí
    a povie prečo (aj ktorá páka sa menila v susednom zásahu).

    BALÍK ROVNAKEJ PÁKY: keď sú zmeny v kampani príliš blízko seba (najviac 6 dní od seba, tá istá hranica, pri
    ktorej by sa každá z nich preskočila) a všetky menia tú istú páku (napr. rozpočet 97 → 50 a o dva dni 50 → 140),
    vyhodnotia sa spolu: prvá hodnota pred → posledná po, okno pred končí pred prvou zmenou, okno po začína po
    poslednej, dni medzi nimi sa nepočítajú. Zhluk rôznych pák (poloha + rozpočet) sa nevyhodnocuje.

    Na konci zhrnie PREVODOVÝ POMER Z VLASTNÝCH ZMIEN: akú odozvu nákladov a výkonu sme pri každej zmene
    namerali, prepočítanú na +10 % páky. Spoločný odhad vypíše až od 8 použiteľných zmien tej istej páky;
    dovtedy sú to jednotlivé pozorovania. Použiteľná je zmena bez zmeny merania, bez jedného dominantného dňa,
    bez súbežného zásahu a s dobehnutými konverziami. Balík zmien do pomeru zatiaľ nejde (nie je jedna zmena o X %).

    Skript LEN ČÍTA a nerobí odporúčania. Výklad je na človeku alebo Claudovi nad výstupom.

POUŽITIE
    python3 scripts/change_impact.py --client svetloshop
    python3 scripts/change_impact.py --client notebookbazar --since 2026-09-01 --levers rozpocet,troas,tcpa
    python3 scripts/change_impact.py --client svetloshop --json /cesta/vystup.json
    python3 scripts/change_impact.py --client novostav --levers ai_max     # zapnutie AI Max (dlhšie okná)
    python3 scripts/change_impact.py --client svetloshop --levers strategia        # zmena stratégie (učenie vynechané)
    python3 scripts/change_impact.py --client klimaservis --change "2026-10-27:generic:nové texty reklám"
    python3 scripts/change_impact.py --client svetloshop --change "2026-11-03:reflektory:nová cieľová stránka" --window 21

    --client     klient z operations/daily-check-config.json (povinné)
    --since      len zmeny od tohto dňa (default: všetky v archíve)
    --levers     ktoré páky vyhodnocovať (default: rozpocet,troas,tcpa; s --change len ručné zmeny). Aj ai_max,
                 ai_max_migracia, zhoda_migracia a strategia: zmena správania kampane, dlhšie okná (aspoň 4 týždne
                 alebo 3 konverzné cykly), učenie 14 dní po zmene vynechané.
    --change     zmena, ktorú archív nemá (cieľová stránka, texty, kľúčové či vylučujúce slová, cielenie):
                 "YYYY-MM-DD:<časť názvu kampane>[:popis]"; opakovateľné. Vyhodnotí sa tým istým výpočtom (pásmo
                 bežného kolísania, kontrola, účet spolu, zisk). Časť názvu môže zodpovedať viacerým kampaniam.
    --window     dĺžka okien pre --change v dňoch, zaokrúhlená na celé týždne (default 14)
    --learning   koľko dní po ručnej zmene vynechať (default 0; napr. 7 pri nových textoch, kým sa rozbehnú)
    --metric     auto | value | conv. Podľa čoho hodnotiť výkon: hodnota konverzií a ROAS, alebo počet
                 konverzií a cena za konverziu. auto = pole `metric` účtu v daily-check-config.json; ak tam
                 nie je, odhad z dát (hodnota, ak účet za sledované obdobie zarobil viac, než minul).
                 Hlavička výstupu uvádza, odkiaľ voľba je.
    --lag-days   koľko dní po konci okna považujeme konverzie za nedobehnuté. Predvolene z dát účtu: 95 % konverzií
                 z dozretých klikov (spred 91–180 dní, `segments.conversion_lag_bucket`). Pod 30 konverziami 7 dní.
                 Hlavička výstupu uvádza číslo a odkiaľ je.
    --weeks      koľko týždňov histórie použiť na pásmo bežného kolísania (default 26)
    --margin     marža v % (alebo podiel) pre zisk po reklame; inak pole `margin` účtu v konfigurácii
    --value-vat  1 + DPH, ak sú hodnoty konverzií s DPH (1.23); inak pole `value_vat` účtu, bez neho bez DPH
    --json       uložiť výsledok aj strojovo

AKO ČÍTAŤ VÝSTUP
    - „mimo pásma“ = zmena je väčšia než bežné kolísanie kampane (10. až 90. percentil minulých porovnaní).
      Nie je to dôkaz príčiny, len signál, že sa niečo naozaj pohlo.
    - „v pásme“ = takto veľký pohyb sa v kampani deje bežne aj bez zásahu.
    - Pri znížení rozpočtu je pokles nákladov očakávaný; otázka je, čo sa stalo s hodnotou a s účtom spolu.
    - „Čerpanie“ ukáže, či rozpočet kampaň vôbec obmedzoval. Zmena rozpočtu, ktorý sa nečerpal, nemá čo spôsobiť.
    - „JEDEN DEŇ“ = viac než polovicu hodnoty konverzií okna tvorí jediný deň. Výsledok vtedy stojí na jednej
      veľkej objednávke alebo na chybne poslanej hodnote, nie na výkone kampane. Over objednávku v e-shope.
    - „KONTROLA: JEDEN DEŇ“ = to isté v súčte kontrolných kampaní (s kampaňou, ktorá ten deň tvorí). Riadok
      „Kampaň oproti kontrole“ pre hodnotu vtedy stojí na jednom dni kontroly a na porovnanie sa nepoužíva.
    - „balík N zmien“ = blízke zmeny tej istej páky vyhodnotené spolu (pozri vyššie). Riadok „Kontrola: … brand“
      uvádza podiel brandových kampaní na nákladoch kontroly; brand sa z kontroly nevyraďuje.
    - „ZMENA MERANIA“ = v jednom okne sa počítala konverzná akcia, ktorá v druhom chýba (výmena akcie, nový
      plugin). Konverzie a hodnota sa vtedy medzi oknami porovnať nedajú, nech tabuľka ukazuje čokoľvek.
    - „Zisk po reklame“ (e-shop) = hodnota bez DPH × marža − náklady. ROAS môže klesnúť a zisk rásť (cena
      škálovania), alebo klesnúť oboje (vrátiť). Bez marže skript povie hraničnú maržu: nad ňou (pri raste hodnoty)
      zmena zisk zvýšila. Riadok „oproti kontrole“ = čo by kampaň zarobila, keby sa hýbala ako kampane bez zásahu.
    - „Bod zvratu zmeny tROAS“ = o koľko musela útrata narásť (pri znížení cieľa), aby zisk ostal rovnaký:
      (ROAS pred × m − 1) ÷ (nový cieľ × m − 1) − 1, m = marža ÷ DPH. Útrata, ktorá narástla menej, zisk znížila
      (600 → 500 % pri marži 32,5 % vyžadovalo +52 %, narástla o 23 %, zisk −31 %).

OBMEDZENIA
    - Jedna zmena je jedno pozorovanie. Pásmo hovorí, či je rozdiel väčší než bežný šum, nie aký je „pravý“ efekt.
    - Kontrola v tom istom účte nie je čistá: po znížení rozpočtu PMax si časť dopytu vezme Shopping či Search.
      Preto je vo výstupe aj účet spolu.
    - Zmeny spred začiatku archívu skript nepozná. Minulé porovnania ich môžu obsahovať, pásmo je potom širšie.
    - Konverzie sú podľa dňa kliknutia. Okno, ktoré skončilo pred menej dňami, než konverzie účtu dobiehajú, je označené
      ako predbežné. Oneskorenie je za celý účet, kampaň s dlhším rozhodovaním môže dobiehať dlhšie.
    - Zmenu merania skript spozná len podľa zloženia konverzných akcií. Zmenu, pri ktorej názov akcie ostal
      (iný tag, consent, duplicity), nevidí; tú treba poznať z `clients/<klient>/log.md`.
"""

from __future__ import annotations
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import csv
import json
import math
import os
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from google.ads.googleads.client import GoogleAdsClient

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "operations" / "daily-check-config.json"
ARCHIVE_DIR = ROOT / "operations" / "change-archive"
COVERAGE_PATH = ARCHIVE_DIR / "_pokrytie.json"
KW_CONFIG_PATH = ROOT / "operations" / "keyword-monitor-config.json"   # pole `brand` klienta (brand v kontrole)

# Dĺžky okien, pri ktorých majú okno pred a okno po rovnaké zloženie dní v týždni:
# celé týždne (7, 14), alebo posun okien o celé týždne (6 a 13 dní + vynechaný deň zmeny).
WINDOW_LENGTHS = (14, 13, 7, 6)

# Balík rovnakej páky (1. 12. 2026). Susedné zásahy najviac BUNDLE_GAP dní od seba tvoria zhluk. Je to tá istá
# hranica, pri ktorej evaluate() zmenu preskočí (medzi zásahmi menej než najkratšie okno), takže každý člen balíka
# by sa sám aj tak nevyhodnotil a žiadna zmena sa nepočíta dvakrát (sama aj v balíku). Hranicu nemeníme, aby sme
# nestratili dnešné vyhodnotenia (zásah 7 dní po spustení kampane sa vyhodnotí samostatne).
BUNDLE_GAP = WINDOW_LENGTHS[-1]
BUNDLE_LEVERS = {"rozpocet", "troas", "tcpa"}   # číselné páky, ktoré sa dajú spojiť: prvá hodnota pred → posledná po

# Názvy pák do textu (dôvod preskočenia, balík). Ostatné páky archívu sa vypíšu tak, ako sú.
LEVER_LABEL = {"rozpocet": "rozpočet", "troas": "tROAS", "tcpa": "tCPA", "max_cpc": "strop CPC", "tis": "tIS",
               "strategia": "stratégia", "priradeny_rozpocet": "priradený rozpočet", "ciele_konverzii": "ciele konverzií",
               "terminy": "termíny", "automatizacia_podkladov": "automatizácia podkladov", "ai_max": "AI Max",
               "ai_max_migracia": "AI Max (Google)", "zhoda_migracia": "voľná zhoda (Google)"}

# Zásahy, ktoré ohraničujú okná a vyraďujú kampaň z kontroly. Premenovanie a UTM parametre výkon nemenia.
DISTURBANCES = {"rozpocet", "troas", "tcpa", "max_cpc", "tis", "strategia", "stav", "siete", "poloha",
                "priradeny_rozpocet", "ciele_konverzii", "terminy", "frekvencia",
                "ai_max_migracia", "zhoda_migracia",   # automatické migrácie Googlom (archív od 21. 10. 2026)
                "ai_max", "automatizacia_podkladov"}   # ručné zapnutie AI Max a automatizácie (archív od 4. 11. 2026)

# Zapnutie a vypnutie funkcie (AI Max, migrácia Googlom na AI Max alebo voľnú zhodu): nie je to posun čísla, ale
# zmena správania kampane. Porovnáva sa dlhšie okno a učenie po zmene sa vynecháva (audit 5. 11. 2026, nález 3;
# štandard z bidding-strategy-selector-skill.md: aspoň 4 týždne alebo 3 konverzné cykly, učenie nepočítať;
# rozbeh-kampane-skill.md: ~14 dní učenia). Prevodový pomer sa z nich nepočíta.
FEATURE_LEVERS = {"ai_max": "AI Max", "ai_max_migracia": "AI Max (Google prepol sám)",
                  "zhoda_migracia": "voľná zhoda (Google prepol sám)", "strategia": "stratégia",
                  "rucne": "ručne zadaná zmena"}
# Páky, pri ktorých pred a po nie je zapnuté/vypnuté, ale text (typ stratégie, portfólio).
TEXT_LEVERS = {"strategia"}
MANUAL = "rucne"
MANUAL_WINDOW = 14
STRATEGY_WINDOW = 28      # zmena stratégie: 4 týždne po učení (bidding playbook: čakanie najviac 30 dní), nie 3 cykly
# Súčasť tej istej zmeny, nie súbežný zásah: so zapnutím AI Max sa nastavuje prispôsobenie textu a rozšírenie URL.
FEATURE_COMPANIONS = {"ai_max": {"automatizacia_podkladov"}, "ai_max_migracia": {"automatizacia_podkladov"},
                      # pri zmene stratégie sa v ten istý deň nastavuje cieľ a strop CPC; je to tá istá zmena
                      "strategia": {"troas", "tcpa", "max_cpc", "tis"}}
LEARNING_DAYS = 14
FEATURE_MIN_DAYS = 28     # 4 týždne; dlhšie, keď 3 konverzné cykly (dobiehanie konverzií účtu) trvajú viac
FEATURE_CYCLES = 3

CONTROL_MIN_CONV = 10     # kontrola s menej konverziami v okne pred je príliš malá na porovnanie
BAND_MIN = 8              # od koľkých minulých porovnaní počítame percentily (pod tým min–max, pod 4 nič)
METRICS = ("cost", "clicks", "conv", "value")

# Dobiehanie konverzií. Kliky spred 91–180 dní, lebo z čerstvých klikov neskoré konverzie ešte neprišli a oneskorenie
# by vyšlo kratšie, než je. Pracovné prahy, nie od Googlu.
LAG_SHARE = 0.95          # okno je hotové, keď dobehlo 95 % konverzií (zvyšok by verdikt nemal zmeniť)
LAG_MIN_CONV = 30         # pod týmto počtom konverzií je rozdelenie náhodné, platí LAG_DEFAULT
LAG_DEFAULT = 7
LAG_FROM_DAYS, LAG_TO_DAYS = 91, 180

# Horná hranica dní pre každý košík oneskorenia konverzie (segments.conversion_lag_bucket).
LAG_BUCKET_DAYS = {
    "LESS_THAN_ONE_DAY": 1, "ONE_TO_TWO_DAYS": 2, "TWO_TO_THREE_DAYS": 3, "THREE_TO_FOUR_DAYS": 4,
    "FOUR_TO_FIVE_DAYS": 5, "FIVE_TO_SIX_DAYS": 6, "SIX_TO_SEVEN_DAYS": 7, "SEVEN_TO_EIGHT_DAYS": 8,
    "EIGHT_TO_NINE_DAYS": 9, "NINE_TO_TEN_DAYS": 10, "TEN_TO_ELEVEN_DAYS": 11, "ELEVEN_TO_TWELVE_DAYS": 12,
    "TWELVE_TO_THIRTEEN_DAYS": 13, "THIRTEEN_TO_FOURTEEN_DAYS": 14, "FOURTEEN_TO_TWENTY_ONE_DAYS": 21,
    "TWENTY_ONE_TO_THIRTY_DAYS": 30, "THIRTY_TO_FORTY_FIVE_DAYS": 45, "FORTY_FIVE_TO_SIXTY_DAYS": 60,
    "SIXTY_TO_NINETY_DAYS": 90,
}
POOL_MIN = 8              # od koľkých použiteľných zmien tej istej páky počítame spoločný prevodový pomer
# Zmena merania: akcia s aspoň takýmto podielom konverzií v jednom okne v druhom úplne chýba.
ACTION_SHARE = 0.25
ACTION_MIN_CONV = 8
# Jeden deň s takýmto podielom na hodnote konverzií okna = výsledok stojí na jednej objednávke alebo chybe hodnoty.
DOMINANT_DAY_SHARE = 0.5
# Zisk po reklame. Marža = čo zostane z tržby bez DPH po nákladoch na
# tovar, dopravu a poplatky. Hodnoty konverzií v Ads bývajú s DPH, náklady na reklamu sú bez nej.
MARGIN_GRID = (0.20, 0.30, 0.40, 0.50, 0.60)   # orientačné marže, keď marža účtu nie je známa


def build_client(login_customer_id: str) -> GoogleAdsClient:
    return GoogleAdsClient.load_from_dict({
        "client_id": os.environ["GOOGLE_ADS_CLIENT_ID"],
        "client_secret": os.environ["GOOGLE_ADS_CLIENT_SECRET"],
        "refresh_token": os.environ["GOOGLE_ADS_REFRESH_TOKEN"],
        "login_customer_id": login_customer_id,
        "use_proto_plus": True,
    })


def read_archive(client: str) -> list[dict]:
    path = ARCHIVE_DIR / f"{client}.csv"
    if not path.exists():
        return []
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def to_float(text: str) -> float | None:
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def switch_on(text: str) -> bool:
    """Stav funkcie z archívu: „True“ / „AI Max“ / „voľná zhoda“ = zapnutá, „False“ / prázdne = vypnutá."""
    return (text or "").strip().lower() not in ("", "false", "0", "none")


def feature_row(r: dict) -> bool:
    """Riadok archívu, ktorý zapína alebo vypína funkciu (AI Max: len enable_ai_max, nie bundling a pod.)."""
    if r["paka"] == "ai_max":
        return r["pole"].endswith("enable_ai_max")
    return r["paka"] in FEATURE_LEVERS and r["paka"] != MANUAL


def strategy_text(items: list[dict], side: str, pick: int) -> str:
    """Stratégia pred alebo po z riadkov archívu. Portfólio skrátené na „portfólio <ID>“; pri zmene typu stratégie
    je novým stavom zmenené pole (napr. „maximize conversion value“), lebo hodnotu správy archív nezapisuje."""
    r = items[pick]
    value = (r[side] or "").strip()
    if "biddingStrategies/" in value:
        return "portfólio " + value.rsplit("/", 1)[-1]
    field = r["pole"].split(".")[0].replace("_", " ")
    if field == "bidding strategy":
        return value or "vlastná stratégia kampane"
    if side == "po":
        return field + (f" {value}" if value and value not in ("True", "False") else "")
    return value if value and value not in ("True", "False") else "pôvodná stratégia"


def manual_change(spec: str) -> dict:
    """Ručne zadaná zmena "YYYY-MM-DD:<časť názvu kampane>[:popis]" (kampane sa doplnia po načítaní dát)."""
    parts = spec.split(":", 2)
    if len(parts) < 2 or not parts[1].strip():
        raise ValueError(f"--change „{spec}“: treba YYYY-MM-DD:<časť názvu kampane>[:popis]")
    day = date.fromisoformat(parts[0].strip())
    match = parts[1].strip()
    label = parts[2].strip() if len(parts) > 2 and parts[2].strip() else "ručne zadaná zmena"
    return {"day": day, "ids": [], "match": match, "paka": MANUAL, "before": None, "after": label, "unit": "",
            "campaign": match, "who": "zadané ručne", "via": "--change", "edits": 1}


def resolve_manual(iv: dict, names: dict[str, str]) -> dict:
    """Doplní kampane ručnej zmeny podľa časti názvu (bez ohľadu na veľkosť písmen)."""
    m = iv["match"].lower()
    ids = sorted(cid for cid, name in names.items() if m in name.lower())
    return dict(iv, ids=ids, campaign=" ; ".join(names[c] for c in ids) or iv["match"])


def add_manual_to_index(found: list[dict], index: dict[str, list[tuple[date, str]]]) -> None:
    """Ručné zmeny (s doplnenými kampaňami) pridá do indexu zásahov ako „ručne (popis)“: dve ručné zmeny v jednom
    okne sa tak navzájom vylúčia a kampaň s ručnou zmenou nejde do kontroly ani do bežného kolísania."""
    for iv in found:
        if iv["paka"] == MANUAL:
            iv["tag"] = f"ručne ({iv['after']})"
            for cid in iv["ids"]:
                index.setdefault(cid, []).append((iv["day"], iv["tag"]))


def interventions(rows: list[dict], levers: set[str], since: date | None) -> list[dict]:
    """Zmeny vybraných pák. Viac úprav tej istej páky v ten istý deň = jeden zásah (prvá hodnota → posledná).
    Číselné páky (rozpočet, cieľ) majú before/after čísla, funkcie (FEATURE_LEVERS) True/False."""
    grouped: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        if r["operacia"] != "UPDATE" or r["paka"] not in levers:
            continue
        if r["paka"] in FEATURE_LEVERS:
            if not feature_row(r):
                continue
        elif to_float(r["pred"]) is None or to_float(r["po"]) is None:
            continue
        day = date.fromisoformat(r["cas"][:10])
        if since and day < since:
            continue
        grouped[(day, r["kampan_id"], r["paka"])].append(r)
    out = []
    for (day, ids, paka), items in sorted(grouped.items(), key=lambda x: (x[0][0], x[0][1], x[0][2])):
        items.sort(key=lambda r: r["cas"])
        if paka in TEXT_LEVERS:
            before, after = strategy_text(items, "pred", 0), strategy_text(items, "po", -1)
        elif paka in FEATURE_LEVERS:
            before, after = switch_on(items[0]["pred"]), switch_on(items[-1]["po"])
        else:
            before, after = to_float(items[0]["pred"]), to_float(items[-1]["po"])
        if before == after:
            continue  # zmenené a v ten istý deň vrátené
        out.append({"day": day, "ids": [i for i in ids.split(";") if i], "paka": paka, "before": before,
                    "after": after, "unit": items[-1]["jednotka"], "campaign": items[-1]["kampan"],
                    "who": items[-1]["kto"], "via": items[-1]["cez"], "edits": len(items)})
    return out


def disturbance_index(rows: list[dict]) -> dict[str, list[tuple[date, str]]]:
    """kampan_id → [(deň, páka)] pre všetky zásahy, ktoré môžu hýbať výkonom."""
    index: dict[str, list[tuple[date, str]]] = defaultdict(list)
    for r in rows:
        if r["paka"] in DISTURBANCES:
            day = date.fromisoformat(r["cas"][:10])
            for cid in r["kampan_id"].split(";"):
                if cid:
                    index[cid].append((day, r["paka"]))
    return index


def fetch_daily(ga, customer_id: str, start: date, end: date, prefix: str | None):
    """Denný výkon kampaní: ({kampan_id: {deň: metriky}}, {kampan_id: názov})."""
    query = f"""
        SELECT campaign.id, campaign.name, segments.date, metrics.cost_micros, metrics.clicks,
               metrics.conversions, metrics.conversions_value
        FROM campaign
        WHERE segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'
          AND campaign.experiment_type = 'BASE'
    """
    daily: dict[str, dict[date, dict]] = defaultdict(dict)
    names: dict[str, str] = {}
    for row in ga.search(customer_id=customer_id, query=query):
        if prefix and not row.campaign.name.startswith(prefix):
            continue
        cid = str(row.campaign.id)
        names[cid] = row.campaign.name
        daily[cid][date.fromisoformat(row.segments.date)] = {
            "cost": row.metrics.cost_micros / 1e6, "clicks": row.metrics.clicks,
            "conv": row.metrics.conversions, "value": row.metrics.conversions_value,
        }
    return daily, names


def fetch_actions(ga, customer_id: str, start: date, end: date, prefix: str | None) -> dict:
    """Konverzie podľa konverznej akcie a dňa: {deň: {akcia: konverzie}}. Podklad na odhalenie zmeny merania."""
    query = f"""
        SELECT campaign.name, segments.date, segments.conversion_action_name, metrics.conversions
        FROM campaign
        WHERE segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'
          AND campaign.experiment_type = 'BASE'
    """
    actions: dict[date, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for row in ga.search(customer_id=customer_id, query=query):
        if prefix and not row.campaign.name.startswith(prefix):
            continue
        actions[date.fromisoformat(row.segments.date)][row.segments.conversion_action_name] += row.metrics.conversions
    return actions


def measurement_change(actions: dict, pre: tuple[date, date], post: tuple[date, date]) -> dict | None:
    """Akcia, ktorá v jednom okne tvorí podstatnú časť konverzií a v druhom úplne chýba."""
    def totals(start: date, end: date) -> dict[str, float]:
        out: dict[str, float] = defaultdict(float)
        day = start
        while day <= end:
            for name, conv in actions.get(day, {}).items():
                out[name] += conv
            day += timedelta(days=1)
        return out

    a, b = totals(*pre), totals(*post)
    sum_a, sum_b = sum(a.values()), sum(b.values())
    missing = []
    for here, there, total in ((a, b, sum_a), (b, a, sum_b)):
        if total < ACTION_MIN_CONV:
            continue
        missing += [name for name, conv in here.items() if conv / total >= ACTION_SHARE and there.get(name, 0) == 0]
    if not missing:
        return None

    def shares(t: dict, total: float) -> list:
        return sorted(((name, conv / total) for name, conv in t.items() if conv), key=lambda x: -x[1])[:3] if total else []
    return {"actions": sorted(set(missing)), "pre": shares(a, sum_a), "post": shares(b, sum_b)}


def dominant_day(daily, ids, start: date, end: date) -> dict | None:
    """Deň, ktorý sám tvorí aspoň DOMINANT_DAY_SHARE hodnoty konverzií okna."""
    per_day: dict[date, float] = defaultdict(float)
    for cid in ids:
        for day, m in daily.get(cid, {}).items():
            if start <= day <= end:
                per_day[day] += m["value"]
    total = sum(per_day.values())
    if total <= 0:
        return None
    day, value = max(per_day.items(), key=lambda x: x[1])
    return {"day": day.isoformat(), "share": value / total, "value": value} if value / total >= DOMINANT_DAY_SHARE else None


def window_sum(daily, ids, start: date, end: date) -> dict:
    total = dict.fromkeys(METRICS, 0.0)
    for cid in ids:
        series = daily.get(cid, {})
        day = start
        while day <= end:
            m = series.get(day)
            if m:
                for k in METRICS:
                    total[k] += m[k]
            day += timedelta(days=1)
    return total


def rel(after: float, before: float) -> float | None:
    """Relatívna zmena. None, ak je východisko nula."""
    return None if not before else (after - before) / before


def efficiency(sums: dict, has_value: bool) -> float | None:
    """ROAS pri účtoch s hodnotou konverzií, inak cena za konverziu."""
    if has_value:
        return sums["value"] / sums["cost"] if sums["cost"] else None
    return sums["cost"] / sums["conv"] if sums["conv"] else None


def compare(daily, ids, day: date, n: int, has_value: bool, gap: int = 0) -> dict | None:
    """Porovnanie okna pred [day−n, day−1] a po [day+1+gap, day+gap+n] (gap = vynechané učenie).
    None, ak skupina v niektorom okne nebežala."""
    pre = window_sum(daily, ids, day - timedelta(days=n), day - timedelta(days=1))
    post = window_sum(daily, ids, day + timedelta(days=1 + gap), day + timedelta(days=gap + n))
    if not pre["cost"] or not post["cost"]:
        return None
    pre["eff"], post["eff"] = efficiency(pre, has_value), efficiency(post, has_value)
    delta = {k: rel(post[k], pre[k]) for k in (*METRICS, "eff")
             if pre[k] is not None and post[k] is not None}
    return {"pre": pre, "post": post, "delta": delta}


def percentile(values: list[float], q: float) -> float:
    s = sorted(values)
    pos = (len(s) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def band(values: list[float]) -> dict | None:
    """Pásmo bežného kolísania z minulých porovnaní: 10.–90. percentil, pri malom počte min–max."""
    values = [v for v in values if v is not None]
    if len(values) >= BAND_MIN:
        return {"low": percentile(values, 0.10), "high": percentile(values, 0.90), "n": len(values), "kind": "p10–p90"}
    if len(values) >= 4:
        return {"low": min(values), "high": max(values), "n": len(values), "kind": "min–max"}
    return None


def days_text(n: int) -> str:
    """Slovenské skloňovanie: 1 deň, 2–4 dni, 5+ dní."""
    return f"{n} deň" if n == 1 else f"{n} dni" if 2 <= n <= 4 else f"{n} dní"


def did(treated: float | None, control: float | None) -> float | None:
    """Zmena kampane očistená o zmenu kontroly (pomerovo): (1 + Δkampaň) / (1 + Δkontrola) − 1."""
    if treated is None or control is None or control <= -1:
        return None
    return (1 + treated) / (1 + control) - 1


def disturbed(index, ids, start: date, end: date) -> bool:
    return any(start <= d <= end for cid in ids for d, _ in index.get(cid, []))


def lever_label(paka: str) -> str:
    return LEVER_LABEL.get(paka, paka)


def levers_on(index, ids, day: date) -> str:
    """Páky zásahov v kampani v daný deň, do textu („poloha, rozpočet“)."""
    return ", ".join(sorted({lever_label(p) for cid in ids for d, p in index.get(cid, []) if d == day})) or "?"


def num_text(x) -> str:
    """Hodnota páky do textu: 97, 1,5 (bez zbytočných núl)."""
    return sk_num(x, 2).rstrip("0").rstrip(",") if isinstance(x, (int, float)) else str(x)


def cluster_of(day: date, ids: list[str], index) -> dict:
    """Zhluk zásahov okolo dňa zmeny v tej istej kampani: susedné dni zásahov najviac BUNDLE_GAP dní od seba.
    Vracia dni zhluku, páky v ňom a najbližší zásah pred zhlukom a po ňom."""
    days = sorted({d for cid in ids for d, _ in index.get(cid, [])} | {day})
    i = days.index(day)
    s = e = i
    while s > 0 and (days[s] - days[s - 1]).days <= BUNDLE_GAP:
        s -= 1
    while e < len(days) - 1 and (days[e + 1] - days[e]).days <= BUNDLE_GAP:
        e += 1
    start, end = days[s], days[e]
    return {"days": days[s:e + 1], "start": start, "end": end,
            "levers": sorted({p for cid in ids for d, p in index.get(cid, []) if start <= d <= end}),
            "prev": days[s - 1] if s > 0 else None, "next": days[e + 1] if e < len(days) - 1 else None}


def evaluate(iv: dict, daily, actions, index, today: date, lag_days: int, weeks: int, has_value: bool,
             pool: list[dict] | None = None) -> dict:
    """Vyhodnotenie zmeny čísla (rozpočet, cieľ). `pool` = všetky zmeny tých istých pák z archívu (bez --since);
    bez neho sa blízke zmeny tej istej páky nespájajú do balíka (správanie pred 1. 12. 2026)."""
    day, ids = iv["day"], iv["ids"]
    yesterday = today - timedelta(days=1)
    result = dict(iv, day=day.isoformat())

    known = [cid for cid in ids if cid in daily]
    if not known:
        return dict(result, skipped="kampaň v sledovanom období nemá žiadny výkon")

    # Najbližšie iné zásahy v tej istej kampani ohraničujú okná.
    others = sorted({d for cid in ids for d, _ in index.get(cid, []) if d != day})
    prev_days = [d for d in others if d < day]
    next_days = [d for d in others if d > day]
    shortest = WINDOW_LENGTHS[-1]
    avail_pre = (day - prev_days[-1]).days - 1 if prev_days else 10_000
    until_next = (next_days[0] - day).days - 1 if next_days else 10_000
    elapsed = (yesterday - day).days
    n = next((length for length in WINDOW_LENGTHS if length <= min(avail_pre, until_next, elapsed)), None)
    if n is None:
        cluster = None
        if avail_pre < shortest or until_next < shortest:
            # Blízky zásah: ak celý zhluk mení len túto páku, vyhodnotí sa ako jeden balík.
            cluster = cluster_of(day, ids, index)
            if pool is not None and iv["paka"] in BUNDLE_LEVERS and cluster["levers"] == [iv["paka"]]:
                bundled = evaluate_bundle(iv, cluster, known, daily, actions, index, today, lag_days, weeks,
                                          has_value, pool)
                if bundled is not None:
                    return bundled
        if avail_pre < shortest:
            why = (f"predošlý zásah ({levers_on(index, ids, prev_days[-1])}) bol {prev_days[-1].isoformat()}, "
                   f"len {days_text((day - prev_days[-1]).days)} pred zmenou")
        elif until_next < shortest:
            why = (f"ďalší zásah ({levers_on(index, ids, next_days[0])}) prišiel {next_days[0].isoformat()}, "
                   f"už {days_text((next_days[0] - day).days)} po zmene")
        else:
            why = f"po zmene je zatiaľ len {days_text(max(elapsed, 0))} dát"
        if cluster and len(cluster["levers"]) > 1:
            why += (f"; zásahy {cluster['start'].isoformat()} až {cluster['end'].isoformat()} menia rôzne páky "
                    f"({', '.join(lever_label(p) for p in cluster['levers'])}), ich efekt sa oddeliť nedá")
        return dict(result, skipped=why)

    return assess(iv, result, known, daily, actions, index, today, lag_days, weeks, has_value, n, 0)


def evaluate_bundle(iv: dict, cluster: dict, known: list[str], daily, actions, index, today: date, lag_days: int,
                    weeks: int, has_value: bool, pool: list[dict]) -> dict | None:
    """Balík rovnakej páky: zmeny zhluku vyhodnotené ako jedna, prvá hodnota pred → posledná po. Okno pred končí
    deň pred prvou zmenou, okno po začína deň po poslednej (assess s gap = posledný − prvý deň).
    None, keď zhluk nie je čistý balík (niektorý deň nemá zmenu tej istej páky v tých istých kampaniach)."""
    start, end = cluster["start"], cluster["end"]
    members = [p for p in pool if p["paka"] == iv["paka"] and p["ids"] == iv["ids"] and start <= p["day"] <= end]
    if [m["day"] for m in members] != cluster["days"]:
        return None
    first, last = members[0], members[-1]
    who = ", ".join(dict.fromkeys(m["who"] for m in members if m["who"]))
    via = ", ".join(dict.fromkeys(m["via"] for m in members if m["via"]))
    biv = dict(iv, day=start, before=first["before"], after=last["after"], who=who, via=via,
               edits=sum(m["edits"] for m in members))
    bundle = {"count": len(members), "days": [m["day"].isoformat() for m in members], "gap": (end - start).days,
              "steps": [[m["day"].isoformat(), m["before"], m["after"]] for m in members]}
    result = dict(biv, day=start.isoformat(), bundle=bundle)
    if biv["before"] == biv["after"]:
        return dict(result, skipped=f"balík sa vrátil na pôvodnú hodnotu ({num_text(biv['before'])}), "
                                    "niet čo porovnať")

    yesterday = today - timedelta(days=1)
    avail_pre = (start - cluster["prev"]).days - 1 if cluster["prev"] else 10_000
    until_next = (cluster["next"] - end).days - 1 if cluster["next"] else 10_000
    elapsed = (yesterday - end).days
    n = next((length for length in WINDOW_LENGTHS if length <= min(avail_pre, until_next, elapsed)), None)
    if n is None:
        shortest = WINDOW_LENGTHS[-1]
        if avail_pre < shortest:
            why = (f"predošlý zásah ({levers_on(index, iv['ids'], cluster['prev'])}) bol {cluster['prev'].isoformat()}, "
                   f"len {days_text((start - cluster['prev']).days)} pred prvou zmenou balíka")
        elif until_next < shortest:
            why = (f"ďalší zásah ({levers_on(index, iv['ids'], cluster['next'])}) prišiel {cluster['next'].isoformat()}, "
                   f"už {days_text((cluster['next'] - end).days)} po poslednej zmene balíka")
        else:
            why = f"po poslednej zmene balíka ({end.isoformat()}) je zatiaľ len {days_text(max(elapsed, 0))} dát"
        return dict(result, skipped=why)
    return assess(biv, result, known, daily, actions, index, today, lag_days, weeks, has_value, n, (end - start).days)


def bundle_member(iv: dict, res: dict, seen: dict) -> dict:
    """Balík sa vypíše raz (pri prvej zmene, ktorú beh vyhodnocuje); ostatné zmeny balíka naň len odkážu.
    `seen` = kľúč balíka → deň, pod ktorým je vyhodnotený (plní sa postupne v poradí zmien)."""
    b = res.get("bundle")
    if not b:
        return res
    key = (tuple(res["ids"]), res["paka"], b["days"][0], b["days"][-1])
    if key in seen:
        return dict(iv, day=iv["day"].isoformat(),
                    skipped=f"súčasť balíka {b['count']} zmien ({', '.join(b['days'])}), vyhodnotený spolu pod {seen[key]}")
    seen[key] = res["day"]
    return res


def feature_window(lag_days: int) -> int:
    """Dĺžka okna pre zapnutie funkcie: aspoň 4 týždne, alebo 3 konverzné cykly, ak sú dlhšie; vždy celé týždne."""
    return max(FEATURE_MIN_DAYS, -(-FEATURE_CYCLES * lag_days // 7) * 7)


def evaluate_feature(iv: dict, daily, actions, index, today: date, lag_days: int, weeks: int, has_value: bool,
                     n: int | None = None, learning: int = LEARNING_DAYS) -> dict:
    """Zapnutie alebo vypnutie funkcie: okno pred [deň−n, deň−1], učenie vynechané, okno po [deň+1+učenie, deň+učenie+n].
    Okno sa neskracuje: radšej nevyhodnotiť než porovnať učenie (audit 5. 11. 2026, nález 3)."""
    day, ids = iv["day"], iv["ids"]
    n = n or feature_window(lag_days)
    yesterday = today - timedelta(days=1)
    result = dict(iv, day=day.isoformat(), feature=True, learning=learning)
    known = [cid for cid in ids if cid in daily]
    if not known:
        return dict(result, skipped="kampaň v sledovanom období nemá žiadny výkon")
    others = sorted({d for cid in ids for d, _ in index.get(cid, []) if d != day})
    span = (day - timedelta(days=n), day + timedelta(days=learning + n))
    ready = day + timedelta(days=learning + n + 1)
    clash = [d for d in others if span[0] <= d <= span[1]]
    if clash:
        return dict(result, skipped=f"iný zásah v kampani {clash[0].isoformat()} je vnútri okien "
                                    f"{span[0].isoformat()} až {span[1].isoformat()} (pred {n} dní, učenie {learning}, "
                                    f"po {n}); efekt funkcie sa od neho nedá oddeliť")
    if span[1] > yesterday:
        return dict(result, skipped=f"po zmene je zatiaľ {days_text(max((yesterday - day).days, 0))} dát; vyhodnotenie "
                                    f"od {ready.isoformat()} (učenie {learning} dní + okno {n} dní)", ready=ready.isoformat())
    return assess(iv, result, known, daily, actions, index, today, lag_days, weeks, has_value, n, learning)


def assess(iv: dict, result: dict, known: list[str], daily, actions, index, today: date, lag_days: int, weeks: int,
           has_value: bool, n: int, gap: int) -> dict:
    """Porovnanie kampane, kontroly, účtu a bežného kolísania pre zvolené okná (gap = vynechané dni po zmene)."""
    day, ids = iv["day"], iv["ids"]
    treated = compare(daily, known, day, n, has_value, gap)
    if treated is None:
        return dict(result, skipped="kampaň v okne pred alebo po zmene nemala žiadne náklady")

    pre_start, post_end = day - timedelta(days=n), day + timedelta(days=gap + n)
    post_start = day + timedelta(days=1 + gap)
    ignore = {iv["paka"], iv.get("tag")} | FEATURE_COMPANIONS.get(iv["paka"], set())
    same_day = sorted({p for cid in ids for d, p in index.get(cid, []) if d == day and p not in ignore})

    # Kontrola: kampane mimo zásahu, ktoré v okne pred bežali a v celom rozsahu okien sa nemenili.
    rest = [cid for cid in daily if cid not in ids]
    control_ids = [cid for cid in rest
                   if not disturbed(index, [cid], pre_start, post_end)
                   and window_sum(daily, [cid], pre_start, day - timedelta(days=1))["cost"] > 0]
    control = compare(daily, control_ids, day, n, has_value, gap) if control_ids else None
    account = compare(daily, list(daily), day, n, has_value, gap)

    # Minulé porovnania: rovnaké okná posunuté o celé týždne dozadu tak, aby nezasahovali do dňa zmeny.
    first_k = -(-(n + gap + 1) // 7)
    hist = {"treated": defaultdict(list), "account": defaultdict(list), "did": defaultdict(list)}
    for k in range(first_k, weeks + 1):
        p_day = day - timedelta(days=7 * k)
        if disturbed(index, ids, p_day - timedelta(days=n), p_day + timedelta(days=gap + n)):
            continue
        p_treated = compare(daily, known, p_day, n, has_value, gap)
        if p_treated is None:
            continue
        p_account = compare(daily, list(daily), p_day, n, has_value, gap)
        p_control = compare(daily, control_ids, p_day, n, has_value, gap) if control_ids else None
        for m, v in p_treated["delta"].items():
            hist["treated"][m].append(v)
            if p_control:
                hist["did"][m].append(did(v, p_control["delta"].get(m)))
        if p_account:
            for m, v in p_account["delta"].items():
                hist["account"][m].append(v)

    out = dict(result, n=n,
               pre=[pre_start.isoformat(), (day - timedelta(days=1)).isoformat()],
               post=[post_start.isoformat(), post_end.isoformat()],
               preliminary=post_end > today - timedelta(days=lag_days),
               same_day=same_day, treated=treated, account=account,
               measurement=measurement_change(actions, (pre_start, day - timedelta(days=1)), (post_start, post_end)),
               outliers=[dict(o, window=label) for label, o in (
                   ("pred", dominant_day(daily, known, pre_start, day - timedelta(days=1))),
                   ("po", dominant_day(daily, known, post_start, post_end))) if o] if has_value else [],
               bands={g: {m: band(v) for m, v in hist[g].items()} for g in hist},
               control=None)
    if iv["paka"] == "rozpocet":
        out["utilization"] = {"pre": treated["pre"]["cost"] / n / iv["before"] if iv["before"] else None,
                              "post": treated["post"]["cost"] / n / iv["after"] if iv["after"] else None,
                              "pre_daily": treated["pre"]["cost"] / n, "post_daily": treated["post"]["cost"] / n}
    if control:
        out["control"] = dict(control, campaigns=len(control_ids), ids=control_ids,
                              enough=control["pre"]["conv"] >= CONTROL_MIN_CONV,
                              did={m: did(treated["delta"].get(m), control["delta"].get(m))
                                   for m in ("cost", "conv", "value")},
                              # Rovnaká kontrola jedného dňa ako pri kampani, na súčte kontroly (1. 12. 2026).
                              outliers=[dict(o, window=label) for label, o in (
                                  ("pred", control_dominant_day(daily, control_ids, pre_start, day - timedelta(days=1))),
                                  ("po", control_dominant_day(daily, control_ids, post_start, post_end))) if o]
                              if has_value else [])
    return out


def control_dominant_day(daily, control_ids: list[str], start: date, end: date) -> dict | None:
    """Jeden deň, ktorý tvorí väčšinu hodnoty konverzií kontroly v okne, aj s kampaňou, ktorá ho tvorí najviac.
    Jeden výnimočný deň brandu v kontrole vie sám vyrobiť celý rozdiel v riadku „oproti kontrole“."""
    o = dominant_day(daily, control_ids, start, end)
    if o is None:
        return None
    d = date.fromisoformat(o["day"])
    top = max(control_ids, key=lambda cid: daily.get(cid, {}).get(d, {}).get("value", 0.0))
    top_value = daily.get(top, {}).get(d, {}).get("value", 0.0)
    return dict(o, campaign_id=top, campaign_share=top_value / o["value"] if o["value"] else None)


def observed(res: dict, has_value: bool) -> dict | None:
    """Nameraná odozva jednej vyhodnotenej zmeny, prepočítaná aj na +10 % páky. None pri nevyhodnotenej zmene."""
    if "skipped" in res or res.get("feature"):
        return None   # zapnutie funkcie nemá „+10 % páky“, prevodový pomer sa z neho nepočíta
    key = "value" if has_value else "conv"
    change = rel(res["after"], res["before"])
    cost, gain = res["treated"]["delta"].get("cost"), res["treated"]["delta"].get(key)
    why_not = []
    if res.get("bundle"):
        # Balík (97 → 50 → 140) nie je jedna zmena o X %: odozva miesi dva kroky a dni medzi nimi vypadli. Do
        # prevodového pomeru (a do „vlastnej skúsenosti“ v budget_advisor.py, ktorá berie len použiteľné) ho
        # nepúšťame, kým sa na viacerých balíkoch neoverí, že sa správa ako samostatná zmena (1. 12. 2026).
        why_not.append(f"balík {res['bundle']['count']} zmien, do pomeru až po overení")
    if res["measurement"]:
        why_not.append("zmena merania")
    if res["outliers"]:
        why_not.append("jeden deň tvorí väčšinu hodnoty")
    if res["preliminary"]:
        why_not.append("konverzie ešte dobiehajú")
    if res["same_day"]:
        why_not.append("súbežná zmena: " + ", ".join(res["same_day"]))

    def elasticity(delta: float | None) -> float | None:
        # Sklon v logaritmoch: o koľko % sa pohol výsledok na 1 % páky.
        if change in (None, 0) or delta is None or 1 + delta <= 0 or 1 + change <= 0:
            return None
        return math.log(1 + delta) / math.log(1 + change)

    band = res["bands"]["treated"].get(key)
    return {"day": res["day"], "ids": res["ids"], "campaign": res["campaign"], "paka": res["paka"],
            "before": res["before"], "after": res["after"], "unit": res["unit"], "change": change,
            "cost": cost, "gain": gain, "weight": res["treated"]["pre"]["cost"],
            "gain_in_band": None if band is None or gain is None else band["low"] <= gain <= band["high"],
            "eps_cost": elasticity(cost), "eps_gain": elasticity(gain),
            "usable": not why_not, "why_not": why_not}


def per10(eps: float | None) -> float | None:
    """Odozva na +10 % páky pri danom sklone."""
    return None if eps is None else 1.10 ** eps - 1


def pooled(observations: list[dict], paka: str) -> dict:
    """Spoločný prevodový pomer páky: priemer sklonov vážený nákladmi okna pred. Až od POOL_MIN zmien."""
    usable = [o for o in observations if o["paka"] == paka and o["usable"] and o["eps_gain"] is not None
              and o["eps_cost"] is not None]
    out = {"paka": paka, "usable": len(usable), "all": sum(1 for o in observations if o["paka"] == paka)}
    weight = sum(o["weight"] for o in usable)
    if len(usable) >= POOL_MIN and weight:
        out["cost_per10"] = per10(sum(o["eps_cost"] * o["weight"] for o in usable) / weight)
        out["gain_per10"] = per10(sum(o["eps_gain"] * o["weight"] for o in usable) / weight)
        out["gain_range"] = [per10(min(o["eps_gain"] for o in usable)), per10(max(o["eps_gain"] for o in usable))]
    return out


def value_metric(account: dict, value: float, cost: float, override: str = "auto") -> tuple[bool, str]:
    """Hodnotiť účet cez hodnotu konverzií a ROAS (True), alebo cez počet konverzií a cenu za konverziu (False)?

    Poradie: prepínač --metric, potom pole `metric` účtu v operations/daily-check-config.json ("value" pre
    e-shop, "conv" pre lead gen), až nakoniec odhad z dát: účet, ktorý za okno zarobil viac, než minul, berieme
    ako e-shop. Odhad sa mýli pri e-shope so slabým obdobím (ROAS pod 100 %) aj pri lead gene s ocenenými
    dopytmi, preto má sledovaný účet metriku mať v konfigurácii. Používajú ju aj budget_advisor.py,
    search_structure.py a keyword_monitor.py. Vracia (has_value, odkiaľ rozhodnutie je)."""
    if override in ("value", "conv"):
        return override == "value", "prepínač --metric"
    if account.get("metric") in ("value", "conv"):
        return account["metric"] == "value", "konfigurácia účtu"
    return value > cost, ("odhad z dát, hodnota konverzií " + ("prevyšuje" if value > cost else "neprevyšuje")
                          + " náklady; nastav `metric` v daily-check-config.json")


def margin_setup(account: dict, margin: float | None = None, value_vat: float | None = None,
                 returns: float | None = None) -> dict:
    """Marža a DPH v hodnote konverzií. Prepínače majú prednosť pred poľami `margin` a `value_vat` účtu
    v daily-check-config.json. Maržu berie ako podiel (0,6) aj v percentách (60). `value_vat` je 1 + sadzba DPH,
    ak sú hodnoty konverzií s DPH (1,23); bez neho sa predpokladá hodnota bez DPH a výstup to povie.

    Vratky sú podiel hodnoty objednávok, ktoré sa stornujú alebo vrátia: pole `returns` účtu 0,1 alebo 10, argument
    `returns` (prepínač `--returns`) vždy v percentách, takže 0,5 je pol percenta, nie polovica. Reklama
    je zaplatená aj za ne, marža z nich nie je. Vo vzorcoch je preto `vat` deliteľ DPH ÷ (1 − vratky); sadzba
    DPH na výpis je `vat_rate`."""
    def share(x: float | None) -> float | None:
        if x is None:
            return None
        x = x / 100 if x > 1 else x
        if not 0 < x < 1:
            raise ValueError(f"marža musí byť medzi 0 a 100 %, zadané {x}")
        return x

    m = share(margin if margin is not None else account.get("margin"))
    vat = value_vat if value_vat is not None else account.get("value_vat")
    if vat is not None and not 1 <= vat < 2:
        raise ValueError(f"value_vat je 1 + sadzba DPH (napr. 1,23), zadané {vat}")
    if returns is not None and not 0 <= returns < 95:
        raise ValueError(f"--returns je podiel vratiek v percentách, 0 až 95, zadané {returns}")
    back = returns / 100 if returns is not None else returns_share(account.get("returns"))
    return {"margin": m, "returns": back, "vat_rate": vat or 1.0,
            "margin_source": None if m is None else ("prepínač --margin" if margin is not None else "konfigurácia účtu"),
            "vat": (vat or 1.0) / (1 - back), "vat_known": vat is not None,
            "vat_source": None if vat is None else ("prepínač --value-vat" if value_vat is not None else "konfigurácia účtu")}


def returns_share(x: float | None) -> float:
    """Podiel stornovaných a vrátených objednávok na hodnote: 0,1 aj 10 (%) → 0,1; nezadané → 0."""
    x = x or 0.0
    x = x / 100 if x >= 1 else x
    if not 0 <= x < 0.95:
        raise ValueError(f"podiel vratiek musí byť medzi 0 a 95 %, zadané {x}")
    return x


def value_divisor(account: dict) -> float:
    """Čím vydeliť hodnotu konverzií, aby ostala hodnota bez DPH z objednávok, ktoré sa nevrátili."""
    return (account.get("value_vat") or 1.0) / (1 - returns_share(account.get("returns")))


def returns_text(minfo: dict) -> str:
    """„, vratky a storná 10 %“ do viet o bode zvratu; prázdne, keď nie sú zadané."""
    if not minfo.get("returns"):
        return ""
    share = f"{minfo['returns'] * 100:.1f}".removesuffix(".0").replace(".", ",")
    return f", vratky a storná {share} %"


def breakeven_roas(margin: float, vat: float = 1.0) -> float:
    """ROAS (násobok), pri ktorom je zisk po reklame nula: DPH v hodnote ÷ marža (100 ÷ marža v %)."""
    return vat / margin


def profit_after_ads(value: float, cost: float, margin: float, vat: float = 1.0) -> float:
    """Zisk po reklame = hodnota konverzií bez DPH × marža − náklady na reklamu."""
    return value / vat * margin - cost


def required_spend_growth(roas_before: float, roas_after: float, margin: float, vat: float = 1.0) -> float | None:
    """O koľko sa musí zmeniť útrata, aby zisk po reklame pri ROAS `roas_after` ostal ako pri `roas_before`:
    (R₁ × m − 1) ÷ (R₂ × m − 1) − 1, kde m = marža ÷ DPH. Kladné pri znížení cieľa (útrata musí narásť),
    záporné pri zvýšení (útrata smie klesnúť). None, ak je ROAS po zmene na bode zvratu alebo pod ním (zisk
    nevráti žiadna útrata), alebo ak bol pod ním už pred zmenou (niet čo udržať)."""
    m = margin / vat
    before, after = roas_before * m - 1, roas_after * m - 1
    if before <= 0 or after <= 0:
        return None
    return before / after - 1


def margin_threshold(d_cost: float, d_value: float, vat: float = 1.0) -> dict:
    """Pri akej marži zmena zvýšila zisk po reklame. Zisk rastie, keď marža ÷ DPH × Δhodnota > Δnáklady.
    kind: "above" (zisk vzrástol pri marži nad `margin`), "below" (pri marži pod `margin`), "always", "never"."""
    if d_value > 0:
        if d_cost <= 0:
            return {"kind": "always"}
        m = vat * d_cost / d_value
        return {"kind": "above", "margin": m} if m < 1 else {"kind": "never"}
    if d_value < 0:
        if d_cost >= 0:
            return {"kind": "never"}
        m = vat * d_cost / d_value
        return {"kind": "below", "margin": m} if m < 1 else {"kind": "always"}
    return {"kind": "always" if d_cost < 0 else "never"}


def target_roas(res: dict) -> float:
    """Cieľ tROAS po zmene ako násobok (archív ho ukladá v percentách)."""
    return res["after"] / 100 if res["unit"] == "%" else res["after"]


def profit_view(res: dict, minfo: dict) -> dict | None:
    """Zisk po reklame vyhodnotenej zmeny: pred a po, oproti kontrole, a pri zmene tROAS potrebný rast útraty.
    None pri nevyhodnotenej zmene a pri zmene merania (hodnota sa medzi oknami porovnať nedá)."""
    if "skipped" in res or res.get("measurement"):
        return None
    pre, post = res["treated"]["pre"], res["treated"]["post"]
    m, vat = minfo["margin"], minfo["vat"]
    out: dict = {"threshold": margin_threshold(post["cost"] - pre["cost"], post["value"] - pre["value"], vat),
                 "caveats": (["jeden deň tvorí väčšinu hodnoty okna"] if res.get("outliers") else [])
                 + (["konverzie po zmene ešte dobiehajú"] if res.get("preliminary") else [])}
    is_troas = res["paka"] == "troas" and pre["eff"]
    if is_troas:
        out["roas_before"], out["target_after"] = pre["eff"], target_roas(res)
        out["cost_growth"] = res["treated"]["delta"].get("cost")
        out["zero_margin"] = vat / out["target_after"]          # pri tejto marži je nový cieľ na nule
    if m is None:
        return out
    out["pre"] = profit_after_ads(pre["value"], pre["cost"], m, vat)
    out["post"] = profit_after_ads(post["value"], post["cost"], m, vat)
    out["delta"] = rel(out["post"], out["pre"]) if out["pre"] > 0 else None
    ctrl = res.get("control")
    if ctrl and ctrl["enough"] and ctrl.get("outliers"):
        # Hodnota kontroly stojí na jednom dni: „čo by kampaň zarobila ako kontrola“ by z neho len odvodila.
        out["control_note"] = "porovnanie s kontrolou vynechané, kontrola stojí na jednom dni (" + ", ".join(
            o["day"] for o in ctrl["outliers"]) + ")"
    elif ctrl and ctrl["enough"]:
        # Čo by kampaň zarobila, keby sa jej náklady a hodnota pohli ako v kontrole.
        expected = profit_after_ads(pre["value"] * (1 + (ctrl["delta"].get("value") or 0)),
                                    pre["cost"] * (1 + (ctrl["delta"].get("cost") or 0)), m, vat)
        out["expected"], out["vs_control"] = expected, out["post"] - expected
    if is_troas:
        out["needed_growth"] = required_spend_growth(out["roas_before"], out["target_after"], m, vat)
    return out


def margin_header(minfo: dict) -> str:
    """Veta do hlavičky: z akej marže a DPH sa ráta zisk po reklame (používa aj budget_advisor.py)."""
    vat = (f"hodnota konverzií s DPH {sk_num(minfo['vat_rate'], 2)} ({minfo['vat_source']})" if minfo["vat_known"] else
           "hodnota konverzií sa berie ako bez DPH (`value_vat` nie je zadané)") + returns_text(minfo)
    if minfo["margin"] is None:
        return (f"Marža nie je zadaná (--margin alebo `margin` účtu v konfigurácii): zisk po reklame sa vyčísli len "
                f"ako hraničná marža; {vat}.")
    return (f"Marža {minfo['margin'] * 100:.0f} % ({minfo['margin_source']}), {vat} → bod zvratu ROAS "
            f"{breakeven_roas(minfo['margin'], minfo['vat']) * 100:.0f} %. Zisk po reklame = hodnota bez DPH{' a vratiek' if minfo['returns'] else ''} × marža − náklady."
            + ("" if minfo["returns"] else " Vratky a storná nie sú zadané (pole `returns`), bod zvratu ich neráta."))


def threshold_text(t: dict) -> str:
    """Veta o hraničnej marži zmeny (bez známej marže účtu)."""
    if t["kind"] == "always":
        return "zisk po reklame sa zlepšil pri akejkoľvek marži"
    if t["kind"] == "never":
        return "zisk po reklame klesol pri akejkoľvek marži"
    word = "nad" if t["kind"] == "above" else "pod"
    return f"zisk po reklame sa zlepšil, len ak je marža {word} {t['margin'] * 100:.0f} %"


def profit_lines(pv: dict | None, minfo: dict, currency: str, n: int) -> list[str]:
    """Riadky o zisku po reklame do výpisu jednej zmeny."""
    if pv is None:
        return []
    m, vat = minfo["margin"], minfo["vat"]
    vat_note = (f"hodnota s DPH ÷ {sk_num(minfo['vat_rate'], 2)}" if minfo["vat_known"] else
                "predpoklad: hodnota konverzií bez DPH (inak `value_vat` v konfigurácii alebo --value-vat)") + returns_text(minfo)
    lines = [""]
    if m is None:
        lines.append(f"**Zisk po reklame:** marža nie je zadaná; {threshold_text(pv['threshold'])} ({vat_note}). "
                     "Maržu zadaj cez --margin alebo pole `margin` účtu v konfigurácii.")
    else:
        def money(x: float) -> str:
            return sk_num(x).replace("-", "−")
        line = (f"**Zisk po reklame** (marža {m * 100:.0f} %, bod zvratu ROAS {breakeven_roas(m, vat) * 100:.0f} %, "
                f"{vat_note}): pred {money(pv['pre'])} {currency}, po {money(pv['post'])} {currency} "
                f"({sk_pct(pv['delta']) if pv['delta'] is not None else 'pred zmenou bez zisku'}), "
                f"denne {money(pv['pre'] / n)} → {money(pv['post'] / n)} {currency}")
        if "vs_control" in pv:
            line += (f"; ak by sa kampaň hýbala ako kontrola, zarobila by {money(pv['expected'])} {currency}, "
                     f"rozdiel {'+' if pv['vs_control'] >= 0 else '−'}{money(abs(pv['vs_control']))} {currency}")
        elif pv.get("control_note"):
            line += f"; {pv['control_note']}"
        lines.append(line + ".")
    if pv.get("caveats"):
        lines.append("Zisk stojí na rovnakej hodnote konverzií ako tabuľka: " + "; ".join(pv["caveats"]) + ".")
    if "roas_before" in pv:
        head = (f"**Bod zvratu zmeny tROAS:** ROAS pred zmenou {pv['roas_before'] * 100:.0f} %, nový cieľ "
                f"{pv['target_after'] * 100:.0f} %")
        growth = sk_pct(pv["cost_growth"])
        if m is None:
            grid = [(g, required_spend_growth(pv["roas_before"], pv["target_after"], g, vat)) for g in MARGIN_GRID]
            grid_text = ", ".join(f"pri {g * 100:.0f} % {sk_pct(x)}" for g, x in grid if x is not None)
            lines.append(f"{head}; nový cieľ je na nule pri marži {pv['zero_margin'] * 100:.0f} %. Potrebná zmena "
                         f"útraty na rovnaký zisk {grid_text or '—'}; útrata sa zmenila o {growth}.")
        elif pv["needed_growth"] is None and pv["roas_before"] <= breakeven_roas(m, vat):
            lines.append(f"{head}: kampaň bola pod bodom zvratu už pred zmenou, zisk na udržanie nemala; útrata "
                         f"sa zmenila o {growth}.")
        elif pv["needed_growth"] is None:
            lines.append(f"{head}: nový cieľ je na bode zvratu alebo pod ním, zisk nevráti žiadna útrata; útrata "
                         f"sa zmenila o {growth}.")
        else:
            need = pv["needed_growth"]
            verb = "musela narásť aspoň o" if need >= 0 else "smela klesnúť najviac o"
            lines.append(f"{head}: na rovnaký zisk útrata {verb} {sk_pct(abs(need)).lstrip('+')}, zmenila sa o {growth}.")
    return lines


def settled_lag_days(lag: dict[int, float]) -> int | None:
    """Horná hranica košíka, v ktorom dobehlo LAG_SHARE konverzií; aspoň 1 deň. None, keď konverzií nie je dosť."""
    total = sum(lag.values())
    if total < LAG_MIN_CONV:
        return None
    running = 0.0
    for days in sorted(lag):
        running += lag[days]
        if running / total >= LAG_SHARE:
            return max(1, days)
    return max(1, max(lag))


def fetch_lag(ga, customer_id: str, today: date, prefix: str | None) -> dict[int, float]:
    """Konverzie podľa oneskorenia z dozretých klikov. Rešpektuje `campaign_prefix` zdieľaného účtu."""
    start, end = today - timedelta(days=LAG_TO_DAYS), today - timedelta(days=LAG_FROM_DAYS)
    lag: dict[int, float] = defaultdict(float)
    for r in ga.search(customer_id=customer_id, query=f"""
            SELECT campaign.name, segments.conversion_lag_bucket, metrics.conversions FROM campaign
            WHERE segments.date BETWEEN '{start}' AND '{end}' AND metrics.conversions > 0"""):
        if prefix and not r.campaign.name.startswith(prefix):
            continue
        days = LAG_BUCKET_DAYS.get(r.segments.conversion_lag_bucket.name)
        if days is not None:
            lag[days] += r.metrics.conversions
    return dict(lag)


def resolve_lag(ga, customer_id: str, today: date, prefix: str | None, explicit: int | None) -> tuple[int, str]:
    """Koľko dní konverzie dobiehajú a veta do hlavičky, odkiaľ číslo je."""
    if explicit is not None:
        return explicit, f"{explicit} dní (zadané --lag-days)"
    lag = fetch_lag(ga, customer_id, today, prefix)
    days = settled_lag_days(lag)
    if days is None:
        return LAG_DEFAULT, f"{LAG_DEFAULT} dní (predvolené, účet má pod {LAG_MIN_CONV} konverzií z klikov spred {LAG_FROM_DAYS}–{LAG_TO_DAYS} dní)"
    return days, f"{days} dní ({LAG_SHARE * 100:.0f} % z {sum(lag.values()):.0f} konverzií z klikov spred {LAG_FROM_DAYS}–{LAG_TO_DAYS} dní)"


def metric_text(has_value: bool, source: str) -> str:
    """Veta do hlavičky výstupu: cez čo sa hodnotí a kto o tom rozhodol."""
    return ("hodnotu konverzií a ROAS" if has_value else "počet konverzií a cenu za konverziu") + f" ({source})"


def analyze(client: str, account: dict, ga, levers: set[str], since: date | None, lag_days: int | None, weeks: int,
            metric: str, today: date, manual: list[dict] | None = None, window: int = MANUAL_WINDOW,
            learning: int = 0) -> dict:
    """Vyhodnotí zmeny klienta z archívu a ručne zadané zmeny (`manual`, z manual_change). Používa ju main() aj
    scripts/budget_advisor.py. lag_days None = z dát účtu."""
    rows = read_archive(client)
    found = interventions(rows, levers, since) + list(manual or [])
    found.sort(key=lambda iv: iv["day"])
    customer_id = account["customer_id"]
    currency = next(iter(ga.search(
        customer_id=customer_id, query="SELECT customer.currency_code FROM customer"))).customer.currency_code
    if not found:
        return {"results": [], "observations": [], "has_value": None, "metric_source": None, "currency": currency,
                "names": {}}
    lag_days, lag_source = resolve_lag(ga, customer_id, today, account.get("campaign_prefix"), lag_days)
    first = min(iv["day"] for iv in found)
    longest = max([feature_window(lag_days) if any(iv["paka"] in FEATURE_LEVERS and iv["paka"] not in (MANUAL, "strategia")
                                                    for iv in found) else WINDOW_LENGTHS[0]]
                  + [STRATEGY_WINDOW + LEARNING_DAYS for iv in found if iv["paka"] == "strategia"]
                  + [window + learning for iv in found if iv["paka"] == MANUAL])
    start = first - timedelta(days=7 * weeks + longest + 1)
    daily, names = fetch_daily(ga, customer_id, start, today - timedelta(days=1), account.get("campaign_prefix"))
    # E-shop hodnotíme cez hodnotu konverzií a ROAS, lead gen cez počet konverzií a cenu za konverziu.
    total_cost = sum(m["cost"] for series in daily.values() for m in series.values())
    total_value = sum(m["value"] for series in daily.values() for m in series.values())
    has_value, metric_source = value_metric(account, total_value, total_cost, metric)
    actions = fetch_actions(ga, customer_id, first - timedelta(days=longest + 1),
                            today - timedelta(days=1), account.get("campaign_prefix"))
    index = disturbance_index(rows)
    # Ručné zmeny: najprv kampane, potom do spoločného indexu zásahov, aby sa navzájom videli v oknách aj v kontrole
    # a pri bežnom kolísaní (kontrola 20. 11. 2026, nález 5).
    found = [resolve_manual(iv, names) if iv["paka"] == MANUAL else iv for iv in found]
    add_manual_to_index(found, index)
    # Všetky zmeny číselných pák bez --since: balík môže začať pred --since a jeho prvá hodnota je potrebná.
    pool = interventions(rows, BUNDLE_LEVERS, None)
    seen_bundles: dict = {}
    results = []
    for iv in found:
        if iv["paka"] == MANUAL:
            if not iv["ids"]:
                results.append(dict(iv, day=iv["day"].isoformat(), feature=True,
                                    skipped=f"žiadna kampaň s „{iv['match']}“ v názve nemala v období výkon"))
                continue
            results.append(evaluate_feature(iv, daily, actions, index, today, lag_days, weeks, has_value,
                                            n=window, learning=learning))
        elif iv["paka"] == "strategia":
            results.append(evaluate_feature(iv, daily, actions, index, today, lag_days, weeks, has_value,
                                            n=STRATEGY_WINDOW))
        elif iv["paka"] in FEATURE_LEVERS:
            results.append(evaluate_feature(iv, daily, actions, index, today, lag_days, weeks, has_value))
        else:
            results.append(bundle_member(iv, evaluate(iv, daily, actions, index, today, lag_days, weeks, has_value,
                                                      pool=pool), seen_bundles))
    brand_ids = brand_campaign_ids(client, account, names)
    for r in results:
        if r.get("control") and brand_ids is not None:
            r["control"]["brand"] = control_brand(daily, r["control"]["ids"], brand_ids, names,
                                                  date.fromisoformat(r["pre"][0]), date.fromisoformat(r["pre"][1]))
    observations = [o for o in (observed(r, has_value) for r in results) if o]
    return {"results": results, "observations": observations, "has_value": has_value,
            "metric_source": metric_source, "currency": currency, "names": names, "lag_source": lag_source}


def brand_campaign_ids(client: str, account: dict, names: dict[str, str]) -> set[str] | None:
    """Brandové kampane účtu podľa spoločného pravidla (`is_brand_campaign` v landing_page_priority.py: „brand“
    alebo značka v názve, „nonbrand“ nie). Značka z poľa `brand` účtu, inak z keyword-monitor-config.json.
    None, keď sa pravidlo nedá načítať (výstup potom podiel brandu neuvedie)."""
    try:
        # Až tu, nie hore: landing_page_priority importuje budget_advisor, ten importuje tento skript.
        from landing_page_priority import is_brand_campaign
    except Exception:   # noqa: BLE001  podiel brandu je doplnok, beh nesmie zastaviť
        return None
    terms = list(account.get("brand") or [])
    if not terms:
        try:
            kw = json.loads(KW_CONFIG_PATH.read_text(encoding="utf-8"))
            terms = list(kw.get("clients", {}).get(client, {}).get("brand") or [])
        except (OSError, ValueError, AttributeError):
            terms = []
    return {cid for cid, name in names.items() if is_brand_campaign(name, terms)}


def control_brand(daily, control_ids: list[str], brand_ids: set[str], names: dict[str, str],
                  start: date, end: date) -> dict:
    """Brandové kampane v kontrole a ich podiel na nákladoch kontroly v okne pred. Brand sa z kontroly nevyraďuje
    (na histórii verdikt nezmenil ani raz a pri účte s brandom vo väčšine kampaní by vylúčenie kontrolu zmazalo);
    len sa uvedie."""
    in_control = [cid for cid in control_ids if cid in brand_ids]
    total = window_sum(daily, control_ids, start, end)["cost"]
    brand = window_sum(daily, in_control, start, end)["cost"]
    return {"campaigns": [names.get(cid, cid) for cid in in_control],
            "cost_share": brand / total if total else None}


def render_observations(observations: list[dict], has_value: bool) -> str:
    """Tabuľka nameraných odoziev a spoločný odhad po pákach."""
    gain_name = "hodnota" if has_value else "konverzie"
    label = {"rozpocet": "rozpočet", "troas": "tROAS", "tcpa": "tCPA"}
    lines = [f"| Zmena | Páka | Náklady | {gain_name.capitalize()} | Na +10 % páky: náklady | Na +10 % páky: {gain_name} | Použiteľné |",
             "|---|---|---:|---:|---:|---:|---|"]
    for o in observations:
        band = "" if o["gain_in_band"] is None else (" (v pásme)" if o["gain_in_band"] else " (mimo pásma)")
        usable = "áno" if o["usable"] else "nie: " + "; ".join(o["why_not"])
        lines.append(f"| {o['day']} · {o['campaign'].replace('|', chr(92) + '|')} | {label.get(o['paka'], o['paka'])} "
                     f"{sk_pct(o['change'])} | {sk_pct(o['cost'])} | {sk_pct(o['gain'])}{band} "
                     f"| {sk_pct(per10(o['eps_cost']))} | {sk_pct(per10(o['eps_gain']))} | {usable} |")
    for paka in sorted({o["paka"] for o in observations}):
        pool = pooled(observations, paka)
        name = label.get(paka, paka)
        if "gain_per10" in pool:
            lines.append(f"\n**Spoločný odhad, {name}** ({pool['usable']} použiteľných zmien): +10 % páky → náklady "
                         f"{sk_pct(pool['cost_per10'])}, {gain_name} {sk_pct(pool['gain_per10'])} "
                         f"(jednotlivé zmeny {sk_pct(pool['gain_range'][0])} až {sk_pct(pool['gain_range'][1])}).")
        else:
            lines.append(f"\n**{name.capitalize()}:** použiteľných zmien {pool['usable']} z {pool['all']}. Na spoločný "
                         f"odhad ich treba aspoň {POOL_MIN}; dovtedy sú to jednotlivé pozorovania, nie pravidlo.")
    return "\n".join(lines)


# ---------- výpis ----------

def sk_num(x: float | None, decimals: int = 0) -> str:
    if x is None:
        return "—"
    return f"{x:,.{decimals}f}".replace(",", " ").replace(".", ",")


def sk_pct(x: float | None) -> str:
    if x is None:
        return "—"
    if round(x * 100) == 0:
        return "0 %"        # bez „+0 %“ a „−0 %“
    return f"{x * 100:+.0f} %".replace("-", "−")


def band_text(b: dict | None, delta: float | None) -> tuple[str, str]:
    if b is None:
        return "málo histórie", ""
    text = f"{sk_pct(b['low'])} až {sk_pct(b['high'])} ({b['kind']}, n={b['n']})"
    if delta is None:
        return text, ""
    return text, "mimo pásma" if delta < b["low"] or delta > b["high"] else "v pásme"


def render(res: dict, names: dict, has_value: bool, currency: str, minfo: dict | None = None) -> str:
    label = {"rozpocet": "rozpočet", "troas": "tROAS", "tcpa": "tCPA", **FEATURE_LEVERS}.get(res["paka"], res["paka"])
    if res["paka"] == MANUAL:
        head = f"### {res['day']} · {res['campaign']} · {res['after']} (zadané ručne)"
    elif res["paka"] in TEXT_LEVERS:
        head = f"### {res['day']} · {res['campaign']} · {label}: {res['before'] or '—'} → {res['after'] or '—'}"
    elif res["paka"] in FEATURE_LEVERS:
        head = f"### {res['day']} · {res['campaign']} · {'zapnutie' if res['after'] else 'vypnutie'}: {label}"
    else:
        change = rel(res["after"], res["before"])
        head = (f"### {res['day']} · {res['campaign']} · {label} {num_text(res['before'])} → "
                f"{num_text(res['after'])} {res['unit']} ({sk_pct(change)})")
    bundle = res.get("bundle")
    if bundle:
        head += f" · balík {bundle['count']} zmien ({', '.join(bundle['days'])})"
        who = f"Autor: {res['who'] or '—'} · {res['via']}"
    else:
        who = f"Autor: {res['who'] or '—'} · {res['via']}" + (f" · {res['edits']} úpravy v ten deň" if res["edits"] > 1 else "")
    steps = ("Kroky balíka: " + ", ".join(f"{d} {num_text(b)} → {num_text(a)}" for d, b, a in bundle["steps"])
             + ". Okno pred končí pred prvou zmenou, okno po začína po poslednej; dni medzi nimi sa nepočítajú."
             if bundle else None)
    if "skipped" in res:
        return f"{head}\n{who}\n" + (f"{steps}\n" if steps else "") + f"**Nevyhodnotené:** {res['skipped']}.\n"

    learning = (f", učenie {res['learning']} dní po zmene vynechané" if res.get("learning") else "")
    lines = [head, who] + ([steps] if steps else []) + [
             f"Okná {res['n']} dní: pred {res['pre'][0]} až {res['pre'][1]}, po {res['post'][0]} až {res['post'][1]}{learning}"
             + (" · **predbežné, konverzie posledných dní ešte dobiehajú**" if res["preliminary"] else "")]
    if res.get("utilization"):
        u = res["utilization"]
        lines.append(f"Čerpanie rozpočtu: pred {sk_pct(u['pre']).replace('+', '')} "
                     f"({sk_num(u['pre_daily'], 1)} z {sk_num(res['before'], 1)} {currency}/deň), "
                     f"po {sk_pct(u['post']).replace('+', '')} "
                     f"({sk_num(u['post_daily'], 1)} z {sk_num(res['after'], 1)} {currency}/deň)")
    if res["same_day"]:
        lines.append(f"**Súbežné zmeny v tej istej kampani v ten deň:** {', '.join(res['same_day'])} "
                     "(efekt sa nedá pripísať jednej z nich)")
    if res["measurement"]:
        def mix(items: list) -> str:
            return ", ".join(f"{name} {share * 100:.0f} %" for name, share in items) or "žiadne konverzie"
        m = res["measurement"]
        lines.append(f"**ZMENA MERANIA medzi oknami** (akcia len v jednom z nich: {', '.join(m['actions'])}). "
                     f"Pred: {mix(m['pre'])}. Po: {mix(m['post'])}. "
                     "Konverzie, hodnota a ROAS/CPA sa medzi oknami porovnať nedajú; platia len náklady a kliknutia.")

    for o in res["outliers"]:
        lines.append(f"**JEDEN DEŇ tvorí {o['share'] * 100:.0f} % hodnoty konverzií kampane v okne {o['window']}** "
                     f"({o['day']}: {sk_num(o['value'])} {currency}). Hodnota a ROAS stoja na jednej objednávke "
                     "alebo na chybne poslanej hodnote; over ju v e-shope.")
    ctrl_outliers = (res["control"] or {}).get("outliers") or []
    for o in ctrl_outliers:
        top = names.get(o["campaign_id"], o["campaign_id"])
        share = f", z toho {top} {o['campaign_share'] * 100:.0f} %" if o.get("campaign_share") is not None else ""
        lines.append(f"**KONTROLA: JEDEN DEŇ {o['day']} tvorí {o['share'] * 100:.0f} % hodnoty konverzií kontroly "
                     f"v okne {o['window']}** ({sk_num(o['value'])} {currency}{share}). Riadok „Kampaň oproti "
                     "kontrole“ pre hodnotu stojí na tomto dni a na porovnanie sa nepoužíva.")

    eff_name = "ROAS" if has_value else "cena za konverziu"
    rows_def = [("cost", "náklady", 0), ("conv", "konverzie", 1)]
    rows_def += [("value", "hodnota konverzií", 0)] if has_value else [("clicks", "kliknutia", 0)]
    rows_def += [("eff", eff_name, 2)]
    table = ["", "| | Pred | Po | Zmena | Bežné kolísanie | |", "|---|---:|---:|---:|---|---|"]

    broken = bool(res["measurement"])   # zmena merania: konverzie, hodnota a efektivita sa neporovnávajú

    def add(group_label: str, data: dict, bands: dict | None, keys):
        for key, name, dec in keys:
            delta = data["delta"].get(key)
            text, verdict = band_text(bands.get(key), delta) if bands is not None else ("", "")
            if broken and key in ("conv", "value", "eff") and bands is not None:
                verdict = "neporovnateľné"
            table.append(f"| {group_label}: {name} | {sk_num(data['pre'][key], dec)} | {sk_num(data['post'][key], dec)} "
                         f"| {sk_pct(delta)} | {text} | {verdict} |")

    add("Kampaň", res["treated"], res["bands"]["treated"], rows_def)
    main_key, main_name = ("value", "hodnota konverzií") if has_value else ("conv", "konverzie")
    ctrl = res["control"]
    if ctrl:
        add(f"Kontrola ({ctrl['campaigns']} kamp.)", ctrl, None,
            [("cost", "náklady", 0), (main_key, main_name, 0 if has_value else 1)])
        if ctrl["enough"]:
            for key, name in (("cost", "náklady"), (main_key, main_name)):
                d = ctrl["did"].get(key)
                text, verdict = band_text(res["bands"]["did"].get(key), d)
                if broken and key != "cost":
                    verdict = "neporovnateľné"
                elif ctrl_outliers and key == "value":
                    verdict = "neporovnateľné: KONTROLA: JEDEN DEŇ " + ", ".join(o["day"] for o in ctrl_outliers)
                table.append(f"| Kampaň oproti kontrole: {name} | | | {sk_pct(d)} | {text} | {verdict} |")
    if res["account"]:
        add("Účet spolu", res["account"], res["bands"]["account"],
            [("cost", "náklady", 0), (main_key, main_name, 0 if has_value else 1), ("eff", eff_name, 2)])
    lines += table
    if has_value and minfo:
        lines += profit_lines(profit_view(res, minfo), minfo, currency, res["n"])
    if ctrl is None:
        lines.append("\nKontrola: žiadna kampaň bez zásahu v tom istom období.")
    elif not ctrl["enough"]:
        lines.append(f"\nKontrola je príliš malá na porovnanie ({sk_num(ctrl['pre']['conv'], 1)} konverzií v okne pred).")
    if ctrl and (ctrl.get("brand") or {}).get("campaigns"):
        b = ctrl["brand"]
        share = f"{b['cost_share'] * 100:.0f} %" if b["cost_share"] is not None else "—"
        lines.append(f"\nKontrola: {len(b['campaigns'])} z {ctrl['campaigns']} kampaní je brand "
                     f"({', '.join(b['campaigns'])}), {share} nákladov kontroly v okne pred. Brand sa z kontroly nevyraďuje.")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Zmena a čo po nej nasledovalo (Google Ads)")
    parser.add_argument("--client", required=True)
    parser.add_argument("--since", help="len zmeny od tohto dňa (YYYY-MM-DD)")
    parser.add_argument("--levers", default=None,
                        help="default rozpocet,troas,tcpa (s --change žiadne); aj ai_max, ai_max_migracia, "
                             "zhoda_migracia, strategia (zmena správania: dlhšie okná, učenie vynechané)")
    parser.add_argument("--change", action="append", default=[],
                        help='ručná zmena "YYYY-MM-DD:<časť názvu kampane>[:popis]", opakovateľné')
    parser.add_argument("--window", type=int, default=MANUAL_WINDOW, help="okná pre --change v dňoch (celé týždne)")
    parser.add_argument("--learning", type=int, default=0, help="dni po ručnej zmene vynechané z okna po")
    parser.add_argument("--metric", choices=["auto", "value", "conv"], default="auto")
    parser.add_argument("--lag-days", type=int, help="predvolene z dát účtu, viď hlavičku skriptu")
    parser.add_argument("--weeks", type=int, default=26)
    parser.add_argument("--margin", type=float, help="marža v %% alebo ako podiel (prednosť pred `margin` účtu)")
    parser.add_argument("--value-vat", type=float, help="1 + DPH v hodnote konverzií, napr. 1.23 (prednosť pred `value_vat`)")
    parser.add_argument("--returns", type=float, help="podiel vrátených a stornovaných objednávok v %% (prednosť pred `returns`)")
    parser.add_argument("--json", help="cesta k strojovému výstupu")
    args = parser.parse_args()

    with open(CONFIG_PATH, encoding="utf-8") as fh:
        accounts = [a for a in json.load(fh)["accounts"] if a["client"] == args.client]
    if not accounts:
        print(f"Klient '{args.client}' nie je v konfigurácii.")
        return 1
    account = accounts[0]
    try:
        minfo = margin_setup(account, args.margin, args.value_vat, args.returns)
    except ValueError as exc:
        print(f"Chybná marža alebo DPH: {exc}")
        return 1

    try:
        manual = [manual_change(c) for c in args.change]
    except ValueError as exc:
        print(exc)
        return 1
    window = max(7, round(args.window / 7) * 7)
    if args.levers is None:
        args.levers = "" if manual else "rozpocet,troas,tcpa"
    unsupported = {l for l in args.levers.split(",") if l in DISTURBANCES and l not in FEATURE_LEVERS
                   and l not in ("rozpocet", "troas", "tcpa")}
    if unsupported:
        print(f"Páky {', '.join(sorted(unsupported))} skript nevyhodnocuje (nie sú to čísla ani zapnutie funkcie); "
              "podporované: rozpocet, troas, tcpa, " + ", ".join(l for l in FEATURE_LEVERS if l != MANUAL)
              + "; zmeny mimo archívu cez --change.")
        return 1
    since = date.fromisoformat(args.since) if args.since else None
    today = date.today()
    ga = build_client(account.get("login_customer_id", os.environ.get("GOOGLE_ADS_CUSTOMER_ID", ""))).get_service("GoogleAdsService")
    result = analyze(args.client, account, ga, {l for l in args.levers.split(",") if l}, since, args.lag_days,
                     args.weeks, args.metric, today, manual=manual, window=window, learning=max(0, args.learning))
    results, has_value, currency, names = result["results"], result["has_value"], result["currency"], result["names"]
    if not results:
        print(f"V archíve klienta {args.client} nie je žiadna zmena pák {args.levers}"
              + (f" od {args.since}" if since else "") + ". Archív plní scripts/change_archive.py.")
        return 0

    coverage = json.loads(COVERAGE_PATH.read_text(encoding="utf-8")).get(args.client, {}) if COVERAGE_PATH.exists() else {}
    done = [r for r in results if "skipped" not in r]
    print(f"# {account['name']} — zmeny a čo po nich nasledovalo\n")
    print(f"Beh {today.isoformat()} · páky: {args.levers or 'len ručné zmeny'} · zmien v archíve: {len(results)}, vyhodnotených: {len(done)} · "
          f"mena {currency} · hodnotené cez {metric_text(has_value, result['metric_source'])} · "
          f"konverzie dobiehajú {result['lag_source']} · "
          f"archív od {coverage.get('od', '?')}"
          + (f" · DIERY v archíve: {coverage['diery']}" if coverage.get("diery") else ""))
    if has_value:
        print(margin_header(minfo))
    print("Bežné kolísanie = rovnaké porovnanie pred/po na minulých dátumoch bez známeho zásahu. "
          "Zmeny spred začiatku archívu skript nepozná. Skript nerobí odporúčania.\n")
    kinds = {r["paka"] for r in results if r.get("feature")}
    if kinds - {MANUAL, "strategia"}:
        print(f"Zapnutie funkcie (AI Max, migrácia): okná aspoň {FEATURE_MIN_DAYS} dní alebo {FEATURE_CYCLES} konverzné "
              f"cykly, ak sú dlhšie, prvých {LEARNING_DAYS} dní po zmene sa nepočíta. Porovnáva sa celá kampaň, nie riadok "
              "AI Max; zdroj dopytu a ďalšie euro vyhodnoť podľa `ai-max-skill.md`, krok 4.\n")
    if "strategia" in kinds:
        print(f"Zmena stratégie: okná {STRATEGY_WINDOW} dní, prvých {LEARNING_DAYS} dní po zmene (učenie) sa nepočíta; "
              "cieľ a strop CPC nastavené v ten istý deň sú súčasť zmeny. Čakacie doby a kontrola úspechu: "
              "`bidding-strategy-selector-skill.md`, „Každé odporúčanie zmeny“.\n")
    if MANUAL in kinds:
        print(f"Ručne zadané zmeny (--change): okná {window} dní"
              + (f", prvých {args.learning} dní po zmene sa nepočíta" if args.learning > 0 else "")
              + ". Kampane podľa časti názvu; zmenu mimo archívu skript neoverí, len porovná okná.\n")
    for res in results:
        print(render(res, names, has_value, currency, minfo if has_value else None))
        if has_value:
            res["profit"] = profit_view(res, minfo)
    if result["observations"]:
        print("## Prevodový pomer z vlastných zmien\n")
        print(render_observations(result["observations"], has_value))

    if args.json:
        Path(args.json).write_text(json.dumps(
            {"client": args.client, "run": today.isoformat(), "currency": currency, "has_value": has_value,
             "margin": minfo, "results": results}, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
