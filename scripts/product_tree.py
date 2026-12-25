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

    Druhá časť (od 2026-12-25) je model stromu pre operáciu `ads_ops.py strom`: prečíta celý strom skupiny aj
    s hodnotami uzlov (`read_trees`), katalóg produktov účtu (`catalog`), povie, v ktorom uzle produkt skončí
    (`leaf_for`), a zo zadanej zmeny zloží plán uzlov na odstránenie a vytvorenie aj strom po zmene
    (`plan_change`). Zápis samotný robí `ads_ops.py`; tu sa nič neodosiela.

OBMEDZENIA
    - Povie, či strom niečo zahŕňa, nie či zahrnuté produkty existujú a sú spôsobilé (to ukáže `feed_audit.py`).
    - PMax bez Merchant Center strom nemá mať, preto sa nehodnotí. Demand Gen s feedom sa nečíta.
    - `leaf_for` porovnáva hodnoty bez ohľadu na veľkosť písmen a typ produktu berie z prvého `product_type`
      produktu, tak ako ho vracia `shopping_product`. Filter produktov na úrovni kampane (inventory filter,
      `campaign_criterion.listing_scope`) nepozná: kampaň s ním zobrazí menej, než model ukáže.
    - `plan_change` mení jeden uzol jedným smerom: pridá jednotky pod rozdelenie, rozdelí jednotku, otočí ju alebo
      jej zmení ponuku. Presun vetvy a odstránenie rozdelenia aj s deťmi nerobí.
"""
from __future__ import annotations

import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import itertools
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


# ====================================================================================== model stromu pre úpravy
class TreeStop(Exception):
    """Dôvod, prečo sa zmena stromu nedá naplánovať."""


BY = {"id": "product_item_id", "brand": "product_brand", "typ": "product_type",
      **{f"label{i}": "product_custom_attribute" for i in range(5)}}
DIM_SK = {"product_item_id": "ID produktu", "product_brand": "brand", "product_type": "typ produktu",
          "product_custom_attribute": "vlastný štítok", "product_category": "kategória Google",
          "product_condition": "stav", "product_channel": "kanál"}
LEVELED = {"product_type", "product_category"}          # rozmery, ktoré sa smú opakovať na hlbšej úrovni
KIND_SK = {"in": "zahrnuté", "out": "vylúčené", "split": "delenie"}
CASE_FIELDS = ["product_brand.value", "product_item_id.value", "product_type.level", "product_type.value",
               "product_custom_attribute.index", "product_custom_attribute.value", "product_category.category_id",
               "product_category.level", "product_condition.condition", "product_channel.channel"]


def parse_by(by: str, level: int | None = None) -> tuple[str, int | None]:
    """Prepínač --by → (pole rozmeru, úroveň typu produktu alebo číslo vlastného štítku)."""
    if by not in BY:
        raise TreeStop(f"Rozmer „{by}“ nepoznám; možnosti: {', '.join(BY)}.")
    if BY[by] == "product_custom_attribute":
        return BY[by], int(by[-1])
    if level is not None and (BY[by] != "product_type" or not 1 <= level <= 5):
        raise TreeStop("--level platí len pre --by typ a je 1 až 5.")
    return BY[by], level


def dim_text(dim: tuple | None) -> str:
    if dim is None:
        return "všetky produkty"
    field, sub, value = dim
    name = DIM_SK.get(field, field)
    if sub is not None:
        name += f" {sub}" if field == "product_custom_attribute" else f" L{sub}"
    return f"{name} = {value}" if value is not None else f"ostatné ({name})"


def product_value(product: dict, field: str, sub: int | None) -> str:
    """Hodnota produktu v danom rozmere (malými písmenami, prázdna = produkt ju nemá)."""
    if field == "product_item_id":
        return product["item_id"]
    if field == "product_brand":
        return product.get("brand", "")
    if field in ("product_type", "product_category"):
        values = product.get("types" if field == "product_type" else "categories", [])
        return values[sub - 1] if sub and sub <= len(values) else ""
    if field == "product_custom_attribute":
        labels = product.get("labels", [])
        return labels[sub] if sub is not None and sub < len(labels) else ""
    return product.get({"product_condition": "condition", "product_channel": "channel"}.get(field, field), "")


def children_of(nodes: list[dict]) -> dict[str, list[dict]]:
    kids = defaultdict(list)
    for n in nodes:
        kids[n["parent"]].append(n)
    return kids


def chain(nodes: list[dict], node: dict) -> list[dict]:
    """Cesta od koreňa po uzol (vrátane)."""
    by_rn, out = {n["rn"]: n for n in nodes}, [node]
    while out[0]["parent"] in by_rn:
        out.insert(0, by_rn[out[0]["parent"]])
    return out


def leaf_for(nodes: list[dict], product: dict, kids: dict | None = None) -> dict | None:
    """Jednotka stromu, v ktorej produkt skončí (None = strom je prázdny alebo vetva nemá „ostatné“)."""
    kids = kids if kids is not None else children_of(nodes)
    cur = next(iter(kids.get("", [])), None)
    while cur and cur["kind"] == "split":
        options = [c for c in kids.get(cur["rn"], []) if c["dim"]]
        cur = (next((c for c in options if c["dim"][2] is not None
                     and product_value(product, c["dim"][0], c["dim"][1]) == c["dim"][2]), None)
               or next((c for c in options if c["dim"][2] is None), None))
    return cur


def included(nodes: list[dict], products: dict[str, dict]) -> set[str]:
    """ID produktov katalógu, ktoré strom zahŕňa."""
    kids = children_of(nodes)
    return {pid for pid, p in products.items() if (leaf_for(nodes, p, kids) or {}).get("kind") == "in"}


def node_counts(nodes: list[dict], products: dict[str, dict]) -> dict[str, int]:
    """{id uzla: počet produktov katalógu v ňom}; rozdelenie má súčet svojich vetiev."""
    kids, counts = children_of(nodes), defaultdict(int)
    for p in products.values():
        leaf = leaf_for(nodes, p, kids)
        for n in (chain(nodes, leaf) if leaf else []):
            counts[n["id"]] += 1
    return counts


def signature(nodes: list[dict]) -> set[tuple]:
    """Strom ako množina (cesta rozmerov, druh uzla, ponuka zahrnutej jednotky): na porovnanie plánu so stavom
    po zápise. Ponuka rozdelenia a vylúčenej jednotky sa neporovnáva, Google ju nepoužíva."""
    return {(tuple(n["dim"] for n in chain(nodes, node)), node["kind"], node["bid"] if node["kind"] == "in" else 0)
            for node in nodes}


def render(nodes: list[dict], counts: dict[str, int] | None = None, unit_limit: int = 12, money=None) -> list[str]:
    """Strom ako odsadené riadky s ID uzlov; dlhý rad jednotiek toho istého rodiča sa skráti."""
    kids, counts, lines = children_of(nodes), counts or {}, []

    def walk(node: dict, depth: int) -> None:
        mark = {"in": "✓", "out": "✗", "split": "▸"}[node["kind"]]
        bid = f", ponuka {money(node['bid'])}" if node["kind"] == "in" and node["bid"] and money else ""
        lines.append(f"{'  ' * depth}{mark} {dim_text(node['dim'])} [{node['id']}] {KIND_SK[node['kind']]}"
                     f"{bid}, produktov {counts.get(node['id'], 0)}")
        below = sorted(kids.get(node["rn"], []), key=lambda c: (c["dim"] is None or c["dim"][2] is None,
                                                               c["kind"] != "split", -counts.get(c["id"], 0)))
        units = [c for c in below if c["kind"] != "split" and c["dim"] and c["dim"][2] is not None]
        hidden = units[unit_limit:] if len(units) > unit_limit + 2 else []
        for c in below:
            if not any(c is h for h in hidden):
                walk(c, depth + 1)
        if hidden:
            inc = sum(h["kind"] == "in" for h in hidden)
            lines.append(f"{'  ' * (depth + 1)}… a ďalších {len(hidden)} jednotiek ({inc} zahrnutých, "
                         f"{len(hidden) - inc} vylúčených)")

    for root in kids.get("", []):
        walk(root, 0)
    return lines or ["(skupina nemá strom produktov)"]


def plan_change(nodes: list[dict], node_id: str | None = None, field: str | None = None, sub: int | None = None,
                values: list[str] | tuple = (), sign: str | None = None, bid: int | None = None,
                replace: bool = False, flip: bool = False) -> dict:
    """Plán zmeny jedného uzla: {"remove": uzly, "create": nové uzly, "update": [(uzol, ponuka)], "skipped", "after"}.

    sign "in" / "out" s hodnotami pridá jednotky pod rozdelenie, alebo jednotku rozdelí (zvyšok ostane, ako bol);
    flip otočí jednotku; samotný bid zmení ponuku zahrnutej jednotky. Nový uzol má dočasné id „newN“, ktoré je
    aj jeho rn; `copy` je uzol, ktorého hodnotu preberá. Odstránenie existujúceho uzla vyžaduje replace=True.
    """
    values = list(dict.fromkeys(v.strip().lower() for v in values if v and v.strip()))
    roots = [n for n in nodes if not n["parent"]]
    if len(roots) > 1:
        raise TreeStop(f"Strom má {len(roots)} koreňov, čakal som jeden. Over ho v rozhraní.")
    target = next((n for n in nodes if n["id"] == str(node_id)), None) if node_id else (roots[0] if roots else None)
    if node_id and target is None:
        raise TreeStop(f"Uzol {node_id} v strome nie je; ID uzlov sú v hranatých zátvorkách výpisu.")
    out: dict = {"remove": [], "create": [], "update": [], "skipped": []}
    numbers = itertools.count(1)

    def new(parent: str, kind: str, dim: tuple | None, bid_: int | None = 0, copy: dict | None = None) -> dict:
        ident = f"new{next(numbers)}"
        node = {"id": ident, "rn": ident, "parent": parent, "kind": kind, "dim": dim,
                "bid": (bid_ or 0) if kind == "in" else 0, "copy": copy}
        out["create"].append(node)
        return node

    def drop(node: dict, what: str) -> None:
        if not replace:
            raise TreeStop(f"{what} znamená odstrániť uzol „{dim_text(node['dim'])}“ [{node['id']}] a vytvoriť ho "
                           f"nanovo. Po schválení pridaj --replace.")
        out["remove"].append(node)

    def finish() -> dict:
        gone = {n["id"] for n in out["remove"]}
        out["after"] = [n for n in nodes if n["id"] not in gone] + out["create"]
        for node, value in out["update"]:
            out["after"] = [dict(n, bid=value) if n["id"] == node["id"] else n for n in out["after"]]
        return out

    if flip:
        if values or sign:
            raise TreeStop("--flip otáča celú jednotku; hodnoty s ním nezadávaj.")
        if target is None or target["kind"] == "split":
            raise TreeStop("--flip platí pre jednotku (zahrnutú alebo vylúčenú): zadaj jej ID v --node.")
        drop(target, "Otočenie jednotky")
        new(target["parent"], "out" if target["kind"] == "in" else "in", target["dim"], bid or target["bid"], target)
        return finish()
    if not values:
        if sign:
            raise TreeStop("Zadaj aspoň jednu hodnotu na zahrnutie alebo vylúčenie.")
        if bid is None:
            raise TreeStop("Nič na zmenu.")
        if target is None or target["kind"] != "in":
            raise TreeStop("Ponuku má len zahrnutá jednotka: zadaj jej ID v --node.")
        if target["bid"] == bid:
            out["skipped"].append(f"{dim_text(target['dim'])} už má túto ponuku")
        else:
            out["update"].append((target, bid))
        return finish()
    if sign not in ("in", "out") or not field:
        raise TreeStop("K hodnotám zadaj rozmer (--by) a smer (zahrnúť alebo vylúčiť).")

    path = chain(nodes, target) if target else []
    given_level = sub if field == "product_type" else None
    if field == "product_type" and sub is None:
        sub = 1 + max([n["dim"][1] for n in path if n["dim"] and n["dim"][0] == field] or [0])

    def check_path(ancestors: list[dict]) -> None:
        same = [n["dim"] for n in ancestors if n["dim"] and n["dim"][0] == field]
        if same and field not in LEVELED and (field != "product_custom_attribute" or any(d[1] == sub for d in same)):
            raise TreeStop(f"Vetva sa podľa rozmeru „{DIM_SK[field]}“ už delí vyššie; ten istý rozmer sa v nej "
                           f"nesmie opakovať.")
        if same and field in LEVELED and sub <= max(d[1] for d in same):
            raise TreeStop(f"Úroveň {sub} musí byť hlbšie než úroveň {max(d[1] for d in same)} vyššie vo vetve.")

    if target is None:                                   # skupina bez stromu: koreň, hodnoty a „ostatné“ opačne
        root = new("", "split", None)
        for v in values:
            new(root["rn"], sign, (field, sub, v), bid)
        new(root["rn"], "out" if sign == "in" else "in", (field, sub, None), bid)
        return finish()

    if target["kind"] == "split":
        kids = [n for n in nodes if n["parent"] == target["rn"] and n["dim"]]
        if field == "product_type" and kids and kids[0]["dim"][0] == field and given_level is None:
            sub = kids[0]["dim"][1]
        if kids and kids[0]["dim"][:2] != (field, sub):
            raise TreeStop(f"Uzol [{target['id']}] sa už delí podľa „{dim_text(kids[0]['dim'][:2] + ('…',))[:-4]}“; "
                           f"všetky jeho vetvy musia mať ten istý rozmer. Vyber uzol hlbšie (--node).")
        check_path(path)
        sibling_bids = {n["bid"] for n in kids if n["kind"] == "in" and n["bid"]}
        inherited = sibling_bids.pop() if len(sibling_bids) == 1 else 0
        for v in values:
            old = next((n for n in kids if n["dim"][2] == v), None)
            if old is None:
                new(target["rn"], sign, (field, sub, v), bid or inherited)
            elif old["kind"] == sign:
                out["skipped"].append(f"{dim_text(old['dim'])} je už {KIND_SK[sign]}")
            elif old["kind"] == "split":
                raise TreeStop(f"„{v}“ [{old['id']}] je v strome ďalej rozdelené; meň uzly pod ním (--node {old['id']}).")
            else:
                drop(old, "Zmena zahrnutia hodnoty")
                new(target["rn"], sign, old["dim"], bid or old["bid"] or inherited)
        return finish()

    if target["kind"] == sign and bid is None:           # jednotka: rozdelenie
        raise TreeStop(f"Jednotka [{target['id']}] je už celá {KIND_SK[sign]}; rozdelenie by výber produktov nezmenilo.")
    check_path(path)
    drop(target, "Rozdelenie jednotky")
    split = new(target["parent"], "split", target["dim"], copy=target)
    for v in values:
        new(split["rn"], sign, (field, sub, v), bid or target["bid"])
    new(split["rn"], target["kind"], (field, sub, None), target["bid"])
    return finish()


# ---------------------------------------------------------------------------------- čítanie stromu a katalógu (API)
def _dim(case_value) -> tuple | None:
    """Hodnota uzla z API → (pole, úroveň alebo číslo štítku, hodnota malými písmenami alebo None = „ostatné“)."""
    which = case_value._pb.WhichOneof("dimension")
    if not which:
        return None
    m = getattr(case_value, which)
    if which in ("product_item_id", "product_brand"):
        return which, None, (m.value.lower() or None)
    if which == "product_type":
        return which, int(m.level.name[-1]) if m.level.name[-1].isdigit() else None, (m.value.lower() or None)
    if which == "product_custom_attribute":
        return which, int(m.index.name[-1]) if m.index.name[-1].isdigit() else None, (m.value.lower() or None)
    if which == "product_category":
        return which, int(m.level.name[-1]) if m.level.name[-1].isdigit() else None, (str(m.category_id) if m.category_id else None)
    if which in ("product_condition", "product_channel"):
        name = getattr(m, which.split("_")[1]).name.lower()
        return which, None, (None if name in ("unspecified", "unknown") else name)
    return which, None, "?"                              # rozmer, ktorý model nepozná (hotel, stránka): nesedí na nič


def read_trees(search, pmax: bool, where: str) -> dict[str, dict]:
    """{id skupiny: {"name", "campaign", "nodes"}} pre skupiny Shoppingu (aj Demand Gen s feedom) alebo skupiny
    podkladov PMax. search(dotaz) vracia riadky; where je podmienka GAQL nad kampaňou a skupinou."""
    if pmax:
        res, group = "asset_group_listing_group_filter", "asset_group"
        cols = f"{res}.id, {res}.type, {res}.parent_listing_group_filter"
        extra = ""
    else:
        res, group = "ad_group_criterion", "ad_group"
        cols = (f"{res}.criterion_id, {res}.negative, {res}.cpc_bid_micros, {res}.listing_group.type, "
                f"{res}.listing_group.parent_ad_group_criterion")
        extra = f" AND {res}.type = 'LISTING_GROUP' AND {res}.status != 'REMOVED'"
    case = ", ".join(f"{res}.{'' if pmax else 'listing_group.'}case_value.{f}" for f in CASE_FIELDS)
    out: dict[str, dict] = {}
    for r in search(f"SELECT campaign.id, campaign.name, campaign.status, {group}.id, {group}.name, {group}.status, "
                    f"{res}.resource_name, {cols}, {case} FROM {res} WHERE {where}{extra}"):
        g, c = getattr(r, group), getattr(r, res)
        entry = out.setdefault(str(g.id), {"name": g.name, "campaign": r.campaign.name, "nodes": []})
        if pmax:
            kind = {"UNIT_INCLUDED": "in", "UNIT_EXCLUDED": "out"}.get(c.type_.name, "split")
            ident, parent, bid, value = str(c.id), c.parent_listing_group_filter, 0, c.case_value
        else:
            lg = c.listing_group
            kind = "split" if lg.type_.name == "SUBDIVISION" else "out" if c.negative else "in"
            ident, parent, bid, value = str(c.criterion_id), lg.parent_ad_group_criterion, c.cpc_bid_micros, lg.case_value
        entry["nodes"].append({"id": ident, "rn": c.resource_name, "parent": parent or "", "kind": kind,
                               "dim": _dim(value), "bid": int(bid or 0), "raw": value._pb})
    return out


def catalog(search, merchant_id: int | str, feed_label: str = "") -> dict[str, dict]:
    """{ID produktu malými písmenami: produkt} z katalógu účtu pre daný Merchant Center (a feed label, ak ho
    kampaň má). Ten istý produkt vo viacerých jazykoch alebo labeloch sa berie raz."""
    cols = (["item_id", "title", "brand", "merchant_center_id", "feed_label", "condition", "channel"]
            + [f"product_type_level{i}" for i in range(1, 6)] + [f"category_level{i}" for i in range(1, 6)]
            + [f"custom_attribute{i}" for i in range(5)])
    out: dict[str, dict] = {}
    for r in search("SELECT " + ", ".join("shopping_product." + c for c in cols) + " FROM shopping_product "
                    f"WHERE shopping_product.merchant_center_id = {int(merchant_id)}"):
        p = r.shopping_product
        if feed_label and p.feed_label.lower() != feed_label.lower():
            continue
        types = [getattr(p, f"product_type_level{i}").lower() for i in range(1, 6)]
        entry = out.setdefault(p.item_id.lower(), {
            "item_id": p.item_id.lower(), "title": p.title, "brand": p.brand.lower(), "feed_labels": set(),
            "types": types, "categories": [getattr(p, f"category_level{i}").rsplit("~", 1)[-1] for i in range(1, 6)],
            "labels": [getattr(p, f"custom_attribute{i}").lower() for i in range(5)],
            "condition": p.condition.name.lower(), "channel": p.channel.name.lower()})
        entry["feed_labels"].add(p.feed_label.lower())
    return out


def in_feed(product: dict, feed_label: str) -> bool:
    """Patrí produkt do katalógu kampane? Kampaň bez feed labelu berie celý Merchant Center, inak len svoj label."""
    return not feed_label or feed_label.lower() in product.get("feed_labels", ())


def set_case(case_value, node: dict) -> None:
    """Hodnota nového uzla do správy API (Shopping aj PMax majú rovnaké názvy polí). Uzol s `copy` prevezme hodnotu
    pôvodného uzla tak, ako prišla z API; „ostatné“ je rozmer bez hodnoty."""
    source = node.get("copy")
    if source is not None:
        if source.get("raw") is not None:
            case_value._pb.CopyFrom(source["raw"])
            return
        node = dict(node, dim=source["dim"])
    if node["dim"] is None:
        return
    field, sub, value = node["dim"]
    if field not in set(BY.values()):
        raise TreeStop(f"Nový uzol podľa rozmeru „{DIM_SK.get(field, field)}“ táto operácia nevytvára.")
    m = getattr(case_value._pb, field)
    m.SetInParent()
    if value is not None:
        m.value = value
    if sub is not None:
        name, prefix = ("level", "LEVEL") if field == "product_type" else ("index", "INDEX")
        setattr(m, name, m.DESCRIPTOR.fields_by_name[name].enum_type.values_by_name[f"{prefix}{sub}"].number)
