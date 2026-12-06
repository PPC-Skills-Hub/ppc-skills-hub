#!/usr/bin/env python3
"""
Čo pohlo ROAS alebo cenou za konverziu (Google Ads)
===================================================

ÚČEL
    Pri otázke „prečo klesol ROAS / stúpla cena za konverziu“ rozloží zmenu medzi dvoma rovnako dlhými oknami
    na tri zložky: cenu za klik (CPC), mieru konverzie (CR) a priemernú hodnotu konverzie (AOV):
        ROAS = CR × AOV / CPC            cena za konverziu = CPC / CR
    V logaritmoch sa zmeny zložiek presne sčítajú, takže každá má vlastný účinok bez nevysvetleného zvyšku.
    Hlavná otázka: je problém v cene za klik, alebo inde (dopyty, web, ponuka, hodnota košíka)? Výsledok
    „CPC nie je hlavná príčina“ je plnohodnotný nález, ktorý presmeruje pozornosť na mieru konverzie alebo hodnotu.

    Ďalej:
      - Náhoda: zmena miery konverzie sa porovná s tým, čo by pri rovnakej miere spravila náhoda (rozdelenie
        konverzií medzi okná podľa klikov, |z| ≥ 1,96). Hodnota konverzie sa pod 20 konverziami v niektorom okne
        neposudzuje, lebo ju pár objednávok pohne náhodou.
      - Mix kampaní: zmena CPC a CR účtu sa porovná so zmenou pri nezmenenom rozložení klikov medzi kampaňami.
        Rozdiel je presun klikov medzi lacnejšími a drahšími (lepšie a horšie konvertujúcimi) kampaňami, nie zmena
        vnútri kampaní. Patrí sem aj kampaň, ktorá v jednom okne nebežala.
      - Dobiehanie konverzií: konverzie aj hodnota oboch okien sa prepočítajú na dozreté podľa krivky účtu (ako
        budget_advisor.py). Inak by novšie okno vyzeralo horšie len preto, že konverzie ešte nedobehli.
      - Mäkké konverzie (košík, zobrazenie stránky…) sa odpočítajú, ako v budget_advisor.py.
      - Ceny produktov: e-shop s históriou cien (scripts/price_history.py, operations/ceny/) dostane pod záverom odsek,
        či sa od začiatku staršieho okna po koniec novšieho pohla naša cena, benchmark trhu a naša cena oproti trhu.
        Cena hýbe mierou konverzie aj hodnotou objednávky, v rozklade ju inak nevidno.

    REŽIM --clicks: pri otázke „prečo klesli (stúpli) kliky“ rozloží zmenu počtu klikov medzi
    dvoma oknami na zložky, ktoré sa v klikoch presne sčítajú (logaritmický priemer po kampaniach):
        kliky = aukcie k dispozícii × podiel zobrazení × CTR
      - Dopyt: aukcie, do ktorých kampaň mohla vstúpiť (zobrazenia ÷ podiel zobrazení). Klesne s trhom, ale aj
        so zúžením cielenia (negatíva, pozastavené slová, lokalita, rozvrh).
      - Podiel zobrazení, zvlášť strata na rozpočte a strata na hodnotení.
      - CTR, s kontextom zobrazení navrchu stránky (Search): pozícia, alebo reklama a dopyty.
      - Zobrazenia kampaní bez podielu zobrazení (PMax, Demand Gen, video, podiel pod 10 %): bez delenia na dopyt
        a podiel. PMax podiel zobrazení má, ale Google ho ráta len zo Searchu a Shoppingu, kým zobrazenia kampane
        sú zo všetkých kanálov; deliť jedno druhým nejde.
      - Kampane spustené alebo zastavené medzi oknami (bez zobrazení v jednom z nich) a zvlášť kampane, ktoré sa
        zobrazovali, no v jednom okne nemali klik.
      Kontext ku CTR sa viaže na kanál, ktorý zložku CTR tvorí: pozícia navrchu stránky len vtedy, keď je to Search.
    Konverzie sa v tomto režime nečítajú. Výklad: weekly-check-skill.md, krok 1, „Prečo klesli kliky“.

    Skript LEN ČÍTA a odporúčania nerobí. Výklad: operations/playbooks/weekly-check-skill.md, krok 1.

POUŽITIE
    python3 scripts/performance_drivers.py --client svetloshop
    python3 scripts/performance_drivers.py --client klimaservis --days 28
    python3 scripts/performance_drivers.py --client notebookbazar --days 28 --vs-end 2025-10-16    # rovnaké okno vlani

    --client    klient z operations/daily-check-config.json (povinné)
    --days      dĺžka oboch okien (default 7)
    --end       posledný deň novšieho okna (default dnes − lag − 1)
    --vs-end    posledný deň staršieho okna (default deň pred začiatkom novšieho)
    --lag-days  koľko posledných dní vynechať (default 3, zhodne s core-ppc-reasoning.md)
    --metric    auto | value | conv (ako v change_impact.py)
    --top       koľko kampaní vypísať, podľa nákladov novšieho okna (default 15)
    --context N sekcia „Týždeň v kontexte“: novšie okno, staršie okno a priemer N rovnako dlhých okien pred staršim
                (pri --days 7 priemer N týždňov) za účet spolu, bez brandu a brand; presné čísla aj ako zdroj pre
                `client_text_check.py` (klientska verzia weekly checku). Default 0 = bez sekcie.
    --brand     časti značky oddelené čiarkou (brandová kampaň = názov s „brand“ alebo so značkou, ako monthly_report)
    --clicks    rozklad zmeny klikov namiesto ROAS / ceny za konverziu (okná rovnako; --lag-days default 3 ostáva,
                podiel zobrazení posledných dní Google ešte dopočítava)

OBMEDZENIA
    - Rozklad hovorí, KTORÁ zložka sa pohla, nie prečo. Prečo sa pohlo CPC (konkurencia, cieľ, kvalita, dopyty)
      alebo miera konverzie (meranie, web, ponuka), treba dohľadať; smer dá veta „Kam ďalej“.
    - Zmenu merania skript nevidí. Pred výkladom poklesu miery konverzie porovnaj konverzie po akciách (weekly check,
      krok 1) a log klienta.
    - Pri okne vlani je krivka dobiehania z posledných mesiacov; staré okno má zrelosť ~100 % tak či tak.
    - --clicks: „aukcie k dispozícii“ sú odhad zo zaokrúhleného podielu zobrazení. Podiel pod 10 % Google uvádza
      len ako „< 10 %“; taká kampaň sa ráta medzi kampane bez podielu. Rozklad je aritmetika: pri pár desiatkach
      klikov v okne ho pohne náhoda, hlavnú zložku vtedy neber ako príčinu.
"""

from __future__ import annotations
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)
import os

import argparse
import json
import math
import sys
import unicodedata
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import budget_advisor as ba  # noqa: E402  (klient API, dobiehanie, mäkké konverzie, formát čísel)
import change_impact  # noqa: E402  (voľba metriky účtu)

Z_LIMIT = 1.96          # zmena miery konverzie mimo náhody (obojstranne ~5 %)
AOV_MIN_CONV = 20       # pod týmto počtom konverzií v niektorom okne sa hodnota konverzie neposudzuje
MIX_NOTE = 0.05         # rozdiel medzi zmenou účtu a zmenou pri rovnakom mixe, od ktorého sa mix spomenie
MIN_CLICKS = 30         # kampaň s menej klikmi v niektorom okne sa nerozkladá

IS_FLOOR = 0.10         # podiel zobrazení pod 10 % Google uvádza ako „< 10 %“ (v API 0,0999): na odhad aukcií nestačí
CTR_CPC_NOTE = 0.10     # od tejto zmeny CPC sa pri strate na rozpočte spomenie, že rozpočet kupuje menej klikov

LABELS = {"cpc": "CPC", "cr": "miera konverzie", "aov": "hodnota konverzie"}
CLICK_PARTS = {"demand": "dopyt (aukcie k dispozícii)", "budget": "podiel zobrazení: rozpočet",
               "rank": "podiel zobrazení: hodnotenie", "impr_other": "zobrazenia kampaní bez podielu zobrazení",
               "ctr": "CTR", "onoff": "kampane spustené alebo zastavené",
               "zero": "kampane bez klikov v jednom z okien (zobrazovali sa)"}
CLICK_SHORT = {"demand": "dopyt", "budget": "rozpočet", "rank": "hodnotenie", "impr_other": "zobrazenia",
               "ctr": "CTR", "onoff": "spustená / zastavená", "zero": "bez klikov v jednom okne"}
SHARE_CHANNELS = {"SEARCH", "SHOPPING", "DISPLAY"}   # kde zobrazenia aj podiel zobrazení pochádzajú z toho istého inventára
CTR_FOCUS_SHARE = 0.5   # kanál, ktorý tvorí aspoň polovicu zložky CTR, určuje, kam sa pri nej pozrieť
CLICK_NEXT = {
    "demand": ("dopyt: je to trh, alebo naše cielenie? Trh ukáže `/keyword-monitor` (riadok „Trh spolu bez značky“ "
               "a trend témy) a rovnaké okno vlani (`--vs-end`); cielenie archív zmien a `shift_suspects.py` "
               "(negatíva, pozastavené slová, typ zhody, lokalita, rozvrh, pri Shoppingu výpadok produktov z feedu)"),
    "budget": ("podiel zobrazení cez rozpočet: `budget_advisor.py` (verdikt kampane a či plní cieľ) a `budget_pacing.py` "
               "(mesačný plán); rozpočet pridaj len kampani, ktorá cieľ plní"),
    "rank": ("podiel zobrazení cez hodnotenie: zmena cieľa alebo stratégie a učenie (`budget_advisor.py`, `change_impact.py`), "
             "konkurencia (`/auction-insights`, export Štatistík aukcií), skóre kvality (`quality_score.py`), "
             "strop CPC (`budget_advisor.py`, časť 1c)"),
    "impr_other": ("zobrazenia kampaní bez podielu zobrazení: rozpočet a cieľ kampane v archíve zmien, pri PMax "
                   "`pmax_review.py` (kanály, feed), pri Display, videu a Demand Gen `display_video_review.py`"),
    "ctr": ("CTR: najprv pozícia (zobrazenia navrchu stránky vyššie), potom reklama a dopyty: zamietnuté reklamy "
            "a assety (denná kontrola, `asset_coverage.py`), posun dopytov (`/search-structure`, `/negative-keywords`), "
            "texty (`/rsa-review`); pri Shoppingu cena a titulky"),
    "onoff": "kampane spustené alebo zastavené: archív zmien a log klienta (zámer, koniec kampane, alebo výpadok?)",
    "zero": ("kampane bez klikov v jednom z okien: sú to malé čísla, pozri ich v tabuľke kampaní; ak ide o kampaň, "
             "ktorá má míňať, over stav reklám a ponuky (denná kontrola, `budget_advisor.py`)"),
}
# Kam ďalej pri CTR podľa kanála, ktorý zložku tvorí. Search má vetu vyššie (pozícia, potom reklama a dopyty).
CTR_NEXT = {
    "Shopping": ("CTR v Shoppingu: cena oproti konkurencii (`price_history.py report`, `page_prices.py compare`), "
                 "titulky a obrázky (`/feed-audit`, `/shopping-ab-test`) a dopyty (`/search-structure`)"),
    "PMax": ("CTR v PMax: posun medzi kanálmi mení CTR bez zmeny reklám (viac Displaya a videa = nižšie CTR); pozri "
             "`pmax_review.py` (kanály, skupiny podkladov, stav podkladov)"),
    "Demand Gen": ("CTR v Demand Gen: únava kreatívy a umiestnenia (`display_video_review.py`: deň, od ktorého je CTR "
                   "reklamy trvalo pod vrcholom), zmena publika alebo rozpočtu v archíve zmien"),
    "Display": "CTR v Displayi: umiestnenia a omylom kliknuté, reklamy a publiká (`display_video_review.py`)",
    "Video": "CTR vo videu: formát a umiestnenia (`display_video_review.py`); pri videu rozhoduje miera zhliadnutia, nie CTR",
}
NEXT_STEP = {
    "cpc": ("CPC: strata na hodnotení a Štatistiky aukcií (konkurencia), zmena cieľa alebo stratégie v archíve zmien "
            "(`change_impact.py`), skóre kvality (`quality_score.py`), presun do drahších dopytov; strop CPC ukáže "
            "`budget_advisor.py`, časť 1c"),
    "cr": ("miera konverzie: najprv meranie (konverzie po akciách, log klienta), potom dopyty (`negative-keywords`), "
           "cieľová stránka, ponuka a ceny, pri e-shope dostupnosť vo feede"),
    "aov": ("hodnota konverzie: zloženie objednávok, akcie a zľavy, chybne poslaná hodnota (dominantný deň "
            "v `budget_advisor.py`)"),
}


# ---------- výpočty (bez API, testované v tests/test_performance_drivers.py) ----------

def decompose(before: dict, after: dict, has_value: bool) -> dict | None:
    """Rozklad zmeny ROAS (has_value) alebo ceny za konverziu na zložky.

    `before`/`after` = {"cost", "clicks", "conv", "value"}. Vracia {"total": pomer metriky po/pred,
    "ratios": {zložka: pomer po/pred}, "effects": {zložka: účinok na metriku ako pomer}, "main": zložka}
    alebo None, keď sa rozložiť nedá (chýbajú kliky, náklady, konverzie alebo hodnota v niektorom okne).
    Účinok zložky = o koľko by sa metrika zmenila, keby sa zmenila len táto zložka; účinky sa násobia na celok.
    Pri cene za konverziu znamená účinok nad 1 zhoršenie (vyššia cena).
    """
    keys = ("cost", "clicks", "conv") + (("value",) if has_value else ())
    if any(before[k] <= 0 or after[k] <= 0 for k in keys):
        return None
    ratios = {"cpc": (after["cost"] / after["clicks"]) / (before["cost"] / before["clicks"]),
              "cr": (after["conv"] / after["clicks"]) / (before["conv"] / before["clicks"])}
    if has_value:
        ratios["aov"] = (after["value"] / after["conv"]) / (before["value"] / before["conv"])
        logs = {"cpc": -math.log(ratios["cpc"]), "cr": math.log(ratios["cr"]), "aov": math.log(ratios["aov"])}
    else:
        logs = {"cpc": math.log(ratios["cpc"]), "cr": -math.log(ratios["cr"])}
    return {"total": math.exp(sum(logs.values())), "ratios": ratios,
            "effects": {k: math.exp(v) for k, v in logs.items()}, "main": max(logs, key=lambda k: abs(logs[k]))}


def cr_z(before: dict, after: dict) -> float | None:
    """Je zmena miery konverzie mimo náhody? Pri rovnakej miere by sa konverzie delili medzi okná podľa klikov.

    z = (konverzie po − očakávané) / smerodajná odchýlka binomického rozdelenia. None bez klikov alebo konverzií.
    Konverzie s atribúciou bývajú zlomkové; ako počet je to priblíženie, na hrubé „náhoda / nie náhoda“ stačí.
    """
    n, k = before["conv"] + after["conv"], before["clicks"] + after["clicks"]
    if n <= 0 or k <= 0:
        return None
    p = after["clicks"] / k
    var = n * p * (1 - p)
    return (after["conv"] - n * p) / math.sqrt(var) if var > 0 else None


def fixed_mix(pairs: list[tuple[dict, dict]], num: str, den: str) -> float | None:
    """Zmena pomeru num/den (napr. cost/clicks = CPC) pri rozložení menovateľa zo staršieho okna.

    `pairs` = (pred, po) po kampaniach. Rátajú sa len kampane s menovateľom v oboch oknách. Pomer zmeny účtu
    vydelený týmto číslom je účinok mixu (presun medzi kampaňami). None, ak niet z čoho rátať.
    """
    both = [(b, a) for b, a in pairs if b[den] > 0 and a[den] > 0]
    base = sum(b[num] for b, _ in both)
    if base <= 0:
        return None
    return sum(b[den] * a[num] / a[den] for b, a in both) / base


def matured(sums: dict, conv_share: float, value_share: float) -> dict:
    """Konverzie a hodnota prepočítané na dozreté (vydelené podielom, ktorý už dobehol)."""
    return sums | {"conv": sums["conv"] / conv_share if conv_share else sums["conv"],
                   "value": sums["value"] / value_share if value_share else sums["value"]}


def main_cause(d: dict | None, z: float | None, aov_ok: bool) -> str:
    """Krátky popis hlavnej zložky do tabuľky kampaní."""
    if d is None:
        return "nedá sa rozložiť (chýbajú konverzie alebo hodnota v niektorom okne)"
    k = d["main"]
    text = f"{LABELS[k]} {ba.sk_pct(d['ratios'][k] - 1)}"
    if k == "cr" and z is not None:
        text += ", mimo náhody" if abs(z) >= Z_LIMIT else ", v rámci náhody"
    if k == "aov" and not aov_ok:
        text += ", málo konverzií na posúdenie"
    return text


def conclusion(d: dict, z: float | None, aov_ok: bool, has_value: bool) -> str:
    """Záverečná veta za účet: celková zmena, zložky od najväčšieho účinku, či je CPC hlavná príčina."""
    metric = "ROAS" if has_value else "Cena za konverziu"
    parts = []
    for k in sorted(d["effects"], key=lambda k: -abs(math.log(d["effects"][k]))):
        part = f"{LABELS[k]} {ba.sk_pct(d['ratios'][k] - 1)} (účinok {ba.sk_pct(d['effects'][k] - 1)})"
        if k == "cr" and z is not None:
            part += ", mimo náhody" if abs(z) >= Z_LIMIT else ", v rámci náhody"
        if k == "aov" and not aov_ok:
            part += ", málo konverzií na posúdenie"
        parts.append(part)
    text = f"{metric} {ba.sk_pct(d['total'] - 1)}. Zložky od najväčšieho účinku: {'; '.join(parts)}."
    if d["main"] != "cpc":
        text += f" **CPC nie je hlavná príčina**, hlavná je {LABELS[d['main']]}."
    else:
        text += " Hlavná príčina je CPC."
    return text


def click_parts(b: dict, a: dict) -> dict[str, float]:
    """Príspevky zložiek k zmene klikov jednej kampane, v klikoch; spolu dajú presne kliky po − kliky pred.

    `b`/`a` = {"clicks", "impr", "share", "lost_budget", "lost_rank"} za staršie a novšie okno; `share` None, keď
    podiel zobrazení nie je k dispozícii. Rozklad logaritmickým priemerom (LMDI): príspevok zložky = L × ln(pomer
    zložky), L = (po − pred) / ln(po / pred). Podiel zobrazení sa delí na rozpočet a hodnotenie podľa zmeny strát
    v percentuálnych bodoch; zaokrúhlenie Googlu ostáva v hodnotení. Kampaň bez zobrazení v niektorom okne sa
    nerozkladá, celá zmena je „onoff“ (spustená alebo zastavená). Kampaň, ktorá sa zobrazovala v oboch oknách, no
    v jednom nemala klik, zastavená nie je: logaritmus sa nedá spočítať, celá zmena je „zero“."""
    delta = a["clicks"] - b["clicks"]
    if min(b["impr"], a["impr"]) <= 0:
        return {"onoff": delta}
    if min(b["clicks"], a["clicks"]) <= 0:
        return {"zero": delta}
    mean = delta / math.log(a["clicks"] / b["clicks"]) if a["clicks"] != b["clicks"] else a["clicks"]
    parts = {"ctr": mean * math.log((a["clicks"] / a["impr"]) / (b["clicks"] / b["impr"]))}
    if b.get("share") and a.get("share"):
        share_log = math.log(a["share"] / b["share"])
        diff = a["share"] - b["share"]
        per_point = share_log / diff if abs(diff) > 1e-9 else 1 / b["share"]
        parts["demand"] = mean * math.log((a["impr"] / a["share"]) / (b["impr"] / b["share"]))
        parts["budget"] = mean * -(a["lost_budget"] - b["lost_budget"]) * per_point
        parts["rank"] = mean * share_log - parts["budget"]
    else:
        parts["impr_other"] = mean * math.log(a["impr"] / b["impr"])
    return parts


def usable_share(share: float | None) -> float | None:
    """Podiel zobrazení použiteľný na odhad aukcií: nad „< 10 %“ a najviac 100 %, inak None."""
    return share if share and IS_FLOOR < share <= 1.0 else None


def share_totals(rows: list[dict]) -> dict | None:
    """Súčet za kampane s podielom zobrazení: aukcie k dispozícii, podiel a straty vážené aukciami. None bez kampaní."""
    rows = [r for r in rows if r.get("share") and r["impr"] > 0]
    eligible = sum(r["impr"] / r["share"] for r in rows)
    if not eligible:
        return None
    weight = lambda key: sum(r["impr"] / r["share"] * r[key] for r in rows) / eligible     # noqa: E731
    return {"eligible": eligible, "impr": sum(r["impr"] for r in rows), "clicks": sum(r["clicks"] for r in rows),
            "share": sum(r["impr"] for r in rows) / eligible,
            "lost_budget": weight("lost_budget"), "lost_rank": weight("lost_rank")}


def top_share(rows: list[dict], key: str) -> float | None:
    """Podiel zobrazení navrchu stránky za kampane, ktoré ho majú (Search), vážený zobrazeniami."""
    rows = [r for r in rows if r.get(key) and r["impr"] > 0]
    impr = sum(r["impr"] for r in rows)
    return sum(r["impr"] * r[key] for r in rows) / impr if impr else None


def signed_clicks(v: float) -> str:
    return "0" if abs(v) < 0.5 else f"{v:+,.0f}".replace(",", " ").replace("-", "−")


def main_part(parts: dict[str, float], direction: float) -> tuple[str, str, dict[str, float], dict[str, float]]:
    """Hlavná zložka zmeny klikov: (skupina, zložka, skupiny, rozpočet a hodnotenie zvlášť).

    Hlavná je najväčšia v smere celkovej zmeny (pri poklese klikov najväčší mínus), nie najväčšie číslo: na „prečo
    klesli kliky“ neodpovedá zložka, ktorá ich pridala. Rozpočet a hodnotenie sa pri výbere rátajú spolu ako podiel
    zobrazení („share“), lebo sa prelievajú (vyššie ponuky minú rozpočet skôr a naopak); ak vyhrá podiel zobrazení,
    hlavná je tá z dvojice, ktorá ide jeho smerom."""
    subs = {k: parts[k] for k in ("budget", "rank") if k in parts}
    groups = {k: v for k, v in parts.items() if k not in subs}
    if subs:
        groups["share"] = sum(subs.values())
    pool = {k: v for k, v in groups.items() if v * direction > 0} or groups
    top = max(pool, key=lambda k: abs(pool[k]))
    if top != "share":
        return top, top, groups, subs
    aligned = {k: v for k, v in subs.items() if v * groups["share"] > 0} or subs
    return top, max(aligned, key=lambda k: abs(aligned[k])), groups, subs


def ctr_focus(parts: dict[str, dict[str, float]], channels: dict[str, str]) -> tuple[str | None, float, float]:
    """Kanál, ktorý tvorí zložku CTR: (kanál, jeho príspevok, zložka CTR spolu). Kanál je None, keď žiadny
    nedáva v smere zložky aspoň CTR_FOCUS_SHARE jej veľkosti (zložka je rozložená medzi kanály)."""
    by_channel: dict[str, float] = defaultdict(float)
    for cid, p in parts.items():
        if "ctr" in p:
            by_channel[channels.get(cid, "?")] += p["ctr"]
    total = sum(by_channel.values())
    if not by_channel or abs(total) < 0.5:
        return None, 0.0, total
    channel = max(by_channel, key=lambda c: by_channel[c] * (1 if total > 0 else -1))
    value = by_channel[channel]
    return (channel if value / total >= CTR_FOCUS_SHARE else None), value, total


def clicks_conclusion(total: dict[str, float], before: float, after: float) -> tuple[str, str | None]:
    """(záverečná veta, hlavná zložka podľa `main_part`). Podiel = príspevok ÷ kliky staršieho okna."""
    parts = {k: v for k, v in total.items() if abs(v) >= 0.5}
    change = ba.sk_pct(after / before - 1) if before else "—"
    if not parts:
        return f"Kliky {ba.sk_num(before)} → {ba.sk_num(after)} ({change}), bez zmeny na rozklad.", None
    listed = "; ".join(f"{CLICK_PARTS[k]} {signed_clicks(v)}" + (f" ({ba.sk_pct(v / before)})" if before else "")
                       for k, v in sorted(parts.items(), key=lambda kv: -abs(kv[1])))
    top, main, groups, subs = main_part(parts, after - before)
    text = f"Kliky {ba.sk_num(before)} → {ba.sk_num(after)} ({change}). Zložky od najväčšej, v klikoch: {listed}. "
    if top == "share":
        text += (f"**Hlavná zložka: {CLICK_PARTS[main]}**" +
                 (f" (podiel zobrazení spolu {signed_clicks(groups['share'])})." if len(subs) > 1 else "."))
    else:
        text += f"**Hlavná zložka: {CLICK_PARTS[main]}.**"
    against = [k for k, v in groups.items() if k != top and v * groups[top] < 0]
    if against:
        text += f" Proti nej pôsobí {', '.join('podiel zobrazení' if k == 'share' else CLICK_SHORT[k] for k in against)}."
    if len(subs) == 2 and subs["budget"] * subs["rank"] < 0 and min(map(abs, subs.values())) >= 0.25 * max(map(abs, subs.values())):
        text += (" Rozpočet a hodnotenie idú proti sebe: býva za tým jedna zmena (vyššie ponuky alebo "
                 "voľnejší cieľ minú rozpočet skôr, prísnejší cieľ naopak), čítaj ich spolu.")
    return text, main


def fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c))


def is_brand(name: str, brand: list[str]) -> bool:
    """Brandová kampaň: spoločné pravidlo nástroja (`landing_page_priority.is_brand_campaign`): „brand“ alebo časť
    značky v názve, ale nie „nonbrand“, „bez brandu“, „brand excluded“ (kontrola 20. 11. 2026, nález 6)."""
    from landing_page_priority import is_brand_campaign
    return is_brand_campaign(name, brand)


def context_rows(after: dict, before: dict, ctx_total: dict, n: int, has_value: bool) -> list[tuple]:
    """Riadky „Týždeň v kontexte“: (metrika, novšie, staršie, priemer n okien, desatinné miesta).

    `ctx_total` je súčet n okien pred starším; priemer = súčet / n pri súčtových metrikách a pomer súčtov pri
    pomerových (CPC, cena za konverziu, ROAS), nie priemer pomerov."""
    avg = {k: v / n for k, v in ctx_total.items()} if n else None

    def ratio(m: dict | None, num: str, den: str) -> float | None:
        return m[num] / m[den] if m and m[den] else None

    rows = [("Náklady", after["cost"], before["cost"], avg and avg["cost"], 2),
            ("Kliky", after["clicks"], before["clicks"], avg and avg["clicks"], 0),
            ("Konverzie", after["conv"], before["conv"], avg and avg["conv"], 1)]
    if has_value:
        rows.append(("Hodnota konverzií", after["value"], before["value"], avg and avg["value"], 2))
        rows.append(("ROAS", ratio(after, "value", "cost"), ratio(before, "value", "cost"),
                     ratio(ctx_total, "value", "cost") if n else None, "pct"))
    else:
        rows.append(("Cena za konverziu", ratio(after, "cost", "conv"), ratio(before, "cost", "conv"),
                     ratio(ctx_total, "cost", "conv") if n else None, 2))
    rows.append(("CPC", ratio(after, "cost", "clicks"), ratio(before, "cost", "clicks"),
                 ratio(ctx_total, "cost", "clicks") if n else None, 2))
    return rows


# ---------- čítanie dát ----------

def fetch_daily(ga, customer_id: str, start: date, end: date, prefix: str | None
                ) -> tuple[dict[str, dict[date, dict]], dict[str, str]]:
    """Denné náklady, kliky, konverzie a hodnota po kampaniach a názvy kampaní."""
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
            "conv": row.metrics.conversions, "value": row.metrics.conversions_value}
    return daily, names


CHANNELS = {"SEARCH": "Search", "SHOPPING": "Shopping", "PERFORMANCE_MAX": "PMax", "DISPLAY": "Display",
            "VIDEO": "Video", "DEMAND_GEN": "Demand Gen", "MULTI_CHANNEL": "App"}


def fetch_click_window(ga, customer_id: str, start: date, end: date, prefix: str | None) -> dict[str, dict]:
    """Kliky, zobrazenia, náklady a podiel zobrazení po kampaniach za celé okno (pomery sa po dňoch sčítať nedajú).
    Display má vlastné metriky podielu; podiel pod 10 % a kampane bez neho majú `share` None."""
    query = f"""
        SELECT campaign.id, campaign.name, campaign.advertising_channel_type,
               metrics.clicks, metrics.impressions, metrics.cost_micros,
               metrics.search_impression_share, metrics.search_budget_lost_impression_share,
               metrics.search_rank_lost_impression_share, metrics.content_impression_share,
               metrics.content_budget_lost_impression_share, metrics.content_rank_lost_impression_share,
               metrics.top_impression_percentage, metrics.absolute_top_impression_percentage
        FROM campaign
        WHERE segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'
          AND campaign.experiment_type = 'BASE'
    """
    out = {}
    for row in ga.search(customer_id=customer_id, query=query):
        if prefix and not row.campaign.name.startswith(prefix):
            continue
        m, channel = row.metrics, row.campaign.advertising_channel_type.name
        display = channel == "DISPLAY"
        raw_share = m.content_impression_share if display else m.search_impression_share
        # PMax: podiel zobrazení je len zo Searchu a Shoppingu, zobrazenia kampane zo všetkých kanálov. Nedelí sa.
        share = usable_share(raw_share) if channel in SHARE_CHANNELS else None
        out[str(row.campaign.id)] = {
            "name": row.campaign.name, "channel": CHANNELS.get(channel, channel.replace("_", " ").title()),
            "clicks": float(m.clicks), "impr": float(m.impressions), "cost": m.cost_micros / 1e6, "share": share,
            "low_share": bool(m.impressions) and channel in SHARE_CHANNELS and 0 < raw_share <= IS_FLOOR,
            "lost_budget": m.content_budget_lost_impression_share if display else m.search_budget_lost_impression_share,
            "lost_rank": m.content_rank_lost_impression_share if display else m.search_rank_lost_impression_share,
            # Pozícia navrchu stránky je kontext len pre Search; inde ju Google ráta inak alebo vôbec.
            "top": m.top_impression_percentage if channel == "SEARCH" else 0.0,
            "abs_top": m.absolute_top_impression_percentage if channel == "SEARCH" else 0.0}
    return out


EMPTY_WINDOW = {"clicks": 0.0, "impr": 0.0, "cost": 0.0, "share": None, "low_share": False, "lost_budget": 0.0,
                "lost_rank": 0.0, "top": 0.0, "abs_top": 0.0}


def clicks_report(ga, account: dict, customer_id: str, prefix: str | None, currency: str, windows: dict,
                  days: int, top: int) -> int:
    """Režim --clicks: čo pohlo počtom klikov."""
    (vs_start, vs_end), (start, end) = windows["before"], windows["after"]
    before = fetch_click_window(ga, customer_id, vs_start, vs_end, prefix)
    after = fetch_click_window(ga, customer_id, start, end, prefix)
    # Kampaň bez zobrazení v oboch oknách (pozastavená) do rozkladu nepatrí.
    ids = sorted(cid for cid in set(before) | set(after)
                 if before.get(cid, EMPTY_WINDOW)["impr"] > 0 or after.get(cid, EMPTY_WINDOW)["impr"] > 0)
    meta = {cid: (after.get(cid) or before[cid]) for cid in ids}
    camp = {cid: (before.get(cid, EMPTY_WINDOW), after.get(cid, EMPTY_WINDOW)) for cid in ids}
    parts = {cid: click_parts(b, a) for cid, (b, a) in camp.items()}
    total: dict[str, float] = defaultdict(float)
    for p in parts.values():
        for k, v in p.items():
            total[k] += v
    acc = {key: {m: sum(w[i][m] for w in camp.values()) for m in ("clicks", "impr", "cost")}
           for i, key in enumerate(("before", "after"))}
    b, a = acc["before"], acc["after"]

    print(f"# {account['name']} — čo pohlo klikmi\n")
    print(f"Beh {date.today().isoformat()} · novšie okno {start.isoformat()} až {end.isoformat()} · staršie "
          f"{vs_start.isoformat()} až {vs_end.isoformat()} ({days} dní) · mena {currency}. Skript v účte nič nemení.\n")
    if not b["clicks"] and not a["clicks"]:
        print("V žiadnom okne nie sú kliky.")
        return 0

    print("## 1. Účet\n")
    print("| Metrika | Staršie okno | Novšie okno | Zmena |")
    print("|---|---:|---:|---:|")
    num = lambda x: ba.sk_num(x, 0)        # noqa: E731
    per = lambda s, n, dn: s[n] / s[dn] if s and s[dn] else None        # noqa: E731

    def line(label: str, x: float | None, y: float | None, fmt, points: bool = False) -> None:
        if x is None or y is None:
            change = "—"
        elif points:
            change = f"{(y - x) * 100:+.1f}".replace(".", ",").replace("-", "−") + " p. b."
        else:
            change = ba.sk_pct(y / x - 1) if x else "—"
        print(f"| {label} | {fmt(x)} | {fmt(y)} | {change} |")

    line("**Kliky**", b["clicks"], a["clicks"], num)
    line("Zobrazenia", b["impr"], a["impr"], num)
    line("CTR", per(b, "clicks", "impr"), per(a, "clicks", "impr"), rate)
    line("Náklady", b["cost"], a["cost"], num)
    line("CPC", per(b, "cost", "clicks"), per(a, "cost", "clicks"), lambda x: ba.sk_num(x, 2))
    # Súčet za kampane, ktoré majú podiel zobrazení v oboch oknách (rovnaká množina, inak by sa menila zostava)
    both = [cid for cid, (x, y) in camp.items() if x["share"] and y["share"]]
    sb = share_totals([camp[c][0] for c in both])
    sa = share_totals([camp[c][1] for c in both])
    pct = lambda x: rate(x, 1)        # noqa: E731
    if sb and sa:
        cover = sb["clicks"] / b["clicks"] if b["clicks"] else 0.0
        print(f"| *Kampane s podielom zobrazení ({cover * 100:.0f} % klikov staršieho okna)* | | | |")
        line("Aukcie k dispozícii (odhad)", sb["eligible"], sa["eligible"], num)
        line("Podiel zobrazení", sb["share"], sa["share"], pct, points=True)
        line("Strata na rozpočte", sb["lost_budget"], sa["lost_budget"], pct, points=True)
        line("Strata na hodnotení", sb["lost_rank"], sa["lost_rank"], pct, points=True)
    tops = {key: (top_share([w[0] for w in camp.values()], key), top_share([w[1] for w in camp.values()], key))
            for key in ("top", "abs_top")}
    if tops["top"][0] is not None and tops["top"][1] is not None:
        line("Zobrazenia navrchu stránky (Search)", *tops["top"], pct, points=True)
        line("Zobrazenia úplne navrchu (Search)", *tops["abs_top"], pct, points=True)

    text, main = clicks_conclusion(total, b["clicks"], a["clicks"])
    print("\n## 2. Z čoho sa zmena skladá\n")
    print("| Zložka | Kliky | Podiel z klikov staršieho okna |")
    print("|---|---:|---:|")
    signed = signed_clicks
    for k in CLICK_PARTS:
        if k in total and abs(total[k]) >= 0.5:
            print(f"| {CLICK_PARTS[k]} | {signed(total[k])} | {ba.sk_pct(total[k] / b['clicks']) if b['clicks'] else '—'} |")
    print(f"| **Spolu** | **{signed(a['clicks'] - b['clicks'])}** | "
          f"{ba.sk_pct(a['clicks'] / b['clicks'] - 1) if b['clicks'] else '—'} |")
    print(f"\n**Záver:** {text}")
    if main:
        z = cr_z({"conv": b["clicks"], "clicks": b["impr"]}, {"conv": a["clicks"], "clicks": a["impr"]})
        if main == "ctr" and z is not None and abs(z) < Z_LIMIT:
            print("\nZmena CTR je v rámci náhody (pri rovnakom CTR by taký rozdiel vyšiel častejšie než v 5 % prípadov); "
                  "neber ju ako príčinu.")
        focus, focus_value, ctr_total = ctr_focus(parts, {c: meta[c]["channel"] for c in ids})
        next_step = CLICK_NEXT[main]
        if main == "ctr" and focus:
            others = ctr_total - focus_value
            print(f"\nZložku CTR ({signed(ctr_total)} klikov) tvorí {focus}: {signed(focus_value)}"
                  + (f"; ostatné typy kampaní spolu {signed(others)}." if abs(others) >= 0.5 else "."))
            next_step = CTR_NEXT.get(focus, next_step)
        elif main == "ctr":
            print("\nZložka CTR je rozložená medzi viac typov kampaní; pozri stĺpec CTR v tabuľke kampaní.")
        if main == "ctr" and focus == "Search" and None not in tops["top"]:
            moved = tops["top"][1] - tops["top"][0]
            print(f"\nPozícia: zobrazenia navrchu stránky {pct(tops['top'][0])} → {pct(tops['top'][1])}. "
                  + ("CTR išlo s pozíciou: rieš najprv hodnotenie reklamy v aukcii, nie texty."
                     if (moved < -0.03 and total['ctr'] < 0) or (moved > 0.03 and total['ctr'] > 0) else
                     "Pozícia sa výrazne nepohla: príčinu hľadaj v reklame, assetoch a dopytoch."))
        cpc_b, cpc_a = per(b, "cost", "clicks"), per(a, "cost", "clicks")
        if main == "budget" and total["budget"] < 0 and cpc_b and cpc_a and cpc_a / cpc_b - 1 >= CTR_CPC_NOTE:
            print(f"\nCPC {ba.sk_pct(cpc_a / cpc_b - 1)}: ten istý rozpočet kupuje menej klikov. Pred zvýšením rozpočtu "
                  f"zisti, prečo klik zdražel (`quality_score.py`, `/auction-insights`, zmena cieľa v archíve zmien).")
        if main == "demand" and sb and sa:
            print("\nDopyt sú aukcie, do ktorých kampane mohli vstúpiť pri svojom cielení (odhad Googlu z podielu "
                  "zobrazení). Zmena neznamená hneď zmenu trhu: rovnako sa prejaví nové negatívum, pozastavené slovo, "
                  "užšia lokalita alebo rozvrh.")
        print(f"\n**Kam ďalej:** {next_step}.")
    low = [meta[c]["name"] for c, (x, y) in camp.items() if x["low_share"] or y["low_share"]]
    if low:
        print(f"\nPodiel zobrazení pod 10 % (Google ho neuvádza presne, kampaň sa ráta bez delenia na dopyt a podiel): "
              f"{ba.cell('; '.join(low))}.")

    order = sorted(ids, key=lambda c: -abs(camp[c][1]["clicks"] - camp[c][0]["clicks"]))
    print(f"\n## 3. Kampane (najviac {top} podľa zmeny klikov)\n")
    print("| Kampaň | Typ | Kliky pred → po | Dopyt | Rozpočet | Hodnotenie | Zobrazenia (bez podielu) | CTR "
          "| Podiel zobrazení pred → po | Hlavná zložka |")
    print("|---|---|---|---:|---:|---:|---:|---:|---|---|")
    for cid in order[:top]:
        x, y = camp[cid]
        p = parts[cid]
        cells = [signed(p[k]) if k in p else "—" for k in ("demand", "budget", "rank", "impr_other", "ctr")]
        if "onoff" in p:
            cause = "v staršom okne nebežala" if x["impr"] <= 0 else "v novšom okne nebeží"
        elif "zero" in p:
            cause = (f"zobrazuje sa ({num(x['impr'])} → {num(y['impr'])} zobrazení), "
                     f"bez klikov v {'novšom' if y['clicks'] <= 0 else 'staršom'} okne")
        else:
            cause = CLICK_SHORT[main_part(p, y["clicks"] - x["clicks"])[1]] + (f", málo klikov (pod {MIN_CLICKS})"
                                      if min(x["clicks"], y["clicks"]) < MIN_CLICKS else "")
        shares = f"{pct(x['share'])} → {pct(y['share'])}" if x["share"] or y["share"] else "—"
        print(f"| {ba.cell(meta[cid]['name'])} | {meta[cid]['channel']} | {num(x['clicks'])} → {num(y['clicks'])} "
              f"| {' | '.join(cells)} | {shares} | {cause} |")
    rest = order[top:]
    if rest:
        print(f"\nOstatné kampane: {len(rest)}, zmena klikov spolu "
              f"{signed(sum(camp[c][1]['clicks'] - camp[c][0]['clicks'] for c in rest))}.")
    print("\nČísla v stĺpcoch zložiek sú kliky: o koľko zložka pohla klikmi kampane; v riadku dajú spolu zmenu jej "
          "klikov. Dopyt = aukcie, do ktorých kampaň mohla vstúpiť (zobrazenia ÷ podiel zobrazení). Pri kampani "
          f"s menej než {MIN_CLICKS} klikmi v okne rozhoduje náhoda.")
    return 0


# ---------- výpis ----------

def rate(x: float | None, decimals: int = 2) -> str:
    return "—" if x is None else ba.sk_num(x * 100, decimals) + " %"


def main() -> int:
    parser = argparse.ArgumentParser(description="Čo pohlo ROAS alebo cenou za konverziu (Google Ads)")
    parser.add_argument("--client", required=True)
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--end", type=date.fromisoformat)
    parser.add_argument("--vs-end", type=date.fromisoformat)
    parser.add_argument("--lag-days", type=int, default=3)
    parser.add_argument("--metric", choices=["auto", "value", "conv"], default="auto")
    parser.add_argument("--top", type=int, default=15)
    parser.add_argument("--context", type=int, default=0)
    parser.add_argument("--brand")
    parser.add_argument("--clicks", action="store_true")
    args = parser.parse_args()

    with open(ba.CONFIG_PATH, encoding="utf-8") as fh:
        accounts = [a for a in json.load(fh)["accounts"] if a["client"] == args.client]
    if not accounts:
        print(f"Klient '{args.client}' nie je v konfigurácii.")
        return 1
    account = accounts[0]
    customer_id, prefix = account["customer_id"], account.get("campaign_prefix")
    ga = ba.build_client(account.get("login_customer_id", os.environ.get("GOOGLE_ADS_CUSTOMER_ID", ""))).get_service("GoogleAdsService")
    currency = next(iter(ga.search(
        customer_id=customer_id, query="SELECT customer.currency_code FROM customer"))).customer.currency_code

    today = date.today()
    end = args.end or today - timedelta(days=args.lag_days + 1)
    start = end - timedelta(days=args.days - 1)
    vs_end = args.vs_end or start - timedelta(days=1)
    vs_start = vs_end - timedelta(days=args.days - 1)
    windows = {"before": (vs_start, vs_end), "after": (start, end)}
    if args.context > 0:
        windows["ctx"] = (vs_start - timedelta(days=args.days * args.context), vs_start - timedelta(days=1))

    if args.clicks:
        return clicks_report(ga, account, customer_id, prefix, currency, windows, args.days, args.top)

    # Dve samostatné načítania: staršie okno môže byť aj vlani, medzi oknami netreba nič ťahať.
    daily, names, soft_total = {}, {}, 0.0
    for key, (w_start, w_end) in windows.items():
        d, n = fetch_daily(ga, customer_id, w_start, w_end, prefix)
        soft, _ = ba.fetch_conversion_mix(ga, customer_id, w_start, w_end)
        soft = {cid: days for cid, days in soft.items() if cid in d}
        soft_total += sum(s["conv"] for days in soft.values() for s in days.values())
        ba.remove_soft(d, soft)
        daily[key] = d
        names.update(n)

    raw_cost = sum(m["cost"] for k, d in daily.items() if k != "ctx" for s in d.values() for m in s.values())
    raw_value = sum(m["value"] for k, d in daily.items() if k != "ctx" for s in d.values() for m in s.values())
    has_value, metric_source = change_impact.value_metric(account, raw_value, raw_cost, args.metric)
    curve_conv, _ = ba.fetch_lag_curve(ga, customer_id, today, prefix, False)
    curve_value, _ = ba.fetch_lag_curve(ga, customer_id, today, prefix, True) if has_value else ([], {})

    def sums(key: str, cid: str | None = None, cids: set[str] | None = None) -> tuple[dict, float, float]:
        """Súčty okna (účtu, skupiny kampaní `cids` alebo kampane) prepočítané na dozreté, s podielom dozretia."""
        w_start, w_end = windows[key]
        if cid is not None:
            series = daily[key].get(cid, {})
        else:
            series = defaultdict(lambda: {"cost": 0.0, "clicks": 0.0, "conv": 0.0, "value": 0.0})
            for c, s in daily[key].items():
                if cids is not None and c not in cids:
                    continue
                for day, m in s.items():
                    for k in m:
                        series[day][k] += m[k]
        total = ba.window_sum(series, w_start, w_end)
        m_conv = ba.maturity(curve_conv, series, w_start, w_end, today)
        m_value = ba.maturity(curve_value, series, w_start, w_end, today) if has_value else 1.0
        return matured(total, m_conv, m_value), m_conv, m_value

    acc_before, mc_b, mv_b = sums("before")
    acc_after, mc_a, mv_a = sums("after")
    ids = sorted(set(daily["before"]) | set(daily["after"]))
    camp = {cid: (sums("before", cid)[0], sums("after", cid)[0]) for cid in ids}

    metric = "ROAS" if has_value else "cenou za konverziu"
    print(f"# {account['name']} — čo pohlo {metric}\n")
    print(f"Beh {today.isoformat()} · novšie okno {start.isoformat()} až {end.isoformat()} · staršie {vs_start.isoformat()} "
          f"až {vs_end.isoformat()} ({args.days} dní) · mena {currency} · hodnotené cez "
          f"{change_impact.metric_text(has_value, metric_source)}")
    maturity_text = f"zrelosť konverzií staršieho okna {mc_b * 100:.0f} %, novšieho {mc_a * 100:.0f} %"
    if has_value:
        maturity_text += f" (hodnota {mv_b * 100:.0f} % a {mv_a * 100:.0f} %)"
    print(f"Dobiehanie: {maturity_text}; konverzie a hodnota sú prepočítané na dozreté."
          if curve_conv else "Dobiehanie konverzií sa nedalo určiť; čísla sú surové.")
    if soft_total:
        print(f"Mäkké konverzie (košík, zobrazenie stránky a pod.) odpočítané: {ba.sk_num(soft_total, 1)}.")
    print("Skript v účte nič nemení. Zmenu merania nevidí: pred výkladom pozri konverzie po akciách a log klienta.\n")

    # --- 0. Týždeň v kontexte (--context)
    if args.context > 0:
        brand = [fold(b.strip()) for b in (args.brand or "").split(",") if b.strip()]
        all_ids = set().union(*(set(d) for d in daily.values()))
        brand_ids = {cid for cid in all_ids if is_brand(names.get(cid, ""), brand)}
        groups = [("Účet spolu", None)]
        if brand_ids:
            groups += [("Bez brandu", all_ids - brand_ids), ("Brand", brand_ids)]
        unit = "týždňov" if args.days == 7 else f"okien po {args.days} dní"
        c_start, c_end = windows["ctx"]
        print(f"## 0. Týždeň v kontexte\n")
        print(f"Novšie okno {start.isoformat()} až {end.isoformat()}, staršie {vs_start.isoformat()} až "
              f"{vs_end.isoformat()}, priemer {args.context} {unit} {c_start.isoformat()} až {c_end.isoformat()}. "
              f"Konverzie a hodnota dozreté{', brand podľa názvu kampane' if brand_ids else ''}"
              f"{'' if brand_ids else '; brandová kampaň sa nenašla (--brand)'}.\n")
        print(f"| Skupina | Metrika | Novšie | Staršie | Priemer {args.context} {unit} | Zmena oproti staršiemu | "
              f"oproti priemeru |")
        print("|---|---|---:|---:|---:|---:|---:|")
        for label, cids in groups:
            after_g, before_g = sums("after", cids=cids)[0], sums("before", cids=cids)[0]
            ctx_g = sums("ctx", cids=cids)[0]
            for name, a, b, avg, dec in context_rows(after_g, before_g, ctx_g, args.context, has_value):
                fmt = (lambda x: rate(x, 0)) if dec == "pct" else (lambda x, d=dec: ba.sk_num(x, d))
                ch = lambda x, y: ba.sk_pct(x / y - 1) if x is not None and y else "—"     # noqa: E731
                print(f"| {label} | {name} | {fmt(a)} | {fmt(b)} | {fmt(avg)} | {ch(a, b)} | {ch(a, avg)} |")
        print()

    # --- 1. Účet
    d = decompose(acc_before, acc_after, has_value)
    z = cr_z(acc_before, acc_after)
    aov_ok = min(acc_before["conv"], acc_after["conv"]) >= AOV_MIN_CONV
    print("## 1. Účet\n")
    head = "Účinok na ROAS" if has_value else "Účinok na cenu za konverziu"
    print(f"| Metrika | Staršie okno | Novšie okno | Zmena | {head} |")
    print("|---|---:|---:|---:|---:|")

    def line(label: str, b: float | None, a: float | None, fmt, effect: str = "") -> None:
        change = ba.sk_pct(a / b - 1) if a is not None and b else "—"
        print(f"| {label} | {fmt(b)} | {fmt(a)} | {change} | {effect} |")

    money = lambda x: ba.sk_num(x, 0)        # noqa: E731
    line("Náklady", acc_before["cost"], acc_after["cost"], money)
    line("Kliky", acc_before["clicks"], acc_after["clicks"], money)
    mature_label = " (dozreté)" if curve_conv else ""
    line(f"Konverzie{mature_label}", acc_before["conv"], acc_after["conv"], lambda x: ba.sk_num(x, 1))
    if has_value:
        line(f"Hodnota konverzií{mature_label.replace('é', 'á')}", acc_before["value"], acc_after["value"], money)
    per = lambda s, n, dn: s[n] / s[dn] if s[dn] else None        # noqa: E731
    eff = (lambda k: ba.sk_pct(d["effects"][k] - 1) if d else "")  # noqa: E731
    line("CPC", per(acc_before, "cost", "clicks"), per(acc_after, "cost", "clicks"), lambda x: ba.sk_num(x, 2),
         eff("cpc"))
    line("Miera konverzie", per(acc_before, "conv", "clicks"), per(acc_after, "conv", "clicks"), rate, eff("cr"))
    if has_value:
        line("Hodnota konverzie", per(acc_before, "value", "conv"), per(acc_after, "value", "conv"),
             lambda x: ba.sk_num(x, 2), eff("aov"))
        line("**ROAS**", per(acc_before, "value", "cost"), per(acc_after, "value", "cost"),
             lambda x: rate(x, 0), "")
    else:
        line("**Cena za konverziu**", per(acc_before, "cost", "conv"), per(acc_after, "cost", "conv"),
             lambda x: ba.sk_num(x, 2), "")

    if d is None:
        print("\nRozklad sa nedá: v niektorom okne chýbajú kliky, konverzie alebo hodnota.")
    else:
        print(f"\n**Záver:** {conclusion(d, z, aov_ok, has_value)}")
        pairs = list(camp.values())
        for key, num, den in (("cpc", "cost", "clicks"), ("cr", "conv", "clicks")):
            fixed = fixed_mix(pairs, num, den)
            if fixed and abs(d["ratios"][key] / fixed - 1) >= MIX_NOTE:
                print(f"\nMix kampaní: {LABELS[key]} účtu {ba.sk_pct(d['ratios'][key] - 1)}, pri nezmenenom rozložení "
                      f"klikov medzi kampaňami {ba.sk_pct(fixed - 1)}. Zvyšok "
                      f"({ba.sk_pct(d['ratios'][key] / fixed - 1)}) je presun klikov medzi kampaňami, nie zmena v nich.")
        print(f"\n**Kam ďalej:** {NEXT_STEP[d['main']]}.")

    # Ceny produktov z histórie (len e-shopy, ktoré ju majú); chyba čítania rozklad nezastaví
    try:
        import price_history
        price_lines = price_history.price_summary(account["client"], ga, customer_id, vs_start, end, prefix)
    except Exception as exc:
        price_lines = [f"Históriu cien sa nepodarilo načítať ({type(exc).__name__}: {str(exc).splitlines()[0][:100]})."]
    if price_lines:
        print(f"\n**Ceny produktov** ({vs_start.isoformat()} → {end.isoformat()}, detail: "
              f"`price_history.py report --client {account['client']} --from {vs_start.isoformat()} --to "
              f"{end.isoformat()}`):")
        for text in price_lines:
            print(f"- {text}")

    # --- 2. Kampane
    order = sorted(ids, key=lambda cid: -camp[cid][1]["cost"])
    shown = order[:args.top]
    print(f"\n## 2. Kampane (najviac {args.top} podľa nákladov novšieho okna)\n")
    roas_head = "ROAS pred → po" if has_value else "Cena za konv. pred → po"
    print(f"| Kampaň | Náklady (zmena) | {roas_head} | CPC | Miera konverzie | "
          + ("Hodnota konverzie | " if has_value else "") + "Hlavná zložka |")
    print("|---|---:|---|---:|---:|" + ("---:|" if has_value else "") + "---|")
    for cid in shown:
        b, a = camp[cid]
        cost = f"{ba.sk_num(a['cost'])} ({ba.sk_pct(a['cost'] / b['cost'] - 1) if b['cost'] else 'nová'})"
        if has_value:
            eff_text = f"{rate(per(b, 'value', 'cost'), 0)} → {rate(per(a, 'value', 'cost'), 0)}"
        else:
            eff_text = f"{ba.sk_num(per(b, 'cost', 'conv'), 2)} → {ba.sk_num(per(a, 'cost', 'conv'), 2)}"
        thin = min(b["clicks"], a["clicks"]) < MIN_CLICKS
        dc = None if thin else decompose(b, a, has_value)
        cells = [f"{ba.sk_pct(dc['ratios']['cpc'] - 1)}" if dc else "—",
                 f"{ba.sk_pct(dc['ratios']['cr'] - 1)}" if dc else "—"]
        if has_value:
            cells.append(f"{ba.sk_pct(dc['ratios']['aov'] - 1)}" if dc else "—")
        cause = ("v staršom okne nebežala" if not b["clicks"] else
                 f"málo klikov (pod {MIN_CLICKS} v niektorom okne)" if thin else
                 main_cause(dc, cr_z(b, a), min(b["conv"], a["conv"]) >= AOV_MIN_CONV))
        print(f"| {ba.cell(names.get(cid, cid))} | {cost} | {eff_text} | {' | '.join(cells)} | {cause} |")
    rest = order[args.top:]
    if rest:
        print(f"\nOstatné kampane: {len(rest)}, náklady novšieho okna spolu "
              f"{ba.sk_num(sum(camp[c][1]['cost'] for c in rest))}.")
    print("\nZmena zložky je pomer novšieho okna k staršiemu. Účinok = o koľko by sa metrika zmenila, keby sa pohla len "
          "táto zložka; účinky sa násobia na celkovú zmenu. „V rámci náhody“: pri nezmenenej miere konverzie by taký "
          "rozdiel vyšiel náhodou častejšie než v 5 % prípadov.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
