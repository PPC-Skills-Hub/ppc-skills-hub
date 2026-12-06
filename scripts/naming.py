#!/usr/bin/env python3
"""
Naming kampaní — spoločné pravidlá pre skripty (štandard nástroja).

ÚČEL
    Názov kampane má od 15. 10. 2026 tvar (skill `google-ads-naming-conventions`):

        [typ]_[ciel]_[strategia]_[lokalita]_[produkt][_casovy-ramec]
        napr. shop_conv_troas450_sk_ziarovky

    Stratégia je v názve pre ľudí (prehľad v UI), ale **nie v UTM**: každá zmena cieľa by inak
    v GA4 vytvorila „novú“ kampaň. Tento modul preto:
      - `utm_name()`        vráti názov bez časti so stratégiou (podklad pre custom parameter {_campaign}),
      - `strategy_token()`  vytiahne stratégiu z názvu,
      - `expected_token()`  odvodí stratégiu zo skutočného nastavenia kampane (pre dennú kontrolu).

    Názvy v starom tvare (napr. `SK | SEA | tROAS 360% | Reflektory`) alebo bez časti so stratégiou
    (`s_conv_sk_brand`) nechá bez zmeny a nekontroluje ich.

    Rovnakú logiku ako `utm_name()` má `google-ads-scripts/utm-campaign-param-sync.js` (funkcia utmName).
    Pri zmene skratiek uprav oba súbory, skill a testy v `tests/test_naming.py`.

POUŽÍVAJÚ
    scripts/utm_setup.py, scripts/daily_check.py
"""

from __future__ import annotations

import re

# Skratky stratégií. Číslo: tROAS v %, tCPA v celých jednotkách meny účtu, cieľový podiel zobrazení v %.
# tcpc (Target CPC) je bez čísla.
STRATEGY_RE = re.compile(r"^(troas\d+|tcpa\d+|tis\d+|maxconv|maxcv|maxclicks|tcpc|cpc|cpv|cpm)$")
STRATEGY_POS = 2   # [typ]_[ciel]_[strategia]_...


def strategy_token(name: str) -> str | None:
    """Skratka stratégie z názvu, alebo None, ak názov stratégiu neobsahuje (starý tvar)."""
    parts = name.split("_")
    if len(parts) >= 4 and STRATEGY_RE.match(parts[STRATEGY_POS]):
        return parts[STRATEGY_POS]
    return None


def utm_name(name: str) -> str:
    """Názov kampane pre UTM: bez časti so stratégiou. Ostatné názvy vráti nezmenené."""
    if strategy_token(name) is None:
        return name
    parts = name.split("_")
    return "_".join(parts[:STRATEGY_POS] + parts[STRATEGY_POS + 1:])


def expected_token(bidding_type: str, target_roas: float = 0.0, target_cpa_micros: int = 0,
                   impression_share_micros: int = 0) -> str | None:
    """Skratka, ktorú by mal názov mať podľa skutočného nastavenia.

    bidding_type je názov enumu BiddingStrategyType (napr. "TARGET_ROAS"). Ciele sa berú z kampane,
    pri portfóliovej stratégii z portfólia. Pre stratégie mimo zoznamu (video, komisia) vráti None,
    tie sa nekontrolujú.
    """
    roas = round(target_roas * 100) if target_roas else 0
    cpa = round(target_cpa_micros / 1e6) if target_cpa_micros else 0
    if bidding_type == "TARGET_ROAS":
        return f"troas{roas}"
    if bidding_type == "MAXIMIZE_CONVERSION_VALUE":
        return f"troas{roas}" if roas else "maxcv"
    if bidding_type == "TARGET_CPA":
        return f"tcpa{cpa}"
    if bidding_type == "MAXIMIZE_CONVERSIONS":
        return f"tcpa{cpa}" if cpa else "maxconv"
    if bidding_type == "TARGET_SPEND":
        return "maxclicks"
    if bidding_type == "TARGET_CPC":
        return "tcpc"
    if bidding_type == "TARGET_IMPRESSION_SHARE":
        return f"tis{round(impression_share_micros / 1e4)}"
    if bidding_type in ("MANUAL_CPC", "ENHANCED_CPC"):
        return "cpc"
    if bidding_type in ("MANUAL_CPV", "TARGET_CPV"):
        return "cpv"
    if bidding_type in ("MANUAL_CPM", "TARGET_CPM"):
        return "cpm"
    return None


def group_target_mismatch(name: str, bidding_type: str, campaign_expected: str | None,
                          own_groups: list[tuple[str, float, int]], inheriting: int) -> tuple[str, str] | None:
    """Nesúlad názvu s cieľom, keď zapnuté skupiny majú vlastný cieľ (ten prebíja cieľ kampane).

    own_groups: (názov skupiny, effective_target_roas, effective_target_cpa_micros) skupín so zdrojom AD_GROUP,
    inheriting: počet zapnutých skupín, ktoré cieľ dedia z kampane. Vráti (skratka v názve, popis skutočnosti),
    alebo None, keď všetky platné ciele sedia s názvom (alebo sa názov nedá overiť).
    Svetloshop SK 11/2026: `shop_conv_troas450_sk_ziarovky`, kampaň 450 %, jediná skupina 520 %.
    """
    token = strategy_token(name)
    if token is None or campaign_expected is None or not own_groups:
        return None
    tokens = {expected_token(bidding_type, roas, cpa): g for g, roas, cpa in own_groups}
    effective = set(tokens) | ({campaign_expected} if inheriting else set())
    if effective == {token}:
        return None
    groups = ", ".join(f"{g} {t}" for t, g in sorted(tokens.items())[:3]) + (" …" if len(tokens) > 3 else "")
    where = f"{campaign_expected} na kampani (dedí ho {inheriting} skupín)" if inheriting \
        else f"{campaign_expected} na kampani neplatí"
    return token, f"{where}, vlastný cieľ skupín: {groups}"


def strategy_mismatch(name: str, expected: str | None) -> str | None:
    """Skratka z názvu, ak nesedí so skutočnou stratégiou; inak None (sedí, alebo sa nedá overiť)."""
    token = strategy_token(name)
    if token is None or expected is None or token == expected:
        return None
    return token
