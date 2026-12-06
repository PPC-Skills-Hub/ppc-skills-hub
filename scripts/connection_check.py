"""Skúška napojení: Google Ads, GA4, Merchant Center a Google Sheets pre účet správcu a sledované účty.

ÚČEL
    Jedným behom povie, čo je napojené, čo chýba a čo s tým. Tri napojenia majú tri rôzne prihlásenia:
      - Google Ads API: premenné GOOGLE_ADS_* (OAuth klient a refresh token), MCC v GOOGLE_ADS_CUSTOMER_ID.
      - GA4 Data API: gcloud ADC (`gcloud auth application-default login`) a číslo Cloud projektu v premennej
        GOOGLE_CLOUD_QUOTA_PROJECT; ID vlastnosti v poli `ga4_property` účtu.
      - Merchant API: kľúč service accountu v ~/.claude/credentials/merchant-service-account.json, service account
        pridaný v Merchant Center ako používateľ; ID v poli `merchant_id` účtu.
      - Google Sheets (Sheet zmien, kam scripts/change_archive.py pripisuje zmeny kampaní): ten istý kľúč service
        accountu, Sheet zdieľaný so service accountom ako editor, v Cloud projekte zapnuté Google Sheets API;
        ID Sheetu v operations/change-archive/_sheety.json. Skúša sa len čítanie, rolu editora skúška neoverí.
        Sheety, s ktorými pracuje Claude v rozhovore (doplnkový feed), idú cez konektor Google Sheets a Google
        Drive v aplikácii Claude; ten skript overiť nevie.
    GA4, Merchant Center a Google Sheets sú voliteľné: bez nich bežia príkazy nad Google Ads, časti závislé od nich sa preskočia.
    ID účtov sa berú z operations/daily-check-config.json (GA4 a Merchant Center aj z voliteľného registra, ak je).
    Účtu bez `merchant_id` skript navrhne ID Merchant Center, ktoré vidí prepojené v Google Ads.

POUŽITIE
    python3 scripts/connection_check.py                  # všetky sledované účty
    python3 scripts/connection_check.py --client <klient>
    python3 scripts/connection_check.py --only ga4,merchant,sheets

    Skript LEN ČÍTA (jeden malý dotaz na každé napojenie a účet). Exit 0 = Google Ads funguje a žiadne nastavené
    napojenie nezlyhalo, 1 = niečo nastavené zlyhalo, 2 = Google Ads nie je nastavené.
    Testy: tests/test_connection_check.py.
"""

from __future__ import annotations

import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import os
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

OK, MISSING, FAILED = "✓", "–", "✗"
KINDS = ("ads", "ga4", "merchant", "sheets")          # poradie stĺpcov prehľadu
ADS_ENV = ("GOOGLE_ADS_CLIENT_ID", "GOOGLE_ADS_CLIENT_SECRET", "GOOGLE_ADS_REFRESH_TOKEN", "GOOGLE_ADS_CUSTOMER_ID")
QUOTA_ENV = "GOOGLE_CLOUD_QUOTA_PROJECT"
# Prihlásenie gcloud pre GA4: vlastný OAuth klient (JSON z Cloud projektu), predvolený klient gcloud scope GA4 nedostane.
ADC_LOGIN = ("gcloud auth application-default login --client-id-file=<JSON OAuth klienta> "
             "--scopes=https://www.googleapis.com/auth/analytics.readonly,"
             "https://www.googleapis.com/auth/cloud-platform")

# Podpis chyby (malými písmenami) → čo s tým. Prvý, ktorý sedí.
REMEDIES = {
    "ads": [
        ("invalid_grant", "refresh token neplatí: spusti scripts/get_google_refresh_token.py a nahraď "
                          "GOOGLE_ADS_REFRESH_TOKEN"),
        ("developer_token", "knižnica google-ads je stará: .venv/bin/pip install -r requirements.lock"),
        ("user_permission_denied", "prihlásený Google účet k účtu nemá prístup, alebo chýba správne MCC "
                                   "(pole login_customer_id účtu)"),
        ("customer_not_found", "ID účtu nesedí (10 číslic bez pomlčiek)"),
        ("not_adwords_user", "Google účet z refresh tokenu nemá žiadny účet Google Ads"),
        ("customer_not_enabled", "účet je zrušený alebo ešte nie je aktívny"),
    ],
    "ga4": [
        ("gcloud", "chýba gcloud alebo prihlásenie: nainštaluj Google Cloud SDK a spusti "
                   f"`{ADC_LOGIN}` (predvolený klient gcloud má GA4 zablokovaný)"),
        ("reauth", f"prihlásenie gcloud vypršalo: `{ADC_LOGIN}`"),
        ("has not been used in project", "v Cloud projekte zapni „Google Analytics Data API“"),
        ("is disabled", "v Cloud projekte zapni „Google Analytics Data API“"),
        ("insufficient authentication scopes", f"prihlás sa znova so scope analytics.readonly: `{ADC_LOGIN}`"),
        # Hlavička x-goog-user-project vyžaduje oprávnenie serviceusage.services.use na Cloud projekte
        # (Google: „Caller does not have required permission to use project …“, USER_PROJECT_DENIED).
        ("serviceusage", "Google účet nemá v Cloud projekte rolu Service Usage Consumer "
                         "(roles/serviceusage.serviceUsageConsumer); pridá ju vlastník projektu v IAM"),
        ("user_project_denied", "Google účet nemá v Cloud projekte rolu Service Usage Consumer "
                                "(roles/serviceusage.serviceUsageConsumer); pridá ju vlastník projektu v IAM"),
        ("permission to use project", "Google účet nemá v Cloud projekte rolu Service Usage Consumer "
                                      "(roles/serviceusage.serviceUsageConsumer); pridá ju vlastník projektu v IAM"),
        ("403", "prihlásený Google účet nemá vo vlastnosti GA4 rolu aspoň Čitateľ, alebo ID vlastnosti nesedí"),
        ("404", "ID vlastnosti GA4 nesedí (číslo vlastnosti, nie measurement ID G-…)"),
        ("quota project", f"nastav {QUOTA_ENV} na číslo svojho Cloud projektu"),
    ],
    "merchant": [
        ("no such file", "chýba kľúč service accountu: ulož ho do ~/.claude/credentials/merchant-service-account.json"),
        ("gcp project is not registered", "Cloud projekt ešte nie je zaregistrovaný k Merchant Center "
                                          "(Merchant API, developerRegistration:registerGcp); stačí raz"),
        ("has not been used in project", "v Cloud projekte zapni „Merchant API“"),
        ("is disabled", "v Cloud projekte zapni „Merchant API“"),
        ("401", "kľúč service accountu neplatí (zmazaný alebo z iného projektu)"),
        ("403", "service account nie je v tomto Merchant Center používateľom (roly „Prístup len na čítanie“ "
                "a „Výkonnosť a štatistiky“)"),
        ("404", "ID Merchant Center nesedí"),
    ],
    "sheets": [
        ("no such file", "chýba kľúč service accountu: ulož ho do ~/.claude/credentials/merchant-service-account.json"),
        ("has not been used in project", "v Cloud projekte service accountu zapni „Google Sheets API“"),
        ("is disabled", "v Cloud projekte service accountu zapni „Google Sheets API“"),
        ("401", "kľúč service accountu neplatí (zmazaný alebo z iného projektu)"),
        ("403", "Sheet nie je zdieľaný so service accountom: pridaj jeho e-mail (pole client_email v kľúči) "
                "ako editora"),
        ("404", "ID Sheetu v operations/change-archive/_sheety.json nesedí (časť adresy medzi /d/ a /edit)"),
    ],
}


def remedy(kind: str, error: str) -> str:
    """Rada k chybe napojenia; bez známeho podpisu prvý riadok chyby."""
    low = (error or "").lower()
    for needle, advice in REMEDIES.get(kind, []):
        if needle in low:
            return advice
    first = (error or "").strip().splitlines()[0] if (error or "").strip() else "neznáma chyba"
    return first[:200]


def missing_env(env: dict | None = None) -> list[str]:
    env = os.environ if env is None else env
    return [name for name in ADS_ENV if not env.get(name)]


def account_ids(account: dict, register: dict | None = None) -> dict:
    """ID napojení účtu: polia konfigurácie majú prednosť, čo chýba, doplní register."""
    out = {"ga4": account.get("ga4_property"), "merchant": account.get("merchant_id")}
    for key, value in (register or {}).items():
        out[key] = out.get(key) or value
    return {key: (str(value) if value else None) for key, value in out.items()}


def summary_row(name: str, results: dict) -> str:
    """Jeden riadok prehľadu: klient a stav napojení v poradí KINDS."""
    cells = [f"{results.get(kind, (MISSING, ''))[0]:^10}" for kind in KINDS]
    return f"  {name:<28}" + "".join(cells)


def exit_code(ads_ready: bool, results: list[dict]) -> int:
    if not ads_ready:
        return 2
    return 1 if any(state == FAILED for row in results for state, _ in row.values()) else 0


# ---------- skúšky (sieť) ----------

def check_ads(customer_id: str, login_customer_id: str) -> tuple[str, str]:
    from daily_check import build_client
    try:
        service = build_client(login_customer_id).get_service("GoogleAdsService")
        row = next(iter(service.search(customer_id=customer_id,
                                       query="SELECT customer.descriptive_name, customer.currency_code FROM customer")))
        return OK, f"{row.customer.descriptive_name} ({row.customer.currency_code})"
    except Exception as error:  # noqa: BLE001  (akákoľvek chyba napojenia je nález, nie pád skúšky)
        return FAILED, remedy("ads", str(error))


def linked_merchant_ids(customer_id: str, login_customer_id: str) -> list[str]:
    """ID Merchant Center, ktorých produkty účet Google Ads vidí (návrh pre pole merchant_id)."""
    from daily_check import build_client
    try:
        service = build_client(login_customer_id).get_service("GoogleAdsService")
        rows = service.search(customer_id=customer_id,
                              query="SELECT shopping_product.merchant_center_id FROM shopping_product LIMIT 2000")
        return sorted({str(row.shopping_product.merchant_center_id) for row in rows})
    except Exception:  # noqa: BLE001
        return []


def check_ga4(property_id: str) -> tuple[str, str]:
    from landing_page_priority import QUOTA_PROJECT, ga4_report
    if not QUOTA_PROJECT:
        return FAILED, f"nastav {QUOTA_ENV} na číslo svojho Cloud projektu"
    end = date.today() - timedelta(days=1)
    try:
        rows = ga4_report(property_id, (end - timedelta(days=6)).isoformat(), end.isoformat(), ["date"], ["sessions"])
        sessions = int(sum(float(row[-1]) for row in rows))
        return OK, f"vlastnosť {property_id}, {sessions} relácií za 7 dní"
    except (FileNotFoundError, subprocess.CalledProcessError) as error:
        return FAILED, remedy("ga4", "gcloud " + str(error))
    except (SystemExit, Exception) as error:  # noqa: BLE001  (ga4_report končí SystemExit s textom chyby)
        return FAILED, remedy("ga4", str(error))


def check_merchant(merchant_id: str) -> tuple[str, str]:
    import merchant_api
    try:
        account = merchant_api.get_account(merchant_api.session(), merchant_id)
        return OK, f"{account.get('accountName')} ({merchant_id})"
    except (SystemExit, Exception) as error:  # noqa: BLE001  (get_account končí SystemExit s textom chyby)
        return FAILED, remedy("merchant", str(error))


def sheet_ids() -> dict:
    """Klient → ID Sheetu zmien z operations/change-archive/_sheety.json (bez súboru prázdne)."""
    import change_archive
    return {key: str(value) for key, value in change_archive.read_json(change_archive.SHEETS_CONFIG_PATH).items()
            if not key.startswith("_") and value}


def check_sheet(spreadsheet_id: str) -> tuple[str, str]:
    """Prečíta názov Sheetu kľúčom service accountu. Čítanie prejde aj čitateľovi; zápis potrebuje editora."""
    import change_archive
    try:
        data = change_archive.sheets_call(change_archive.sheets_session(), "GET",
                                          f"{change_archive.SHEETS_API}/{spreadsheet_id}",
                                          params={"fields": "properties.title"})
        return OK, f"{data.get('properties', {}).get('title', '')} ({spreadsheet_id})"
    except Exception as error:  # noqa: BLE001  (akákoľvek chyba napojenia je nález, nie pád skúšky)
        return FAILED, remedy("sheets", str(error))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Skúška napojení Google Ads, GA4, Merchant Center a Google Sheets.")
    parser.add_argument("--client", help="len tento klient z operations/daily-check-config.json")
    parser.add_argument("--only", default=",".join(KINDS), help="ktoré napojenia skúšať (ads,ga4,merchant,sheets)")
    args = parser.parse_args(argv)
    kinds = {k.strip() for k in args.only.split(",") if k.strip()}

    print("Skúška napojení\n")
    missing = missing_env()
    if missing and "ads" in kinds:
        print(f"{FAILED} Google Ads: chýbajú premenné prostredia {', '.join(missing)} (návod, krok 3).")
        return 2
    if missing:                                    # --only bez ads: GA4 a Merchant Center sa dajú skúsiť aj tak
        print(f"{MISSING} Google Ads: neskúša sa (--only {args.only}); premenné prostredia chýbajú.")
    mcc = os.environ.get("GOOGLE_ADS_CUSTOMER_ID", "")
    ads_ready = True
    if "ads" in kinds:
        state, note = check_ads(mcc, mcc)
        print(f"{state} Google Ads, účet správcu {mcc}: {note}")
        ads_ready = state == OK
    key = Path(os.path.expanduser("~/.claude/credentials/merchant-service-account.json"))
    from landing_page_priority import QUOTA_PROJECT
    quota_note = "nastavené" if QUOTA_PROJECT else f"nenastavené ({QUOTA_ENV}; GA4 sa nepoužije)"
    print(f"{OK if QUOTA_PROJECT else MISSING} GA4: číslo Cloud projektu {quota_note}")
    print(f"{OK if key.exists() else MISSING} Merchant Center a Google Sheets: kľúč service accountu "
          f"{'nájdený' if key.exists() else 'nenájdený (Merchant Center a Sheet zmien sa nepoužijú)'}\n")
    if not ads_ready:
        return 2

    from daily_check import load_config
    from landing_page_priority import hub_ids
    accounts = [a for a in load_config().get("accounts", []) if not args.client or a.get("client") == args.client]
    if not accounts:
        print("V operations/daily-check-config.json nie je žiadny sledovaný účet" +
              (f" s kľúčom {args.client}." if args.client else "."))
        return 1

    print(f"  {'Klient':<28}{'Ads':^10}{'GA4':^10}{'MC':^10}{'Sheet':^10}")
    rows, notes = [], []
    sheets = sheet_ids() if "sheets" in kinds else {}
    for account in accounts:
        name = account.get("client") or account.get("customer_id", "?")
        login = account.get("login_customer_id") or mcc
        ids = account_ids(account, hub_ids(name, str(account.get("customer_id", ""))))
        result = {}
        if "ads" in kinds:
            result["ads"] = check_ads(str(account["customer_id"]), login)
        if "ga4" in kinds:
            result["ga4"] = check_ga4(ids["ga4"]) if ids["ga4"] else (MISSING, "")
        if "merchant" in kinds:
            if ids["merchant"]:
                result["merchant"] = check_merchant(ids["merchant"]) if key.exists() else \
                    (FAILED, remedy("merchant", "no such file"))
            else:
                result["merchant"] = (MISSING, "")
                # Produkty v Google Ads sa dajú čítať len s funkčným napojením Ads (pri --only bez ads sa nečítajú).
                found = linked_merchant_ids(str(account["customer_id"]), login) \
                    if result.get("ads", (MISSING,))[0] == OK else []
                if found:
                    notes.append(f"{name}: Google Ads vidí produkty z Merchant Center {', '.join(found)}; "
                                 f"doplň pole merchant_id účtu.")
        if "sheets" in kinds:
            if sheets.get(name):
                result["sheets"] = check_sheet(sheets[name]) if key.exists() else \
                    (FAILED, remedy("sheets", "no such file"))
            else:
                result["sheets"] = (MISSING, "")
        rows.append(result)
        print(summary_row(name, result))
        notes += [f"{name}, {label}: {note}" for kind, label in (("ads", "Google Ads"), ("ga4", "GA4"),
                                                                  ("merchant", "Merchant Center"),
                                                                  ("sheets", "Sheet zmien"))
                  for state, note in [result.get(kind, (MISSING, ""))] if state == FAILED]
    print(f"\n  {OK} funguje   {MISSING} nenastavené (voliteľné)   {FAILED} nastavené, ale zlyhalo")
    if notes:
        print("\nČo treba spraviť:")
        for note in notes:
            print(f"  - {note}")
    return exit_code(ads_ready, rows)


if __name__ == "__main__":
    sys.exit(main())
