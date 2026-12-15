#!/usr/bin/env python3
"""
Inkrementalita kampaní Google Ads: odhad bez testu a uskutočniteľnosť testu (VO VÝVOJI)
=======================================================================================

STAV
    Nástroj je vo vývoji. Dva príkazy:
      estimate  (fáza 2, hlavná cesta) odhad bez vypínania kampaní: rozpätie ROAS / CPA pri každej kampani podľa
                Ads, GA4 a pásma zo zdrojov oproti bodu zvratu; prirodzené experimenty (dni, keď kampane stáli)
                s intervalom z bežného kolísania; brand oproti organike v Search Console.
      plan      (fáza 1) či by sa pri objeme klienta oplatil plný test s vypnutím kampaní (geo / switchback).
                Pri väčšine klientov vychádza, že test jednotlivej kampane nedáva zmysel a test skupiny je drahý,
                preto je hlavnou cestou `estimate`.
    Výstup je podklad na diskusiu s používateľom, nie odporúčanie pre klienta. Plán vývoja a otvorené otázky:
    `operations/playbooks/incrementality-skill.md`.

ESTIMATE
    1. Citlivosť na predpoklad IF (posledných 56 dní alebo od --share-from). Hlavný údaj je POTREBNÝ IF = bod
       zvratu ÷ ROAS v Ads (lead gen: CPA v Ads ÷ cieľová CPA z konfigurácie): aká časť vykázaných tržieb musí byť
       naozaj vďaka kampani, aby pokryla náklady na reklamu. Nepotrebuje predpoklad o IF. Vedľa scenár typu
       kampane (pásmo IF zo zdrojov v operations/incrementality-config.json, nie interval pravdepodobnosti)
       a verdikt „v scenári“. Robustný je len „pod bodom zvratu aj pri IF 1“. Skupiny kampaní: scenár len z kampaní,
       ktoré pásmo majú, s pokrytím; bez úplného pokrytia bez verdiktu; súčet predpokladá sčítateľnosť prínosov.
       ROAS podľa GA4 = obrat z relácií kampane (všetky krajiny, ako náklady v Ads) ÷ náklady; pri rozdielnej mene
       Ads a GA4 sa neukazuje. Typ kampane podľa názvu, prepis podľa ID v konfigurácii (`kinds`).
    2. Prirodzené experimenty: epizóda = kampaň pod 25 % bežných kliknutí (medián 28 dní) 2–28 dní a potom
       návrat aspoň na polovicu (pokles kliknutí môže byť aj poklesom dopytu). Prekrývajúce sa epizódy sú jedna
       udalosť. Výsledok (outcome_spec: e-shop nákupy GA4 a v Ads akcie kategórie PURCHASE; lead gen udalosti
       a akcie z konfigurácie, bez nich IF voči Ads nie) očistený o deň v týždni (faktory bez epizód a sezóny);
       zmena = log((počas + c) ÷ (okolie + c)), c = pol udalosti na okno, okolie 28 dní pred a po bez dní iných
       epizód; pásmo empirického kolísania z rovnako dlhých okien bez epizód, ktorých okolie nezasahuje do sezóny
       (15. 11.–31. 12.). Ako 95 % interval overené len na simulácii (tests), nie na reálnych dátach.
       Očakávaný pokles pri IF 1 = Σ podiel kampane (GA4 posledná relácia, resp. zodpovedajúce konverzie Ads)
       × o koľko klesli jej kliknutia. Automatický výklad epizódy nie je overenie: stav (neoverená / použiteľná /
       vylúčená) zapisuje človek do konfigurácie po overení v logu; súhrn spája len použiteľné epizódy tých istých
       kampaní (podľa ID) a predpokladá ich nezávislosť.
    3. Brand cez Search Console (token MCP servera gsc, len čítanie, chyba odhad nezastaví): organické brandové
       kliknutia a kliknutia brandových kampaní ako dve čísla (rôzne definície, nedávať do pomeru); pri epizódach
       brandu, koľko kliknutí prevzala organika. Dni po poslednom dni dát GSC sú „bez dát“, nie nula. Regresia na
       bežných dňoch (organické ~ platené kliknutia) sa nepoužíva: vie vyjsť s opačným znamienkom (dopyt hýbe
       oboma) a podiel zobrazení brandu kolíše kvôli širším dopytom.

ÚČEL
    Vykázaný ROAS kampane hovorí, koľko konverzií Google kampani pripísal, nie koľko by bez nej nevzniklo.
    Pri brande, remarketingu a PMaxe so zachytávaným brandom býva rozdiel 1,5- až 4-násobný (zdroje
    v `references/bidding-tactics.md`, sekcia „Inkrementalita“). Zmerať sa dá len testom: kampaň sa na čas
    vypne v časti krajiny alebo v časti týždňov a porovná sa výsledok e-shopu v GA4 (nie konverzie pripísané
    reklame) s kontrolou. Faktor inkrementality (IF) = o koľko klesol výsledok ÷ koľko kampani pripisoval Ads.

    `plan` na histórii klienta, kde sa nič netestovalo, zmeria, ako veľmi výsledok kolíše sám od seba (A/A test),
    a z toho odvodí, s akou presnosťou by test IF odhadol. Dva dizajny:

      geo         kampaň sa vypne v časti regiónov (krajov, žúp) a beží v ostatných. Odhad: pomer výsledku
                  testovej a kontrolnej skupiny počas testu oproti tomu istému pomeru za 56 dní pred testom
                  (rozdiel rozdielov v logaritmoch). Regióny sú z GA4 (podľa IP adresy).
      switchback  kampaň sa v celej krajine strieda po týždňoch: zapnutá, vypnutá, vypnutá, zapnutá (ABBA,
                  lineárny trend sa vyruší). Odhad: priemer týždňov bez kampane ÷ priemer týždňov s kampaňou,
                  bez prvého dňa každého týždňa (konverzie z kliknutí z predošlého týždňa). Hodí sa pre brand
                  a remarketing; pri Smart Biddingu na Shoppingu a PMaxe by týždenné vypínanie rozbíjalo učenie.

METRIKY VÝSLEDKU
    nákupy, obrat                 všetky nákupy v GA4 v krajine. Nevychýlené, ale s najväčším šumom.
    nákupy z Google, obrat z …    len relácie google / cpc a google / organic. Pri vypnutej kampani zachytí
                                  presun na organický výsledok (ako Google Search Ads Pause Studies, 2011),
                                  šum z priamych návštev, e-mailu a porovnávačov odpadne a podiel kampane je
                                  väčší. Je však skreslená oboma smermi, preto ORIENTAČNÁ: kto pri vypnutej
                                  reklame príde priamo, v nej chýba (IF vyjde vyšší), a nákupy, ktoré reklama
                                  spôsobila, ale GA4 ich pripísal priamej návšteve, v nej tiež chýbajú (IF vyjde
                                  nižší). Ads hlási bežne viac konverzií než GA4 nákupov z Google (o štvrtinu
                                  až o polovicu). Ktorý smer prevláda, ukáže až prvý test,
                                  v ktorom sa zmerajú obe metriky.
    Nákupy majú menej šumu než obrat (pri drahom sortimente jedna objednávka pohne týždňom).

PODIEL KAMPANE A IF
    Podiel kampane = nákupy (obrat), ktoré GA4 pripísal reláciám kampane (sessionGoogleAdsCampaignId), ÷ nákupy
    (obrat) v GA4 za 56 dní (--share-from posunie začiatok za zmenu merania). Je na rovnakom základe ako výsledok
    testu, preto sa z neho počíta presnosť. IF je potom „voči GA4“: o koľko klesnú nákupy ÷ koľko ich GA4 kampani
    pripisoval; na základ Ads sa prepočíta × (nákupy GA4 ÷ konverzie Ads kampane). Podiel z Ads by bol nafúknutý:
    Ads pripisuje kampaniam bežne 1,3- až 3,5-krát viac nákupov než GA4 (GA4 navyše môže merať len časť nákupov,
    ktoré vidí serverové meranie). Report ukazuje pomer Ads ÷ GA4 pri každej kampani.
    Skupiny „Shopping + PMax“ a „celý Google Ads“ sa vyhodnotia ako jedna kampaň (vypnú sa naraz): väčší podiel,
    otázka „koľko prináša Shopping, resp. Google Ads spolu“.

AKO SA POČÍTA USKUTOČNITEĽNOSŤ
    - A/A: odhad sa spočíta pre každé okno histórie (posun po 7 dňoch, okná cez 15. 11.–31. 12. sa vynechajú,
      test by sa v sezóne nespúšťal). Kampaň sa v histórii nevypínala, správny odhad je 0; odmocnina priemerného
      štvorca odhadov (SD) je šum testu.
    - Geo: rozdelenie regiónov sa vyberá zo všetkých kombinácií s podielom obratu testovej skupiny v pásme
      --test-share (default 30–50 %). Vyberá sa podľa šumu nákupov na staršej polovici histórie a šum sa meria na
      novšej polovici, aby výber nebol optimistický. Vedľa je medián šumu všetkých kombinácií (typické náhodné
      rozdelenie).
    - Zachytiteľný pokles = 2,8 × SD (5 % hladina, 80 % sila). Kampaň s podielom p pri IF zníži výsledok
      o p × IF. Presnosť odhadu IF = ±1,96 × SD ÷ p (polšírka 95 % intervalu); pri každej kampani a dizajne sa
      vyberie metrika a dĺžka s najlepšou presnosťou. Verdikt: do ±0,30 použiteľný (odlíši IF 0,3 od 0,9),
      do ±0,50 hrubý (povie, či je kampaň výrazne nadhodnotená), nad ±0,50 test nemá zmysel.

POUŽITIE
    python3 scripts/incrementality.py estimate --client svetloshop --save
    python3 scripts/incrementality.py plan --client notebookbazar --share-from 2026-09-21
    (výstup s --save: operations/incrementality/<klient>/YYYY-MM-DD_<príkaz>.md)

    --client        klient z operations/daily-check-config.json (e-shop s ga4_property)
    --country       krajina v GA4 (anglický názov, napr. Slovakia); default krajina s najväčším obratom
    --test-share    (plan) pásmo podielu obratu testových regiónov, napr. 0.3-0.5
    --history       dní histórie GA4 (default 400)
    --share-from    začiatok okna podielu kampaní (default 56 dní dozadu); po zmene merania daj deň po nej
    --save          uložiť report do operations/incrementality/<klient>/

NASTAVENIE
    Google Ads: premenné GOOGLE_ADS_* (viď CLAUDE.md). GA4: gcloud ADC (`gcloud auth application-default login`),
    property z poľa ga4_property v operations/daily-check-config.json. Search Console (voliteľne): token MCP servera
    gsc v ~/Library/Application Support/mcp-gsc/token.json (rozsah webmasters.readonly, skript ho nemení) a pole
    `site` klienta v operations/keyword-monitor-config.json; bez nich časť 3 povie, že chýba.

OBMEDZENIA (známe, riešia sa vo fáze 2)
    - GA4 určuje región z IP adresy. Mobilní operátori a firmy sa často hlásia z hlavného mesta (kraj hlavného
      mesta môže mať v GA4 aj vyše tretiny nákupov). Google Ads vypína reklamu podľa vlastnej polohy, GA4 nákup
      zaradí podľa IP, časť testovej skupiny sa preto môže merať v kontrole a odhad IF vyjde nižší, než je.
      Presnejšie by boli objednávky podľa PSČ doručenia z e-shopu.
    - Podiel z GA4 je podľa poslednej relácie. Kampaň, ktorá nákup spustila, ale GA4 ho pripísal inej relácii
      (návrat priamo), má podiel nižší, než by mala, a presnosť IF vychádza konzervatívne.
    - Predpokladá sa rovnaký podiel kampane vo všetkých regiónoch.
    - Okná A/A sa prekrývajú (posun 7 dní), šum je preto z menej nezávislých pozorovaní, než je okien.
"""

from __future__ import annotations
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import itertools
import math
import random
import re
import statistics
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from change_impact import value_divisor                                    # rovnaký priečinok
from budget_advisor import cell, sk_num                                    # rovnaký priečinok
from landing_page_priority import ga4_report, is_brand_campaign            # rovnaký priečinok
from ngram_search_terms import build_client, fold                          # rovnaký priečinok
from search_structure import load_accounts                                 # rovnaký priečinok

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "operations" / "incrementality"

HISTORY_DAYS = 400          # koľko dní GA4 sa číta na A/A
SHARE_DAYS = 56             # z koľkých dní sa počíta podiel kampane na výsledku a jej náklady
PRE_DAYS = 56               # porovnávacie obdobie pred testom (geo)
GEO_LENGTHS = (28, 42, 56)  # dĺžky geo testu v dňoch
SWITCH_WEEKS = (4, 8, 12)   # dĺžky switchbacku v týždňoch (násobky ABBA)
WASHOUT_DAYS = 1            # prvé dni každého týždňa switchbacku sa nerátajú
STEP_DAYS = 7               # posun okien A/A
BLACKOUT = ((11, 15), (12, 31))  # sezóna, v ktorej sa test nespúšťa (okná cez ňu sa vynechajú)
TEST_SHARE = (0.30, 0.50)   # default pásmo podielu obratu v testových regiónoch
MIN_UNIT_SHARE = 0.01       # región s menším podielom obratu sa do geo dizajnu nezaraďuje
MAX_SUBSETS = 3000          # pri mnohých regiónoch (HU) sa kombinácie vzorkujú
MIN_WINDOWS = 8             # menej okien A/A = málo histórie na verdikt
MDE_Z = 1.959964 + 0.841621  # zachytiteľný účinok = MDE_Z × SD (5 % hladina, 80 % sila)
CI_Z = 1.959964
IF_USABLE = 0.30            # polšírka intervalu IF, do ktorej je test použiteľný
IF_ROUGH = 0.50             # do ktorej je hrubý
MIN_SHARE = 0.02            # kampane s menším podielom na obrate sa nevypisujú
GOOGLE_SOURCES = ("google / cpc", "google / organic")
# metrika: (popis, čím sa delí podiel kampane v Ads: conv | value, len relácie z Google)
METRICS = {"tr": ("nákupy", "conv", False), "rev": ("obrat", "value", False),
           "gtr": ("nákupy z Google", "conv", True), "grev": ("obrat z Google", "value", True)}
GA4_FIELD = {"tr": "tr", "rev": "rev", "gtr": "tr", "grev": "rev"}
SELECT_METRIC = "tr"        # podľa šumu tejto metriky sa vyberá rozdelenie regiónov
# Orientačný IF podľa typu kampane z verejných zdrojov, len na odhad ceny testu.
REFERENCE_IF = {"brand": 0.3, "remarketing": 0.5, "pmax": 0.6, "shopping": 0.6, "search": 0.6}
KIND_LABEL = {"brand": "brand", "remarketing": "remarketing", "pmax": "PMax", "shopping": "Shopping",
              "search": "Search bez brandu", "upper": "Demand Gen / video / display", "other": "iné"}
KIND_ORDER = ["brand", "remarketing", "pmax", "shopping", "search", "upper", "other"]
SMART_BIDDING_KINDS = ("pmax", "shopping", "search", "group")   # switchback sa pri nich neodporúča
# Skupiny kampaní, ktoré sa dajú vypnúť naraz: väčší podiel, otázka „koľko prináša Shopping / celý Google Ads“.
GROUPS = (("Spolu Shopping + PMax", {"shopping", "pmax"}), ("Spolu celý Google Ads", None))
REMARKETING_WORDS = ("rmk", "remarketing", "retargeting", "remarket")
REGION_WORDS = {"region", "county", "kraj", "megye", "varmegye", "of"}
COUNTRY_CODES = {"Slovakia": "SK", "Czechia": "CZ", "Hungary": "HU", "Austria": "AT", "Germany": "DE",
                 "Poland": "PL"}


# ---------- čisté výpočty (testované v tests/test_incrementality.py) ----------

def classify(name: str, channel: str, brand: list[str]) -> str:
    """Typ kampane podľa názvu a kanála: brand, remarketing, pmax, shopping, search, upper, other."""
    words = fold(name).replace("_", " ").split()
    if channel in ("SEARCH", "PERFORMANCE_MAX", "SHOPPING") and is_brand_campaign(name, brand):
        return "brand"
    if any(w in words for w in REMARKETING_WORDS):
        return "remarketing"
    return {"PERFORMANCE_MAX": "pmax", "SHOPPING": "shopping", "SEARCH": "search", "DEMAND_GEN": "upper",
            "VIDEO": "upper", "DISPLAY": "upper"}.get(channel, "other")


def region_key(name: str) -> str:
    """Názov regiónu bez slov „Region“, „County“, „kraj“… na spárovanie GA4 s Google Ads."""
    return " ".join(t for t in fold(name).split() if t not in REGION_WORDS)


def in_blackout(start: date, end: date, blackout=BLACKOUT) -> bool:
    """Prekrýva sa interval [start, end] so sezónou v niektorom roku?"""
    (m1, d1), (m2, d2) = blackout
    return any(start <= date(y, m2, d2) and end >= date(y, m1, d1) for y in range(start.year, end.year + 1))


def prefix(values: list[float]) -> list[float]:
    out = [0.0]
    for v in values:
        out.append(out[-1] + v)
    return out


def geo_estimates(test: list[float], control: list[float], days: list[date], length: int, pre: int = PRE_DAYS,
                  step: int = STEP_DAYS) -> list[tuple[date, float]]:
    """A/A odhady geo testu: pre každé okno (koniec, log(T/K počas) − log(T/K pred)). Denné rady sú zarovnané
    s `days`; okná idú od konca histórie dozadu po `step` dňoch, okná cez sezónu sa vynechajú."""
    pt, pc = prefix(test), prefix(control)
    out = []
    end = len(days)                       # okno = days[end-length:end], pred ním days[end-length-pre:end-length]
    while end - length - pre >= 0:
        s = end - length
        if not in_blackout(days[s - pre], days[end - 1]):
            t_w, c_w = pt[end] - pt[s], pc[end] - pc[s]
            t_p, c_p = pt[s] - pt[s - pre], pc[s] - pc[s - pre]
            if min(t_w, c_w, t_p, c_p) > 0:
                out.append((days[end - 1], math.log(t_w / c_w) - math.log(t_p / c_p)))
        end -= step
    return out


def abba(weeks: int) -> list[bool]:
    """Vzor switchbacku: True = kampaň vypnutá. ABBA sa opakuje (4 týždne = zap, vyp, vyp, zap)."""
    return [i % 4 in (1, 2) for i in range(weeks)]


def switch_estimates(total: list[float], days: list[date], weeks: int,
                     washout: int = WASHOUT_DAYS) -> list[tuple[date, float]]:
    """A/A odhady switchbacku: okná začínajú v pondelok, log(priemer týždňov vyp ÷ priemer týždňov zap),
    bez prvých `washout` dní každého týždňa."""
    pattern = abba(weeks)
    pt = prefix(total)
    out = []
    for s in (i for i, d in enumerate(days) if d.weekday() == 0):
        e = s + 7 * weeks
        if e > len(days) or in_blackout(days[s], days[e - 1]):
            continue
        off, on = [], []
        for w, is_off in enumerate(pattern):
            week_start = s + 7 * w
            (off if is_off else on).append(pt[week_start + 7] - pt[week_start + washout])
        if min(sum(off), sum(on)) > 0:
            out.append((days[e - 1], math.log(statistics.mean(off) / statistics.mean(on))))
    return out


def noise(estimates: list[tuple[date, float]]) -> float | None:
    """Šum testu: odmocnina priemerného štvorca A/A odhadov (správny odhad je 0, preto okolo nuly)."""
    if len(estimates) < 2:
        return None
    return math.sqrt(sum(e * e for _, e in estimates) / len(estimates))


def candidate_subsets(shares: dict[str, float], lo: float, hi: float, limit: int = MAX_SUBSETS,
                      seed: int = 1) -> list[frozenset]:
    """Kombinácie regiónov s podielom obratu v pásme [lo, hi]. Pri mnohých regiónoch náhodná vzorka."""
    names = sorted(shares)
    if len(names) <= 14:
        return [frozenset(c) for r in range(1, len(names)) for c in itertools.combinations(names, r)
                if lo <= sum(shares[n] for n in c) <= hi]
    rng = random.Random(seed)
    seen, out = set(), []
    for _ in range(limit * 50):
        pick = frozenset(n for n in names if rng.random() < (lo + hi) / 2)
        if pick and pick not in seen and lo <= sum(shares[n] for n in pick) <= hi:
            seen.add(pick)
            out.append(pick)
            if len(out) >= limit:
                break
    return out


def group_series(series: dict[str, list[float]], members: frozenset) -> tuple[list[float], list[float]]:
    """Denné súčty testovej skupiny a kontroly (ostatné regióny zo `series`)."""
    n = len(next(iter(series.values())))
    t, c = [0.0] * n, [0.0] * n
    for name, vals in series.items():
        target = t if name in members else c
        for i, v in enumerate(vals):
            target[i] += v
    return t, c


def split_date(estimates: list[tuple[date, float]]) -> date | None:
    """Hranica medzi staršou (výber rozdelenia) a novšou polovicou okien (meranie šumu)."""
    if len(estimates) < 2:
        return None
    ends = sorted(d for d, _ in estimates)
    return ends[len(ends) // 2 - 1]


def precision(sd: float | None, share: float) -> dict | None:
    """Presnosť odhadu IF pri šume `sd` (log-odhadu) a podiele kampane `share` na výsledku."""
    if sd is None or share <= 0:
        return None
    half = CI_Z * sd / share
    return {"halfwidth": half, "detectable_if": MDE_Z * sd / share, "verdict": verdict(half)}


def verdict(halfwidth: float) -> str:
    if halfwidth <= IF_USABLE:
        return "použiteľný"
    if halfwidth <= IF_ROUGH:
        return "hrubý"
    return "nemá zmysel"


def best_precision(options: list[tuple[str, str, float | None]], shares: dict[str, float]) -> dict | None:
    """Najlepšia presnosť IF z možností (metrika, dĺžka, šum) pri podieloch kampane po metrikách."""
    best = None
    for metric, length, sd in options:
        p = precision(sd, shares.get(metric, 0.0))
        if p and (best is None or p["halfwidth"] < best["halfwidth"]):
            best = dict(p, metric=metric, length=length)
    return best


# ---------- čítanie dát ----------

def read_ga4(property_id: str, start: date, end: date, source_medium: str | None = None) -> list[dict]:
    rows = ga4_report(property_id, start.isoformat(), end.isoformat(), ["date", "country", "region"],
                      ["transactions", "purchaseRevenue"],
                      {"sessionSourceMedium": source_medium} if source_medium else None)
    return [{"date": date(int(d[:4]), int(d[4:6]), int(d[6:])), "country": c, "region": r,
             "tr": float(t), "rev": float(v)} for d, c, r, t, v in rows]


def read_campaigns(ga, customer_id: str, start: date, end: date, brand: list[str]) -> list[dict]:
    query = f"""
        SELECT campaign.id, campaign.name, campaign.advertising_channel_type, metrics.cost_micros,
               metrics.conversions, metrics.conversions_value
        FROM campaign
        WHERE segments.date BETWEEN '{start}' AND '{end}' AND metrics.cost_micros > 0"""
    out = []
    for r in ga.search(customer_id=customer_id, query=query):
        channel = r.campaign.advertising_channel_type.name
        out.append({"id": str(r.campaign.id), "name": r.campaign.name, "channel": channel,
                    "kind": classify(r.campaign.name, channel, brand),
                    "cost": r.metrics.cost_micros / 1e6, "conv": r.metrics.conversions,
                    "value": r.metrics.conversions_value})
    return out


def read_ga4_campaigns(property_id: str, start: date, end: date) -> dict[tuple[str, str], dict]:
    """Nákupy a obrat, ktoré GA4 pripísal reláciám kampaní Google Ads: (krajina, ID kampane) → {tr, rev}."""
    rows = ga4_report(property_id, start.isoformat(), end.isoformat(), ["country", "sessionGoogleAdsCampaignId"],
                      ["transactions", "purchaseRevenue"])
    return {(c, cid): {"tr": float(t), "rev": float(v)} for c, cid, t, v in rows if cid != "(not set)"}


def read_ads_regions(ga, customer_id: str, start: date, end: date, country_code: str) -> dict:
    """Regióny krajiny v Google Ads (ID na vylúčenie) a konverzie Ads podľa polohy používateľa."""
    query = f"""
        SELECT geo_target_constant.id, geo_target_constant.name, geo_target_constant.target_type
        FROM geo_target_constant
        WHERE geo_target_constant.country_code = '{country_code}'
          AND geo_target_constant.target_type IN ('Region', 'County')"""
    rows = list(ga.search(customer_id=customer_id, query=query))
    # SK a CZ majú kraje ako Region (okresy SK ako County), HU má župy ako County. Berie sa vyššia úroveň.
    level = "Region" if any(r.geo_target_constant.target_type == "Region" for r in rows) else "County"
    regions = {region_key(r.geo_target_constant.name): {"id": r.geo_target_constant.id,
                                                         "name": r.geo_target_constant.name, "conv": 0.0}
               for r in rows if r.geo_target_constant.target_type == level}
    query = f"""
        SELECT segments.geo_target_region, metrics.conversions
        FROM geographic_view
        WHERE segments.date BETWEEN '{start}' AND '{end}'
          AND geographic_view.location_type = 'LOCATION_OF_PRESENCE'"""
    by_geo = defaultdict(float)
    for r in ga.search(customer_id=customer_id, query=query):
        by_geo[r.segments.geo_target_region] += r.metrics.conversions
    ids = [g.rsplit("/", 1)[-1] for g in by_geo if g]
    if ids:
        query = ("SELECT geo_target_constant.id, geo_target_constant.canonical_name FROM geo_target_constant "
                 f"WHERE geo_target_constant.id IN ({', '.join(ids)})")
        canon = {f"geoTargetConstants/{r.geo_target_constant.id}": r.geo_target_constant.canonical_name
                 for r in ga.search(customer_id=customer_id, query=query)}
        # okres/mesto → kraj podľa kanonického názvu („Bratislava I,Bratislava Region,Slovakia“)
        for geo, conv in by_geo.items():
            for key in (region_key(p) for p in canon.get(geo, "").split(",")):
                if key in regions:
                    regions[key]["conv"] += conv
                    break
    return regions


# ---------- analýza ----------

def analyze(account: dict, country: str | None, lo: float, hi: float, history: int,
            share_from: date | None = None) -> dict:
    end = date.today() - timedelta(days=1)
    start = end - timedelta(days=history - 1)
    share_start = share_from or end - timedelta(days=SHARE_DAYS - 1)
    # GA4 pred Google Ads klientom: gcloud v podprocese po založení gRPC kanála zahlcuje výstup hláseniami o fork.
    rows = {"all": read_ga4(account["ga4_property"], start, end)}
    rows["google"] = [r for sm in GOOGLE_SOURCES for r in read_ga4(account["ga4_property"], start, end, sm)]
    ga4_campaigns = read_ga4_campaigns(account["ga4_property"], share_start, end)

    by_country = defaultdict(float)
    for r in rows["all"]:
        if r["date"] >= share_start:
            by_country[r["country"]] += r["rev"]
    country = country or max(by_country, key=by_country.get)
    first = min((r["date"] for r in rows["all"] if r["country"] == country and r["tr"] > 0), default=end)
    days = [first + timedelta(days=i) for i in range((end - first).days + 1)]
    index = {d: i for i, d in enumerate(days)}

    regional = {m: defaultdict(lambda: [0.0] * len(days)) for m in METRICS}
    total = {m: [0.0] * len(days) for m in METRICS}
    denominators = {m: 0.0 for m in METRICS}
    for m, (_, _, google) in METRICS.items():
        field = GA4_FIELD[m]
        for r in rows["google" if google else "all"]:
            i = index.get(r["date"])
            if r["country"] != country or i is None:
                continue
            total[m][i] += r[field]
            regional[m][r["region"]][i] += r[field]
            if r["date"] >= share_start:
                denominators[m] += r[field]

    rev_by_region = {k: sum(v) for k, v in regional["rev"].items()}
    all_rev = sum(rev_by_region.values()) or 1.0
    units = {k: v for k, v in rev_by_region.items() if k != "(not set)" and v / all_rev >= MIN_UNIT_SHARE}
    norm = sum(units.values()) or 1.0
    units = {k: v / norm for k, v in units.items()}
    unit_series = {m: {k: regional[m][k] for k in units} for m in METRICS}

    # Google Ads
    ga = build_client(account["login_customer_id"]).get_service("GoogleAdsService")
    campaigns = read_campaigns(ga, account["customer_id"], share_start, end, account.get("brand", []))
    for c in campaigns:
        attributed = ga4_campaigns.get((country, c["id"]), {})
        c["ga4_tr"], c["ga4_rev"] = attributed.get("tr", 0.0), attributed.get("rev", 0.0)
    code = COUNTRY_CODES.get(country)
    ads_regions = read_ads_regions(ga, account["customer_id"], share_start, end, code) if code else {}

    # Geo: výber rozdelenia na staršej polovici okien, šum na novšej
    subsets = candidate_subsets(units, lo, hi)
    geo = {"subsets": len(subsets), "lengths": {}}
    if subsets:
        scored, cut = [], None
        for members in subsets:
            est = geo_estimates(*group_series(unit_series[SELECT_METRIC], members), days, GEO_LENGTHS[0])
            cut = cut or split_date(est)
            scored.append((noise([e for e in est if cut and e[0] <= cut]) or float("inf"), members))
        scored.sort(key=lambda x: x[0])
        best = scored[0][1]
        geo.update(best=sorted(best), test_share=sum(units[n] for n in best), cut=cut)
        sample = [m for _, m in scored[:: max(1, len(scored) // 200)]]
        for length in GEO_LENGTHS:
            row = {}
            for m in METRICS:
                newer = [e for e in geo_estimates(*group_series(unit_series[m], best), days, length)
                         if cut and e[0] > cut]
                row[m] = {"sd": noise(newer), "n": len(newer)}
            typical = [noise([e for e in geo_estimates(*group_series(unit_series[SELECT_METRIC], s), days, length)
                              if cut and e[0] > cut]) for s in sample]
            typical = [t for t in typical if t is not None]
            row["typical"] = statistics.median(typical) if typical else None
            geo["lengths"][length] = row

    switch = {}
    for weeks in SWITCH_WEEKS:
        switch[weeks] = {}
        for m in METRICS:
            est = switch_estimates(total[m], days, weeks)
            switch[weeks][m] = {"sd": noise(est), "n": len(est)}

    return {"account": account, "country": country, "days": (days[0], days[-1]) if days else None,
            "share_window": (share_start, end), "denominators": denominators, "rev_by_region": rev_by_region,
            "ads_regions": ads_regions, "campaigns": campaigns, "geo": geo, "switch": switch,
            "test_share_band": (lo, hi)}


def campaign_shares(c: dict, denominators: dict, source: str = "ga4") -> dict[str, float]:
    """Podiel kampane na výsledku po metrikách. `ga4`: nákupy a obrat, ktoré GA4 pripísal reláciám kampane (rovnaký
    základ ako výsledok testu); `ads`: konverzie a hodnota konverzií z Google Ads."""
    def numerator(m: str) -> float:
        if source == "ads":
            return c[METRICS[m][1]]
        return c.get("ga4_" + GA4_FIELD[m], 0.0)
    return {m: (numerator(m) / denominators[m] if denominators[m] else 0.0) for m in METRICS}


def design_options(res: dict, design: str) -> list[tuple[str, str, float | None]]:
    """(metrika, dĺžka, šum) dizajnu z dĺžok s dosť oknami."""
    out = []
    if design == "geo":
        for length, row in res["geo"]["lengths"].items():
            out += [(m, f"{length} dní", row[m]["sd"]) for m in METRICS if row[m]["n"] >= MIN_WINDOWS]
    else:
        for weeks, row in res["switch"].items():
            out += [(m, f"{weeks} týždňov", row[m]["sd"]) for m in METRICS if row[m]["n"] >= MIN_WINDOWS]
    return out


# ---------- report ----------

def pct(x: float | None, decimals: int = 0) -> str:
    return "—" if x is None else sk_num(x * 100, decimals) + " %"


def campaigns_text(n: int) -> str:
    return f"{n} kampaň" if n == 1 else f"{n} kampane" if 2 <= n <= 4 else f"{n} kampaní"


def pm(x: float | None) -> str:
    return "—" if x is None else "±" + sk_num(x, 2)


def mde(row: dict) -> str:
    return pct(MDE_Z * row["sd"] if row["sd"] is not None else None)


def precision_text(p: dict | None) -> str:
    if not p:
        return "—"
    bound = ", orientačne" if METRICS[p["metric"]][2] else ""
    return f"{pm(p['halfwidth'])} {p['verdict']} ({METRICS[p['metric']][0]}, {p['length']}{bound})"


def render(res: dict) -> str:
    acc = res["account"]
    s0, s1 = res["share_window"]
    share_days = (s1 - s0).days + 1
    den = res["denominators"]
    out = [f"# Inkrementalita – plán testu: {acc['name']} ({date.today().isoformat()})", "",
           "> **Vo vývoji (fáza 1).** Výstup je podklad na diskusiu, nie odporúčanie pre klienta. Metodika a otvorené",
           "> otázky: `operations/playbooks/incrementality-skill.md`.", ""]
    if not res["days"]:
        return "\n".join(out + ["GA4 nemá nákupy v zvolenej krajine."])
    d0, d1 = res["days"]
    ads_value = sum(c["value"] for c in res["campaigns"])
    ads_conv = sum(c["conv"] for c in res["campaigns"])
    out += [f"- Krajina v GA4: **{res['country']}**, história A/A {d0.isoformat()} – {d1.isoformat()}"
            f" (okná cez 15. 11. – 31. 12. vynechané).",
            f"- GA4 za {share_days} dní ({s0.isoformat()} – {s1.isoformat()}): obrat {sk_num(den['rev'])}, "
            f"nákupov {sk_num(den['tr'])}; z toho z Google (platené + organika) {pct(den['gtr'] / den['tr'] if den['tr'] else None)} nákupov.",
            f"- Google Ads za to isté obdobie: hodnota konverzií {sk_num(ads_value)} = "
            f"{pct(ads_value / den['rev'] if den['rev'] else None)} obratu GA4, konverzií {sk_num(ads_conv)} = "
            f"{pct(ads_conv / den['tr'] if den['tr'] else None)} nákupov GA4. Nad 100 % = Ads počíta s DPH, "
            f"viac akcií alebo duplicitne a podiely kampaní nižšie sú nadhodnotené."]
    if den["gtr"] and ads_conv > den["gtr"]:
        out.append(f"- **Pozor:** Ads hlási viac konverzií ({sk_num(ads_conv)}) než GA4 nákupov z Google "
                   f"({sk_num(den['gtr'])}). Časť je bežná (Ads pripisuje aj nákupy, ktoré GA4 dáva priamej "
                   f"návšteve), ale podiely pri metrikách „z Google“ môžu byť nadhodnotené. Skontroluj primárne "
                   f"konverzné akcie a zmeny merania v logu klienta.")
    out.append("")

    # Regióny
    out += ["## Regióny: GA4 (IP adresa) oproti Google Ads (poloha používateľa)", "",
            "| Región | Podiel obratu GA4 | Podiel konverzií Ads | ID v Google Ads |", "|---|---:|---:|---|"]
    all_rev = sum(res["rev_by_region"].values()) or 1.0
    ads_region_conv = sum(r["conv"] for r in res["ads_regions"].values())
    for name, rev in sorted(res["rev_by_region"].items(), key=lambda x: -x[1]):
        if rev / all_rev < 0.005:
            continue
        ads = res["ads_regions"].get(region_key(name))
        ads_share = pct(ads["conv"] / ads_region_conv, 1) if ads and ads_region_conv else "—"
        out.append(f"| {cell(name)} | {pct(rev / all_rev, 1)} | {ads_share} | {ads['id'] if ads else '—'} |")
    out += ["", "Rozdiel medzi stĺpcami ukazuje, nakoľko sa GA4 (IP) a Google Ads (poloha) zhodujú. Kde GA4 "
            "výrazne nadhodnocuje hlavné mesto, časť testovej skupiny sa meria v kontrole a IF vyjde nižší.", ""]

    # Šum dizajnov
    geo = res["geo"]
    lo, hi = res["test_share_band"]
    labels = " | ".join(METRICS[m][0] for m in METRICS)
    seps = "|".join("---:" for _ in METRICS)
    out += ["## Šum testu na histórii (A/A): zachytiteľný pokles", "",
            "O koľko musí výsledok v teste klesnúť, aby ho test s 80 % pravdepodobnosťou odlíšil od bežného "
            "kolísania.", ""]
    if geo.get("best"):
        out += [f"**Geo:** kampaň vypnutá v regiónoch {', '.join(geo['best'])} "
                f"({pct(geo['test_share'])} obratu; vybrané z {geo['subsets']} kombinácií v pásme "
                f"{pct(lo)}–{pct(hi)} na histórii do {geo['cut'].isoformat()}, šum meraný po nej).", "",
                f"| Dĺžka | {labels} | Typické náhodné rozdelenie (nákupy) | Okien |", f"|---|{seps}|---:|---:|"]
        for length, row in geo["lengths"].items():
            cells = " | ".join(mde(row[m]) for m in METRICS)
            typical = pct(MDE_Z * row["typical"] if row["typical"] is not None else None)
            out.append(f"| {length} dní | {cells} | {typical} | {row[SELECT_METRIC]['n']} |")
    else:
        out.append(f"**Geo:** žiadna kombinácia regiónov nemá podiel obratu v pásme {pct(lo)}–{pct(hi)}.")
    out += ["", "**Switchback (celá krajina, týždne zap / vyp / vyp / zap):**", "",
            f"| Dĺžka | {labels} | Okien |", f"|---|{seps}|---:|"]
    for weeks, row in res["switch"].items():
        cells = " | ".join(mde(row[m]) for m in METRICS)
        out.append(f"| {weeks} týždňov | {cells} | {row[SELECT_METRIC]['n']} |")
    out.append("")

    # Kampane
    out += ["## Presnosť odhadu IF po kampaniach", "",
            f"Podiel = nákupy (obrat), ktoré GA4 pripísal reláciám kampane, ÷ nákupy (obrat) v GA4 za {share_days} "
            f"dní; je na rovnakom základe ako výsledok testu. Presnosť = polšírka 95 % intervalu IF voči GA4 "
            f"(o koľko klesnú nákupy ÷ koľko ich GA4 kampani pripisoval) pri najlepšej metrike a dĺžke dizajnu. "
            f"Verdikt: do {pm(IF_USABLE)} použiteľný, do {pm(IF_ROUGH)} hrubý, inak test nemá zmysel. "
            f"„Orientačne“ = metrika len z Google, skreslená oboma smermi (obmedzenia nižšie). Stĺpec Ads / GA4 "
            f"ukazuje, koľkokrát viac nákupov kampani pripisuje Google Ads než GA4.", "",
            "| Kampaň | Typ | Náklady | Nákupy Ads / GA4 | Podiel GA4 (nákupy / obrat) | Geo | Switchback |",
            "|---|---|---:|---:|---:|---|---|"]
    geo_opts, sw_opts = design_options(res, "geo"), design_options(res, "switch")
    campaigns = sorted(res["campaigns"], key=lambda c: (KIND_ORDER.index(c["kind"]), -c["value"]))
    shown, hidden = [], 0
    for c in campaigns:
        shares = campaign_shares(c, den)
        if max(shares["tr"], shares["rev"]) < MIN_SHARE:
            hidden += 1
            continue
        g, s = best_precision(geo_opts, shares), best_precision(sw_opts, shares)
        sw_text = precision_text(s)
        if c["kind"] in SMART_BIDDING_KINDS and s:
            sw_text += "; Smart Bidding, neodporúča sa"
        ratio = f" (×{sk_num(c['conv'] / c['ga4_tr'], 1)})" if c["ga4_tr"] else ""
        out.append(f"| {cell(c['name'])} | {KIND_LABEL[c['kind']]} | {sk_num(c['cost'])} | "
                   f"{sk_num(c['conv'])} / {sk_num(c['ga4_tr'])}{ratio} | "
                   f"{pct(shares['tr'], 1)} / {pct(shares['rev'], 1)} | {precision_text(g)} | {sw_text} |")
        shown.append((c, g, s))
    for label, kinds in GROUPS:
        members = [c for c in res["campaigns"] if kinds is None or c["kind"] in kinds]
        if len(members) < 2:
            continue
        group = {k: sum(c[k] for c in members) for k in ("cost", "conv", "value", "ga4_tr", "ga4_rev")}
        group.update(name=f"{label} ({campaigns_text(len(members))})", kind="group")
        shares = campaign_shares(group, den)
        g, s = best_precision(geo_opts, shares), best_precision(sw_opts, shares)
        ratio = f" (×{sk_num(group['conv'] / group['ga4_tr'], 1)})" if group["ga4_tr"] else ""
        out.append(f"| **{cell(group['name'])}** | skupina | {sk_num(group['cost'])} | "
                   f"{sk_num(group['conv'])} / {sk_num(group['ga4_tr'])}{ratio} | "
                   f"{pct(shares['tr'], 1)} / {pct(shares['rev'], 1)} | {precision_text(g)} | "
                   f"{precision_text(s) + '; Smart Bidding, neodporúča sa' if s else '—'} |")
        shown.append((group, g, s))
    if hidden:
        out.append(f"\nVynechané: {campaigns_text(hidden)} s podielom pod {pct(MIN_SHARE)} (test by ich "
                   f"nezachytil), v skupinách sú započítané.")
    out.append("")

    # Cena testu
    out += ["## Cena testu (orientačne)", "",
            "Len dizajny, ktoré majú šancu (verdikt iný než „nemá zmysel“), pri najlepšej dĺžke z tabuľky vyššie: "
            "ušetrené náklady a obrat, o ktorý by klient počas testu prišiel, pri IF 1 (najhorší prípad) a pri "
            "orientačnom IF typu kampane zo zdrojov (brand 0,3, remarketing 0,5, ostatné 0,6).", "",
            "| Kampaň | Dizajn | Ušetrené náklady | Strata obratu pri IF 1 (podľa Ads) | … pri orientačnom IF |",
            "|---|---|---:|---:|---:|"]
    table_start = len(out)
    for c, g, s in shown:
        ref = REFERENCE_IF.get(c["kind"])
        plans = []
        if g and g["verdict"] != "nemá zmysel":
            n = int(g["length"].split()[0])
            plans.append((f"geo {g['length']}", n * geo["test_share"]))
        if s and s["verdict"] != "nemá zmysel" and c["kind"] not in SMART_BIDDING_KINDS:
            plans.append((f"switchback {s['length']}", 7 * int(s["length"].split()[0]) / 2))
        for label, off_days in plans:
            cost = c["cost"] / share_days * off_days
            loss = c["value"] / share_days * off_days
            out.append(f"| {cell(c['name'])} | {label} | {sk_num(cost)} | {sk_num(loss)} | "
                       f"{sk_num(loss * ref) if ref is not None else '—'} |")
    if len(out) == table_start:
        out[table_start - 2:] = ["Žiadna kampaň nemá dizajn, ktorý by pri dnešnom objeme dával zmysel."]
    out += ["", "## Obmedzenia fázy 1", "",
            "- A/A platí pri histórii bez veľkých zmien. Akcie, výpadky skladu alebo zmena merania počas testu šum "
            "zväčšia.",
            "- Podiel kampane predpokladá, že Ads a GA4 počítajú rovnako (DPH, zľavy, storná, primárne akcie).",
            "- Geo dizajn meria regióny podľa IP v GA4 (tabuľka regiónov). Presnejšie: objednávky podľa PSČ "
            "z e-shopu.",
            "- Metriky „z Google“ sú orientačné: kto pri vypnutej reklame príde priamo, v nich chýba (IF vyššie), "
            "a nákupy spôsobené reklamou, ktoré GA4 pripísal priamej návšteve, tiež (IF nižšie).",
            "- Switchback: konverzie z kliknutí v predošlom týždni čiastočne odfiltruje vynechaný prvý deň týždňa.", ""]
    return "\n".join(out)


# =====================================================================================================================
# Fáza 2: odhad bez testu (estimate)
# =====================================================================================================================

CONFIG_PATH = ROOT / "operations" / "incrementality-config.json"
# Náhradné scenáre IF podľa typu kampane, ak konfigurácia chýba (znenie a zdroj v operations/incrementality-config.json).
IF_RANGE = {"brand": (0.25, 0.50), "remarketing": (0.33, 0.67), "pmax": (0.50, 0.77), "shopping": (0.60, 0.90),
            "search": (0.60, 0.90)}
EPISODE_BASE_DAYS = 28      # z koľkých dní pred epizódou sa berie bežný počet kliknutí kampane (medián)
EPISODE_OFF_RATIO = 0.25    # epizóda = kliknutia pod 25 % bežného počtu
EPISODE_MIN_CLICKS = 5      # kampaň s menej kliknutiami denne sa nesleduje
EPISODE_MIN_DAYS = 2        # najkratšia epizóda
EPISODE_MAX_DAYS = 28       # dlhšie prerušenie sa nehodnotí (iné okolnosti, sezóna, zmena sortimentu)
EPISODE_RESUME = 0.5        # po epizóde sa kampaň vráti aspoň na polovicu bežného počtu (inak je to koniec)
BASELINE_DAYS = 28          # okolie epizódy na porovnanie: 28 dní pred a 28 dní po
MAX_EVENTS = 12             # najviac toľko epizód v reporte (najnovšie)
MIN_EXPECTED_LOSS = 0.05    # pod týmto očakávaným poklesom pri IF 1 sa IF nepočíta (efekt menší než šum)
EPISODE_STATUSES = ("neoverená", "použiteľná", "vylúčená")
GSC_TOKEN = Path.home() / "Library" / "Application Support" / "mcp-gsc" / "token.json"
GSC_COUNTRY = {"Slovakia": "svk", "Czechia": "cze", "Hungary": "hun"}
GSC_LAG_DAYS = 2            # Search Console má dáta s oneskorením; novšie dni sú „bez dát“, nie nula
KW_CONFIG = ROOT / "operations" / "keyword-monitor-config.json"


# ---------- čisté výpočty fázy 2 (testované v tests/test_incrementality.py) ----------

def find_episodes(clicks: list[float], base_days: int = EPISODE_BASE_DAYS, off_ratio: float = EPISODE_OFF_RATIO,
                  min_clicks: float = EPISODE_MIN_CLICKS, min_days: int = EPISODE_MIN_DAYS,
                  max_days: int = EPISODE_MAX_DAYS, resume: float = EPISODE_RESUME) -> list[tuple[int, int, float]]:
    """Úseky, keď kampaň klesla pod `off_ratio` bežného počtu kliknutí (medián `base_days` dní pred tým) na
    `min_days`–`max_days` dní a potom sa vrátila aspoň na `resume` bežného počtu. Vracia (prvý deň, posledný deň,
    bežný počet kliknutí) ako indexy do `clicks`. Pokles bez návratu je koniec kampane, nie epizóda. Pokles kliknutí
    môže byť aj poklesom dopytu, nie zásahom do reklamy; príčinu treba overiť v logu a archíve zmien."""
    out, i = [], base_days
    while i < len(clicks):
        base = statistics.median(clicks[i - base_days:i])
        if base >= min_clicks and clicks[i] < off_ratio * base:
            j = i
            while j < len(clicks) and clicks[j] < off_ratio * base:
                j += 1
            after = clicks[j:j + base_days]
            if (min_days <= j - i <= max_days and len(after) >= 7
                    and statistics.median(after) >= resume * base):
                out.append((i, j - 1, base))
            i = j
        else:
            i += 1
    return out


def merge_episodes(episodes: dict[str, list[tuple[int, int, float]]]) -> list[dict]:
    """Epizódy rôznych kampaní (kľúč = ID kampane), ktoré sa prekrývajú, sú jedna udalosť (napr. výpadok účtu)."""
    flat = sorted((s, e, cid, base) for cid, eps in episodes.items() for s, e, base in eps)
    events: list[dict] = []
    for s, e, cid, base in flat:
        if events and s <= events[-1]["end"]:
            ev = events[-1]
            ev["end"] = max(ev["end"], e)
            ev["campaigns"][cid] = base
        else:
            events.append({"start": s, "end": e, "campaigns": {cid: base}})
    return events


def weekday_factors(values: list[float | None], days: list[date], skip: set[int] | None = None) -> dict[int, float]:
    """Násobok dňa v týždni (priemer dňa ÷ celkový priemer), na očistenie krátkych okien od skladby dní. Dni bez dát
    (None) a dni v `skip` (epizódy, sezóna) sa do odhadu nerátajú."""
    skip = skip or set()
    usable = [(v, d) for i, (v, d) in enumerate(zip(values, days)) if v is not None and i not in skip]
    if not usable or statistics.mean(v for v, _ in usable) <= 0:
        return {}
    overall = statistics.mean(v for v, _ in usable)
    by_day = defaultdict(list)
    for v, d in usable:
        by_day[d.weekday()].append(v)
    return {k: (statistics.mean(v) / overall if statistics.mean(v) > 0 else 1.0) for k, v in by_day.items()}


def adjust(values: list[float | None], days: list[date], factors: dict[int, float]) -> list[float | None]:
    return [None if v is None else v / factors.get(d.weekday(), 1.0) for v, d in zip(values, days)]


def window_means(adjusted: list[float | None], s: int, e: int, base: int = BASELINE_DAYS,
                 blocked: set[int] | None = None) -> tuple[float, float] | None:
    """Priemer počas okna [s, e] a priemer okolia (`base` dní pred a `base` dní po, bez dní iných epizód v `blocked`
    a bez dní bez dát). None, ak okolie nie je celé, z neho ostane menej než polovica, alebo okno nemá dáta."""
    if s - base < 0 or e + base >= len(adjusted):
        return None
    blocked = blocked or set()
    inside = adjusted[s:e + 1]
    if any(v is None for v in inside):
        return None
    around = [adjusted[i] for i in list(range(s - base, s)) + list(range(e + 1, e + 1 + base))
              if i not in blocked and adjusted[i] is not None]
    if len(around) < base:
        return None
    return statistics.mean(inside), statistics.mean(around)


def log_ratio(inside: float, around: float, length: int) -> float | None:
    """log(počas ÷ okolie) s opravou o pol udalosti za okno, aby epizóda s nulou nevypadla (log 0). Rovnaký vzorec
    platí pre epizódy aj placebo, oprava preto porovnanie neskresľuje."""
    c = 0.5 / length
    if around + c <= 0:
        return None
    return math.log((inside + c) / (around + c))


def placebo_effects(adjusted: list[float | None], length: int, blocked: set[int], relative: bool = True,
                    base: int = BASELINE_DAYS, excluded: set[int] | None = None) -> list[float]:
    """Ten istý odhad pre všetky okná rovnakej dĺžky, ktoré sa nekryjú s epizódami (`blocked`) a ktorých okno ani
    okolie nezasahuje do `excluded` (sezóna): rozdelenie odhadu, keď sa nič nestalo. `relative`: log-pomer, inak
    rozdiel denných priemerov."""
    excluded = excluded or set()
    out = []
    for s in range(base, len(adjusted) - base - length + 1):
        e = s + length - 1
        if any(d in blocked for d in range(s, e + 1)) or any(d in excluded for d in range(s - base, e + base + 1)):
            continue
        m = window_means(adjusted, s, e, base, blocked)
        if not m:
            continue
        value = log_ratio(m[0], m[1], length) if relative else m[0] - m[1]
        if value is not None:
            out.append(value)
    return out


def interval(effect: float, placebos: list[float]) -> tuple[float, float, float] | None:
    """Odhad očistený o priemer placeba a pásmo empirického kolísania (2,5 a 97,5 % kvantil placeba). Je to 95 %
    interval len vtedy, keď sa okná bez epizód správajú ako epizóda bez efektu; na reálnych dátach neoverené."""
    if len(placebos) < 20:
        return None
    center = statistics.mean(placebos)
    ordered = sorted(p - center for p in placebos)
    lo_q, hi_q = ordered[int(0.025 * len(ordered))], ordered[int(0.975 * len(ordered)) - 1]
    est = effect - center
    return est, est - hi_q, est - lo_q


def implied_if(log_change: float, expected_loss: float) -> float | None:
    """IF z relatívnej zmeny výsledku: pokles (1 − e^zmena) ÷ očakávaný pokles pri IF 1 (podiel kampaní × výpadok)."""
    if expected_loss <= 0:
        return None
    return (1 - math.exp(log_change)) / expected_loss


def pool(estimates: list[tuple[float, float, float]]) -> tuple[float, float, float] | None:
    """Spojenie viacerých odhadov (bod, dolná, horná hranica) váhou podľa presnosti (1 ÷ rozptyl). Predpokladá
    nezávislé odhady; epizódy s prekrývajúcim sa okolím ho porušujú a interval je potom užší, než by mal byť."""
    parts = [(est, ((hi - lo) / (2 * CI_Z)) ** 2) for est, lo, hi in estimates if hi > lo]
    if len(parts) < 2:
        return None
    weight = sum(1 / v for _, v in parts)
    est = sum(e / v for e, v in parts) / weight
    se = math.sqrt(1 / weight)
    return est, est - CI_Z * se, est + CI_Z * se


def episode_note(res: dict) -> str:
    """Automatický výklad epizódy (nie stav: stav určuje človek po overení v logu, konfigurácia `episodes`)."""
    if res.get("season"):
        return "sezóna, do súhrnu nejde"
    if not res.get("change"):
        return "málo dát vo výsledku"
    if res.get("loss_ga4", 0.0) < MIN_EXPECTED_LOSS:
        return "podiel kampaní malý, efekt by zanikol v šume"
    estimates = [res[k] for k in ("if_ga4", "if_ads") if res.get(k)]
    if not estimates:
        return "—"
    if all(lo > 1 for _, lo, _ in estimates):
        return ("pokles väčší, než kampaniam pripisuje atribúcia: súbežná príčina (web, sklad, sviatok), alebo "
                "kampane prinášajú viac, než im atribúcia pripisuje")
    if all(hi < 0 for _, _, hi in estimates):
        return "výsledok počas výpadku vzrástol: súbežná príčina?"
    if all(hi - lo > 2 for _, lo, hi in estimates):
        return "pásmo príliš široké"
    if all(est > 1.2 for est, _, _ in estimates):
        return "pokles väčší, než sa čakalo: súbežná príčina, alebo podhodnotená atribúcia"
    return "bez zjavného rozporu"


def pool_by_campaigns(events: list[dict], statuses: dict[str, dict], key: str = "if_ga4"
                      ) -> list[tuple[list[str], tuple[float, float, float], int]]:
    """Spojené odhady epizód tých istých kampaní (podľa ID), len tých, ktoré človek po overení v logu označil
    v konfigurácii ako „použiteľná“. Rôzne kampane sa nespájajú. Vracia (názvy, odhad, počet epizód)."""
    groups: dict[frozenset, list] = defaultdict(list)
    names: dict[frozenset, list[str]] = {}
    for ev in events:
        status = statuses.get(ev["start"].isoformat(), {}).get("status")
        if ev.get(key) and status == "použiteľná" and not ev.get("season"):
            k = frozenset(ev["ids"])
            groups[k].append(ev[key])
            names[k] = sorted(ev["campaigns"])
    out = []
    for k, ests in groups.items():
        pooled = pool(ests)
        if pooled:
            out.append((names[k], pooled, len(ests)))
    return out


def required_if(efficiency: float | None, breakeven: float | None, lead: bool = False) -> float | None:
    """IF potrebný na pokrytie nákladov na reklamu. E-shop: bod zvratu ÷ ROAS v Ads (aká časť vykázaných tržieb musí
    byť naozaj vďaka kampani). Lead gen: CPA v Ads ÷ cieľová CPA. Nepotrebuje predpoklad o IF."""
    if not efficiency or not breakeven:
        return None
    return efficiency / breakeven if lead else breakeven / efficiency


def scenario_verdict(req: float | None, rng: tuple[float, float] | None) -> str:
    """Potrebný IF oproti scenáru typu kampane. „Pod bodom zvratu aj pri IF 1“ platí bez ohľadu na scenár."""
    if req is None:
        return "—"
    if req > 1:
        return "pod bodom zvratu aj pri IF 1"
    if rng is None:
        return "—"
    if req <= rng[0]:
        return "nad bodom zvratu v celom scenári"
    if req > rng[1]:
        return "pod bodom zvratu v celom scenári"
    return "rozhoduje IF (scenár ho nevylúči)"


def group_scenario(members: list[dict], ranges: dict[str, tuple[float, float]], weight_key: str) -> dict:
    """Scenár skupiny kampaní: priemer pásiem vážený jednou metrikou (`weight_key`: hodnota pri e-shope, konverzie pri
    lead gene) len z kampaní, ktoré pásmo majú, a pokrytie = ich podiel na váhe skupiny."""
    total = sum(c[weight_key] for c in members if c[weight_key] > 0)
    covered = [(c[weight_key], ranges[c["kind"]]) for c in members if c["kind"] in ranges and c[weight_key] > 0]
    w = sum(x for x, _ in covered)
    if not w or not total:
        return {"range": None, "coverage": 0.0}
    return {"range": (sum(x * r[0] for x, r in covered) / w, sum(x * r[1] for x, r in covered) / w),
            "coverage": w / total}


# ---------- konfigurácia a čítanie dát fázy 2 ----------

def load_config() -> dict:
    import json
    if not CONFIG_PATH.exists():
        return {}
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def if_ranges(config: dict) -> dict[str, tuple[float, float]]:
    ranges = dict(IF_RANGE)
    for kind, spec in config.get("if_ranges", {}).items():
        ranges[kind] = tuple(spec["range"])
    return ranges


def outcome_spec(account: dict, client_cfg: dict) -> dict:
    """Čo je výsledok v GA4 a čo mu zodpovedá v Ads. Bez explicitnej definície pri lead gene sa IF voči Ads nepočíta
    (Ads a GA4 môžu počítať rôzne akcie aj pri podiele pod 100 %)."""
    outcome = client_cfg.get("outcome", {})
    lead = account.get("metric") == "conv"
    spec = {"lead": lead, "ga4_events": outcome.get("ga4_events"), "ads_actions": outcome.get("ads_actions"),
            "defined": True}
    if not lead:
        spec.update(metrics=["transactions", "purchaseRevenue"], label="nákupy GA4",
                    ads="actions" if spec["ads_actions"] else "purchase")
    elif spec["ga4_events"]:
        spec.update(metrics=["keyEvents"], label="kľúčové udalosti GA4 (" + ", ".join(spec["ga4_events"]) + ")",
                    ads="actions" if spec["ads_actions"] else None)
    else:
        spec.update(metrics=["keyEvents"], label="všetky kľúčové udalosti GA4", ads=None, defined=False)
    return spec


def read_ga4_outcome(property_id: str, start: date, end: date, spec: dict, by_campaign: bool = False,
                     meta: dict | None = None) -> list[tuple]:
    """Denný výsledok v GA4: (deň, krajina, ID kampane alebo None, výsledok, obrat)."""
    dims = ["date", "country"] + (["sessionGoogleAdsCampaignId"] if by_campaign else [])
    filters = [{"eventName": ev} for ev in spec["ga4_events"]] if spec.get("ga4_events") else [None]
    out = []
    for flt in filters:
        for r in ga4_report(property_id, start.isoformat(), end.isoformat(), dims, spec["metrics"], flt, meta):
            d = date(int(r[0][:4]), int(r[0][4:6]), int(r[0][6:]))
            vals = [float(x) for x in r[len(dims):]]
            out.append((d, r[1], r[2] if by_campaign else None, vals[0], vals[1] if len(vals) > 1 else 0.0))
    return out


def read_ads_daily(ga, customer_id: str, start: date, end: date, brand: list[str], kinds: dict[str, str]
                   ) -> dict[str, dict]:
    query = f"""
        SELECT campaign.id, campaign.name, campaign.advertising_channel_type, segments.date, metrics.clicks,
               metrics.cost_micros, metrics.conversions, metrics.conversions_value
        FROM campaign
        WHERE segments.date BETWEEN '{start}' AND '{end}' AND campaign.experiment_type = 'BASE'"""
    out: dict[str, dict] = {}
    for r in ga.search(customer_id=customer_id, query=query):
        cid = str(r.campaign.id)
        channel = r.campaign.advertising_channel_type.name
        c = out.setdefault(cid, {"id": cid, "name": r.campaign.name, "channel": channel,
                                 "kind": kinds.get(cid) or classify(r.campaign.name, channel, brand),
                                 "kind_confirmed": cid in kinds, "daily": {}, "outcome": {}})
        c["daily"][date.fromisoformat(r.segments.date)] = (r.metrics.clicks, r.metrics.cost_micros / 1e6,
                                                           r.metrics.conversions, r.metrics.conversions_value)
    return out


def read_ads_outcome(ga, customer_id: str, start: date, end: date, spec: dict, ads: dict[str, dict]) -> None:
    """Denné konverzie v Ads zodpovedajúce výsledku v GA4 (kategória PURCHASE, alebo menované akcie) do
    ads[cid]["outcome"]. Pri nedefinovanom výsledku nič."""
    if not spec.get("ads"):
        return
    field = "segments.conversion_action_category" if spec["ads"] == "purchase" else "segments.conversion_action_name"
    wanted = {"PURCHASE"} if spec["ads"] == "purchase" else set(spec["ads_actions"])
    query = f"""
        SELECT campaign.id, segments.date, {field}, metrics.conversions
        FROM campaign
        WHERE segments.date BETWEEN '{start}' AND '{end}' AND campaign.experiment_type = 'BASE'"""
    for r in ga.search(customer_id=customer_id, query=query):
        value = (r.segments.conversion_action_category.name if spec["ads"] == "purchase"
                 else r.segments.conversion_action_name)
        c = ads.get(str(r.campaign.id))
        if c is not None and value in wanted:
            d = date.fromisoformat(r.segments.date)
            c["outcome"][d] = c["outcome"].get(d, 0.0) + r.metrics.conversions


def read_ads_currency(ga, customer_id: str) -> str | None:
    for r in ga.search(customer_id=customer_id, query="SELECT customer.currency_code FROM customer"):
        return r.customer.currency_code
    return None


def read_gsc_brand(client: str, brand: list[str], country: str, start: date, end: date) -> dict:
    """Denné organické kliknutia a zobrazenia na brandové dopyty zo Search Console (token MCP servera gsc, len
    čítanie). Nikdy nezastaví odhad: pri chybe vráti {"error": dôvod}."""
    if not GSC_TOKEN.exists():
        return {"error": "chýba token MCP servera gsc"}
    if not brand:
        return {"error": "klient nemá v konfigurácii brandové výrazy"}
    if country not in GSC_COUNTRY:
        return {"error": f"krajina {country} nie je v zozname krajín pre Search Console"}
    import json
    import urllib.parse
    import urllib.request
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        site = json.loads(KW_CONFIG.read_text(encoding="utf-8")).get("clients", {}).get(client, {}).get("site")
        if not site:
            return {"error": "chýba pole site v operations/keyword-monitor-config.json"}
        creds = Credentials.from_authorized_user_file(str(GSC_TOKEN),
                                                      ["https://www.googleapis.com/auth/webmasters.readonly"])
        creds.refresh(Request())                      # len v pamäti, token súbor sa neprepisuje
        headers = {"Authorization": "Bearer " + creds.token, "Content-Type": "application/json"}
        req = urllib.request.Request("https://searchconsole.googleapis.com/webmasters/v3/sites", headers=headers)
        with urllib.request.urlopen(req, timeout=60) as resp:
            sites = {s["siteUrl"] for s in json.load(resp).get("siteEntry", [])}
        prop = next((p for p in (f"sc-domain:{site}", f"https://{site}/", f"https://www.{site}/") if p in sites), None)
        if not prop:
            return {"error": f"token gsc nemá prístup k webu {site}"}
        regex = "|".join(re.escape(fold(b)) for b in brand if fold(b))
        body = {"startDate": start.isoformat(), "endDate": end.isoformat(), "dimensions": ["date"], "rowLimit": 25000,
                "type": "web", "dimensionFilterGroups": [{"filters": [
                    {"dimension": "query", "operator": "includingRegex", "expression": regex},
                    {"dimension": "country", "operator": "equals", "expression": GSC_COUNTRY[country]}]}]}
        url = (f"https://searchconsole.googleapis.com/webmasters/v3/sites/{urllib.parse.quote(prop, safe='')}"
               "/searchAnalytics/query")
        req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers)
        with urllib.request.urlopen(req, timeout=120) as resp:
            rows = json.load(resp).get("rows", [])
    except Exception as exc:                          # voliteľná časť: chyba sa vypíše, odhad pokračuje
        return {"error": f"Search Console nedostupná ({type(exc).__name__}: {str(exc)[:120]})"}
    return {"data": {date.fromisoformat(r["keys"][0]): (r["clicks"], r["impressions"]) for r in rows},
            "property": prop, "end": end}


# ---------- analýza fázy 2 ----------

def estimate(account: dict, country: str | None, history: int, share_from: date | None) -> dict:
    end = date.today() - timedelta(days=1)
    start = end - timedelta(days=history - 1)
    share_start = share_from or end - timedelta(days=SHARE_DAYS - 1)
    if not start <= share_start <= end:
        raise SystemExit(f"--share-from {share_start} musí byť medzi {start} a {end} (načítaná história).")
    config = load_config()
    client_cfg = config.get("clients", {}).get(account["client"], {})
    ranges = if_ranges(config)
    spec = outcome_spec(account, client_cfg)

    # GA4 a Search Console pred Google Ads klientom (gcloud v podprocese po gRPC zahlcuje výstup hláseniami o fork)
    ga4_meta: dict = {}
    totals_rows = read_ga4_outcome(account["ga4_property"], start, end, spec, meta=ga4_meta)
    camp_rows = read_ga4_outcome(account["ga4_property"], start, end, spec, by_campaign=True)
    by_country = defaultdict(float)
    for r in totals_rows:
        by_country[r[1]] += r[3]
    if not by_country or not any(by_country.values()):
        raise SystemExit(f"GA4 {account['ga4_property']} nevrátil za {start} – {end} žiadny výsledok "
                         f"({spec['label']}). Over meranie; prázdne dáta nie sú nulový výsledok.")
    if country and country not in by_country:
        raise SystemExit(f"Krajina {country} v GA4 nie je; dostupné: {', '.join(sorted(by_country))}.")
    country = country or max(by_country, key=by_country.get)
    gsc = read_gsc_brand(account["client"], account.get("brand", []), country, start,
                         end - timedelta(days=GSC_LAG_DAYS))

    days = [start + timedelta(days=i) for i in range(history)]
    index = {d: i for i, d in enumerate(days)}
    outcome = [0.0] * len(days)
    for r in totals_rows:
        if r[1] == country and r[0] in index:
            outcome[index[r[0]]] += r[3]
    attributed: dict[str, list[float]] = defaultdict(lambda: [0.0] * len(days))    # krajina: podiel na výsledku
    rev_all: dict[str, float] = defaultdict(float)                                 # všetky krajiny: ROAS GA4
    for r in camp_rows:
        if r[0] not in index or r[2] == "(not set)":
            continue
        if r[1] == country:
            attributed[r[2]][index[r[0]]] += r[3]
        if r[0] >= share_start:
            rev_all[r[2]] += r[4] if not spec["lead"] else r[3]

    ga = build_client(account["login_customer_id"]).get_service("GoogleAdsService")
    ads = read_ads_daily(ga, account["customer_id"], start, end, account.get("brand", []),
                         {str(k): v for k, v in client_cfg.get("kinds", {}).items()})
    read_ads_outcome(ga, account["customer_id"], start, end, spec, ads)
    ads_currency = read_ads_currency(ga, account["customer_id"])
    ga4_currency = ga4_meta.get("currencyCode")
    currency_ok = spec["lead"] or not ga4_currency or not ads_currency or ga4_currency == ads_currency

    # 1. Citlivosť na predpoklad IF za posledné obdobie
    share_idx = [i for i, d in enumerate(days) if d >= share_start]
    campaigns = []
    for cid, c in ads.items():
        tot = [sum(c["daily"].get(days[i], (0, 0, 0, 0))[k] for i in share_idx) for k in range(4)]
        if tot[1] <= 0:
            continue
        campaigns.append({"id": cid, "name": c["name"], "kind": c["kind"], "kind_confirmed": c["kind_confirmed"],
                          "clicks": tot[0], "cost": tot[1], "conv": tot[2], "value": tot[3],
                          "ga4": rev_all.get(cid, 0.0)})

    # 2. Prirodzené experimenty
    season = {i for i, d in enumerate(days) if in_blackout(d, d)}
    clicks = {cid: [c["daily"].get(d, (0, 0, 0, 0))[0] for d in days] for cid, c in ads.items()}
    events = merge_episodes({cid: eps for cid, eps in ((cid, find_episodes(s)) for cid, s in clicks.items()) if eps})
    blocked = {d for ev in events for d in range(ev["start"], ev["end"] + 1)}
    adjusted = adjust(outcome, days, weekday_factors(outcome, days, blocked | season))
    gsc_adjusted = None
    if gsc.get("data") is not None:
        gsc_series = [(gsc["data"].get(d, (0.0, 0.0))[0] if d <= gsc["end"] else None) for d in days]
        gsc_adjusted = adjust(gsc_series, days, weekday_factors(gsc_series, days, blocked | season))
    statuses = client_cfg.get("episodes", {})
    results = []
    for ev in events:
        s, e = ev["start"], ev["end"]
        length = e - s + 1
        res = {"start": days[s], "end": days[e], "days": length, "ids": sorted(ev["campaigns"]),
               "campaigns": [ads[cid]["name"] for cid in ev["campaigns"]],
               "season": in_blackout(days[s], days[e]), "status": statuses.get(days[s].isoformat(), {})}
        pre = range(max(0, s - BASELINE_DAYS), s)
        total_pre = sum(outcome[i] for i in pre)
        loss_ga4 = loss_ads = lost_clicks = lost_brand = 0.0
        for cid, base in ev["campaigns"].items():
            during = statistics.mean(clicks[cid][s:e + 1])
            lost = max(0.0, 1 - during / base)
            if total_pre:
                loss_ga4 += sum(attributed[cid][i] for i in pre) / total_pre * lost
                loss_ads += sum(ads[cid]["outcome"].get(days[i], 0.0) for i in pre) / total_pre * lost
            lost_clicks += (base - during) * length
            if ads[cid]["kind"] == "brand":
                lost_brand += (base - during) * length
        res.update(loss_ga4=loss_ga4, loss_ads=loss_ads if spec["ads"] else None, lost_clicks=lost_clicks)
        m = window_means(adjusted, s, e, blocked=blocked)
        effect = log_ratio(m[0], m[1], length) if m else None
        if effect is not None:
            iv = interval(effect, placebo_effects(adjusted, length, blocked, excluded=season))
            if iv:
                res["change"] = iv
                for key, loss in (("if_ga4", loss_ga4), ("if_ads", res["loss_ads"])):
                    # nad 1: Ads počíta viac, než je celkový výsledok v GA4 → základy nie sú porovnateľné
                    if loss is None or not MIN_EXPECTED_LOSS <= loss <= 1:
                        continue
                    vals = [implied_if(x, loss) for x in iv]
                    if None not in vals:
                        res[key] = (vals[0], min(vals[1:]), max(vals[1:]))
        res["note"] = episode_note(res)
        if gsc_adjusted and lost_brand > 0:
            gm = window_means(gsc_adjusted, s, e, blocked=blocked)
            if gm:
                giv = interval(gm[0] - gm[1], placebo_effects(gsc_adjusted, length, blocked, relative=False,
                                                              excluded=season))
                if giv:
                    res["brand_recovered"] = tuple(x * length for x in giv)
                    res["brand_lost"] = lost_brand
        results.append(res)

    gsc_summary = None
    if gsc.get("data") is not None:
        recent = [d for d in days if end - timedelta(days=90) <= d <= gsc["end"]]
        gsc_summary = {"property": gsc["property"], "days": len(recent),
                       "organic": sum(gsc["data"].get(d, (0.0, 0.0))[0] for d in recent),
                       "paid": sum(c["daily"].get(d, (0, 0, 0, 0))[0] for c in ads.values() if c["kind"] == "brand"
                                   for d in recent)}

    return {"account": account, "country": country, "spec": spec, "ranges": ranges, "client_cfg": client_cfg,
            "share_window": (share_start, end), "history": (days[0], days[-1]), "campaigns": campaigns,
            "events": results, "gsc": gsc_summary, "gsc_error": gsc.get("error"),
            "currency": (ads_currency, ga4_currency, currency_ok)}


# ---------- report fázy 2 ----------

def ratio_text(x: float | None, decimals: int = 1) -> str:
    return "—" if x is None else sk_num(x, decimals)


def if_text(t: tuple[float, float, float] | None) -> str:
    if not t:
        return "—"
    return f"{sk_num(t[0], 2)} ({sk_num(t[1], 2)} až {sk_num(t[2], 2)})"


def render_estimate(res: dict) -> str:
    acc, spec, ranges = res["account"], res["spec"], res["ranges"]
    lead = spec["lead"]
    s0, s1 = res["share_window"]
    h0, h1 = res["history"]
    margin, vat = acc.get("margin"), value_divisor(acc)
    target_cpa = res["client_cfg"].get("target_cpa")
    breakeven = target_cpa if lead else (vat / margin if margin else None)
    ads_cur, ga4_cur, currency_ok = res["currency"]
    out = [f"# Inkrementalita – odhad bez testu: {acc['name']} ({date.today().isoformat()})", "",
           "> **Vo vývoji (fáza 2).** Odhad, nie meranie. Časť 1 ukazuje, aký IF kampaň potrebuje, a scenáre zo "
           "zdrojov,", "> časť 2 prestávky kampaní, ktoré neboli náhodné. Podklad na diskusiu, nie odporúčanie pre "
           "klienta.", "> Metodika: `operations/playbooks/incrementality-skill.md`.", "",
           f"- Krajina v GA4: **{res['country']}**, výsledok: {spec['label']} (všetky kanály).",
           f"- Časť 1 za {(s1 - s0).days + 1} dní ({s0.isoformat()} – {s1.isoformat()}), prirodzené experimenty "
           f"v histórii {h0.isoformat()} – {h1.isoformat()}."]
    if not spec["defined"]:
        out.append("- **Výsledok nie je definovaný:** GA4 počíta všetky kľúčové udalosti, Ads svoje konverzné akcie; "
                   "IF voči Ads sa preto nepočíta. Definuj `outcome` (udalosti GA4 a akcie v Ads) v "
                   "`operations/incrementality-config.json`.")
    if not currency_ok:
        out.append(f"- **Mena nesedí:** Google Ads {ads_cur}, GA4 {ga4_cur}. ROAS podľa GA4 sa neukazuje.")
    out.append("")

    # 1. Citlivosť na predpoklad IF
    eff = "CPA" if lead else "ROAS"
    out += ["## 1. Citlivosť na predpoklad IF", ""]
    if lead:
        out.append("**Potrebný IF** = CPA v Ads ÷ cieľová CPA: aká časť konverzií pripísaných kampani musí byť naozaj "
                   "vďaka nej, aby cena za skutočnú konverziu neprekročila cieľ." +
                   (f" Cieľová CPA {sk_num(target_cpa)} z konfigurácie." if target_cpa else
                    " Cieľová CPA nie je v `operations/incrementality-config.json` (`target_cpa`), potrebný IF chýba."))
    else:
        out.append("**Potrebný IF** = bod zvratu ÷ ROAS v Ads: aká časť vykázaných tržieb musí byť naozaj vďaka "
                   "kampani, aby pokryla náklady na reklamu. Nepotrebuje žiadny predpoklad; skutočný IF ním nepoznáme." +
                   (f" Bod zvratu ROAS {sk_num(breakeven, 2)} (marža {pct(margin)}"
                    f"{', hodnoty s DPH' if (acc.get('value_vat') or 1) > 1 else ''}{', po odpočte vratiek' if acc.get('returns') else ''})." if breakeven else
                    " Marža klienta nie je v `daily-check-config.json`, potrebný IF chýba."))
    out += ["", "**Scenár typu** = pásmo IF podľa typu kampane zo zdrojov (konfigurácia, s uvedeným zdrojom). Nie je to "
            "interval pravdepodobnosti ani hodnota nameraná na účte. Príspevok po reklame nie je čistý zisk firmy.", "",
            f"| Kampaň | Typ | Náklady | {eff} Ads | {eff} GA4 | Potrebný IF | Scenár typu | Verdikt v scenári |",
            "|---|---|---:|---:|---:|---:|---:|---|"]
    weight_key = "conv" if lead else "value"
    rows = sorted(res["campaigns"], key=lambda c: (KIND_ORDER.index(c["kind"]), -c["cost"]))
    entries = [(c, ranges.get(c["kind"]), None) for c in rows if c["cost"] >= 1]
    for label, kinds in GROUPS:
        members = [c for c in res["campaigns"] if kinds is None or c["kind"] in kinds]
        if len(members) >= 2:
            agg = {k: sum(c[k] for c in members) for k in ("cost", "conv", "value", "ga4")}
            agg.update(name=f"{label} ({campaigns_text(len(members))})", kind="group", kind_confirmed=True)
            scen = group_scenario(members, ranges, weight_key)
            entries.append((agg, scen["range"], scen["coverage"]))
    unconfirmed = False
    for c, rng, coverage in entries:
        if lead:
            ads_m = c["cost"] / c["conv"] if c["conv"] else None
            ga4_m = c["cost"] / c["ga4"] if c["ga4"] else None
            ads_t, ga4_t = (sk_num(ads_m) if ads_m else "—"), (sk_num(ga4_m) if ga4_m else "—")
        else:
            ads_m = c["value"] / c["cost"] if c["cost"] else None
            ga4_m = c["ga4"] / c["cost"] if c["cost"] and currency_ok else None
            ads_t, ga4_t = ratio_text(ads_m), ratio_text(ga4_m)
        req = required_if(ads_m, breakeven, lead)
        verdict = scenario_verdict(req, rng)
        if coverage is not None:
            if coverage < 0.999 and verdict != "pod bodom zvratu aj pri IF 1":
                verdict = f"bez verdiktu: scenár pokrýva {pct(coverage)} skupiny"
            elif verdict not in ("—", "pod bodom zvratu aj pri IF 1"):
                verdict += " (pri predpoklade sčítateľnosti)"
        scen_t = f"{sk_num(rng[0], 2)}–{sk_num(rng[1], 2)}" if rng else "—"
        if coverage is not None:
            name, kind = f"**{cell(c['name'])}**", "skupina"
        else:
            name = cell(c["name"])
            kind = KIND_LABEL[c["kind"]] + ("" if c["kind_confirmed"] else "¹")
            unconfirmed = unconfirmed or not c["kind_confirmed"]
        req_t = "—" if req is None else (f"{pct(req, 1)}" if req < 1 else f"{sk_num(req, 2)}")
        out.append(f"| {name} | {kind} | {sk_num(c['cost'])} | {ads_t} | {ga4_t} | {req_t} | {scen_t} | {verdict} |")
    out += ["", "Potrebný IF v percentách: pri 1 % stačí, aby kampaň naozaj priniesla stotinu toho, čo si pripisuje. "
            "Nad 1 (100 %) je kampaň pod bodom zvratu aj vtedy, keby jej patrilo všetko, čo si pripisuje.",
            "Skupina: súčet kampaní predpokladá, že ich prínosy sa dajú sčítať; pri vzájomnom nahrádzaní to neplatí."]
    if unconfirmed:
        out.append("¹ Typ podľa názvu kampane. Prepis podľa ID: `kinds` v `operations/incrementality-config.json`.")
    out.append("")

    # 2. Prirodzené experimenty
    out += ["## 2. Prirodzené experimenty: keď kampane stáli", "",
            f"Dni, keď kampaň mala menej než {pct(EPISODE_OFF_RATIO)} bežných kliknutí aspoň {EPISODE_MIN_DAYS} dni "
            f"a potom sa vrátila (pokles kliknutí môže byť aj poklesom dopytu). Zmena výsledku oproti "
            f"{BASELINE_DAYS} dňom pred a po (očistené o deň v týždni, bez dní iných epizód) a **pásmo empirického "
            f"kolísania** z rovnako dlhých okien bez epizód a mimo sezóny; ako 95 % interval zatiaľ neoverené. "
            f"Očakávaný pokles pri IF 1 = podiel kampaní na výsledku × o koľko klesli kliknutia. Podiel podľa GA4 "
            f"(posledná relácia) a podľa Ads ({'akcie kategórie nákup' if spec['ads'] == 'purchase' else 'akcie z konfigurácie' if spec['ads'] else 'nepočíta sa, výsledok nie je definovaný'}).", ""]
    events = sorted(res["events"], key=lambda r: r["start"], reverse=True)[:MAX_EVENTS]
    if not events:
        out.append("V histórii nie je žiadna epizóda (kampaň nestála aspoň 2 dni s návratom).")
    else:
        out += ["| Obdobie | Kampane | Stratené kliknutia | Pokles pri IF 1 (GA4 / Ads) | Zmena výsledku | "
                "IF voči GA4 | IF voči Ads | Automatický výklad | Stav |", "|---|---|---:|---:|---|---|---|---|---|"]
        for r in events:
            names = ", ".join(cell(n) for n in r["campaigns"][:3]) + (f" a ďalšie {len(r['campaigns']) - 3}"
                                                                      if len(r["campaigns"]) > 3 else "")
            period = f"{r['start'].strftime('%d. %m. %Y')} – {r['end'].strftime('%d. %m.')} ({r['days']} d)"
            if r["season"]:
                period += ", sezóna"
            change = r.get("change")
            change_t = (f"{pct(math.exp(change[0]) - 1)} ({pct(math.exp(change[1]) - 1)} až "
                        f"{pct(math.exp(change[2]) - 1)})") if change else "—"
            if r["loss_ads"] is None:
                loss_ads = "—"
            elif r["loss_ads"] > 1:
                loss_ads = "— (Ads počíta viac než GA4)"
            else:
                loss_ads = pct(r["loss_ads"])
            st = r["status"]
            status = st.get("status", "neoverená") + (f": {cell(st['reason'])}" if st.get("reason") else "")
            out.append(f"| {period} | {names} | {sk_num(r['lost_clicks'])} | {pct(r['loss_ga4'])} / {loss_ads} | "
                       f"{change_t} | {if_text(r.get('if_ga4'))} | {if_text(r.get('if_ads'))} | {r['note']} | "
                       f"{status} |")
        pooled = pool_by_campaigns(events, res["client_cfg"].get("episodes", {}))
        out.append("")
        if pooled:
            for names, p, n in pooled:
                out.append(f"Spojené {n} epizódy so stavom „použiteľná“ ({', '.join(cell(x) for x in names)}): IF voči "
                           f"GA4 {if_text(p)}. Predpokladá nezávislé epizódy; pri spoločných porovnávacích dňoch je "
                           f"pásmo užšie, než by malo byť.")
        else:
            out.append("Súhrn sa nepočíta: spájajú sa len epizódy tých istých kampaní, ktoré niekto po overení v logu "
                       "klienta a archíve zmien označil ako „použiteľná“ (`episodes` v "
                       "`operations/incrementality-config.json`).")
        out.append("Automatický výklad nie je overenie. Pred použitím epizódy over v logu klienta, čo sa v daných "
                   "dňoch dialo (zmena webu, merania, akcia, sklad), a stav zapíš do konfigurácie.")
    out.append("")

    # 3. Brand cez Search Console
    out += ["## 3. Brand: organické a platené kliknutia (Search Console)", ""]
    g = res["gsc"]
    if res["gsc_error"]:
        out.append(f"Search Console nie je k dispozícii: {res['gsc_error']}. Ostatné časti odhadu to neovplyvňuje.")
    elif g:
        out.append(f"Posledných {g['days']} dní s dátami ({g['property']}): organické kliknutia na brandové dopyty "
                   f"v krajine {res['country']}: {sk_num(g['organic'])}. Kliknutia v kampaniach označených ako brand "
                   f"(všetky dopyty a krajiny): {sk_num(g['paid'])}. Definície sa líšia (Search Console skrýva "
                   f"zriedkavé dopyty, brandová kampaň chytá aj iné dopyty), čísla preto nedávaj do pomeru.")
        brand_events = [r for r in events if r.get("brand_recovered")]
        if brand_events:
            out += ["", "| Epizóda | Stratené platené brandové kliknutia | Organické navyše (pásmo kolísania) |",
                    "|---|---:|---|"]
            for r in brand_events:
                rec = r["brand_recovered"]
                out.append(f"| {r['start'].strftime('%d. %m. %Y')} ({r['days']} d) | {sk_num(r['brand_lost'])} | "
                           f"{sk_num(rec[0])} ({sk_num(rec[1])} až {sk_num(rec[2])}) |")
        else:
            out.append("\nŽiadna epizóda brandovej kampane, z ktorej by sa dalo zistiť, koľko kliknutí prevezme organika.")
    out += ["", "## Obmedzenia", "",
            "- Scenáre v časti 1 sú zo zahraničných zdrojov, nie z účtu. Robustný je len potrebný IF a verdikt „pod bodom "
            "zvratu aj pri IF 1“.",
            "- Epizódy neboli náhodné (rozpočet, výpadok, zámerná pauza, pokles dopytu). Jedna epizóda je indícia, "
            "nie dôkaz; súhrn len z overených epizód.",
            "- Pásmo kolísania nezahŕňa neistotu podielu kampane ani zmeny merania a režimu webu v histórii.",
            "- GA4 je podľa dňa nákupu; nákupy po kliknutí pred epizódou ju čiastočne rozmažú. Ads konverzie sú podľa "
            "dňa kliknutia.", ""]
    return "\n".join(out)


def main() -> int:
    parser = argparse.ArgumentParser(description="Inkrementalita kampaní Google Ads (vo vývoji: estimate, plan)")
    sub = parser.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("estimate", help="odhad bez testu: rozpätie, prirodzené experimenty, brand v Search Console")
    p = sub.add_parser("plan", help="uskutočniteľnosť testu inkrementality (A/A na histórii)")
    p.add_argument("--test-share", default=f"{TEST_SHARE[0]}-{TEST_SHARE[1]}")
    for sp in (e, p):
        sp.add_argument("--client", required=True)
        sp.add_argument("--country")
        sp.add_argument("--history", type=int, default=HISTORY_DAYS)
        sp.add_argument("--share-from", type=date.fromisoformat)
        sp.add_argument("--save", action="store_true")
    args = parser.parse_args()

    account = next((a for a in load_accounts() if a["client"] == args.client), None)
    if not account:
        print(f"Klient {args.client} nie je v operations/daily-check-config.json.", file=sys.stderr)
        return 1
    if not account.get("ga4_property"):
        print(f"Klient {args.client} nemá ga4_property; bez výsledku mimo Ads sa inkrementalita nedá merať.",
              file=sys.stderr)
        return 1
    if args.cmd == "estimate":
        text = render_estimate(estimate(account, args.country, args.history, args.share_from))
    else:
        if account.get("metric") == "conv":
            print("Lead gen: plan počíta s nákupmi v GA4 (transactions). Výsledok ber opatrne.", file=sys.stderr)
        lo, hi = (float(x) for x in args.test_share.split("-"))
        text = render(analyze(account, args.country, lo, hi, args.history, args.share_from))
    print(text)
    if args.save:
        folder = DATA_DIR / args.client
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{date.today().isoformat()}_{args.cmd}.md"
        path.write_text(text + "\n", encoding="utf-8")
        print(f"\nUložené: {path.relative_to(ROOT)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
