#!/usr/bin/env python3
"""
Diagnostika účtu: rýchla kontrola stavby účtu na jednom mieste (Google Ads)
===========================================================================

ÚČEL
    Jeden beh odpovie na otázku „je v účte niečo rozbité?“ bez pohľadu na výkon. Spája kontroly, ktoré nástroj
    už mal roztrúsené po dennej kontrole a jednotlivých skriptoch, a dopĺňa otvorenie cieľových stránok reklám:

      1. Kampane a skupiny, ktoré sú zapnuté, ale podľa Googlu nemôžu zobrazovať (bez reklamy, bez slov,
         pozastavené slová, chybný rozpočet či stratégia, chýba cielenie polohy). Zdroj: daily_check_guard.py.
      2. Zamietnuté reklamy a assety v bežiacich kampaniach, s témou zásady.
      3. Nefunkčné cieľové stránky: adresy bežiacich reklám, skupín podkladov PMax a pripojených assetov sa
         otvoria (HTTP stav, presmerovanie na inú doménu alebo na úvod, chybový titulok). Zdroj kontroly:
         asset_coverage.py.
      4. Vylučujúce slová, ktoré blokujú vlastné aktívne kľúčové slová (negative_conflicts.py). Slovo, ktoré
         za posledný rok konvertovalo, je kritický nález (ppc-audit-skill.md, 8.11).
      5. To isté kľúčové slovo aktívne vo viacerých vyhľadávacích kampaniach s rovnakým cielením polohy
         (search_structure.py); kampane rozdelené podľa oblasti sú zámer a nálezom nie sú.
      6. Nastavenia kampaní: cielenie polohy „prítomnosť alebo záujem“ namiesto „prítomnosť“ (8.1) a obsahová
         sieť zapnutá pri vyhľadávacej kampani (8.14). Partneri vyhľadávania sa len vypíšu.
      7. Neaktuálne texty bežiacich reklám: minulý rok alebo sezóna mimo obdobia v nadpisoch, popisoch a cestách
         RSA a v textoch skupín podkladov PMax (assety kontroluje asset_coverage.py, časť Kvalita assetov).
         Je to podnet na kontrolu textu, nie chyba: „Víťaz testu 2025“ môže byť zámer.
      8. Meranie hovorov (ppc-audit-skill.md, 7.2): vypnuté prehľady hovorov pri telefóne v reklame alebo akcii
         „Hovory z reklám“ (Google nedosadí číslo presmerovania, hovory sa nemerajú), telefón v reklame bez
         konverzie hovoru a telefón z webu meraný len ako klik na číslo (či niekto zavolal a ako dlho, účet
         nevie). Akcie skutočných hovorov sa vypíšu s minimálnou dĺžkou hovoru. Keď brief klienta v riadku
         „Meranie hovorov“ uvádza, že sa to nedá nastaviť (dôvod a náhrada), nálezy sa znížia na INFO s výnimkou.
      9. Bidding na počet konverzií pri akciách s rôznou hodnotou (7.2): kampaň na Max. konverzie alebo tCPA
         počíta akciu za 1 € rovnako ako dopyt za 100 €. Nález, keď lacnejšie akcie (hodnota na konverziu
         aspoň VALUE_SPREAD_RATIO× nižšia) dávajú aspoň LOW_VALUE_SHARE konverzií kampane za COUNT_DAYS dní.

     10. Úpravy ponúk, ktoré stratégia nepoužíva (8.13): pri tCPA úprava pre zariadenie nemení ponuku, ale cieľ
         CPA na tom zariadení (+40 % pri cieli 10 € = 14 €), čo v účte nie je vidno; pri Max. konverziách,
         Max. hodnote, tROAS a cieľovom podiele zobrazení platí zo zariadení len −100 % a úpravy pre polohu
         a čas sa nepoužijú vôbec. Zariadenia vylúčené na −100 % sa vypíšu ako stav, nie ako nález.
     11. Konšpiračné a dezinformačné weby (SK/CZ, skill google-ads-gdn-campaigns, krok 4): bežiaca Display,
         Demand Gen alebo PMax kampaň s cielením na Slovensko či Česko, ktorá nemá vylúčené weby zo zoznamu
         konspiratori.sk (na účte, zoznamom pripojeným na účet alebo ku kampani, ani priamo na kampani). Pokrytie
         sa meria na DISINFO_REFERENCE (12 webov zo zoznamu, ktoré sa v účtoch zobrazovali); kampaň s menej než
         DISINFO_MIN_COVERED z nich je nález VYSOKÉ. Zoznam vylúčení patriaci manažérovi sa číta aj z účtu klienta.

    Navrchu je súhrn: kontrola, stav, počet nálezov a kam ísť ďalej. Kontrola, ktorá zlyhá (napr. výpadok API),
    ostatné nezastaví; v súhrne je „NEPREBEHLA“ a beh skončí kódom 2. Bez nálezu nie je to isté ako
    neprebehnutá kontrola.

    Skript LEN ČÍTA a nič nenavrhuje meniť sám: čo s nálezom, hovoria playbooky v stĺpci „Kam ďalej“.

POUŽITIE
    python3 scripts/account_diagnostics.py --client svetloshop
    python3 scripts/account_diagnostics.py --customer-id 1234567890 --login-customer-id 1234567890
    python3 scripts/account_diagnostics.py --client klimaservis --no-url-check

    --client          klient z operations/daily-check-config.json
    --customer-id     účet mimo konfigurácie (s --login-customer-id manažérskeho účtu)
    --no-url-check    neotvárať cieľové stránky (rýchlejšie; kontrola 3 sa vynechá)
    --max-urls N      najviac toľko rôznych adries otvoriť (default 80; prednosť majú adresy reklám a tie
                      s najviac použitiami)
    --top N           koľko riadkov vypísať v zoznamoch (default 15)

OBMEDZENIA
    - Nehodnotí výkon, rozpočty ani ponuky: to robia weekly check, budget_advisor.py a audit.
    - Cieľové stránky sa otvárajú bez sledovacích parametrov a bez prehliadača: stránku, ktorá sa pokazí až
      skriptom v prehliadači, alebo web chránený proti robotom (HTTP 403, 429) kontrola správne nezhodnotí
      a povie to. Medzi požiadavkami je pauza, pri stovkách adries sa otvorí len --max-urls.
    - Konflikt vylučujúceho slova sa hľadá podľa textu kľúčových slov, nie podľa skutočných dopytov.
    - Ponuku slova nad ponukou skupiny nekontroluje: pri automatických stratégiách ponuky ju Google neberie
      do úvahy a pri ručnej CPC je vyššia ponuka slova bežný zámer.
    - Kampane ukončených experimentov sa vynechávajú (experiment_type = BASE).
    - Kontrola 10 číta úpravy kampaní a zapnutých skupín; úpravy pre publiká hodnotí audience_review.py. Cieľ
      CPA pozná len pri stratégii nastavenej na kampani, pri portfóliu uvedie násobok bez sumy. Max. konverzie
      s cieľovou CPA vedie API ako Max. konverzie: tabuľka Googlu pri nich uvádza len −100 %, zmenu cieľa
      dokumentuje len pri tCPA, preto ich skript radí medzi nepoužité úpravy.
    - Kontrola 8 číta nastavenie účtu a konverzných akcií, nie skutočné hovory: telefón z webu pozná podľa
      kategórie akcie a názvu (tel, telefón, hovor, call). Hovory cez vlastný nástroj klienta bez uploadu do
      Google Ads nevidí; tie over v briefe.
    - Kontrola 9 berie hodnotu na konverziu z dát kampane (stĺpec Konverzie, teda akcie, na ktoré kampaň
      bidduje), nie z nastavenia akcie. Prahy VALUE_SPREAD_RATIO, LOW_VALUE_SHARE a COUNT_MIN_CONV sú pracovné,
      nie čísla Googlu.
"""
from __future__ import annotations

import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import json
import sys
from collections import defaultdict
from datetime import date, timedelta

LIVE = "campaign.status = 'ENABLED' AND campaign.experiment_type = 'BASE'"
SEVERITIES = ("KRITICKÉ", "VYSOKÉ", "STREDNÉ", "INFO")
BAD_APPROVAL = ("DISAPPROVED", "AREA_OF_INTEREST_ONLY")
CONVERSION_LOOKBACK_DAYS = 365      # slovo s konverziou v tomto okne blokované negatívom = kritické (playbook 8.11)
DUPLICATE_DAYS = 90                 # okno nákladov pri duplicitných slovách
MATCH_SK = {"EXACT": "presná", "PHRASE": "frázová", "BROAD": "voľná"}

# Kontrola 8: typy akcií, ktoré merajú skutočný hovor (s dĺžkou), a typy, ktoré merajú len klik na číslo.
REAL_CALL_TYPES = {"AD_CALL", "WEBSITE_CALL", "UPLOAD_CALLS", "SMART_CAMPAIGN_TRACKED_CALLS"}
CLICK_CALL_TYPES = {"CLICK_TO_CALL", "SMART_CAMPAIGN_AD_CLICKS_TO_CALL", "SMART_CAMPAIGN_MAP_CLICKS_TO_CALL"}
PHONE_NAME = r"(?i)\btel(\.|ef|\b)|phone|\bcall|hovor|zavol"   # názov akcie, ktorá meria telefón
# Kontrola 9 (pracovné prahy): bidding na počet ignoruje hodnotu akcií.
CALL_EXCEPTION = r"neda sa|nejde|vynimk"   # riadok briefu „Meranie hovorov“ hlási, že meranie u klienta nejde
COUNT_STRATEGIES = {"MAXIMIZE_CONVERSIONS", "TARGET_CPA"}
COUNT_DAYS = 90
VALUE_SPREAD_RATIO = 5.0      # lacnejšia akcia má hodnotu na konverziu aspoň 5× nižšiu než najdrahšia
LOW_VALUE_SHARE = 0.2         # a lacnejšie akcie dávajú aspoň 20 % konverzií kampane
COUNT_MIN_CONV = 5.0          # pod toľko konverzií za okno kampaň nehodnotíme
# Kontrola 10: stratégie, pri ktorých Google ručné úpravy ponúk nepoužije (zo zariadení len −100 %).
# Zdroj: support.google.com/google-ads/answer/2732132 (tabuľka úprav podľa stratégie), overené 24. 12. 2026.
IGNORES_ADJUSTMENTS = {"MAXIMIZE_CONVERSIONS", "MAXIMIZE_CONVERSION_VALUE", "TARGET_ROAS", "TARGET_IMPRESSION_SHARE"}
STRATEGY_SK = {"MAXIMIZE_CONVERSIONS": "Max. konverzie", "MAXIMIZE_CONVERSION_VALUE": "Max. hodnota",
               "TARGET_ROAS": "tROAS", "TARGET_CPA": "tCPA", "TARGET_IMPRESSION_SHARE": "cieľový podiel zobrazení"}
DEVICE_SK = {"MOBILE": "mobil", "DESKTOP": "počítač", "TABLET": "tablet", "CONNECTED_TV": "TV"}
ADJ_KIND_SK = {"LOCATION": "poloha", "PROXIMITY": "okolie bodu", "AD_SCHEDULE": "čas"}
# Kontrola 11: kontrolné weby zo zoznamu konspiratori.sk (stiahnutý 31. 12. 2026, 377 webov); zoznam sa mení,
# preto sa pokrytie meria na vzorke, nie na zhode celého zoznamu.
DISINFO_REFERENCE = {"hlavnespravy.sk", "hlavnydennik.sk", "infovojna.com", "zemavek.sk", "armadnymagazin.sk",
                     "cz24.news", "aeronet.cz", "protiprudu.org", "ac24.cz", "slobodnyvysielac.sk", "prvnizpravy.cz",
                     "badatel.net"}
DISINFO_MIN_COVERED = 6
DISINFO_CHANNELS = {"DISPLAY", "DEMAND_GEN", "PERFORMANCE_MAX"}
DISINFO_COUNTRIES = {"SK", "CZ"}
CHANNEL_SK = {"DISPLAY": "Display", "DEMAND_GEN": "Demand Gen", "PERFORMANCE_MAX": "PMax"}


# ---------- výpočty (bez API, testované v tests/test_account_diagnostics.py) ----------

def worst(levels) -> str:
    """Najvyššia závažnosť zo zoznamu; prázdny zoznam = bez nálezu."""
    present = [s for s in SEVERITIES if s in set(levels)]
    return present[0] if present else ""


def pick_urls(uses: dict[str, list[dict]], limit: int) -> tuple[list[str], int]:
    """Adresy na otvorenie, najviac `limit`: najprv adresy reklám, potom podľa počtu použití. Vráti aj počet
    vynechaných. Fragment (#kotva) server nedostane, adresy líšiace sa len ním sa otvoria raz."""
    merged: dict[str, list[dict]] = defaultdict(list)
    for url, where in uses.items():
        merged[url.split("#", 1)[0]].extend(where)
    order = sorted(merged, key=lambda u: (not any(w["kind"] == "reklama" for w in merged[u]), -len(merged[u]), u))
    return order[:limit], max(0, len(order) - limit)


def url_severity(where: list[dict], problem: str) -> str:
    """Nefunkčná stránka reklamy je vysoká závažnosť (platený klik na chybu), assetu stredná. Odpoveď, ktorá
    môže byť ochranou webu proti robotom, je len informácia na overenie v prehliadači."""
    if "proti robotom" in problem:
        return "INFO"
    return "VYSOKÉ" if any(w["kind"] == "reklama" for w in where) else "STREDNÉ"


def conflict_severity(kind: str, conversions: float) -> str:
    """Priamy konflikt so slovom, ktoré konvertovalo, je kritický; ostatné sú otázka na zámer."""
    if kind == "PRIAMY" and conversions > 0:
        return "KRITICKÉ"
    return "STREDNÉ" if kind in ("PRIAMY", "CIASTOCNY") else "INFO"


def settings_findings(campaigns: list[dict]) -> list[dict]:
    """Nálezy z nastavení kampaní. campaigns: [{"name", "channel", "geo", "content_network", "partners"}]."""
    out = []
    for c in campaigns:
        if c["geo"] == "PRESENCE_OR_INTEREST":
            out.append({"severity": "STREDNÉ", "campaign": c["name"],
                        "text": "cielenie polohy „prítomnosť alebo záujem“: reklamu vidí aj človek mimo oblasti, "
                                "ktorý sa o ňu len zaujíma. Prepni na „prítomnosť“, ak klient necieli záujem o "
                                "destináciu zámerne (over v briefe)"})
        if c["channel"] == "SEARCH" and c["content_network"]:
            out.append({"severity": "STREDNÉ", "campaign": c["name"],
                        "text": "obsahová sieť zapnutá pri vyhľadávacej kampani: míňa aj mimo vyhľadávania "
                                "a výkon sa mieša. Vypni ju, alebo jej daj nízku prioritu so stropom"})
    return out


def stale_text_findings(texts: list[dict], today: date) -> list[dict]:
    """Texty bežiacich reklám s minulým rokom (STREDNÉ) alebo sezónou mimo obdobia (INFO).
    texts: [{"campaign", "where", "text"}]; ten istý text v tej istej kampani raz, s počtom výskytov."""
    import asset_coverage as ac
    found: dict[tuple, dict] = {}
    for t in texts:
        year, season = ac.stale_year(t["text"], today), ac.stale_season(t["text"], today)
        if not (year or season):
            continue
        reasons = ([f"rok {year}"] if year else []) + ([f"sezóna mimo obdobia („{season}“)"] if season else [])
        row = found.setdefault((t["campaign"], t["text"]), {
            "severity": "STREDNÉ" if year else "INFO", "campaign": t["campaign"], "text": t["text"],
            "reason": ", ".join(reasons), "where": t["where"], "count": 0})
        row["count"] += 1
    return sorted(found.values(), key=lambda r: (SEVERITIES.index(r["severity"]), r["campaign"], r["text"]))


def is_phone_action(a: dict) -> bool:
    """Akcia meria telefón: typ hovoru alebo kliku na číslo, kategória telefonát, alebo telefón v názve."""
    import re
    return (a["type"] in REAL_CALL_TYPES | CLICK_CALL_TYPES or a["category"] == "PHONE_CALL_LEAD"
            or bool(re.search(PHONE_NAME, a["name"])))


def is_real_call(a: dict) -> bool:
    """Akcia meria skutočný hovor: hovor z reklamy či webu cez číslo Google, alebo upload hovorov z nástroja."""
    return a["type"] in REAL_CALL_TYPES or (a["type"] == "UPLOAD_CLICKS" and a["category"] == "PHONE_CALL_LEAD")


def call_findings(setting: dict, actions: list[dict], call_assets: list[str]) -> list[dict]:
    """Nálezy merania hovorov. setting: {"reporting", "conversion_reporting"} z customer.call_reporting_setting;
    actions: zapnuté konverzné akcie [{"name", "type", "category", "primary", "duration"}];
    call_assets: call_conversion_reporting_state každého telefónu v reklame (assetu CALL)."""
    out = []
    phone = [a for a in actions if is_phone_action(a)]
    real = [a for a in phone if is_real_call(a)]
    clicks = [a for a in phone if not is_real_call(a)]
    google_calls = [a for a in real if a["type"] in ("AD_CALL", "WEBSITE_CALL")]
    if not setting["reporting"] and (call_assets or google_calls):
        what = ", ".join(f"„{a['name']}“" + (" (primárna)" if a["primary"] else "") for a in google_calls)
        out.append({"severity": "VYSOKÉ", "scope": "účet",
                    "text": "prehľady hovorov (Nastavenia účtu → Prehľady hovorov) sú vypnuté, hoci účet má "
                            + ("telefón v reklame" if call_assets else "akcie hovorov")
                            + (f" a akcie {what}" if what and call_assets else (f" {what}" if what else ""))
                            + ": Google nedosadí číslo presmerovania, hovory z reklám sa nemerajú a akcia nemá z "
                              "čoho počítať. Zapni ich po schválení"})
    if call_assets:
        no_conv = (sum(1 for st in call_assets if st == "DISABLED")
                   + (sum(1 for st in call_assets if st == "USE_ACCOUNT_LEVEL_CALL_CONVERSION_ACTION")
                      if not setting["conversion_reporting"] else 0))
        if not any(a["type"] == "AD_CALL" for a in real) or no_conv:
            out.append({"severity": "STREDNÉ", "scope": "telefón v reklame",
                        "text": (f"{no_conv} z {len(call_assets)} telefónov v reklame má vypnuté konverzie hovorov"
                                 if no_conv else "telefón v reklame bez akcie „Hovory z reklám“ (AD_CALL)")
                                + ": hovor z reklamy sa nezapočíta ako konverzia ani s minimálnou dĺžkou"})
    if clicks and not any(a["type"] in ("WEBSITE_CALL", "UPLOAD_CALLS", "UPLOAD_CLICKS") for a in real):
        primary = [a for a in clicks if a["primary"]]
        names = ", ".join(f"„{a['name']}“" + (" (primárna)" if a["primary"] else "") for a in clicks[:4])
        out.append({"severity": "STREDNÉ" if primary else "INFO", "scope": "klik na číslo",
                    "text": f"telefón sa meria len ako klik na číslo ({names}): či niekto zavolal "
                            "a ako dlho, účet nevie"
                            + (". Kampane biddujú na kliky, nie na hovory" if primary else "")
                            + ". Možnosti: hovory z webu cez číslo presmerovania Google (akcia „Hovory z webu“, "
                              "minimálna dĺžka) alebo nástroj na sledovanie hovorov s uploadom do Google Ads; "
                              "zadanie do analytics-workspace"})
    return out


def brief_call_exception(md: str) -> str:
    """Text riadku „Meranie hovorov“ z briefu, keď hovorí, že meranie u klienta nejde; inak prázdny reťazec.
    Prázdnu šablónu (hranaté zátvorky) za výnimku nepovažuje."""
    import re
    import unicodedata
    for line in md.splitlines():
        if "**Meranie hovorov:**" not in line:
            continue
        value = line.split("**Meranie hovorov:**", 1)[1].strip()
        folded = "".join(c for c in unicodedata.normalize("NFD", value.lower()) if unicodedata.category(c) != "Mn")
        if value and not value.startswith("[") and re.search(CALL_EXCEPTION, folded):
            return value
    return ""


def apply_call_exception(found: list[dict], exception: str) -> list[dict]:
    """Pri výnimke z briefu zníži nálezy merania hovorov na INFO a pripíše dôvod."""
    if not exception:
        return found
    return [dict(f, severity="INFO", text=f"{f['text']} · výnimka z briefu: {exception}") for f in found]


def count_bidding_findings(campaigns: list[dict]) -> list[dict]:
    """Kampane na počet konverzií (COUNT_STRATEGIES), ktoré počítajú akcie s veľmi rozdielnou hodnotou.
    campaigns: [{"name", "strategy", "actions": [{"name", "category", "conv", "value"}]}] za COUNT_DAYS dní."""
    from budget_advisor import SOFT_CATEGORIES
    out = []
    for c in campaigns:
        acts = [a for a in c["actions"] if a["conv"] > 0]
        total = sum(a["conv"] for a in acts)
        if c["strategy"] not in COUNT_STRATEGIES or len(acts) < 2 or total < COUNT_MIN_CONV:
            continue
        vpc = {a["name"]: a["value"] / a["conv"] for a in acts}
        top = max(vpc.values())
        if top <= 0:
            continue                                  # akcie bez hodnoty: nie je čo ignorovať
        low = [a for a in acts if vpc[a["name"]] * VALUE_SPREAD_RATIO <= top]
        share = sum(a["conv"] for a in low) / total
        if not low or share < LOW_VALUE_SHARE:
            continue
        value_total = sum(a["value"] for a in acts)
        value_share = sum(a["value"] for a in low) / value_total if value_total else 0.0
        best = max(acts, key=lambda a: vpc[a["name"]])
        soft = [a for a in low if a["category"] in SOFT_CATEGORIES]
        pct = lambda x: f"{x * 100:.0f} %"
        num = lambda x: f"{x:.2f}".replace(".", ",")
        lows = ", ".join(f"„{a['name']}“ {num(vpc[a['name']])}" for a in low[:3])
        strategy = "Max. konverzie" if c["strategy"] == "MAXIMIZE_CONVERSIONS" else "tCPA"
        out.append({"severity": "STREDNÉ", "campaign": c["name"],
                    "text": f"bidduje na počet konverzií ({strategy}), hoci akcie majú rôznu hodnotu: "
                            f"„{best['name']}“ {num(vpc[best['name']])} na konverziu, lacnejšie {lows}. Lacnejšie "
                            f"dávajú {pct(share)} konverzií a {pct(value_share)} hodnoty, stratégia ich váži rovnako"
                            + (". Mäkká akcia: vyraď ju z biddingu (audit 7.1)" if soft else
                               ". Vyraď lacnejšiu akciu z biddingu, alebo pri skutočných hodnotách zváž Max. hodnotu "
                               "(bidding-strategy-selector, „Max. konverzie, alebo Max. hodnota“)")})
    return out


def adjustment_findings(rows: list[dict]) -> tuple[list[dict], list[str]]:
    """Úpravy ponúk, ktoré stratégia nepoužíva, a zariadenie, ktoré pri tCPA mení cieľ. Vráti (nálezy, vylúčenia).

    rows: [{"campaign", "strategy", "scope" ("kampaň" alebo názov skupiny), "kind" (DEVICE, LOCATION, PROXIMITY,
    AD_SCHEDULE), "label" (typ zariadenia), "modifier" (1.2 = +20 %, 0 = −100 %, None = bez úpravy),
    "target_cpa" (v mene účtu, 0 = nepoznáme)}]. Úpravy pre polohu a čas sa zlúčia do jedného nálezu na kampaň."""
    pct = lambda m: f"{(m - 1) * 100:+.0f} %".replace("-", "−")
    found, excluded = [], []
    other: dict[tuple, list[float]] = defaultdict(list)
    for r in rows:
        m, strategy = r.get("modifier"), r["strategy"]
        smart = strategy in IGNORES_ADJUSTMENTS or strategy == "TARGET_CPA"
        if m is None or abs(m - 1.0) < 1e-9 or not smart:
            continue
        name = STRATEGY_SK[strategy]
        where = "" if r["scope"] == "kampaň" else f", skupina „{r['scope']}“"
        if r["kind"] != "DEVICE":
            other[(r["campaign"], name, r["kind"])].append(m)
            continue
        device = DEVICE_SK.get(r["label"], r["label"].lower())
        if m == 0:
            excluded.append((r["campaign"], where, device))
        elif strategy == "TARGET_CPA":
            target = r.get("target_cpa") or 0
            money = (f"{target:.2f} → {target * m:.2f}".replace(".", ",") if target else f"cieľ × {m:.2f}".replace(".", ","))
            found.append({"severity": "STREDNÉ", "campaign": r["campaign"] + where,
                          "text": f"úprava {pct(m)} pre {device} pri tCPA nemení ponuku, ale cieľ CPA na tomto "
                                  f"zariadení ({money}). Cieľ v nastavení kampane to neukáže; over, či je to zámer, "
                                  f"inak úpravu odstráň a rozdiel medzi zariadeniami nechaj na stratégiu"})
        else:
            found.append({"severity": "INFO", "campaign": r["campaign"] + where,
                          "text": f"úprava {pct(m)} pre {device} sa pri stratégii {name} nepoužije (platí len −100 %). "
                                  f"Neškodí, ale klame toho, kto účet číta, a pri prechode na ručnú CPC sa zapne. "
                                  f"Navrhni odstrániť"})
    for (campaign, name, kind), mods in sorted(other.items()):
        found.append({"severity": "INFO", "campaign": campaign,
                      "text": f"{len(mods)} úprav ponuky pre {ADJ_KIND_SK.get(kind, kind.lower())} "
                              f"({pct(min(mods))} až {pct(max(mods))}) sa pri stratégii {name} nepoužije. "
                              f"Vylúčenie polohy a rozvrh reklám platia ďalej. Navrhni odstrániť"})
    order = {s: i for i, s in enumerate(SEVERITIES)}
    whole = {(c, d) for c, w, d in excluded if not w}      # vylúčenie na kampani platí aj pre jej skupiny
    excluded = sorted({f"{c}{w}: {d}" for c, w, d in excluded if not w or (c, d) not in whole})
    return sorted(found, key=lambda f: (order[f["severity"]], f["campaign"])), excluded


def norm_domain(url: str) -> str:
    """https://www.web.sk/cesta → web.sk (vylúčenie umiestnenia aj položka zoznamu)."""
    u = url.strip().lower().split("://")[-1].split("/")[0]
    return u[4:] if u.startswith("www.") else u


def disinfo_findings(campaigns: list[dict], account_domains: set[str], campaign_domains: dict[str, set[str]]) -> list[dict]:
    """Kontrola 11. campaigns: [{"name", "channel", "countries"}]; domény vylúčené na účte a pri kampani."""
    out = []
    for c in campaigns:
        if c["channel"] not in DISINFO_CHANNELS or not (set(c["countries"]) & DISINFO_COUNTRIES):
            continue
        covered = DISINFO_REFERENCE & (account_domains | campaign_domains.get(c["name"], set()))
        if len(covered) < DISINFO_MIN_COVERED:
            out.append({"severity": "VYSOKÉ", "campaign": c["name"],
                        "text": f"{CHANNEL_SK[c['channel']]} na {'/'.join(sorted(set(c['countries']) & DISINFO_COUNTRIES))} "
                                f"bez vylúčených konšpiračných webov (z {len(DISINFO_REFERENCE)} kontrolných vylúčených "
                                f"{len(covered)}). Založ zoznam vylúčení umiestnení zo zoznamu konspiratori.sk a pripoj "
                                f"ho na účet (skill `google-ads-gdn-campaigns`, krok 4)"})
    return out


def summary_row(name: str, findings: list[str] | None, next_step: str, error: str = "") -> dict:
    """Riadok súhrnu. `findings` = závažnosti nálezov kontroly; None = kontrola sa vynechala na želanie."""
    if error:
        return {"name": name, "state": "NEPREBEHLA", "count": "—", "next": f"chyba: {error}"}
    if findings is None:
        return {"name": name, "state": "vynechaná", "count": "—", "next": next_step}
    real = [s for s in findings if s != "INFO"]
    return {"name": name, "state": worst(findings) if real else ("bez nálezu" if not findings else "INFO"),
            "count": str(len(findings)) if findings else "0", "next": next_step if findings else "—"}


# ---------- čítanie dát ----------

def fetch_disapproved_ads(ga, customer_id: str, prefix: str | None) -> list[dict]:
    """Zamietnuté reklamy v zapnutých skupinách bežiacich kampaní, s témami zásad."""
    out = []
    for row in ga.search(customer_id=customer_id, query=f"""
            SELECT campaign.name, campaign.status, campaign.experiment_type, ad_group.name, ad_group.status,
                   ad_group_ad.status, ad_group_ad.ad.id, ad_group_ad.ad.type,
                   ad_group_ad.policy_summary.approval_status, ad_group_ad.policy_summary.policy_topic_entries
            FROM ad_group_ad
            WHERE {LIVE} AND ad_group.status = 'ENABLED' AND ad_group_ad.status = 'ENABLED'"""):
        status = row.ad_group_ad.policy_summary.approval_status.name
        if status not in BAD_APPROVAL or (prefix and not row.campaign.name.startswith(prefix)):
            continue
        topics = sorted({e.topic for e in row.ad_group_ad.policy_summary.policy_topic_entries if e.topic})
        out.append({"campaign": row.campaign.name, "ad_group": row.ad_group.name, "ad_id": row.ad_group_ad.ad.id,
                    "type": row.ad_group_ad.ad.type_.name, "status": status, "topics": topics})
    return out


def fetch_ad_urls(ga, customer_id: str, prefix: str | None) -> dict[str, list[dict]]:
    """Cieľové adresy bežiacich reklám a skupín podkladov PMax: {url: [{kind: "reklama", where}]}."""
    out: dict[str, list[dict]] = defaultdict(list)

    def add(url: str, where: str) -> None:
        entry = {"kind": "reklama", "where": where}
        if url and entry not in out[url]:
            out[url].append(entry)

    for row in ga.search(customer_id=customer_id, query=f"""
            SELECT campaign.name, campaign.status, campaign.experiment_type, ad_group.name, ad_group.status,
                   ad_group_ad.status, ad_group_ad.ad.final_urls
            FROM ad_group_ad
            WHERE {LIVE} AND ad_group.status = 'ENABLED' AND ad_group_ad.status = 'ENABLED'"""):
        if prefix and not row.campaign.name.startswith(prefix):
            continue
        for url in row.ad_group_ad.ad.final_urls:
            add(url, f"reklama v skupine {row.ad_group.name} ({row.campaign.name})")
    for row in ga.search(customer_id=customer_id, query=f"""
            SELECT campaign.name, campaign.status, campaign.experiment_type, asset_group.name, asset_group.status,
                   asset_group.final_urls
            FROM asset_group WHERE {LIVE} AND asset_group.status = 'ENABLED'"""):
        if prefix and not row.campaign.name.startswith(prefix):
            continue
        for url in row.asset_group.final_urls:
            add(url, f"skupina podkladov {row.asset_group.name} ({row.campaign.name})")
    return dict(out)


def fetch_ad_texts(ga, customer_id: str, prefix: str | None) -> list[dict]:
    """Texty bežiacich reklám: nadpisy, popisy a cesty RSA a texty skupín podkladov PMax."""
    out = []
    for row in ga.search(customer_id=customer_id, query=f"""
            SELECT campaign.name, campaign.status, campaign.experiment_type, ad_group.name, ad_group.status,
                   ad_group_ad.status, ad_group_ad.ad.responsive_search_ad.headlines,
                   ad_group_ad.ad.responsive_search_ad.descriptions, ad_group_ad.ad.responsive_search_ad.path1,
                   ad_group_ad.ad.responsive_search_ad.path2
            FROM ad_group_ad
            WHERE {LIVE} AND ad_group.status = 'ENABLED' AND ad_group_ad.status = 'ENABLED'
              AND ad_group_ad.ad.type = 'RESPONSIVE_SEARCH_AD'"""):
        if prefix and not row.campaign.name.startswith(prefix):
            continue
        rsa = row.ad_group_ad.ad.responsive_search_ad
        for text in [a.text for a in rsa.headlines] + [a.text for a in rsa.descriptions] + [rsa.path1, rsa.path2]:
            if text:
                out.append({"campaign": row.campaign.name, "where": f"skupina {row.ad_group.name}", "text": text})
    for row in ga.search(customer_id=customer_id, query=f"""
            SELECT campaign.name, campaign.status, campaign.experiment_type, asset_group.name, asset_group.status,
                   asset_group_asset.status, asset.type, asset.text_asset.text
            FROM asset_group_asset
            WHERE {LIVE} AND asset_group.status = 'ENABLED' AND asset_group_asset.status = 'ENABLED'
              AND asset.type = 'TEXT'"""):
        if prefix and not row.campaign.name.startswith(prefix):
            continue
        if row.asset.text_asset.text:
            out.append({"campaign": row.campaign.name, "where": f"skupina podkladov {row.asset_group.name}",
                        "text": row.asset.text_asset.text})
    return out


def fetch_settings(ga, customer_id: str, prefix: str | None) -> list[dict]:
    out = []
    for row in ga.search(customer_id=customer_id, query=f"""
            SELECT campaign.name, campaign.status, campaign.experiment_type, campaign.advertising_channel_type,
                   campaign.geo_target_type_setting.positive_geo_target_type,
                   campaign.network_settings.target_content_network,
                   campaign.network_settings.target_partner_search_network
            FROM campaign WHERE {LIVE}"""):
        c = row.campaign
        if prefix and not c.name.startswith(prefix):
            continue
        out.append({"name": c.name, "channel": c.advertising_channel_type.name,
                    "geo": c.geo_target_type_setting.positive_geo_target_type.name,
                    "content_network": bool(c.network_settings.target_content_network),
                    "partners": bool(c.network_settings.target_partner_search_network)})
    return out


def fetch_disinfo(ga, customer_id: str, prefix: str | None):
    """Kampane typov z DISINFO_CHANNELS s krajinami cielenia a vylúčené domény na účte a pri kampaniach."""
    campaigns, geo = {}, defaultdict(set)
    types = ", ".join(f"'{t}'" for t in sorted(DISINFO_CHANNELS))
    for row in ga.search(customer_id=customer_id, query=f"""
            SELECT campaign.name, campaign.advertising_channel_type FROM campaign
            WHERE {LIVE} AND campaign.advertising_channel_type IN ({types})"""):
        if prefix and not row.campaign.name.startswith(prefix):
            continue
        campaigns[row.campaign.name] = row.campaign.advertising_channel_type.name
    if not campaigns:
        return [], set(), {}
    for res in ("campaign_criterion", "ad_group_criterion"):
        for row in ga.search(customer_id=customer_id, query=f"""
                SELECT campaign.name, {res}.location.geo_target_constant FROM {res}
                WHERE {LIVE} AND campaign.advertising_channel_type IN ({types}) AND {res}.type = 'LOCATION'
                  AND {res}.negative = FALSE"""):
            if row.campaign.name in campaigns:
                geo[row.campaign.name].add(getattr(row, res).location.geo_target_constant)
    constants = sorted({g for gs in geo.values() for g in gs})
    country = {}
    for i in range(0, len(constants), 500):
        names = ", ".join(f"'{g}'" for g in constants[i:i + 500])
        for row in ga.search(customer_id=customer_id, query=f"SELECT geo_target_constant.resource_name, "
                             f"geo_target_constant.country_code FROM geo_target_constant "
                             f"WHERE geo_target_constant.resource_name IN ({names})"):
            country[row.geo_target_constant.resource_name] = row.geo_target_constant.country_code

    def list_domains(shared_set: str) -> set[str]:
        return {norm_domain(r.shared_criterion.placement.url) for r in ga.search(customer_id=customer_id, query=
                f"SELECT shared_criterion.placement.url FROM shared_criterion WHERE shared_set.resource_name = "
                f"'{shared_set}' AND shared_criterion.type = 'PLACEMENT'")}

    account = set()
    for row in ga.search(customer_id=customer_id, query="SELECT customer_negative_criterion.type, "
                         "customer_negative_criterion.placement.url, customer_negative_criterion.placement_list.shared_set "
                         "FROM customer_negative_criterion WHERE customer_negative_criterion.type IN ('PLACEMENT', 'PLACEMENT_LIST')"):
        n = row.customer_negative_criterion
        account |= {norm_domain(n.placement.url)} if n.type_.name == "PLACEMENT" else list_domains(n.placement_list.shared_set)
    per_campaign: dict[str, set[str]] = defaultdict(set)
    cache: dict[str, set[str]] = {}
    for row in ga.search(customer_id=customer_id, query=f"""
            SELECT campaign.name, shared_set.resource_name FROM campaign_shared_set
            WHERE {LIVE} AND shared_set.type = 'NEGATIVE_PLACEMENTS' AND campaign_shared_set.status = 'ENABLED'"""):
        ss = row.shared_set.resource_name
        cache.setdefault(ss, list_domains(ss))
        per_campaign[row.campaign.name] |= cache[ss]
    for row in ga.search(customer_id=customer_id, query=f"""
            SELECT campaign.name, campaign_criterion.placement.url FROM campaign_criterion
            WHERE {LIVE} AND campaign_criterion.type = 'PLACEMENT' AND campaign_criterion.negative = TRUE"""):
        per_campaign[row.campaign.name].add(norm_domain(row.campaign_criterion.placement.url))
    rows = [{"name": n, "channel": ch, "countries": sorted({country.get(g, "") for g in geo[n]} - {""})}
            for n, ch in campaigns.items()]
    return rows, account, dict(per_campaign)


def fetch_call_setup(ga, customer_id: str) -> tuple[dict, list[dict], list[str]]:
    """Nastavenie hovorov účtu, zapnuté konverzné akcie a stav konverzií telefónov v reklame (assety CALL)."""
    setting = {"reporting": False, "conversion_reporting": False}
    for row in ga.search(customer_id=customer_id, query="""
            SELECT customer.call_reporting_setting.call_reporting_enabled,
                   customer.call_reporting_setting.call_conversion_reporting_enabled FROM customer"""):
        s = row.customer.call_reporting_setting
        setting = {"reporting": bool(s.call_reporting_enabled), "conversion_reporting": bool(s.call_conversion_reporting_enabled)}
    actions = []
    for row in ga.search(customer_id=customer_id, query="""
            SELECT conversion_action.name, conversion_action.type, conversion_action.category,
                   conversion_action.primary_for_goal, conversion_action.phone_call_duration_seconds
            FROM conversion_action WHERE conversion_action.status = 'ENABLED'"""):
        a = row.conversion_action
        actions.append({"name": a.name, "type": a.type_.name, "category": a.category.name,
                        "primary": bool(a.primary_for_goal), "duration": a.phone_call_duration_seconds})
    assets = [row.asset.call_asset.call_conversion_reporting_state.name for row in ga.search(customer_id=customer_id, query="""
            SELECT asset.type, asset.call_asset.call_conversion_reporting_state, campaign.status, campaign_asset.status
            FROM campaign_asset
            WHERE asset.type = 'CALL' AND campaign_asset.status = 'ENABLED' AND campaign.status = 'ENABLED'""")]
    return setting, actions, assets


def fetch_count_campaigns(ga, customer_id: str, prefix: str | None, today: date) -> list[dict]:
    """Bežiace kampane so stratégiou a akciami, ktoré počítajú do stĺpca Konverzie, za COUNT_DAYS dní."""
    start, end = (today - timedelta(days=COUNT_DAYS)).isoformat(), (today - timedelta(days=1)).isoformat()
    camps: dict[int, dict] = {}
    for row in ga.search(customer_id=customer_id, query=f"""
            SELECT campaign.id, campaign.name, campaign.status, campaign.experiment_type,
                   campaign.bidding_strategy_type, segments.conversion_action_name,
                   segments.conversion_action_category, metrics.conversions, metrics.conversions_value
            FROM campaign
            WHERE {LIVE} AND segments.date BETWEEN '{start}' AND '{end}' AND metrics.conversions > 0"""):
        if prefix and not row.campaign.name.startswith(prefix):
            continue
        c = camps.setdefault(row.campaign.id, {"name": row.campaign.name, "actions": [],
                                               "strategy": row.campaign.bidding_strategy_type.name})
        c["actions"].append({"name": row.segments.conversion_action_name,
                             "category": row.segments.conversion_action_category.name,
                             "conv": row.metrics.conversions, "value": row.metrics.conversions_value})
    return list(camps.values())


def fetch_adjustments(ga, customer_id: str, prefix: str | None) -> list[dict]:
    """Úpravy ponúk bežiacich kampaní (zariadenie, poloha, čas) a zapnutých skupín (zariadenie)."""
    out = []

    def modifier(msg):
        return msg.bid_modifier if msg._pb.HasField("bid_modifier") else None   # nenastavené ≠ 0 (−100 %)

    base = "campaign.name, campaign.status, campaign.experiment_type, campaign.bidding_strategy_type, " \
           "campaign.target_cpa.target_cpa_micros"
    for row in ga.search(customer_id=customer_id, query=f"""
            SELECT {base}, campaign_criterion.type, campaign_criterion.negative, campaign_criterion.bid_modifier,
                   campaign_criterion.device.type
            FROM campaign_criterion
            WHERE {LIVE} AND campaign_criterion.type IN ('LOCATION', 'PROXIMITY', 'AD_SCHEDULE', 'DEVICE')
              AND campaign_criterion.negative = FALSE"""):
        if prefix and not row.campaign.name.startswith(prefix):
            continue
        c = row.campaign_criterion
        out.append({"campaign": row.campaign.name, "strategy": row.campaign.bidding_strategy_type.name,
                    "scope": "kampaň", "kind": c.type_.name, "label": c.device.type_.name, "modifier": modifier(c),
                    "target_cpa": row.campaign.target_cpa.target_cpa_micros / 1e6})
    for row in ga.search(customer_id=customer_id, query=f"""
            SELECT {base}, ad_group.name, ad_group.status, ad_group_bid_modifier.device.type,
                   ad_group_bid_modifier.bid_modifier
            FROM ad_group_bid_modifier WHERE {LIVE} AND ad_group.status = 'ENABLED'"""):
        m = row.ad_group_bid_modifier
        if (prefix and not row.campaign.name.startswith(prefix)) or m.device.type_.name in ("UNSPECIFIED", "UNKNOWN"):
            continue
        out.append({"campaign": row.campaign.name, "strategy": row.campaign.bidding_strategy_type.name,
                    "scope": row.ad_group.name, "kind": "DEVICE", "label": m.device.type_.name, "modifier": modifier(m),
                    "target_cpa": row.campaign.target_cpa.target_cpa_micros / 1e6})
    return out


# ---------- kontroly: každá vráti (závažnosti nálezov, riadky markdownu) ----------

def check_blocked(ga, client, customer_id, prefix, top):
    import daily_check_guard as guard
    campaigns, groups = guard.fetch_status_reasons(ga, client, customer_id, prefix)
    alerts = guard.blocked_alerts(campaigns, groups)
    lines = [f"- **{a['severity']}** · {a['scope']}: {a['message']}" for a in alerts[:top]]
    if len(alerts) > top:
        lines.append(f"- … a ďalších {len(alerts) - top}")
    lines.append(f"\nSkontrolovaných {len(campaigns)} bežiacich kampaní a {len(groups)} zapnutých skupín. Rozpočet, "
                 f"učenie stratégie a nízku hľadanosť táto kontrola nehlási.")
    return [a["severity"] for a in alerts], lines


def check_policy(ga, customer_id, prefix, top):
    import daily_check_guard as guard
    ads = fetch_disapproved_ads(ga, customer_id, prefix)
    assets = guard.asset_alerts(guard.fetch_asset_policy(ga, customer_id, prefix))
    levels, lines = [], []
    by_campaign: dict[str, list[dict]] = defaultdict(list)
    for ad in ads:
        by_campaign[ad["campaign"]].append(ad)
    for campaign, rows in sorted(by_campaign.items(), key=lambda kv: -len(kv[1]))[:top]:
        topics = sorted({t for r in rows for t in r["topics"]})
        levels.append("VYSOKÉ")
        lines.append(f"- **VYSOKÉ** · {campaign}: {len(rows)} zamietnutých reklám"
                     + (f" (zásada: {', '.join(topics)})" if topics else "")
                     + f"; skupiny: {', '.join(sorted({r['ad_group'] for r in rows})[:4])}")
    for a in assets[:top]:
        levels.append(a["severity"])
        lines.append(f"- **{a['severity']}** · {a.get('scope') or 'účet'}: {a['message']}")
    return levels, lines


def check_urls(ga, customer_id, prefix, top, limit):
    import asset_coverage as ac
    uses = fetch_ad_urls(ga, customer_id, prefix)
    for url, where in ac.fetch_link_urls(ga, customer_id).items():
        for w in where:
            if prefix and "kampaň" in w["where"] and prefix not in w["where"]:
                continue
            uses.setdefault(url, []).append({"kind": "asset", "where": f"{ac.type_label(w['type'])} „{w['text']}“ ({w['where']})"})
    chosen, skipped = pick_urls(uses, limit)
    merged: dict[str, list[dict]] = defaultdict(list)
    for url, where in uses.items():
        merged[url.split("#", 1)[0]].extend(where)
    results = ac.check_link_urls({u: merged[u] for u in chosen})
    levels, lines = [], []
    bad = [r for r in results if r["problem"]]
    for r in bad[:top]:
        sev = url_severity(r["uses"], r["problem"])
        levels.append(sev)
        places = "; ".join(w["where"] for w in r["uses"][:3]) + (f" a ďalších {len(r['uses']) - 3}" if len(r["uses"]) > 3 else "")
        lines.append(f"- **{sev}** · {r['url']}: {r['problem']}. Použité: {places}")
    levels += [url_severity(r["uses"], r["problem"]) for r in bad[top:]]
    if len(bad) > top:
        lines.append(f"- … a ďalších {len(bad) - top}")
    chains = [r for r in results if not r["problem"] and r.get("note")]
    lines.append(f"\nOtvorených {len(results)} rôznych adries (reklamy, skupiny podkladov, assety), s problémom {len(bad)}"
                 + (f", s reťazou presmerovaní {len(chains)}" if chains else "")
                 + (f". **Neotvorených {skipped}** nad limit --max-urls {limit}" if skipped else "") + ".")
    return levels, lines


def check_negatives(ga, customer_id, prefix, top):
    import negative_conflicts as nc
    keywords = [k for k in nc.fetch_keywords(ga, customer_id, None) if not prefix or k["campaign"].startswith(prefix)]
    negatives, _ = nc.fetch_negatives(ga, customer_id)
    conflicts = nc.find_conflicts(keywords, negatives)
    metrics = nc.fetch_metrics(ga, customer_id, CONVERSION_LOOKBACK_DAYS) if conflicts else {}
    rows = []
    for c in conflicts:
        kw = c["keyword"]
        conv = metrics.get((kw["ad_group_id"], kw["criterion_id"]), {}).get("conversions", 0.0)
        rows.append((conflict_severity(c["type"], conv), conv, c))
    rows.sort(key=lambda r: (SEVERITIES.index(r[0]), -r[1]))
    lines = []
    for sev, conv, c in rows[:top]:
        kw, neg = c["keyword"], c["negatives"][0]
        lines.append(f"- **{sev}** · „{kw['text']}“ ({MATCH_SK.get(kw['match'], kw['match'])}, {kw['campaign']} › {kw['ad_group']}) "
                     f"blokuje negatívum „{neg['text']}“ ({MATCH_SK.get(neg['match'], neg['match'])}, {neg['source']})"
                     + (f"; slovo malo za rok {conv:.1f} konverzie".replace(".", ",") if conv else "")
                     + (" · konflikt len cez diakritiku" if c["type"] == "DIAKRITIKA" else ""))
    if len(rows) > top:
        lines.append(f"- … a ďalších {len(rows) - top}")
    lines.append(f"\nPorovnaných {len(keywords)} aktívnych slov s {len(negatives)} vylučujúcimi slovami zo všetkých "
                 f"úrovní. Porovnáva sa text slov, nie skutočné dopyty.")
    return [r[0] for r in rows], lines


def check_duplicates(ga, customer_id, prefix, top, today):
    import search_structure as ss
    live = ss.fetch_live_keywords(ga, customer_id, prefix)
    campaigns = {k["campaign_id"]: k["campaign"] for k in live}
    start, end = (today - timedelta(days=DUPLICATE_DAYS)).isoformat(), (today - timedelta(days=1)).isoformat()
    totals = ss.fetch_keyword_totals(ga, customer_id, start, end, campaigns) if campaigns else []
    dups = ss.duplicate_keywords(live, totals, ss.fetch_campaign_areas(ga, customer_id))
    same = [d for d in dups if d["same_area"]]
    lines = []
    for d in same[:top]:
        parts = "; ".join(f"{r['campaign']} ({', '.join(MATCH_SK.get(m, m) for m in r['matches'])}, {r['cost']:.2f})".replace(".", ",")
                          for r in d["rows"][:4])
        lines.append(f"- **STREDNÉ** · „{d['text']}“ v {len(d['rows'])} kampaniach s rovnakou oblasťou: {parts}")
    if len(same) > top:
        lines.append(f"- … a ďalších {len(same) - top}")
    lines.append(f"\nAktívnych slov {len(live)} v {len(campaigns)} vyhľadávacích kampaniach; sumy sú náklady slova za "
                 f"{DUPLICATE_DAYS} dní. Slov v kampaniach rozdelených podľa oblasti (zámer): {len(dups) - len(same)}.")
    return ["STREDNÉ"] * len(same), lines


def check_settings(ga, customer_id, prefix, top):
    campaigns = fetch_settings(ga, customer_id, prefix)
    found = settings_findings(campaigns)
    lines = [f"- **{f['severity']}** · {f['campaign']}: {f['text']}" for f in found[:top]]
    if len(found) > top:
        lines.append(f"- … a ďalších {len(found) - top}")
    partners = [c["name"] for c in campaigns if c["channel"] == "SEARCH" and c["partners"]]
    lines.append(f"\nPartneri vyhľadávania sú zapnutí v {len(partners)} z "
                 f"{sum(1 for c in campaigns if c['channel'] == 'SEARCH')} vyhľadávacích kampaní; zmenu navrhni, len keď "
                 f"to ich čísla podložia (audit, 8.14).")
    return [f["severity"] for f in found], lines


def check_texts(ga, customer_id, prefix, top, today):
    texts = fetch_ad_texts(ga, customer_id, prefix)
    found = stale_text_findings(texts, today)
    lines = [f"- **{f['severity']}** · {f['campaign']}, {f['where']}"
             + (f" a ďalšie výskyty ({f['count'] - 1})" if f["count"] > 1 else "") + f": „{f['text']}“ ({f['reason']})"
             for f in found[:top]]
    if len(found) > top:
        lines.append(f"- … a ďalších {len(found) - top}")
    lines.append(f"\nPrečítaných {len(texts)} riadkov bežiacich reklám (RSA a PMax). Rok a sezóna sú podnet: over text.")
    return [f["severity"] for f in found], lines


def check_calls(ga, customer_id, top, client_key=None):
    from pathlib import Path
    setting, actions, assets = fetch_call_setup(ga, customer_id)
    brief = Path(__file__).resolve().parent.parent / "clients" / str(client_key) / "brief.md"
    exception = brief_call_exception(brief.read_text(encoding="utf-8")) if client_key and brief.exists() else ""
    found = apply_call_exception(call_findings(setting, actions, assets), exception)
    lines = [f"- **{f['severity']}** · {f['scope']}: {f['text']}" for f in found[:top]]
    real = [a for a in actions if is_phone_action(a) and is_real_call(a)]
    calls = ", ".join(f"„{a['name']}“ ({a['type']}, {'primárna' if a['primary'] else 'sekundárna'}, od {a['duration']} s)"
                      for a in real[:6]) or "žiadna"
    lines.append(f"\nPrehľady hovorov {'zapnuté' if setting['reporting'] else 'vypnuté'}; telefónov v reklame "
                 f"{len(assets)}; akcie skutočných hovorov: {calls}. Minimálnu dĺžku hovoru porovnaj s tým, aký hovor "
                 f"je pre klienta dopyt (brief); dvojité počítanie hovorov kontroluje audit 7.2. Keď meranie u klienta "
                 f"nejde, dôvod a náhradu zapíš do briefu, riadok „Meranie hovorov“ (`references/operations-tactics.md`).")
    return [f["severity"] for f in found], lines


def check_count_bidding(ga, customer_id, prefix, top, today):
    campaigns = fetch_count_campaigns(ga, customer_id, prefix, today)
    found = count_bidding_findings(campaigns)
    lines = [f"- **{f['severity']}** · {f['campaign']}: {f['text']}" for f in found[:top]]
    if len(found) > top:
        lines.append(f"- … a ďalších {len(found) - top}")
    n = sum(1 for c in campaigns if c["strategy"] in COUNT_STRATEGIES)
    lines.append(f"\nKampaní na počet konverzií s konverziou za {COUNT_DAYS} dní: {n} z {len(campaigns)}. Hodnota na "
                 f"konverziu je z dát kampane; prahy sú pracovné (hlavička skriptu).")
    return [f["severity"] for f in found], lines


def check_adjustments(ga, customer_id, prefix, top):
    rows = fetch_adjustments(ga, customer_id, prefix)
    found, excluded = adjustment_findings(rows)
    lines = [f"- **{f['severity']}** · {f['campaign']}: {f['text']}" for f in found[:top]]
    if len(found) > top:
        lines.append(f"- … a ďalších {len(found) - top}")
    lines.append(f"\nPrečítaných {len(rows)} riadkov úprav (zariadenie, poloha, čas). Zariadenia vylúčené na −100 %: "
                 + ("; ".join(excluded[:top]) + (f" a ďalších {len(excluded) - top}" if len(excluded) > top else "")
                    if excluded else "žiadne")
                 + ". Vylúčenie platí pri každej stratégii; over, či je zámer zapísaný v briefe.")
    return [f["severity"] for f in found], lines


def check_disinfo(ga, customer_id, prefix, top):
    campaigns, account, per_campaign = fetch_disinfo(ga, customer_id, prefix)
    found = disinfo_findings(campaigns, account, per_campaign)
    lines = [f"- **{f['severity']}** · {f['campaign']}: {f['text']}" for f in found[:top]]
    if len(found) > top:
        lines.append(f"- … a ďalších {len(found) - top}")
    relevant = [c for c in campaigns if set(c["countries"]) & DISINFO_COUNTRIES]
    lines.append(f"\nBežiace Display, Demand Gen a PMax kampane na SK/CZ: {len(relevant)} z {len(campaigns)}. "
                 f"Na účte vylúčených {len(DISINFO_REFERENCE & account)} z {len(DISINFO_REFERENCE)} kontrolných webov. "
                 f"Zoznam sa mení: pri práci na klientovi ho raz za čas obnov z konspiratori.sk/osetrenie-kampane.")
    return [f["severity"] for f in found], lines


# ---------- výpis ----------

def main() -> int:
    parser = argparse.ArgumentParser(description="Diagnostika účtu: rýchla kontrola stavby účtu na jednom mieste")
    parser.add_argument("--client")
    parser.add_argument("--customer-id")
    parser.add_argument("--login-customer-id")
    parser.add_argument("--no-url-check", action="store_true")
    parser.add_argument("--max-urls", type=int, default=80)
    parser.add_argument("--top", type=int, default=15)
    args = parser.parse_args()
    if bool(args.client) == bool(args.customer_id):
        print("Zadaj --client (klient z konfigurácie), alebo --customer-id (účet mimo nej).")
        return 1
    if not 1 <= args.max_urls <= 500 or not 1 <= args.top <= 200:
        print("--max-urls je 1 až 500, --top 1 až 200.")
        return 1

    import budget_advisor as ba   # klient API a cesta ku konfigurácii

    if args.client:
        with open(ba.CONFIG_PATH, encoding="utf-8") as fh:
            accounts = [a for a in json.load(fh)["accounts"] if a["client"] == args.client]
        if not accounts:
            print(f"Klient '{args.client}' nie je v konfigurácii; účet mimo nej zadaj cez --customer-id.")
            return 1
        account = accounts[0]
    else:
        account = {"name": f"Účet {args.customer_id}", "customer_id": args.customer_id.replace("-", "")}
    customer_id, prefix = str(account["customer_id"]), account.get("campaign_prefix")
    login = str(args.login_customer_id or account.get("login_customer_id") or os.environ.get("GOOGLE_ADS_CUSTOMER_ID", ""))
    client = ba.build_client(login)
    ga = client.get_service("GoogleAdsService")
    today = date.today()

    checks = [
        ("1. Nemôže zobrazovať", "doplň alebo zapni, čo chýba; novú kampaň over `build_verify.py`",
         lambda: check_blocked(ga, client, customer_id, prefix, args.top)),
        ("2. Zamietnuté reklamy a assety", "oprav stránku alebo text podľa zásady; assety `asset_coverage.py`",
         lambda: check_policy(ga, customer_id, prefix, args.top)),
        ("3. Nefunkčné cieľové stránky", "oprav adresu v reklame alebo assete; stránku over v prehliadači",
         None if args.no_url_check else lambda: check_urls(ga, customer_id, prefix, args.top, args.max_urls)),
        ("4. Negatíva blokujú vlastné slová", "`negative_conflicts.py` a `/negative-keywords` (zámer, alebo omyl?)",
         lambda: check_negatives(ga, customer_id, prefix, args.top)),
        ("5. Slovo vo viacerých kampaniach", "`/search-structure`: ktorá kampaň má slovo niesť",
         lambda: check_duplicates(ga, customer_id, prefix, args.top, today)),
        ("6. Nastavenia kampaní", "audit, kroky 8.1 a 8.14; zmena po schválení",
         lambda: check_settings(ga, customer_id, prefix, args.top)),
        ("7. Neaktuálne texty reklám", "over text; úprava cez `/ad-copy` alebo `/rsa-review`, po schválení",
         lambda: check_texts(ga, customer_id, prefix, args.top, today)),
        ("8. Meranie hovorov", "audit 7.2; nastavenie účtu po schválení, meranie z webu zadanie do analytics-workspace",
         lambda: check_calls(ga, customer_id, args.top, args.client)),
        ("9. Bidding na počet pri rôznych hodnotách", "audit 7.1 a 7.2, `/bidding-strategy-selector`",
         lambda: check_count_bidding(ga, customer_id, prefix, args.top, today)),
        ("10. Úpravy ponúk a stratégia", "audit 8.13; odstránenie úpravy po schválení",
         lambda: check_adjustments(ga, customer_id, prefix, args.top)),
        ("11. Konšpiračné weby (SK/CZ)", "GDN skill, krok 4: zoznam z konspiratori.sk na účet, po schválení",
         lambda: check_disinfo(ga, customer_id, prefix, args.top)),
    ]
    summary, sections, failed = [], [], 0
    for name, next_step, run in checks:
        if run is None:
            summary.append(summary_row(name, None, "spusti bez --no-url-check"))
            sections.append((name, ["Kontrola vynechaná na želanie (--no-url-check)."]))
            continue
        try:
            levels, lines = run()
        except Exception as exc:  # noqa: BLE001  (jedna zlyhaná kontrola nesmie zastaviť ostatné)
            failed += 1
            reason = " ".join(str(exc).split())[:160] or type(exc).__name__
            summary.append(summary_row(name, [], next_step, error=reason))
            sections.append((name, [f"**Kontrola neprebehla:** {reason}. Výsledok nie je „bez nálezu“."]))
            continue
        summary.append(summary_row(name, levels, next_step))
        sections.append((name, lines if levels else ["Bez nálezu."] + [line for line in lines if line.startswith("\n")]))

    done = [s for s in summary if s["state"] not in ("NEPREBEHLA", "vynechaná")]
    hard = [s for s in done if s["state"] in SEVERITIES[:3]]
    print(f"# {account['name']} — diagnostika účtu\n")
    print(f"Beh {today.isoformat()} · len čítanie" + (f" · len kampane s prefixom „{prefix}“" if prefix else "") + "\n")
    print(f"**Súhrn:** {len(hard)} z {len(done)} kontrol s nálezom"
          + (f", najvyššia závažnosť {worst([s['state'] for s in hard])}" if hard else "")
          + (f"; **{failed} kontrol neprebehlo**" if failed else "") + ".\n")
    print("| Kontrola | Stav | Nálezov | Kam ďalej |")
    print("|---|---|---:|---|")
    for s in summary:
        print(f"| {s['name']} | {s['state']} | {s['count']} | {s['next']} |")
    for name, lines in sections:
        print(f"\n## {name}\n")
        print("\n".join(lines))
    print("\nDiagnostika hovorí, čo je v stavbe účtu rozbité, nie ako účet zarába. Zmenu v účte navrhni podľa "
          "príslušného postupu a urob ju až po schválení.")
    return 2 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
