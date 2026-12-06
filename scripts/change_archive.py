#!/usr/bin/env python3
"""
Archív zmien kampaní a rozpočtov (Google Ads)
=============================================

ÚČEL
    `change_event` v Google Ads API siaha len 30 dní dozadu. Kto chce o pol roka vedieť, čo sa stalo po
    zvýšení rozpočtu alebo zmene cieľa, musí si zmeny priebežne ukladať. Tento skript to robí: pre sledované
    účty stiahne všetky zmeny NA ÚROVNI KAMPANE A ROZPOČTU (rozpočet, cieľ tROAS/tCPA, stratégia, stav, siete,
    typ cielenia polohy, názov…) s hodnotou pred a po a pripíše ich do CSV klienta.

    Ukladajú sa zmeny od VŠETKÝCH autorov vrátane našich zásahov cez API. Tým sa líši od dennej kontroly
    (`daily_check.py`), ktorá naše zásahy zámerne nehlási a hodnoty neukladá.

    Každý beh berie celé dostupné okno (30 dní) a duplicity vyhodí, takže vynechaný deň nič nepokazí.
    Diera v archíve vznikne až po 30 dňoch bez úspešného behu; skript ju vtedy zapíše do `_pokrytie.json`.

    Pre tím zároveň dopĺňa čitateľný prehľad do Google Sheetu klienta (hárok „Zmeny“), ak má klient Sheet
    zapísaný v `operations/change-archive/_sheety.json`. Do Sheetu len PRIPISUJE nové riadky na koniec; staré
    neprepisuje, takže si kolegovia môžu viesť vlastné stĺpce (napr. „Dôvod / poznámka“). Zdrojom zostáva CSV.

    Skript účty LEN ČÍTA. Zapisuje iba do `operations/change-archive/` a do Sheetov z `_sheety.json`.

POUŽITIE
    python3 scripts/change_archive.py                    # všetky účty z konfigurácie dennej kontroly
    python3 scripts/change_archive.py --client svetloshop  # len jeden klient
    python3 scripts/change_archive.py --dry-run          # nič nezapíše, vypíše, čo by pribudlo
    python3 scripts/change_archive.py --no-sheets        # len CSV, Sheety nechá tak
    python3 scripts/change_archive.py --quiet --no-notify

VÝSTUP
    operations/change-archive/<klient>.csv   — jeden riadok = jedno zmenené pole jednej udalosti (verzované)
    operations/change-archive/_pokrytie.json — odkedy je klient archivovaný a prípadné diery (verzované)
    operations/daily-check/change-archive-stav.json — dátum posledného úspešného behu (neverzované)

    Stĺpce CSV:
      event_id   identifikátor udalosti z API (spolu s `pole` tvorí kľúč, podľa ktorého sa vyhadzujú duplicity)
      cas        čas zmeny v časovom pásme účtu
      zdroj      CAMPAIGN | CAMPAIGN_BUDGET
      operacia   CREATE | UPDATE | REMOVE
      pole       cesta poľa v API (napr. amount_micros, maximize_conversion_value.target_roas)
      paka       zaradenie poľa: rozpocet, troas, tcpa, max_cpc, tis, strategia, stav, siete, poloha, nazov,
                 priradeny_rozpocet, terminy, ciele_konverzii, rozpocet_nastavenie, ai_max_migracia,
                 zhoda_migracia, ine
                 Migrácie (ai_max_migracia, zhoda_migracia) robí Google sám a change_event ich neukáže: berú sa
                 z polí kampane `aca_migration_date_time` a `broad_match_migration_date_time` (API v25.1+),
                 kto = „Google (automatická migrácia)“, cez = GOOGLE_AUTOMATIC_MIGRATION. Zachytia sa aj
                 migrácie spred začiatku archívu.
      pred, po   hodnota pred a po. Sumy v mene účtu, tROAS a cieľový podiel zobrazení v %. Pri CREATE je `pred`
                 prázdne. Pri UPDATE API vracia len zmenené polia; nenastavená hodnota je 0 alebo UNSPECIFIED.
      jednotka   mena účtu alebo %
      kampan_id, kampan   dotknutá kampaň; pri zdieľanom rozpočte všetky jeho kampane oddelené bodkočiarkou.
                 Priradenie rozpočtu ku kampaniam a názvy sú podľa stavu v čase zápisu, nie v čase zmeny.
      strategia_pri_zapise  typ stratégie kampane v čase zápisu (pri dennom behu zodpovedá stavu po zmene)
      kto, cez   e-mail autora a typ klienta (GOOGLE_ADS_WEB_CLIENT = rozhranie, GOOGLE_ADS_API, …)
      zapisane   deň, keď sa riadok dostal do archívu

    Google Sheet (len klienti z `_sheety.json`), hárok „Zmeny“: Dátum a čas, Účet, Kampaň, Čo sa zmenilo, Pred,
    Po, Jednotka, Kto, Ako, Dôvod / poznámka (píše tím), Kľúč záznamu. Bez technického šumu (UTM parametre,
    detaily založenia kampane). Stĺpce sa hľadajú podľa názvu v hlavičke, takže ich tím môže presúvať
    a pridávať; stĺpec „Kľúč záznamu“ musí zostať, podľa neho sa rozozná, čo už v Sheete je.

NASTAVENIE
    Účty sa berú z `operations/daily-check-config.json` (vrátane `campaign_prefix` pri zdieľanom účte).
    Prihlasovacie údaje z premenných prostredia (viď CLAUDE.md). Denne ho spúšťa launchd spolu s dennou
    kontrolou (`operations/launchd/daily-check.sh`).

    Nový klient do Sheetu: (1) založ prázdny Google Sheet v priečinku klienta na Disku, podpriečinok
    „Google Ads“, (2) zdieľaj ho ako editor so service accountom
    <service-account>@<projekt>.iam.gserviceaccount.com (kľúč ~/.claude/credentials/
    merchant-service-account.json), (3) pridaj `"<klient>": "<ID Sheetu>"` do `_sheety.json`. Hárky „Zmeny“
    a „O tabuľke“ si skript pri prvom behu založí sám. Viac účtov jedného klienta môže ukazovať na ten istý Sheet.

OBMEDZENIA
    - Zmenu cieľa na portfóliovej stratégii `change_event` pri kampani neukáže (sledované účty ich k 10/2026
      nepoužívajú).
    - Zmena typu stratégie nemá vlastné pole; prejaví sa ako polia novej stratégie (napr.
      target_impression_share.*). Preto je pri riadku aj `strategia_pri_zapise`.
    - Zmeny kľúčových slov, reklám, negatív a assetov sa nearchivujú.
"""

from __future__ import annotations
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import csv
import json
import os
import re
import subprocess
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import quote

from google.ads.googleads.client import GoogleAdsClient

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "operations" / "daily-check-config.json"
ARCHIVE_DIR = ROOT / "operations" / "change-archive"
COVERAGE_PATH = ARCHIVE_DIR / "_pokrytie.json"
STAMP_PATH = ROOT / "operations" / "daily-check" / "change-archive-stav.json"

# change_event dovolí najviac 30 dní dozadu a vyžaduje ohraničený rozsah aj LIMIT (max 10 000).
WINDOW_DAYS = 30
CHANGE_LIMIT = 10000

FIELDS = ["event_id", "cas", "klient", "customer_id", "zdroj", "operacia", "pole", "paka", "pred", "po",
          "jednotka", "kampan_id", "kampan", "strategia_pri_zapise", "kto", "cez", "zapisane"]

# Google Sheet pre tím: klient → ID Sheetu. Zapisuje service account (ten istý ako pre Merchant Center).
SHEETS_CONFIG_PATH = ARCHIVE_DIR / "_sheety.json"
SERVICE_ACCOUNT_KEY = Path.home() / ".claude" / "credentials" / "merchant-service-account.json"
SHEETS_API = "https://sheets.googleapis.com/v4/spreadsheets"
SHEET_TAB = "Zmeny"
INFO_TAB = "O tabuľke"
SHEET_OWNER = os.environ.get("CHANGE_SHEET_OWNER", "správca účtu")
KEY_HEADER = "Kľúč záznamu"
DATE_HEADER = "Dátum a čas"
SHEET_HEADERS = [DATE_HEADER, "Účet", "Kampaň", "Čo sa zmenilo", "Pred", "Po", "Jednotka", "Kto", "Ako",
                 "Dôvod / poznámka", KEY_HEADER]
SHEET_COL_WIDTHS = [140, 120, 330, 280, 160, 160, 80, 200, 210, 320, 130]
# Pri založení kampane vznikne 20+ riadkov s východiskovým stavom; do Sheetu idú len tie, ktoré tím zaujímajú.
CREATE_SHOWN = {"nazov", "rozpocet", "stav", "troas", "tcpa"}

RESOURCE_ATTR = {"CAMPAIGN": "campaign", "CAMPAIGN_BUDGET": "campaign_budget"}
SKIP_PATHS = {"resource_name", "id"}

# Prvá časť cesty poľa, ktorá patrí biddingovej stratégii kampane.
BIDDING_PREFIXES = {"target_roas", "maximize_conversion_value", "target_cpa", "maximize_conversions",
                    "target_spend", "target_impression_share", "manual_cpc", "manual_cpm", "manual_cpv",
                    "percent_cpc", "commission", "target_cpm", "target_cpv", "fixed_cpm", "bidding_strategy"}


def load_config() -> dict:
    with open(CONFIG_PATH, encoding="utf-8") as fh:
        return json.load(fh)


def build_client(login_customer_id: str) -> GoogleAdsClient:
    return GoogleAdsClient.load_from_dict({
        "client_id": os.environ["GOOGLE_ADS_CLIENT_ID"],
        "client_secret": os.environ["GOOGLE_ADS_CLIENT_SECRET"],
        "refresh_token": os.environ["GOOGLE_ADS_REFRESH_TOKEN"],
        "login_customer_id": login_customer_id,
        "use_proto_plus": True,
    })


# Automatické migrácie kampaní Googlom (v25.1): v change_event nie sú, čítajú sa z polí kampane.
# Pole → (páka, hodnota „po“). Overené 21. 10. 2026: notebookbazar SEA Použité notebooky prepnutá na voľnú zhodu 16. 10.
MIGRATIONS = {"aca_migration_date_time": ("ai_max_migracia", "AI Max"),
              "broad_match_migration_date_time": ("zhoda_migracia", "voľná zhoda")}
MIGRATION_WHO = "Google (automatická migrácia)"
MIGRATION_VIA = "GOOGLE_AUTOMATIC_MIGRATION"


def lever(resource_type: str, path: str) -> str:
    """Zaradenie zmeneného poľa medzi páky, aby sa archív dal filtrovať bez znalosti ciest v API."""
    if path in MIGRATIONS:
        return MIGRATIONS[path][0]
    if resource_type == "CAMPAIGN_BUDGET":
        return "rozpocet" if path == "amount_micros" else "rozpocet_nastavenie"
    if path == "status":
        return "stav"
    if path == "name":
        return "nazov"
    if path == "campaign_budget":
        return "priradeny_rozpocet"
    if path.endswith("target_roas"):
        return "troas"
    if path.endswith("target_cpa_micros"):
        return "tcpa"
    if path.endswith(("cpc_bid_ceiling_micros", "cpc_bid_floor_micros")):
        return "max_cpc"
    head = path.split(".")[0]
    if head == "target_impression_share":
        return "tis"
    if head in BIDDING_PREFIXES:
        return "strategia"
    if head == "network_settings":
        return "siete"
    if head == "geo_target_type_setting":
        return "poloha"
    if head == "ai_max_setting":
        return "ai_max"
    if head == "asset_automation_settings":
        return "automatizacia_podkladov"
    if head in ("start_date", "end_date", "start_date_time", "end_date_time"):
        return "terminy"
    if head == "selective_optimization":
        return "ciele_konverzii"
    if head == "frequency_caps":
        return "frekvencia"
    return "ine"


def get_value(resource, path: str):
    """Hodnota poľa podľa cesty z change_event (napr. 'maximize_conversion_value.target_roas')."""
    cur = resource
    for part in path.split("."):
        try:
            cur = getattr(cur, part)
        except AttributeError:
            return None
    return cur


def number(x: float) -> str:
    """Číslo bez vedeckého zápisu a bez zbytočných núl (rozpočty v HUF majú 6+ cifier)."""
    return f"{x:.2f}".rstrip("0").rstrip(".")


def format_value(path: str, value, currency: str) -> tuple[str, str]:
    """Vráti (text, jednotka). Sumy v mene účtu, tROAS a cieľový podiel zobrazení v percentách."""
    if value is None:
        return "", ""
    if isinstance(value, bool):
        return str(value), ""
    if path.endswith("location_fraction_micros"):
        return number(value / 1e4), "%"
    if path.endswith("_micros"):
        return number(value / 1e6), currency
    if path.endswith("target_roas"):
        return number(value * 100), "%"
    if hasattr(value, "name") and isinstance(value, int):   # enum
        return value.name, ""
    return " ".join(str(value).split())[:200], ""


def campaign_maps(ga, customer_id: str) -> tuple[dict, dict]:
    """(kampane podľa resource_name, kampane podľa resource_name rozpočtu). Stav v čase behu."""
    query = """
        SELECT campaign.id, campaign.name, campaign.resource_name, campaign.campaign_budget,
               campaign.bidding_strategy_type, campaign.experiment_type
        FROM campaign
    """
    campaigns, by_budget = {}, {}
    for row in ga.search(customer_id=customer_id, query=query):
        c = row.campaign
        info = {"id": str(c.id), "name": c.name, "strategy": c.bidding_strategy_type.name}
        campaigns[c.resource_name] = info
        # Vetvy experimentov majú vlastné kópie kampaní; do zoznamu kampaní rozpočtu patria len základné.
        if c.campaign_budget and c.experiment_type.name == "BASE":
            by_budget.setdefault(c.campaign_budget, []).append(info)
    return campaigns, by_budget


def fetch_rows(ga, account: dict, today: date) -> tuple[list[dict], int, bool]:
    """Riadky archívu z change_event za celé dostupné okno. Vracia (riadky, počet udalostí, dosiahnutý limit)."""
    customer_id = account["customer_id"]
    prefix = account.get("campaign_prefix")
    currency = next(iter(ga.search(
        customer_id=customer_id, query="SELECT customer.currency_code FROM customer"))).customer.currency_code
    campaigns, by_budget = campaign_maps(ga, customer_id)

    start = today - timedelta(days=WINDOW_DAYS - 1)
    end = today + timedelta(days=1)
    query = f"""
        SELECT change_event.resource_name, change_event.change_date_time, change_event.user_email,
               change_event.client_type, change_event.change_resource_type, change_event.change_resource_name,
               change_event.resource_change_operation, change_event.changed_fields, change_event.campaign,
               change_event.old_resource, change_event.new_resource
        FROM change_event
        WHERE change_event.change_date_time BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'
          AND change_event.change_resource_type IN ('CAMPAIGN', 'CAMPAIGN_BUDGET')
        ORDER BY change_event.change_date_time ASC
        LIMIT {CHANGE_LIMIT}
    """
    rows, events = [], 0
    for result in ga.search(customer_id=customer_id, query=query):
        events += 1
        ev = result.change_event
        resource_type = ev.change_resource_type.name
        operation = ev.resource_change_operation.name

        if resource_type == "CAMPAIGN_BUDGET":
            affected = by_budget.get(ev.change_resource_name, [])
        else:
            known = campaigns.get(ev.campaign)
            if known:
                affected = [known]
            else:
                # Rozpracovaný návrh kampane (draft) API medzi kampaňami nevracia: názov berieme z udalosti.
                name = ev.new_resource.campaign.name or ev.old_resource.campaign.name
                affected = [{"id": ev.campaign.split("/")[-1], "name": name, "strategy": ""}]
        if prefix:
            # Zdieľaný účet: len zmeny v kampaniach klienta. Zmenu, ktorú nevieme priradiť, klientovi nepripíšeme.
            affected = [c for c in affected if c["name"].startswith(prefix)]
            if not affected:
                continue

        attr = RESOURCE_ATTR[resource_type]
        old_res, new_res = getattr(ev.old_resource, attr), getattr(ev.new_resource, attr)
        for path in ev.changed_fields.paths:
            if path in SKIP_PATHS:
                continue
            old_text, old_unit = ("", "") if operation == "CREATE" else format_value(
                path, get_value(old_res, path), currency)
            new_text, new_unit = ("", "") if operation == "REMOVE" else format_value(
                path, get_value(new_res, path), currency)
            rows.append({
                "event_id": ev.resource_name,
                "cas": ev.change_date_time[:19],
                "klient": account["client"],
                "customer_id": customer_id,
                "zdroj": resource_type,
                "operacia": operation,
                "pole": path,
                "paka": lever(resource_type, path),
                "pred": old_text,
                "po": new_text,
                "jednotka": new_unit or old_unit,
                "kampan_id": ";".join(c["id"] for c in affected),
                "kampan": " ; ".join(c["name"] for c in affected),
                "strategia_pri_zapise": ";".join(sorted({c["strategy"] for c in affected if c["strategy"]})),
                "kto": ev.user_email,
                "cez": ev.client_type.name,
                "zapisane": today.isoformat(),
            })
    return rows, events, events >= CHANGE_LIMIT


def fetch_migrations(ga, account: dict, today: date) -> list[dict]:
    """Riadky archívu pre automatické migrácie kampaní (AI Max, voľná zhoda). Google ich robí sám a change_event
    ich neukáže. Dátum je trvalé pole kampane, preto sa zachytia aj migrácie spred začiatku archívu.
    event_id je zostavený z kampane a poľa, takže každý beh vráti rovnaký riadok a duplicity sa vyhodia."""
    customer_id, prefix = account["customer_id"], account.get("campaign_prefix")
    query = f"""
        SELECT campaign.id, campaign.name, campaign.bidding_strategy_type,
               {', '.join('campaign.' + f for f in MIGRATIONS)}
        FROM campaign
        WHERE campaign.status != 'REMOVED' AND campaign.experiment_type = 'BASE'
    """
    rows = []
    for result in ga.search(customer_id=customer_id, query=query):
        c = result.campaign
        if prefix and not c.name.startswith(prefix):
            continue
        for path, (paka, after) in MIGRATIONS.items():
            when = getattr(c, path)
            if not when:
                continue
            rows.append({
                "event_id": f"customers/{customer_id}/migration/{c.id}", "cas": when[:19], "klient": account["client"],
                "customer_id": customer_id, "zdroj": "CAMPAIGN", "operacia": "UPDATE", "pole": path, "paka": paka,
                "pred": "", "po": after, "jednotka": "", "kampan_id": str(c.id), "kampan": c.name,
                "strategia_pri_zapise": c.bidding_strategy_type.name, "kto": MIGRATION_WHO, "cez": MIGRATION_VIA,
                "zapisane": today.isoformat(),
            })
    return rows


def read_archive(path: Path) -> tuple[list[dict], bool]:
    """Riadky archívu a príznak, či sa pri čítaní zmenilo zaradenie niektorého poľa.

    `paka` sa prepočíta podľa aktuálnych pravidiel, aby staré riadky nezostali v zaradení, ktoré medzitým
    pribudlo (napr. `frekvencia`). Zmenený archív sa pri najbližšom behu prepíše."""
    if not path.exists():
        return [], False
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rows = [{f: row.get(f, "") for f in FIELDS} for row in csv.DictReader(fh)]
    changed = False
    for row in rows:
        current = lever(row["zdroj"], row["pole"])
        if row["paka"] != current:
            row["paka"], changed = current, True
    return rows, changed


def write_atomic(path: Path, text: str, encoding: str = "utf-8") -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding=encoding)
    tmp.replace(path)


def write_archive(path: Path, rows: list[dict]) -> None:
    """UTF-8 s BOM, aby sa súbor otvoril v Exceli aj s diakritikou. Zápis cez dočasný súbor."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(path)


# ---------- Google Sheet pre tím ----------

NETWORKS_SK = {"target_google_search": "Vyhľadávanie Google", "target_search_network": "partneri vo vyhľadávaní",
               "target_content_network": "Obsahová sieť", "target_partner_search_network": "partnerská vyhľadávacia sieť",
               "target_youtube": "YouTube", "target_google_tv_network": "Google TV"}
VALUES_SK = {"ENABLED": "zapnutá", "PAUSED": "pozastavená", "REMOVED": "odstránená", "True": "áno", "False": "nie",
             "PRESENCE": "len prítomnosť", "PRESENCE_OR_INTEREST": "prítomnosť alebo záujem", "UNSPECIFIED": "",
             "TOP_OF_PAGE": "horná časť stránky", "ABSOLUTE_TOP_OF_PAGE": "úplne hore na stránke",
             "ANYWHERE_ON_PAGE": "kdekoľvek na stránke"}
VIA_SK = {"GOOGLE_ADS_WEB_CLIENT": "rozhranie Google Ads", "GOOGLE_ADS_API": "API (skript alebo nástroj)",
          "GOOGLE_ADS_SCRIPTS": "Google Ads skript", "GOOGLE_ADS_EDITOR": "Google Ads Editor",
          "GOOGLE_ADS_MOBILE_APP": "mobilná aplikácia", "GOOGLE_ADS_AUTOMATED_RULE": "automatické pravidlo",
          "GOOGLE_ADS_BULK_UPLOAD": "hromadné nahranie", "GOOGLE_ADS_RECOMMENDATIONS": "odporúčanie Googlu",
          "GOOGLE_ADS_RECOMMENDATIONS_SUBSCRIPTION": "automaticky použité odporúčanie Googlu",
          "INTERNAL_TOOL": "interný nástroj Googlu", "SEARCH_ADS_360_SYNC": "Search Ads 360",
          "SEARCH_ADS_360_POST": "Search Ads 360", "OTHER": "iné",
          MIGRATION_VIA: "automaticky Googlom (bez zásahu v účte)"}
LABELS_SK = {"rozpocet": "Rozpočet", "troas": "Cieľový ROAS", "tcpa": "Cieľová cena za konverziu",
             "stav": "Stav kampane", "nazov": "Názov kampane", "priradeny_rozpocet": "Priradený rozpočet",
             "ciele_konverzii": "Ciele konverzií kampane", "frekvencia": "Obmedzenie frekvencie",
             "ai_max_migracia": "Google prepol kampaň na AI Max",
             "ai_max": "AI Max zapnutý alebo vypnutý",
             "automatizacia_podkladov": "Automatizácia podkladov (texty, rozšírenie URL, obrázky, videá)",
             "zhoda_migracia": "Google prepol kampaň na voľnú zhodu"}


class SheetsError(RuntimeError):
    pass


def sheet_label(row: dict) -> str:
    """Čo sa zmenilo, slovom zrozumiteľným bez znalosti API."""
    paka, path, tail = row["paka"], row["pole"], row["pole"].split(".")[-1]
    if row["operacia"] == "CREATE" and paka == "nazov":
        return "Nová kampaň"
    if paka in LABELS_SK:
        label = LABELS_SK[paka]
    elif paka == "max_cpc":
        label = "Minimálna cena za klik" if tail == "cpc_bid_floor_micros" else "Strop ceny za klik"
    elif paka == "tis":
        label = {"location_fraction_micros": "Cieľový podiel zobrazení",
                 "location": "Cieľový podiel zobrazení: umiestnenie"}.get(tail, f"Cieľový podiel zobrazení ({tail})")
    elif paka == "siete":
        label = f"Sieť: {NETWORKS_SK.get(tail, tail)}"
    elif paka == "poloha":
        label = "Vylúčenie polohy" if tail.startswith("negative") else "Cielenie polohy"
    elif paka == "terminy":
        label = "Dátum začiatku" if tail.startswith("start") else "Dátum konca"
    elif paka == "strategia":
        label = f"Stratégia ponúk ({path})"
    else:
        label = f"Nastavenie rozpočtu ({tail})" if paka == "rozpocet_nastavenie" else path
    return f"{label} (odstránené)" if row["operacia"] == "REMOVE" else label


def sheet_value(row: dict, text: str):
    """Hodnota pred/po pre Sheet: čísla ako čísla, známe hodnoty z API po slovensky."""
    if text == "":
        return ""
    try:
        return float(text)
    except ValueError:
        pass
    if row["paka"] == "frekvencia":
        caps = re.findall(r"time_unit: (\w+).*?cap: (\d+)", text)
        unit = {"DAY": "deň", "WEEK": "týždeň", "MONTH": "mesiac"}
        return ", ".join(f"{cap}× za {unit.get(u, u.lower())}" for u, cap in caps) or "bez obmedzenia"
    if row["paka"] == "priradeny_rozpocet":
        return text.split("/")[-1]
    return VALUES_SK.get(text, text)


def sheet_record(row: dict, account_name: str) -> dict | None:
    """Riadok archívu ako riadok Sheetu (podľa názvov stĺpcov). None, ak do Sheetu nepatrí."""
    if row["paka"] == "ine" or (row["operacia"] == "CREATE" and row["paka"] not in CREATE_SHOWN):
        return None
    when = datetime.strptime(row["cas"], "%Y-%m-%d %H:%M:%S")
    return {
        # Sheets ukladá dátum ako počet dní od 30. 12. 1899; takto je stĺpec skutočný dátum bez ohľadu na locale.
        DATE_HEADER: (when - datetime(1899, 12, 30)).total_seconds() / 86400,
        "Účet": account_name,
        "Kampaň": row["kampan"] or row["kampan_id"],
        "Čo sa zmenilo": sheet_label(row),
        "Pred": sheet_value(row, row["pred"]),
        "Po": sheet_value(row, row["po"]),
        "Jednotka": row["jednotka"],
        "Kto": row["kto"],
        "Ako": VIA_SK.get(row["cez"], row["cez"]),
        KEY_HEADER: f"{row['event_id']}|{row['pole']}",
    }


def sheets_session():
    # Import až tu: archív do CSV musí fungovať aj tam, kde google-auth chýba.
    from google.auth.transport.requests import AuthorizedSession
    from google.oauth2 import service_account
    creds = service_account.Credentials.from_service_account_file(
        str(SERVICE_ACCOUNT_KEY), scopes=["https://www.googleapis.com/auth/spreadsheets"])
    return AuthorizedSession(creds)


def sheets_call(session, method: str, url: str, **kwargs) -> dict:
    resp = session.request(method, url, timeout=60, **kwargs)
    if resp.status_code >= 400:
        try:
            message = resp.json()["error"]["message"]
        except Exception:
            message = resp.text
        raise SheetsError(f"HTTP {resp.status_code}: {message[:200]}")
    return resp.json()


def sheet_values(session, spreadsheet_id: str, rng: str, **params) -> list:
    data = sheets_call(session, "GET", f"{SHEETS_API}/{spreadsheet_id}/values/{quote(rng, safe='')}", params=params)
    return data.get("values", [])


def col_letter(index: int) -> str:
    """0 → A, 25 → Z, 26 → AA."""
    out, index = "", index + 1
    while index:
        index, rem = divmod(index - 1, 26)
        out = chr(65 + rem) + out
    return out


def text_cell(text: str, bold: bool = False, note: str = "", fill: bool = False) -> dict:
    cell: dict = {"userEnteredValue": {"stringValue": text}, "userEnteredFormat": {"textFormat": {"bold": bold}}}
    if fill:
        cell["userEnteredFormat"]["backgroundColorStyle"] = {"rgbColor": {"red": 0.91, "green": 0.93, "blue": 0.96}}
    if note:
        cell["note"] = note
    return cell


def init_sheet(session, spreadsheet_id: str, props: list[dict], account_names: list[str]) -> int:
    """Založí hárky „Zmeny“ (hlavička, filter, šírky) a „O tabuľke“. Vráti sheetId hárka Zmeny."""
    used = {p["sheetId"] for p in props}
    requests: list[dict] = []
    only = props[0] if len(props) == 1 else None
    if only and not sheet_values(session, spreadsheet_id, f"'{only['title']}'!A1:E5"):
        # Čerstvo založený Sheet má jeden prázdny hárok: premenujeme ho, nech nezostane navyše.
        sheet_id = only["sheetId"]
        requests.append({"updateSheetProperties": {"properties": {"sheetId": sheet_id, "title": SHEET_TAB},
                                                   "fields": "title"}})
    else:
        sheet_id = max(used) + 1
        used.add(sheet_id)
        requests.append({"addSheet": {"properties": {"sheetId": sheet_id, "title": SHEET_TAB, "index": 0}}})
    info_id = max(used) + 1
    accounts = ", ".join(account_names)
    notes = {DATE_HEADER: f"Zdroj: história zmien v Google Ads (účty: {accounts}). Nové riadky pribúdajú "
                          "automaticky raz denne na koniec hárka.",
             KEY_HEADER: "Neupravovať ani nemazať. Podľa tohto stĺpca sa pri dennom doplnení rozozná, "
                         "ktoré zmeny už v tabuľke sú."}
    width = len(SHEET_HEADERS)
    requests += [
        {"updateCells": {"start": {"sheetId": sheet_id, "rowIndex": 0, "columnIndex": 0},
                         "rows": [{"values": [text_cell(h, bold=True, fill=True, note=notes.get(h, ""))
                                              for h in SHEET_HEADERS]}],
                         "fields": "userEnteredValue,userEnteredFormat.textFormat.bold,"
                                   "userEnteredFormat.backgroundColorStyle,note"}},
        {"updateSheetProperties": {"properties": {"sheetId": sheet_id, "gridProperties": {"frozenRowCount": 1}},
                                   "fields": "gridProperties.frozenRowCount"}},
        {"setBasicFilter": {"filter": {"range": {"sheetId": sheet_id, "startRowIndex": 0,
                                                 "startColumnIndex": 0, "endColumnIndex": width}}}},
    ]
    requests += [{"updateDimensionProperties": {
        "range": {"sheetId": sheet_id, "dimension": "COLUMNS", "startIndex": i, "endIndex": i + 1},
        "properties": {"pixelSize": px}, "fields": "pixelSize"}} for i, px in enumerate(SHEET_COL_WIDTHS)]

    info = [
        ("Zmeny v kampaniach Google Ads", ""),
        ("Čo tu je", f"Zmeny nastavení kampaní a rozpočtov v účtoch {accounts}: rozpočet, cieľ, stratégia ponúk, "
                     "stav, siete, cielenie polohy, názov a nové kampane. Od všetkých autorov vrátane "
                     "automatických zásahov."),
        ("Zdroj", "História zmien v Google Ads. Zmeny staršie než prvý riadok hárka Zmeny tu nie sú."),
        ("Aktualizácia", "Nové zmeny pribúdajú automaticky raz denne na koniec hárka Zmeny. Staršie riadky sa "
                         "neprepisujú."),
        ("Čo tu nie je", "Zmeny kľúčových slov, reklám, vylučujúcich slov a podkladov."),
        ("Stĺpec Dôvod / poznámka", "Vypĺňa tím. Automatické dopĺňanie doň nezasahuje."),
        ("Stĺpec Kľúč záznamu", "Neupravovať ani nemazať. Podľa neho sa rozozná, ktoré zmeny už v tabuľke sú."),
        ("Správca tabuľky", SHEET_OWNER),
    ]
    requests += [
        {"addSheet": {"properties": {"sheetId": info_id, "title": INFO_TAB, "index": 1,
                                     "gridProperties": {"rowCount": 20, "columnCount": 2}}}},
        {"updateCells": {"start": {"sheetId": info_id, "rowIndex": 0, "columnIndex": 0},
                         "rows": [{"values": [text_cell(label, bold=True), text_cell(text)]} for label, text in info],
                         "fields": "userEnteredValue,userEnteredFormat.textFormat.bold"}},
        {"repeatCell": {"range": {"sheetId": info_id, "startColumnIndex": 0, "endColumnIndex": 2},
                        "cell": {"userEnteredFormat": {"wrapStrategy": "WRAP", "verticalAlignment": "TOP"}},
                        "fields": "userEnteredFormat.wrapStrategy,userEnteredFormat.verticalAlignment"}},
        {"updateDimensionProperties": {"range": {"sheetId": info_id, "dimension": "COLUMNS", "startIndex": 0,
                                                 "endIndex": 1}, "properties": {"pixelSize": 210}, "fields": "pixelSize"}},
        {"updateDimensionProperties": {"range": {"sheetId": info_id, "dimension": "COLUMNS", "startIndex": 1,
                                                 "endIndex": 2}, "properties": {"pixelSize": 720}, "fields": "pixelSize"}},
    ]
    sheets_call(session, "POST", f"{SHEETS_API}/{spreadsheet_id}:batchUpdate", json={"requests": requests})
    return sheet_id


def data_cell(header: str, value) -> dict:
    if value in ("", None):
        return {}
    if header == DATE_HEADER:
        return {"userEnteredValue": {"numberValue": value},
                "userEnteredFormat": {"numberFormat": {"type": "DATE_TIME", "pattern": "yyyy-mm-dd hh:mm"}}}
    if isinstance(value, (int, float)):
        return {"userEnteredValue": {"numberValue": value}}
    return {"userEnteredValue": {"stringValue": str(value)}}


def sync_sheet(session, spreadsheet_id: str, items: list[tuple[str, list[dict]]]) -> int:
    """Pripíše do hárka „Zmeny“ riadky, ktoré v ňom ešte nie sú. items = [(názov účtu, riadky archívu)]."""
    meta = sheets_call(session, "GET", f"{SHEETS_API}/{spreadsheet_id}", params={"fields": "sheets.properties"})
    props = [sh["properties"] for sh in meta["sheets"]]
    tab = next((p for p in props if p["title"] == SHEET_TAB), None)
    sheet_id = tab["sheetId"] if tab else init_sheet(session, spreadsheet_id, props, [name for name, _ in items])

    header_rows = sheet_values(session, spreadsheet_id, f"'{SHEET_TAB}'!1:1")
    header = header_rows[0] if header_rows else []
    if KEY_HEADER not in header:
        raise SheetsError(f"v hárku „{SHEET_TAB}“ chýba stĺpec „{KEY_HEADER}“, nedá sa rozoznať, čo už v ňom je")
    col = col_letter(header.index(KEY_HEADER))
    columns = sheet_values(session, spreadsheet_id, f"'{SHEET_TAB}'!{col}2:{col}", majorDimension="COLUMNS")
    present = set(columns[0]) if columns else set()

    records = [rec for name, rows in items for rec in (sheet_record(r, name) for r in rows)
               if rec and rec[KEY_HEADER] not in present]
    if not records:
        return 0
    records.sort(key=lambda rec: (rec[DATE_HEADER], rec[KEY_HEADER]))
    # Bunky sa skladajú podľa aktuálnej hlavičky, takže presunuté či pridané stĺpce nič nerozhodia.
    payload = [{"values": [data_cell(h, rec.get(h, "")) for h in header]} for rec in records]
    sheets_call(session, "POST", f"{SHEETS_API}/{spreadsheet_id}:batchUpdate", json={"requests": [
        {"appendCells": {"sheetId": sheet_id, "rows": payload,
                         "fields": "userEnteredValue,userEnteredFormat.numberFormat"}}]})
    return len(records)


def read_json(path: Path) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def run_status(accounts: int, failures: int, incomplete: int) -> tuple[str, int]:
    """Stav behu a návratový kód. Účet, pri ktorom dotaz narazil na limit udalostí, nie je úspech:
    archív má jeho staršie zmeny, novšie chýbajú."""
    if not failures and not incomplete:
        return "ÚPLNÝ", 0
    if failures == accounts:
        return "NEÚSPEŠNÝ", 1
    return "ČIASTOČNÝ", 2


def notify(title: str, message: str) -> None:
    """macOS notifikácia pri zlyhaní. Tiché zlyhanie by po 30 dňoch znamenalo dieru v archíve."""
    script = (f"display notification {json.dumps(message, ensure_ascii=False)} "
              f"with title {json.dumps(title, ensure_ascii=False)}")
    try:
        subprocess.run(["osascript", "-e", script], check=False, capture_output=True, timeout=10)
    except Exception as exc:
        print(f"[notify] výnimka: {type(exc).__name__} — {exc}", file=sys.stderr)


def main() -> int:
    parser = argparse.ArgumentParser(description="Archív zmien kampaní a rozpočtov (Google Ads)")
    parser.add_argument("--client", help="len jeden klient podľa poľa client v konfigurácii")
    parser.add_argument("--dry-run", action="store_true", help="nič nezapíše, len vypíše, čo by pribudlo")
    parser.add_argument("--no-sheets", action="store_true", help="nedopĺňať Google Sheety, len CSV")
    parser.add_argument("--no-notify", action="store_true")
    parser.add_argument("--quiet", action="store_true", help="vypísať len chyby a upozornenia")
    args = parser.parse_args()

    accounts = load_config()["accounts"]
    if args.client:
        accounts = [a for a in accounts if a["client"] == args.client]
        if not accounts:
            print(f"Klient '{args.client}' nie je v konfigurácii.")
            return 1

    today = date.today()
    window_start = today - timedelta(days=WINDOW_DAYS - 1)
    coverage, stamps = read_json(COVERAGE_PATH), read_json(STAMP_PATH)
    coverage_changed = False
    failures, incomplete, warnings, lines = [], [], [], []
    sheets_cfg = {k: v for k, v in read_json(SHEETS_CONFIG_PATH).items() if not k.startswith("_")}
    sheet_items: dict[str, list] = defaultdict(list)   # ID Sheetu → [(názov účtu, riadky archívu)]

    for account in accounts:
        client = account["client"]
        try:
            ga = build_client(account.get("login_customer_id", os.environ.get("GOOGLE_ADS_CUSTOMER_ID", ""))).get_service("GoogleAdsService")
            rows, events, limit_hit = fetch_rows(ga, account, today)
            rows += fetch_migrations(ga, account, today)
        except Exception as exc:  # účet môže byť nedostupný, beh nesmie spadnúť
            failures.append(f"{client}: {type(exc).__name__} — {str(exc).splitlines()[0][:160]}")
            continue

        path = ARCHIVE_DIR / f"{client}.csv"
        existing, reclassified = read_archive(path)
        seen = {(r["event_id"], r["pole"]) for r in existing}
        new_rows = [r for r in rows if (r["event_id"], r["pole"]) not in seen]
        if limit_hit:
            # Dotaz ide od najstarších udalostí: pri limite chýbajú najnovšie. Čo prišlo, sa uloží, ale beh sa
            # neráta ako úspešný, aby sa neúplnosť nestratila v upozornení pri stave ÚPLNÝ.
            incomplete.append(f"{client}: dosiahnutý limit {CHANGE_LIMIT} udalostí, najnovšie zmeny v archíve chýbajú")

        # Pokrytie: prvý beh určí začiatok. Diera vznikne, ak posledný úspešný beh bol pred začiatkom okna.
        last_run = stamps.get(client)
        if client not in coverage:
            coverage[client] = {"od": window_start.isoformat(), "diery": []}
            coverage_changed = True
        elif last_run and date.fromisoformat(last_run) < window_start:
            gap = [last_run, (window_start - timedelta(days=1)).isoformat()]
            coverage[client]["diery"].append(gap)
            coverage_changed = True
            warnings.append(f"{client}: DIERA v archíve {gap[0]} až {gap[1]} (posledný úspešný beh {last_run})")
        elif not last_run:
            warnings.append(f"{client}: neznámy dátum posledného behu, súvislosť archívu sa nedá overiť")

        merged = sorted(existing + new_rows, key=lambda r: (r["cas"], r["event_id"], r["pole"]))
        if not args.dry_run:
            if new_rows or reclassified:
                ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
                write_archive(path, merged)
            if not limit_hit:
                stamps[client] = today.isoformat()
        if client in sheets_cfg:
            sheet_items[sheets_cfg[client]].append((account["name"], merged))
        lines.append(f"  {client:<18}{events:>4} udalostí v okne · nových riadkov {len(new_rows):>3} · "
                     f"v archíve {len(existing) + len(new_rows)}")
        if args.dry_run and not args.quiet:
            for r in new_rows:
                print(f"    + {r['cas'][:16]} {r['paka']:<20} {r['pred'] or '∅'} → {r['po'] or '∅'} {r['jednotka']}"
                      f"  [{r['kampan'][:50]}]")

    if not args.dry_run:
        if coverage_changed:
            ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
            write_atomic(COVERAGE_PATH, json.dumps(coverage, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
        STAMP_PATH.parent.mkdir(parents=True, exist_ok=True)
        write_atomic(STAMP_PATH, json.dumps(stamps, ensure_ascii=False, indent=2, sort_keys=True) + "\n")

    # Google Sheety pre tím. Zlyhanie Sheetu archív neohrozí: pri ďalšom behu sa chýbajúce riadky doplnia.
    sheet_failures = []
    if sheet_items and not args.dry_run and not args.no_sheets:
        try:
            session = sheets_session()
        except Exception as exc:
            session = None
            sheet_failures.append(f"prihlásenie service accountu: {type(exc).__name__} — {str(exc)[:160]}")
        for spreadsheet_id, items in (sheet_items.items() if session else []):
            names = ", ".join(name for name, _ in items)
            try:
                added = sync_sheet(session, spreadsheet_id, items)
                lines.append(f"  Sheet {names}: pripísaných riadkov {added}")
            except Exception as exc:
                sheet_failures.append(f"Sheet {names} ({spreadsheet_id}): {type(exc).__name__} — {str(exc)[:200]}")

    done = len(accounts) - len(failures) - len(incomplete)
    status, exit_code = run_status(len(accounts), len(failures), len(incomplete))

    if not args.quiet:
        print(f"Archív zmien — {today.isoformat()} · okno {window_start.isoformat()} až {today.isoformat()}"
              + (" · NÁHĽAD, nič sa nezapísalo" if args.dry_run else ""))
        print("\n".join(lines))
    for w in warnings:
        print(f"UPOZORNENIE: {w}")
    for f in failures + incomplete + sheet_failures:
        print(f"CHYBA: {f}")
    if not args.quiet or failures or incomplete:
        print(f"Stav behu: {status} — {done} z {len(accounts)} účtov")
    if sheet_failures:
        # Archív je v poriadku, ale tím vidí neaktuálny Sheet: nenulový kód, nech to v logu nezapadne.
        exit_code = exit_code or 2
        if not args.no_notify:
            notify("Archív zmien: Sheet sa neaktualizoval", f"Zlyhalo: {len(sheet_failures)}. Detail v logu behu.")

    if (failures or incomplete) and not args.no_notify and not args.dry_run:
        notify("Archív zmien: " + ("zlyhal" if status == "NEÚSPEŠNÝ" else "neúplný"),
               f"Nestiahnuté alebo neúplné účty: {len(failures) + len(incomplete)} z {len(accounts)}. "
               f"Po 30 dňoch vznikne diera.")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
