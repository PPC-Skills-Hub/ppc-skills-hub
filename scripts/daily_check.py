#!/usr/bin/env python3
"""
Denná kontrola účtov (pulz účtu)
================================

ÚČEL
    Každé ráno prejde sledované Google Ads účty a hľadá anomálie, ktoré sa neoplatí objaviť až
    pri týždennej kontrole:

      ZERO_SPEND     účet alebo kampaň s históriou útraty včera neminuli nič; pri kampani rozlíši 0 zobrazení
                     (nebeží) a zobrazenia bez útraty (beží, ale nedostane klik: prehráva aukcie)
      SPEND_DROP     prepad útraty oproti rovnakému dňu v týždni
      SPEND_SPIKE    skok útraty oproti rovnakému dňu v týždni
      MONTH_CAP      prepad útraty (účtu alebo kampane na nulu) vysvetľujú kampane na mesačnom strope rozpočtu:
                     Google za mesiac neúčtuje viac než 30,4 × denný rozpočet a koncom mesiaca ich brzdí (INFO
                     namiesto SPEND_DROP / ZERO_SPEND; strop z dnešného rozpočtu, pri zmene v mesiaci orientačný)
      CONV_DROP      podpis rozbitého merania: náklady držia, konverzie spadli. S `ga4_property` účtu v konfigurácii
                     pridá GA4 ako druhý zdroj (celý web, tie isté okná): drží v GA4 nákup / kľúčová udalosť
                     (→ meranie v Google Ads), alebo padá aj tam (→ web alebo meranie na webe); krok lievika
                     s najväčším prepadom a rozdiel mobil / počítač. GA4 sa volá len pri náleze. Pri náleze rozloží
                     obe okná po konverzných akciách a vypíše akcie s najväčším poklesom.
                     KRITICKÉ len keď pokles nie je v rámci náhody: Poissonov test počtu konverzií oproti
                     očakávaniu z predchádzajúcich 4 týždňov pri dnešnej útrate (prah `conv_drop_p_critical`,
                     0,05; scripts/stat_models.py, count_drop_p). Inak STREDNÉ bez e-mailu.
      MEASUREMENT_CHANGE  CONV_DROP, ktorý vysvetľuje zmena merania: bez akcií, ktoré sa dnes do stĺpca Konverzie
                     nepočítajú (sekundárne, skryté, cieľ mimo biddingu), prepad nie je (STREDNÉ, bez e-mailu).
                     Rozhoduje dnešné nastavenie akcií (platí aj pre zmenu spred prvej snímky); akcia, ktorá
                     sa počítala ešte po vyhodnocovanom dni, ostáva v porovnaní (historický beh).
      CONV_SETTINGS  od včerajšej kontroly sa zmenilo nastavenie konverzných akcií (počíta sa do Konverzií,
                     primárna / sekundárna, počítanie, stav, nová či zmiznutá akcia). V change_event zmeny konverzných
                     akcií nie sú, preto denná snímka v operations/daily-check/konverzie-stav.json. VYSOKÉ, keď sa
                     akcia prestala počítať do Konverzií (mení, na čo optimalizuje Smart Bidding), KRITICKÉ, keď
                     sa nepočíta už žiadna, inak STREDNÉ; zmena z logu našich zápisov (scripts/ads_write.py) je INFO.
                     Historický beh (--date) túto kontrolu vynechá.
      OFFLINE_UPLOAD upload offline konverzií (import klikov z CRM, serverové meranie ako serverové meranie) Google hodnotí
                     „treba riešiť“ alebo „žiadny nedávny upload“, alebo posledné uploady akcie všetky zlyhali.
                     Akcia, ktorá sa počíta do Konverzií: VYSOKÉ, KRITICKÉ pri samých zlyhaniach; sekundárna INFO.
                     Vypíše posledný upload, úspešné a zlyhané riadky z posledných 7 uploadov a kódy chýb.
                     Zdroj offline_conversion_upload_conversion_action_summary pozná len dnešný stav, preto len pri
                     behu za včerajšok.
      ACCOUNT_BUDGET rozpočet účtu (Fakturácia → Rozpočty účtu): limit vystačí pri útrate za 7 dní na menej než
                     7 dní (VYSOKÉ) alebo 3 dni (KRITICKÉ), je minutý, alebo rozpočet do 7 dní končí a nový za ním
                     nie je. Účty s platbou kartou rozpočet účtu nemajú. Len pri behu za včerajšok.
      SPEND_NO_CONV  bežiaca kampaň za 14 dní minula aspoň 3× priemernú cenu za konverziu účtu (30 dní) a aspoň 20 €
                     bez jedinej konverzie; od 5× VYSOKÉ, inak STREDNÉ, bez e-mailu. Nekontroluje účet s menej než
                     5 konverziami za 30 dní, účet bez konverzií v celom okne (to je CONV_DROP) a kampane na dosah.
                     Prahy: thresholds.spend_no_conv_* v konfigurácii
      LOW_UTIL       kampaň dlhodobo nečerpá rozpočet
      BUDGET_LIMITED kampaň brzdená rozpočtom (Lost IS budget) — príležitosť, nie problém. Prah budget_lost_is_pct
                     (20 % za 7 dní) je ten istý ako v budget_advisor.py; pri zmene zmeň oba (zjednotené 24. 11. 2026)
      AD_DISAPPROVED zamietnuté reklamy v bežiacej kampani (kritické, ak sú zamietnuté všetky)
      AD_LIMITED     reklamy bežia s obmedzením
      KEYWORD_DISAPPROVED  zamietnuté kľúčové slová (s dôvodom zamietnutia); KEYWORD_LIMITED (INFO): schválené s obmedzením
                     Nálezy zásad uvádzajú príčinu aj stránku alebo dôkaz od Googlu a položky s tou istou príčinou
                     spájajú do jedného riadku.
      ASSET_DISAPPROVED / ASSET_LIMITED  zamietnutý (STREDNÉ) alebo obmedzený (INFO) asset na účte, bežiacej kampani,
                     skupine alebo skupine podkladov PMax. Asset s tou istou príčinou a stránkou ako zamietnutá
                     reklama sa pripíše k AD_DISAPPROVED.
      ACCESS_CHANGE  nový používateľ, čakajúca pozvánka, aktívne manažérske prepojenie alebo nastavenie fakturácie
                     oproti poslednej snímke (operations/daily-check/pristupy-stav.json). VYSOKÉ; INFO pri položkách
                     z `allowed_domains` / `allowed_managers` účtu; len odobratie STREDNÉ. Prvý beh snímku založí.
      URL_DOMAIN     cieľová URL bežiacej reklamy alebo šablóna sledovania na doméne mimo domén klienta (`domains`
                     účtu, web z monitora slov, inak prevládajúca doména reklám). Nová doména VYSOKÉ, inak STREDNÉ.
      ACCOUNT_STATUS / BILLING_SETUP  účet nie je ENABLED, alebo nemá schválenú fakturáciu a včera neminul nič (KRITICKÉ)
      CAMPAIGN_BLOCKED / AD_GROUP_BLOCKED  zapnutá kampaň (VYSOKÉ) alebo skupina (STREDNÉ) podľa Googlu nemôže
                     zobrazovať: bez reklám, pozastavené slová, chýba cielenie polohy, chybný rozpočet či stratégia…
                     Rozpočet, učenie a nízku hľadanosť nehlási. Tieto kontroly sú v scripts/daily_check_guard.py;
                     prístupy, domény, stav účtu a dôvody stavu len pri behu za včerajšok.
      EXTERNAL       zmena v účte, ktorú nerobil náš API prístup (klient, iná agentúra, automatika), s presnými
                     zmenenými poľami (jedno nastavenie polohy pohne výsledkom viac než zmena rozpočtu)
      GOOGLE_MIGRATION  Google kampaň automaticky prepol na AI Max alebo voľnú zhodu (v change_event to nie je;
                     polia kampane z API v25.1+, okno ako pri EXTERNAL)
      CONV_SHIFT     posun v meraní: podiel jednej z dvoch akcií, ktoré merajú to isté (tag v Ads a nákup z GA4,
                     prípadne dve dopytové akcie), sa trvalo posunul aspoň o 20 % (CUSUM, scripts/stat_models.py;
                     56 dní podľa dátumu konverzie bez posledných 2, STREDNÉ, bez e-mailu). Dvojica: `conv_shift_pair`
                     účtu v konfigurácii (potvrdená, nález = posun v meraní), inak dve najväčšie akcie s rovnakou
                     kategóriou (nákup, formulár…; nie formulár s kvalifikovaným leadom). Pri automatickej dvojici
                     je nález podozrenie: jedna akcia môže byť podmnožinou druhej (noví zákazníci, kvalifikovaný
                     lead) a pomer sa potom hýbe aj obchodne. Účet bez dvoch meraní tú istú vec sa nekontroluje.
                     Pokles merania, ktorý postihne obe akcie naraz, zachytí CONV_DROP.
      CONV_SPIKE     nadpočítanie: konverzie 2 dni po sebe 3× nad mediánom dňa v týždni, alebo jeden deň 5× a 10+ konverzií,
                     bez nárastu klikov (scripts/bidding_events.py, STREDNÉ, bez e-mailu)
      GA4_ZERO       kľúčová udalosť GA4 (nákup, formulár; nie kliknutia) je presne nula pri bežnej návštevnosti webu, hoci sa
                     čakalo aspoň 7 (najkratšie okno z 1 až 7 dní, scripts/ga4_events.py). VYSOKÉ, bez e-mailu; len účty
                     s `ga4_property`. Na rozdiel od CONV_DROP vidí celý web a nečaká na týždenný súčet.
      NAME_STRATEGY  stratégia alebo cieľ v názve kampane nesedí so skutočným nastavením
                     (len názvy so stratégiou podľa naming skillu, viď scripts/naming.py)
      FEED_DROP      výpadok produktov z Merchant Center: menej produktov môže bežať v Shoppingu/PMax
                     než obvykle (medián posledných 7 dní). Dôvody berie zo shopping_product v Google Ads
                     API, prístup do MC netreba. Ak väčšina produktov len „nie je v žiadnej bežiacej
                     kampani“ (pozastavená kampaň), je to STREDNÉ, inak VYSOKÉ, od -50 % KRITICKÉ.
                     shopping_product pozná len aktuálny stav, preto sa denná snímka ukladá do
                     operations/daily-check/feed-stav.json; historický beh (--date) túto kontrolu vynechá.
      PRODUCT_DISAPPROVED  nové zamietnutie produktu, ktorý mal za 30 dní kliky v Shoppingu/PMax (kód problému a krajiny
                     zo shopping_product, prístup do MC netreba). Nehodnotí produkty mimo bežiacich kampaní a vypredané.
                     Podiel klikov zamietnutých produktov od 10 % VYSOKÉ, od 1 % alebo 20 € nákladov STREDNÉ, inak
                     INFO (thresholds.product_disapproved_*). Trvajúce zamietnutie pripomenie 3., 7., 14. a 30. deň,
                     ak nesie aspoň STREDNÝ podiel. Pri zamietnutí pre stránku skúsi HTTP najviac 3 stránok (odkaz
                     z Merchant API, bez kľúča service accountu sa neskúša). Stav v feed-stav.json, len beh za včerajšok.
      ROBOTS_BLOCK   robots.txt zakazuje robotom Googlu cieľové stránky reklám (10 najklikanejších za 7 dní a úvodná
                     stránka): Googlebot alebo AdsBot-Google KRITICKÉ, Storebot-Google na stránkach zo Shoppingu a PMax
                     VYSOKÉ. Pravidlá Googlu (najdlhšie pravidlo, AdsBot ignoruje `*`) v scripts/robots_txt.py.
                     ROBOTS_UNREACHABLE (STREDNÉ): robots.txt vracia 5xx/429 alebo neodpovedá. Len pri behu za včerajšok.
      MONITOR <id>   vlastný monitor z operations/custom-monitors.json (scripts/custom_monitors.py, command
                     /vlastny-monitor): závažnosť a text určuje monitor. MONITOR_ERROR (INFO): monitor sa nedal
                     vyhodnotiť, ostatné kontroly bežia ďalej.

    Porovnáva sa vždy s **rovnakým dňom v týždni** (priemer posledných 4), lebo víkend má iný
    profil než streda. Prahy sú v operations/daily-check-config.json a sú kalibrované na naše
    objemy — okrem percenta musí byť prekročený aj absolútny rozdiel v mene účtu, inak by malé
    účty generovali šum.

    Skript LEN ČÍTA. Nič v účtoch nemení, iba zapíše report a pošle notifikáciu.

POUŽITIE
    python3 scripts/daily_check.py                 # všetky účty z konfigurácie
    python3 scripts/daily_check.py --client klimaservis
    python3 scripts/daily_check.py --date 2026-09-21   # prepočítať konkrétny deň
    python3 scripts/daily_check.py --no-notify --quiet
    python3 scripts/daily_check.py --no-email          # bez e-mailu aj pri kritickom náleze
    python3 scripts/daily_check.py --test-email        # len skúšobný e-mail, bez volania API

VÝSTUP
    operations/daily-check/YYYY-MM-DD.md   — spoločný report za všetky účty
    operations/daily-check/latest.md       — kópia posledného štandardného behu (všetky účty, včerajšok)
    operations/daily-check/manual/…       — ručné behy (--client, historické --date)
    clients/<klient>/reports/dailycheck/YYYY-MM-DD.md  — len pre účty s nálezom; ručný alebo historický
                                              beh existujúci súbor neprepíše, len doplní chýbajúci deň
    macOS notifikácia, ak sa našiel aspoň jeden alert (vypína sa cez --no-notify)
    e-mail pri KRITICKOM náleze alebo NEÚSPEŠNOM behu, len štandardný beh (scripts/daily_check_email.py,
        blok "email" v konfigurácii, stav poslaného v operations/daily-check/email-stav.json)

NASTAVENIE
    Prihlasovacie údaje z premenných prostredia (viď CLAUDE.md). Spúšťa sa cez launchd, plist je
    v operations/launchd/com.ppcskillshub.daily-check.plist.
"""

from __future__ import annotations
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import calendar
import csv
import json
import os
import re
import subprocess
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

from google.ads.googleads.client import GoogleAdsClient
from google.ads.googleads.errors import GoogleAdsException

import daily_check_email
import daily_check_guard as guard
from naming import expected_token, group_target_mismatch, strategy_mismatch

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "operations" / "daily-check-config.json"
OUT_DIR = ROOT / "operations" / "daily-check"
EMAIL_STATE_PATH = OUT_DIR / "email-stav.json"

# Koľko dní histórie ťaháme kvôli porovnaniu s rovnakým dňom v týždni (4 rovnaké dni + rezerva).
HISTORY_DAYS = 35

SEVERITY_ORDER = {"KRITICKÉ": 0, "VYSOKÉ": 1, "STREDNÉ": 2, "INFO": 3}

# Mesačný strop rozpočtu: Google za kalendárny mesiac neúčtuje viac než 30,4 × denný rozpočet.
MONTH_DAYS = 30.4
MONTH_CAP_LEFT = 0.75   # strop brzdí, keď zvyšok stropu nepokryje ani 75 % plného rozpočtu na zvyšné dni
MONTH_CAP_SHARE = 0.7   # od tohto podielu poklesu z kampaní na strope je SPEND_DROP vysvetlený (MONTH_CAP)

# Prahy v mene účtu (v configu v EUR, prepočítavajú sa cez thresholds.currency_factors)
ABS_THRESHOLDS = {"min_daily_baseline", "spend_min_abs_diff", "campaign_zero_min_baseline",
                  "low_util_min_budget", "spend_no_conv_min_abs", "product_disapproved_mid_cost"}


def sk_count(n: int, one: str, few: str, many: str) -> str:
    """Slovenské skloňovanie po číslovke: 1 kritický, 2–4 kritické, 5+ kritických."""
    if n == 1:
        return f"{n} {one}"
    if 2 <= n <= 4:
        return f"{n} {few}"
    return f"{n} {many}"


class Alert:
    def __init__(self, severity: str, kind: str, scope: str, message: str, short: str = ""):
        self.severity = severity
        self.kind = kind
        self.scope = scope       # "účet" alebo názov kampane
        self.message = message
        # Krátky popis (2–5 slov) do macOS notifikácie, kde je miesta málo.
        self.short = short or kind.lower()

    def as_row(self) -> str:
        # Názvy kampaní bežne obsahujú "|" (naša naming konvencia) — v markdown tabuľke ho treba escapovať.
        scope = self.scope.replace("|", "\\|")
        message = self.message.replace("|", "\\|")
        return f"| {self.severity} | `{self.kind}` | {scope} | {message} |"


LOCAL_CONFIG_PATH = ROOT / "operations" / "daily-check-local.json"   # osobné nastavenie, mimo gitu


def merge_local(config: dict, local: dict) -> dict:
    """Osobné nastavenie človeka na tomto počítači (daily-check-local.json, mimo gitu) nad spoločnou konfiguráciou:
    blok "email" prepíše zadané kľúče (adresát je osobný), "our_emails" sa pridajú k tímovému zoznamu.
    Iné kľúče sa ignorujú: účty, prahy a monitory sú spoločné."""
    merged = dict(config)
    if isinstance(local.get("email"), dict):
        merged["email"] = {**config.get("email", {}), **local["email"]}
    if local.get("our_emails"):
        merged["our_emails"] = list(dict.fromkeys(config.get("our_emails", []) + list(local["our_emails"])))
    return merged


def load_config() -> dict:
    with open(CONFIG_PATH, encoding="utf-8") as fh:
        config = json.load(fh)
    try:
        local = json.loads(LOCAL_CONFIG_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return config
    return merge_local(config, local)


def build_client(login_customer_id: str) -> GoogleAdsClient:
    return GoogleAdsClient.load_from_dict({
        "client_id": os.environ["GOOGLE_ADS_CLIENT_ID"],
        "client_secret": os.environ["GOOGLE_ADS_CLIENT_SECRET"],
        "refresh_token": os.environ["GOOGLE_ADS_REFRESH_TOKEN"],
        "login_customer_id": login_customer_id,
        "use_proto_plus": True,
    })


CONV_DROP_EXPECT_WEEKS = 4      # z koľkých týždňov pred vyhodnocovaným sa berie očakávaný počet konverzií


def conv_drop_chance(conv_series: dict[date, float], cost_series: dict[date, float], target_day: date
                     ) -> tuple[float | None, float | None]:
    """Očakávaný počet konverzií posledných 7 dní a pravdepodobnosť, že skutočný alebo nižší vyjde náhodou.

    Očakávanie = konverzie na euro z CONV_DROP_EXPECT_WEEKS týždňov pred vyhodnocovaným × útrata posledných 7 dní
    (pomer zo súčtov; jeden predošlý týždeň je sám šum). Bez útraty v základe priemer týždňa. (None, None), keď
    základ nemá konverzie. Test: stat_models.count_drop_p (Poisson, jednostranný).
    """
    import stat_models
    base_end, base_days = target_day - timedelta(days=7), 7 * CONV_DROP_EXPECT_WEEKS
    conv_base = sum(conv_series.get(base_end - timedelta(days=i), 0.0) for i in range(base_days))
    cost_base = sum(cost_series.get(base_end - timedelta(days=i), 0.0) for i in range(base_days))
    conv_now = sum(conv_series.get(target_day - timedelta(days=i), 0.0) for i in range(7))
    cost_now = sum(cost_series.get(target_day - timedelta(days=i), 0.0) for i in range(7))
    if conv_base <= 0:
        return None, None
    expected = conv_base / cost_base * cost_now if cost_base > 0 else conv_base / CONV_DROP_EXPECT_WEEKS
    return expected, stat_models.count_drop_p(conv_now, expected)


def pct_change(current: float, baseline: float) -> float | None:
    """Zmena v percentách oproti baseline. None, ak baseline je nula."""
    if baseline == 0:
        return None
    return (current - baseline) / baseline * 100


def same_weekday_baseline(series: dict[date, float], target: date, weeks: int = 4) -> float | None:
    """Priemer hodnoty za rovnaký deň v týždni za posledné `weeks` týždne."""
    values = []
    for i in range(1, weeks + 1):
        day = target - timedelta(days=7 * i)
        if day in series:
            values.append(series[day])
    if not values:
        return None
    return sum(values) / len(values)


def month_cap_pools(per_campaign: dict, meta: dict, target_day: date) -> list[dict]:
    """Rozpočty, ktoré v mesiaci `target_day` narážajú na mesačný strop: Google za kalendárny mesiac neúčtuje viac
    než 30,4 × denný rozpočet. Strop brzdí, keď zvyšok stropu pred `target_day` nepokryje ani MONTH_CAP_LEFT
    plného rozpočtu na zvyšné dni (vrátane `target_day`). Kampane na zdieľanom rozpočte sa sčítajú. `drop` je
    pokles útraty `target_day` oproti rovnakému dňu v týždni. Strop sa ráta z dnešného rozpočtu, pri zmene
    rozpočtu v mesiaci je orientačný."""
    first = target_day.replace(day=1)
    days_left = calendar.monthrange(target_day.year, target_day.month)[1] - target_day.day + 1
    pools: dict[int, dict] = {}
    for cid, series in per_campaign.items():
        info = meta[cid]
        if info["status"] != "ENABLED" or not info["budget"]:
            continue
        p = pools.setdefault(info["budget_id"], {"budget": info["budget"], "cids": [], "names": [],
                                                 "before": 0.0, "mtd": 0.0, "drop": 0.0})
        cost = series["cost"]
        p["cids"].append(cid)
        p["names"].append(info["name"])
        p["before"] += sum(v for d, v in cost.items() if first <= d < target_day)
        p["mtd"] += sum(v for d, v in cost.items() if first <= d <= target_day)
        p["drop"] += (same_weekday_baseline(cost, target_day) or 0.0) - cost.get(target_day, 0.0)
    out = []
    for p in pools.values():
        p["cap"] = p["budget"] * MONTH_DAYS
        if p["cap"] - p["before"] < MONTH_CAP_LEFT * days_left * p["budget"]:
            out.append(p)
    return out


def month_cap_text(pools: list[dict], currency: str) -> str:
    return "; ".join(f"{', '.join(p['names'])} od 1. {p['mtd']:.0f} zo stropu {p['cap']:.0f} {currency}"
                     for p in pools)


def zero_spend_text(baseline: float, impressions: int, currency: str) -> str:
    """Kampaň bez útraty: 0 zobrazení = nebeží, zobrazenia bez útraty = beží, ale nedostane klik."""
    head = f"Kampaň včera neminula nič, obvykle ~{baseline:.2f} {currency}. "
    if impressions:
        return head + (f"Mala {impressions} zobrazení bez kliknutia: beží, ale prehráva aukcie. Over stratu podielu "
                       f"zobrazení pre hodnotenie, strop CPC a cieľ stratégie.")
    return head + ("Bez zobrazení: kampaň nebeží. Over stav, rozpočet, zamietnutia, plán reklám a strom produktov "
                   "či feed.")


# Rozpočet účtu (Fakturácia → Rozpočty účtu, pri mesačnej fakturácii): keď sa minie schválený limit alebo skončí
# platnosť, reklamy celého účtu sa zastavia. Účet s limitom bez obmedzenia a bez konca nález nedostane; kontrola sa
# ozve, až keď niekto limit alebo koniec nastaví.
ACCOUNT_BUDGET_WARN_DAYS = 7      # zvyšok limitu alebo platnosti na menej dní → VYSOKÉ
ACCOUNT_BUDGET_CRITICAL_DAYS = 3  # → KRITICKÉ (e-mail)


def fetch_account_budgets(ga_service, customer_id: str) -> list[dict]:
    """Schválené rozpočty účtu: [{name, start, end (None = bez konca), limit (None = bez limitu), served}]."""
    query = """
        SELECT account_budget.name, account_budget.status, account_budget.approved_start_date_time,
               account_budget.approved_end_date_time, account_budget.approved_spending_limit_micros,
               account_budget.adjusted_spending_limit_micros, account_budget.adjusted_spending_limit_type,
               account_budget.amount_served_micros
        FROM account_budget
        WHERE account_budget.status = 'APPROVED'
    """
    out = []
    for row in ga_service.search(customer_id=customer_id, query=query):
        b = row.account_budget
        # Upravený limit (schválený + úpravy) má prednosť; INFINITE = bez limitu
        limit = b.adjusted_spending_limit_micros or b.approved_spending_limit_micros
        infinite = b.adjusted_spending_limit_type.name == "INFINITE" or not limit
        out.append({"name": b.name, "start": b.approved_start_date_time[:16],
                    "end": b.approved_end_date_time[:16] or None,
                    "limit": None if infinite else limit / 1e6, "served": b.amount_served_micros / 1e6})
    return out


def account_budget_alert(budgets: list[dict], now: str, daily_cost: float, currency: str) -> Alert | None:
    """Nález ACCOUNT_BUDGET: limit rozpočtu účtu vystačí na málo dní, už je minutý, alebo rozpočet čoskoro končí
    a nový za ním nie je. now: "YYYY-MM-DD HH:MM" v čase účtu; daily_cost: priemerná denná útrata celého účtu."""
    if not budgets:
        return None  # účet bez rozpočtov účtu (platba kartou)
    active = [b for b in budgets if b["start"] <= now and (b["end"] is None or b["end"] > now)]
    if not active:
        return Alert("KRITICKÉ", "ACCOUNT_BUDGET", "účet",
                     "Účet nemá platný rozpočet účtu: reklamy sa nezobrazujú. Nový rozpočet účtu (Fakturácia → "
                     "Rozpočty účtu) nastavuje klient alebo ten, kto spravuje fakturáciu.", "bez rozpočtu účtu")
    b = active[0]
    problems, severity = [], None

    def worse(level: str) -> None:
        nonlocal severity
        if severity is None or SEVERITY_ORDER[level] < SEVERITY_ORDER[severity]:
            severity = level

    if b["limit"] is not None:
        left = b["limit"] - b["served"]
        if left <= 0:
            problems.append(f"limit {b['limit']:.0f} {currency} je minutý")
            worse("KRITICKÉ")
        elif daily_cost > 0:
            days = left / daily_cost
            if days < ACCOUNT_BUDGET_WARN_DAYS:
                problems.append(f"zo schváleného limitu {b['limit']:.0f} {currency} ostáva {left:.0f} {currency}, "
                                f"pri útrate ~{daily_cost:.0f} {currency}/deň na {days:.1f} dňa")
                worse("KRITICKÉ" if days < ACCOUNT_BUDGET_CRITICAL_DAYS else "VYSOKÉ")
    if b["end"] is not None:
        follows = any(o is not b and b["start"] < o["start"] <= b["end"] and (o["end"] is None or o["end"] > b["end"])
                      for o in budgets)
        days_to_end = (datetime.strptime(b["end"][:10], "%Y-%m-%d").date()
                       - datetime.strptime(now[:10], "%Y-%m-%d").date()).days
        if not follows and days_to_end < ACCOUNT_BUDGET_WARN_DAYS:
            problems.append(f"rozpočet účtu končí {b['end'][:10]} a nový za ním nie je")
            worse("KRITICKÉ" if days_to_end < ACCOUNT_BUDGET_CRITICAL_DAYS else "VYSOKÉ")
    if not problems:
        return None
    return Alert(severity, "ACCOUNT_BUDGET", "účet",
                 f"Rozpočet účtu „{b['name'] or 'bez názvu'}“: {'; '.join(problems)}. Keď sa minie alebo skončí, "
                 f"reklamy celého účtu sa zastavia. Navýšenie alebo nový rozpočet (Fakturácia → Rozpočty účtu) "
                 f"rieši klient alebo ten, kto spravuje fakturáciu.", "rozpočet účtu dochádza")


def fetch_daily(ga_service, customer_id: str, start: date, end: date, prefix: str | None):
    """Denné metriky po kampaniach. Vracia (per_campaign, per_account, campaign_meta)."""
    query = f"""
        SELECT campaign.id, campaign.name, campaign.status, campaign.advertising_channel_type,
               campaign_budget.id, campaign_budget.amount_micros, campaign_budget.explicitly_shared,
               campaign.bidding_strategy_type, segments.date,
               metrics.cost_micros, metrics.clicks, metrics.conversions, metrics.impressions
        FROM campaign
        WHERE segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'
          AND campaign.experiment_type = 'BASE'
    """
    per_campaign: dict[int, dict[str, dict[date, float]]] = defaultdict(
        lambda: {"cost": {}, "clicks": {}, "conversions": {}, "impressions": {}}
    )
    per_account = {"cost": defaultdict(float), "conversions": defaultdict(float)}
    meta: dict[int, dict] = {}

    for row in ga_service.search(customer_id=customer_id, query=query):
        name = row.campaign.name
        if prefix and not name.startswith(prefix):
            continue
        day = datetime.strptime(row.segments.date, "%Y-%m-%d").date()
        cid = row.campaign.id
        cost = row.metrics.cost_micros / 1e6
        per_campaign[cid]["cost"][day] = cost
        per_campaign[cid]["clicks"][day] = row.metrics.clicks
        per_campaign[cid]["conversions"][day] = row.metrics.conversions
        per_campaign[cid]["impressions"][day] = row.metrics.impressions
        per_account["cost"][day] += cost
        per_account["conversions"][day] += row.metrics.conversions
        meta[cid] = {
            "name": name,
            "status": row.campaign.status.name,
            "channel": row.campaign.advertising_channel_type.name,
            "budget": row.campaign_budget.amount_micros / 1e6,
            "budget_id": row.campaign_budget.id,
            "shared": row.campaign_budget.explicitly_shared,
            "bidding": row.campaign.bidding_strategy_type.name,
        }
    return per_campaign, per_account, meta


def fetch_budget_lost_is(ga_service, customer_id: str, start: date, end: date, prefix: str | None):
    query = f"""
        SELECT campaign.name, metrics.search_budget_lost_impression_share, metrics.cost_micros
        FROM campaign
        WHERE segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'
          AND campaign.status = 'ENABLED' AND campaign.experiment_type = 'BASE'
    """
    out = []
    for row in ga_service.search(customer_id=customer_id, query=query):
        if prefix and not row.campaign.name.startswith(prefix):
            continue
        out.append({
            "name": row.campaign.name,
            "lost_is": row.metrics.search_budget_lost_impression_share * 100,
            "cost": row.metrics.cost_micros / 1e6,
        })
    return out


def fetch_policy_issues(ga_service, customer_id: str, prefix: str | None):
    """Zamietnuté a obmedzené reklamy + kľúčové slová v bežiacich kampaniach.

    Vracia dict: campaign -> {"total": int, "bad": [(status, topic, ad_group)], "keywords": [...],
    "items": [položka s príčinou z guard.policy_item], "kw_reasons": {slovo: dôvod}, "kw_limited": [...]}.
    Pozeráme len ENABLED kampane/skupiny/reklamy — zamietnutá reklama v pozastavenej kampani
    nikoho nebrzdí a len by generovala šum.
    """
    ads_query = """
        SELECT campaign.name, ad_group.name, ad_group_ad.ad.id, ad_group_ad.ad.final_urls,
               ad_group_ad.policy_summary.approval_status,
               ad_group_ad.policy_summary.policy_topic_entries
        FROM ad_group_ad
        WHERE ad_group_ad.status = 'ENABLED' AND ad_group.status = 'ENABLED'
          AND campaign.status = 'ENABLED' AND campaign.experiment_type = 'BASE'
    """
    out: dict[str, dict] = defaultdict(lambda: {"total": 0, "bad": [], "keywords": [], "items": [],
                                                "kw_reasons": {}, "kw_limited": []})
    for row in ga_service.search(customer_id=customer_id, query=ads_query):
        name = row.campaign.name
        if prefix and not name.startswith(prefix):
            continue
        out[name]["total"] += 1
        status = row.ad_group_ad.policy_summary.approval_status.name
        if status in ("DISAPPROVED", "AREA_OF_INTEREST_ONLY", "APPROVED_LIMITED"):
            topics = sorted({e.topic for e in row.ad_group_ad.policy_summary.policy_topic_entries})
            out[name]["bad"].append((status, ", ".join(topics) or "bez uvedeného dôvodu",
                                     row.ad_group.name))
            summary = type(row.ad_group_ad).pb(row.ad_group_ad).policy_summary
            out[name]["items"].append(guard.policy_item(
                "reklama", row.ad_group.name, name, status, summary.policy_topic_entries,
                next(iter(row.ad_group_ad.ad.final_urls), "")))

    kw_query = """
        SELECT campaign.name, ad_group_criterion.keyword.text, ad_group_criterion.approval_status,
               ad_group_criterion.disapproval_reasons
        FROM ad_group_criterion
        WHERE ad_group_criterion.type = 'KEYWORD' AND ad_group_criterion.status = 'ENABLED'
          AND campaign.status = 'ENABLED' AND ad_group.status = 'ENABLED'
          AND campaign.experiment_type = 'BASE'
    """
    for row in ga_service.search(customer_id=customer_id, query=kw_query):
        name = row.campaign.name
        if prefix and not name.startswith(prefix):
            continue
        approval = row.ad_group_criterion.approval_status.name
        if approval == "DISAPPROVED":
            out[name]["keywords"].append(row.ad_group_criterion.keyword.text)
            reasons = ", ".join(row.ad_group_criterion.disapproval_reasons)
            if reasons:
                out[name]["kw_reasons"][row.ad_group_criterion.keyword.text] = reasons
        elif approval == "APPROVED_LIMITED":
            out[name]["kw_limited"].append(row.ad_group_criterion.keyword.text)
    return out


def fetch_name_strategy_mismatches(ga_service, customer_id: str, prefix: str | None):
    """Bežiace kampane, ktorých stratégia v názve nesedí so skutočným nastavením.

    Vracia zoznam (názov, skratka v názve, skutočná skratka). Ciele portfóliovej stratégie sa berú
    z portfólia. Názvy bez stratégie (starý tvar) sa nekontrolujú.
    """
    portfolios = {}
    for row in ga_service.search(customer_id=customer_id, query="""
            SELECT bidding_strategy.resource_name, bidding_strategy.type,
                   bidding_strategy.target_roas.target_roas, bidding_strategy.maximize_conversion_value.target_roas,
                   bidding_strategy.target_cpa.target_cpa_micros, bidding_strategy.maximize_conversions.target_cpa_micros,
                   bidding_strategy.target_impression_share.location_fraction_micros
            FROM bidding_strategy"""):
        b = row.bidding_strategy
        portfolios[b.resource_name] = expected_token(
            b.type_.name, b.target_roas.target_roas or b.maximize_conversion_value.target_roas,
            b.target_cpa.target_cpa_micros or b.maximize_conversions.target_cpa_micros,
            b.target_impression_share.location_fraction_micros)
    # Vlastný cieľ zapnutej skupiny prebíja cieľ kampane aj portfólia: názov a kampaň môžu mať 450 % a skupina
    # 520 %, kontrola by to bez tohto dotazu nevidela.
    own_groups: dict[int, list] = defaultdict(list)
    inheriting: dict[int, int] = defaultdict(int)
    for row in ga_service.search(customer_id=customer_id, query="""
            SELECT campaign.id, ad_group.name, ad_group.effective_target_roas, ad_group.effective_target_roas_source,
                   ad_group.effective_target_cpa_micros, ad_group.effective_target_cpa_source
            FROM ad_group
            WHERE campaign.status = 'ENABLED' AND ad_group.status = 'ENABLED'"""):
        g = row.ad_group
        if "AD_GROUP" in (g.effective_target_roas_source.name, g.effective_target_cpa_source.name):
            own_groups[row.campaign.id].append((g.name, g.effective_target_roas, g.effective_target_cpa_micros))
        else:
            inheriting[row.campaign.id] += 1
    out = []
    for row in ga_service.search(customer_id=customer_id, query="""
            SELECT campaign.id, campaign.name, campaign.bidding_strategy_type, campaign.bidding_strategy,
                   campaign.target_roas.target_roas, campaign.maximize_conversion_value.target_roas,
                   campaign.target_cpa.target_cpa_micros, campaign.maximize_conversions.target_cpa_micros,
                   campaign.target_impression_share.location_fraction_micros
            FROM campaign
            WHERE campaign.status = 'ENABLED' AND campaign.experiment_type = 'BASE'"""):
        c = row.campaign
        if prefix and not c.name.startswith(prefix):
            continue
        if c.bidding_strategy:
            expected = portfolios.get(c.bidding_strategy)
        else:
            expected = expected_token(
                c.bidding_strategy_type.name, c.target_roas.target_roas or c.maximize_conversion_value.target_roas,
                c.target_cpa.target_cpa_micros or c.maximize_conversions.target_cpa_micros,
                c.target_impression_share.location_fraction_micros)
        if own_groups.get(c.id):
            found = group_target_mismatch(c.name, c.bidding_strategy_type.name, expected, own_groups[c.id],
                                          inheriting.get(c.id, 0))
            if found:
                out.append((c.name, *found))
            continue
        token = strategy_mismatch(c.name, expected)
        if token:
            out.append((c.name, token, expected))
    return out


# --- FEED_DROP: výpadok produktov z Merchant Center
# shopping_product vracia len AKTUÁLNY stav produktov (bez histórie), preto si skript každý deň ukladá,
# ktoré produkty mohli bežať, a porovnáva s mediánom posledných dní. Medián (nie včerajšok) preto, aby
# výpadok hlásil aj druhý a tretí deň, kým sa nevyrieši, a aby jeden zvláštny deň nepohol základom.
FEED_STATE_PATH = OUT_DIR / "feed-stav.json"
FEED_HISTORY_DAYS = 8       # koľko denných snímok držíme na účet
FEED_BASELINE_DAYS = 7      # z koľkých posledných snímok sa ráta medián
# V rozsahu účtu znamená NOT_ELIGIBLE s týmto kódom „produkt nie je v žiadnej bežiacej kampani“:
# pozastavená Shopping/PMax kampaň alebo vylúčenie v skupinách produktov, nie chyba feedu.
NOT_IN_CAMPAIGN = "not_eligible_in_any_campaign"
GONE_FROM_MC = "zmizli z Merchant Center (feed nenačítaný, produkty vypršali alebo zrušené prepojenie)"


def fetch_products(ga_service, customer_id: str) -> dict[str, dict]:
    """Produkty z Merchant Center prepojených s účtom (rozsah účtu, bez filtra na kampaň).

    Vracia kľúč produktu -> {"ok": môže bežať aspoň v jednej kampani, "reason": hlavný dôvod, ak nemôže}.
    Kľúč obsahuje MC, feed label a kanál, lebo jeden účet môže mať ten istý item_id vo viacerých MC.
    """
    query = """
        SELECT shopping_product.merchant_center_id, shopping_product.feed_label, shopping_product.channel,
               shopping_product.item_id, shopping_product.title, shopping_product.status, shopping_product.issues
        FROM shopping_product
    """
    out: dict[str, dict] = {}
    for row in ga_service.search(customer_id=customer_id, query=query):
        p = row.shopping_product
        key = f"{p.merchant_center_id}~{p.feed_label}~{p.channel.name}~{p.item_id}"
        ok = p.status.name in ("ELIGIBLE", "ELIGIBLE_LIMITED")
        reason = None
        if not ok:
            # Skutočná chyba produktu má prednosť pred „nie je v žiadnej kampani“, ktoré Google pridáva navyše.
            issues = [(i.error_code, i.description) for i in p.issues if i.ads_severity.name == "ERROR"]
            real = [i for i in issues if i[0] != NOT_IN_CAMPAIGN]
            if real:
                reason = real[0][1]
            elif issues:
                reason = NOT_IN_CAMPAIGN
            else:
                reason = "bez uvedeného dôvodu"
        errors = [i for i in p.issues if i.ads_severity.name == "ERROR"]
        out[key] = {"ok": ok, "reason": reason, "item_id": p.item_id, "title": p.title,
                    "mc": str(p.merchant_center_id),
                    # pre PRODUCT_DISAPPROVED: všetky chyby produktu s popisom a krajinami
                    "codes": [(i.error_code, i.description) for i in errors],
                    "regions": sorted({r for i in errors for r in i.affected_regions})}
    return out


def evaluate_feed(history: dict[str, dict], today_key: str, products: dict[str, dict],
                  thresholds: dict) -> tuple[Alert | None, dict | None]:
    """Porovná dnešný počet produktov, ktoré môžu bežať, s mediánom posledných snímok.

    history: {deň ISO: {"eligible": [kľúče], "total": n}} — predošlé snímky (dnešná sa ignoruje).
    Vracia (alert alebo None, info pre súhrn alebo None). Bez predošlej snímky sa len zbiera základ.
    """
    eligible_now = {k for k, p in products.items() if p["ok"]}
    prior = sorted(d for d in history if d < today_key)[-FEED_BASELINE_DAYS:]
    if not prior:
        return None, {"eligible": len(eligible_now), "baseline": None}
    counts = sorted(len(history[d]["eligible"]) for d in prior)
    mid = len(counts) // 2
    baseline = counts[mid] if len(counts) % 2 else (counts[mid - 1] + counts[mid]) / 2
    info = {"eligible": len(eligible_now), "baseline": baseline}

    drop = baseline - len(eligible_now)
    if baseline <= 0 or drop < thresholds["feed_drop_min_products"] \
            or drop / baseline * 100 < thresholds["feed_drop_pct"]:
        return None, info
    pct = drop / baseline * 100

    # Porovnávací deň = posledný „normálny“ deň (aspoň na úrovni mediánu); z neho sa berie, čo vypadlo.
    ref_day = next(d for d in reversed(prior) if len(history[d]["eligible"]) >= baseline)
    lost = set(history[ref_day]["eligible"]) - eligible_now
    reasons: dict[str, int] = defaultdict(int)
    for k in lost:
        reasons[products[k]["reason"] if k in products else GONE_FROM_MC] += 1
    in_campaign_only = lost and reasons.get(NOT_IN_CAMPAIGN, 0) / len(lost) >= 0.8

    labels = {NOT_IN_CAMPAIGN: "nie sú v žiadnej bežiacej kampani"}
    top = sorted(reasons.items(), key=lambda x: -x[1])[:4]
    reasons_txt = "; ".join(f"{labels.get(r, r)}: {n}" for r, n in top)
    message = (f"Produkty, ktoré môžu bežať v Shoppingu/PMax: {len(eligible_now)} "
               f"(obvykle {baseline:.0f}, -{pct:.0f} %). Oproti {ref_day} prestalo bežať {len(lost)}. "
               f"Dôvody: {reasons_txt or '—'}.")
    if in_campaign_only:
        severity = "STREDNÉ"
        message += (" Väčšina nie je v žiadnej bežiacej kampani: pozastavená Shopping/PMax kampaň alebo zmena "
                    "skupín produktov. Ak to nebol zámer, pozri zmeny v účte.")
    else:
        severity = "KRITICKÉ" if not eligible_now or pct >= 50 else "VYSOKÉ"
        message += " Over Merchant Center → Produkty → Diagnostika a stav feedu."
    return Alert(severity, "FEED_DROP", "účet", message, f"produkty -{pct:.0f} %"), info


def record_feed_snapshot(history: dict[str, dict], today_key: str, products: dict[str, dict],
                         disapproved: dict | None = None) -> dict[str, dict]:
    """Pridá dnešnú snímku a nechá len posledných FEED_HISTORY_DAYS dní. `disapproved` = stav zamietnutí
    (update_disapprovals) pre PRODUCT_DISAPPROVED."""
    history = dict(history)
    history[today_key] = {"eligible": sorted(k for k, p in products.items() if p["ok"]),
                          "total": len(products)}
    if disapproved is not None:
        history[today_key]["disapproved"] = disapproved
    return {d: history[d] for d in sorted(history)[-FEED_HISTORY_DAYS:]}


# --- PRODUCT_DISAPPROVED: nové zamietnutie produktu, ktorý nesie kliky
# FEED_DROP sa ozve až pri výpadku aspoň 20 % produktov; jeden-dva zamietnuté produkty s klikmi pod prahom nespadnú
# („Product page unavailable“ či „Promotional overlay“ pri pár produktoch FEED_DROP nezachytí).
# Zdroj je shopping_product v Google Ads API (kód problému, krajiny), prístup do MC netreba. Váži sa klikmi
# produktov za 30 dní: predané kusy (jedinečný tovar, napr. použitý) majú zamietnutie pre stránku, ale kliky nenesú.
PRODUCT_DISAPPROVED_DEFAULTS = {
    "product_disapproved_high_share": 10.0,   # % klikov Shoppingu/PMax za 30 dní → VYSOKÉ
    "product_disapproved_mid_share": 1.0,     # % klikov → STREDNÉ…
    "product_disapproved_mid_cost": 20.0,     # …alebo aspoň toľko nákladov za 30 dní (EUR, prepočet currency_factors)
}
PRODUCT_CLICK_DAYS = 30
PRODUCT_REMIND_DAYS = (3, 7, 14, 30)          # trvajúce zamietnutie sa pripomenie v tieto dni od prvého nálezu
PRODUCT_TOP = 3                               # produkty vymenované v náleze
PRODUCT_PAGE_CHECK = 3                        # pri zamietnutí pre stránku sa skúsi najviac toľko stránok (HTTP)
# Nie sú chyby produktu: nie je v žiadnej bežiacej kampani (zámer) a vypredané (sklad).
DISAPPROVAL_SKIP = {NOT_IN_CAMPAIGN, "not_eligible_out_of_stock"}
LANDING_CODES = re.compile(r"landing_page|mobile_landing|destination|url_does_not_match|link")
# Čo urobiť prvé podľa kódu problému (prvá zhoda; obrázok pred pravidlami, „unwanted_overlays“ je obrázok).
DISAPPROVAL_ADVICE = [
    (LANDING_CODES, "stránka", "otvor stránku produktu (HTTP stav, presmerovanie, robots.txt, vypredané); po oprave "
                               "`feed_audit.py --verify <kód>`"),
    (re.compile(r"price"), "cena", "cena na stránke oproti feedu (`page_prices.py product <URL>`), akciová cena "
                                   "s dátumami"),
    (re.compile(r"image"), "obrázok", "obrázok bez textu, vodoznaku a prekryvov"),
    (re.compile(r"shipping|weight|tax"), "doprava", "nastavenia dopravy a hmotnosť v Merchant Center"),
    (re.compile(r"gtin|identifier|brand|missing|invalid|attribute"), "údaje feedu",
     "chýbajúci alebo chybný atribút, oprava v doplnkovom feede (Google Sheets)"),
    (re.compile(r"policy|restricted|prohibited|counterfeit|adult|unwanted|health|dangerous"), "pravidlá",
     "preveriť podľa pravidiel a v Merchant Center požiadať o kontrolu"),
]


def disapproval_codes(product: dict) -> list[tuple[str, str]]:
    """Kódy chýb produktu, ktoré sú naozaj chybou feedu alebo stránky: [(kód, popis)]. Produkt, ktorý nie je
    v žiadnej bežiacej kampani, sa nehodnotí (nebežal by ani bez chyby)."""
    codes = product.get("codes") or []
    if product.get("ok") or any(c == NOT_IN_CAMPAIGN for c, _ in codes):
        return []
    return [(c, d) for c, d in codes if c not in DISAPPROVAL_SKIP]


def update_disapprovals(prev: dict, today_key: str, products: dict[str, dict]) -> dict:
    """Stav zamietnutých produktov na dnes: kľúč → {"item", "title", "codes", "since"}. `since` sa prenáša
    z predošlej snímky, kým je produkt zamietnutý; nové zamietnutie má since = dnes."""
    out = {}
    for key, p in products.items():
        codes = disapproval_codes(p)
        if not codes:
            continue
        out[key] = {"item": p.get("item_id", key.split("~")[-1]), "mc": str(p.get("mc") or key.split("~")[0]),
                    "title": p.get("title", ""), "codes": codes, "regions": p.get("regions", []),
                    "since": (prev.get(key) or {}).get("since", today_key)}
    return out


def advice_for(codes: list[str]) -> list[tuple[str, str]]:
    """[(skupina, čo urobiť)] pre kódy, bez opakovania skupiny."""
    out, seen = [], set()
    for code in codes:
        for pattern, group, text in DISAPPROVAL_ADVICE:
            if pattern.search(code or ""):
                if group not in seen:
                    seen.add(group)
                    out.append((group, text))
                break
    return out


def pct1(x: float) -> str:
    return f"{x:.1f}".replace(".", ",")


def disapproval_severity(share: float, cost: float, thresholds: dict) -> str:
    t = {**PRODUCT_DISAPPROVED_DEFAULTS, **thresholds}
    if share >= t["product_disapproved_high_share"]:
        return "VYSOKÉ"
    if share >= t["product_disapproved_mid_share"] or cost >= t["product_disapproved_mid_cost"]:
        return "STREDNÉ"
    return "INFO"


def product_clicks(clicks: dict[tuple[str, str], tuple[float, float]], s: dict) -> tuple[float, float]:
    """Kliky a náklady zamietnutého produktu za 30 dní podľa Merchant Centra a item_id. Starší záznam bez MC
    dostane súčet zo všetkých MC (do najbližšej snímky)."""
    item = str(s["item"]).lower()
    if s.get("mc"):
        return clicks.get((str(s["mc"]), item), (0.0, 0.0))
    hits = [v for (_, i), v in clicks.items() if i == item]
    return (sum(v[0] for v in hits), sum(v[1] for v in hits))


def evaluate_disapprovals(state: dict, today_key: str, first_run: bool,
                          clicks: dict[tuple[str, str], tuple[float, float]],
                          total_clicks: float, thresholds: dict, currency: str = "EUR",
                          page_notes: dict[str, str] | None = None) -> Alert | None:
    """Nález z dnešného stavu zamietnutí (update_disapprovals) a klikov produktov za 30 dní
    ((MC, item_id malými písmenami) → (kliky, náklady)). Ten istý produkt vo viacerých záznamoch stavu (feed label,
    kanál) je jeden riadok, aby sa jeho kliky nezrátali dvakrát (rovnaké ID v dvoch MC dalo
    200 % klikov; preto aj párovanie podľa MC). Hlási nové zamietnutia s klikmi; trvajúce pripomenie
    v dni PRODUCT_REMIND_DAYS, ak spolu nesú aspoň STREDNÝ podiel. Pri prvom behu (bez predošlej snímky) sú
    všetky zamietnutia s klikmi „nové“, aby sa existujúci problém ohlásil aspoň raz."""
    today = date.fromisoformat(today_key)
    groups: dict[tuple[str, str], dict] = {}
    for key, s in state.items():
        g = groups.get((str(s.get("mc") or ""), str(s["item"]).lower()))
        if g is None:
            groups[(str(s.get("mc") or ""), str(s["item"]).lower())] = {
                **s, "key": key, "codes": list(s["codes"]), "regions": list(s.get("regions") or [])}
            continue
        g["codes"] += [c for c in s["codes"] if c not in g["codes"]]
        g["regions"] += [r for r in s.get("regions") or [] if r not in g["regions"]]
        g["since"] = min(g["since"], s["since"])
    rows = []
    for s in groups.values():
        c, cost = product_clicks(clicks, s)
        if c <= 0 and cost <= 0:
            continue
        age = (today - date.fromisoformat(s["since"])).days
        rows.append({**s, "clicks": c, "cost": cost, "age": age,
                     "new": first_run or s["since"] == today_key})
    new = sorted((r for r in rows if r["new"]), key=lambda r: -r["clicks"])
    remind = sorted((r for r in rows if not r["new"] and r["age"] in PRODUCT_REMIND_DAYS), key=lambda r: -r["clicks"])

    def share(rs):
        return sum(r["clicks"] for r in rs) / total_clicks * 100 if total_clicks else 0.0

    def cost_of(rs):
        return sum(r["cost"] for r in rs)

    remind_sev = disapproval_severity(share(remind), cost_of(remind), thresholds) if remind else None
    if remind_sev == "INFO":
        remind = []
    if not new and not remind:
        return None

    def describe(r):
        codes = ", ".join(f"{d or c}" for c, d in r["codes"][:2])
        regions = f", {'/'.join(r['regions'])}" if r.get("regions") else ""
        note = (page_notes or {}).get(r["key"])
        return (f"{r['title'][:60] or r['item']} ({codes}{regions}; {r['clicks']:.0f} klikov, "
                f"{r['cost']:.0f} {currency} za {PRODUCT_CLICK_DAYS} dní" + (f"; stránka: {note}" if note else "") + ")")

    parts = []
    if new:
        sev = disapproval_severity(share(new), cost_of(new), thresholds)
        head = "Zamietnuté produkty s klikmi (prvý beh kontroly, stav dnes)" if first_run else "Nové zamietnutie v Merchant Center"
        parts.append(f"{head}: {sk_count(len(new), 'produkt', 'produkty', 'produktov')} s {pct1(share(new))} % klikov "
                     f"Shoppingu/PMax za {PRODUCT_CLICK_DAYS} dní ({cost_of(new):.0f} {currency}). " + "; ".join(describe(r) for r in new[:PRODUCT_TOP])
                     + (f"; a ďalších {len(new) - PRODUCT_TOP}" if len(new) > PRODUCT_TOP else "") + ".")
    else:
        sev = remind_sev
    if remind:
        oldest = min(r["since"] for r in remind)
        parts.append(f"Trvá: {sk_count(len(remind), 'produkt', 'produkty', 'produktov')} s {pct1(share(remind))} % "
                     f"klikov, zamietnuté od {oldest} "
                     f"(" + "; ".join(describe(r) for r in remind[:PRODUCT_TOP]) + ").")
    codes = [c for r in new + remind for c, _ in r["codes"]]
    tips = advice_for(codes)
    if tips:
        parts.append("Čo prvé: " + "; ".join(f"{g}: {t}" for g, t in tips) + ".")
    short = f"zamietnuté produkty {share(new or remind):.0f} % klikov"
    return Alert(sev, "PRODUCT_DISAPPROVED", "účet", " ".join(parts), short)


def fetch_product_clicks(ga_service, customer_id: str, end: date
                         ) -> tuple[dict[tuple[str, str], tuple[float, float]], float]:
    """Kliky a náklady produktov Shoppingu a PMax za PRODUCT_CLICK_DAYS dní končiacich `end`:
    ({(MC, item_id malými písmenami): (kliky, náklady)}, kliky spolu)."""
    start = end - timedelta(days=PRODUCT_CLICK_DAYS - 1)
    out: dict[tuple[str, str], list[float]] = defaultdict(lambda: [0.0, 0.0])
    total = 0.0
    for r in ga_service.search(customer_id=customer_id, query=f"""
            SELECT segments.product_merchant_id, segments.product_item_id, metrics.clicks, metrics.cost_micros
            FROM shopping_performance_view
            WHERE segments.date BETWEEN '{start}' AND '{end}' AND metrics.clicks > 0"""):
        row = out[(str(r.segments.product_merchant_id), r.segments.product_item_id.lower())]
        row[0] += r.metrics.clicks
        row[1] += r.metrics.cost_micros / 1e6
        total += r.metrics.clicks
    return {k: (v[0], v[1]) for k, v in out.items()}, total


def landing_page_notes(rows: list[dict], merchant_ids: set[str]) -> dict[str, str]:
    """Pri zamietnutí pre stránku skúsi HTTP najviac PRODUCT_PAGE_CHECK najklikanejších stránok (odkaz z Merchant
    API, kľúč service accountu; bez neho nič). Kľúč produktu → krátky stav stránky."""
    try:
        import feed_audit
        from merchant_api import list_products, session
        s = session()
        links = {}
        for mc in merchant_ids:
            for p in list_products(s, mc):
                link = (p.get("productAttributes") or {}).get("link")
                if link:
                    links[(str(mc), str(p.get("offerId", "")).lower())] = link
    except (SystemExit, Exception):     # bez kľúča alebo prístupu do MC sa stránky neskúšajú
        return {}
    samples, seen = [], set()
    for r in rows:                      # odkaz z toho MC, v ktorom je produkt zamietnutý; tú istú stránku raz
        url = links.get((str(r.get("mc")), str(r["item"]).lower()))
        if url and url not in seen:
            seen.add(url)
            samples.append({"code": r["codes"][0][0], "offer": r["key"], "url": url, "clicks": r["clicks"]})
    samples = samples[:PRODUCT_PAGE_CHECK]
    notes = {}
    for row in feed_audit.check_pages(samples):
        if row.get("throttled"):
            notes[row["offer"]] = "web obmedzil počet požiadaviek, neoverené"
            continue
        problem = feed_audit.page_problem(row)
        notes[row["offer"]] = problem or (f"teraz odpovedá HTTP {row.get('status')} bez presmerovania: mohol to byť "
                                          f"dočasný výpadok, Merchant Center produkt prekontroluje sám")
    return notes

# --- ROBOTS_BLOCK: robots.txt zakazuje robotom Googlu cieľové stránky reklám
# Blokovanie AI robotov (`User-agent: *` + `Disallow: /`) zablokuje aj Googlebot a Storebot-Google bez vlastnej
# sekcie; Shopping potom stratí produkty bez chyby v účte (kliky na 13 % na štyri dni, návrat deň po
# oprave). FEED_DROP sa ozve, až keď Merchant Center produkty zamietne; robots.txt to povie v ten istý deň.
ROBOTS_URLS = 10            # koľko najklikanejších cieľových stránok za 7 dní sa skúša (plus úvodná stránka webu)
SHOPPING_CHANNELS = {"SHOPPING", "PERFORMANCE_MAX"}


def fetch_landing_urls(ga_service, customer_id: str, prefix: str | None = None) -> list[dict]:
    """Najklikanejšie cieľové stránky za 7 dní: [{"url", "clicks", "shopping"}], bez šablóny sledovania a query.

    landing_page_view vracia aj produktové stránky Shoppingu.
    """
    query = """
        SELECT landing_page_view.unexpanded_final_url, campaign.name, campaign.advertising_channel_type,
               metrics.clicks
        FROM landing_page_view
        WHERE segments.date DURING LAST_7_DAYS AND metrics.clicks > 0
    """
    per_url: dict[str, dict] = {}
    for row in ga_service.search(customer_id=customer_id, query=query):
        if prefix and not row.campaign.name.startswith(prefix):
            continue
        url = row.landing_page_view.unexpanded_final_url.split("{", 1)[0].split("?", 1)[0].split("#", 1)[0]
        if not url.startswith("http"):
            continue
        item = per_url.setdefault(url, {"url": url, "clicks": 0, "shopping": False})
        item["clicks"] += row.metrics.clicks
        item["shopping"] |= row.campaign.advertising_channel_type.name in SHOPPING_CHANNELS
    return sorted(per_url.values(), key=lambda x: -x["clicks"])


def robots_alerts(urls: list[dict], robots: dict[str, tuple[str, str | None, str]]) -> list[Alert]:
    """Nálezy z robots.txt pre najklikanejšie cieľové stránky.

    urls: z fetch_landing_urls; robots: {https://host: (stav, text, popis)} z robots_txt.fetch.
    Googlebot a AdsBot-Google sa skúšajú na všetkých stránkach, Storebot-Google (Shopping) len na stránkach
    zo Shoppingu a PMax. KRITICKÉ: Googlebot alebo AdsBot-Google, VYSOKÉ: len Storebot-Google (či Storebot bez
    vlastnej sekcie berie „*“, alebo sekciu Googlebot, Google výslovne neuvádza; riadime sa RFC 9309).
    """
    import robots_txt
    from urllib.parse import urlsplit

    if not urls:
        return []
    total_clicks = sum(u["clicks"] for u in urls) or 1
    sample = urls[:ROBOTS_URLS]
    hosts = {}
    for u in sample:
        parts = urlsplit(u["url"])
        hosts.setdefault(f"{parts.scheme}://{parts.netloc}", True)
    tested = list(sample) + [{"url": h + "/", "clicks": 0, "shopping": True}
                             for h in hosts if not any(u["url"] == h + "/" for u in sample)]

    alerts: list[Alert] = []
    blocked: dict[str, list[tuple[dict, dict]]] = defaultdict(list)   # robot -> [(url, výsledok)]
    for host in hosts:
        state, text, desc = robots.get(host, ("unreachable", None, f"{host}/robots.txt: nestiahnuté"))
        if state == "unreachable":
            alerts.append(Alert(
                "STREDNÉ", "ROBOTS_UNREACHABLE", "účet",
                f"robots.txt neodpovedá ({desc}). Pri chybe 5xx alebo 429 Google prehľadávanie webu dočasne "
                f"zastaví; ak to trvá aj zajtra, over web a hosting.",
                "robots.txt neodpovedá",
            ))
            continue
        for u in tested:
            if not u["url"].startswith(host):
                continue
            agents = ("Googlebot", "AdsBot-Google") + (("Storebot-Google",) if u["shopping"] else ())
            for agent, res in robots_txt.check(text or "", u["url"], agents).items():
                if not res["allowed"]:
                    blocked[agent].append((u, res))

    for agent, items in blocked.items():
        clicks = sum(u["clicks"] for u, _ in items)
        u, res = max(items, key=lambda x: x[0]["clicks"])
        group = "vlastná sekcia" if res["group"] == agent else f"sekcia „{res['group']}“"
        purpose = {"Googlebot": "Google stránky neprehľadá (organika, kontrola produktov)",
                   "AdsBot-Google": "Google nevie skontrolovať cieľové stránky reklám, hrozí zamietnutie",
                   "Storebot-Google": "Merchant Center nevie overiť produktové stránky, produkty vypadnú zo Shoppingu"}
        alerts.append(Alert(
            "VYSOKÉ" if agent == "Storebot-Google" else "KRITICKÉ", "ROBOTS_BLOCK", "účet",
            f"robots.txt zakazuje {agent} {len(items)} z {len(tested)} skúšaných stránok "
            f"({clicks / total_clicks * 100:.0f} % klikov za 7 dní), pravidlo `{res['rule']}` ({group}), "
            f"napr. {u['url']}. {purpose[agent]}. Častá príčina: blokovanie AI robotov cez `User-agent: *`; "
            f"robotom Googlu treba vlastnú sekciu s `Allow: /`.",
            f"robots.txt blokuje {agent}",
        ))
    return alerts


CHANGE_LIMIT = 200


def fetch_external_changes(ga_service, customer_id: str, days: int, target_day: date,
                           our_emails: list[str], prefix: str | None = None):
    """Zmeny v účte za `days` dní do vyhodnocovaného dňa (vrátane dňa behu).

    Vynecháva LEN naše vlastné zásahy cez API/skripty (client_type API/SCRIPTS **a** e-mail z our_emails).
    API zásah z cudzieho alebo neznámeho účtu (iná agentúra, externý nástroj) sa hlási ako zmena.
    Vracia (zmeny, bol_dosiahnutý_limit).
    """
    # change_event vyžaduje OHRANIČENÝ rozsah (obe strany) a povinný LIMIT; okno max 30 dní dozadu od dneška.
    start = target_day - timedelta(days=days - 1)
    end = max(target_day, date.today()) + timedelta(days=1)
    ours = {e.lower() for e in our_emails}
    query = f"""
        SELECT change_event.change_date_time, change_event.user_email, change_event.client_type,
               change_event.change_resource_type, change_event.changed_fields, change_event.campaign,
               change_event.resource_change_operation
        FROM change_event
        WHERE change_event.change_date_time BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'
        ORDER BY change_event.change_date_time DESC
        LIMIT {CHANGE_LIMIT}
    """
    out = []
    rows = list(ga_service.search(customer_id=customer_id, query=query))
    for row in rows:
        ev = row.change_event
        client_type = ev.client_type.name
        email = (ev.user_email or "").lower()
        if client_type in ("GOOGLE_ADS_API", "GOOGLE_ADS_SCRIPTS") and email in ours:
            continue  # naše vlastné zásahy (skripty, Claude/Codex cez API)
        if prefix and ev.campaign:
            camp_name = _campaign_names.get(customer_id, {}).get(ev.campaign)
            if camp_name is not None and not camp_name.startswith(prefix):
                continue  # zdieľaný účet: zmena v kampani iného klienta
        out.append({
            "when": ev.change_date_time[:16],
            "who": ev.user_email or "—",
            "client_type": client_type,
            "resource": ev.change_resource_type.name,
            "operation": ev.resource_change_operation.name,
            "fields": list(ev.changed_fields.paths),
        })
    return out, len(rows) >= CHANGE_LIMIT


CHANGE_FIELDS_SHOWN = 6     # zmenených polí na typ zdroja; zvyšok sa len spočíta


def describe_changes(changes: list[dict]) -> str:
    """Zmeny jedného autora za deň po typoch zdrojov s presnými poľami (nič nezhŕňať, jedno nastavenie
    polohy pohne výsledkom viac než rozpočet). Pri vytvorení a odstránení sa polia nevypisujú, len počet."""
    by_resource: dict[str, dict] = defaultdict(lambda: {"fields": set(), "CREATE": 0, "REMOVE": 0})
    for ch in changes:
        entry = by_resource[ch["resource"]]
        if ch.get("operation") in ("CREATE", "REMOVE"):
            entry[ch["operation"]] += 1
        else:
            entry["fields"].update(ch.get("fields") or [])
    parts = []
    for resource, entry in sorted(by_resource.items()):
        details = []
        fields = sorted(entry["fields"])
        if fields:
            details.append(", ".join(fields[:CHANGE_FIELDS_SHOWN])
                           + (f" +{len(fields) - CHANGE_FIELDS_SHOWN} ďalšie" if len(fields) > CHANGE_FIELDS_SHOWN
                              else ""))
        if entry["CREATE"]:
            details.append(f"{entry['CREATE']}× nové")
        if entry["REMOVE"]:
            details.append(f"{entry['REMOVE']}× odstránené")
        parts.append(f"{resource}: {'; '.join(details)}" if details else resource)
    return " · ".join(parts)


# CONV_SHIFT: dve akcie, ktoré merajú to isté (tag v Ads a nákup z GA4), sa pri zmene dopytu hýbu spolu. Posun ich
# podielu je zmena v meraní (tag, consent, nová alebo duplicitná akcia). Výpočet: scripts/stat_models.py, cusum_shift.
SHIFT_GROUPS = [("nákupy", {"PURCHASE"}),
                ("dopyty", {"SUBMIT_LEAD_FORM", "IMPORTED_LEAD", "QUALIFIED_LEAD", "CONVERTED_LEAD", "REQUEST_QUOTE",
                            "BOOK_APPOINTMENT", "SIGNUP"})]
SHIFT_WINDOW_DAYS = 56          # 4 týždne základ + 4 týždne sledované
SHIFT_SKIP_LAST_DAYS = 2        # import z GA4 chodí s oneskorením, posledné dni by sfalšovali podiel
SHIFT_MIN_BASE = 10             # každá z dvoch akcií aspoň toľko konverzií v základe


def fetch_action_days(ga_service, customer_id: str, start: date, end: date, prefix: str | None = None) -> dict:
    """Konverzie podľa dátumu konverzie po akciách a dňoch (aj sekundárne akcie): {akcia: {"cat", "days": {deň: n}}}."""
    query = f"""
        SELECT campaign.name, segments.date, segments.conversion_action_name, segments.conversion_action_category,
               metrics.all_conversions_by_conversion_date
        FROM campaign
        WHERE segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'
          AND campaign.experiment_type = 'BASE' AND metrics.all_conversions_by_conversion_date > 0
    """
    out: dict = {}
    for row in ga_service.search(customer_id=customer_id, query=query):
        if prefix and not row.campaign.name.startswith(prefix):
            continue
        a = out.setdefault(row.segments.conversion_action_name,
                           {"cat": row.segments.conversion_action_category.name, "days": defaultdict(float)})
        a["days"][date.fromisoformat(row.segments.date)] += row.metrics.all_conversions_by_conversion_date
    return out


def shift_pair(actions: dict, in_base, pair: list[str] | None) -> tuple[str, str, str, bool] | None:
    """Dvojica akcií pre CONV_SHIFT: (skupina, a, b, potvrdená). Potvrdená = `conv_shift_pair` účtu. Inak dve
    najväčšie akcie s ROVNAKOU kategóriou v základe: rôzne kategórie (formulár a kvalifikovaný lead) sú rôzne
    kroky lievika s obchodným pomerom, nie dve merania toho istého (audit 22. 10. 2026)."""
    label_of = lambda cat: next((label for label, cats in SHIFT_GROUPS if cat in cats), "konverzií")
    if pair:
        a, b = pair
        if a in actions and b in actions and min(in_base(actions[a]), in_base(actions[b])) >= SHIFT_MIN_BASE:
            return label_of(actions[a]["cat"]), a, b, True
        return None
    for label, cats in SHIFT_GROUPS:
        best = None
        for cat in sorted(cats):
            acts = sorted((n for n, x in actions.items() if x["cat"] == cat), key=lambda n: -in_base(actions[n]))
            if len(acts) >= 2 and in_base(actions[acts[1]]) >= SHIFT_MIN_BASE and (
                    best is None or in_base(actions[acts[1]]) > in_base(actions[best[1]])):
                best = (acts[0], acts[1])
        if best:
            return label, best[0], best[1], False
    return None


def measurement_shift(actions: dict, start: date, end: date, pair: list[str] | None = None) -> dict | None:
    """Posun v podiele dvoch akcií, ktoré merajú to isté (dvojica podľa shift_pair, každá akcia aspoň SHIFT_MIN_BASE
    konverzií v základe). Bez dvojice None (účet nemá druhé meranie, alebo potvrdená dvojica nemá dáta)."""
    import stat_models
    base_end = start + timedelta(days=stat_models.CUSUM_BASELINE_DAYS - 1)
    in_base = lambda a: sum(n for d, n in a["days"].items() if start <= d <= base_end)
    found = shift_pair(actions, in_base, pair)
    if not found:
        return None
    label, a, b, confirmed = found
    days, d = [], start
    while d <= end:
        x, y = actions[a]["days"].get(d, 0.0), actions[b]["days"].get(d, 0.0)
        days.append((d, x + y, x))
        d += timedelta(days=1)
    r = stat_models.cusum_shift(days, binomial=True)
    return r and r | {"group": label, "a": a, "b": b, "confirmed": confirmed}


MIGRATION_FIELDS = {"aca_migration_date_time": "AI Max", "broad_match_migration_date_time": "voľnú zhodu"}


def fetch_migrations(ga_service, customer_id: str, start: date, prefix: str | None = None) -> list[dict]:
    """Automatické migrácie kampaní Googlom (AI Max, voľná zhoda) od `start`. V change_event nie sú, preto by ich
    EXTERNAL nezachytil; dátum je pole kampane (API v25.1+, knižnica google-ads 33.0.0)."""
    query = f"""
        SELECT campaign.name, campaign.status, {', '.join('campaign.' + f for f in MIGRATION_FIELDS)}
        FROM campaign
        WHERE campaign.status != 'REMOVED' AND campaign.experiment_type = 'BASE'
    """
    out = []
    for row in ga_service.search(customer_id=customer_id, query=query):
        c = row.campaign
        if prefix and not c.name.startswith(prefix):
            continue
        for field, what in MIGRATION_FIELDS.items():
            when = getattr(c, field)
            if when and date.fromisoformat(when[:10]) >= start:
                out.append({"campaign": c.name, "what": what, "when": when[:16], "status": c.status.name})
    return out


# customer_id -> {resource_name kampane: názov}; plní check_account, aby sa zmeny dali filtrovať prefixom
_campaign_names: dict[str, dict[str, str]] = {}


# CONV_DROP + GA4: Google Ads nerozlíši rozbité meranie od nižšieho konverzného pomeru, treba druhý zdroj (
#). GA4 sa volá len pri náleze, 4 volania na účet.
# Návštevnosť sú zapojené relácie bez kanála Direct: boti vedia na desktope pridať státisíce relácií, aj zapojených,
# všetky v Direct, a týždeň na týždeň kolíšu o desiatky percent. Konverzie sú za celý web.
GA4_FUNNEL = [("view_item", "zobrazenie produktu"), ("add_to_cart", "košík"), ("begin_checkout", "pokladňa"),
              ("purchase", "nákup")]
GA4_DEVICES = {"mobile": "mobile", "desktop": "počítači"}
GA4_HOLD_PCT = -25          # konverzie v GA4 klesli menej → GA4 pokles nevidí
GA4_FALL_PCT = -40          # klesli aspoň o toľko → padajú aj v GA4
GA4_MIN_BASE = 5            # konverzií za predošlých 7 dní, od ktorých sa robí verdikt (aj krok lievika, zariadenie)
GA4_TRAFFIC_DROP_PCT = -30  # pokles zapojených relácií, od ktorého je príčinou aj návštevnosť
GA4_STEP_DROP_PCT = -30     # pokles pomeru medzi dvoma krokmi lievika
GA4_DEVICE_GAP = 40         # p. b. rozdielu medzi mobilom a počítačom


def fetch_ga4_window(property_id: str, start: date, end: date) -> dict[str, dict[str, float]]:
    """GA4 celý web po zariadeniach: {zariadenie: {sessions, key_events, view_item, …, purchase}}."""
    from landing_page_priority import ga4_report  # GA4 Data API cez gcloud ADC; import až pri náleze
    out: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    s, e = start.isoformat(), end.isoformat()
    for device, channel, sessions, key_events in ga4_report(property_id, s, e,
                                                            ["deviceCategory", "sessionDefaultChannelGroup"],
                                                            ["engagedSessions", "keyEvents"]):
        if channel != "Direct":
            out[device]["sessions"] += float(sessions)
        out[device]["key_events"] += float(key_events)
    steps = {name for name, _ in GA4_FUNNEL}
    for event, device, count in ga4_report(property_id, s, e, ["eventName", "deviceCategory"], ["eventCount"]):
        if event in steps:
            out[device][event] += float(count)
    return {d: dict(v) for d, v in out.items()}


def ga4_diagnosis(now: dict, prev: dict, metric: str | None) -> str:
    """Text k CONV_DROP z dvoch okien GA4 (fetch_ga4_window). Konverzia: nákup pri e-shope, kľúčové udalosti
    pri lead gene; bez poľa metric nákup, ak ho GA4 má."""
    def total(data: dict, key: str) -> float:
        return sum(v.get(key, 0.0) for v in data.values())

    def pct(cur: float, base: float) -> str:
        change = pct_change(cur, base)
        return "—" if change is None else f"{change:+.0f} %"

    key = "purchase" if metric == "value" or (metric is None and total(prev, "purchase") > 0) else "key_events"
    label = "nákupy" if key == "purchase" else "kľúčové udalosti"
    c_now, c_prev = total(now, key), total(prev, key)
    s_now, s_prev = total(now, "sessions"), total(prev, "sessions")
    text = (f"GA4 (celý web, tie isté okná): {label} {c_prev:.0f} → {c_now:.0f} ({pct(c_now, c_prev)}), "
            f"zapojené relácie bez priameho prístupu {pct(s_now, s_prev)}. ")
    if c_prev < GA4_MIN_BASE:
        return text + "Na verdikt je v GA4 málo konverzií, over ručne."
    conv_change = pct_change(c_now, c_prev)
    traffic_change = pct_change(s_now, s_prev)
    if conv_change > GA4_HOLD_PCT:
        return text + ("GA4 pokles nevidí → pravdepodobne meranie v Google Ads (konverzná akcia, tag Ads, consent, "
                       "import z GA4), nie web ani dopyt.")
    if conv_change > GA4_FALL_PCT:
        text += "GA4 klesá miernejšie než Ads → zmiešaný signál, over meranie v Ads aj web."
    elif traffic_change is not None and traffic_change <= GA4_TRAFFIC_DROP_PCT:
        text += "Klesla aj návštevnosť celého webu → menej návštev aj mimo Ads, nielen meranie."
    else:
        text += ("Pokles je aj v GA4 pri držiacej návštevnosti → web (pokladňa, platba, formulár) alebo meranie "
                 "na webe (dataLayer, GTM, consent), nie len Google Ads.")

    # Krok lievika s najväčším prepadom pomeru (len e-shop; kroky, ktoré GA4 nemá, sa preskočia)
    if key == "purchase":
        present = [(n, lbl) for n, lbl in GA4_FUNNEL if total(prev, n) > 0]
        worst = None
        for (a, a_lbl), (b, b_lbl) in zip(present, present[1:]):
            if total(prev, b) < GA4_MIN_BASE or total(now, a) == 0:
                continue
            change = pct_change(total(now, b) / total(now, a), total(prev, b) / total(prev, a))
            if change is not None and (worst is None or change < worst[0]):
                worst = (change, a_lbl, b_lbl)
        if worst and worst[0] <= GA4_STEP_DROP_PCT:
            text += f" Najväčší prepad v lieviku: {worst[1]} → {worst[2]} (pomer {worst[0]:+.0f} %)."

    # Mobil oproti počítaču: rozbitá pokladňa na mobile sa schová v miernom celkovom poklese
    changes = {}
    for device, name in GA4_DEVICES.items():
        base = prev.get(device, {}).get(key, 0.0)
        if base >= GA4_MIN_BASE:
            changes[name] = pct_change(now.get(device, {}).get(key, 0.0), base)
    if len(changes) == 2:
        (worse, w), (better, b) = sorted(changes.items(), key=lambda kv: kv[1])
        if b - w >= GA4_DEVICE_GAP and w <= GA4_FALL_PCT:
            text += f" Prepad je hlavne na {worse} ({w:+.0f} % oproti {b:+.0f} % na {better})."
    return text


# Zmena merania: keď sa akcia prestane počítať do stĺpca Konverzie (sekundárna, skrytá, cieľ mimo biddingu), stĺpec
# klesne, hoci sa na webe nič nepokazilo. Zmeny konverzných akcií v change_event nie sú (typ zdroja tam chýba), preto
# (1) CONV_DROP porovná obe okná aj len cez akcie, ktoré sa počítajú dnes, a (2) denná snímka nastavení akcií ukáže
# zmenu v deň, keď nastala, aj keď ju urobil klient. Typický prípad: kliky na e-mail a telefón prepnuté na sekundárne,
# keď tvorili takmer všetky konverzie; bez toho by denná kontrola celý týždeň hlásila KRITICKÝ CONV_DROP.
CONV_STATE_PATH = OUT_DIR / "konverzie-stav.json"
CONV_CHANGES_KEEP_DAYS = 35     # koľko dní držíme zachytené zmeny (CONV_DROP pozerá 14 dní dozadu)
CONV_TOP_ACTIONS = 3            # koľko akcií s najväčším poklesom vypísať pri CONV_DROP
CONV_CHANGES_SHOWN = 6
COUNTING_SK = {"ONE_PER_CLICK": "jedna", "MANY_PER_CLICK": "každá"}
QUIET_STATUSES = {"HIDDEN", "REMOVED"}  # akcie z importu GA4 vznikajú skryté; v snímke ich zmeny nehlásime


def fetch_conv_actions(ga_service, customer_id: str) -> dict[str, dict]:
    """Dnešné nastavenie konverzných akcií: {resource_name: {name, status, primary, include, counting, category}}.

    include = include_in_conversions_metric: akcia sa dnes počíta do stĺpca Konverzie (primárna a jej cieľ je
    v biddingu účtu). Kampaň s vlastnými cieľmi to môže mať inak, na úrovni účtu je to najbližší údaj."""
    query = """
        SELECT conversion_action.resource_name, conversion_action.name, conversion_action.status,
               conversion_action.primary_for_goal, conversion_action.include_in_conversions_metric,
               conversion_action.counting_type, conversion_action.category
        FROM conversion_action
    """
    out = {}
    for row in ga_service.search(customer_id=customer_id, query=query):
        c = row.conversion_action
        out[c.resource_name] = {"name": c.name, "status": c.status.name, "primary": c.primary_for_goal,
                                "include": c.include_in_conversions_metric, "counting": c.counting_type.name,
                                "category": c.category.name}
    return out


def fetch_action_conversions(ga_service, customer_id: str, start: date, end: date,
                             prefix: str | None = None) -> dict[str, dict]:
    """Stĺpec Konverzie (metrics.conversions, ten istý ako v CONV_DROP) po akciách: {resource_name: {name, conv}}."""
    query = f"""
        SELECT campaign.name, segments.conversion_action, segments.conversion_action_name, metrics.conversions
        FROM campaign
        WHERE segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'
          AND campaign.experiment_type = 'BASE' AND metrics.conversions > 0
    """
    out: dict[str, dict] = {}
    for row in ga_service.search(customer_id=customer_id, query=query):
        if prefix and not row.campaign.name.startswith(prefix):
            continue
        a = out.setdefault(row.segments.conversion_action, {"name": row.segments.conversion_action_name, "conv": 0.0})
        a["conv"] += row.metrics.conversions
    return out


def measurement_split(prev: dict, now: dict, actions: dict, counted_after: frozenset | set = frozenset()) -> dict:
    """Rozdelí stĺpec Konverzie dvoch okien na akcie, ktoré sa dnes počítajú, a tie, ktoré sa prestali počítať.

    prev, now: {resource_name: {name, conv}} (fetch_action_conversions); actions: dnešné nastavenie
    (fetch_conv_actions); counted_after: akcie s konverziami v stĺpci Konverzie PO vyhodnocovanom dni. Taká akcia sa
    počítala ešte po oboch oknách, prestala až neskôr (historický beh), takže jej pokles v oknách je skutočný a ostáva
    v porovnaní (napr. historický beh za september, keď sa akcia prepla na sekundárnu až v októbri). Akcia, ktorú
    nastavenie nepozná, sa berie ako počítaná. Vracia
    {"prev_kept", "now_kept", "left": [(názov, predtým, teraz, prečo)], "drops": [(názov, predtým, teraz)]};
    drops sú počítané akcie s poklesom, od najväčšieho."""
    def why_not_counted(a: dict) -> str:
        if a["status"] == "REMOVED":
            return "odstránená"
        if a["status"] == "HIDDEN":
            return "skrytá"
        return "sekundárna" if not a["primary"] else "primárna, no jej cieľ nie je v biddingu účtu"

    left, kept = [], []
    for res in set(prev) | set(now):
        name = (prev.get(res) or now[res])["name"]
        p, n = prev.get(res, {}).get("conv", 0.0), now.get(res, {}).get("conv", 0.0)
        a = actions.get(res)
        if a is not None and not a["include"] and res not in counted_after:
            left.append((name, p, n, why_not_counted(a)))
        else:
            kept.append((name, p, n))
    return {"prev_kept": sum(k[1] for k in kept), "now_kept": sum(k[2] for k in kept),
            "left": sorted(left, key=lambda x: (-x[1], x[0])),
            "drops": sorted((k for k in kept if k[1] > k[2]), key=lambda x: (x[2] - x[1], x[0]))}


def diff_conv_actions(before: dict, after: dict) -> list[dict]:
    """Zmeny nastavenia konverzných akcií medzi dvoma snímkami: [{"action", "text", "lost"}].

    lost = akcia sa prestala počítať do Konverzií (mení, na čo optimalizuje Smart Bidding). Akcie skryté alebo
    odstránené v oboch snímkach sa preskočia, rovnako nová skrytá akcia (import z GA4 ich zakladá sám)."""
    out = []
    for res in sorted(set(before) | set(after), key=lambda r: ((after.get(r) or before[r])["name"], r)):
        b, a = before.get(res), after.get(res)
        if b is None:
            if a["status"] not in QUIET_STATUSES:
                counted = "počíta sa" if a["include"] else "nepočíta sa"
                out.append({"action": a["name"], "resource": res, "lost": False,
                            "text": f"nová akcia „{a['name']}“ ({counted} do Konverzií, {a['category']}, počítanie "
                                    f"{COUNTING_SK.get(a['counting'], a['counting'])})"})
            continue
        if a is None:
            if b["status"] not in QUIET_STATUSES:
                out.append({"action": b["name"], "resource": res, "lost": b["include"],
                            "text": f"akcia „{b['name']}“ zmizla z účtu"})
            continue
        if b["status"] in QUIET_STATUSES and a["status"] in QUIET_STATUSES:
            continue
        parts = []
        if b["include"] != a["include"]:
            parts.append("začala sa počítať do Konverzií" if a["include"] else "prestala sa počítať do Konverzií")
        if b["primary"] != a["primary"]:
            parts.append("sekundárna → primárna" if a["primary"] else "primárna → sekundárna")
        if b["counting"] != a["counting"]:
            parts.append(f"počítanie {COUNTING_SK.get(b['counting'], b['counting'])} → "
                         f"{COUNTING_SK.get(a['counting'], a['counting'])}")
        if b["status"] != a["status"]:
            parts.append(f"stav {b['status']} → {a['status']}")
        if b["category"] != a["category"]:
            parts.append(f"kategória {b['category']} → {a['category']}")
        if b["name"] != a["name"]:
            parts.append(f"premenovaná z „{b['name']}“")
        if parts:
            out.append({"action": a["name"], "resource": res, "lost": b["include"] and not a["include"],
                        "text": f"„{a['name']}“: {', '.join(parts)}"})
    return out


# Log našich zápisov (scripts/ads_write.py): zmenu konverznej akcie z neho denná kontrola spozná ako vlastnú
API_LOG_DIR = ROOT / "operations" / "api-zapisy"
CONV_WRITE_RESOURCES = {"conversion_action", "customer_conversion_goal", "campaign_conversion_goal",
                        "conversion_goal_campaign_config", "custom_conversion_goal"}


def our_conv_writes(client_key: str, since: str, log_dir: Path = API_LOG_DIR) -> list[dict]:
    """Naše zápisy do konverzných akcií a cieľov od dňa `since` (ISO) z logu ads_write.py."""
    try:
        with open(log_dir / f"{client_key}.csv", encoding="utf-8") as fh:
            return [r for r in csv.DictReader(fh) if r["zdroj"] in CONV_WRITE_RESOURCES and r["cas"][:10] >= since]
    except FileNotFoundError:
        return []


def conv_settings_alert(changes: list[dict], after: dict, before_day: str, ours: list[dict] = ()) -> Alert | None:
    """Nález CONV_SETTINGS zo zmien medzi snímkami (diff_conv_actions). ours: naše zápisy z logu ads_write.py
    od predošlej snímky; keď pokryjú všetky zmenené akcie, nález je INFO s menom skriptu."""
    if not changes:
        return None
    lost = any(c["lost"] for c in changes)
    none_left = lost and not any(a["include"] and a["status"] == "ENABLED" for a in after.values())
    ours_actions = {r["resource_name"] for r in ours if r["zdroj"] == "conversion_action"}
    all_ours = all(c.get("resource") in ours_actions for c in changes)
    severity = "KRITICKÉ" if none_left else "INFO" if all_ours else "VYSOKÉ" if lost else "STREDNÉ"
    text = (f"Od kontroly {before_day} sa zmenilo nastavenie konverzných akcií: "
            + "; ".join(c["text"] for c in changes[:CONV_CHANGES_SHOWN])
            + (f" (+{len(changes) - CONV_CHANGES_SHOWN} ďalšie)" if len(changes) > CONV_CHANGES_SHOWN else "") + ". ")
    if none_left:
        text += "Do Konverzií sa teraz nepočíta žiadna akcia: Smart Bidding nemá na čo optimalizovať. "
    elif lost:
        text += ("Mení to, na čo optimalizuje Smart Bidding, a stĺpec Konverzie odteraz nie je porovnateľný "
                 "s minulosťou. ")
    who = "; ".join(sorted({f"{r['skript']} ({r['cas']})" for r in ours}))
    if all_ours:
        text += f"Náš zápis cez API: {who}."
    else:
        text += ("Autora API nepovie (zmeny konverzných akcií nie sú v histórii zmien). Ak to nebol náš zásah (log "
                 "klienta), over to s klientom.")
        if who:
            text += f" V logu našich zápisov je od poslednej kontroly: {who}."
    return Alert(severity, "CONV_SETTINGS", "účet", text, "zmena konverzných akcií")


def record_conv_snapshot(state: dict, today_key: str, actions: dict, changes: list[dict]) -> dict:
    """Nová snímka účtu: dnešné nastavenie akcií + zachytené zmeny za posledných CONV_CHANGES_KEEP_DAYS dní."""
    keep_from = (date.fromisoformat(today_key) - timedelta(days=CONV_CHANGES_KEEP_DAYS)).isoformat()
    history = [c for c in state.get("changes", []) if c["date"] >= keep_from]
    return {"date": today_key, "actions": actions, "changes": history + [c | {"date": today_key} for c in changes]}


def short_date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day}. {d.month}."


# --- OFFLINE_UPLOAD: stav uploadu offline konverzií (import klikov z CRM, serverové meranie ako serverové meranie)
UPLOAD_BAD_STATUSES = {"NEEDS_ATTENTION": "treba riešiť", "NO_RECENT_UPLOAD": "žiadny nedávny upload"}
UPLOAD_CLIENTS = {"GOOGLE_ADS_API": "API", "GOOGLE_ADS_WEB_CLIENT": "ručne v rozhraní", "ZAPIER": "Zapier",
                  "SALESFORCE": "Salesforce", "GOOGLE_ADS_SCRIPTS": "skripty Google Ads"}
# Najčastejšie kódy chýb uploadu (ConversionUploadError) s výkladom; ostatné sa vypíšu len kódom
UPLOAD_ERRORS = {
    "EXPIRED_EVENT": "klik je starší než okno konverzie akcie",
    "CONVERSION_PRECEDES_EVENT": "čas konverzie je pred klikom, zvyčajne zlé časové pásmo",
    "TOO_RECENT_EVENT": "klik je mladší než 6 hodín",
    "EVENT_NOT_FOUND": "klik sa nenašiel (iný účet, zlý identifikátor)",
    "CLICK_NOT_FOUND": "klik sa nenašiel (iný účet, zlý identifikátor)",
    "UNPARSEABLE_GCLID": "nečitateľný gclid (orezaný alebo upravený)",
    "INVALID_CUSTOMER_FOR_CLICK": "klik patrí inému účtu",
    "GBRAID_WBRAID_BOTH_SET": "v riadku je viac identifikátorov kliku naraz",
    "CUSTOM_VARIABLE_NOT_ENABLED": "vlastná premenná nie je v účte zapnutá",
    "NO_CONVERSION_ACTION_FOUND": "konverzná akcia neexistuje alebo nie je aktívna",
    "INVALID_CONVERSION_ACTION_TYPE": "akcia nie je typu import klikov",
    "ORDER_ID_ALREADY_IN_USE": "ID objednávky už bolo nahraté",
    "DUPLICATE_ORDER_ID": "duplicitné ID objednávky v uploade",
    "CLICK_CONVERSION_ALREADY_EXISTS": "konverzia z tohto kliku už existuje",
    "CONVERSION_TRACKING_NOT_ENABLED_AT_IMPRESSION_TIME": "meranie konverzií v čase kliku nebolo zapnuté",
    "CUSTOMER_NOT_ACCEPTED_CUSTOMER_DATA_TERMS": "účet nemá prijaté podmienky zákazníckych údajov",
}


def fetch_upload_summaries(ga_service, customer_id: str) -> list[dict]:
    """Súhrn uploadov offline konverzií po akciách (offline_conversion_upload_conversion_action_summary).

    Zdroj pozná len dnešný stav: hodnotenie Googlu, posledný upload a posledných 7 uploadov (daily_summaries)
    s počtom úspešných, zlyhaných a čakajúcich, plus upozornenia s kódom chyby a jej podielom. Účet bez uploadov
    vráti prázdny zoznam."""
    query = """
        SELECT offline_conversion_upload_conversion_action_summary.conversion_action_id,
               offline_conversion_upload_conversion_action_summary.conversion_action_name,
               offline_conversion_upload_conversion_action_summary.client,
               offline_conversion_upload_conversion_action_summary.status,
               offline_conversion_upload_conversion_action_summary.last_upload_date_time,
               offline_conversion_upload_conversion_action_summary.daily_summaries,
               offline_conversion_upload_conversion_action_summary.alerts
        FROM offline_conversion_upload_conversion_action_summary
    """
    out = []
    for row in ga_service.search(customer_id=customer_id, query=query):
        s = row.offline_conversion_upload_conversion_action_summary
        alerts = []
        for a in s.alerts:
            pb = type(a.error).pb(a.error)
            group = pb.WhichOneof("error_code")
            code = getattr(a.error, group).name if group else "UNKNOWN"
            alerts.append((code, a.error_percentage))
        out.append({
            "action_id": str(s.conversion_action_id), "name": s.conversion_action_name, "client": s.client.name,
            "status": s.status.name, "last_upload": s.last_upload_date_time,
            "jobs": [{"date": d.upload_date, "ok": d.successful_count, "fail": d.failed_count,
                      "pending": d.pending_count} for d in s.daily_summaries],
            "alerts": alerts,
        })
    return out


def upload_alerts(summaries: list[dict], actions: dict[str, dict]) -> list[Alert]:
    """Nález pri akcii, ktorej upload Google hodnotí NEEDS_ATTENTION alebo NO_RECENT_UPLOAD, a pri akcii, ktorej
    posledné uploady všetky zlyhali.

    Akcia, ktorá sa počíta do Konverzií (učí sa z nej Smart Bidding): VYSOKÉ, KRITICKÉ, keď z posledných uploadov
    neprešiel ani jeden riadok. Sekundárna akcia: INFO (nemení bidding). Stav posudzujeme hodnotením Googlu, nie
    časom od posledného uploadu: pri e-shope s nákupom raz za pár dní je týždeň bez uploadu bežný."""
    by_id = {key.rsplit("/", 1)[-1]: a for key, a in actions.items()}
    out = []
    for s in summaries:
        known = s["action_id"] in by_id
        action = by_id.get(s["action_id"], {})
        if action.get("status") == "REMOVED":
            continue
        ok = sum(j["ok"] for j in s["jobs"])
        fail = sum(j["fail"] for j in s["jobs"])
        all_failed = fail > 0 and ok == 0 and not any(j["pending"] for j in s["jobs"])
        if s["status"] not in UPLOAD_BAD_STATUSES and not all_failed:
            continue
        counted = bool(action.get("include")) and action.get("status") == "ENABLED"
        severity = ("KRITICKÉ" if all_failed else "VYSOKÉ") if counted else "INFO"
        # Všetky riadky zlyhali, hoci Google stav ešte nehodnotí ako problém: anglický stav z API do textu nepatrí.
        status_txt = (f"Google hlási {UPLOAD_BAD_STATUSES[s['status']]}" if s["status"] in UPLOAD_BAD_STATUSES
                      else "posledné uploady všetky zlyhali (Google stav zatiaľ ako problém nehodnotí)")
        last = s["last_upload"][:16]
        last_txt = f"{int(last[8:10])}. {int(last[5:7])}. {last[11:16]}" if len(last) >= 16 else "neznámy"
        parts = [f"Upload offline konverzií „{s['name']}“ ({UPLOAD_CLIENTS.get(s['client'], s['client'].lower())}): "
                 f"{status_txt}. Posledný upload {last_txt}"]
        if s["jobs"]:
            parts.append(f"posledné uploady ({len(s['jobs'])}): prešlo {ok} z {ok + fail} riadkov")
        text = ", ".join(parts) + "."
        if s["alerts"]:
            errs = [f"{code} {pct * 100:.0f} %" + (f" ({UPLOAD_ERRORS[code]})" if code in UPLOAD_ERRORS else "")
                    for code, pct in sorted(s["alerts"], key=lambda x: -x[1])]
            text += " Chyby: " + "; ".join(errs) + "."
        if counted:
            text += (" Akcia sa počíta do Konverzií: čo neprejde, Smart Bidding nevidí. Diagnostika: Ciele → "
                     "Konverzie → akcia → Diagnostika; oprava je v nástroji, ktorý upload posiela.")
        elif known:
            text += " Akcia je sekundárna, bidding to nemení."
        else:
            text += (" Akcia sa medzi konverznými akciami účtu nenašla: over v rozhraní, či sa počíta do Konverzií "
                     "(nález je preto len INFO).")
        out.append(Alert(severity, "OFFLINE_UPLOAD", "účet", text,
                         "upload konverzií zlyháva" if all_failed else "upload konverzií"))
    return out


SPIKE_WINDOW_DAYS = 56          # medián dňa v týždni z 8 týždňov
SPIKE_RECENT_DAYS = 3           # nález sa hlási, keď podozrivý beh zasahuje do posledných 3 dní


def conv_spike_alert(clicks: dict[str, float], conv: dict[str, float], target_day: date) -> Alert | None:
    """Nadpočítanie: konverzie vysoko nad mediánom dňa v týždni bez nárastu klikov. Staršie behy sa nehlásia znova."""
    from bidding_events import flag_days   # rovnaké pravidlo ako `bidding_events.py outage`
    since = (target_day - timedelta(days=SPIKE_RECENT_DAYS - 1)).isoformat()
    runs = [f for f in flag_days(clicks, conv) if f["kind"] == "over" and f["end"] >= since]
    if not runs:
        return None
    text = "; ".join(f"{f['start']} až {f['end']}: {f['actual']:.0f} konverzií oproti očakávaným {f['expected']:.0f}" for f in runs)
    return Alert("STREDNÉ", "CONV_SPIKE", "účet",
                 f"Konverzie vysoko nad bežným dňom bez nárastu klikov ({text}). Môže ísť o duplicitný tag alebo dvojitý import, "
                 f"ale aj o skutočný predaj. Over akcie po dňoch a objednávky v e-shope. Pri potvrdenej chybe vylúčenie dát "
                 f"(`bidding_events.py outage --broke … --fixed …`), kým Smart Bidding zlé dáta nezapočíta do cieľa.",
                 "možné nadpočítanie konverzií")


# Útrata bez konverzií (SPEND_NO_CONV). Predvolené prahy; config (thresholds.spend_no_conv_*) ich prepíše.
# Prahy sú nastavené na histórii: 14 dní × 3 CPA dávalo pár kampaní, ktoré naozaj míňali naprázdno; 7 dní × 2 CPA
# trojnásobok, z toho Shopping na manuálnom CPC hlásený už po pár dňoch.
SPEND_NO_CONV_DEFAULTS = {
    "spend_no_conv_days": 14,            # okno kampane
    "spend_no_conv_cpa_mult": 3.0,       # útrata v okne ≥ N × CPA účtu → STREDNÉ
    "spend_no_conv_high_mult": 5.0,      # ≥ N × CPA účtu → VYSOKÉ
    "spend_no_conv_min_abs": 20.0,       # a zároveň aspoň toľko v mene účtu (v EUR, prepočet cez currency_factors)
    "spend_no_conv_min_account_conv": 5,  # pod týmto počtom konverzií účtu za 30 dní nie je CPA účtu spoľahlivé
}
SPEND_NO_CONV_CPA_DAYS = 30
# Stratégie na dosah a zhliadnutia: konverzie nie sú ich cieľ, nález by bol vždy falošný.
AWARENESS_BIDDING = {"TARGET_CPM", "MANUAL_CPM", "FIXED_CPM", "TARGET_CPV", "MANUAL_CPV", "FIXED_SHARE_OF_VOICE"}


def spend_no_conv_alerts(per_campaign: dict, meta: dict, target_day: date, thresholds: dict,
                         currency: str, history_start: date | None = None) -> list[Alert]:
    """Bežiace kampane, ktoré za posledných N dní minuli aspoň K × priemerné CPA účtu (30 dní) a nemajú ani jednu
    konverziu. Merítkom je CPA účtu, nie kampane: kampaň bez konverzií vlastné CPA nemá.
    Nekontroluje sa: účet s menej než min_account_conv konverziami za 30 dní (CPA nespoľahlivé), účet bez konverzií
    v celom okne (výpadok merania, to hlási CONV_DROP) a kampane na dosah (AWARENESS_BIDDING).
    `thresholds` už v mene účtu (spend_no_conv_min_abs je v ABS_THRESHOLDS). history_start: prvý deň stiahnutej
    histórie; kampaň s prvou útratou neskôr je nová alebo obnovená a nález to povie."""
    t = {**SPEND_NO_CONV_DEFAULTS, **thresholds}
    days = int(t["spend_no_conv_days"])

    def window(series: dict[date, float], n: int) -> float:
        return sum(series.get(target_day - timedelta(days=i), 0.0) for i in range(n))

    acc_cost = sum(window(s["cost"], SPEND_NO_CONV_CPA_DAYS) for s in per_campaign.values())
    acc_conv = sum(window(s["conversions"], SPEND_NO_CONV_CPA_DAYS) for s in per_campaign.values())
    acc_conv_window = sum(window(s["conversions"], days) for s in per_campaign.values())
    if acc_conv < t["spend_no_conv_min_account_conv"] or acc_conv_window <= 0:
        return []
    cpa = acc_cost / acc_conv
    limit = max(t["spend_no_conv_cpa_mult"] * cpa, t["spend_no_conv_min_abs"])

    alerts = []
    for cid, series in per_campaign.items():
        info = meta.get(cid, {})
        if info.get("status") != "ENABLED" or info.get("bidding") in AWARENESS_BIDDING:
            continue
        cost = window(series["cost"], days)
        if cost < limit or window(series["conversions"], days) > 0:
            continue
        mult = cost / cpa
        severity = "VYSOKÉ" if mult >= t["spend_no_conv_high_mult"] else "STREDNÉ"
        spent = sorted(d for d, c in series["cost"].items() if c > 0)
        new_txt = ""
        if history_start and spent and spent[0] > history_start:
            new_txt = (f" Prvá útrata za posledných {(target_day - history_start).days} dní je "
                       f"{short_date(spent[0].isoformat())}: kampaň je nová alebo obnovená, porovnaj s plánom rozbehu "
                       f"(brány, `scripts/terminy.py`).")
        alerts.append(Alert(
            severity, "SPEND_NO_CONV", info.get("name", str(cid)),
            f"Za {days} dní minula {cost:.2f} {currency} a nemá ani jednu konverziu: {mult:.1f}× priemerná cena za "
            f"konverziu účtu ({cpa:.2f} {currency} za {SPEND_NO_CONV_CPA_DAYS} dní, {acc_conv:.0f} konverzií).{new_txt} "
            f"Over dopyty alebo umiestnenia, cieľovú stránku a či kampaň optimalizuje na akciu, ktorá sa počíta do "
            f"Konverzií. Kampaň na hornú časť lievika môže predávať aj nepriamo (zhliadnutia, asistované konverzie); "
            f"ak je to zámer z briefu, nález sa dá ignorovať, celý typ pri účte vypne `skip_checks`.",
            "útrata bez konverzií",
        ))
    return alerts


# Nálezy odvodené od iného typu: `skip_checks` s pôvodným typom vypne aj ich (účet na dosah, ktorý vypína CONV_DROP,
# nedostane ani MEASUREMENT_CHANGE).
DERIVED_KINDS = {"MEASUREMENT_CHANGE": "CONV_DROP", "GA4_ZERO": "CONV_DROP", "GA4_UNAVAILABLE": "GA4_ZERO", "OFFLINE_UPLOAD_UNAVAILABLE": "OFFLINE_UPLOAD",
                 "ASSET_POLICY_UNAVAILABLE": "ASSET_DISAPPROVED", "ACCESS_UNAVAILABLE": "ACCESS_CHANGE",
                 "URL_DOMAIN_UNAVAILABLE": "URL_DOMAIN", "STATUS_UNAVAILABLE": "CAMPAIGN_BLOCKED"}


# --- Sviatky: pokles útraty alebo konverzií v sviatočný deň nie je porucha, nález má dostať poznámku.
# Kalendár je zámerne úzky: dni, keď sa na SK, CZ aj HU trhu takmer nenakupuje a klesá aj útrata (Vianoce, prelom
# roka, Veľká noc). Štátne sviatky jednotlivých krajín a iné dni klienta dopĺňa pole `holidays` účtu v konfigurácii
# ("MM-DD" každý rok alebo "YYYY-MM-DD" raz). Poznámka nález nevypína. Stupeň sa mení len pri CONV_DROP: KRITICKÉ so
# sviatkom v okne klesá na STREDNÉ (bez e-mailu), lebo týždeň so sviatkami sa s bežným týždňom porovnať nedá.
# Nulová útrata celého účtu (ZERO_SPEND) ostáva KRITICKÁ aj vo sviatok: nulu sviatok nevysvetlí.
HOLIDAYS_FIXED = {(12, 24): "Štedrý deň", (12, 25): "1. sviatok vianočný", (12, 26): "2. sviatok vianočný",
                  (12, 31): "Silvester", (1, 1): "Nový rok"}
HOLIDAY_DAY_KINDS = {"SPEND_DROP", "ZERO_SPEND", "GA4_ZERO"}    # nález za jeden deň (target_day)
HOLIDAY_WINDOW_KINDS = {"CONV_DROP"}                             # nález za posledných 7 dní
HOLIDAY_WINDOW_DAYS = 7


def easter_sunday(year: int) -> date:
    """Veľkonočná nedeľa (gregoriánsky kalendár, anonymný algoritmus)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    j, k = c // 4, c % 4
    m = (a + 11 * h) // 319
    r = (2 * e + 2 * j - k - h + m + 32) % 7
    month = (h - m + r + 90) // 25
    return date(year, month, (h - m + r + month + 19) % 32)


def holiday_name(day: date, extra: list[str] | None = None) -> str | None:
    """Názov sviatku v daný deň, inak None. `extra` = pole `holidays` účtu."""
    if (day.month, day.day) in HOLIDAYS_FIXED:
        return HOLIDAYS_FIXED[(day.month, day.day)]
    easter = easter_sunday(day.year)
    for offset, name in ((-2, "Veľký piatok"), (0, "Veľkonočná nedeľa"), (1, "Veľkonočný pondelok")):
        if day == easter + timedelta(days=offset):
            return name
    for item in extra or []:
        if str(item) in (day.isoformat(), day.strftime("%m-%d")):
            return "sviatok z konfigurácie účtu"
    return None


def holiday_notes(alerts: list[Alert], target_day: date, account: dict) -> list[Alert]:
    """K nálezom o poklese útraty a konverzií pripíše, že v hodnotenom dni alebo okne bol sviatok. KRITICKÝ
    CONV_DROP so sviatkom v okne zníži na STREDNÉ."""
    extra = account.get("holidays", [])
    day_name = holiday_name(target_day, extra)
    window = [(d, holiday_name(d, extra)) for d in
              (target_day - timedelta(days=i) for i in range(HOLIDAY_WINDOW_DAYS))]
    in_window = [(d, n) for d, n in window if n]
    for a in alerts:
        kind = a.kind.upper()
        if kind in HOLIDAY_DAY_KINDS and day_name:
            a.message += (f" **Sviatok:** {target_day.day}. {target_day.month}. je {day_name}; pokles v tento deň "
                          f"býva sviatočný, nie porucha. Over ďalší pracovný deň, či sa útrata a nákupy vrátili.")
            a.short += " (sviatok)"
        elif kind in HOLIDAY_WINDOW_KINDS and in_window:
            days = ", ".join(f"{d.day}. {d.month}." for d, _ in sorted(in_window))
            a.message += (f" **Sviatok:** v posledných {HOLIDAY_WINDOW_DAYS} dňoch sú sviatočné dni ({days}); "
                          f"pokles konverzií pri držiacej útrate býva sviatočný útlm nákupov. Over meranie skúšobným "
                          f"nákupom len vtedy, keď pokles trvá aj po sviatkoch.")
            a.short += " (sviatok)"
            if a.severity == "KRITICKÉ":
                a.severity = "STREDNÉ"
                a.message += " Stupeň je preto znížený z KRITICKÉHO na STREDNÉ."
    return alerts


def skip_checks(alerts: list[Alert], account: dict) -> list[Alert]:
    """Vyradí typy nálezov, ktoré účet v konfigurácii vypína (`skip_checks`, napr. CONV_DROP pri awareness
    účte bez konverzného cieľa). Typ sa porovnáva bez ohľadu na veľkosť písmen; odvodený typ (DERIVED_KINDS)
    vypne aj vypnutie pôvodného."""
    skip = {k.upper() for k in account.get("skip_checks", [])}
    # Vlastný monitor má typ „MONITOR <id>“: vypne ho celý typ MONITOR aj jeho presný názov.
    return [a for a in alerts if a.kind.upper() not in skip and DERIVED_KINDS.get(a.kind.upper()) not in skip
            and not (a.kind.upper().startswith("MONITOR ") and "MONITOR" in skip)]


ACCESS_STATE_PATH = OUT_DIR / "pristupy-stav.json"
KEYWORD_MONITOR_CONFIG = ROOT / "operations" / "keyword-monitor-config.json"


def client_domains(account: dict, monitor_config: Path = KEYWORD_MONITOR_CONFIG) -> list[str]:
    """Domény klienta, na ktoré smú viesť reklamy: pole `domains` účtu a web klienta z monitora slov.
    Prázdny zoznam = skript ich nepozná a berie prevládajúcu doménu reklám."""
    domains = list(account.get("domains", []))
    try:
        site = json.loads(monitor_config.read_text(encoding="utf-8"))["clients"][account["client"]].get("site")
        if site:
            domains.append(site)
    except (OSError, ValueError, KeyError):
        pass
    return list(dict.fromkeys(domains))


def access_and_status_alerts(client, ga_service, account: dict, prefix: str | None, access_state: dict,
                             spent_yesterday: float) -> list[Alert]:
    """ACCESS_CHANGE, URL_DOMAIN, ACCOUNT_STATUS, BILLING_SETUP, CAMPAIGN_BLOCKED a AD_GROUP_BLOCKED
    (scripts/daily_check_guard.py). Každá časť zlyhá samostatne ako INFO; dnešnú snímku doplní do access_state."""
    alerts: list[Alert] = []
    customer_id = account["customer_id"]
    today_key = date.today().isoformat()
    prior = access_state.get(account["client"], {})
    snapshot = dict(prior)

    def add(items) -> None:
        for a in items:
            if a:
                alerts.append(Alert(a["severity"], a["kind"], a["scope"], a["message"], a["short"]))

    def failed(kind: str, what: str, exc: Exception) -> None:
        alerts.append(Alert("INFO", kind, "účet",
                            f"{what} sa nepodarilo načítať ({str(exc).splitlines()[0][:120]}), kontrola chýba."))

    # Prístupy a fakturácia oproti poslednej snímke; ten istý deň sa neporovnáva so sebou (druhý beh v dni)
    access = None
    try:
        access = guard.fetch_access(ga_service, customer_id)
        if prior.get("access") is not None and prior.get("date") != today_key:
            add([guard.access_alert(guard.diff_access(prior["access"], access), short_date(prior["date"]),
                                    account.get("allowed_domains", []),
                                    # manažérsky účet, cez ktorý sa prihlasujeme, je náš
                                    list(account.get("allowed_managers", [])) + [account["login_customer_id"]])])
        if prior.get("date") != today_key or prior.get("access") is None:
            snapshot["access"] = access
    except GoogleAdsException as exc:
        failed("ACCESS_UNAVAILABLE", "Prístupy do účtu", exc)

    # Dôvody stavu kampaní a skupín
    campaigns = None
    try:
        campaigns, ad_groups = guard.fetch_status_reasons(ga_service, client, customer_id, prefix)
        add(guard.blocked_alerts(campaigns, ad_groups))
    except GoogleAdsException as exc:
        failed("STATUS_UNAVAILABLE", "Dôvody stavu kampaní", exc)

    # Stav účtu a fakturácia (bez načítaných prístupov sa fakturácia nehodnotí)
    try:
        status = next(iter(ga_service.search(
            customer_id=customer_id, query="SELECT customer.status FROM customer"))).customer.status.name
        add(guard.account_status_alerts(status, access["billing"] if access else None, spent_yesterday,
                                        has_live_campaigns=campaigns is None or bool(campaigns)))
    except GoogleAdsException as exc:
        failed("STATUS_UNAVAILABLE", "Stav účtu", exc)

    # Domény cieľových URL a šablón sledovania
    try:
        seen = prior.get("domains") if prior.get("date") != today_key else prior.get("domains_before")
        domain_alert, today_domains = guard.domain_check(
            guard.fetch_url_items(ga_service, customer_id, prefix), client_domains(account), seen)
        add([domain_alert])
        if prior.get("date") != today_key:
            snapshot["domains_before"] = prior.get("domains")      # druhý beh v dni porovnáva s tým istým základom
        snapshot["domains"] = sorted(set(today_domains) | set(prior.get("domains") or [])
                                     if prior.get("date") == today_key else today_domains)
    except GoogleAdsException as exc:
        failed("URL_DOMAIN_UNAVAILABLE", "Cieľové URL a šablóny sledovania", exc)

    snapshot["date"] = today_key
    access_state[account["client"]] = snapshot
    return alerts


def check_account(account: dict, thresholds: dict, target_day: date,
                  our_emails: list[str], feed_state: dict | None = None,
                  conv_state: dict | None = None, access_state: dict | None = None) -> tuple[list[Alert], dict]:
    """feed_state: stav produktov všetkých účtov (feed-stav.json), ktorý sa tu doplní o dnešnú snímku.
    None = kontrola produktov sa nerobí (historický beh; shopping_product pozná len aktuálny stav).
    conv_state: snímky nastavení konverzných akcií (konverzie-stav.json), rovnako; None = CONV_SETTINGS sa nerobí.
    access_state: snímky prístupov a domén URL (pristupy-stav.json), rovnako; None = prístupy, domény, stav účtu
    a dôvody stavu kampaní sa nekontrolujú (poznajú len dnešný stav)."""
    client = build_client(account["login_customer_id"])
    ga_service = client.get_service("GoogleAdsService")
    customer_id = account["customer_id"]
    prefix = account.get("campaign_prefix")

    currency = next(iter(ga_service.search(
        customer_id=customer_id, query="SELECT customer.currency_code FROM customer"
    ))).customer.currency_code
    # Absolútne prahy sú v config v EUR; pre CZK/HUF účty sa prepočítajú (inak by 5 HUF bolo „5 €").
    factor = thresholds.get("currency_factors", {}).get(currency, 1.0)
    thresholds = {k: (v * factor if k in ABS_THRESHOLDS else v) for k, v in thresholds.items()}

    start = target_day - timedelta(days=HISTORY_DAYS)
    per_campaign, per_account, meta = fetch_daily(ga_service, customer_id, start, target_day, prefix)
    if prefix:  # zdieľaný účet — mapa všetkých kampaní, aby sa dali odfiltrovať cudzie zmeny
        _campaign_names[customer_id] = {
            r.campaign.resource_name: r.campaign.name
            for r in ga_service.search(customer_id=customer_id,
                                       query="SELECT campaign.resource_name, campaign.name FROM campaign")
        }

    alerts: list[Alert] = []
    cost_series = dict(per_account["cost"])
    conv_series = dict(per_account["conversions"])
    yday_cost = cost_series.get(target_day, 0.0)
    baseline_cost = same_weekday_baseline(cost_series, target_day)
    capped = month_cap_pools(per_campaign, meta, target_day)
    capped_cids = {cid for p in capped for cid in p["cids"]}

    # --- ZERO_SPEND / SPEND_DROP / SPEND_SPIKE na úrovni účtu
    if baseline_cost and baseline_cost >= thresholds["min_daily_baseline"]:
        change = pct_change(yday_cost, baseline_cost)
        diff = abs(yday_cost - baseline_cost)
        if yday_cost == 0:
            alerts.append(Alert(
                "KRITICKÉ", "ZERO_SPEND", "účet",
                f"Účet včera neminul nič, obvykle v tento deň ~{baseline_cost:.2f} {currency}. Pri nule na celom "
                f"účte býva príčinou platba, vyčerpaný limit útraty alebo pozastavenie účtu: začni tam, nie "
                f"v kampaniach.",
                "účet neminul nič",
            ))
        elif change is not None and diff >= thresholds["spend_min_abs_diff"]:
            if change <= -thresholds["spend_drop_pct"]:
                head = f"Útrata {yday_cost:.2f} {currency} vs. {baseline_cost:.2f} obvykle ({change:+.0f} %)."
                dropped = [p for p in capped if p["drop"] > 0]
                capped_drop = sum(p["drop"] for p in dropped)
                if dropped and capped_drop >= MONTH_CAP_SHARE * (baseline_cost - yday_cost):
                    alerts.append(Alert(
                        "INFO", "MONTH_CAP", "účet",
                        f"{head} Z poklesu {capped_drop:.0f} {currency} "
                        f"({capped_drop / (baseline_cost - yday_cost) * 100:.0f} %) sú kampane na mesačnom strope "
                        f"rozpočtu (30,4 × denný rozpočet): {month_cap_text(dropped, currency)}. Google ich útratu "
                        f"do konca mesiaca brzdí, nie je to porucha. Rozpočty na ďalší mesiac: budget_pacing.py.",
                        "mesačný strop rozpočtu",
                    ))
                else:
                    alerts.append(Alert(
                        "VYSOKÉ", "SPEND_DROP", "účet",
                        head + (f" Z toho {capped_drop:.0f} {currency} je mesačný strop rozpočtu: "
                                f"{month_cap_text(dropped, currency)}." if dropped else ""),
                        f"útrata {change:+.0f} %",
                    ))
            elif change >= thresholds["spend_spike_pct"]:
                alerts.append(Alert(
                    "VYSOKÉ", "SPEND_SPIKE", "účet",
                    f"Útrata {yday_cost:.2f} {currency} vs. {baseline_cost:.2f} obvykle "
                    f"({change:+.0f} %).",
                    f"útrata {change:+.0f} %",
                ))

    # --- ACCOUNT_BUDGET: limit a koniec rozpočtu účtu. Minutá suma je dnešný stav, preto len pri behu za včerajšok.
    if target_day == date.today() - timedelta(days=1):
        try:
            budgets = fetch_account_budgets(ga_service, customer_id)
            daily_cost = 0.0
            if any(b["limit"] is not None for b in budgets):
                # Útrata celého účtu (aj pri campaign_prefix: limit platí pre účet)
                daily_cost = sum(r.metrics.cost_micros for r in ga_service.search(customer_id=customer_id, query=f"""
                    SELECT metrics.cost_micros FROM customer
                    WHERE segments.date BETWEEN '{(target_day - timedelta(days=6)).isoformat()}'
                      AND '{target_day.isoformat()}'""")) / 1e6 / 7
            budget_alert = account_budget_alert(budgets, datetime.now().strftime("%Y-%m-%d %H:%M"), daily_cost,
                                                currency)
            if budget_alert:
                alerts.append(budget_alert)
        except GoogleAdsException as exc:
            alerts.append(Alert(
                "INFO", "ACCOUNT_BUDGET_UNAVAILABLE", "účet",
                f"Rozpočet účtu sa nepodarilo načítať ({str(exc).splitlines()[0][:120]}).",
            ))

    # --- CONV_SETTINGS: nastavenie konverzných akcií oproti včerajšej snímke (v change_event nie je)
    conv_actions = None
    try:
        conv_actions = fetch_conv_actions(ga_service, customer_id)
        if conv_state is not None:
            today_key = date.today().isoformat()
            prior = conv_state.get(account["client"], {})
            changes = []
            if prior.get("actions") and prior.get("date") != today_key:
                changes = diff_conv_actions(prior["actions"], conv_actions)
                settings_alert = conv_settings_alert(changes, conv_actions, short_date(prior["date"]),
                                                     our_conv_writes(account["client"], prior["date"]))
                if settings_alert:
                    alerts.append(settings_alert)
            conv_state[account["client"]] = record_conv_snapshot(prior, today_key, conv_actions, changes)
    except GoogleAdsException as exc:
        alerts.append(Alert(
            "INFO", "CONV_SETTINGS_UNAVAILABLE", "účet",
            f"Nastavenie konverzných akcií sa nepodarilo načítať ({str(exc).splitlines()[0][:120]}), kontrola "
            f"zmien merania chýba.",
        ))

    # --- OFFLINE_UPLOAD: stav uploadu offline konverzií. Zdroj pozná len dnešný stav, preto len pri behu za včerajšok.
    if conv_actions is not None and target_day == date.today() - timedelta(days=1):
        try:
            alerts.extend(upload_alerts(fetch_upload_summaries(ga_service, customer_id), conv_actions))
        except GoogleAdsException as exc:
            alerts.append(Alert(
                "INFO", "OFFLINE_UPLOAD_UNAVAILABLE", "účet",
                f"Stav uploadu offline konverzií sa nepodarilo načítať ({str(exc).splitlines()[0][:120]}).",
            ))

    # --- CONV_DROP: náklady držia, konverzie spadli (7 dní vs. predošlých 7)
    def window_sum(series: dict[date, float], end_day: date, days: int) -> float:
        return sum(series.get(end_day - timedelta(days=i), 0.0) for i in range(days))

    def is_conv_drop(now: float, prev: float) -> bool:
        change = pct_change(now, prev)
        return (prev >= thresholds["conv_drop_min_baseline"] and change is not None
                and change <= -thresholds["conv_drop_pct"])

    conv_now = window_sum(conv_series, target_day, 7)
    conv_prev = window_sum(conv_series, target_day - timedelta(days=7), 7)
    cost_now = window_sum(cost_series, target_day, 7)
    cost_prev = window_sum(cost_series, target_day - timedelta(days=7), 7)
    cost_change = pct_change(cost_now, cost_prev)
    if is_conv_drop(conv_now, conv_prev) and (cost_change is None
                                              or cost_change >= thresholds["conv_drop_max_cost_change_pct"]):
        conv_change = pct_change(conv_now, conv_prev)
        cost_txt = f"{cost_change:+.0f} %" if cost_change is not None else "predtým 0"
        head = (f"Konverzie {conv_prev:.1f} → {conv_now:.1f} ({conv_change:+.0f} %) pri útrate "
                f"{cost_prev:.0f} → {cost_now:.0f} {currency} ({cost_txt}). ")
        # Rozklad po akciách je doplnok: keď zlyhá, CONV_DROP platí ako doteraz.
        split = None
        if conv_actions is not None:
            try:
                split = measurement_split(
                    fetch_action_conversions(ga_service, customer_id, target_day - timedelta(days=13),
                                             target_day - timedelta(days=7), prefix),
                    fetch_action_conversions(ga_service, customer_id, target_day - timedelta(days=6), target_day,
                                             prefix),
                    conv_actions,
                    # po vyhodnocovanom dni až po dnešok (pri bežnom behu len dnešok, neúplný; nevadí)
                    set(fetch_action_conversions(ga_service, customer_id, target_day + timedelta(days=1),
                                                 date.today(), prefix)))
            except GoogleAdsException:
                split = None
        left_txt = ""
        if split and split["left"]:
            left_txt = "; ".join(f"„{n}“ {p:.1f} → {c:.1f} ({why})" for n, p, c, why in split["left"][:4])
            left_names = {n for n, *_ in split["left"]}
            seen = sorted({c["date"] for c in (conv_state or {}).get(account["client"], {}).get("changes", [])
                           if c["action"] in left_names})
            if seen:
                left_txt += f". Zmena nastavenia zachytená {', '.join(short_date(d) for d in seen)}"

        if split and split["left"] and not is_conv_drop(split["now_kept"], split["prev_kept"]):
            kept_change = pct_change(split["now_kept"], split["prev_kept"])
            kept_txt = f"{split['prev_kept']:.1f} → {split['now_kept']:.1f}" + (
                f" ({kept_change:+.0f} %)" if kept_change is not None else "")
            alerts.append(Alert(
                "STREDNÉ", "MEASUREMENT_CHANGE", "účet",
                head + f"Pokles je zo zmeny merania, nie z výpadku: časť konverzií je z akcií, ktoré sa dnes do "
                f"Konverzií nepočítajú: {left_txt.rstrip('.')}. Akcie, ktoré sa počítajú dnes: {kept_txt}, to nález "
                f"nie je. "
                f"Konverzie a CPA cez dátum zmeny neporovnávaj, kým okná obsahujú dni pred ňou (14 dní). Ak zmena "
                f"nebola zámer (log klienta), over akcie v Ciele → Súhrn.",
                "zmena merania",
            ))
        else:
            detail = ""
            if split and split["left"]:
                detail += (f"Bez akcií, ktoré sa dnes do Konverzií nepočítajú ({left_txt}): "
                           f"{split['prev_kept']:.1f} → {split['now_kept']:.1f}. ")
            if split and split["drops"]:
                detail += "Najviac klesli: " + ", ".join(
                    f"„{n}“ {p:.1f} → {c:.1f}" for n, p, c in split["drops"][:CONV_TOP_ACTIONS]) + ". "
            check_txt = "Over konverzný tag v GA4/GTM a segmentáciu podľa konverznej akcie."
            if account.get("ga4_property"):
                try:
                    check_txt = ga4_diagnosis(
                        fetch_ga4_window(account["ga4_property"], target_day - timedelta(days=6), target_day),
                        fetch_ga4_window(account["ga4_property"], target_day - timedelta(days=13),
                                         target_day - timedelta(days=7)),
                        account.get("metric"))
                except (Exception, SystemExit) as exc:  # ga4_report pri chybe HTTP končí cez SystemExit
                    reason = (str(exc) or type(exc).__name__).splitlines()[0][:120]
                    check_txt = f"GA4 sa nepodarilo načítať ({reason}). " + check_txt
            # Stupeň: pri malých počtoch je −60 % bežný výkyv. KRITICKÉ (e-mail) len mimo náhody.
            expected, chance = conv_drop_chance(conv_series, cost_series, target_day)
            p_limit = thresholds.get("conv_drop_p_critical", 0.05)
            by_chance = chance is not None and chance >= p_limit
            chance_txt = ""
            if chance is not None:
                chance_txt = (f"Pri tejto útrate by sme podľa predchádzajúcich {CONV_DROP_EXPECT_WEEKS} týždňov čakali "
                              f"asi {expected:.1f}; toľko alebo menej vyjde náhodou "
                              + ("v menej než 1 % týždňov" if chance < 0.01 else f"asi v {chance * 100:.0f} % týždňov")
                              + (", pokles sa od bežného výkyvu nedá odlíšiť (preto STREDNÉ). " if by_chance else ". "))
            alerts.append(Alert(
                "STREDNÉ" if by_chance else "KRITICKÉ", "CONV_DROP", "účet",
                head + detail + chance_txt
                + "Signál na overenie, nie dôkaz: posledné dni môžu byť ešte neúplné (oneskorené konverzie). "
                + check_txt + " Keď sa potvrdí výpadok so známou príčinou: vylúčenie dát "
                + "(`bidding_events.py outage --broke … --fixed …`).",
                f"konverzie {conv_change:+.0f} % pri útrate {cost_txt}",
            ))

    # Zdieľané rozpočty: čerpanie sa posudzuje za celý pool, nie za jednotlivú kampaň
    # (kampaň v poole s 5 kampaňami by inak „nečerpala" skoro vždy).
    shared_pools: dict[int, dict] = {}
    for cid, info in meta.items():
        if info["shared"] and info["status"] == "ENABLED":
            pool = shared_pools.setdefault(info["budget_id"], {"budget": info["budget"], "cost": defaultdict(float),
                                                               "names": []})
            pool["names"].append(info["name"])
            for d, c in per_campaign[cid]["cost"].items():
                pool["cost"][d] += c
    for pool in shared_pools.values():
        budget = pool["budget"]
        if budget >= thresholds["low_util_min_budget"]:
            days = thresholds["low_util_days"]
            recent = [pool["cost"].get(target_day - timedelta(days=i), 0.0) for i in range(days)]
            if all(c / budget * 100 < thresholds["low_util_pct"] for c in recent) and sum(recent) > 0:
                alerts.append(Alert(
                    "STREDNÉ", "LOW_UTIL", "zdieľaný rozpočet: " + ", ".join(pool["names"][:3])
                    + (" …" if len(pool["names"]) > 3 else ""),
                    f"{days} dni čerpá pod {thresholds['low_util_pct']} % zdieľaného rozpočtu "
                    f"({sum(recent) / days:.2f} z {budget:.2f} {currency}/deň).",
                ))

    # --- Kampaňové alerty
    for cid, series in per_campaign.items():
        info = meta[cid]
        if info["status"] != "ENABLED":
            continue
        c_cost = series["cost"]
        c_yday = c_cost.get(target_day, 0.0)
        c_base = same_weekday_baseline(c_cost, target_day)

        if (c_yday == 0 and c_base and c_base >= thresholds["campaign_zero_min_baseline"]
                and cid in capped_cids):
            pool = next(p for p in capped if cid in p["cids"])
            alerts.append(Alert(
                "INFO", "MONTH_CAP", info["name"],
                f"Kampaň včera neminula nič, obvykle ~{c_base:.2f} {currency}: je na mesačnom strope rozpočtu "
                f"({month_cap_text([pool], currency)}). Google ju do konca mesiaca brzdí, nie je to porucha.",
                "mesačný strop rozpočtu",
            ))
        elif (c_yday == 0 and c_base and c_base >= thresholds["campaign_zero_min_baseline"]):
            alerts.append(Alert(
                "VYSOKÉ", "ZERO_SPEND", info["name"],
                zero_spend_text(c_base, int(series["impressions"].get(target_day, 0)), currency),
                "kampaň prestala míňať",
            ))

        budget = info["budget"]
        if not info["shared"] and budget >= thresholds["low_util_min_budget"]:
            days = thresholds["low_util_days"]
            recent = [c_cost.get(target_day - timedelta(days=i), 0.0) for i in range(days)]
            if recent and all(c / budget * 100 < thresholds["low_util_pct"] for c in recent) \
                    and sum(recent) > 0:
                avg = sum(recent) / len(recent)
                alerts.append(Alert(
                    "STREDNÉ", "LOW_UTIL", info["name"],
                    f"{days} dni čerpá pod {thresholds['low_util_pct']} % rozpočtu "
                    f"({avg:.2f} z {budget:.2f} {currency}/deň).",
                ))

    # --- SPEND_NO_CONV: kampaň míňa a nekonvertuje (14 dní, oproti CPA účtu)
    alerts += spend_no_conv_alerts(per_campaign, meta, target_day, thresholds, currency, history_start=start)

    # --- BUDGET_LIMITED (príležitosť)
    for row in fetch_budget_lost_is(ga_service, customer_id, target_day - timedelta(days=6), target_day, prefix):
        if row["lost_is"] >= thresholds["budget_lost_is_pct"] and row["cost"] > 0:
            alerts.append(Alert(
                "INFO", "BUDGET_LIMITED", row["name"],
                f"Za 7 dní stratila {row['lost_is']:.0f} % zobrazení pre rozpočet "
                f"(minula {row['cost']:.2f} {currency}).",
            ))

    # --- Zamietnuté reklamy, kľúčové slová a assety (príčina so stránkou, tá istá príčina v jednom riadku)
    policy = fetch_policy_issues(ga_service, customer_id, prefix)
    asset_items: list[dict] = []
    try:
        asset_items = guard.fetch_asset_policy(ga_service, customer_id, prefix)
    except GoogleAdsException as exc:
        alerts.append(Alert(
            "INFO", "ASSET_POLICY_UNAVAILABLE", "účet",
            f"Zásady assetov sa nepodarilo načítať ({str(exc).splitlines()[0][:120]}), kontrola zamietnutých "
            f"assetov chýba.",
        ))
    bad_ads = [i for d in policy.values() for i in d["items"] if i["status"] in guard.BAD_APPROVAL]
    shared_assets, asset_items = guard.split_shared_causes(asset_items, bad_ads)
    for camp_name, data in policy.items():
        bad = data["bad"]
        if bad:
            disapproved = [b for b in bad if b[0] in ("DISAPPROVED", "AREA_OF_INTEREST_ONLY")]
            limited = [b for b in bad if b[0] == "APPROVED_LIMITED"]
            if disapproved:
                causes = guard.group_causes([i for i in data["items"] if i["status"] in guard.BAD_APPROVAL])
                reason = "; ".join(guard.cause_text(g, with_items=len(causes) > 1) for g in causes) \
                    or "; ".join(sorted({b[1] for b in disapproved}))
                same = shared_assets.get(camp_name, [])
                same_txt = ""
                if same:
                    names = list(dict.fromkeys(f"{a['what']} „{a['label']}“" for a in same))
                    same_txt = (f" Tá istá príčina aj pri: {', '.join(names[:3])}"
                                f"{f' a ďalších {len(names) - 3}' if len(names) > 3 else ''}; jedna oprava vyrieši "
                                f"všetko.")
                # Ak sú zamietnuté všetky reklamy kampane, kampaň nemá čo zobrazovať = kritické.
                all_dead = len(disapproved) >= data["total"] > 0
                alerts.append(Alert(
                    "KRITICKÉ" if all_dead else "VYSOKÉ", "AD_DISAPPROVED", camp_name,
                    f"{sk_count(len(disapproved), 'zamietnutá reklama', 'zamietnuté reklamy', 'zamietnutých reklám')}"
                    f" z {data['total']} v kampani"
                    + (" — kampaň nemá čo zobrazovať" if all_dead else "")
                    + f". Dôvod: {reason}.{same_txt}",
                    ("všetky reklamy zamietnuté" if all_dead
                     else f"{len(disapproved)} zamietnutých reklám"),
                ))
            if limited:
                causes = guard.group_causes([i for i in data["items"] if i["status"] in guard.LIMITED_APPROVAL])
                reason = "; ".join(guard.cause_text(g, with_items=False) for g in causes) \
                    or "; ".join(sorted({b[1] for b in limited}))
                alerts.append(Alert(
                    "STREDNÉ", "AD_LIMITED", camp_name,
                    f"{len(limited)} z {data['total']} reklám beží s obmedzením. "
                    f"Dôvod: {reason}.",
                ))
        if data["keywords"]:
            kws = data["keywords"]
            shown = [f"{k} ({data['kw_reasons'][k]})" if k in data["kw_reasons"] else k for k in kws[:5]]
            alerts.append(Alert(
                "VYSOKÉ", "KEYWORD_DISAPPROVED", camp_name,
                f"{sk_count(len(kws), 'zamietnuté kľúčové slovo', 'zamietnuté kľúčové slová', 'zamietnutých kľúčových slov')}"
                f": {', '.join(shown)}" + (" …" if len(kws) > 5 else "") + ".",
                f"{len(kws)} zamietnutých KW",
            ))
        if data["kw_limited"]:
            kws = data["kw_limited"]
            alerts.append(Alert(
                "INFO", "KEYWORD_LIMITED", camp_name,
                f"{sk_count(len(kws), 'kľúčové slovo schválené', 'kľúčové slová schválené', 'kľúčových slov schválených')}"
                f" s obmedzením: {', '.join(kws[:5])}" + (" …" if len(kws) > 5 else "") + ".",
            ))
    # Assety s tou istou príčinou ako zamietnutá reklama sú už v jej riadku; ak je AD_DISAPPROVED pri účte
    # vypnutý (skip_checks), ostanú medzi samostatnými nálezmi nižšie.
    if "AD_DISAPPROVED" in {k.upper() for k in account.get("skip_checks", [])}:
        asset_items += [a for group in shared_assets.values() for a in group]
    for a in guard.asset_alerts(asset_items):
        alerts.append(Alert(a["severity"], a["kind"], a["scope"], a["message"], a["short"]))

    # --- Prístupy, domény URL, stav účtu a dôvody stavu kampaní (dnešný stav; historický beh ich vynechá)
    if access_state is not None:
        alerts.extend(access_and_status_alerts(client, ga_service, account, prefix, access_state, yday_cost))

    # --- Stratégia v názve kampane nesedí s nastavením (naming skill, scripts/naming.py)
    for camp_name, token, expected in fetch_name_strategy_mismatches(ga_service, customer_id, prefix):
        alerts.append(Alert(
            "STREDNÉ", "NAME_STRATEGY", camp_name,
            f"Názov hovorí `{token}`, kampaň má `{expected}`. Premenovať kampaň (UTM sa nezmení, "
            f"stratégia do neho nejde), potom `utm_setup.py --sync-only --apply`.",
            "názov nesedí so stratégiou",
        ))

    # --- Výpadok produktov z Merchant Center (len účty s prepojeným MC)
    feed_info = None
    if feed_state is not None:
        today_key = date.today().isoformat()
        history = feed_state.get(account["client"], {})
        try:
            products = fetch_products(ga_service, customer_id)
            if products or history:  # účet bez produktov a bez histórie Shopping nemá
                feed_alert, feed_info = evaluate_feed(history, today_key, products, thresholds)
                if feed_alert:
                    alerts.append(feed_alert)
                # PRODUCT_DISAPPROVED: nové zamietnutia oproti poslednej predošlej snímke so stavom zamietnutí
                prior = [d for d in sorted(history) if d < today_key and "disapproved" in history[d]]
                prev = history[prior[-1]]["disapproved"] if prior else {}
                disapproved = update_disapprovals(prev, today_key, products)
                if disapproved:
                    clicks, total_clicks = fetch_product_clicks(ga_service, customer_id, target_day)
                    first_run = not prior
                    pages = sorted((dict(s, key=k, clicks=product_clicks(clicks, s)[0])
                                    for k, s in disapproved.items()
                                    if (first_run or s["since"] == today_key)
                                    and any(LANDING_CODES.search(c) for c, _ in s["codes"])),
                                   key=lambda r: -r["clicks"])
                    pages = [r for r in pages if r["clicks"] > 0]
                    notes = landing_page_notes(pages, {products[r["key"]]["mc"] for r in pages}) if pages else {}
                    pd_alert = evaluate_disapprovals(disapproved, today_key, first_run, clicks, total_clicks,
                                                     thresholds, currency, notes)
                    if pd_alert:
                        alerts.append(pd_alert)
                feed_state[account["client"]] = record_feed_snapshot(history, today_key, products, disapproved)
        except GoogleAdsException as exc:
            alerts.append(Alert(
                "INFO", "FEED_UNAVAILABLE", "účet",
                f"Stav produktov sa nepodarilo načítať ({str(exc).splitlines()[0][:120]}), "
                f"kontrola výpadku produktov chýba.",
            ))

    # --- robots.txt oproti cieľovým stránkam reklám (aktuálny stav, historický beh ho vynechá ako FEED_DROP)
    if feed_state is not None:
        try:
            import robots_txt
            from urllib.parse import urlsplit
            urls = fetch_landing_urls(ga_service, customer_id, prefix)
            robots = {}
            for u in urls[:ROBOTS_URLS]:
                parts = urlsplit(u["url"])
                host = f"{parts.scheme}://{parts.netloc}"
                if host not in robots:
                    robots[host] = robots_txt.fetch(host)
            alerts.extend(robots_alerts(urls, robots))
        except GoogleAdsException as exc:
            alerts.append(Alert(
                "INFO", "ROBOTS_UNAVAILABLE", "účet",
                f"Cieľové stránky sa nepodarilo načítať ({str(exc).splitlines()[0][:120]}), kontrola robots.txt chýba.",
            ))

    # --- Zmeny v účte (zoskupené podľa dňa a autora, inak by ich boli stovky)
    try:
        changes, truncated = fetch_external_changes(ga_service, customer_id, thresholds["change_lookback_days"],
                                                    target_day, our_emails, prefix)
        if truncated:
            alerts.append(Alert(
                "INFO", "CHANGES_TRUNCATED", "účet",
                f"Zmien je viac ako {CHANGE_LIMIT} — prehľad zmien je neúplný, pozri históriu zmien v UI.",
            ))
        grouped: dict[tuple[str, str, str], list[dict]] = defaultdict(list)
        for ch in changes:
            grouped[(ch["when"][:10], ch["who"], ch["client_type"])].append(ch)
        for (day, who, client_type), group in sorted(grouped.items(), reverse=True):
            ours = who.lower() in [e.lower() for e in our_emails]
            alerts.append(Alert(
                "INFO" if ours else "STREDNÉ",
                "CHANGE" if ours else "EXTERNAL",
                "účet",
                f"{day}: {len(group)} zmien od {who} ({client_type}). {describe_changes(group)}"
                f"{'' if ours else ' — nie je to náš zásah, over súvis s výkonom.'}",
            ))
    except GoogleAdsException as exc:
        # change_event nie je dostupný na všetkých účtoch — nesmie to zhodiť kontrolu, ale musí to byť vidieť.
        alerts.append(Alert(
            "INFO", "CHANGES_UNAVAILABLE", "účet",
            f"Históriu zmien sa nepodarilo načítať ({str(exc).splitlines()[0][:120]}) — audit zmien chýba.",
        ))

    # --- Automatické migrácie Googlom (AI Max, voľná zhoda): mimo change_event, preto samostatne
    try:
        since = target_day - timedelta(days=thresholds["change_lookback_days"] - 1)
        for m in fetch_migrations(ga_service, customer_id, since, prefix):
            paused = " Kampaň je pozastavená, prejaví sa až po zapnutí." if m["status"] == "PAUSED" else ""
            alerts.append(Alert(
                "STREDNÉ", "GOOGLE_MIGRATION", m["campaign"],
                f"{m['when']}: Google kampaň automaticky prepol na {m['what']}. Mení to, na aké dopyty sa reklamy "
                f"zobrazujú; výkon pred a po porovnávaj opatrne a skontroluj vyhľadávacie výrazy.{paused}",
                short="migrácia Googlom",
            ))
    except GoogleAdsException as exc:
        alerts.append(Alert(
            "INFO", "MIGRATION_UNAVAILABLE", "účet",
            f"Migrácie kampaní sa nepodarilo načítať ({str(exc).splitlines()[0][:120]}).",
        ))

    # --- GA4: kľúčová udalosť je nula pri bežnej návštevnosti
    if account.get("ga4_property"):
        try:
            import ga4_events
            found = ga4_events.zero_events(*ga4_events.fetch(
                str(account["ga4_property"]),
                target_day - timedelta(days=7 * ga4_events.WEEKS + max(ga4_events.WINDOWS)), target_day), target_day)
            if found:
                alerts.append(Alert("VYSOKÉ", "GA4_ZERO", "web", ga4_events.text(found),
                                    ", ".join(f"{f['event']} 0" for f in found)))
        except (Exception, SystemExit) as exc:  # ga4_report pri chybe HTTP končí cez SystemExit
            reason = (str(exc) or type(exc).__name__).splitlines()[0][:120]
            alerts.append(Alert("INFO", "GA4_UNAVAILABLE", "web", f"GA4 sa nepodarilo načítať ({reason}); nulové udalosti sa neoverili."))

    # --- Nadpočítanie konverzií (CONV_SPIKE)
    spike_start = target_day - timedelta(days=SPIKE_WINDOW_DAYS - 1)
    spike_clicks = {(spike_start + timedelta(days=i)).isoformat(): 0.0 for i in range(SPIKE_WINDOW_DAYS)}
    spike_conv = dict(spike_clicks)
    for row in ga_service.search(customer_id=customer_id, query=f"""
            SELECT campaign.name, segments.date, metrics.clicks, metrics.conversions FROM campaign
            WHERE segments.date BETWEEN '{spike_start}' AND '{target_day}' AND campaign.experiment_type = 'BASE'
              AND metrics.clicks > 0"""):
        if not prefix or row.campaign.name.startswith(prefix):
            spike_clicks[row.segments.date] += row.metrics.clicks
            spike_conv[row.segments.date] += row.metrics.conversions
    spike = conv_spike_alert(spike_clicks, spike_conv, target_day)
    if spike:
        alerts.append(spike)

    # --- Posun v meraní (CONV_SHIFT): podiel jednej z dvoch akcií, ktoré merajú to isté, sa trvalo posunul
    try:
        shift_end = target_day - timedelta(days=SHIFT_SKIP_LAST_DAYS)
        shift_start = shift_end - timedelta(days=SHIFT_WINDOW_DAYS - 1)
        shift = measurement_shift(fetch_action_days(ga_service, customer_id, shift_start, shift_end, prefix),
                                  shift_start, shift_end, account.get("conv_shift_pair"))
        if shift:
            more = "viac" if shift["direction"] == "up" else "menej"
            head = (f"Od {shift['since'].isoformat()} ({shift['days']} dní) má „{shift['a']}“ o "
                    f"{abs(shift['change']) * 100:.0f} % {more} {shift['group']}, než by zodpovedalo jej obvyklému "
                    f"pomeru k „{shift['b']}“. ")
            if shift["confirmed"]:
                text = (head + "Pri zmene dopytu sa obe merania hýbu spolu, posun ich pomeru je zmena v meraní (tag, "
                        "consent, nová alebo duplicitná akcia). Over log klienta a Tag Assistant; kým sa meranie "
                        "nevysvetlí, nehodnoť podľa týchto dní ROAS.")
            else:
                text = (head + "Dvojica je vybraná automaticky (dve najväčšie akcie s rovnakou kategóriou). Ak obe "
                        "merajú to isté (tag v Ads a nákup z GA4), je to zmena v meraní: over log klienta a Tag "
                        "Assistant a do vysvetlenia nehodnoť podľa týchto dní ROAS. Ak je jedna podmnožinou druhej "
                        "(noví zákazníci, kvalifikovaný lead), pomer sa hýbe aj obchodne. Potvrdenú dvojicu zapíš "
                        "do `conv_shift_pair` účtu v daily-check-config.json, inú vypni cez `skip_checks`.")
            alerts.append(Alert("STREDNÉ", "CONV_SHIFT", "účet", text,
                                short="posun v meraní" if shift["confirmed"] else "posun v pomere akcií"))
    except GoogleAdsException as exc:
        alerts.append(Alert(
            "INFO", "CONV_SHIFT_UNAVAILABLE", "účet",
            f"Kontrolu posunu v meraní sa nepodarilo spustiť ({str(exc).splitlines()[0][:120]}).",
        ))

    # --- Vlastné monitory (operations/custom-monitors.json, scripts/custom_monitors.py); chyba monitora je INFO
    try:
        import custom_monitors  # rovnaký priečinok
        for a in custom_monitors.daily_alerts(ga_service, account, target_day, currency, factor):
            alerts.append(Alert(a["severity"], a["kind"], a["scope"], a["message"], a["short"]))
    except Exception as exc:  # pokazený súbor monitorov nesmie zhodiť kontrolu účtu
        alerts.append(Alert("INFO", "MONITOR_ERROR", "vlastné monitory",
                            f"Vlastné monitory sa nepodarilo načítať: {type(exc).__name__}: "
                            f"{(str(exc) or '').splitlines()[0][:160]}. Over `python3 scripts/custom_monitors.py "
                            f"validate`.", "monitory zlyhali"))

    alerts = holiday_notes(skip_checks(alerts, account), target_day, account)
    alerts.sort(key=lambda a: SEVERITY_ORDER.get(a.severity, 9))
    summary = {
        "currency": currency,
        "cost_yesterday": yday_cost,
        "cost_baseline": baseline_cost,
        "conv_7d": conv_now,
        "conv_prev_7d": conv_prev,
        "feed": feed_info,
    }
    return alerts, summary


def feed_summary_text(feed: dict | None) -> str:
    if not feed:
        return ""
    base = feed["baseline"]
    base_txt = f"obvykle {base:.0f}" if base is not None else "základ sa ešte zbiera"
    return f" · produkty v Shoppingu/PMax: {feed['eligible']} ({base_txt})"


def render_account_section(account: dict, alerts: list[Alert], summary: dict) -> str:
    cur = summary["currency"]
    base = summary["cost_baseline"]
    base_txt = f"{base:.2f}" if base is not None else "—"
    lines = [
        f"## {account['name']} ({account['customer_id']})",
        "",
        f"Útrata: **{summary['cost_yesterday']:.2f} {cur}** (obvykle v tento deň {base_txt} {cur}) · "
        f"konverzie 7 dní: {summary['conv_7d']:.1f} (predtým {summary['conv_prev_7d']:.1f})"
        + feed_summary_text(summary.get("feed")),
        "",
    ]
    if not alerts:
        lines += ["✅ Bez nálezov.", ""]
        return "\n".join(lines)
    lines += ["| Závažnosť | Typ | Kde | Čo sa stalo |", "|---|---|---|---|"]
    lines += [a.as_row() for a in alerts]
    lines.append("")
    return "\n".join(lines)


def notify(title: str, message: str, subtitle: str = "") -> None:
    """macOS notifikácia. Na text je málo miesta, preto krátke a konkrétne formulácie.

    Výsledok sa loguje — tiché zlyhanie osascriptu (napr. chýbajúce povolenie notifikácií
    pri behu z launchd) by inak vyzeralo ako „nič sa nenašlo"."""
    # POZOR: ensure_ascii=False je nutné. Predvolený json.dumps escapuje diakritiku a emoji
    # na \uXXXX, čomu AppleScript nerozumie a osascript spadne na syntaktickej chybe.
    def as_applescript(text: str) -> str:
        return json.dumps(text, ensure_ascii=False)

    script = (f"display notification {as_applescript(message)} "
              f"with title {as_applescript(title)}")
    if subtitle:
        script += f" subtitle {as_applescript(subtitle)}"
    try:
        res = subprocess.run(["osascript", "-e", script], check=False,
                             capture_output=True, timeout=10, text=True)
        if res.returncode != 0:
            print(f"[notify] osascript zlyhal (kód {res.returncode}): "
                  f"{(res.stderr or '').strip()[:200]}", file=sys.stderr)
        else:
            print(f"[notify] odoslané: {title}", file=sys.stderr)
    except Exception as exc:
        print(f"[notify] výnimka: {type(exc).__name__} — {exc}", file=sys.stderr)


def main() -> int:
    parser = argparse.ArgumentParser(description="Denná kontrola Google Ads účtov")
    parser.add_argument("--client", help="len jeden klient podľa poľa client v konfigurácii")
    parser.add_argument("--date", help="deň, ktorý sa vyhodnocuje (default: včera)")
    parser.add_argument("--no-notify", action="store_true")
    parser.add_argument("--quiet", action="store_true", help="nevypisovať report do konzoly")
    parser.add_argument("--no-email", action="store_true", help="neposielať e-mail ani pri kritickom náleze")
    parser.add_argument("--test-email", action="store_true",
                        help="len poslať skúšobný e-mail adresátom z konfigurácie (bez volania API)")
    args = parser.parse_args()

    config = load_config()
    if args.test_email:
        ok, info = daily_check_email.send(
            daily_check_email.email_config(config),
            "✅ Google Ads: skúšobný e-mail dennej kontroly",
            "Ak toto čítate, e-mailové upozornenia dennej kontroly fungujú.\n\n"
            "Upozornenie príde pri kritickom náleze alebo pri neúspešnom behu kontroly.")
        daily_check_email.log(info)
        return 0 if ok else 1

    thresholds = config["thresholds"]
    our_emails = config.get("our_emails", [])
    accounts = config["accounts"]
    if args.client:
        accounts = [a for a in accounts if a["client"] == args.client]
        if not accounts:
            print(f"Klient '{args.client}' nie je v konfigurácii.")
            return 1

    target_day = (datetime.strptime(args.date, "%Y-%m-%d").date() if args.date
                  else date.today() - timedelta(days=1))
    # Štandardný beh = všetky účty za včerajšok. Len ten smie prepísať spoločný prehľad a latest.md;
    # ručné behy (--client, historické --date) idú do operations/daily-check/manual/.
    standard_run = not args.client and target_day == date.today() - timedelta(days=1)

    header = [
        f"# Denná kontrola — {target_day.isoformat()}",
        "",
        f"Vyhodnotený deň: **{target_day.isoformat()}** · účtov: {len(accounts)} · "
        f"beh: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        "",
        "Porovnáva sa s priemerom rovnakého dňa v týždni za posledné 4 týždne. "
        "Skript účty len číta, nič v nich nemení.",
        "",
    ]
    sections: list[str] = []
    totals = {"critical": 0, "high": 0, "other": 0}
    per_client_alerts: dict[str, tuple[dict, list[Alert], dict]] = {}
    failures: list[str] = []

    # Stav produktov, nastavenie konverzných akcií a prístupy sú len aktuálne, preto sa kontrolujú a ukladajú len pri behu
    # za včerajšok (aj ručnom s --client); historický beh s --date ich vynechá.
    feed_state = conv_state = access_state = None
    if target_day == date.today() - timedelta(days=1):
        try:
            access_state = json.loads(ACCESS_STATE_PATH.read_text(encoding="utf-8"))
        except FileNotFoundError:
            access_state = {}
        try:
            feed_state = json.loads(FEED_STATE_PATH.read_text(encoding="utf-8"))
        except FileNotFoundError:
            feed_state = {}
        try:
            conv_state = json.loads(CONV_STATE_PATH.read_text(encoding="utf-8"))
        except FileNotFoundError:
            conv_state = {}

    for account in accounts:
        try:
            alerts, summary = check_account(account, thresholds, target_day, our_emails, feed_state, conv_state,
                                            access_state)
        except Exception as exc:  # účet môže byť nedostupný, beh nesmie spadnúť
            failures.append(f"- **{account['name']}** ({account['customer_id']}): {type(exc).__name__} — "
                            f"{str(exc).splitlines()[0][:160]}")
            continue
        sections.append(render_account_section(account, alerts, summary))
        for a in alerts:
            if a.severity == "KRITICKÉ":
                totals["critical"] += 1
            elif a.severity == "VYSOKÉ":
                totals["high"] += 1
            else:
                totals["other"] += 1
        if alerts:
            per_client_alerts[account["client"]] = (account, alerts, summary)

    summary_line = ("**Nálezy:** "
                    + sk_count(totals["critical"], "kritický", "kritické", "kritických") + " · "
                    + sk_count(totals["high"], "vysoký", "vysoké", "vysokých") + " · "
                    + sk_count(totals["other"], "ostatný", "ostatné", "ostatných"))
    checked = len(accounts) - len(failures)
    if not failures:
        run_status, exit_code = "ÚPLNÝ", 0
    elif checked:
        run_status, exit_code = "ČIASTOČNÝ", 2
    else:
        run_status, exit_code = "NEÚSPEŠNÝ", 1
    scope = "všetky účty" if not args.client else f"len klient {args.client}"
    status_line = (f"**Stav behu: {run_status}** — skontrolované {checked} z {len(accounts)} účtov ({scope})"
                   + ("" if standard_run else " · ručný/historický beh, spoločný prehľad nemení"))
    # Termíny rozbehnutých vecí (scripts/terminy.py): po termíne, dnes a 3 dni dopredu. Len pri behu za včerajšok;
    # chyba v zozname dennú kontrolu nezastaví.
    terms_text, terms_due = "", 0
    if target_day == date.today() - timedelta(days=1):
        try:
            import terminy  # rovnaký priečinok
            terms_text, terms_due = terminy.daily_section(date.today(), args.client)
        except Exception as exc:
            terms_text = f"## Termíny\n\nZoznam termínov sa nepodarilo načítať: {type(exc).__name__}: {exc}\n"
    body = "\n".join(header + [status_line, "", summary_line, ""] + ([terms_text] if terms_text else []) + sections)
    if failures:
        body += ("\n## Účty, ktoré sa nepodarilo skontrolovať\n\n"
                 "Pre tieto účty nálezy CHÝBAJÚ — neznamená to, že sú v poriadku.\n\n"
                 + "\n".join(failures) + "\n")

    def write_atomic(path: Path, text: str) -> None:
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(path)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if feed_state is not None:
        write_atomic(FEED_STATE_PATH, json.dumps(feed_state, ensure_ascii=False, indent=1))
    if conv_state is not None:
        write_atomic(CONV_STATE_PATH, json.dumps(conv_state, ensure_ascii=False, indent=1))
    if access_state is not None:
        write_atomic(ACCESS_STATE_PATH, json.dumps(access_state, ensure_ascii=False, indent=1))
    if standard_run:
        write_atomic(OUT_DIR / f"{target_day.isoformat()}.md", body)
        write_atomic(OUT_DIR / "latest.md", body)
    else:
        manual_dir = OUT_DIR / "manual"
        manual_dir.mkdir(parents=True, exist_ok=True)
        write_atomic(manual_dir / f"{target_day.isoformat()}_{args.client or 'vsetky'}.md", body)

    # Kópia do priečinka klienta — len pre účty s nálezom. Denné reporty majú vlastný podpriečinok
    # reports/dailycheck/, aby sa nemiešali s auditmi a weekly checkmi a dali sa hromadne premazať.
    # Ručný alebo historický beh existujúci súbor neprepíše: je to záznam pravidelnej kontroly, z ktorého
    # číta weekly check. Chýbajúci deň doplní.
    for client, (account, alerts, summary) in per_client_alerts.items():
        client_dir = ROOT / "clients" / client / "reports" / "dailycheck"
        client_dir.mkdir(parents=True, exist_ok=True)
        client_file = client_dir / f"{target_day.isoformat()}.md"
        if not standard_run and client_file.exists():
            continue
        client_file.write_text(
            "\n".join(header[:1] + [""] + [render_account_section(account, alerts, summary)]),
            encoding="utf-8",
        )

    if not args.quiet:
        print(body)

    # Notifikácia chodí LEN pri kritických a vysokých nálezoch — stredné a informatívne
    # (brzdené rozpočty, zmeny v účte) by inak rušili takmer každý deň. Nájdeš ich v reporte.
    if not args.no_notify:
        serious = [(acc["name"], a)
                   for acc, alerts, _ in per_client_alerts.values()
                   for a in alerts if a.severity in ("KRITICKÉ", "VYSOKÉ")]
        serious.sort(key=lambda x: SEVERITY_ORDER.get(x[1].severity, 9))

        if serious:
            top_name, top_alert = serious[0]
            icon = "⛔" if top_alert.severity == "KRITICKÉ" else "⚠️"
            others = [n for n, _ in serious[1:] if n != top_name]
            seen: list[str] = []
            for n in others:
                if n not in seen:
                    seen.append(n)
            if seen:
                body = "Ďalšie: " + ", ".join(seen[:3])
                if len(seen) > 3:
                    body += f" a ďalší {len(seen) - 3}"
                body += ". " + sk_count(totals["other"], "informatívny", "informatívne",
                                        "informatívnych") + " ďalej v reporte."
            elif failures:
                body = f"Neskontrolované účty: {len(failures)} (bez nálezov neznamená v poriadku)."
            else:
                body = ("Ostatné účty bez vážnych nálezov. "
                        + sk_count(totals["other"], "informatívny", "informatívne",
                                   "informatívnych") + " ďalej v reporte.")
            if failures and seen:
                body += f" Neskontrolované: {len(failures)}."
            if terms_due:
                body += f" Termíny dnes alebo po termíne: {terms_due}."

            notify(
                f"{icon} {top_name}: {top_alert.short}",
                body,
                f"Denná kontrola {target_day.strftime('%-d. %-m.')} · "
                + sk_count(totals["critical"], "kritický", "kritické", "kritických") + ", "
                + sk_count(totals["high"], "vysoký", "vysoké", "vysokých"),
            )
        elif failures:
            notify("Google Ads: denná kontrola " + ("zlyhala" if not checked else "neúplná"),
                   f"Neskontrolované účty: {len(failures)} z {len(accounts)}. Detail v reporte.")
        elif terms_due:
            notify(f"📌 Termíny: {terms_due} dnes alebo po termíne",
                   "Zoznam v dennej kontrole (latest.md), sekcia Termíny, alebo python3 scripts/terminy.py.")

    # E-mail pri kritických nálezoch a neúspešnom behu (detail v scripts/daily_check_email.py). Len štandardný
    # beh, aby ručné prepočty neposielali staré nálezy. Rovnaký nález sa pošle prvý deň a potom až po
    # repeat_after_days dňoch.
    if standard_run and not args.no_email:
        mail_cfg = daily_check_email.email_config(config)
        items = daily_check_email.select_items(
            [(acc, alerts) for acc, alerts, _ in per_client_alerts.values()],
            mail_cfg["min_severity"], run_status == "NEÚSPEŠNÝ", mail_cfg["on_failed_run"], failures)
        state = daily_check_email.load_state(EMAIL_STATE_PATH)
        to_send, new_state = daily_check_email.plan(items, state, date.today(), mail_cfg["repeat_after_days"])
        if to_send:
            other_counts = {
                "critical_old": sum(1 for i in items if i["severity"] == "KRITICKÉ")
                                - sum(1 for i in to_send if i["severity"] == "KRITICKÉ"),
                "high": totals["high"] if mail_cfg["min_severity"] == "KRITICKÉ" else 0,
                "other": totals["other"],
            }
            subject, text = daily_check_email.compose(
                to_send, target_day, run_status, checked, len(accounts), other_counts, failures,
                OUT_DIR / f"{target_day.isoformat()}.md")
            ok, info = daily_check_email.send(mail_cfg, subject, text)
            daily_check_email.log(info)
            if ok:
                daily_check_email.save_state(EMAIL_STATE_PATH, new_state)
            else:
                # Stav sa neuloží, takže sa nález pokúsi poslať aj pri ďalšom behu.
                notify("E-mail dennej kontroly sa neodoslal", info[:120])
        else:
            daily_check_email.save_state(EMAIL_STATE_PATH, new_state)

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
