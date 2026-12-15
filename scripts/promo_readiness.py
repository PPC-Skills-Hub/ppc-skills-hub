#!/usr/bin/env python3
"""
Pripravenosť účtu na akciu (Black Friday, veľký výpredaj) a návrat po nej
==========================================================================

ÚČEL
    Kontrolný zoznam z playbooku `operations/playbooks/akcia-skill.md` prečítaný priamo z účtu.

    pred (týždeň pred akciou)
      0. Čo sa dá na kampaň použiť: sezónna úprava, Promotion mode (len v rozhraní), inak rozpočet a ponuky.
      1. Rozpočty: kampane, ktoré za 7 dní minuli rozpočet (≥ 95 %) alebo strácajú podiel zobrazení pre rozpočet.
         Do akcie nevstupovať s brzdou rozpočtu; zvýšiť vopred a výdavky riadiť cieľom.
      2. Strop CPC oproti priemernému CPC za 90 dní (budget_advisor.py, časť 1c). Pri sezónnej úprave aspoň 3×,
         inak úprava nič nespraví.
      3. Limit rozpočtu účtu oproti očakávanej útrate: vlaňajšia útrata v okne akcie × medziročný rast útraty za 90 dní.
         Úverový limit pri mesačnej fakturácii API neukazuje.
      4. Promo podklady (promotion assets) s dátumami akcie na účte alebo kampaniach.
      5. Texty: reklamy a skupiny podkladov PMax s textom akcie (zapnuté aj pripravené pozastavené) a s vianočným textom.
         Stav schválenia textov akcie, vianočných textov a promo podkladov: zamietnuté, v kontrole, čaká na kontrolu.
         Schválené majú byť 3–4 dni pred akciou (kontrola pred akciou trvá dlhšie).
      6. Zmeny štruktúry od 1. 11. (nové a odstránené kampane a skupiny reklám, change_event 30 dní; skupiny podkladov
         PMax change_event nepozná).
      7. Sezónne úpravy a vylúčenia dát, ktoré zasahujú do akcie.
      8. Zľava a bod zvratu (len s --discount): marža po zľave, bod zvratu ROAS pri nej, o koľko viac objednávok treba
         na rovnaký zisk, odhad ROAS kampaní so zľavou a najnižší cieľ, ktorý ešte nie je stratový.
    po (deň po akcii)
      Rozpočty zmenené od začiatku akcie (archív zmien, pred → teraz), promo podklady a texty akcie, ktoré ešte bežia,
      vianočné texty, stropy CPC a sezónne úpravy po konci akcie.
    den (ráno a popoludní v deň akcie)
      Meria sa nákup? GA4 (relácie, nákupy) a nákupy v Ads (podľa času konverzie) od polnoci do poslednej celej hodiny
      v GA4 (zapojené relácie, nákupy) oproti priemeru 7 predošlých dní (Ads po nákupných akciách, verdikt z primárnych), nákupy v GA4 za posledných 30 minút (reálny čas) a stav schválenia
      textov a promo podkladov. Chyba merania v deň akcie je drahšia než inokedy a denná kontrola ju ukáže až ráno
      na druhý deň. Potrebuje `ga4_property` účtu v daily-check-config.json, bez neho len Ads.
      Ťahá akcia? Nákupy, tržby, priemerná objednávka, miera konverzie a podiel Google Ads (google / cpc) v GA4 do
      poslednej celej hodiny oproti 28 bežným dňom pred akciou, rovnakému dňu minulý týždeň a s `--last-year` dňu
      vlaňajšej akcie s rovnakým poradím. Verdikt ŤAHÁ / BEŽNE / SLABŠIE / NEROZHODNÉ z počtu nákupov s pásmom
      náhody (Poisson, pri rozkolísaných dňoch negatívne binomické), odhad za deň z krivky dňa, tržby GA4 z google /
      cpc na 1 € útraty, kliky a CPC v Ads do poslednej hodiny, kampane, ktoré pri dnešnom tempe minú rozpočet,
      najpredávanejšie produkty (s `--items` produkty akcie).

    Skript LEN ČÍTA. Zmeny navrhni používateľovi na schválenie, zápis cez scripts/ads_write.py.

POUŽITIE
    python3 scripts/promo_readiness.py --client notebookbazar --event 2026-11-27:2026-11-30
    python3 scripts/promo_readiness.py --client notebookbazar --event 2026-11-27:2026-11-30 --sba      # plánuje sa sezónna úprava
    python3 scripts/promo_readiness.py --client notebookbazar --event 2026-11-27:2026-11-30 --phase po
    python3 scripts/promo_readiness.py --client notebookbazar --event 2026-11-27:2026-11-30 --phase den  # v deň akcie
    python3 scripts/promo_readiness.py --client notebookbazar --event 2026-11-27:2026-11-30 --phase den \
        --last-year 2025-11-28:2025-12-01 --items "notebook|thinkpad"                         # aj vlaňajšok a produkty
    python3 scripts/promo_readiness.py --client notebookbazar --event 2026-11-27:2026-11-30 --discount 25 [--sale-share 60]
                                                            # zľava a bod zvratu; s --phase den aj ROAS od začiatku akcie

    --discount      zľava v % (marža, DPH a vratky z konfigurácie účtu, inak --margin)
    --sale-share    aký podiel tržieb tvoria zľavnené produkty v % (predvolene 100)
    --sale-margin   marža po zľave od klienta v %, keď časť zľavy hradí dodávateľ (inak sa dopočíta)

OBMEDZENIA
    - Zľava a bod zvratu: odhad ROAS predpokladá rovnakú mieru konverzie a cenu za klik ako teraz. Akcia mieru zvyčajne
      zdvihne, odhad je preto opatrný; kampaň s cieľom sa pri nižšej hodnote objednávky sama stiahne.
    - Text akcie a vianočný text sa hľadajú podľa slov (SK, CZ, HU, EN), nie podľa významu.
    - change_event siaha 30 dní dozadu; staršie zmeny štruktúry sú v archíve zmien len na úrovni kampaní.
    - Očakávaná útrata je hrubý odhad; pri účte bez vlaňajška sa ráta z dnešnej dennej útraty.
    - `den`: hodiny GA4 a Ads sa berú v časovom pásme ich nastavenia (u nás rovnaké). Nákupy v Ads sú akcie kategórie
      Nákup podľa času konverzie a chodia s oneskorením do ~3 h, preto nula v Ads pri nákupoch v GA4 je PREVERIŤ,
      nie KRITICKÉ. Reálny čas GA4 má najviac 30 minút; malý e-shop v ňom môže mať nulu aj pri funkčnom meraní.
    - „Ťahá akcia?“: GA4 Data API má dnešné dáta s oneskorením 3–4 h (overené 3. 12. 2026 o 19:13: do 15:00),
      útrata v Ads je takmer hneď. Tržby do 14:00 sú teda známe okolo 17:00; ranný beh ukáže len noc. Tržby v reálnom
      čase GA4 nemá. Pri pár nákupoch za deň je výsledok väčšinou NEROZHODNÉ alebo BEŽNE, to je správna odpoveď.
      Bežné dni sú 28 dní pred akciou: iná akcia v nich (BF pred vianočným výpredajom) „bežne“ zvýši.
      Odhad za deň predpokladá bežný priebeh dňa (alebo vlaňajší deň akcie od 10 nákupov), deň akcie môže mať inú špičku.
"""

from __future__ import annotations
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import math
import re
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta

from bidding_events import adjustment_note, eligible_for_adjustment, fetch_set, parse_range            # rovnaký priečinok
from budget_advisor import (CAP_WINDOW_DAYS, build_client, cap_check, cell, fetch_campaigns, fetch_cpc,
                            fetch_portfolios, read_archive, sk_num)
from change_impact import margin_setup, returns_text
from daily_check import fetch_account_budgets
from landing_page_priority import ga4_realtime, ga4_report
from search_structure import load_accounts

PROMO_RE = re.compile(r"black\s*friday|black\s*week|cyber\s*monday|čierny\s*piatok|cierny\s*piatok|černý\s*pátek|"
                      r"cerny\s*patek|fekete\s*péntek|fekete\s*pentek|\bBF\b", re.I)
XMAS_RE = re.compile(r"vianoc|vianoč|vánoc|vánoč|vanoc|karácsony|karacsony|christmas|stromček|pod\s+stromček|"
                     r"darček|darcek|dárek|darek|ajándék|ajandek", re.I)
CAPPED_SHARE = 0.95         # deň s útratou ≥ 95 % rozpočtu = rozpočet minutý
CAPPED_DAYS = 3             # z 7 dní
LOST_IS_BUDGET = 0.10       # strata podielu zobrazení pre rozpočet od 10 %
CAP_FOR_SBA = 3.0           # strop CPC aspoň 3× priemerného CPC, keď sa plánuje sezónna úprava
FREEZE = (11, 1)            # od 1. 11. bez zmien štruktúry
SPEND_WINDOW_BEFORE = 30    # očakávaná útrata: 30 dní pred akciou…
SPEND_WINDOW_AFTER = 10     # …akcia a 10 dní po nej
YEAR = 364
APPROVAL_LEAD_DAYS = 3      # texty a promo podklady schválené aspoň 3 dni pred akciou
MIN_BUY = 3                 # porovnanie nákupov od 3 za bežný deň do tej istej hodiny (nula pri priemere 3: ~5 % náhodou)
LOW_BUY_SHARE = 0.3         # nákupov menej než 30 % bežných pri bežnej návštevnosti = preveriť
LOW_SESSIONS_SHARE = 0.5    # relácií menej než polovica bežných = preveriť GA4 tag alebo web
MIN_SESSIONS = 30           # pod 30 zapojených relácií do tej hodiny sa návštevnosť neporovnáva
BASE_DAYS = 7               # deň akcie oproti priemeru 7 predošlých dní do tej istej hodiny
CURVE_DAYS = 28             # „Ťahá akcia?“: bežný deň a krivka dňa z 28 predošlých dní
SALES_ALPHA = 0.05          # ŤAHÁ / SLABŠIE len pri jednostrannej pravdepodobnosti náhody pod 5 %
MIN_CURVE_BUY = 10          # krivku dňa z vlaňajšieho dňa akcie len od 10 nákupov za ten deň, inak z 28 dní
CPC_UP = 0.20               # CPC o 20 % vyššie než v porovnávanom dni…
CLICKS_FLAT = 0.05          # …pri klikoch nanajvýš +5 % = ďalšie peniaze už len zdražujú
TOP_ITEMS = 10              # najpredávanejšie produkty dnes
PAID_SOURCE = "google / cpc"
SALE_FRESH_DAYS = 3         # deň akcie: koľko posledných dní ešte výrazne dobieha (ROAS aj bez nich)
SALE_LAG_DAYS = 7           # ROAS na odhad zľavy bez posledných 7 dní, konverzie ešte dobiehajú


# ---------- čisté výpočty ----------

def capped_days(daily_cost: list[float], budget: float) -> int:
    """Počet dní s útratou aspoň CAPPED_SHARE denného rozpočtu."""
    return sum(1 for c in daily_cost if budget and c >= budget * CAPPED_SHARE)


def expected_spend(last_year: float | None, growth: float | None, today_daily: float, days: int) -> tuple[float, str]:
    """Očakávaná útrata za okno akcie: vlaňajšok × medziročný rast, inak dnešná denná útrata × dni."""
    if last_year:
        g = growth if growth is not None else 0.0
        return last_year * (1 + g), f"vlani {sk_num(last_year)} × rast {g * 100:+.0f} %"
    return today_daily * days, f"vlani bez útraty: dnešných {sk_num(today_daily)}/deň × {days} dní"


def promo_covers(asset: dict, start: date, end: date) -> bool:
    """Promo podklad platí aspoň časť akcie (prázdny dátum = bez obmedzenia)."""
    a_start = date.fromisoformat(asset["start"]) if asset.get("start") else date.min
    a_end = date.fromisoformat(asset["end"]) if asset.get("end") else date.max
    return a_start <= end and a_end >= start


def promo_dates(asset: dict) -> str:
    occ = asset.get("occasion")
    occ = "" if occ in (None, "", "UNSPECIFIED", "UNKNOWN", "NONE") else f"príležitosť {occ}, "
    if not asset.get("start") and not asset.get("end"):
        return occ + "bez dátumov"
    return occ + f"{asset.get('start') or '…'} – {asset.get('end') or '…'}"


def promo_runs_after(asset: dict, end: date) -> bool:
    return not asset.get("end") or date.fromisoformat(asset["end"]) > end


def cap_note(check: dict | None, sba: bool) -> str | None:
    """Čo so stropom CPC pred akciou; None, ak netreba nič."""
    if not check or check.get("ratio") is None:
        return None
    r = check["ratio"]
    if sba and r < CAP_FOR_SBA:
        return (f"strop {sk_num(r, 1)}× priemerného CPC: so sezónnou úpravou zdvihnúť na 3–4× "
                f"({sk_num(check['cpc'] * 3, 2)}–{sk_num(check['cpc'] * 4, 2)}), inak úprava ponuky nezvýši")
    if check["state"] in ("PRÍLIŠ TESNÝ", "TESNÝ"):
        return f"strop {sk_num(r, 1)}× ({check['state'].lower()}): v akcii obmedzí aukcie s drahším klikom"
    return None


PROMO_MODE_CHANNELS = {"SEARCH", "SHOPPING", "PERFORMANCE_MAX"}   # pomocník Googlu 18111661, overené 24. 11. 2026
PROMO_MODE_STRATEGIES = {"TARGET_ROAS", "MAXIMIZE_CONVERSION_VALUE"}
PROMO_MODE_MIN_DAYS, PROMO_MODE_MAX_DAYS = 3, 14   # okno Promotion mode podľa Googlu
PROMO_MODE_SHORT_SALE_DAYS = 7                     # akciu do 7 dní zapnúť vopred
PROMO_MODE_LEAD_DAYS = (3, 5)                      # o koľko dní vopred: najmenej, najviac


def levers(c: dict) -> dict:
    """Čo sa na kampaň dá použiť pri akcii: sezónna úprava, Promotion mode, alebo len rozpočet a ponuky.

    Sezónna úprava: PMax s akoukoľvek stratégiou, Search, Shopping, Display a Demand Gen len so Smart Biddingom s cieľom
    (bidding_events.eligible_for_adjustment). Promotion mode (otvorená beta; pomocník Googlu „About Promotion Mode“,
    18111661, overené 24. 11. 2026): Search, Standard Shopping a PMax s cieľovým ROAS na úrovni kampane, nie portfólio
    ani zdieľaný rozpočet. podľa skúseností z praxe Shopping a PMax ho nemajú; pomocník Googlu má prednosť.
    API ho nečíta ani nenastavuje (v26, overené 11. 11. a 24. 11. 2026).
    Demand Gen: sezónna úprava od API v26.2 ako beta, bez účinku na Discover ("sba_note").
    Vracia {"sba": bool, "sba_note": výhrada alebo "", "promo": "áno" | "nie", "why": dôvod, "only": text, keď nejde nič}."""
    has_target = c.get("target_source") in ("kampaň", "portfólio")
    sba = eligible_for_adjustment(c["channel"], c["strategy"], has_target)
    roas_target = c.get("target_kind") == "roas"
    if c["channel"] not in PROMO_MODE_CHANNELS:
        promo, why = "nie", "len Search, Shopping a PMax"
    elif c["strategy"] not in PROMO_MODE_STRATEGIES or not roas_target:
        promo, why = "nie", "len s cieľovým ROAS"
    elif c.get("portfolio"):
        promo, why = "nie", "nefunguje pri portfóliovej stratégii"
    elif c.get("shared"):
        promo, why = "nie", "nefunguje pri zdieľanom rozpočte"
    else:
        promo, why = "áno", "v rozhraní (API ho nevie čítať)"
    only = ""
    if not sba and promo == "nie":
        only = ("manuálne CPC: páka je rozpočet a ponuky" if c["strategy"] in ("MANUAL_CPC", "MANUAL_CPM", "ENHANCED_CPC")
                else "páka je rozpočet" + (" a strop CPC" if c["strategy"] in ("TARGET_SPEND", "TARGET_IMPRESSION_SHARE")
                                           else "" if has_target else ", prípadne cieľ"))
    return {"sba": sba, "sba_note": adjustment_note(c["channel"]) if sba else "", "promo": promo, "why": why, "only": only}


def promo_mode_window(start: date, end: date) -> dict:
    """Kedy zapnúť Promotion mode pre akciu `start` až `end` (vrátane). Exploration v pozadí potrebuje
    pár dní, kým sa prejaví, preto akciu do 7 dní zapnúť 3–5 dní vopred (víkendovú od pondelka či utorka); pri
    dlhšej stačí prvý deň akcie. Okno Promotion mode je 3–14 dní, akcia nad 14 dní sa doň nezmestí.
    Vracia {"days": dĺžka akcie, "fits": bool, "early": najskorší a "late": najneskorší deň zapnutia, "window":
    dĺžka okna pri najskoršom zapnutí}; pri fits=False sú dátumy None."""
    days = (end - start).days + 1
    if days > PROMO_MODE_MAX_DAYS:
        return {"days": days, "fits": False, "early": None, "late": None, "window": None}
    if days > PROMO_MODE_SHORT_SALE_DAYS:
        return {"days": days, "fits": True, "early": start, "late": start, "window": days}
    lead_min, lead_max = PROMO_MODE_LEAD_DAYS
    lead_max = min(lead_max, PROMO_MODE_MAX_DAYS - days)
    return {"days": days, "fits": True, "early": start - timedelta(days=lead_max),
            "late": start - timedelta(days=lead_min), "window": days + lead_max}


def days_text(n: int) -> str:
    """Počet dní so správnym tvarom: 1 deň, 2–4 dni, 5 a viac dní."""
    return f"{n} {'deň' if n == 1 else 'dni' if 2 <= n <= 4 else 'dní'}"


def promo_mode_timing(start: date, end: date, today: date) -> str:
    """Veta o časovaní Promotion mode do časti 0."""
    w = promo_mode_window(start, end)
    if not w["fits"]:
        return (f"Časovanie: akcia trvá {days_text(w['days'])}, Promotion mode najviac {PROMO_MODE_MAX_DAYS}. Na celú akciu "
                "nevystačí; cieľ a rozpočet zmeň ručne a v deň po akcii vráť (`--phase po`).")
    if w["early"] == w["late"]:
        return (f"Časovanie: akcia trvá {days_text(w['days'])}, zapni ho v prvý deň akcie ({w['early']}); pri akcii nad "
                f"{PROMO_MODE_SHORT_SALE_DAYS} dní netreba začínať vopred.")
    text = (f"Časovanie: akcia trvá {days_text(w['days'])}, zapni ho {PROMO_MODE_LEAD_DAYS[0]}–{PROMO_MODE_LEAD_DAYS[1]} dní "
            f"vopred, teda {w['early']} až {w['late']}, s koncom {end} (okno najviac {w['window']} dní z "
            f"{PROMO_MODE_MAX_DAYS}). Zapnutý až v deň akcie sa pri krátkej akcii nestihne prejaviť.")
    if today > w["late"]:
        text += (" Tento termín už prešiel: " + ("zapni ho hneď, účinok bude slabší." if today <= start
                                                 else "akcia beží, účinok bude slabý."))
    return text


def budget_restores(rows: list[dict], since: date) -> dict[str, dict]:
    """Rozpočty zmenené od `since` z archívu zmien: kampaň → {"before": pred prvou zmenou, "now": po poslednej}."""
    out: dict[str, dict] = {}
    for r in sorted(rows, key=lambda x: x.get("cas", "")):
        if r.get("paka") != "rozpocet" or r.get("cas", "")[:10] < since.isoformat():
            continue
        item = out.setdefault(r["kampan"], {"before": r["pred"], "now": r["po"], "changes": 0})
        item["now"] = r["po"]
        item["changes"] += 1
    return out


def text_hits(texts: list[str]) -> tuple[bool, bool]:
    joined = " | ".join(texts)
    return bool(PROMO_RE.search(joined)), bool(XMAS_RE.search(joined))


def review_issue(approval: str, review: str) -> str | None:
    """Stav schválenia reklamy alebo podkladu ako text pre výpis; None = schválené, netreba nič."""
    if approval == "DISAPPROVED":
        return "zamietnuté"
    if approval == "AREA_OF_INTEREST_ONLY":
        return "len v oblasti záujmu"
    if review == "UNDER_APPEAL":
        return "v odvolaní"
    if review == "REVIEW_IN_PROGRESS":
        return "v kontrole"
    if review == "ELIGIBLE_MAY_SERVE":
        return "čaká na kontrolu (môže sa zobrazovať)"
    if approval == "APPROVED_LIMITED":
        return "schválené s obmedzením (nezobrazí sa všade)"
    if approval == "APPROVED":
        return None
    return "stav schválenia neznámy"


def measurement_verdict(t: dict, w: dict, has_actions: bool = True) -> list[tuple[str, str]]:
    """Meria sa v deň akcie nákup? t = dnes, w = priemer predošlých dní, oba do tej istej hodiny:
    {"sessions" (zapojené relácie GA4), "ga4_buy", "ads_buy"} (ga4_* None = GA4 nenapojené). `has_actions` = účet má
    zapnutú akciu kategórie Nákup. Vracia [(úroveň, text)]. OK len o tom, čo sa naozaj pozorovalo: bez GA4 nič o GA4,
    pri malom bežnom objeme INFO „nedá sa rozhodnúť“ (kontrola 20. 11. 2026, nález 2)."""
    out = []
    if not has_actions:
        out.append(("PREVERIŤ", "v účte nie je zapnutá konverzná akcia kategórie Nákup: Ads nákupy nemeria "
                                "(alebo majú inú kategóriu); over Ciele → Súhrn"))
    ga4 = t.get("ga4_buy") is not None
    if ga4:
        traffic_ok = t["sessions"] >= LOW_SESSIONS_SHARE * w["sessions"]
        if w["sessions"] >= MIN_SESSIONS and not traffic_ok:
            out.append(("PREVERIŤ", f"zapojených relácií v GA4 {t['sessions']:.0f} oproti bežným {w['sessions']:.0f}: "
                                    f"tag GA4 alebo web (dostupnosť, súhlas s cookies)"))
        if w["ga4_buy"] >= MIN_BUY and traffic_ok:
            if t["ga4_buy"] == 0:
                out.append(("KRITICKÉ", f"GA4 nemá dnes ani jeden nákup pri bežnej návštevnosti (bežne "
                                        f"{sk_num(w['ga4_buy'], 1)}): meranie nákupu alebo pokladňa; over objednávky u klienta"))
            elif t["ga4_buy"] < LOW_BUY_SHARE * w["ga4_buy"]:
                out.append(("PREVERIŤ", f"nákupov v GA4 {t['ga4_buy']:.0f} oproti bežným {sk_num(w['ga4_buy'], 1)} "
                                        f"pri bežnej návštevnosti: pokladňa, platby alebo meranie"))
        if w["ads_buy"] >= MIN_BUY and t["ads_buy"] == 0 and t["ga4_buy"] >= 3:
            out.append(("PREVERIŤ", f"GA4 má {t['ga4_buy']:.0f} nákupov, Ads žiadny (bežne {sk_num(w['ads_buy'], 1)}): "
                                    f"Ads dobieha do ~3 h; ak trvá aj o 2 h, tag konverzie v Ads (GTM)"))
        if w["ga4_buy"] < MIN_BUY and not out:
            out.append(("INFO", f"bežne do tejto hodiny len {sk_num(w['ga4_buy'], 1)} nákupu v GA4: porovnanie "
                                f"nerozhodne, sleduj reálny čas a objednávky u klienta"))
    elif w["ads_buy"] >= MIN_BUY and t["ads_buy"] < LOW_BUY_SHARE * w["ads_buy"]:
        out.append(("PREVERIŤ", f"nákupov v Ads {t['ads_buy']:.0f} oproti bežným {sk_num(w['ads_buy'], 1)} (bez GA4 "
                                f"sa nedá odlíšiť meranie od oneskorenia Ads, do ~3 h)"))
    elif w["ads_buy"] < MIN_BUY and not out:
        out.append(("INFO", f"bez GA4 a bežne do tejto hodiny len {sk_num(w['ads_buy'], 1)} nákupu v Ads: porovnanie "
                            f"nerozhodne, over objednávky u klienta"))
    if out:
        return out
    if ga4:
        return [("OK", "nákupy sa merajú v GA4 aj v Ads" if t["ads_buy"] > 0 else
                 "nákupy sa merajú v GA4; Ads dnes zatiaľ žiadny (dobieha do ~3 h)")]
    return [("OK", "nákupy sa merajú v Ads (GA4 nenapojené, overené len z Ads)")]


def upto(series: dict[tuple[str, int], float], day: date, cutoff: int) -> float:
    """Súčet za deň od polnoci do hodiny `cutoff` (bez nej)."""
    return sum(v for (d, h), v in series.items() if d == day.isoformat() and h < cutoff)


def avg_upto(series: dict[tuple[str, int], float], days: list[date], cutoff: int) -> float:
    """Priemer dní od polnoci do hodiny `cutoff`."""
    return sum(upto(series, d, cutoff) for d in days) / len(days) if days else 0.0


# ---------- „Ťahá akcia?“ (čisté výpočty) ----------

def day_share(series: dict[tuple[str, int], float], days: list[date], cutoff: int) -> float | None:
    """Aký podiel denného súčtu bežne padne pred hodinu `cutoff` (súhrnne za `days`). None bez dát."""
    keys = {x.isoformat() for x in days}
    total = sum(v for (d, _), v in series.items() if d in keys)
    if total <= 0:
        return None
    return sum(upto(series, d, cutoff) for d in days) / total


def _log_pmf(k: int, mean: float, var: float) -> float:
    """Log pravdepodobnosti k pri danom priemere a rozptyle: Poisson, pri rozptyle nad priemerom negatívne
    binomické (denné nákupy kolíšu viac než Poisson; čistý Poisson by hlásil ŤAHÁ / SLABŠIE príliš často)."""
    if var <= mean * 1.0001:
        return k * math.log(mean) - mean - math.lgamma(k + 1)
    r = mean * mean / (var - mean)
    p = r / (r + mean)
    return math.lgamma(k + r) - math.lgamma(r) - math.lgamma(k + 1) + r * math.log(p) + k * math.log(1 - p)


def count_tails(x: int, mean: float, var: float) -> tuple[float, float]:
    """(P(X ≥ x), P(X ≤ x)) pre počet pri bežnom priemere a rozptyle."""
    if mean <= 0:
        return (0.0 if x > 0 else 1.0), 1.0
    le = sum(math.exp(_log_pmf(k, mean, var)) for k in range(0, x + 1))
    ge = 1.0 - le + math.exp(_log_pmf(x, mean, var))
    return min(1.0, max(0.0, ge)), min(1.0, le)


def sales_verdict(today: float, base_counts: list[float]) -> tuple[str, str]:
    """Nákupy dnes do hodiny oproti tým istým hodinám bežných dní (počty po dňoch). ŤAHÁ / SLABŠIE len mimo
    pásma náhody, BEŽNE v ňom, NEROZHODNÉ pri malom objeme (pod MIN_BUY nákupov bežne do tej hodiny)."""
    n = len(base_counts)
    mean = sum(base_counts) / n if n else 0.0
    var = sum((c - mean) ** 2 for c in base_counts) / (n - 1) if n > 1 else mean
    if mean < MIN_BUY:
        return "NEROZHODNÉ", (f"bežne do tejto hodiny len {sk_num(mean, 1)} nákupu: dnešok sa od náhody nedá "
                              f"odlíšiť, rozhodnú celé dni a objednávky u klienta")
    x = int(round(today))
    ge, le = count_tails(x, mean, var)
    head = f"{x} nákupov oproti bežným {sk_num(mean, 1)} ({(today / mean - 1) * 100:+.0f} %)"
    if x > mean and ge < SALES_ALPHA:
        return "ŤAHÁ", f"{head}; bežný deň by toľko mal len s pravdepodobnosťou {ge * 100:.1f} %"
    if x < mean and le < SALES_ALPHA:
        return "SLABŠIE", f"{head}; bežný deň by tak málo mal len s pravdepodobnosťou {le * 100:.1f} %"
    return "BEŽNE", f"{head}; v pásme bežného kolísania"


def project_day(value: float, share: float | None) -> float | None:
    """Odhad za celý deň z hodnoty do hodiny a bežného podielu dňa do nej. Pod 15 % dňa (ráno) sa neodhaduje."""
    if not share or share < 0.15:
        return None
    return value / share


def cumulative_curve(hourly: dict[int, float]) -> dict[int, float]:
    """Hodina → podiel denného súčtu pred ňou (0 pri hodine 0, 1 pri hodine 24)."""
    total = sum(hourly.values())
    out, acc = {}, 0.0
    for h in range(25):
        out[h] = acc / total if total else 0.0
        acc += hourly.get(h, 0.0)
    return out


def budget_exhaust_hour(spent: float, budget: float, curve: dict[int, float], cutoff: int) -> int | None:
    """Hodina, okolo ktorej kampaň pri dnešnom tempe minie denný rozpočet. `curve` z cumulative_curve (bežná krivka
    útraty kampane), `cutoff` = prvá neúplná hodina. Už minutý = `cutoff`. None, keď do polnoci nemine alebo sa
    to nedá odhadnúť (pred 10 % bežnej dennej útraty)."""
    if budget <= 0:
        return None
    if spent >= budget:
        return cutoff
    share = curve.get(cutoff)
    if not share or share < 0.10:
        return None
    projected = spent / share
    for h in range(cutoff + 1, 25):
        if projected * curve.get(h, 1.0) >= budget:
            return h
    return None


def base_days(today: date, start: date) -> list[date]:
    """Bežné dni na porovnanie: CURVE_DAYS dní pred začiatkom akcie (pred dneškom, keď akcia ešte nezačala),
    aby do „bežne“ nepadli predošlé dni tej istej akcie."""
    ref = min(today, start)
    return [ref - timedelta(days=i) for i in range(CURVE_DAYS, 0, -1)]


def aligned_last_year(today: date, start: date, ly: tuple[date, date] | None) -> date | None:
    """Deň vlaňajšej akcie s rovnakým poradím ako dnešný deň akcie (prvý s prvým). None mimo okna."""
    if not ly or today < start:
        return None
    d = ly[0] + timedelta(days=(today - start).days)
    return d if d <= ly[1] else None


def cpc_note(t_clicks: float, t_cost: float, r_clicks: float, r_cost: float, label: str) -> str | None:
    """CPC rastie a kliky nie = ďalšie peniaze už len zdražujú (playbook, krok 3)."""
    if not (t_clicks and r_clicks):
        return None
    cpc_t, cpc_r = t_cost / t_clicks, r_cost / r_clicks
    if cpc_t >= cpc_r * (1 + CPC_UP) and t_clicks <= r_clicks * (1 + CLICKS_FLAT):
        return (f"CPC {sk_num(cpc_t, 2)} oproti {sk_num(cpc_r, 2)} ({label}) pri klikoch {t_clicks:.0f} oproti "
                f"{r_clicks:.0f}: ďalšie peniaze už len zdražujú kliky, rozpočet ani úpravu nepridávaj")
    return None


# ---------- čítanie ----------

def sale_math(margin: float, discount: float, share: float = 1.0, divisor: float = 1.0,
              sale_margin: float | None = None) -> dict:
    """Čo zľava spraví s maržou (podiely 0–1). `share` = podiel zľavnených produktov na tržbách, `divisor` = DPH ÷
    (1 − vratky), `sale_margin` = marža zľavnených produktov po zľave od klienta, inak (marža − zľava) ÷ (1 − zľava).

    keep      – koľko z dnešnej hodnoty ostane pri rovnakých objednávkach
    margin    – marža celého mixu po zľave
    breakeven – ROAS, pri ktorom je zisk po reklame nula (None pri nulovej alebo zápornej marži)
    more      – o koľko viac objednávok treba na rovnaký hrubý zisk (None, ak ho nevráti žiadny objem)"""
    item = sale_margin if sale_margin is not None else (margin - discount) / (1 - discount)
    keep = 1 - share * discount
    gross = (1 - share) * margin + share * (1 - discount) * item      # hrubý zisk na 1 € dnešných tržieb
    blended = gross / keep
    return {"keep": keep, "item_margin": item, "margin": blended, "breakeven": divisor / blended if blended > 0 else None,
            "more": margin / gross - 1 if gross > 0 else None}


def sale_verdict(roas: float | None, target: float | None, s: dict) -> str:
    """Čo s cieľom kampane počas zľavy. Cieľ je priemer, preto spodná hranica nie je odporúčaná hodnota."""
    be = s["breakeven"]
    if be is None:
        return "pri tejto zľave sa na objednávke nezarába ani bez reklamy; reklamu nepridávať"
    if target and target < be:
        return f"cieľ je pod bodom zvratu pri zľave; na akciu ho zvýšiť aspoň na {be * 100:.0f} %"
    if roas is None:
        return "bez konverzií, nehodnotí sa"
    if roas * s["keep"] < be:
        return "odhad je pod bodom zvratu: cieľ neznižovať, rozpočet nepridávať, kým miera konverzie nestúpne"
    if not target:
        return f"nad bodom zvratu; bez cieľa sledovať ROAS od začiatku akcie oproti {be * 100:.0f} %"
    if target > roas * s["keep"]:
        return f"priestor je: odhad nedosiahne dnešný cieľ, znížiť sa dá najviac na {be * 100:.0f} %, radšej s rezervou"
    return f"cieľ nechať (znižovať najviac na {be * 100:.0f} %); ak kampaň míňa celý rozpočet, skôr rozpočet"


def print_sale(ga, cid: str, camps: dict, minfo: dict, s: dict, discount: float, share: float, yday: date) -> None:
    """Časť 8 fázy pred."""
    end = yday - timedelta(days=SALE_LAG_DAYS)
    start = end - timedelta(days=29)
    print(f"\n## 8. Zľava {discount * 100:.0f} % a bod zvratu\n")
    print(sale_summary(minfo, s, share))
    now = fetch_roas(ga, cid, start, end)
    print(f"\n| Kampaň | ROAS {start.day}. {start.month}. – {end.day}. {end.month}. | Odhad so zľavou | Cieľ | Čo s tým |\n|---|---:|---:|---:|---|")
    for k, c in camps.items():
        cost, value = now.get(k, (0.0, 0.0))
        if not cost:
            continue
        roas = value / cost if value else None
        target = c["target"] if c.get("target_kind") == "roas" else None
        print(f"| {cell(c['name'])} | {pct(roas)} | {pct(roas * s['keep'] if roas else None)} | {pct(target)} | "
              f"{sale_verdict(roas, target, s)} |")
    print("\nOdhad = rovnaké objednávky a kliky, len nižšia cena; akcia mieru konverzie zvyčajne zdvihne, preto je opatrný. "
          "Platí pre kampane, ktoré nesú zľavnené produkty. Bod zvratu je hranica, nie cieľ: krok cieľa je aj na akciu najviac "
          "20 %, potom sa vracia späť. Verdikt nie je pokyn: rozpočet a Promotion mode rieši časť 0 a 1. "
          "**Pravidlo zastavenia zapíš pred akciou:** ROAS od jej začiatku oproti bodu zvratu, kto ho denne pozrie a čo urobí "
          "(`--phase den --discount`).")


def sale_summary(minfo: dict, s: dict, share: float) -> str:
    """Marža pred a po zľave, bod zvratu a potrebný nárast objednávok."""
    if s["breakeven"] is None:
        return (f"Marža {minfo['margin'] * 100:.0f} % klesne na {s['margin'] * 100:.0f} %: na objednávke sa nezarobí nič ani bez "
                "reklamy. Over s klientom, či časť zľavy nehradí dodávateľ (`--sale-margin`).")
    return (f"Marža {minfo['margin'] * 100:.0f} % → **{s['margin'] * 100:.0f} %**"
            + (f" (zľavnené produkty {s['item_margin'] * 100:.0f} %, tvoria {share * 100:.0f} % tržieb)" if share < 1 else "")
            + f". Bod zvratu ROAS {minfo['vat'] / minfo['margin'] * 100:.0f} % → **{s['breakeven'] * 100:.0f} %**"
            + returns_text(minfo) + f". Na rovnaký hrubý zisk treba o **{s['more'] * 100:.0f} % viac objednávok**.")


def print_sale_day(ga, cid: str, camps: dict[str, str], minfo: dict, s: dict, share: float, start: date, end: date,
                   yday: date) -> None:
    """ROAS od začiatku akcie (najviac po jej koniec) oproti bodu zvratu pri zľave (fáza den). Len kampane z `camps`:
    účet môže mať aj kampane iného klienta."""
    print("\n## Zľava: ROAS od začiatku akcie\n")
    print(sale_summary(minfo, s, share))
    if yday < start:
        print("\nAkcia beží prvý deň, porovnanie bude od zajtra.")
        return
    last, settled = min(yday, end), min(yday - timedelta(days=SALE_FRESH_DAYS), end)
    rows = {k: v for k, v in fetch_roas(ga, cid, start, last).items() if k in camps and v[0]}
    if not rows:
        print("\nKampane od začiatku akcie nemajú náklady.")
        return
    early = {k: v for k, v in fetch_roas(ga, cid, start, settled).items() if k in camps} if settled >= start else {}

    def state(now: tuple[float, float] | None) -> str:
        if s["breakeven"] is None or not now or not now[0]:
            return "—"
        return "nad ním" if now[1] / now[0] >= s["breakeven"] else "**pod ním**"

    def line(name: str, now: tuple[float, float], before: tuple[float, float] | None) -> None:
        print(f"| {name} | {sk_num(now[0])} | {pct(now[1] / now[0])} | {state(now)} | "
              f"{pct(before[1] / before[0] if before and before[0] else None)} | {state(before)} |")

    def total(part: dict) -> tuple[float, float]:
        return sum(v[0] for v in part.values()), sum(v[1] for v in part.values())

    until = f"po {settled.day}. {settled.month}." if early else "zatiaľ niet"
    print(f"\n| Kampaň | Náklady {start.day}. {start.month}. – {last.day}. {last.month}. | ROAS | Oproti bodu zvratu | "
          f"ROAS bez posledných {SALE_FRESH_DAYS} dní ({until}) | Oproti bodu zvratu |\n|---|---:|---:|---|---:|---|")
    for k, now in sorted(rows.items(), key=lambda x: -x[1][0]):
        line(cell(camps[k]), now, early.get(k))
    if len(rows) > 1:
        line("**Spolu**", total(rows), total(early))
    print("\nKonverzie posledných dní ešte dobiehajú, skutočný ROAS bude vyšší. Pri pár objednávkach na kampaň rozhoduj podľa "
          f"riadku Spolu. Keď je pod bodom zvratu aj bez posledných {SALE_FRESH_DAYS} dní: vrátiť rozpočet alebo zvýšiť cieľ (návrh "
          "na schválenie).")


def fetch_roas(ga, customer_id: str, start: date, end: date) -> dict[str, tuple[float, float]]:
    """Kampaň → (náklady, hodnota konverzií) za obdobie."""
    return {str(r.campaign.id): (r.metrics.cost_micros / 1e6, r.metrics.conversions_value)
            for r in ga.search(customer_id=customer_id, query=f"""SELECT campaign.id, metrics.cost_micros,
                 metrics.conversions_value FROM campaign WHERE segments.date BETWEEN '{start}' AND '{end}'
                 AND campaign.status = 'ENABLED' AND campaign.experiment_type = 'BASE'""")}


def fetch_budget_days(ga, customer_id: str, end: date) -> dict[str, list[float]]:
    start = end - timedelta(days=6)
    out: dict[str, list[float]] = defaultdict(list)
    for r in ga.search(customer_id=customer_id, query=f"""SELECT campaign.id, segments.date, metrics.cost_micros FROM campaign
                 WHERE segments.date BETWEEN '{start}' AND '{end}' AND campaign.status = 'ENABLED'"""):
        out[str(r.campaign.id)].append(r.metrics.cost_micros / 1e6)
    return out


def fetch_lost_is(ga, customer_id: str, end: date) -> dict[str, float]:
    start = end - timedelta(days=6)
    out = {}
    for r in ga.search(customer_id=customer_id, query=f"""SELECT campaign.id, metrics.search_budget_lost_impression_share
                 FROM campaign WHERE segments.date BETWEEN '{start}' AND '{end}' AND campaign.status = 'ENABLED'
                 AND campaign.advertising_channel_type IN ('SEARCH', 'SHOPPING')"""):
        out[str(r.campaign.id)] = r.metrics.search_budget_lost_impression_share
    return out


def fetch_cost(ga, customer_id: str, start: date, end: date) -> float:
    return sum(r.metrics.cost_micros / 1e6 for r in ga.search(customer_id=customer_id, query=f"""
        SELECT metrics.cost_micros FROM customer WHERE segments.date BETWEEN '{start}' AND '{end}'"""))


def fetch_promos(ga, customer_id: str) -> list[dict]:
    """Promo podklady pripojené k účtu alebo zapnutým kampaniam."""
    fields = """asset.id, asset.promotion_asset.promotion_target, asset.promotion_asset.occasion,
                asset.promotion_asset.start_date, asset.promotion_asset.end_date,
                asset.promotion_asset.percent_off, asset.promotion_asset.money_amount_off.amount_micros,
                asset.policy_summary.approval_status, asset.policy_summary.review_status"""
    out = []
    for level, query in (
            ("účet", f"SELECT {fields} FROM customer_asset WHERE customer_asset.field_type = 'PROMOTION' "
                     f"AND customer_asset.status = 'ENABLED'"),
            ("kampaň", f"SELECT campaign.name, campaign.status, {fields} FROM campaign_asset WHERE campaign_asset.field_type = 'PROMOTION' "
                       f"AND campaign_asset.status = 'ENABLED' AND campaign.status = 'ENABLED'")):
        for r in ga.search(customer_id=customer_id, query=query):
            p = r.asset.promotion_asset
            out.append({"where": r.campaign.name if level == "kampaň" else "účet", "target": p.promotion_target,
                        "occasion": p.occasion.name, "start": p.start_date or None, "end": p.end_date or None,
                        "issue": review_issue(r.asset.policy_summary.approval_status.name,
                                              r.asset.policy_summary.review_status.name),
                        "off": f"{p.percent_off / 10000:.0f} %" if p.percent_off else
                               (sk_num(p.money_amount_off.amount_micros / 1e6) if p.money_amount_off.amount_micros else "")})
    return out


def fetch_texts(ga, customer_id: str) -> tuple[dict[str, dict], list[dict]]:
    """Kampaň → {"promo_on", "promo_paused", "xmas_on", "channel"}: reklamy RSA a textové podklady skupín PMax.
    Druhá hodnota: texty akcie a vianočné texty, ktoré nie sú schválené (kampaň, čo, stav reklamy, problém)."""
    reviews: list[dict] = []
    out: dict[str, dict] = defaultdict(lambda: {"promo_on": 0, "promo_paused": 0, "xmas_on": 0, "units": 0, "channel": ""})
    for r in ga.search(customer_id=customer_id, query="""SELECT campaign.name, campaign.advertising_channel_type,
                 ad_group_ad.status, ad_group_ad.ad.responsive_search_ad.headlines,
                 ad_group_ad.ad.responsive_search_ad.descriptions, ad_group.name,
                 ad_group_ad.policy_summary.approval_status, ad_group_ad.policy_summary.review_status FROM ad_group_ad
                 WHERE campaign.status = 'ENABLED' AND ad_group.status = 'ENABLED' AND ad_group_ad.status IN ('ENABLED', 'PAUSED')
                 AND ad_group_ad.ad.type = 'RESPONSIVE_SEARCH_AD' AND campaign.experiment_type = 'BASE'"""):
        rsa = r.ad_group_ad.ad.responsive_search_ad
        promo, xmas = text_hits([a.text for a in rsa.headlines] + [a.text for a in rsa.descriptions])
        c = out[r.campaign.name]
        c["channel"] = r.campaign.advertising_channel_type.name
        on = r.ad_group_ad.status.name == "ENABLED"
        c["units"] += on
        c["promo_on" if on else "promo_paused"] += promo
        c["xmas_on"] += xmas and on
        issue = review_issue(r.ad_group_ad.policy_summary.approval_status.name,
                             r.ad_group_ad.policy_summary.review_status.name)
        if (promo or xmas) and issue:
            reviews.append({"campaign": r.campaign.name, "what": f"reklama RSA v {r.ad_group.name}",
                            "kind": "akcia" if promo else "Vianoce", "on": on, "issue": issue})
    groups: dict[tuple[str, str], dict] = {}
    for r in ga.search(customer_id=customer_id, query="""SELECT campaign.name, asset_group.name, asset_group.status,
                 asset_group_asset.status, asset.text_asset.text, asset_group_asset.policy_summary.approval_status,
                 asset_group_asset.policy_summary.review_status FROM asset_group_asset
                 WHERE campaign.status = 'ENABLED' AND asset_group.status IN ('ENABLED', 'PAUSED')
                 AND asset_group_asset.status IN ('ENABLED', 'PAUSED')
                 AND asset_group_asset.field_type IN ('HEADLINE', 'LONG_HEADLINE', 'DESCRIPTION')"""):
        g = groups.setdefault((r.campaign.name, r.asset_group.name), {"texts_on": [], "texts_paused": [],
                                                                       "on": r.asset_group.status.name == "ENABLED"})
        live = g["on"] and r.asset_group_asset.status.name == "ENABLED"
        g["texts_on" if live else "texts_paused"].append(r.asset.text_asset.text)
        promo, xmas = text_hits([r.asset.text_asset.text])
        issue = review_issue(r.asset_group_asset.policy_summary.approval_status.name,
                             r.asset_group_asset.policy_summary.review_status.name)
        if (promo or xmas) and issue:
            reviews.append({"campaign": r.campaign.name, "what": f"text „{r.asset.text_asset.text}“ v {r.asset_group.name}",
                            "kind": "akcia" if promo else "Vianoce", "on": live, "issue": issue})
    for (camp, _), g in groups.items():
        c = out[camp]
        c["channel"] = "PERFORMANCE_MAX"
        c["units"] += g["on"]
        p_on, x_on = text_hits(g["texts_on"])
        p_off, _ = text_hits(g["texts_paused"])
        c["promo_on"] += p_on
        c["promo_paused"] += p_off and not p_on
        c["xmas_on"] += x_on
    return dict(out), reviews


def fetch_structure_changes(ga, customer_id: str, since: date, until: date) -> list[dict]:
    """Nové a odstránené kampane a skupiny od `since` (fáza pred: v Q4 nové štruktúry nezakladať)."""
    query = f"""SELECT change_event.change_date_time, change_event.change_resource_type,
                change_event.resource_change_operation, change_event.user_email, campaign.name
                FROM change_event
                WHERE change_event.change_date_time >= '{since} 00:00:00' AND change_event.change_date_time <= '{until} 23:59:59'
                  AND change_event.change_resource_type IN ('CAMPAIGN', 'AD_GROUP')
                  AND change_event.resource_change_operation IN ('CREATE', 'REMOVE')
                ORDER BY change_event.change_date_time DESC LIMIT 200"""
    return [{"when": r.change_event.change_date_time[:16], "type": r.change_event.change_resource_type.name,
             "op": r.change_event.resource_change_operation.name, "who": r.change_event.user_email,
             "campaign": r.campaign.name} for r in ga.search(customer_id=customer_id, query=query)]


def fetch_ads_purchases(ga, customer_id: str, start: date, end: date) -> dict[str, dict]:
    """Nákupná akcia → {"primary": bool, "hours": {(deň, hodina): konverzie}}: akcie kategórie Nákup, všetky konverzie
    podľa času konverzie."""
    out: dict[str, dict] = {}
    for r in ga.search(customer_id=customer_id, query="""SELECT conversion_action.name, conversion_action.primary_for_goal
                 FROM conversion_action WHERE conversion_action.category = 'PURCHASE' AND conversion_action.status = 'ENABLED'"""):
        out[r.conversion_action.name] = {"primary": r.conversion_action.primary_for_goal, "hours": defaultdict(float)}
    for r in ga.search(customer_id=customer_id, query=f"""SELECT segments.date, segments.hour, segments.conversion_action_name,
                 segments.conversion_action_category,
                 metrics.all_conversions_by_conversion_date FROM customer
                 WHERE segments.date BETWEEN '{start}' AND '{end}' AND segments.conversion_action_category = 'PURCHASE'"""):
        a = out.setdefault(r.segments.conversion_action_name, {"primary": False, "hours": defaultdict(float)})
        a["hours"][(r.segments.date, r.segments.hour)] += r.metrics.all_conversions_by_conversion_date
    return out


def fetch_ga4_sales(property_id: str, start: date, end: date, paid: bool = False) -> dict[tuple[str, int], dict]:
    """(deň, hodina) → {"sessions" (zapojené relácie), "buy" (nákupy), "rev" (tržby)} v GA4; `paid` = len google / cpc.
    Zapojené relácie, lebo všetky nafukujú roboty (zapojená môže byť len malá časť všetkých)."""
    rows = ga4_report(property_id, start.isoformat(), end.isoformat(), ["date", "hour"],
                      ["engagedSessions", "ecommercePurchases", "purchaseRevenue"],
                      equals={"sessionSourceMedium": PAID_SOURCE} if paid else None)
    return {(f"{d[:4]}-{d[4:6]}-{d[6:]}", int(h)): {"sessions": float(s), "buy": float(b), "rev": float(v)}
            for d, h, s, b, v in rows}


def metric(sales: dict[tuple[str, int], dict], key: str) -> dict[tuple[str, int], float]:
    """Jedna metrika z fetch_ga4_sales ako séria (deň, hodina) → hodnota."""
    return {k: v[key] for k, v in sales.items()}


def fetch_ga4_items(property_id: str, start: date, end: date) -> dict[str, dict[str, tuple[float, float]]]:
    """Deň → produkt → (tržby, kusy) v GA4."""
    out: dict[str, dict[str, tuple[float, float]]] = defaultdict(dict)
    for d, name, rev, qty in ga4_report(property_id, start.isoformat(), end.isoformat(), ["date", "itemName"],
                                        ["itemRevenue", "itemsPurchased"]):
        out[f"{d[:4]}-{d[4:6]}-{d[6:]}"][name] = (float(rev), float(qty))
    return out


def fetch_ads_hours(ga, customer_id: str, start: date, end: date) -> dict[str, dict]:
    """Kampaň → {"name", "cost": {(deň, hodina): útrata}, "clicks": {…}} z Google Ads (útrata je takmer hneď)."""
    out: dict[str, dict] = {}
    for r in ga.search(customer_id=customer_id, query=f"""SELECT campaign.id, campaign.name, segments.date, segments.hour,
                 metrics.cost_micros, metrics.clicks FROM campaign
                 WHERE segments.date BETWEEN '{start}' AND '{end}' AND metrics.impressions > 0"""):
        c = out.setdefault(str(r.campaign.id), {"name": r.campaign.name, "cost": {}, "clicks": {}})
        key = (r.segments.date, r.segments.hour)
        c["cost"][key] = r.metrics.cost_micros / 1e6
        c["clicks"][key] = float(r.metrics.clicks)
    return out


# ---------- výpis ----------

def print_reviews(reviews: list[dict], promos: list[dict], start: date, end: date, today: date) -> None:
    """Texty akcie, vianočné texty a promo podklady, ktoré nie sú schválené."""
    items = [f"- {cell(r['campaign'])}: {r['what']} ({'text akcie' if r['kind'] == 'akcia' else 'vianočný text'}, "
             f"{'zapnuté' if r['on'] else 'pozastavené'}): **{r['issue']}**" for r in reviews]
    items += [f"- {cell(p['where'])}: promo podklad {p['target']} {p['off']}: **{p['issue']}**"
              for p in promos if p.get("issue") and promo_covers(p, start, end)]
    deadline = start - timedelta(days=APPROVAL_LEAD_DAYS)
    print("\n### Schválenie textov a promo podkladov\n")
    if not items:
        print("Texty akcie, vianočné texty a promo podklady sú schválené.")
        return
    print("\n".join(items))
    print(f"\nZamietnuté opraviť, v kontrole sledovať. Schválené majú byť do {deadline.strftime('%-d. %-m.')} "
          f"(3 dni pred akciou): kontrola trvá väčšinou do pracovného dňa, pred akciou dlhšie"
          + (" — termín už prešiel, rieš hneď." if today > deadline else "."))


def pct(x: float | None) -> str:
    return "–" if x is None else f"{x * 100:.1f} %".replace(".", ",")


def money(x: float | None, currency: str) -> str:
    return "–" if x is None else f"{sk_num(x)} {currency}"


def sales_section(ga, cid: str, prop: str | None, sales: dict, ga_cutoff: int | None, now: datetime, start: date,
                  last_year: tuple[date, date] | None, items_re: re.Pattern | None) -> None:
    """Časť 2 fázy `den`: ťahá akcia? Predaj v GA4 do poslednej celej hodiny oproti bežným dňom, minulému týždňu
    a vlaňajšiemu dňu akcie, odhad za deň, podiel Google Ads, útrata a rozpočty v Ads, produkty."""
    today = now.date()
    days = base_days(today, start)
    wk = today - timedelta(days=7)
    ly_day = aligned_last_year(today, start, last_year)
    currency = next(iter(ga.search(customer_id=cid, query="SELECT customer.currency_code FROM customer"))).customer.currency_code
    ads = fetch_ads_hours(ga, cid, days[0], today)
    cost, clicks = defaultdict(float), defaultdict(float)
    for c in ads.values():
        for k, v in c["cost"].items():
            cost[k] += v
        for k, v in c["clicks"].items():
            clicks[k] += v
    print("\n## 2. Ťahá akcia?\n")
    if last_year and not ly_day:
        print(f"Dnešok nemá vo vlaňajšej akcii {last_year[0]} – {last_year[1]} deň s rovnakým poradím, porovnanie s ňou "
              f"vynechané.\n")
    level = None

    # --- GA4: predaj ---
    if not prop:
        print("Bez `ga4_property` v daily-check-config.json sa predaj dnes nedá posúdiť (konverzie v Ads dobiehajú "
              "4–8 h). Nižšie len útrata a rozpočty v Ads.\n")
    elif ga_cutoff is None or ga_cutoff == 0:
        print("GA4 za dnešok ešte nemá celú hodinu (oneskorenie býva 3–4 h). Spusti znova popoludní.\n")
    else:
        cut = ga_cutoff
        paid = fetch_ga4_sales(prop, days[0], today, paid=True)
        ly_all = fetch_ga4_sales(prop, ly_day, ly_day) if ly_day else {}
        ly_paid = fetch_ga4_sales(prop, ly_day, ly_day, paid=True) if ly_day else {}
        buy, rev, sess = metric(sales, "buy"), metric(sales, "rev"), metric(sales, "sessions")
        pbuy, prev = metric(paid, "buy"), metric(paid, "rev")

        def col(series, day_list):
            return avg_upto(series, day_list, cut)

        cols = [("Dnes", [today], buy, rev, sess, pbuy, prev),
                (f"Minulý týždeň ({wk.strftime('%-d. %-m.')})", [wk], buy, rev, sess, pbuy, prev),
                (f"Priemer {CURVE_DAYS} dní", days, buy, rev, sess, pbuy, prev)]
        if ly_day:
            cols.append((f"Vlani deň akcie ({ly_day.strftime('%-d. %-m. %Y')})", [ly_day], metric(ly_all, "buy"),
                         metric(ly_all, "rev"), metric(ly_all, "sessions"), metric(ly_paid, "buy"), metric(ly_paid, "rev")))
        vals = []
        for label, dl, b, r, s, pb, pr_ in cols:
            vb, vr, vs, vpb, vpr = col(b, dl), col(r, dl), col(s, dl), col(pb, dl), col(pr_, dl)
            vals.append({"label": label, "buy": vb, "rev": vr, "aov": vr / vb if vb else None,
                         "cr": vb / vs if vs else None, "pbuy": vpb, "prev": vpr, "pshare": vpb / vb if vb else None})
        print(f"GA4 od polnoci do {cut}:00 (posledná hodina v GA4 je neúplná, dáta meškajú 3–4 h), rovnaké hodiny "
              f"v porovnávaných dňoch. Bežné dni: {days[0].strftime('%-d. %-m.')} – {days[-1].strftime('%-d. %-m.')} "
              f"(pred akciou; ak v nich bola iná akcia, „bežne“ je vyššie).\n")
        print("| | " + " | ".join(v["label"] for v in vals) + " |")
        print("|---|" + "---:|" * len(vals))
        print("| Nákupy | " + " | ".join(sk_num(v["buy"], 1 if i else 0) for i, v in enumerate(vals)) + " |")
        print("| Tržby | " + " | ".join(money(v["rev"], currency) for v in vals) + " |")
        print("| Priemerná objednávka | " + " | ".join(money(v["aov"], currency) for v in vals) + " |")
        print("| Miera konverzie (nákupy / zapojené relácie) | " + " | ".join(pct(v["cr"]) for v in vals) + " |")
        print(f"| Nákupy z Google Ads ({PAID_SOURCE}) | " + " | ".join(sk_num(v["pbuy"], 1 if i else 0)
                                                               for i, v in enumerate(vals)) + " |")
        print("| Podiel Google Ads na nákupoch | " + " | ".join(pct(v["pshare"]) for v in vals) + " |")

        level, text = sales_verdict(vals[0]["buy"], [upto(buy, d, cut) for d in days])
        print(f"\n**{level}** (oproti bežným dňom, z počtu nákupov; tržby len opis, jedna veľká objednávka ich otočí): {text}.")
        if ly_day and vals[-1]["buy"]:
            print(f"Oproti vlaňajšiemu dňu akcie do tej istej hodiny: {vals[0]['buy']:.0f} oproti {vals[-1]['buy']:.0f} "
                  f"nákupom ({(vals[0]['buy'] / vals[-1]['buy'] - 1) * 100:+.0f} %).")

        # odhad za deň: krivka vlaňajšieho dňa akcie, keď mal dosť nákupov (deň akcie má inú špičku), inak 28 dní
        ly_buy = metric(ly_all, "buy")
        if ly_day and sum(ly_buy.values()) >= MIN_CURVE_BUY:
            share, src = day_share(ly_buy, [ly_day], cut), "vlaňajšieho dňa akcie"
        else:
            share, src = day_share(buy, days, cut), f"{CURVE_DAYS} bežných dní"
        pb, pr2 = project_day(vals[0]["buy"], share), project_day(vals[0]["rev"], share)
        if pb is not None:
            print(f"Odhad za celý deň: ~{sk_num(pb)} nákupov, ~{money(pr2, currency)} (do {cut}:00 padne podľa "
                  f"{src} {pct(share)} nákupov dňa). Orientačne: deň akcie môže mať inú špičku než bežný deň.")
        else:
            print(f"Odhad za celý deň zatiaľ nie (do {cut}:00 padne bežne len {pct(share)} nákupov dňa).")

        # skorý ukazovateľ: tržby GA4 z google / cpc na 1 € útraty v Ads do tej istej hodiny
        t_cost, b_cost = upto(cost, today, cut), sum(upto(cost, d, cut) for d in days)
        b_prev = sum(upto(prev, d, cut) for d in days)
        if t_cost and b_cost:
            print(f"Tržby GA4 z {PAID_SOURCE} na 1 {currency} útraty v Ads do {cut}:00: dnes {sk_num(vals[0]['prev'] / t_cost, 2)}, "
                  f"bežne {sk_num(b_prev / b_cost, 2)}. Nie je to ROAS v Ads (GA4 pripisuje poslednému kliku a nákup "
                  f"dňu nákupu), len skorý smer.")

    # --- Google Ads: útrata, kliky, rozpočty ---
    cut_ads = now.hour      # Ads má útratu takmer hneď, neúplná je len práve bežiaca hodina
    print(f"\n### Google Ads do {cut_ads}:00\n")
    t = (upto(clicks, today, cut_ads), upto(cost, today, cut_ads))
    refs = [(f"minulý týždeň {wk.strftime('%-d. %-m.')}", upto(clicks, wk, cut_ads), upto(cost, wk, cut_ads)),
            (f"priemer {CURVE_DAYS} dní", avg_upto(clicks, days, cut_ads), avg_upto(cost, days, cut_ads))]
    if ly_day:
        ly_ads = fetch_ads_hours(ga, cid, ly_day, ly_day)
        lc, lk = defaultdict(float), defaultdict(float)
        for c in ly_ads.values():
            for k, v in c["cost"].items():
                lc[k] += v
            for k, v in c["clicks"].items():
                lk[k] += v
        refs.append((f"vlani deň akcie {ly_day.strftime('%-d. %-m. %Y')}", upto(lk, ly_day, cut_ads), upto(lc, ly_day, cut_ads)))
    print("| | Kliky | Útrata | CPC |")
    print("|---|---:|---:|---:|")
    print(f"| Dnes | {t[0]:.0f} | {money(t[1], currency)} | {sk_num(t[1] / t[0], 2) if t[0] else '–'} |")
    for label, k, c in refs:
        print(f"| {label.capitalize()} | {sk_num(k)} | {money(c, currency)} | {sk_num(c / k, 2) if k else '–'} |")
    # Oproti vlaňajšku sa neupozorňuje: CPC medziročne rastie aj bez akcie.
    notes = [n for n in (cpc_note(t[0], t[1], k, c, label) for label, k, c in refs if not label.startswith("vlani"))
             if n]
    for n in notes:
        print(f"\n- **Pozor:** {n}.")

    # rozpočty: kampane (alebo zdieľané rozpočty), ktoré pri dnešnom tempe minú rozpočet pred polnocou
    camps = fetch_campaigns(ga, cid, None)
    groups: dict[str, dict] = {}
    for k, c in camps.items():
        g = groups.setdefault(c["budget_resource"], {"names": [], "budget": c["budget"], "shared": c["shared"],
                                                     "ids": [], "total": bool(c.get("budget_total"))})
        g["names"].append(c["name"])
        g["ids"].append(k)
    acct_hourly = defaultdict(float)
    for (d, h), v in cost.items():
        if d != today.isoformat():
            acct_hourly[h] += v
    acct_curve = cumulative_curve(acct_hourly)
    rows = []
    for g in groups.values():
        hourly, spent, active_days = defaultdict(float), 0.0, set()
        for k in g["ids"]:
            for (d, h), v in ads.get(k, {}).get("cost", {}).items():
                if d == today.isoformat():
                    spent += v if h < cut_ads else 0.0
                elif v:
                    hourly[h] += v
                    active_days.add(d)
        if not spent:
            continue
        curve = cumulative_curve(hourly) if len(active_days) >= 14 else acct_curve
        hour = budget_exhaust_hour(spent, g["budget"], curve, cut_ads)
        proj = project_day(spent, curve.get(cut_ads))
        rows.append((spent, g, hour, proj))
    if rows:
        print(f"\n| Kampaň (rozpočet) | Útrata dnes | Denný rozpočet | Odhad za deň | Minie rozpočet okolo |")
        print("|---|---:|---:|---:|---|")
        for spent, g, hour, proj in sorted(rows, key=lambda x: -x[0]):
            name = ", ".join(g["names"]) + (" (zdieľaný)" if g["shared"] else "") + (" (celkový rozpočet)" if g["total"] else "")
            print(f"| {cell(name)} | {money(spent, currency)} | {money(g['budget'], currency)} | {money(proj, currency)} | "
                  f"{'–' if hour is None else 'už minutý' if hour <= cut_ads else 'okolo polnoci' if hour >= 24 else f'{hour}:00'} |")
        early = [g for _, g, hour, _ in rows if hour is not None and hour < 20]
        if early:
            print(f"\nRozpočet pred 20:00 minie: {', '.join(', '.join(g['names']) for g in early)}. Google smie v deň "
                  f"minúť až 2× denný rozpočet, večer však kampaň pôjde s brzdou alebo dobehne na úkor iných dní.")

    # --- produkty ---
    if prop and ga_cutoff:
        items = fetch_ga4_items(prop, days[0], today)
        base_items: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0])
        for d in days:
            for name, (r, q) in items.get(d.isoformat(), {}).items():
                base_items[name][0] += r / len(days)
                base_items[name][1] += q / len(days)
        today_items = items.get(today.isoformat(), {})
        if today_items:
            print(f"\n### Produkty dnes (GA4, zatiaľ; bežne = priemer za celý deň z bežných dní)\n")
            print("| Produkt | Kusy dnes | Tržby dnes | Kusy bežne za deň |")
            print("|---|---:|---:|---:|")
            for name, (r, q) in sorted(today_items.items(), key=lambda x: -x[1][0])[:TOP_ITEMS]:
                print(f"| {cell(name[:80])} | {q:.0f} | {money(r, currency)} | {sk_num(base_items.get(name, [0, 0])[1], 1)} |")
            if items_re:
                tq = sum(q for n, (_, q) in today_items.items() if items_re.search(n))
                bq = sum(v[1] for n, v in base_items.items() if items_re.search(n))
                print(f"\nProdukty podľa `--items` ({items_re.pattern}): dnes {tq:.0f} ks, bežne {sk_num(bq, 1)} ks za celý deň.")

    # --- čo z toho ---
    print("\n### Čo z toho (playbook `akcia-skill.md`, krok 3)\n")
    if level == "ŤAHÁ":
        print("- Akcia predáva nad bežný deň. Kampaň, ktorá minie rozpočet pred večerom a nemá upozornenie na CPC, je "
              "kandidát na +10–20 % rozpočtu (návrh na schválenie, zápis cez `ads_write.py`). Ku koncu akcie pridávaj menej.")
    elif level == "SLABŠIE":
        print("- Najprv časť 1 (meria sa nákup?). Potom podiel Google Ads: klesli len nákupy z google / cpc → kampane "
              "(minutý rozpočet, CPC, schválenie textov); klesli všetky zdroje → akcia, web alebo pokladňa, nie reklama.")
    else:
        print("- Po hodinách nič nemeň, rozhoduj po celých dňoch.")
    print("- Kampane nebrzdi podľa ranného ROAS v Ads: konverzie dobiehajú 4–8 h.")


def day_check(ga, cid: str, account: dict, promos: list[dict], reviews: list[dict], start: date, end: date,
              last_year: tuple[date, date] | None = None, items_re: re.Pattern | None = None) -> int:
    """Fáza `den`: meria sa v deň akcie nákup, ťahá akcia a sú texty schválené?"""
    now = datetime.now()
    today = now.date()
    base = [today - timedelta(days=i) for i in range(BASE_DAYS, 0, -1)]
    if not (start <= today <= end):
        print(f"Pozor: dnes ({today}) nie je v okne akcie {start} – {end}; kontrola beží aj tak.\n")
    prop = account.get("ga4_property")
    prop = str(prop) if prop else None
    actions = fetch_ads_purchases(ga, cid, base[0], today)
    primary = {n: a for n, a in actions.items() if a["primary"]} or actions
    ads_all: dict[tuple[str, int], float] = defaultdict(float)
    for a in primary.values():
        for k, v in a["hours"].items():
            ads_all[k] += v
    print("## 1. Meria sa nákup?\n")
    sales: dict = {}
    ga_cutoff = None
    if prop:
        sales = fetch_ga4_sales(prop, min(base[0], base_days(today, start)[0]), today)
        today_hours = [h for d, h in sales if d == today.isoformat()]
        ga_cutoff = max(today_hours) if today_hours else None   # posledná hodina v GA4 je neúplná
        cutoff = ga_cutoff if ga_cutoff is not None else now.hour
        sess, buy = metric(sales, "sessions"), metric(sales, "buy")
        t = {"sessions": upto(sess, today, cutoff), "ga4_buy": upto(buy, today, cutoff), "ads_buy": upto(ads_all, today, cutoff)}
        w = {"sessions": avg_upto(sess, base, cutoff), "ga4_buy": avg_upto(buy, base, cutoff),
             "ads_buy": avg_upto(ads_all, base, cutoff)}
    else:
        cutoff = now.hour
        t = {"sessions": None, "ga4_buy": None, "ads_buy": upto(ads_all, today, cutoff)}
        w = {"sessions": None, "ga4_buy": None, "ads_buy": avg_upto(ads_all, base, cutoff)}
    print(f"Od polnoci do {cutoff}:00, dnes oproti priemeru {BASE_DAYS} predošlých dní do tej istej hodiny.\n")
    print("| | Dnes | Priemer 7 dní |")
    print("|---|---:|---:|")
    if prop:
        print(f"| Zapojené relácie GA4 | {t['sessions']:.0f} | {w['sessions']:.0f} |")
        print(f"| Nákupy GA4 | {t['ga4_buy']:.0f} | {sk_num(w['ga4_buy'], 1)} |")
    for n, a in sorted(actions.items(), key=lambda x: not x[1]["primary"]):
        mark = "primárna" if a["primary"] else "sekundárna"
        print(f"| Ads: {cell(n)} ({mark}) | {sk_num(upto(a['hours'], today, cutoff), 1)} | "
              f"{sk_num(avg_upto(a['hours'], base, cutoff), 1)} |")
    if not actions:
        print("| Ads: žiadna zapnutá akcia kategórie Nákup | – | – |")
    print()
    for level, msg in measurement_verdict(t, w, has_actions=bool(actions)):
        print(f"- **{level}**: {msg}")
    if prop:
        rt = dict(ga4_realtime(prop, ["eventName"], ["eventCount"]))
        users = ga4_realtime(prop, [], ["activeUsers"])
        print(f"\nReálny čas GA4 (30 min): {users[0][0] if users else 0} aktívnych používateľov, nákupy "
              f"{rt.get('purchase', '0')}, pridanie do košíka {rt.get('add_to_cart', '0')}, začatie objednávky "
              f"{rt.get('begin_checkout', '0')}.")
    else:
        print("\nÚčet nemá `ga4_property` v daily-check-config.json: bez GA4 len Ads, ktoré dobieha do ~3 h.")
    sales_section(ga, cid, prop, sales, ga_cutoff, now, start, last_year, items_re)
    print("\n## 3. Texty a promo podklady")
    print_reviews(reviews, promos, start, end, today)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Pripravenosť účtu na akciu a návrat po nej (len číta)")
    ap.add_argument("--client", required=True)
    ap.add_argument("--event", required=True, help="akcia OD:DO, napr. 2026-11-27:2026-11-30")
    ap.add_argument("--phase", choices=("pred", "den", "po"), default="pred",
                    help="pred = týždeň pred akciou, den = v deň akcie (meranie, schválenie), po = deň po akcii")
    ap.add_argument("--sba", action="store_true", help="plánuje sa sezónna úprava (strop CPC aspoň 3×)")
    ap.add_argument("--last-year", help="den: vlaňajšia akcia OD:DO na porovnanie dňa s rovnakým poradím, napr. "
                                        "2025-11-28:2025-12-01")
    ap.add_argument("--items", help="den: produkty akcie podľa názvu (regulárny výraz, bez ohľadu na veľkosť písmen)")
    ap.add_argument("--discount", type=float, help="zľava v %%: marža a bod zvratu pri nej (časť 8)")
    ap.add_argument("--sale-share", type=float, default=100, help="podiel zľavnených produktov na tržbách v %%")
    ap.add_argument("--sale-margin", type=float, help="marža zľavnených produktov po zľave v %% od klienta")
    ap.add_argument("--margin", type=float, help="bežná marža v %% (inak pole `margin` účtu)")
    args = ap.parse_args()
    if args.discount is not None and not 0 < args.discount < 95:
        ap.error("--discount je zľava v percentách, napr. 25")
    if not 0 < args.sale_share <= 100:
        ap.error("--sale-share je podiel tržieb v percentách, 1 až 100")
    account = next((a for a in load_accounts() if a["client"] == args.client), None)
    if not account:
        print(f"Klient {args.client} nie je v operations/daily-check-config.json.", file=sys.stderr)
        return 1
    ga = build_client(account["login_customer_id"]).get_service("GoogleAdsService")
    cid, prefix = account["customer_id"], account.get("campaign_prefix")
    start, end = parse_range(args.event)
    today = date.today()
    sale = minfo = None
    if args.discount is not None:
        minfo = margin_setup(account, args.margin)
        if minfo["margin"] is None:
            print("Zľavu bez marže spočítať nejde: opýtaj sa klienta na maržu po zľave (playbook, krok 0) a zadaj --margin, "
                  "alebo doplň pole `margin` účtu. Zvyšok kontroly beží bez nej.\n")
        else:
            sale = sale_math(minfo["margin"], args.discount / 100, args.sale_share / 100, minfo["vat"],
                             args.sale_margin / 100 if args.sale_margin is not None else None)
    yday = today - timedelta(days=1)
    if args.phase == "den":
        print(f"\n# {account.get('name') or args.client} — deň akcie {start} až {end}\n")
        print("Len čítanie. Postup pri náleze: `operations/playbooks/akcia-skill.md`, krok 3.\n")
        texts, reviews = fetch_texts(ga, cid)
        code = day_check(ga, cid, account, fetch_promos(ga, cid), reviews, start, end,
                         last_year=parse_range(args.last_year) if args.last_year else None,
                         items_re=re.compile(args.items, re.I) if args.items else None)
        if sale:
            print_sale_day(ga, cid, {k: c["name"] for k, c in fetch_campaigns(ga, cid, prefix).items()}, minfo, sale,
                           args.sale_share / 100, start, end, yday)
        return code
    currency = next(iter(ga.search(customer_id=cid, query="SELECT customer.currency_code FROM customer"))).customer.currency_code
    camps = fetch_campaigns(ga, cid, prefix)
    portfolios = fetch_portfolios(ga, cid)
    for c in camps.values():
        p = portfolios.get(c["portfolio"]) if c["portfolio"] else None
        if p:
            c.update(portfolio_name=p["name"], cap=p["cap"] or c["cap"])
            if p["target_kind"]:
                c.update(target_kind=p["target_kind"], target=p["target"], target_source="portfólio")

    title = "pripravenosť na akciu" if args.phase == "pred" else "návrat po akcii"
    print(f"\n# {account.get('name') or args.client} — {title} {start} až {end}\n")
    print("Len čítanie. Zmeny navrhni na schválenie (playbook `operations/playbooks/akcia-skill.md`).\n")
    cpc90 = fetch_cpc(ga, cid, yday - timedelta(days=CAP_WINDOW_DAYS - 1), yday)
    texts, reviews = fetch_texts(ga, cid)
    promos = fetch_promos(ga, cid)
    _, adjustments = fetch_set(ga, cid)
    exclusions, _ = fetch_set(ga, cid)

    if args.phase == "pred":
        # 0. Páky na akciu
        print("## 0. Čo sa dá na akciu použiť\n")
        print("| Kampaň | Typ / stratégia | Sezónna úprava | Promotion mode | Inak |")
        print("|---|---|---|---|---|")
        lev = {k: levers(c) for k, c in camps.items()}
        for k, c in camps.items():
            x = lev[k]
            sba_text = "nie" if not x["sba"] else "áno" + (f" ({x['sba_note']})" if x["sba_note"] else "")
            print(f"| {cell(c['name'])} | {c['channel']} / {c['strategy']}{' (portfólio)' if c.get('portfolio') else ''} | "
                  f"{sba_text} | {x['promo']}: {x['why']} | {x['only'] or '—'} |")
        if not any(x["sba"] for x in lev.values()):
            print("\nSezónnu úpravu nemôže dostať žiadna kampaň: výšku z `bidding_events.py season` netreba počítať.")
        if any(x["promo"] == "áno" for x in lev.values()):
            print("\nPromotion mode (3–14 dní, tolerancia ROAS a voliteľne rozpočet navyše, potom sa vráti sám): pri malých "
                  "kampaniach môže ROAS podliezť toleranciu; pri fixnom rozpočte stačí samotná tolerancia 10–15 %. "
                  "Tolerancia 10 % je postrčenie, 20 % má citeľný dopad, 30 % je pre väčšinu plytvanie: začni na 10 %. "
                  "So sezónnou úpravou sa neprekrýva, riziko sa však sčíta: bez skúsenosti s úpravou najprv len "
                  "tolerancia 10–15 %, s ňou obvyklá úprava + tolerancia 10–15 %. Len na kampane s produktmi v akcii.")
            print("\nPodľa pomocníka Googlu (otvorená beta, v účte nemusí byť): nastavenia kampane → „Budget and bidding "
                  "optimization“ → Promotion mode. Tolerancia 5–90 %; so samostatne zapnutou Exploration sa sčíta. "
                  "Počas akcie sa cieľ a rozpočet menia len v paneli Promotion mode; koniec sa dá posunúť do 14 dní. "
                  "Kampaň, ktorá míňa celý rozpočet (časť 1), pridaj aj rozpočet navyše: Exploration pri brzde "
                  "rozpočtu nebeží, samotná tolerancia by nič nespravila.")
            print("\n" + promo_mode_timing(start, end, today))
            print("\nVyhodnotenie: pár porovnateľných kampaní (alebo jednu krajinu) nechaj bez Promotion mode ako "
                  "kontrolu a zapíš to do logu. Či zabrala tolerancia, ukáže v rozhraní report stratégie ponúk, "
                  "„Traffic diversity“: jedinečné kategórie dopytov s klikmi majú po zapnutí stúpnuť. "
                  "Playbook `akcia-skill.md`, kroky 2 a 5.")

        # 1. Rozpočty
        days = fetch_budget_days(ga, cid, yday)
        lost = fetch_lost_is(ga, cid, yday)
        print("\n## 1. Rozpočty (posledných 7 dní)\n")
        limited = []
        for k, c in camps.items():
            n = capped_days(days.get(k, []), c["budget"])
            li = lost.get(k, 0.0)
            if n >= CAPPED_DAYS or li >= LOST_IS_BUDGET:
                limited.append(f"- {cell(c['name'])}: rozpočet {sk_num(c['budget'])} {currency}/deň"
                               + ("" if not c["shared"] else " (zdieľaný)") + f", minutý {n} zo 7 dní"
                               + (f", strata podielu zobrazení pre rozpočet {li * 100:.0f} %" if li else ""))
        print("\n".join(limited) if limited else "Žiadna kampaň nie je brzdená rozpočtom.")
        if limited:
            print("\nDo akcie nevstupuj s brzdou rozpočtu: zvýš ho pár dní vopred a výdavky riaď cieľom (pri manuálnom CPC "
                  "ponukami). Pri fixnom mesačnom rozpočte presun v rámci mesiaca alebo navýšenie na akciu (rozpočet "
                  "v briefe klienta, sekcia `Budget`; zmenu schvaľuje používateľ).")

        # 2. Stropy CPC
        print("\n## 2. Strop CPC\n")
        caps = []
        for k, c in camps.items():
            note = cap_note(cap_check(c, *cpc90.get(k, (0.0, 0))), args.sba and lev[k]["sba"])
            if note:
                caps.append(f"- {cell(c['name'])}: {note}")
        sba_any = any(x["sba"] for x in lev.values())
        print("\n".join(caps) if caps else
              "Stropy nebrzdia" + (" ani pri sezónnej úprave (aspoň 3×)." if args.sba and sba_any else "."))
        if args.sba and not sba_any:
            print("Sezónnu úpravu nemôže dostať žiadna kampaň (časť 0), `--sba` tu nemá význam.")
        if not args.sba and sba_any:
            print("\nPri sezónnej úprave spusti znova s `--sba`: úprava potrebuje strop aspoň 3× priemerného CPC.")

        # 3. Limit rozpočtu účtu
        print("\n## 3. Limit rozpočtu účtu\n")
        w0, w1 = start - timedelta(days=SPEND_WINDOW_BEFORE), end + timedelta(days=SPEND_WINDOW_AFTER)
        ly = fetch_cost(ga, cid, w0 - timedelta(days=YEAR), w1 - timedelta(days=YEAR))
        now90 = fetch_cost(ga, cid, yday - timedelta(days=89), yday)
        ly90 = fetch_cost(ga, cid, yday - timedelta(days=89 + YEAR), yday - timedelta(days=YEAR))
        growth = now90 / ly90 - 1 if ly90 else None
        exp, how = expected_spend(ly, growth, now90 / 90, (w1 - w0).days + 1)
        budgets = fetch_account_budgets(ga, cid)
        print(f"Očakávaná útrata {w0} až {w1}: ~{sk_num(exp)} {currency} ({how}).")
        if not budgets:
            print("Účet nemá rozpočet účtu (platba kartou alebo automatická).")
        for b in budgets:
            if b["limit"] is None:
                print(f"- {b['name'] or 'Rozpočet účtu'}: bez limitu" + (f", končí {b['end'][:10]}" if b["end"] else ""))
            else:
                left = b["limit"] - b["served"]
                flag = " ⚠️ nestačí, požiadaj o navýšenie" if left < exp else ""
                print(f"- {b['name'] or 'Rozpočet účtu'}: zostáva {sk_num(left)} z {sk_num(b['limit'])} {currency}{flag}")
        print("Úverový limit pri mesačnej fakturácii (nezaplatený zostatok) API neukazuje: pri útrate nad bežný mesiac over "
              "vo Fakturácii, prípadne plať častejšie.")

    # 4. Promo podklady
    print(f"\n## {'4' if args.phase == 'pred' else '1'}. Promo podklady\n")
    if args.phase == "pred":
        cover = [p for p in promos if promo_covers(p, start, end)]
        print(f"Pripojených: {len(promos)}, platných počas akcie: {len(cover)}.")
        for p in cover:
            print(f"- {cell(p['where'])}: {p['target']} {p['off']} ({promo_dates(p)})")
        if not cover:
            print("Žiadny promo podklad nepokrýva akciu. Pri zľave ho priprav s dátumami akcie (začiatok aj koniec).")
        elif any(not p["start"] and not p["end"] for p in cover):
            print("Podklad bez dátumov: nastav začiatok a koniec akcie, nech po nej sám zmizne.")
    else:
        late = [p for p in promos if promo_covers(p, start, end) and promo_runs_after(p, end)]
        print("\n".join(f"- {cell(p['where'])}: {p['target']} môže bežať aj po akcii ({promo_dates(p)}); over a vypni"
                        for p in late) or "Žiadny promo podklad akcie nebeží po jej konci.")

    # 5. Texty
    n = "5" if args.phase == "pred" else "2"
    print(f"\n## {n}. Texty akcie a vianočné texty\n")
    if not texts:
        print("Účet nemá reklamy RSA ani skupiny podkladov PMax (napr. len Shopping): texty sa nekontrolujú.")
    else:
        print("| Kampaň | Reklamy / skupiny zapnuté | S textom akcie zapnuté | Pripravené pozastavené | S vianočným textom |")
        print("|---|---:|---:|---:|---:|")
    for name, t in sorted(texts.items()):
        print(f"| {cell(name)} | {t['units']} | {t['promo_on']} | {t['promo_paused']} | {t['xmas_on']} |")
    if args.phase == "pred":
        missing = [n for n, t in texts.items() if not t["promo_on"] and not t["promo_paused"]]
        no_xmas = [n for n, t in texts.items() if not t["xmas_on"]]
        if missing:
            print(f"\nBez textu akcie: {', '.join(missing)}. Text akcie do nadpisov a popisov pripraviť vopred "
                  f"(piny väčšinou netreba).")
        if no_xmas:
            print(f"Bez vianočného textu: {', '.join(no_xmas)}. Pripraviť týždeň pred akciou, po nej sa ide rovno do Vianoc.")
        print_reviews(reviews, promos, start, end, today)
    else:
        still = [n for n, t in texts.items() if t["promo_on"]]
        no_xmas = [n for n, t in texts.items() if not t["xmas_on"]]
        print("\n" + (f"Text akcie ešte beží: {', '.join(still)}. Vypnúť alebo nahradiť." if still else
                      "Texty akcie nebežia."))
        if no_xmas:
            print(f"Bez vianočného textu: {', '.join(no_xmas)}.")

    if args.phase == "pred":
        # 6. Zmeny štruktúry
        print("\n## 6. Zmeny štruktúry od 1. 11.\n")
        freeze = date(start.year, *FREEZE)
        since = max(freeze, today - timedelta(days=29))
        changes = fetch_structure_changes(ga, cid, since, today) if since <= today else []
        if changes:
            for ch in changes[:20]:
                print(f"- {ch['when']} {ch['op']} {ch['type']} v {cell(ch['campaign'])} ({ch['who']})")
            print("\nV Q4 nové štruktúry nezakladaj: kampaň alebo skupina založená tesne pred akciou sa ešte učí.")
        else:
            print(f"Od {since} bez nových či odstránených kampaní a skupín reklám.")

    # 7. Sezónne úpravy, vylúčenia, stropy po akcii
    n = "7" if args.phase == "pred" else "3"
    print(f"\n## {n}. Sezónne úpravy a vylúčenia dát\n")
    near = [a for a in adjustments if a["start"] <= (end + timedelta(days=14)).isoformat()
            and a["end"] >= (start - timedelta(days=7)).isoformat()]
    near_ex = [e for e in exclusions if e["start"] <= end.isoformat() and e["end"] >= start.isoformat()]
    for a in near:
        print(f"- úprava {a['name']}: {a['start']} – {a['end']}, {a['modifier']:.2f}"
              + (" ⚠️ beží aj po akcii" if args.phase == "po" and a["end"] > end.isoformat() else ""))
    for e in near_ex:
        print(f"- vylúčenie dát {e['name']}: {e['start']} – {e['end']} ⚠️ na akciu sa vylúčenie nepoužíva "
              f"(je na chyby merania), na akciu je sezónna úprava")
    if not near and not near_ex:
        print("Žiadne." + (" Výšku úpravy z vlastných dát: `bidding_events.py season`." if args.phase == "pred" else ""))

    if args.phase == "pred" and sale:
        print_sale(ga, cid, camps, minfo, sale, args.discount / 100, args.sale_share / 100, yday)
    elif args.phase == "pred" and account.get("metric") == "value" and args.discount is None:
        print("\n## 8. Zľava a bod zvratu\n\nNepočítané: pridaj `--discount <zľava v %>` (a `--sale-share`, keď v akcii nie je "
              "všetko). Zľava zdvihne bod zvratu viac, než sa zdá.")

    if args.phase == "po":
        print("\n## 4. Rozpočty zmenené od začiatku akcie (archív zmien)\n")
        restores = budget_restores(read_archive(args.client), start - timedelta(days=7))
        print("\n".join(f"- {cell(k)}: pred akciou {v['before']} → teraz {v['now']} ({v['changes']} zmien)"
                        for k, v in restores.items()) or "Archív zmien rozpočtov okolo akcie nemá.")
        print("\n## 5. Strop CPC\n")
        caps = []
        for k, c in camps.items():
            chk = cap_check(c, *cpc90.get(k, (0.0, 0)))
            if chk and chk.get("ratio") and chk["state"] == "BEZ ÚČINKU":
                caps.append(f"- {cell(c['name'])}: strop {sk_num(chk['ratio'], 1)}× priemerného CPC; ak sa dvíhal na "
                            f"akciu, vrátiť")
        print("\n".join(caps) or "Stropy sú v bežnom pásme.")
        print(f"\nVyhodnotenie akcie po dozretí konverzií: `bidding_events.py retro --client {args.client} "
              f"--event {start}:{end}`.")
        print("Do logu klienta zapíš, aká akcia bola: výška zľavy, produkty alebo kategórie v akcii (a ktoré kampane "
              "ich niesli), dĺžka, čo robila konkurencia. O rok podľa toho posúdiš, či čísla z tejto akcie (`season`, "
              "`retro`) platia aj pre ďalšiu.")

    print("\n## Termíny\n")
    print(f"python3 scripts/terminy.py add --date {end + timedelta(days=1)} --client {args.client} "
          f"--what \"po akcii: rozpočty, stropy CPC, promo podklady a texty späť\" "
          f"--how \"promo_readiness.py --client {args.client} --event {start}:{end} --phase po\"")
    print(f"python3 scripts/terminy.py add --date {end + timedelta(days=21)} --client {args.client} "
          f"--what \"retrospektíva akcie (po dozretí konverzií)\" "
          f"--how \"bidding_events.py retro --client {args.client} --event {start}:{end}\"")
    return 0


if __name__ == "__main__":
    sys.exit(main())
