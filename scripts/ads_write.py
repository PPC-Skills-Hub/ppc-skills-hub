#!/usr/bin/env python3
"""
Zápisy do Google Ads s poistkami
================================

ÚČEL
    Spoločný základ pre skripty, ktoré menia účet. Pravidlá z CLAUDE.md tu platia
    v kóde:
      - náhľad (validate_only) je predvolený, zapisuje sa až s --apply; Google zápis overí v oboch prípadoch,
      - maska update obsahuje presne zadané polia, aj s hodnotou False / 0 / "" (field_mask() ich vynecháva,
        zápis potom „prejde“ a nič nezmení),
      - odstránenie len s allow_remove=True (predvolene sa pozastavuje),
      - nová kampaň len so stavom PAUSED (zapína sa po overení, CLAUDE.md a rozbeh B0),
      - zmena rozpočtu nad BUDGET_JUMP_PCT a cieľa tROAS/tCPA nad TARGET_JUMP_PCT len s allow_large=True,
      - zmena toho, na čo optimalizuje Smart Bidding (konverzné akcie a ciele, iná stratégia, zrušenie cieľa), len
        s allow_bidding_change=True,
      - zápis len do účtu, ktorý poznáme: ID musí byť v operations/daily-check-config.json (pri tom istom kľúči
        klienta) alebo v registri registra; iný účet len s allow_account=True. Prihlásenie dosiahne všetky účty pod
        manažérskymi účtami, preklep v ID alebo pokyn „urob to vo všetkých účtoch“ by inak zapísal cudziemu klientovi,
      - pred zápisom prečíta pôvodné hodnoty, po zápise ich overí spätným čítaním,
      - každý zápis pridá riadok do operations/api-zapisy/<klient>.csv (pred, po, overené). Archív zmien má len
        kampane a rozpočty, tu sú naše zápisy na všetkých úrovniach; denná kontrola z neho pozná vlastnú zmenu
        konverzných akcií.
    Poistka chráni pred omylom v skripte (preklep v sume, pole navyše, odstránenie namiesto pozastavenia), nie
    pred vedomým rozhodnutím: allow_* sa zapína len pre zmenu, ktorú používateľ schválil, a ostáva v skripte ako záznam.

POUŽITIE
    import sys; sys.path.insert(0, "scripts")
    from ads_write import WriteRun

    run = WriteRun.from_args("novostav", "1000353514", "PMax rozpočet 8 → 10 €/deň")   # číta --apply
    run.execute([
        run.update("campaign_budget", "customers/1000353514/campaignBudgets/123", {"amount_micros": 10_000_000}),
        run.update("conversion_action", "customers/1000353514/conversionActions/7", {"primary_for_goal": False}),
        run.create("customer_negative_criterion", {"placement.url": "bebesong.com"}),
    ])

    Enum stačí zadať názvom ({"status": "PAUSED"}). Zložitý create (RSA, assety) si skript poskladá sám cez
    run.client.get_type("MutateOperation") a pošle do execute(); poistky a log platia aj preň. Účet pod iným MCC:
    WriteRun(..., login_customer_id="1000804825").
"""

from __future__ import annotations

import argparse
import csv
import enum
import json
import re
import os
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOG_DIR = ROOT / "operations" / "api-zapisy"
ACCOUNTS_CONFIG = ROOT / "operations" / "daily-check-config.json"
HUB_REGISTRY = Path(__file__).resolve().parent.parent / "operations" / "clients.yaml"     # osobný a voliteľný, nemusí existovať
LOG_FIELDS = ["cas", "skript", "ucet", "ucel", "zdroj", "operacia", "resource_name", "nazov", "pred", "po", "overene"]
LOG_TEXT_MAX = 2000

BUDGET_JUMP_PCT = 20     # playbook bidding-strategy-selector: rozpočet najviac +20 % naraz; presne 20 % prejde
TARGET_JUMP_PCT = 20     # playbook bidding-strategy-selector: cieľ v krokoch 5–20 %
PCT_EPS = 1e-6           # krok presne na hranici (napr. +20 %) nesmie spadnúť na zaokrúhlení desatinných čísel

NAMED = {"campaign", "campaign_budget", "ad_group", "conversion_action", "asset_group", "bidding_strategy"}
# Prvá časť cesty v kampani → typ stratégie (campaign.bidding_strategy_type)
STRATEGY_FIELDS = {"maximize_conversions": "MAXIMIZE_CONVERSIONS",
                   "maximize_conversion_value": "MAXIMIZE_CONVERSION_VALUE",
                   "target_roas": "TARGET_ROAS", "target_cpa": "TARGET_CPA", "manual_cpc": "MANUAL_CPC",
                   "target_spend": "TARGET_SPEND", "target_impression_share": "TARGET_IMPRESSION_SHARE",
                   "manual_cpm": "MANUAL_CPM", "manual_cpv": "MANUAL_CPV", "bidding_strategy": "PORTFOLIO"}
TARGET_LEAVES = {"target_roas", "target_cpa_micros"}
CONV_GOAL_RESOURCES = {"customer_conversion_goal", "campaign_conversion_goal", "conversion_goal_campaign_config",
                       "custom_conversion_goal"}
LABEL_PREFIX = "zmena"                                   # predvolená predpona dátumového štítku
LABEL_COLOR = "#5F6368"
# Časť resource name → úroveň, ku ktorej zmena patrí (ID pred vlnovkou je ID kampane, skupiny alebo skupiny podkladov)
LABEL_PARENTS = {"campaigns": "campaign", "campaignCriteria": "campaign", "campaignAssets": "campaign",
                 "campaignSharedSets": "campaign", "campaignAssetSets": "campaign", "campaignBidModifiers": "campaign",
                 "campaignConversionGoals": "campaign",
                 "adGroups": "ad_group", "adGroupCriteria": "ad_group", "adGroupAds": "ad_group",
                 "adGroupAssets": "ad_group", "adGroupBidModifiers": "ad_group",
                 "assetGroups": "asset_group", "assetGroupAssets": "asset_group",
                 "assetGroupListingGroupFilters": "asset_group", "assetGroupSignals": "asset_group",
                 "campaignBudgets": "budget", "biddingStrategies": "strategy", "ads": "ad"}
LABEL_COLLECTION = {"campaign": "campaigns", "ad_group": "adGroups", "asset_group": "assetGroups"}
# Polia kritéria, ktoré z neho robia publikum, a kanály, kde skupina bez nastavenia publiká len pozoruje
# (scripts/audience_review.py, OBSERVATION_DEFAULT).
AUDIENCE_FIELDS = ("user_list", "user_interest", "custom_audience", "combined_audience", "audience", "life_event",
                   "extended_demographic")
OBSERVATION_CHANNELS = {"SEARCH", "SHOPPING"}
AUDIENCE_DIMENSION = ("AUDIENCE", 3)   # TargetingDimensionEnum.AUDIENCE; vnorená správa dáva enum číslom
CONV_ACTION_FIELDS = {"primary_for_goal", "status", "counting_type", "category", "include_in_conversions_metric"}


# ----------------------------------------------------------------------------------------------- čisté pomocníky
def plain(value):
    """Hodnota do logu a na porovnanie: enum → názov, opakované pole → zoznam, správa → slovník."""
    if isinstance(value, enum.Enum):
        return value.name
    if hasattr(value, "_pb") and hasattr(value._pb, "ListFields"):  # proto-plus správa v opakovanom poli
        return plain(value._pb)
    if hasattr(value, "ListFields"):  # protobuf správa
        return {f.name: plain(v) for f, v in value.ListFields()}
    # upb RepeatedCompositeContainer nemá __iter__ ako atribút (iteruje cez __getitem__), preto aj podľa názvu typu
    if isinstance(value, (list, tuple)) or type(value).__name__.startswith("Repeated") or (
            hasattr(value, "__iter__") and not isinstance(value, (str, bytes, dict)) and hasattr(value, "__len__")):
        return [plain(v) for v in value]
    return value


def set_path(message, path: str, value) -> None:
    """Nastaví vnorené pole (`maximize_conversion_value.target_roas`); enum aj názvom, opakované pole zoznamom."""
    *parents, leaf = path.split(".")
    for part in parents:
        message = getattr(message, part)
    current = getattr(message, leaf)
    if isinstance(current, enum.Enum) and isinstance(value, str):
        value = type(current)[value]
    if isinstance(value, (list, tuple)):
        del current[:]
        current.extend(value)
        return
    setattr(message, leaf, value)


def get_path(message, path: str):
    for part in path.split("."):
        message = getattr(message, part)
    return plain(message)


def _repeated(field) -> bool:
    # protobuf 6 má is_repeated, staršie len label
    flag = getattr(field, "is_repeated", None)
    return flag if flag is not None else field.label == field.LABEL_REPEATED


def flatten(pb, prefix: str = "") -> dict:
    """Nastavené polia protobuf správy ako {cesta: hodnota} (pre create, kde maska nie je)."""
    out = {}
    for field, value in pb.ListFields():
        path = f"{prefix}{field.name}"
        if _repeated(field):
            out[path] = [flatten(v) if field.type == field.TYPE_MESSAGE else v for v in value]
        elif field.type == field.TYPE_MESSAGE:
            out.update(flatten(value, path + "."))
        elif field.type == field.TYPE_ENUM:
            out[path] = field.enum_type.values_by_number[value].name
        else:
            out[path] = value
    return out


def describe(mop) -> dict:
    """MutateOperation → {"resource", "kind", "resource_name", "fields"}; fields pri update len polia z masky."""
    op_field = mop._pb.WhichOneof("operation")
    if not op_field:
        raise ValueError("Prázdna MutateOperation.")
    resource = op_field[: -len("_operation")]
    inner = getattr(mop, op_field)
    kind = inner._pb.WhichOneof("operation")
    if kind == "remove":
        return {"resource": resource, "kind": kind, "resource_name": inner.remove, "fields": {}}
    obj = getattr(inner, kind)
    if kind == "update":
        fields = {p: get_path(obj, p) for p in inner.update_mask.paths}
    else:
        fields = {k: v for k, v in flatten(obj._pb).items() if k != "resource_name"}
    return {"resource": resource, "kind": kind, "resource_name": obj.resource_name, "fields": fields}


def pct(new, old) -> float | None:
    if isinstance(new, bool) or isinstance(old, bool):
        return None
    if not isinstance(new, (int, float)) or not isinstance(old, (int, float)) or not old:
        return None
    return (new - old) / old * 100


def _yaml_field(lines: list[str], name: str) -> str:
    """Text jedného poľa bloku klienta: zvyšok riadka „name:“ a nasledujúce hlbšie odsadené riadky."""
    out, indent = [], None
    for line in lines:
        if indent is None:
            m = re.match(rf"^(\s+){re.escape(name)}:(.*)$", line)
            if m:
                indent, out = len(m.group(1)), [m.group(2)]
        elif not line.strip():
            continue
        elif len(line) - len(line.lstrip()) > indent:
            out.append(line)
        else:
            break
    return "\n".join(out)


def parse_hub_accounts(text: str) -> dict:
    """Register registra → {ID účtu Google Ads: {kľúč klienta v registri, názvy jeho priečinkov v clients/}}.

    Register sa číta po blokoch klientov (riadok „kľúč:“ bez odsadenia), bez knižnice na YAML. ID sa berú
    výhradne z poľa google_ads a len ako kľúč „id“ na začiatku položky ({id: 1234567890, …} alebo „- id: …“),
    priečinky výhradne z poľa priecinky (…/clients/<názov>). Poznámka klienta, ktorá spomenie účet alebo priečinok
    iného klienta, tak nič nepovolí. Klient s viacerými účtami ich má v jednom bloku: ktorý účet patrí ktorému
    priečinku, register nehovorí.
    """
    owners: dict[str, set] = {}
    key, block = None, []

    def close():
        if key is None:
            return
        names = {key} | set(re.findall(r"claude-google-ads/clients/([\w-]+)", _yaml_field(block, "priecinky")))
        accounts = _yaml_field(block, "google_ads")
        ids = re.findall(r"(?:\{|-)\s*id:\s*[\"']?(\d{10})[\"']?\s*(?=[,}\n]|$)", accounts)
        ids += re.findall(r"^\s*[\"']?(\d{10})[\"']?\s*$", accounts.split("\n")[0])      # google_ads: 1234567890
        for cid in ids:
            owners.setdefault(cid, set()).update(names)

    for line in text.splitlines():
        m = re.match(r"^([A-Za-z0-9_][\w-]*):\s*(#.*)?$", line)
        if m:
            close()
            key, block = m.group(1), []
        elif key is not None:
            block.append(line.split(" #")[0])
    close()
    return owners


def load_known_accounts(config: Path = ACCOUNTS_CONFIG, hub: Path = HUB_REGISTRY) -> dict | None:
    """Účty, do ktorých sa smie zapisovať bez allow_account.

    {"by_client": {kľúč: ID}, "ids": {ID, …}, "hub": {ID: {kľúče klienta, ktorému účet v registri patrí}}}.
    by_client sú sledované účty z konfigurácie dennej kontroly, hub a ids navyše účty z registra registra (klient,
    ktorý ešte nie je sledovaný). None = konfigurácia sa nedala prečítať, poistka sa vtedy nedá vyhodnotiť.
    """
    try:
        accounts = json.loads(config.read_text(encoding="utf-8")).get("accounts", [])
    except (OSError, ValueError):
        return None
    by_client = {a["client"]: str(a["customer_id"]).replace("-", "") for a in accounts
                 if a.get("client") and a.get("customer_id")}
    try:
        hub_owners = parse_hub_accounts(hub.read_text(encoding="utf-8"))
    except OSError:
        hub_owners = {}
    return {"by_client": by_client, "ids": set(by_client.values()) | set(hub_owners), "hub": hub_owners}


def account_guard(client_key: str, customer_id: str, known: dict | None, allow_account: bool = False) -> list[str]:
    """Dôvody, prečo do účtu nezapisovať (prázdny zoznam = môže ísť)."""
    if allow_account:
        return []
    if known is None:
        return [f"účet {customer_id}: zoznam sledovaných účtov ({ACCOUNTS_CONFIG.name}) sa nedal prečítať, "
                f"účet neviem overiť. Oprav konfiguráciu, alebo daj allow_account=True."]
    by_client = known["by_client"]
    owner = next((c for c, i in by_client.items() if i == customer_id), None)
    if owner and owner != client_key:
        return [f"účet {customer_id} je v konfigurácii vedený ako „{owner}“, skript uvádza „{client_key}“. "
                f"Oprav kľúč klienta alebo ID; ak je to zámer, daj allow_account=True."]
    if client_key in by_client and by_client[client_key] != customer_id:
        return [f"klient „{client_key}“ má v konfigurácii účet {by_client[client_key]}, skript zapisuje do "
                f"{customer_id}. Oprav ID; ak je to zámer (ďalší účet klienta), daj allow_account=True."]
    if customer_id not in known["ids"]:
        return [f"účet {customer_id} nie je medzi sledovanými účtami ani v registri registra. Over ID; ak ide o nového "
                f"klienta a používateľ zápis schválil, daj allow_account=True."]
    # Účet len z registra registra: aj tu musí sedieť, komu patrí. Samotné ID v registri nestačí, inak by prešiel
    # zápis do účtu iného klienta pod cudzím kľúčom.
    hub_names = known.get("hub", {}).get(customer_id)
    if not owner and hub_names is not None and client_key not in hub_names:
        return [f"účet {customer_id} je v registri registra vedený pod „{', '.join(sorted(hub_names))}“, skript uvádza "
                f"„{client_key}“. Oprav kľúč klienta alebo ID, prípadne doplň priečinok klienta do priecinky.ads "
                f"v registri; ak je to zámer, daj allow_account=True."]
    return []


def guard(infos: list[dict], current: dict, allow_remove: bool = False, allow_large: bool = False,
          allow_bidding_change: bool = False) -> list[str]:
    """Dôvody, prečo zápis zastaviť (prázdny zoznam = môže ísť). current: {resource_name: {cesta: hodnota}}."""
    stop = []
    for info in infos:
        res, kind, rn, fields = info["resource"], info["kind"], info["resource_name"], info["fields"]
        cur = current.get(rn, {})
        label = f"{res} {cur.get('name') or rn}"
        if kind == "remove":
            if not allow_remove:
                stop.append(f"Odstránenie {label}: predvolene pozastav (status PAUSED). Ak používateľ schválil "
                            f"odstránenie, daj allow_remove=True.")
            continue
        if kind == "create":
            if res == "campaign" and fields.get("status") != "PAUSED":
                stop.append(f"Nová kampaň „{fields.get('name', '?')}“ musí vzniknúť so stavom PAUSED (CLAUDE.md, "
                            f"rozbeh B0); zapni ju až po overení: update(…, {{'status': 'ENABLED'}}).")
            continue
        if not fields:
            stop.append(f"Úprava {label} nemá v maske žiadne pole: zápis by nič nezmenil.")
            continue

        if res in CONV_GOAL_RESOURCES or (res == "conversion_action" and CONV_ACTION_FIELDS & set(fields)):
            if not allow_bidding_change:
                stop.append(f"Úprava {label} ({', '.join(sorted(fields))}) mení, na čo optimalizuje Smart Bidding. "
                            f"Ak ju používateľ schválil, daj allow_bidding_change=True.")

        if res == "campaign":
            current_type = cur.get("bidding_strategy_type")
            portfolio = cur.get("bidding_strategy")
            for group in sorted({p.split(".")[0] for p in fields} & set(STRATEGY_FIELDS)):
                if allow_bidding_change:
                    break
                if portfolio and group != "bidding_strategy":
                    stop.append(f"{label}: kampaň je na portfóliovej stratégii, {group} ju prepne na vlastnú. Ak to "
                                f"používateľ schválil, daj allow_bidding_change=True.")
                elif current_type and (group == "bidding_strategy" or STRATEGY_FIELDS[group] != current_type):
                    stop.append(f"{label}: zmena stratégie {current_type} → {STRATEGY_FIELDS[group]}. Ak ju používateľ "
                                f"schválil, daj allow_bidding_change=True.")

        for path, new in fields.items():
            old = cur.get(path)
            leaf = path.split(".")[-1]
            if res == "campaign_budget" and leaf == "amount_micros":
                change = pct(new, old)
                if change is not None and abs(change) > BUDGET_JUMP_PCT + PCT_EPS and not allow_large:
                    stop.append(f"{label}: rozpočet {old / 1e6:.2f} → {new / 1e6:.2f} ({change:+.0f} %), viac než "
                                f"±{BUDGET_JUMP_PCT} %. Ak to používateľ schválil, daj allow_large=True.")
            elif leaf in TARGET_LEAVES and res in ("campaign", "bidding_strategy"):
                if not new and old and not allow_bidding_change:
                    stop.append(f"{label}: {path} {old} → bez cieľa (stratégia bez cieľa ROAS/CPA). Ak to používateľ "
                                f"schválil, daj allow_bidding_change=True.")
                change = pct(new, old)
                if new and change is not None and abs(change) > TARGET_JUMP_PCT + PCT_EPS and not allow_large:
                    stop.append(f"{label}: {path} {old} → {new} ({change:+.0f} %), viac než ±{TARGET_JUMP_PCT} %. "
                                f"Ak to používateľ schválil, daj allow_large=True.")
            elif leaf in TARGET_LEAVES and res == "ad_group":
                # Vlastný cieľ skupiny prebíja cieľ kampane (kampaň môže mať 450 % a skupina 520 %).
                # Zrušený cieľ skupiny = skupina zdedí cieľ kampane, ktorý môže byť iný.
                if not new and old and not allow_bidding_change:
                    stop.append(f"{label}: {path} {old} → bez vlastného cieľa, skupina zdedí cieľ kampane. Over, "
                                f"že je rovnaký (alebo ho mení ten istý beh); ak to používateľ schválil, daj "
                                f"allow_bidding_change=True.")
                change = pct(new, old)
                if new and change is not None and abs(change) > TARGET_JUMP_PCT + PCT_EPS and not allow_large:
                    stop.append(f"{label}: {path} {old} → {new} ({change:+.0f} %), viac než ±{TARGET_JUMP_PCT} %. "
                                f"Ak to používateľ schválil, daj allow_large=True.")
    return stop


def label_name(prefix: str, day) -> str:
    """Názov dátumového štítku: „zmena 24.12.2026“."""
    return f"{prefix} {day.day}.{day.month}.{day.year}"


def label_pattern(prefix: str) -> re.Pattern:
    """Štítky, ktoré smieme z kampane odpojiť: len náš presný tvar, nie cudzí štítok s podobným názvom."""
    return re.compile(rf"^{re.escape(prefix)} \d{{1,2}}\.\d{{1,2}}\.\d{{4}}$")


def load_label_prefix(config: Path = ACCOUNTS_CONFIG) -> str:
    """Predpona štítku z konfigurácie; chýbajúci kľúč = predvolená, prázdny reťazec = štítok vypnutý."""
    try:
        value = json.loads(config.read_text(encoding="utf-8")).get("change_label_prefix", LABEL_PREFIX)
    except (OSError, ValueError):
        return LABEL_PREFIX
    return str(value or "").strip()


def touched(infos: list[dict], results: list[str]) -> dict[str, set]:
    """Čo zápis zmenil, po úrovniach: {"campaign", "ad_group", "asset_group", "budget", "strategy", "ad"} → resource
    names. Berie výsledok operácie (pri create skutočný názov), jej resource name a odkazy `campaign`, `ad_group`
    a `asset_group` v poliach. Dočasné názvy (záporné ID) a zdroje bez kampane (účet, zoznam, asset) vynecháva."""
    out: dict[str, set] = {k: set() for k in ("campaign", "ad_group", "asset_group", "budget", "strategy", "ad")}

    def add(name) -> None:
        m = re.match(r"^(customers/\d+)/([A-Za-z]+)/(\d+)", str(name or ""))
        level = LABEL_PARENTS.get(m.group(2)) if m else None
        if not level:
            return
        collection = LABEL_COLLECTION.get(level, m.group(2))
        out[level].add(f"{m.group(1)}/{collection}/{m.group(3)}")

    for info, result in zip(infos, list(results) + [""] * len(infos)):
        add(result)
        add(info["resource_name"])
        for key in ("campaign", "ad_group", "asset_group"):
            add(info["fields"].get(key))
    return out


def audience_changes(infos: list[dict]) -> dict[str, dict]:
    """Čo beh mení na publikách skupín: {ad_group resource_name: {"adding": počet, "observation": bool | None}}.
    adding = nové kladné kritériá publika; observation = nový režim (True Pozorovanie, False Cielenie), ak sa mení."""
    out: dict[str, dict] = {}
    for i in infos:
        f = i["fields"]
        if i["resource"] == "ad_group_criterion" and i["kind"] == "create" and f.get("ad_group") \
                and not f.get("negative") and any(k.split(".")[0] in AUDIENCE_FIELDS for k in f):
            out.setdefault(f["ad_group"], {"adding": 0, "observation": None})["adding"] += 1
        if i["resource"] == "ad_group" and i["kind"] == "update" and i["resource_name"]:
            for path, value in f.items():
                if path.startswith("targeting_setting") and isinstance(value, (list, dict)):
                    rows = value if isinstance(value, list) else value.get("target_restrictions", [])
                    for r in rows:
                        if isinstance(r, dict) and r.get("targeting_dimension") in AUDIENCE_DIMENSION:
                            # bid_only = False protobuf v zozname polí neuvedie: chýbajúce pole je Cielenie
                            out.setdefault(i["resource_name"], {"adding": 0, "observation": None})["observation"] = \
                                bool(r.get("bid_only", False))
    return out


def audience_warnings(groups: list[dict]) -> list[str]:
    """Upozornenia k režimu publík. groups: [{"name", "channel", "observation" (dnes), "audiences" (dnes kladných),
    "adding", "new_observation" (None = režim sa nemení)}]. Len vyhľadávacie a nákupné kampane: v obsahových,
    video a Demand Gen je cielenie publikom bežný stav."""
    out = []
    for g in groups:
        if g["channel"] not in OBSERVATION_CHANNELS:
            continue
        new = g.get("new_observation")
        after = g["observation"] if new is None else new
        total = g["audiences"] + g["adding"]
        who = f"skupina „{g['name']}“"
        if not after and new is False and g["observation"]:
            out.append(f"{who} sa prepína z Pozorovania na Cielenie: reklamu uvidia len ľudia z {total} segmentov. "
                       "Ostatným sa prestane zobrazovať; ak nejde o zámernú kampaň pre návštevníkov, nechaj Pozorovanie"
                       if total else
                       f"{who} sa prepína na Cielenie bez publika v skupine: dnes sa nič nezúži, zúži sa pri prvom pridanom segmente")
        elif not after and g["adding"] and g["audiences"] == 0:
            out.append(f"{who} je v režime Cielenie a zatiaľ nemá publikum: po pridaní uvidia reklamu len ľudia "
                       f"z {g['adding']} pridaných segmentov. Ak majú slúžiť na dáta, prepni skupinu na Pozorovanie")
        elif not after and g["adding"]:
            out.append(f"{who} je v režime Cielenie ({g['audiences']} segmentov): pridaný segment okruh rozšíri, "
                       "nie je to pozorovanie")
        elif after and new is True and not g["observation"]:
            out.append(f"{who} sa prepína z Cielenia na Pozorovanie: reklama pôjde všetkým, nielen {g['audiences']} "
                       "segmentom. Počítaj s vyšším dosahom a útratou")
    return out


def same(a, b) -> bool:
    if isinstance(a, float) or isinstance(b, float):
        try:
            return abs(float(a) - float(b)) <= 1e-6 * max(1.0, abs(float(a)))
        except (TypeError, ValueError):
            return False
    # Zoznam správ (napr. Audience.dimensions) Google pri uložení preradí: porovnáva sa obsah bez poradia.
    if isinstance(a, list) and isinstance(b, list) and a and all(isinstance(x, dict) for x in a + b):
        key = lambda x: json.dumps(x, sort_keys=True, default=str)   # noqa: E731
        return sorted(map(key, a)) == sorted(map(key, b))
    return a == b


def fmt(path: str, value) -> str:
    if path.endswith("_micros") and isinstance(value, (int, float)):
        return f"{value / 1e6:.2f}"
    return json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else str(value)


def plan_lines(infos: list[dict], current: dict) -> list[str]:
    out = []
    for info in infos:
        res, kind, rn, fields = info["resource"], info["kind"], info["resource_name"], info["fields"]
        cur = current.get(rn, {})
        head = " ".join(x for x in (f"  {kind.upper():6}", res, cur.get("name") or fields.get("name") or rn) if x)
        if kind == "update":
            parts = []
            for path, new in fields.items():
                change = pct(new, cur.get(path))
                parts.append(f"{path} {fmt(path, cur.get(path))} → {fmt(path, new)}"
                             + (f" ({change:+.0f} %)" if change is not None else ""))
            head += ": " + "; ".join(parts)
        elif kind == "create":
            # zoznam jednoduchých hodnôt (adresy odkazu, hodnoty úryvku) patrí do náhľadu; vnorené správy nie
            simple = lambda v: not isinstance(v, dict) and not (  # noqa: E731
                isinstance(v, list) and any(isinstance(x, (list, dict)) for x in v))
            shown = [f"{p}={fmt(p, v)}" for p, v in fields.items() if simple(v)][:8]
            head += (": " + ", ".join(shown)) if shown else ""
        out.append(head)
    return out


# ------------------------------------------------------------------------------------------------------ beh zápisu
class WriteRun:
    def __init__(self, client_key: str, customer_id: str, purpose: str, apply: bool = False,
                 login_customer_id: str | None = None, allow_remove: bool = False, allow_large: bool = False,
                 allow_bidding_change: bool = False, allow_account: bool = False, client=None,
                 log_dir: Path = LOG_DIR, known_accounts: dict | None = None, label: bool | str = True):
        self.client_key, self.customer_id, self.purpose, self.apply = client_key, customer_id.replace("-", ""), \
            purpose, apply
        self.allow = {"allow_remove": allow_remove, "allow_large": allow_large,
                      "allow_bidding_change": allow_bidding_change}
        self.allow_account = allow_account
        # Dátumový štítok: True = predpona z konfigurácie, reťazec = táto predpona, False alebo "" = bez štítku
        self.label = label
        self.known_accounts = known_accounts    # None = načíta sa z konfigurácie pri execute(); testy ho podávajú
        self.log_dir = log_dir
        self.written = False                    # True od chvíle, keď Google zápis prijal (aj keby potom niečo zlyhalo)
        self.hints: list[str] = []              # popisy operácií v tom istom poradí (názvy kampaní pre kontrolu briefu)
        self.client = client or self._client(login_customer_id or os.environ["GOOGLE_ADS_CUSTOMER_ID"])

    @classmethod
    def from_args(cls, client_key: str, customer_id: str, purpose: str, **kwargs) -> "WriteRun":
        ap = argparse.ArgumentParser(description=purpose)
        ap.add_argument("--apply", action="store_true", help="zapísať (bez neho len náhľad cez validate_only)")
        ap.add_argument("--no-label", action="store_true", help="bez dátumového štítku na zmenených kampaniach")
        args, _ = ap.parse_known_args()
        if args.no_label:
            kwargs["label"] = False
        return cls(client_key, customer_id, purpose, apply=args.apply, **kwargs)

    @staticmethod
    def _client(login_customer_id: str):
        from google.ads.googleads.client import GoogleAdsClient
        return GoogleAdsClient.load_from_dict({
            "client_id": os.environ["GOOGLE_ADS_CLIENT_ID"],
            "client_secret": os.environ["GOOGLE_ADS_CLIENT_SECRET"],
            "refresh_token": os.environ["GOOGLE_ADS_REFRESH_TOKEN"],
            "login_customer_id": login_customer_id.replace("-", ""),
            "use_proto_plus": True,
        })

    # --- skladanie operácií
    def _mop(self, resource: str):
        mop = self.client.get_type("MutateOperation")
        return mop, getattr(mop, f"{resource}_operation")

    def update(self, resource: str, resource_name: str, fields: dict):
        """Úprava s maskou presne zo zadaných ciest (aj False / 0 / "").

        Hodnota None pole vymaže: cesta ide do masky, pole ostane nenastavené. Tak sa ruší napr. vlastný cieľ
        skupiny (ad_group.target_roas); hodnotu 0 Google odmietne (RangeError TOO_LOW).
        """
        mop, op = self._mop(resource)
        op.update.resource_name = resource_name
        for path, value in fields.items():
            if value is not None:
                set_path(op.update, path, value)
        op.update_mask.paths.extend(fields)
        return mop

    def create(self, resource: str, fields: dict):
        mop, op = self._mop(resource)
        for path, value in fields.items():
            set_path(op.create, path, value)
        return mop

    def remove(self, resource: str, resource_name: str):
        mop, op = self._mop(resource)
        op.remove = resource_name
        return mop

    # --- čítanie
    def _search(self, query: str):
        return self.client.get_service("GoogleAdsService").search(customer_id=self.customer_id, query=query)

    def read(self, infos: list[dict]) -> dict:
        """Dnešné hodnoty polí, ktoré sa menia: {resource_name: {cesta: hodnota, "name"?, "bidding_strategy_type"?}}."""
        by_res: dict[str, dict[str, set]] = {}
        for info in infos:
            if info["kind"] == "create" or not info["resource_name"]:
                continue
            entry = by_res.setdefault(info["resource"], {"names": set(), "paths": set()})
            entry["names"].add(info["resource_name"])
            entry["paths"].update(info["fields"])
        out: dict[str, dict] = {}
        for res, entry in by_res.items():
            paths = set(entry["paths"]) | ({"name"} if res in NAMED else set())
            if res == "campaign" and any(p.split(".")[0] in STRATEGY_FIELDS for p in entry["paths"]):
                paths |= {"bidding_strategy_type", "bidding_strategy"}
            names = ", ".join(f"'{n}'" for n in sorted(entry["names"]))
            select = ", ".join([f"{res}.resource_name"] + [f"{res}.{p}" for p in sorted(paths)])
            for row in self._search(f"SELECT {select} FROM {res} WHERE {res}.resource_name IN ({names})"):
                obj = getattr(row, res)
                out[obj.resource_name] = {p: get_path(obj, p) for p in paths}
        return out

    def _exists(self, res: str, names: list[str]) -> dict[str, str | None]:
        """{resource_name: stav alebo "" (zdroj bez stavu)}; chýbajúci zdroj v slovníku nie je."""
        quoted = ", ".join(f"'{n}'" for n in names)
        try:
            rows = self._search(f"SELECT {res}.resource_name, {res}.status FROM {res} "
                                f"WHERE {res}.resource_name IN ({quoted})")
            return {getattr(r, res).resource_name: getattr(r, res).status.name for r in rows}
        except Exception:  # zdroj bez poľa status
            rows = self._search(f"SELECT {res}.resource_name FROM {res} WHERE {res}.resource_name IN ({quoted})")
            return {getattr(r, res).resource_name: "" for r in rows}

    # --- beh
    def execute(self, ops: list) -> list[str]:
        """Poistky → náhľad alebo zápis → overenie → log. Vracia resource names výsledkov (pri náhľade [])."""
        infos = [describe(m) for m in ops]
        # Účet sa overuje ako prvý, ešte pred čítaním: do cudzieho účtu sa nejde ani po pôvodné hodnoty.
        known = self.known_accounts if self.known_accounts is not None else load_known_accounts()
        wrong = account_guard(self.client_key, self.customer_id, known, self.allow_account)
        if wrong:
            sys.exit(f"ZASTAVENÉ poistkou na účet, nič nezapísané ({self.purpose}):\n"
                     + "\n".join(f"  - {s}" for s in wrong))
        current = self.read(infos)
        stop = guard(infos, current, **self.allow)
        print(f"{'ZÁPIS' if self.apply else 'NÁHĽAD'} — {self.purpose} (účet {self.customer_id}, {len(ops)} operácií)")
        print("\n".join(plan_lines(infos, current)))
        if not self.apply:
            self.print_brief_rules(infos, current)
            if not self.hints:                  # fronta čakajúcich zmien má vlastnú kontrolu pred zapnutím
                self.print_tree_check(infos)
            self.print_audience_check(infos)
        if stop:
            sys.exit("\nZASTAVENÉ poistkou, nič nezapísané:\n" + "\n".join(f"  - {s}" for s in stop))

        req = self.client.get_type("MutateGoogleAdsRequest")
        req.customer_id = self.customer_id
        req.mutate_operations.extend(ops)
        req.validate_only = not self.apply
        response = self.client.get_service("GoogleAdsService").mutate(request=req)
        if not self.apply:
            print("Náhľad OK (validate_only), nič nezapísané. Spusti s --apply.")
            return []
        self.written = True

        results = []
        for info, r in zip(infos, response.mutate_operation_responses):
            field = r._pb.WhichOneof("response")
            results.append(getattr(r, field).resource_name if field else info["resource_name"])
        # Účet je od tejto chvíle zmenený. Výsledok ide na konzolu ešte pred overením a zápis do logu bez ohľadu
        # na to, či overenie prebehne: inak by sa pri chybe čítania stratil záznam aj resource_name novej
        # entity a opakované --apply by vytvorilo duplikát (audit 5. 11. 2026, nález 1).
        print("Mutate prijatý: " + ", ".join(results))
        verify_error = None
        try:
            problems = self.verify(infos, results)
        except Exception as exc:   # overenie nedostupné ≠ overené; zápis sa neopakuje
            problems, verify_error = [], f"{type(exc).__name__}: {exc}"
        self.log(infos, results, current, problems, verify_error)
        if verify_error:
            sys.exit(f"\nOVERENIE NEPREBEHLO ({verify_error[:300]}). Zápis prebehol a je v logu ako neoverený; "
                     "nespúšťaj znova --apply, over v účte:\n" + "\n".join(f"  - {r}" for r in results))
        if problems:
            sys.exit("\nOVERENIE NESEDÍ (zápis prebehol, over účet):\n" + "\n".join(f"  - {p}" for p in problems))
        log = self.log_path()
        print(f"Zapísané a overené spätným čítaním. Log: {log.relative_to(ROOT) if log.is_relative_to(ROOT) else log}")
        self.label_campaigns(infos, results)
        return results

    def label_campaigns(self, infos: list[dict], results: list[str], today=None) -> list[str]:
        """Dátumový štítok na kampane, ktorých sa zápis týkal. Vracia ich názvy. Pomôcka: chyba zápis nevracia."""
        prefix = load_label_prefix() if self.label is True else str(self.label or "").strip()
        if not prefix:
            return []
        try:
            done = self._label_campaigns(touched(infos, results), prefix, today or datetime.now().date())
        except Exception as exc:  # noqa: BLE001  (štítok je doplnok, zápis už prebehol a je v logu)
            print(f"Dátumový štítok sa nepodarilo nastaviť ({type(exc).__name__}: {' '.join(str(exc).split())[:160]}). "
                  "Zápis prebehol a je v logu.")
            return []
        if done:
            print(f"Štítok „{label_name(prefix, today or datetime.now().date())}“ na kampaniach: {', '.join(done)}")
        return done

    def _label_campaigns(self, what: dict[str, set], prefix: str, day) -> list[str]:
        quote = lambda names: ", ".join(f"'{n}'" for n in sorted(names))  # noqa: E731
        campaigns: dict[str, str] = {}                      # resource name → názov
        lookups = [("campaign", "campaign", "campaign.resource_name"), ("ad_group", "ad_group", "ad_group.resource_name"),
                   ("asset_group", "asset_group", "asset_group.resource_name"),
                   ("budget", "campaign", "campaign.campaign_budget"), ("strategy", "campaign", "campaign.bidding_strategy"),
                   ("ad", "ad_group_ad", "ad_group_ad.ad.resource_name")]
        for level, source, field in lookups:
            if not what[level]:
                continue
            extra = "" if source == "campaign" else f", {field}"
            for row in self._search(f"SELECT campaign.resource_name, campaign.name, campaign.status{extra} FROM {source} "
                                    f"WHERE {field} IN ({quote(what[level])}) AND campaign.status != 'REMOVED'"):
                campaigns[row.campaign.resource_name] = row.campaign.name
        if not campaigns:
            return []
        name, ours = label_name(prefix, day), label_pattern(prefix)
        label_rn = next((r.label.resource_name for r in self._search(
            f"SELECT label.resource_name, label.name, label.status FROM label "
            f"WHERE label.name = '{name}' AND label.status = 'ENABLED'")), None)
        has, old = set(), []
        for row in self._search("SELECT campaign.resource_name, label.name, campaign_label.resource_name "
                                f"FROM campaign_label WHERE campaign.resource_name IN ({quote(campaigns)})"):
            if row.label.name == name:
                has.add(row.campaign.resource_name)
            elif ours.match(row.label.name or ""):
                old.append(row.campaign_label.resource_name)
        ops = []
        if not label_rn:
            label_rn = f"customers/{self.customer_id}/labels/-1"
            ops.append(self.create("label", {"resource_name": label_rn, "name": name,
                                             "text_label.background_color": LABEL_COLOR,
                                             "text_label.description": "Posledná zmena kampane cez nástroj"}))
        ops += [self.create("campaign_label", {"campaign": rn, "label": label_rn}) for rn in sorted(campaigns) if rn not in has]
        ops += [self.remove("campaign_label", rn) for rn in old]      # odpája sa len štítok, kampaň ani štítok sa nemaže
        if ops:
            req = self.client.get_type("MutateGoogleAdsRequest")
            req.customer_id = self.customer_id
            req.mutate_operations.extend(ops)
            self.client.get_service("GoogleAdsService").mutate(request=req)
        return sorted(campaigns.values())

    def print_tree_check(self, infos: list[dict]) -> None:
        """Strom produktov toho, čo sa zapína a v účte už existuje. Len upozornenie."""
        import product_tree
        levels = {"campaign": "campaign_id", "ad_group": "ad_group_id", "asset_group": "asset_group_id"}
        lines = []
        for i in infos:
            if i["kind"] == "update" and i["resource"] in levels and plain(i["fields"].get("status")) == "ENABLED":
                try:
                    lines += product_tree.check(self.client.get_service("GoogleAdsService"), self.customer_id,
                                                **{levels[i["resource"]]: i["resource_name"].rsplit("/", 1)[-1]})
                except Exception as exc:  # noqa: BLE001  (doplnok náhľadu, nesmie ho zastaviť)
                    lines.append(f"Strom produktov sa nepodarilo overiť ({type(exc).__name__}); over ho ručne")
        if lines:
            print("\nSTROM PRODUKTOV pred zapnutím (zmenu nezastavuje):\n" + "\n".join(f"  - {line}" for line in lines) + "\n")

    def print_audience_check(self, infos: list[dict]) -> None:
        """Režim publík skupín, ktorým beh pridáva publikum alebo mení režim. Len upozornenie."""
        changes = audience_changes(infos)
        if not changes:
            return
        try:
            names = ", ".join(f"'{n}'" for n in sorted(changes))
            groups = {}
            for row in self._search(
                    "SELECT ad_group.resource_name, ad_group.name, campaign.advertising_channel_type, "
                    f"ad_group.targeting_setting.target_restrictions FROM ad_group WHERE ad_group.resource_name IN ({names})"):
                channel = plain(row.campaign.advertising_channel_type)
                observation = channel in OBSERVATION_CHANNELS
                for t in row.ad_group.targeting_setting.target_restrictions:
                    if plain(t.targeting_dimension) == "AUDIENCE":
                        observation = bool(t.bid_only)
                groups[row.ad_group.resource_name] = {"name": row.ad_group.name, "channel": channel,
                                                      "observation": observation, "audiences": 0}
            if groups:
                for row in self._search(
                        "SELECT ad_group.resource_name, ad_group_criterion.type, ad_group_criterion.negative, "
                        "ad_group_criterion.status FROM ad_group_criterion "
                        f"WHERE ad_group.resource_name IN ({', '.join(repr(n) for n in sorted(groups))}) "
                        "AND ad_group_criterion.type IN ('USER_LIST', 'USER_INTEREST', 'CUSTOM_AUDIENCE', "
                        "'COMBINED_AUDIENCE', 'AUDIENCE') AND ad_group_criterion.negative = FALSE "
                        "AND ad_group_criterion.status != 'REMOVED'"):
                    groups[row.ad_group.resource_name]["audiences"] += 1
            lines = audience_warnings([{**g, "adding": changes[rn]["adding"], "new_observation": changes[rn]["observation"]}
                                       for rn, g in groups.items()])
        except Exception as exc:  # noqa: BLE001  (doplnok náhľadu, nesmie ho zastaviť)
            lines = [f"Režim publík sa nepodarilo overiť ({type(exc).__name__}); over Cielenie / Pozorovanie ručne"]
        if lines:
            print("\nPUBLIKÁ, Cielenie alebo Pozorovanie (zmenu nezastavuje, over pred schválením):\n"
                  + "\n".join(f"  - {line}" for line in lines) + "\n")

    def print_brief_rules(self, infos: list[dict], current: dict) -> None:
        """Pravidlá z briefu, ktorých sa zmeny týkajú. Len upozornenie: rozpor posúdi človek, ktorý zmenu schvaľuje."""
        import brief_rules
        hints = self.hints if len(self.hints) == len(infos) else [self.purpose] * len(infos)
        lines = brief_rules.check(self.client_key, [brief_rules.change_of(i, current.get(i["resource_name"]), h)
                                                    for i, h in zip(infos, hints)])
        if lines:
            print("\nPRAVIDLÁ Z BRIEFU, ktorých sa zmena týka (nezastavujú ju, over pred schválením):\n"
                  + "\n".join(f"  - {line}" for line in lines) + "\n")

    def verify(self, infos: list[dict], results: list[str]) -> list[str]:
        problems = []
        updates = [dict(i, resource_name=r) for i, r in zip(infos, results) if i["kind"] == "update"]
        after = self.read(updates) if updates else {}
        for info in updates:
            got = after.get(info["resource_name"], {})
            for path, want in info["fields"].items():
                if not same(got.get(path), want):
                    problems.append(f"{info['resource']} {info['resource_name']}: {path} je {got.get(path)}, "
                                    f"čakal som {want}")
        for res in {i["resource"] for i in infos if i["kind"] in ("create", "remove")}:
            created = [r for i, r in zip(infos, results) if i["resource"] == res and i["kind"] == "create"]
            removed = [i["resource_name"] for i in infos if i["resource"] == res and i["kind"] == "remove"]
            found = self._exists(res, created + removed)
            # Uzol stromu produktov (listing group) nahradený v tom istom behu dostane to isté ID: Google ho skladá
            # z hodnoty uzla. Odstránený a nový zdroj sú potom jeden resource name a „stále existuje“ je správne
            # (napr. uzol UNIT nahradený uzlom SUBDIVISION s tou istou hodnotou; falošná nezhoda by zastavila beh).
            reused = set(created) & set(removed)
            problems += [f"{res} {n}: po vytvorení ho účet nevracia" for n in created if n not in found]
            problems += [f"{res} {n}: po odstránení stále existuje" for n in removed
                         if n not in reused and n in found and found[n] not in ("REMOVED",)]
        return problems

    def log_path(self) -> Path:
        return self.log_dir / f"{self.client_key}.csv"

    def log(self, infos: list[dict], results: list[str], current: dict, problems: list[str],
            verify_error: str | None = None) -> None:
        """Riadok za každú operáciu; overene = áno / nie / „neoverené: <dôvod>“ (čítanie po zápise zlyhalo)."""
        path = self.log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        new_file = not path.exists()
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        script = Path(sys.argv[0]).name
        with open(path, "a", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=LOG_FIELDS)
            if new_file:
                writer.writeheader()
            for info, rn in zip(infos, results):
                cur = current.get(info["resource_name"], {})
                before = {p: cur.get(p) for p in info["fields"]} if info["kind"] == "update" else {}
                bad = any(rn in p for p in problems)
                writer.writerow({
                    "cas": now, "skript": script, "ucet": self.customer_id, "ucel": self.purpose,
                    "zdroj": info["resource"], "operacia": info["kind"], "resource_name": rn,
                    "nazov": cur.get("name") or info["fields"].get("name", ""),
                    "pred": json.dumps(before, ensure_ascii=False)[:LOG_TEXT_MAX],
                    "po": json.dumps(info["fields"], ensure_ascii=False, default=str)[:LOG_TEXT_MAX],
                    "overene": (f"neoverené: {verify_error}"[:LOG_TEXT_MAX] if verify_error
                                else "nie" if bad else "áno"),
                })
