#!/usr/bin/env python3
"""
Strom produktov pred zapnutím: vyberá skupina vôbec nejaké produkty?
====================================================================

ÚČEL
    Kampaň alebo skupina so zapnutým stavom môže v rozhraní vyzerať zdravo a nezobraziť ani jeden produkt, lebo jej
    strom produktov všetko vylučuje, alebo naopak pustiť produkty, ktoré nikto nevybral, lebo strom chýba. Modul
    číta strom skupín podkladov PMax (kampaň s feedom) a skupín Standard Shoppingu a vráti upozornenia. Používa ho
    fronta čakajúcich zmien pri zapnutí (`pending_changes.py`), náhľad zápisu (`ads_write.py`) a `pmax_review.py`.
    Len číta; samostatne sa nespúšťa.

OBMEDZENIA
    - Povie, či strom niečo zahŕňa, nie či zahrnuté produkty existujú a sú spôsobilé (to ukáže `feed_audit.py`).
    - PMax bez Merchant Center strom nemá mať, preto sa nehodnotí. Demand Gen s feedom sa nečíta.
"""
from __future__ import annotations

import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

from collections import defaultdict

NO_TREE = "nemá strom produktov, výber produktov nie je určený"
ONLY_EXCLUDED = "strom produktov všetko vylučuje, nezobrazí žiadny produkt"


def tree_problem(nodes: list[str]) -> str:
    """nodes: typy uzlov stromu, "in" (zahrnutý list), "out" (vylúčený list), "split" (delenie). „“ = v poriadku."""
    if not nodes:
        return NO_TREE
    return "" if "in" in nodes else ONLY_EXCLUDED


def warnings(groups: list[dict], campaigns: dict[str, dict]) -> list[str]:
    """groups: [{"campaign", "name", "nodes"}] zapnuté skupiny; campaigns: {id: {"name", "kind"}} kampane, ktoré
    začnú bežať (aj bez jedinej skupiny). Vracia vety pre človeka, ktorý zapnutie schvaľuje."""
    out, by_campaign = [], defaultdict(list)
    for g in groups:
        by_campaign[g["campaign"]].append((g, tree_problem(g["nodes"])))
    for cid, camp in campaigns.items():
        items = by_campaign.get(cid, [])
        label = "skupina podkladov" if camp["kind"] == "PMAX" else "skupina"
        if not items:
            out.append(f"Kampaň {camp['name']} nemá zapnutú skupinu{' podkladov' if camp['kind'] == 'PMAX' else ''}: "
                       f"po zapnutí nič nezobrazí")
            continue
        bad = [(g, p) for g, p in items if p]
        out += [f"{label.capitalize()} {g['name']} ({camp['name']}) {p}" for g, p in bad]
        if bad and len(bad) == len(items) and all(p == ONLY_EXCLUDED for _, p in bad):
            out.append(f"Kampaň {camp['name']} po zapnutí nezobrazí žiadny produkt: nemá skupinu, ktorá niečo zahŕňa")
    return out


def fetch(ga, customer_id: str, campaign_id: str | None = None, ad_group_id: str | None = None,
          asset_group_id: str | None = None) -> tuple[list[dict], dict[str, dict]]:
    """Zapnuté skupiny a ich stromy v kampani, ktorá sa zapína; pri ID skupiny len tá skupina, v akomkoľvek stave."""
    def q(text: str):
        return ga.search(customer_id=customer_id, query=text)

    if ad_group_id:
        scope = f"ad_group.id = {int(ad_group_id)}"
        campaign_id = next((str(r.campaign.id) for r in q(f"SELECT campaign.id FROM ad_group WHERE {scope}")), None)
    elif asset_group_id:
        scope = f"asset_group.id = {int(asset_group_id)}"
        campaign_id = next((str(r.campaign.id) for r in q(f"SELECT campaign.id FROM asset_group WHERE {scope}")), None)
    else:
        scope = ""
    if not campaign_id:
        return [], {}
    camp = next(iter(q(f"""SELECT campaign.id, campaign.name, campaign.advertising_channel_type,
                           campaign.shopping_setting.merchant_id FROM campaign WHERE campaign.id = {int(campaign_id)}""")), None)
    if camp is None:
        return [], {}
    channel = camp.campaign.advertising_channel_type.name
    if channel == "PERFORMANCE_MAX" and camp.campaign.shopping_setting.merchant_id:
        where = scope or f"campaign.id = {int(campaign_id)} AND asset_group.status = 'ENABLED'"
        names = {str(r.asset_group.id): r.asset_group.name for r in q(
            f"SELECT asset_group.id, asset_group.name, asset_group.status, campaign.id FROM asset_group WHERE {where}")}
        nodes = defaultdict(list)
        kind_of = {"UNIT_INCLUDED": "in", "UNIT_EXCLUDED": "out"}
        for r in q(f"""SELECT campaign.id, asset_group.id, asset_group.status, asset_group_listing_group_filter.type
                       FROM asset_group_listing_group_filter WHERE {where}"""):
            nodes[str(r.asset_group.id)].append(kind_of.get(r.asset_group_listing_group_filter.type_.name, "split"))
        kind = "PMAX"
    elif channel == "SHOPPING":
        where = scope or f"campaign.id = {int(campaign_id)} AND ad_group.status = 'ENABLED'"
        names = {str(r.ad_group.id): r.ad_group.name for r in q(
            f"SELECT ad_group.id, ad_group.name, ad_group.status, campaign.id FROM ad_group WHERE {where}")}
        nodes = defaultdict(list)
        for r in q(f"""SELECT campaign.id, ad_group.id, ad_group.status, ad_group_criterion.listing_group.type,
                              ad_group_criterion.negative FROM ad_group_criterion
                       WHERE {where} AND ad_group_criterion.type = 'LISTING_GROUP'
                         AND ad_group_criterion.status != 'REMOVED'"""):
            c = r.ad_group_criterion
            nodes[str(r.ad_group.id)].append("split" if c.listing_group.type_.name == "SUBDIVISION"
                                             else "out" if c.negative else "in")
        kind = "SHOPPING"
    else:
        return [], {}
    groups = [{"campaign": str(campaign_id), "name": name, "nodes": nodes.get(gid, [])} for gid, name in names.items()]
    return groups, {str(campaign_id): {"name": camp.campaign.name, "kind": kind}}


def check(ga, customer_id: str, **scope) -> list[str]:
    """Upozornenia pre kampaň alebo skupinu, ktorá sa zapína (campaign_id, ad_group_id alebo asset_group_id)."""
    return warnings(*fetch(ga, customer_id, **scope))
