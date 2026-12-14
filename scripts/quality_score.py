#!/usr/bin/env python3
"""
Quality Score: ktorá zložka je slabá, na koľkých peniazoch a čo s ňou (Google Ads)
================================================================================

ÚČEL
    Quality Score je diagnostika, nie cieľ (Google: nevstupuje do aukcie a nemá sa sčítavať). Skript preto
    nepočíta priemerné QS, ale povie, KTORÁ zložka je podpriemerná, NA KOĽKÝCH NÁKLADOCH a kde je príčina:

      1. POKRYTIE — aký podiel nákladov kľúčových slov má QS (zvyšok Google nehodnotí pre málo dát).
      2. ZLOŽKY PODĽA NÁKLADOV — podiel nákladov s QS, kde je očakávaná miera prekliku, relevantnosť reklamy alebo
         skúsenosť s landing page podpriemerná. ⚠️ nad 20 %, ❌ nad 40 % (pracovné prahy).
      3. REKLAMNÉ SKUPINY — náklady na každej podpriemernej zložke a jedna oprava na skupinu v poradí:
         relevantnosť → zhoda slova s reklamou; miera prekliku → texty a piny; landing page → stránka.
      4. SLOVÁ, KTORÉ V NADPISOCH CHÝBAJÚ — slovo s podpriemernou relevantnosťou, ktorého slová (korene, bez
         diakritiky) z väčšej časti nie sú v žiadnom nadpise reklám jeho skupiny. Najjasnejšia oprava.
      5. LANDING PAGES — náklady, kliky a konverzný pomer po URL (Search), URL pod polovicou konverzného pomeru
         účtu, domovská stránka ako cieľ, reklamy so zamietnutím pre cieľovú stránku a stavový kód top URL.
     5a. OBSAH TOP STRÁNOK — strojová kontrola HTML piatich URL s najväčšími nákladmi (scripts/page_checks.py),
         bez skóre, výsledok áno / nie / neoverené: najdrahšie slovo skupín, ktoré na stránku vedú, v title
         a v H1; čísla z bežiacich nadpisov na stránke; formulár a počet polí; telefón; viewport; hodnotenie
         v štruktúrovaných dátach; článok ako cieľ; pri účte na dopyty stránka bez formulára aj telefónu.
     5b. MOBIL A POČÍTAČ — miera konverzie mobilu oproti počítaču za 90 dní po kampaniach (Search, Shopping, PMax),
         nález len mimo náhody. Zadanie na mobilnú stránku, nie na ponuky; bez merania telefonátov upozorní,
         že časť rozdielu môže byť meranie.
      6. ROVNAKÉ SLOVO V RÔZNYCH SKUPINÁCH — slovo s rozdielnym hodnotením zložiek v dvoch skupinách; rozdiel
         ukazuje na reklamu alebo stránku, ktorou sa skupiny líšia.
      7. STAV SLOV PODĽA GOOGLU — dôvody, pre ktoré Google slovo nezobrazuje naplno (zriedka zobrazované, nízka
         kvalita, ponuka pod prvou stránkou, blokované negatívom kampane, zamietnuté…), s počtom slov a ich
         nákladmi v okne. Číta všetky zapnuté slová, aj tie bez zobrazení (tie v častiach 1–6 chýbajú).

    Opravy sa radia podľa nákladov slov, ktorých sa týkajú; hodnota bodu QS sa nevymýšľa.

    MERANIE OPRAVY (--measure DÁTUM --groups …): Google ukladá dennú históriu QS po zložkách. Pre zmenené skupiny
    ukáže QS a zložky v posledný deň s hodnotením pred zmenou a dnes, a CPC, CTR a podiel zobrazení v rovnako
    dlhých oknách pred a po zmene oproti kontrolnej skupine (slabé skupiny v tých istých kampaniach, na ktoré nikto
    nesiahol). Rozdiel zmeny CPC zmenených a kontrolných skupín je odhad toho, čo patrí oprave. Kontrola po 14 dňoch
    (skorý signál) a po 30 dňoch.

    Skript LEN ČÍTA a v účte nič nemení. Výklad: `operations/playbooks/ppc-audit-skill.md`, krok 6.

POUŽITIE
    python3 scripts/quality_score.py --client klimaservis
    python3 scripts/quality_score.py --client svetloshop --days 60 --no-http
    python3 scripts/quality_score.py --customer-id 1234567890 --login-customer-id 1234567890
    python3 scripts/quality_score.py --client klimaservis --measure 2026-10-18 --groups 1000006277
    python3 scripts/quality_score.py --client klimaservis --measure 2026-10-18 --groups "klimatizácia-generic_phrase"

OBMEDZENIA
    - Zložky QS sa po zmene reklamy, slova či stránky menia 2–4 týždne; čo sa menilo nedávno (log), nehodnoť.
      Relevantnosť reklamy sa po úprave nadpisov môže pohnúť aj na druhý deň, landing page najpomalšie.
    - QS sa počíta na dopytoch v presnej zhode s textom slova: zmena typu zhody ani vylučujúce slová ho nezmenia.
    - Meranie: kontrolná skupina nevie, čo sa v nej medzičasom zmenilo (pozri log a archív zmien). Pri malom počte
      klikov je rozdiel CPC šum; skript to označí. Podiel zobrazení pod 10 % v oboch oknách Google nevie presne.
    - Zhoda slov s nadpismi je hrubá (koreň = prvých 5 písmen bez diakritiky). Je to podnet, nie verdikt.
    - Stavový kód 403/429 nie je dôkaz nefunkčnej stránky (ochrana proti robotom); rozhoduje zamietnutie od Googlu.
    - Landing page s dobrým hodnotením Googlu môže nepredávať: hodnotenie meria relevanciu a použiteľnosť.
    - Časť 5a vidí len HTML zo servera: formulár alebo obsah dopĺňaný skriptom je „neoverené“ alebo „v HTML nie
      je“, nie dôkaz, že na stránke chýba. Rýchlosť, poradie prvkov a zrozumiteľnosť ponuky nehodnotí.
"""

from __future__ import annotations
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import json
import os
import re
import sys
import unicodedata
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from budget_advisor import build_client, cell, fetch_counted_actions, sk_num   # rovnaký priečinok
from performance_drivers import Z_LIMIT, cr_z                      # rovnaký priečinok
from search_structure import load_accounts                         # rovnaký priečinok
import page_checks                                                 # rovnaký priečinok

PARTS = {"ctr": "Očakávaná miera prekliku", "rel": "Relevantnosť reklamy", "lp": "Skúsenosť s landing page"}
WARN, FAIL = 0.20, 0.40           # podiel nákladov s QS na podpriemernej zložke
HEADLINE_COVER = 0.5              # slovo „chýba v nadpisoch“, keď je v nich menej než polovica jeho koreňov
ROOT = 5                          # koreň slova = prvých 5 písmen (hrubé zjednotenie tvarov)
STOPWORDS = {"a", "i", "na", "v", "vo", "pre", "pro", "s", "so", "z", "zo", "do", "od", "k", "ku", "o", "za", "pri",
             "the", "in", "for", "near", "me", "cena", "ceny"}
LP_MIN_CLICKS = 30
DESTINATION_TOPICS = ("DESTINATION", "LANDING_PAGE")
HTTP_TOP = 5
# Mobil oproti počítaču (časť 5b): signál pre web, nie pre ponuky. Smart Bidding horší mobil len menej ponúkne,
# stratu objemu nevyrieši. 90 dní, nález len mimo náhody (|z| ≥ 1,96) a pri dostatku klikov na oboch zariadeniach.
DEVICE_DAYS = 90
DEVICE_MIN_CLICKS = 100
DEVICE_MIN_CONV = 10              # pod 10 konverziami spolu test náhody neplatí (napr. kategória s 2 konverziami)
DEVICE_FAIL = 0.5                 # mobil pod polovicou miery konverzie počítača
DEVICE_WARN = 2 / 3
DEVICE_CHANNELS = ("SEARCH", "SHOPPING", "PERFORMANCE_MAX")


def device_gap(desktop: dict, mobile: dict) -> dict | None:
    """Miera konverzie mobilu oproti počítaču. `desktop`/`mobile` = {"clicks", "conv"}.

    Vracia {"ratio", "z", "state"}: ❌ mobil pod polovicou, ⚠️ pod dvomi tretinami, oboje len mimo náhody;
    „v rámci náhody“ pri rozdiele, ktorý môže byť náhoda; „málo konverzií“ pod DEVICE_MIN_CONV spolu; ✅ inak.
    None pod DEVICE_MIN_CLICKS na niektorom zariadení alebo bez konverzií na počítači.
    """
    if min(desktop["clicks"], mobile["clicks"]) < DEVICE_MIN_CLICKS or desktop["conv"] <= 0:
        return None
    ratio = (mobile["conv"] / mobile["clicks"]) / (desktop["conv"] / desktop["clicks"])
    z = cr_z(desktop, mobile)
    significant = z is not None and abs(z) >= Z_LIMIT
    if desktop["conv"] + mobile["conv"] < DEVICE_MIN_CONV and ratio < DEVICE_WARN:
        state = "málo konverzií"
    elif ratio < DEVICE_FAIL and significant:
        state = "❌"
    elif ratio < DEVICE_WARN and significant:
        state = "⚠️"
    elif ratio < DEVICE_WARN:
        state = "v rámci náhody"
    else:
        state = "✅"
    return {"ratio": ratio, "z": z, "state": state}


def roots(text: str) -> set[str]:
    plain = "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c))
    return {w[:ROOT] for w in re.findall(r"\w+", plain) if w not in STOPWORDS and len(w) > 2}


def missing_in_headlines(keyword: str, headline_roots: set[str]) -> bool:
    """Väčšina koreňov slova nie je v žiadnom nadpise skupiny."""
    r = roots(keyword)
    return bool(r) and len(r & headline_roots) / len(r) < HEADLINE_COVER


def part_shares(keywords: list[dict]) -> tuple[float, dict[str, float]]:
    """(náklady s QS, podiel týchto nákladov na podpriemernej zložke po zložkách)."""
    scored = [k for k in keywords if k["qs"]]
    total = sum(k["cost"] for k in scored)
    return total, {p: (sum(k["cost"] for k in scored if k[p] == "BELOW_AVERAGE") / total if total else 0.0)
                   for p in PARTS}


def grade(share: float) -> str:
    return "❌" if share > FAIL else "⚠️" if share > WARN else "✅"


def fix_for(k: dict) -> str | None:
    """Jedna oprava na slovo, v poradí: relevantnosť, landing page, miera prekliku.

    Miera prekliku býva dôsledok: po zhode slova s reklamou a lepšej stránke sa často pohne sama."""
    if k["rel"] == "BELOW_AVERAGE":
        return "zhoda slova s reklamou"
    if k["lp"] == "BELOW_AVERAGE":
        return "landing page"
    if k["ctr"] == "BELOW_AVERAGE":
        return "texty a piny"
    return None


def norm_kw(text: str) -> str:
    return " ".join(text.lower().strip("[]\"+ ").split())


def cross_group(keywords: list[dict]) -> list[tuple[str, list[dict]]]:
    """Slová s QS vo viacerých skupinách, ktoré majú niektorú zložku hodnotenú inak. Zoradené podľa nákladov."""
    by_text: dict[str, list[dict]] = defaultdict(list)
    for k in keywords:
        if k["qs"]:
            by_text[norm_kw(k["text"])].append(k)
    out = []
    for text, ks in by_text.items():
        if len({k["ag"] for k in ks}) < 2:
            continue
        if any(len({k[p] for k in ks}) > 1 for p in PARTS):
            out.append((text, sorted(ks, key=lambda k: -k["cost"])))
    return sorted(out, key=lambda x: -sum(k["cost"] for k in x[1]))


# ---------- meranie opravy ----------

IS_FLOOR = 0.0999                 # Google vracia 0,0999 pre podiel zobrazení pod 10 %
MEASURE_MIN_CLICKS = 30           # menej klikov v okne = rozdiel CPC je šum


def before_now(rows: list[dict], change: str) -> tuple[dict | None, dict | None]:
    """Posledný deň s hodnotením pred dňom zmeny a posledný deň s hodnotením vôbec (riadky jedného slova)."""
    scored = sorted((r for r in rows if r["qs"]), key=lambda r: r["date"])
    before = [r for r in scored if r["date"] < change]
    return (before[-1] if before else None), (scored[-1] if scored else None)


def window_stats(rows: list[dict], start: str, end: str) -> dict:
    """Kliky, zobrazenia, náklady, CPC, CTR a podiel zobrazení za okno (vrátane krajných dní)."""
    w = [r for r in rows if start <= r["date"] <= end]
    impr = sum(r["impr"] for r in w)
    clicks = sum(r["clicks"] for r in w)
    cost = sum(r["cost"] for r in w)
    # Podiel zobrazení: zobrazenia / zobrazenia, na ktoré mala reklama nárok (odvodené z denného podielu).
    eligible = sum(r["impr"] / r["is_"] for r in w if r["is_"] and r["impr"])
    with_is = sum(r["impr"] for r in w if r["is_"] and r["impr"])
    return {"impr": impr, "clicks": clicks, "cost": cost,
            "cpc": cost / clicks if clicks else None, "ctr": clicks / impr if impr else None,
            "is_": with_is / eligible if eligible else None}


def pct_change(before: float | None, after: float | None) -> float | None:
    if before is None or after is None or not before:
        return None
    return after / before - 1


def is_unreliable(before: float | None, after: float | None) -> bool:
    """Podiel zobrazení pod 10 % v oboch oknách Google presne nevykazuje."""
    return before is not None and after is not None and before <= IS_FLOOR + 1e-9 and after <= IS_FLOOR + 1e-9


def pick_control(weak: dict[int, int], changed: set[int]) -> tuple[set[int], str]:
    """Kontrolná skupina: slabé skupiny (ag → campaign id) v kampaniach zmenených skupín, inak v celom účte."""
    campaigns = {weak.get(ag) for ag in changed}
    same = {ag for ag, c in weak.items() if ag not in changed and c in campaigns}
    if same:
        return same, "slabé skupiny v tých istých kampaniach"
    rest = {ag for ag in weak if ag not in changed}
    return rest, ("slabé skupiny z celého účtu (v kampaniach zmenených skupín žiadna nie je)" if rest
                  else "žiadna (v účte nie je ďalšia slabá skupina)")


def check_label(days: int) -> str:
    if days < 7:
        return "príliš skoro, zložky sa ešte ustaľujú"
    if days < 14:
        return "skorý signál pred kontrolou po 14 dňoch"
    if days < 30:
        return "kontrola po 14 dňoch (skorý signál)"
    return "kontrola po 30 dňoch"


def measure(ga, customer_id: str, prefix: str | None, change: date, tokens: list[str]) -> int:
    end = date.today() - timedelta(days=1)
    days = (end - change).days
    if days < 1:
        print("Po dni zmeny ešte nie je celý deň dát.")
        return 1
    after_start, after_end = change + timedelta(days=1), end
    before_end = change - timedelta(days=1)
    before_start = before_end - timedelta(days=days - 1)
    rows = []
    for r in ga.search(customer_id=customer_id, query=f"""
            SELECT segments.date, campaign.id, campaign.name, ad_group.id, ad_group.name,
                   ad_group_criterion.criterion_id, ad_group_criterion.keyword.text,
                   metrics.historical_quality_score, metrics.historical_creative_quality_score,
                   metrics.historical_landing_page_quality_score, metrics.historical_search_predicted_ctr,
                   metrics.impressions, metrics.clicks, metrics.cost_micros, metrics.search_impression_share
            FROM keyword_view
            WHERE segments.date BETWEEN '{before_start.isoformat()}' AND '{end.isoformat()}'
              AND campaign.experiment_type = 'BASE' AND campaign.advertising_channel_type = 'SEARCH'"""):
        if prefix and not r.campaign.name.startswith(prefix):
            continue
        m = r.metrics
        rows.append({"date": r.segments.date, "cid": r.campaign.id, "campaign": r.campaign.name,
                     "ag": r.ad_group.id, "ad_group": r.ad_group.name, "kid": r.ad_group_criterion.criterion_id,
                     "text": r.ad_group_criterion.keyword.text, "qs": m.historical_quality_score,
                     "rel": m.historical_creative_quality_score.name,
                     "lp": m.historical_landing_page_quality_score.name,
                     "ctr": m.historical_search_predicted_ctr.name, "impr": m.impressions, "clicks": m.clicks,
                     "cost": m.cost_micros / 1e6, "is_": m.search_impression_share})
    names = {r["ag"]: (r["campaign"], r["ad_group"]) for r in rows}
    changed = {ag for ag, (_, n) in names.items() for t in tokens if t == str(ag) or t == n}
    unknown = [t for t in tokens if not any(t == str(ag) or t == n for ag, (_, n) in names.items())]
    if unknown:
        print(f"Skupiny bez dát v okne (ID alebo presný názov): {', '.join(unknown)}")
    if not changed:
        return 1

    by_kw: dict[tuple[int, int], list[dict]] = defaultdict(list)
    for r in rows:
        by_kw[(r["ag"], r["kid"])].append(r)
    weak: dict[int, int] = {}                     # skupina → kampaň, ak mala pred zmenou podpriemernú zložku
    for (ag, _), krows in by_kw.items():
        b, _now = before_now(krows, change.isoformat())
        if b and any(b[p] == "BELOW_AVERAGE" for p in PARTS):
            weak[ag] = b["cid"]
    for ag in changed:                            # aj zmenená skupina bez slabej zložky určuje kampaň kontroly
        weak.setdefault(ag, next(r["cid"] for r in rows if r["ag"] == ag))
    control, control_note = pick_control(weak, changed)

    print(f"# Meranie opravy Quality Score — zmena {change.isoformat()}\n")
    print(f"Dní po zmene: {days} ({check_label(days)}). Deň zmeny sa nepočíta. Okná: pred "
          f"{before_start.isoformat()} až {before_end.isoformat()}, po {after_start.isoformat()} až "
          f"{after_end.isoformat()}. Skript v účte nič nemení.\n")
    print("Zmenené skupiny: " + "; ".join(f"{cell(names[ag][0])} / {cell(names[ag][1])}" for ag in sorted(changed)))
    print(f"Kontrolná skupina ({len(control)}): {control_note}.\n")

    print("## 1. Quality Score a zložky (posledný deň s hodnotením pred zmenou → dnes)\n")
    print("| Skupina | Kľúčové slovo | QS | Relevantnosť | Landing page | Miera prekliku | Náklady po zmene |")
    print("|---|---|---|---|---|---|---:|")
    short = {"ABOVE_AVERAGE": "nad", "AVERAGE": "priem.", "BELOW_AVERAGE": "pod"}
    lines = []
    for (ag, _), krows in by_kw.items():
        if ag not in changed:
            continue
        b, now = before_now(krows, change.isoformat())
        if not b and not now:
            continue
        cost_after = sum(r["cost"] for r in krows if r["date"] > change.isoformat())

        def arrow(p: str) -> str:
            x = short.get(b[p], "—") if b else "—"
            y = short.get(now[p], "—") if now else "—"
            return x if x == y else f"{x} → **{y}**"
        qs_b = b["qs"] if b else "—"
        qs_n = now["qs"] if now else "—"
        lines.append((cost_after, f"| {cell(names[ag][1])} | {cell(krows[0]['text'])} | "
                      f"{qs_b if qs_b == qs_n else f'{qs_b} → **{qs_n}**'} | {arrow('rel')} | {arrow('lp')} | "
                      f"{arrow('ctr')} | {sk_num(cost_after)} |"))
    for _, line in sorted(lines, key=lambda x: -x[0]):
        print(line)
    if not lines:
        print("| zmenené skupiny nemajú v okne slovo s hodnotením | | | | | | |")
    print("\nPomlčka = málo dopytov v presnej zhode na hodnotenie, nie zhoršenie. Porovnávaj zložku, na ktorú zmena "
          "mierila: relevantnosť a mieru prekliku po úprave reklám, landing page po zmene URL alebo stránky.\n")

    print("## 2. CPC, CTR a podiel zobrazení (rovnako dlhé okná)\n")
    cur = account_currency(ga, customer_id)
    a, z = before_start.isoformat(), before_end.isoformat()
    c, e = after_start.isoformat(), after_end.isoformat()
    stats = {}
    for label, ags in (("Zmenené", changed), ("Kontrola", control)):
        sub = [r for r in rows if r["ag"] in ags]
        stats[label] = (window_stats(sub, a, z), window_stats(sub, c, e))
    print("| Skupiny | Kliky pred → po | CPC pred → po | Zmena CPC | CTR pred → po | Podiel zobrazení pred → po |")
    print("|---|---|---|---:|---|---|")
    for label, (s0, s1) in stats.items():
        if label == "Kontrola" and not control:
            continue
        ch = pct_change(s0["cpc"], s1["cpc"])
        is_txt = (f"{fmt_share(s0['is_'])} → {fmt_share(s1['is_'])}"
                  + (" (pod 10 %, nespoľahlivé)" if is_unreliable(s0["is_"], s1["is_"]) else ""))
        print(f"| {label} | {sk_num(s0['clicks'])} → {sk_num(s1['clicks'])} | {fmt_money(s0['cpc'], cur)} → "
              f"{fmt_money(s1['cpc'], cur)} | {fmt_pct(ch)} | {fmt_share(s0['ctr'])} → {fmt_share(s1['ctr'])} | {is_txt} |")
    ch_c = pct_change(stats["Zmenené"][0]["cpc"], stats["Zmenené"][1]["cpc"])
    ch_k = pct_change(stats["Kontrola"][0]["cpc"], stats["Kontrola"][1]["cpc"]) if control else None
    few = min(stats["Zmenené"][0]["clicks"], stats["Zmenené"][1]["clicks"]) < MEASURE_MIN_CLICKS
    if ch_c is not None and ch_k is not None:
        diff = (ch_c - ch_k) * 100
        print(f"\nOprave patrí odhadom **{f'{diff:+.1f}'.replace('.', ',')} p. b.** zmeny CPC (zmenené "
              f"{fmt_pct(ch_c)}, kontrola {fmt_pct(ch_k)}); zvyšok je pohyb celého účtu alebo sezóna.")
    else:
        print("\nRozdiel proti kontrole sa nedá spočítať (chýba kontrolná skupina alebo kliky v niektorom okne).")
    if few:
        print(f"⚠️ Zmenené skupiny majú v niektorom okne menej ako {MEASURE_MIN_CLICKS} klikov: rozdiel CPC je skôr "
              f"šum než efekt. Rozhoduje posun zložky v časti 1.")
    print("\nKontrolná skupina nevie, čo sa v nej medzičasom menilo: over log klienta a archív zmien.")
    return 0


# ---------- stav slov podľa Googlu (časť 7) ----------

STATUS_PREFIX = "AD_GROUP_CRITERION_"
STATUS_EXAMPLES = 5
# Dôvod → (popis, čo s tým). Poradie = poradie vo výpise pri rovnakých nákladoch: najprv to, čo slovo zastaví.
STATUS_REASONS = {
    "DISAPPROVED": ("zamietnuté", "oprav podľa zásady; nezobrazuje sa vôbec"),
    "CAMPAIGN_CRITERION_NEGATIVE": ("blokované vylučujúcim slovom kampane",
                                    "negatívum alebo slovo je navyše: scripts/negative_conflicts.py"),
    "NEGATIVE": ("blokované vylučujúcim slovom skupiny", "negatívum alebo slovo je navyše: scripts/negative_conflicts.py"),
    "PAUSED_DUE_TO_LOW_ACTIVITY": ("pozastavené Googlom pre nízku aktivitu", "slovo dlho bez zobrazení: odstrániť alebo zapnúť vedome"),
    "BELOW_FIRST_PAGE_BID": ("ponuka pod odhadom prvej stránky",
                             "pri ručnej ponuke ju porovnaj s odhadom; pri Smart Biddingu je to cieľ alebo strop CPC"),
    "LOW_QUALITY": ("nízka kvalita", "zložky QS slova v častiach 2–4; oprava reklamy alebo stránky, nie ponuky"),
    "RARELY_SERVED": ("zriedka zobrazované", "málo hľadané alebo prekryté iným slovom; nie je to chyba, kým ostatné slová "
                                             "skupiny bežia"),
    "RESTRICTED": ("obmedzené zásadou", "beží len časti publika alebo krajín; over zásadu v rozhraní"),
    "UNDER_REVIEW": ("v posudzovaní", "počkaj; ak trvá dlhšie než 2 pracovné dni, over v rozhraní"),
    "PENDING_REVIEW": ("čaká na posúdenie", "počkaj; ak trvá dlhšie než 2 pracovné dni, over v rozhraní"),
}


def reason_key(name: str) -> str:
    """Názov dôvodu bez predpony zdroja (AD_GROUP_CRITERION_LOW_QUALITY → LOW_QUALITY)."""
    return name[len(STATUS_PREFIX):] if name.startswith(STATUS_PREFIX) else name


def status_summary(words: list[dict]) -> list[dict]:
    """Zoskupí slová podľa dôvodu stavu. Slovo s dvoma dôvodmi je v oboch riadkoch (súčet riadkov preto nie je počet
    slov). Radí podľa nákladov, potom podľa poradia v STATUS_REASONS, neznáme dôvody na konci podľa počtu."""
    order = {k: i for i, k in enumerate(STATUS_REASONS)}
    by: dict[str, dict] = {}
    for w in words:
        for reason in {reason_key(r) for r in w["reasons"]}:
            g = by.setdefault(reason, {"reason": reason, "count": 0, "cost": 0.0, "words": []})
            g["count"] += 1
            g["cost"] += w["cost"]
            g["words"].append(w)
    out = sorted(by.values(), key=lambda g: (-g["cost"], order.get(g["reason"], len(order)), -g["count"], g["reason"]))
    for g in out:
        g["words"] = sorted(g["words"], key=lambda w: (-w["cost"], w["text"]))[:STATUS_EXAMPLES]
    return out


def fetch_keyword_status(ga, customer_id: str, prefix: str | None, live: str) -> list[dict]:
    """Všetky zapnuté kľúčové slová bežiacich vyhľadávacích kampaní so stavom podľa Googlu (bez metrík, aj bez zobrazení)."""
    words = []
    for r in ga.search(customer_id=customer_id, query=f"""
            SELECT campaign.name, campaign.status, campaign.experiment_type, campaign.advertising_channel_type,
                   ad_group.id, ad_group.name, ad_group.status, ad_group_criterion.criterion_id,
                   ad_group_criterion.keyword.text, ad_group_criterion.primary_status,
                   ad_group_criterion.primary_status_reasons
            FROM ad_group_criterion WHERE {live} AND ad_group_criterion.status = 'ENABLED'
              AND ad_group_criterion.type = 'KEYWORD' AND ad_group_criterion.negative = FALSE"""):
        if prefix and not r.campaign.name.startswith(prefix):
            continue
        c = r.ad_group_criterion
        words.append({"campaign": r.campaign.name, "ag": r.ad_group.id, "ad_group": r.ad_group.name,
                      "id": c.criterion_id, "text": c.keyword.text, "status": c.primary_status.name,
                      "reasons": [x.name for x in c.primary_status_reasons], "cost": 0.0})
    return words


def print_status(words: list[dict], costs: dict[tuple[int, int], float]) -> None:
    """Časť 7. `costs` = náklady slova v okne podľa (skupina, ID slova); slovo bez zobrazení má 0."""
    print("\n## 7. Stav slov podľa Googlu\n")
    if not words:
        print("Bežiace vyhľadávacie kampane nemajú zapnuté kľúčové slová.")
        return
    for w in words:
        w["cost"] = costs.get((w["ag"], w["id"]), 0.0)
    flagged = [w for w in words if w["reasons"]]
    states: dict[str, int] = defaultdict(int)
    for w in words:
        states[w["status"]] += 1
    print(f"Zapnuté slová: {len(words)}, z toho s dôvodom obmedzenia {len(flagged)}. Stav: "
          + ", ".join(f"{k} {v}" for k, v in sorted(states.items(), key=lambda x: -x[1])) + "."
          + (" UNKNOWN = stav novší než verzia API v knižnici google-ads." if "UNKNOWN" in states else "") + "\n")
    if not flagged:
        print("Google pri žiadnom slove neuvádza dôvod obmedzenia.")
        return
    print("| Dôvod | Slová | Náklady v okne | Príklady (náklady) | Čo s tým |")
    print("|---|---:|---:|---|---|")
    for g in status_summary(flagged):
        label, advice = STATUS_REASONS.get(g["reason"], (g["reason"], "hodnota mimo zoznamu skriptu; over v rozhraní"))
        if g["reason"] == "UNKNOWN":
            label, advice = "UNKNOWN", "dôvod novší než verzia API v knižnici google-ads; over v rozhraní"
        examples = "; ".join(f"{w['text']} ({sk_num(w['cost'])})" for w in g["words"])
        print(f"| {label} | {g['count']} | {sk_num(g['cost'])} | {cell(examples)} | {advice} |")
    print("\nSlovo s viacerými dôvodmi je vo viacerých riadkoch. Náklady hovoria, či ide o slovo, ktoré účet živí, alebo "
          "o chvost bez zobrazení: zriedka zobrazované slová s nulou nákladov sú hygiena, nízka kvalita na slove "
          "s nákladmi je oprava reklamy alebo stránky. Či slovo blokuje negatívum, over cez scripts/negative_conflicts.py.")


def account_currency(ga, customer_id: str) -> str:
    """Mena účtu (customer.currency_code); pri chybe prázdna, radšej nič než zlá mena."""
    try:
        return next(iter(ga.search(customer_id=customer_id, query="SELECT customer.currency_code FROM customer"))
                    ).customer.currency_code or ""
    except Exception:
        return ""


def fmt_money(x: float | None, currency: str = "") -> str:
    return "—" if x is None else (f"{x:.2f}".replace(".", ",") + (f" {currency}" if currency else ""))


def fmt_pct(x: float | None) -> str:
    return "—" if x is None else f"{x * 100:+.1f} %".replace(".", ",")


def fmt_share(x: float | None) -> str:
    return "—" if x is None else f"{x * 100:.1f} %".replace(".", ",")


def pct1(x: float) -> str:
    return f"{x * 100:.1f} %".replace(".", ",")


def clean_url(url: str) -> str:
    return url.split("{ignore}")[0].split("?")[0].rstrip("/") or url


def is_home(url: str) -> bool:
    return bool(re.match(r"^https?://[^/]+$", clean_url(url)))


def main() -> int:
    parser = argparse.ArgumentParser(description="Quality Score po zložkách (Google Ads)")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--client")
    target.add_argument("--customer-id")
    parser.add_argument("--login-customer-id", default=os.environ.get("GOOGLE_ADS_CUSTOMER_ID"))
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--no-http", action="store_true", help="nekontrolovať stavový kód landing pages")
    parser.add_argument("--json")
    parser.add_argument("--measure", type=date.fromisoformat, metavar="YYYY-MM-DD",
                        help="meranie opravy: dátum zmeny (deň zmeny sa nepočíta do žiadneho okna)")
    parser.add_argument("--groups", help="zmenené reklamné skupiny pri --measure: ID alebo presné názvy, čiarkou")
    args = parser.parse_args()
    if bool(args.measure) != bool(args.groups):
        parser.error("--measure a --groups patria k sebe")

    if args.client:
        accounts = [a for a in load_accounts() if a["client"] == args.client]
        if not accounts:
            print(f"Klient '{args.client}' nie je v konfigurácii.")
            return 1
        account = accounts[0]
    else:
        account = {"customer_id": args.customer_id, "login_customer_id": args.login_customer_id}
    customer_id, prefix = account["customer_id"], account.get("campaign_prefix")
    ga = build_client(account.get("login_customer_id") or os.environ["GOOGLE_ADS_CUSTOMER_ID"]).get_service("GoogleAdsService")
    if args.measure:
        return measure(ga, customer_id, prefix, args.measure, [t.strip() for t in args.groups.split(",") if t.strip()])
    end = date.today() - timedelta(days=1)
    start = end - timedelta(days=args.days - 1)
    window = f"segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'"
    live = ("campaign.status = 'ENABLED' AND ad_group.status = 'ENABLED' AND campaign.experiment_type = 'BASE' "
            "AND campaign.advertising_channel_type = 'SEARCH'")

    status_words = fetch_keyword_status(ga, customer_id, prefix, live)
    keywords = []
    for r in ga.search(customer_id=customer_id, query=f"""
            SELECT campaign.name, ad_group.id, ad_group.name, ad_group_criterion.criterion_id,
                   ad_group_criterion.keyword.text,
                   ad_group_criterion.quality_info.quality_score, ad_group_criterion.quality_info.search_predicted_ctr,
                   ad_group_criterion.quality_info.creative_quality_score,
                   ad_group_criterion.quality_info.post_click_quality_score, metrics.cost_micros, metrics.clicks
            FROM keyword_view WHERE {window} AND {live} AND ad_group_criterion.status = 'ENABLED'
              AND metrics.impressions > 0"""):
        if prefix and not r.campaign.name.startswith(prefix):
            continue
        q = r.ad_group_criterion.quality_info
        keywords.append({"campaign": r.campaign.name, "ag": r.ad_group.id, "ad_group": r.ad_group.name,
                         "id": r.ad_group_criterion.criterion_id,
                         "text": r.ad_group_criterion.keyword.text, "qs": q.quality_score,
                         "ctr": q.search_predicted_ctr.name, "rel": q.creative_quality_score.name,
                         "lp": q.post_click_quality_score.name, "cost": r.metrics.cost_micros / 1e6})
    kw_costs: dict[tuple[int, int], float] = defaultdict(float)
    for k in keywords:
        kw_costs[(k["ag"], k["id"])] += k["cost"]
    if not keywords:
        print("Účet nemá v okne vyhľadávacie kľúčové slová so zobrazeniami.")
        print_status(status_words, kw_costs)     # práve vtedy je dôvod stavu to hlavné
        return 0
    if not sum(k["cost"] for k in keywords):
        # Zobrazenia bez jediného kliku: zložky sa vážia nákladmi, takže nie je čo vážiť.
        print("Kľúčové slová mali v okne zobrazenia, ale žiadne náklady; zložky QS sa vážia nákladmi, nie je čo hodnotiť.")
        print_status(status_words, kw_costs)
        return 0

    headline_roots: dict[int, set[str]] = defaultdict(set)
    ag_headlines: dict[int, list[str]] = defaultdict(list)
    ag_url: dict[int, tuple[float, str]] = {}
    policy = []
    for r in ga.search(customer_id=customer_id, query=f"""
            SELECT campaign.name, ad_group.id, ad_group.name, ad_group_ad.ad.id, ad_group_ad.ad.final_urls,
                   ad_group_ad.ad.responsive_search_ad.headlines, ad_group_ad.policy_summary.approval_status,
                   ad_group_ad.policy_summary.policy_topic_entries, metrics.cost_micros
            FROM ad_group_ad WHERE {window} AND {live} AND ad_group_ad.status = 'ENABLED'
              AND ad_group_ad.ad.type = 'RESPONSIVE_SEARCH_AD'"""):
        if prefix and not r.campaign.name.startswith(prefix):
            continue
        ad = r.ad_group_ad
        for h in ad.ad.responsive_search_ad.headlines:
            headline_roots[r.ad_group.id] |= roots(h.text)
            if h.text not in ag_headlines[r.ad_group.id]:
                ag_headlines[r.ad_group.id].append(h.text)
        url = ad.ad.final_urls[0] if ad.ad.final_urls else ""
        cost = r.metrics.cost_micros / 1e6
        if url and cost >= ag_url.get(r.ad_group.id, (-1, ""))[0]:
            ag_url[r.ad_group.id] = (cost, clean_url(url))
        topics = [e.topic for e in ad.policy_summary.policy_topic_entries if any(t in e.topic.upper() for t in DESTINATION_TOPICS)]
        if ad.policy_summary.approval_status.name != "APPROVED" and topics:
            policy.append((r.campaign.name, r.ad_group.name, url, ", ".join(topics)))

    pages: dict[str, dict] = defaultdict(lambda: {"cost": 0.0, "clicks": 0.0, "conv": 0.0})
    for r in ga.search(customer_id=customer_id, query=f"""
            SELECT campaign.name, campaign.advertising_channel_type, landing_page_view.unexpanded_final_url,
                   metrics.cost_micros, metrics.clicks, metrics.conversions
            FROM landing_page_view WHERE {window} AND campaign.advertising_channel_type = 'SEARCH'
              AND metrics.impressions > 0"""):
        if prefix and not r.campaign.name.startswith(prefix):
            continue
        p = pages[clean_url(r.landing_page_view.unexpanded_final_url)]
        p["cost"] += r.metrics.cost_micros / 1e6
        p["clicks"] += r.metrics.clicks
        p["conv"] += r.metrics.conversions

    dev_start = end - timedelta(days=DEVICE_DAYS - 1)
    devices: dict[str, dict[str, dict]] = defaultdict(lambda: defaultdict(lambda: {"clicks": 0.0, "conv": 0.0}))
    for r in ga.search(customer_id=customer_id, query=f"""
            SELECT campaign.name, segments.device, metrics.clicks, metrics.conversions
            FROM campaign WHERE segments.date BETWEEN '{dev_start.isoformat()}' AND '{end.isoformat()}'
              AND campaign.experiment_type = 'BASE' AND metrics.clicks > 0
              AND campaign.advertising_channel_type IN ({", ".join(f"'{c}'" for c in DEVICE_CHANNELS)})"""):
        if prefix and not r.campaign.name.startswith(prefix):
            continue
        for key in (r.campaign.name, "(účet spolu)"):
            d = devices[key][r.segments.device.name]
            d["clicks"] += r.metrics.clicks
            d["conv"] += r.metrics.conversions
    calls_tracked = any(a["category"] == "PHONE_CALL_LEAD" for a in fetch_counted_actions(ga, customer_id))

    # ---------- výpočty ----------
    total = sum(k["cost"] for k in keywords)
    scored_cost, shares = part_shares(keywords)
    groups: dict[int, dict] = {}
    for k in keywords:
        g = groups.setdefault(k["ag"], {"campaign": k["campaign"], "name": k["ad_group"], "cost": 0.0,
                                        "parts": {p: 0.0 for p in PARTS}, "fixes": defaultdict(float),
                                        "missing": [], "url": ag_url.get(k["ag"], (0, ""))[1]})
        g["cost"] += k["cost"]
        if not k["qs"]:
            continue
        for p in PARTS:
            if k[p] == "BELOW_AVERAGE":
                g["parts"][p] += k["cost"]
        fix = fix_for(k)
        if fix:
            g["fixes"][fix] += k["cost"]
        if k["rel"] == "BELOW_AVERAGE" and missing_in_headlines(k["text"], headline_roots.get(k["ag"], set())):
            g["missing"].append(k)

    # ---------- výpis ----------
    print(f"# Quality Score po zložkách — {account.get('name') or customer_id}\n")
    print(f"Okno {start.isoformat()} až {end.isoformat()} · len vyhľadávacie kampane · beh {date.today().isoformat()}. "
          f"Priemerné QS sa nepočíta (Google ho neodporúča sčítavať). Skript v účte nič nemení.\n")
    print("## 1. Pokrytie\n")
    print(f"Náklady kľúčových slov {sk_num(total)}, z toho s QS {sk_num(scored_cost)} "
          f"({scored_cost / total * 100:.0f} %). Ďalšie čísla platia len pre náklady s QS.\n")
    print("## 2. Zložky podľa nákladov\n")
    print("| Zložka | Podiel nákladov s QS na podpriemernej | Stav |")
    print("|---|---:|---|")
    for p, label in PARTS.items():
        print(f"| {label} | {shares[p] * 100:.0f} % | {grade(shares[p])} |")
    print(f"\n⚠️ nad {WARN * 100:.0f} %, ❌ nad {FAIL * 100:.0f} % (pracovné prahy). Najslabšia zložka hovorí, aký druh "
          f"opravy účet potrebuje najviac.\n")

    print("## 3. Reklamné skupiny a oprava\n")
    print("| Kampaň / skupina | Náklady | Podpriemerná miera prekliku | Relevantnosť | Landing page | Oprava (náklady slov) | Cieľová URL |")
    print("|---|---:|---:|---:|---:|---|---|")
    ranked = sorted(groups.values(), key=lambda g: -sum(g["fixes"].values()))
    for g in ranked:
        if not any(g["parts"].values()):
            continue
        fixes = "; ".join(f"{f} ({sk_num(c)})" for f, c in sorted(g["fixes"].items(), key=lambda x: -x[1]))
        print(f"| {cell(g['campaign'])} / {cell(g['name'])} | {sk_num(g['cost'])} | {sk_num(g['parts']['ctr'])} "
              f"| {sk_num(g['parts']['rel'])} | {sk_num(g['parts']['lp'])} | {cell(fixes) or '—'} | {cell(g['url']) or '—'} |")
    if not any(any(g["parts"].values()) for g in groups.values()):
        print("| žiadna skupina nemá podpriemernú zložku | | | | | | |")

    print("\n## 4. Slová so slabou relevantnosťou, ktoré v nadpisoch chýbajú\n")
    missing = [(g, k) for g in groups.values() for k in g["missing"]]
    if missing:
        print("| Kampaň / skupina | Kľúčové slovo | Náklady |")
        print("|---|---|---:|")
        for g, k in sorted(missing, key=lambda x: -x[1]["cost"]):
            print(f"| {cell(g['campaign'])} / {cell(g['name'])} | {cell(k['text'])} | {sk_num(k['cost'])} |")
        print("\nOprava: nadpisy so slovami, ktoré ľudia hľadajú (bez napchávania). Ak skupina mieša služby alebo mestá "
              "a reklama hovorí len o jednom, rieš užšiu skupinu, nie ďalší nadpis.")
    else:
        print("Žiadne: slová so slabou relevantnosťou majú svoje slová v nadpisoch, príčina je inde (téma skupiny, text).")

    print("\n## 5. Landing pages (vyhľadávacie kampane)\n")
    clicks = sum(p["clicks"] for p in pages.values())
    conv = sum(p["conv"] for p in pages.values())
    acc_cvr = conv / clicks if clicks else 0.0
    lp_cost = sum(p["cost"] for p in pages.values())
    print(f"URL: {len(pages)} · náklady {sk_num(lp_cost)} (aj slová, ktoré už nie sú aktívne, a dopyty bez slova) · "
          f"konverzný pomer spolu {pct1(acc_cvr)}.\n")
    lp_rating: dict[str, dict] = defaultdict(lambda: defaultdict(float))
    for k in keywords:
        url = groups[k["ag"]]["url"]
        if url and k["qs"]:
            lp_rating[url][k["lp"]] += k["cost"]
    top = sorted(pages.items(), key=lambda x: -x[1]["cost"])
    print("| URL | Náklady | Kliky | Konv. pomer | Náklady slov s podpriemernou LP | Poznámka |")
    print("|---|---:|---:|---:|---:|---|")
    content: list[tuple[str, str, dict]] = []
    session = None
    for i, (url, p) in enumerate(top[:15]):
        cvr = p["conv"] / p["clicks"] if p["clicks"] else 0.0
        notes = []
        if p["clicks"] >= LP_MIN_CLICKS and acc_cvr and cvr < acc_cvr / 2:
            notes.append("pod polovicou konverzného pomeru")
        if is_home(url):
            notes.append("domovská stránka")
        if not args.no_http and i < HTTP_TOP:
            if session is None:
                import requests
                session = requests.Session()
            res = page_checks.fetch(session, url)
            notes.append(f"HTTP {page_checks.status_text(res, url)}")
            on_url = [g for g in groups.values() if g["url"] == url]
            word = max((k for k in keywords if groups[k["ag"]]["url"] == url), key=lambda k: k["cost"],
                       default={"text": ""})["text"]
            lines = [h for ag, g in groups.items() if g["url"] == url for h in ag_headlines.get(ag, [])]
            facts = page_checks.page_facts(res["html"], res["final"]) if res["html"] else None
            if on_url:
                content.append((url, word, page_checks.review(facts, word, lines, account.get("metric") == "conv")))
        below = lp_rating.get(url, {}).get("BELOW_AVERAGE", 0.0)
        print(f"| {cell(url)} | {sk_num(p['cost'])} | {sk_num(p['clicks'])} | {pct1(cvr)} | {sk_num(below)} "
              f"| {cell('; '.join(notes)) or '—'} |")
    if content:
        print("\n### 5a. Obsah top stránok (strojová kontrola HTML)\n")
        print("| URL | Najdrahšie slovo | V title | V H1 | Čísla z nadpisov na stránke | Formulár | Telefón "
              "| Viewport | Hodnotenie v dátach |")
        print("|---|---|---|---|---|---|---|---|---|")
        for url, word, c in content:
            print(f"| {cell(url)} | {cell(word) or '—'} | {c['in_title']} | {c['in_h1']} | {c['numbers']} "
                  f"| {c['form']} | {c['tel']} | {c['viewport']} | {c['rating']} |")
        found = [(url, n) for url, _, c in content for n in c["notes"]]
        if found:
            print("\nNa pohľad:\n")
            for url, note in found:
                print(f"- {cell(url)}: {cell(note)}")
        print("\nKontrola číta len HTML zo servera, bez skóre. „Neoverené“ a „v HTML nie je“ nie sú nález: formulár, "
              "telefón či obsah môže dopĺňať skript, over v prehliadači. Zhoda slova je hrubá (kmene slov). Rýchlosť, "
              "čo je vidno bez posúvania a zrozumiteľnosť ponuky sa odtiaľto posúdiť nedajú (ppc-audit, krok 6). "
              "Pri presune alebo zmene formulára over, že meranie dopytu ostalo funkčné.")
    if policy:
        print("\n**Reklamy zamietnuté pre cieľovú stránku (rozhoduje Google):**\n")
        for camp, ag, url, topics in policy:
            print(f"- {cell(camp)} / {cell(ag)}: {cell(url)} ({topics})")
    print("\nDomovská stránka pri slove mimo značky, keď existuje stránka danej služby, je nález. Dobré hodnotenie "
          "landing page od Googlu neznamená, že stránka predáva. Pred zadaním úprav webu hľadaj lepšiu existujúcu "
          "stránku (kategória namiesto jedného produktu, stránka služby namiesto domovskej): stačí zmeniť URL v reklame.")

    print(f"\n## 5b. Mobil a počítač ({DEVICE_DAYS} dní, vyhľadávanie, Shopping a PMax)\n")
    gaps = []
    for name in sorted(devices, key=lambda n: (n != "(účet spolu)", -sum(d["clicks"] for d in devices[n].values()))):
        desk, mob = devices[name]["DESKTOP"], devices[name]["MOBILE"]
        g = device_gap(desk, mob)
        if g:
            gaps.append((name, desk, mob, g))
    if gaps:
        print("| Kampaň | Kliky počítač / mobil | Miera konv. počítač | Miera konv. mobil | Mobil oproti počítaču | Stav |")
        print("|---|---|---:|---:|---:|---|")
        for name, desk, mob, g in gaps:
            print(f"| {cell(name)} | {sk_num(desk['clicks'])} / {sk_num(mob['clicks'])} "
                  f"| {pct1(desk['conv'] / desk['clicks'])} | {pct1(mob['conv'] / mob['clicks'])} "
                  f"| {g['ratio'] * 100:.0f} % | {g['state']} |")
        print(f"\n❌ mobil pod {DEVICE_FAIL * 100:.0f} %, ⚠️ pod {DEVICE_WARN * 100:.0f} % miery konverzie počítača, oboje "
              f"mimo náhody; kampane pod {DEVICE_MIN_CLICKS} klikmi na niektorom zariadení vynechané. Je to zadanie "
              f"na mobilnú verziu stránky (formulár, rýchlosť, klikateľný telefón, košík), nie na ponuky: Smart Bidding "
              f"horší mobil len menej ponúkne a objem stratí. Pri drahom tovare s dlhším rozhodovaním (notebooky, brány) "
              f"je mobil prirodzene slabší (výber na mobile, nákup na počítači): porovnaj kampane účtu medzi sebou a "
              f"kampaň výrazne pod riadkom „účet spolu“ ber ako silnejší signál. Mobilnú stránku over ručne.")
        if not calls_tracked:
            print("**Účet nemeria telefonáty ako konverziu.** Na mobile ľudia často volajú namiesto formulára, takže "
                  "časť rozdielu môže byť meranie, nie stránka (krok 7 auditu).")
    else:
        print(f"Žiadna kampaň nemá aspoň {DEVICE_MIN_CLICKS} klikov z počítača aj z mobilu s konverziami na počítači.")

    print("\n## 6. Rovnaké slovo v rôznych skupinách s iným hodnotením\n")
    cross = cross_group(keywords)
    if cross:
        print("| Kľúčové slovo | Kampaň / skupina | QS | Relevantnosť | Landing page | Miera prekliku | Náklady | Cieľová URL |")
        print("|---|---|---:|---|---|---|---:|---|")
        short = {"ABOVE_AVERAGE": "nad", "AVERAGE": "priem.", "BELOW_AVERAGE": "pod"}
        for text, ks in cross[:10]:
            for k in ks:
                print(f"| {cell(text)} | {cell(k['campaign'])} / {cell(k['ad_group'])} | {k['qs']} "
                      f"| {short.get(k['rel'], '—')} | {short.get(k['lp'], '—')} | {short.get(k['ctr'], '—')} "
                      f"| {sk_num(k['cost'])} | {cell(groups[k['ag']]['url']) or '—'} |")
        print("\nSkupina s lepším hodnotením ukazuje, čo funguje: porovnaj jej reklamu a cieľovú stránku so slabšou.")
    else:
        print("Žiadne: slovo s QS nie je vo viacerých skupinách s rozdielnym hodnotením.")

    print_status(status_words, kw_costs)

    if args.json:
        Path(args.json).write_text(json.dumps({"shares": shares, "scored_cost": scored_cost, "total": total,
                                               "groups": list(groups.values()), "pages": pages, "policy": policy,
                                               "status": status_summary([w for w in status_words if w["reasons"]])},
                                              ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
