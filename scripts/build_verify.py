#!/usr/bin/env python3
"""
Kontrola založenej kampane oproti plánu (Google Ads)
====================================================

ÚČEL
    Po založení kampane cez API (alebo po každej etape zakladania) prečíta kampaň späť z účtu a porovná ju so
    schváleným plánom položku po položke: nastavenia, skupiny, slová s typom zhody a ponukou, celé texty RSA
    s pinmi, cieľové URL, negatíva, zdieľané zoznamy, ciele konverzií a assety kampane. Hlásenie o úspechu
    zápisu hovorí len to, že Google zmenu prijal; čo sa naozaj uložilo, ukáže až spätné čítanie.
    Doteraz build skripty overovali len počty (skupiny, reklamy, slová), takže preklep v nadpise, iný typ zhody
    alebo chýbajúca lokalita prešli. Súčasť brány B0 v `operations/playbooks/rozbeh-kampane-skill.md`.

    Kontroluje len to, čo plán uvádza (chýbajúci kľúč = nekontroluje sa). Neznámy kľúč (preklep) je nezhoda;
    poznámku do plánu daj pod kľúč začínajúci „_“. V sekcii, ktorú plán uvádza, je chyba
    aj položka v účte navyše (slovo, negatívum, skupina, asset), lebo build má dať presne plán.
    Výnimka: pozastavená skupina, slovo alebo reklama je nezhoda vždy, aj keď plán stav alebo celú sekciu
    ad_groups neuvádza. Kampaň
    sa po kontrole zapína a pozastavené vnútro by nebežalo bez toho, aby to niekto videl. Zámerne pozastavenú
    skupinu označ v pláne `"status": "PAUSED"`, zámerne pozastavené slová alebo reklamy `"allow_paused": true`.
    Skript LEN ČÍTA a nič nemení.

PLÁN (JSON alebo dict z build skriptu; všetky kľúče okrem campaign.name sú voliteľné)
    {
      "customer_id": "1234567890", "login_customer_id": "1234567890",
      "campaign": {
        "name": "s_lead_maxclicks_sk_okna", "status": "PAUSED", "budget": 30,
        "bidding": "TARGET_SPEND", "cpc_ceiling": 1.5, "target_cpa": null, "target_roas": null,
        "portfolio": "názov portfóliovej stratégie",
        "networks": {"google_search": true, "search_partners": false, "display": false},
        "geo_type": "PRESENCE", "locations": ["21336"], "excluded_locations": [],
        "proximity": [{"radius": 20, "units": "KILOMETERS", "lat": 48.15, "lng": 17.11}],
        "ai_max": false,
        "asset_automation": {"TEXT_ASSET_AUTOMATION": "OPTED_OUT",
                             "FINAL_URL_EXPANSION_TEXT_ASSET_AUTOMATION": "OPTED_OUT"},
        "conversion_goals": ["SUBMIT_LEAD_FORM/WEBSITE"],
        "shared_sets": ["Univerzálne negatíva SK"],
        "negatives": [["praca", "PHRASE"], ["brigada", "PHRASE"]]
      },
      "ad_groups": [
        {"name": "okna_bratislava", "status": "ENABLED", "cpc_bid": 1.2,
         "keywords": [["plastové okná bratislava", "PHRASE"], ["plastové okná bratislava", "EXACT", 1.5]],
         "negatives": [["svojpomocne", "PHRASE"]],
         "ads": [{"headlines": [{"text": "Plastové okná Bratislava", "pin": "HEADLINE_1"}, "Montáž do 14 dní"],
                  "descriptions": ["…"], "final_url": "https://…", "path1": "okna", "path2": "bratislava"}]}
      ],
      "assets": {"sitelinks": [{"text": "Cenník", "desc1": "…", "desc2": "…", "url": "https://…"}],
                 "callouts": ["Záruka 10 rokov"], "snippets": [{"header": "Služby", "values": ["…"]}],
                 "calls": [{"phone": "+421900000000", "country": "SK"}]}
    }
    Slovo: [text, typ zhody] alebo [text, typ zhody, ponuka]. Nadpis: text alebo {"text", "pin"}. Peniaze v mene účtu.
    Ciele konverzií = kategória/pôvod akcií, ktoré kampaň používa na bidding (campaign_conversion_goal.biddable).

POUŽITIE
    .venv/bin/python scripts/build_verify.py --plan plan.json                 # kontrola, exit 0 = sedí, 1 = nesedí
    .venv/bin/python scripts/build_verify.py --dump "<názov kampane>" --customer-id 123 > plan.json
                                                                              # stav kampane ako plán (vzor, kópia)
    Z build skriptu (po execute, pred zapnutím kampane):
        from build_verify import verify_or_exit                  # scripts/ v sys.path
        verify_or_exit(PLAN, client=run.client)                  # nesedí → sys.exit, kampaň ostáva PAUSED

NEKONTROLUJE
    Assety na úrovni skupiny a účtu, obrázky, logo a názov firmy, rozvrh, zariadenia, publiká, sledovacie šablóny
    a vlastné parametre ({_campaign} rieši `utm_setup.py --sync-only`), stav schválenia reklám (ten je až po
    posúdení Googlom, brána B1).
"""

from __future__ import annotations
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import json
import os
import sys
from collections import Counter

MONEY_EPS = 0.005
COORD_DECIMALS = 2

# Prvá časť: čo plán smie uviesť → ako sa to v reporte volá
LABELS = {"status": "Stav", "budget": "Denný rozpočet", "bidding": "Stratégia", "cpc_ceiling": "Strop CPC",
          "target_cpa": "Cieľ CPA", "target_roas": "Cieľ ROAS", "portfolio": "Portfóliová stratégia",
          "networks": "Siete", "geo_type": "Typ cielenia polohy", "locations": "Cielené lokality",
          "excluded_locations": "Vylúčené lokality", "proximity": "Okruh", "ai_max": "AI Max",
          "asset_automation": "Automatika textov a URL", "conversion_goals": "Ciele konverzií",
          "shared_sets": "Zdieľané zoznamy negatív", "negatives": "Negatíva kampane"}


# ---------- normalizácia ----------

def norm_kw(text: str) -> str:
    """Slová a negatíva: Google ich páruje bez ohľadu na veľkosť písmen, medzery navyše sa nerátajú."""
    return " ".join(str(text).split()).casefold()


def norm_text(text: str) -> str:
    """Texty reklám a assetov sa porovnávajú presne, len bez medzier navyše na okrajoch."""
    return " ".join(str(text).split())


def keyword_items(rows) -> list[tuple]:
    """[text, zhoda(, ponuka)] → (text, ZHODA, ponuka|None)."""
    out = []
    for r in rows or []:
        bid = float(r[2]) if len(r) > 2 and r[2] is not None else None
        out.append((norm_kw(r[0]), str(r[1]).upper(), bid))
    return out


def headline_items(rows) -> list[tuple[str, str]]:
    out = []
    for h in rows or []:
        if isinstance(h, dict):
            out.append((norm_text(h["text"]), (h.get("pin") or "").upper()))
        else:
            out.append((norm_text(h), ""))
    return out


def money_eq(a, b) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return abs(float(a) - float(b)) < MONEY_EPS


# ---------- porovnanie (bez API, testuje sa) ----------

class Report:
    def __init__(self):
        self.rows: list[tuple[str, str, bool, str, str]] = []

    def add(self, section: str, item: str, ok: bool, plan: str = "", account: str = "") -> None:
        self.rows.append((section, item, ok, plan, account))

    @property
    def ok(self) -> bool:
        return all(r[2] for r in self.rows)

    def markdown(self) -> str:
        good = sum(1 for r in self.rows if r[2])
        lines = [f"Sedí {good} z {len(self.rows)} položiek." + ("" if self.ok else " **Nesedí:**"), ""]
        bad = [r for r in self.rows if not r[2]]
        if bad:
            lines += ["| Časť | Položka | Plán | V účte |", "|---|---|---|---|"]
            lines += [f"| {s} | {i} | {p or '—'} | {a or '—'} |".replace("\n", " ") for s, i, _, p, a in bad]
            lines.append("")
        parts = Counter(s for s, _, _, _, _ in self.rows)
        lines.append("Skontrolované: " + "; ".join(f"{s} ({n})" for s, n in parts.items()))
        return "\n".join(lines)


def show(items) -> str:
    return ", ".join(" ".join(str(x) for x in it if x not in (None, "")) if isinstance(it, tuple) else str(it)
                     for it in items) or "—"


def compare_sets(rep: Report, section: str, item: str, plan_items, account_items) -> None:
    """Multimnožiny: chýba v účte / navyše v účte."""
    p, a = Counter(plan_items), Counter(account_items)
    missing, extra = list((p - a).elements()), list((a - p).elements())
    if not missing and not extra:
        rep.add(section, f"{item} ({sum(p.values())})", True)
        return
    rep.add(section, item, False, "chýba v účte: " + show(missing) if missing else "",
            "navyše v účte: " + show(extra) if extra else "")


def compare_keywords(rep: Report, section: str, item: str, plan_rows, account_rows) -> None:
    """Slová: text a zhoda vždy, ponuka len tam, kde ju plán uvádza."""
    plan = keyword_items(plan_rows)
    acc = keyword_items(account_rows)
    compare_sets(rep, section, item, [(t, m) for t, m, _ in plan], [(t, m) for t, m, _ in acc])
    acc_bid = {(t, m): b for t, m, b in acc}
    for t, m, b in plan:
        if b is not None and (t, m) in acc_bid and not money_eq(b, acc_bid[(t, m)]):
            rep.add(section, f"ponuka „{t}“ {m}", False, str(b), str(acc_bid[(t, m)]))


def ad_signature(ad: dict) -> set:
    return {t for t, _ in headline_items(ad.get("headlines"))}


# Kľúče, ktoré kontrola pozná. Neznámy kľúč v pláne je chyba, nie „nekontroluje sa“: preklep (search_parnters)
# by inak prešiel ako OK pri opačnom nastavení v účte (kontrola 2. 12. 2026). Kľúč s „_“ je poznámka.
PLAN_KEYS = {"customer_id", "login_customer_id", "campaign", "ad_groups", "assets"}
CAMPAIGN_KEYS = {"name", "status", "budget", "bidding", "cpc_ceiling", "target_cpa", "target_roas", "portfolio",
                 "networks", "geo_type", "locations", "excluded_locations", "proximity", "ai_max",
                 "asset_automation", "conversion_goals", "shared_sets", "negatives"}
NETWORK_KEYS = {"google_search", "search_partners", "display"}
AD_GROUP_KEYS = {"name", "status", "cpc_bid", "keywords", "negatives", "ads", "allow_paused"}
AD_KEYS = {"headlines", "descriptions", "final_url", "path1", "path2"}
ASSET_KEYS = {"sitelinks", "callouts", "snippets", "calls"}


def check_keys(rep: Report, section: str, where: str, given, known: set) -> None:
    """Neznáme kľúče plánu ako nezhoda, aby sa preklep nestal tichým vynechaním kontroly."""
    for key in sorted(k for k in given if k not in known and not str(k).startswith("_")):
        rep.add(section, f"neznámy kľúč plánu „{key}“ ({where})", False,
                "kľúč, ktorý kontrola pozná: " + ", ".join(sorted(known)), "nekontrolovalo by sa (preklep?)")


def ad_match(plan_ad: dict, acc_ad: dict) -> tuple:
    """Miera zhody reklamy z plánu s reklamou v účte, od najdôležitejšieho: texty nadpisov, cieľová URL, popisy,
    nadpisy vrátane pinov, cesty. Samotné nadpisy nestačia: dve reklamy s rovnakými nadpismi a inou URL by sa
    spárovali podľa poradia a správna zostava by vyšla ako rozdiel."""
    def same(key: str) -> bool:
        return key in plan_ad and norm_text(plan_ad[key] or "") == norm_text(acc_ad.get(key) or "")

    def descs(ad: dict) -> set:
        return {norm_text(d) for d in ad.get("descriptions") or []}
    return (len(ad_signature(plan_ad) & ad_signature(acc_ad)), same("final_url"), len(descs(plan_ad) & descs(acc_ad)),
            len(set(headline_items(plan_ad.get("headlines"))) & set(headline_items(acc_ad.get("headlines")))),
            same("path1") + same("path2"))


def pair_ads(plan_ads: list[dict], account_ads: list[dict]) -> tuple[list[dict | None], list[dict]]:
    """Spáruje reklamy plánu s reklamami v účte: najprv najlepšie zhody zo všetkých dvojíc, nezávisle od poradia.
    Vracia (reklama z účtu ku každej reklame plánu alebo None, reklamy v účte navyše)."""
    pairs = sorted(((ad_match(p, a), -i, -j) for i, p in enumerate(plan_ads) for j, a in enumerate(account_ads)),
                   reverse=True)
    matched: dict[int, int] = {}
    used: set[int] = set()
    for _, i, j in pairs:
        i, j = -i, -j
        if i not in matched and j not in used:
            matched[i] = j
            used.add(j)
    return ([account_ads[matched[i]] if i in matched else None for i in range(len(plan_ads))],
            [a for j, a in enumerate(account_ads) if j not in used])


def compare_ads(rep: Report, section: str, plan_ads: list[dict], account_ads: list[dict]) -> None:
    """Reklamy sa párujú podľa najväčšej zhody (`pair_ads`); potom nadpisy s pinmi, popisy, URL a cesty presne."""
    paired, free = pair_ads(plan_ads, account_ads)
    for n, (ad, best) in enumerate(zip(plan_ads, paired), 1):
        name = f"RSA {n}"
        check_keys(rep, section, name, ad, AD_KEYS)
        if best is None:
            rep.add(section, name, False, f"{len(ad.get('headlines') or [])} nadpisov", "reklama v účte chýba")
            continue
        compare_sets(rep, section, f"{name} nadpisy a piny", headline_items(ad.get("headlines")),
                     headline_items(best.get("headlines")))
        if "descriptions" in ad:
            compare_sets(rep, section, f"{name} popisy", [(norm_text(d),) for d in ad["descriptions"]],
                         [(norm_text(d),) for d in best.get("descriptions") or []])
        for key, label in (("final_url", "cieľová URL"), ("path1", "cesta 1"), ("path2", "cesta 2")):
            if key in ad:
                want, got = norm_text(ad[key] or ""), norm_text(best.get(key) or "")
                rep.add(section, f"{name} {label}", want == got, want, got)
    for extra in free:
        rep.add(section, "reklama navyše", False, "", f"{len(extra.get('headlines') or [])} nadpisov")


def check_paused(rep: Report, gsec: str, g: dict, ag: dict) -> None:
    """Pozastavené vnútro kampane, ktorá sa má zapnúť: nezhoda aj bez stavu v pláne (viď ÚČEL).

    g je skupina z plánu (prázdna, keď plán sekciu ad_groups nemá), ag skupina z účtu.
    """
    if g.get("allow_paused"):
        return
    if "status" not in g and ag.get("status") not in (None, "ENABLED"):
        rep.add(gsec, "Stav", False, "ENABLED (plán stav neuvádza)", ag.get("status"))
    if str(g.get("status", "")).upper() != "PAUSED":
        paused_kw = ag.get("_paused_keywords") or []
        if paused_kw:
            rep.add(gsec, "Pozastavené slová", False, "žiadne",
                    "; ".join(f"{t} ({m})" for t, m in paused_kw[:10])
                    + (f" a ďalších {len(paused_kw) - 10}" if len(paused_kw) > 10 else ""))
        if ag.get("_paused_ads"):
            rep.add(gsec, "Pozastavené reklamy", False, "žiadne", str(ag["_paused_ads"]))


def compare(plan: dict, state: dict | None) -> Report:
    """Plán oproti stavu z fetch_state(); oba majú rovnaký tvar."""
    rep = Report()
    pc = plan.get("campaign") or {}
    name = pc.get("name", "?")
    if not state:
        rep.add("Kampaň", name, False, "existuje", "v účte nie je (alebo je odstránená)")
        return rep
    sc = state["campaign"]
    sec = "Kampaň"
    check_keys(rep, sec, "plán", plan, PLAN_KEYS)
    check_keys(rep, sec, "campaign", pc, CAMPAIGN_KEYS)
    check_keys(rep, sec, "networks", pc.get("networks") or {}, NETWORK_KEYS)
    check_keys(rep, "Assety kampane", "assets", plan.get("assets") or {}, ASSET_KEYS)

    for key in ("status", "bidding", "geo_type", "portfolio"):
        if key in pc:
            want, got = str(pc[key] or "").upper() if key != "portfolio" else pc[key], sc.get(key)
            got = str(got or "").upper() if key != "portfolio" else got
            rep.add(sec, LABELS[key], want == got, str(want), str(got))
    for key in ("budget", "cpc_ceiling", "target_cpa", "target_roas"):
        if key in pc:
            rep.add(sec, LABELS[key], money_eq(pc[key], sc.get(key)), str(pc[key]), str(sc.get(key)))
    # Zapnuté/vypnuté nastavenia musia byť v pláne skutočné true/false. Reťazec "false" je pre bool() pravda
    # a kontrola by pri zapnutých partneroch dala falošné OK.
    if "ai_max" in pc:
        want = pc["ai_max"]
        if not isinstance(want, bool):
            rep.add(sec, LABELS["ai_max"], False, "true alebo false", f"v pláne {want!r}, nie logická hodnota")
        else:
            rep.add(sec, LABELS["ai_max"], want == bool(sc.get("ai_max")),
                    "zapnutý" if want else "vypnutý", "zapnutý" if sc.get("ai_max") else "vypnutý")
    if "networks" in pc:
        for net, want in pc["networks"].items():
            if net not in NETWORK_KEYS:                # nezhodu už nahlásil check_keys
                continue
            got = (sc.get("networks") or {}).get(net)
            if not isinstance(want, bool):
                rep.add(sec, f"Sieť {net}", False, "true alebo false", f"v pláne {want!r}, nie logická hodnota")
                continue
            rep.add(sec, f"Sieť {net}", want == bool(got), str(want), str(got))
    if "asset_automation" in pc:
        for kind, want in pc["asset_automation"].items():
            got = (sc.get("asset_automation") or {}).get(kind, "nenastavené")
            rep.add(sec, f"Automatika {kind}", str(want).upper() == str(got).upper(), str(want), str(got))
    for key in ("locations", "excluded_locations"):
        if key in pc:
            compare_sets(rep, sec, LABELS[key], [str(x) for x in pc[key]], [str(x) for x in sc.get(key) or []])
    if "proximity" in pc:
        def prox(rows):
            return [(float(r["radius"]), str(r.get("units", "KILOMETERS")).upper(),
                     round(float(r["lat"]), COORD_DECIMALS), round(float(r["lng"]), COORD_DECIMALS)) for r in rows]
        compare_sets(rep, sec, LABELS["proximity"], prox(pc["proximity"]), prox(sc.get("proximity") or []))
    if "conversion_goals" in pc:
        compare_sets(rep, sec, LABELS["conversion_goals"], [g.upper() for g in pc["conversion_goals"]],
                     [g.upper() for g in sc.get("conversion_goals") or []])
    if "shared_sets" in pc:
        compare_sets(rep, sec, LABELS["shared_sets"], pc["shared_sets"], sc.get("shared_sets") or [])
    if "negatives" in pc:
        compare_keywords(rep, sec, LABELS["negatives"], pc["negatives"], sc.get("negatives") or [])

    if "ad_groups" in plan:
        acc_groups = {g["name"]: g for g in state.get("ad_groups") or []}
        for g in plan["ad_groups"]:
            gsec = f"Skupina {g['name']}"
            check_keys(rep, gsec, "ad_groups", g, AD_GROUP_KEYS)
            ag = acc_groups.pop(g["name"], None)
            if ag is None:
                rep.add(gsec, "skupina", False, "existuje", "v účte nie je")
                continue
            if "status" in g:
                rep.add(gsec, "Stav", g["status"].upper() == ag.get("status"), g["status"], ag.get("status"))
            check_paused(rep, gsec, g, ag)
            if "cpc_bid" in g:
                rep.add(gsec, "Ponuka skupiny", money_eq(g["cpc_bid"], ag.get("cpc_bid")), str(g["cpc_bid"]),
                        str(ag.get("cpc_bid")))
            if "keywords" in g:
                compare_keywords(rep, gsec, "Slová", g["keywords"], ag.get("keywords") or [])
            if "negatives" in g:
                compare_keywords(rep, gsec, "Negatíva skupiny", g["negatives"], ag.get("negatives") or [])
            if "ads" in g:
                compare_ads(rep, gsec, g["ads"], ag.get("ads") or [])
        for extra in acc_groups:
            rep.add(f"Skupina {extra}", "skupina navyše", False, "", "v účte je, v pláne nie")
    else:
        # Plán bez sekcie ad_groups: pozastavené skupiny, slová a reklamy sa hľadajú vo všetkých skupinách kampane.
        # Výnimka sa dáva v pláne: skupina v ad_groups s allow_paused alebo so stavom PAUSED.
        for ag in state.get("ad_groups") or []:
            check_paused(rep, f"Skupina {ag.get('name', '?')}", {}, ag)

    if "assets" in plan:
        pa, sa = plan["assets"], state.get("assets") or {}
        if "sitelinks" in pa:
            def sl(rows):
                return [(norm_text(r.get("text", "")), norm_text(r.get("desc1", "")), norm_text(r.get("desc2", "")),
                         norm_text(r.get("url", ""))) for r in rows]
            compare_sets(rep, "Assety kampane", "Odkazy na podstránky", sl(pa["sitelinks"]), sl(sa.get("sitelinks") or []))
        if "callouts" in pa:
            compare_sets(rep, "Assety kampane", "Popisky", [norm_text(c) for c in pa["callouts"]],
                         [norm_text(c) for c in sa.get("callouts") or []])
        if "snippets" in pa:
            def sn(rows):
                return [(norm_text(r["header"]), tuple(norm_text(v) for v in r["values"])) for r in rows]
            compare_sets(rep, "Assety kampane", "Štruktúrované úryvky", sn(pa["snippets"]), sn(sa.get("snippets") or []))
        if "calls" in pa:
            def ca(rows):
                return [(str(r["phone"]).replace(" ", ""), str(r.get("country", "")).upper()) for r in rows]
            compare_sets(rep, "Assety kampane", "Telefonát", ca(pa["calls"]), ca(sa.get("calls") or []))
    return rep


# ---------- čítanie z účtu ----------

def micros(x) -> float | None:
    return round(x / 1e6, 4) if x else None


def fetch_state(client, customer_id: str, campaign_name: str) -> dict | None:
    """Stav kampane v tvare plánu. Kampaň sa hľadá podľa názvu (bez odstránených)."""
    ga = client.get_service("GoogleAdsService")
    cid = customer_id.replace("-", "")

    def q(query: str):
        return list(ga.search(customer_id=cid, query=query))

    esc = campaign_name.replace("\\", "\\\\").replace("'", "\\'")
    rows = q(f"""SELECT campaign.resource_name, campaign.name, campaign.status, campaign.bidding_strategy_type,
        campaign.bidding_strategy, campaign_budget.amount_micros, campaign.target_spend.cpc_bid_ceiling_micros,
        campaign.target_impression_share.cpc_bid_ceiling_micros, campaign.maximize_conversions.target_cpa_micros,
        campaign.target_cpa.target_cpa_micros, campaign.maximize_conversion_value.target_roas,
        campaign.target_roas.target_roas, campaign.network_settings.target_google_search,
        campaign.network_settings.target_search_network, campaign.network_settings.target_content_network,
        campaign.geo_target_type_setting.positive_geo_target_type, campaign.ai_max_setting.enable_ai_max,
        campaign.asset_automation_settings
        FROM campaign WHERE campaign.name = '{esc}' AND campaign.status != 'REMOVED'""")
    if not rows:
        return None
    if len(rows) > 1:
        raise SystemExit(f"Kampaní s názvom „{campaign_name}“ je {len(rows)}; názov musí byť jednoznačný.")
    r = rows[0]
    c = r.campaign
    rn = c.resource_name
    ceiling = micros(c.target_spend.cpc_bid_ceiling_micros) or micros(c.target_impression_share.cpc_bid_ceiling_micros)
    camp = {"name": c.name, "status": c.status.name, "budget": micros(r.campaign_budget.amount_micros),
            "bidding": c.bidding_strategy_type.name, "cpc_ceiling": ceiling,
            "target_cpa": micros(c.maximize_conversions.target_cpa_micros) or micros(c.target_cpa.target_cpa_micros),
            "target_roas": c.maximize_conversion_value.target_roas or c.target_roas.target_roas or None,
            "networks": {"google_search": c.network_settings.target_google_search,
                         "search_partners": c.network_settings.target_search_network,
                         "display": c.network_settings.target_content_network},
            "geo_type": c.geo_target_type_setting.positive_geo_target_type.name,
            "ai_max": bool(c.ai_max_setting.enable_ai_max),
            "asset_automation": {s.asset_automation_type.name: s.asset_automation_status.name
                                 for s in c.asset_automation_settings},
            "locations": [], "excluded_locations": [], "proximity": [], "negatives": []}
    if c.bidding_strategy:
        bs = q(f"SELECT bidding_strategy.name FROM bidding_strategy WHERE bidding_strategy.resource_name = '{c.bidding_strategy}'")
        camp["portfolio"] = bs[0].bidding_strategy.name if bs else c.bidding_strategy

    for row in q(f"""SELECT campaign_criterion.type, campaign_criterion.negative,
            campaign_criterion.location.geo_target_constant, campaign_criterion.keyword.text,
            campaign_criterion.keyword.match_type, campaign_criterion.proximity.radius,
            campaign_criterion.proximity.radius_units, campaign_criterion.proximity.geo_point.latitude_in_micro_degrees,
            campaign_criterion.proximity.geo_point.longitude_in_micro_degrees
            FROM campaign_criterion WHERE campaign.resource_name = '{rn}' AND campaign_criterion.status != 'REMOVED'"""):
        cc = row.campaign_criterion
        kind = cc.type_.name
        if kind == "LOCATION":
            geo = cc.location.geo_target_constant.rsplit("/", 1)[-1]
            camp["excluded_locations" if cc.negative else "locations"].append(geo)
        elif kind == "KEYWORD" and cc.negative:
            camp["negatives"].append([cc.keyword.text, cc.keyword.match_type.name])
        elif kind == "PROXIMITY":
            gp = cc.proximity.geo_point
            camp["proximity"].append({"radius": cc.proximity.radius, "units": cc.proximity.radius_units.name,
                                      "lat": gp.latitude_in_micro_degrees / 1e6, "lng": gp.longitude_in_micro_degrees / 1e6})

    camp["conversion_goals"] = sorted(
        f"{g.campaign_conversion_goal.category.name}/{g.campaign_conversion_goal.origin.name}"
        for g in q(f"""SELECT campaign_conversion_goal.category, campaign_conversion_goal.origin,
            campaign_conversion_goal.biddable FROM campaign_conversion_goal WHERE campaign.resource_name = '{rn}'""")
        if g.campaign_conversion_goal.biddable)
    camp["shared_sets"] = sorted(
        s.shared_set.name for s in q(f"""SELECT shared_set.name FROM campaign_shared_set
            WHERE campaign.resource_name = '{rn}' AND campaign_shared_set.status = 'ENABLED'"""))

    groups: dict[str, dict] = {}
    for row in q(f"""SELECT ad_group.name, ad_group.status, ad_group.cpc_bid_micros FROM ad_group
            WHERE campaign.resource_name = '{rn}' AND ad_group.status != 'REMOVED'"""):
        groups[row.ad_group.name] = {"name": row.ad_group.name, "status": row.ad_group.status.name,
                                     "cpc_bid": micros(row.ad_group.cpc_bid_micros), "keywords": [], "negatives": [],
                                     "ads": []}
    for row in q(f"""SELECT ad_group.name, ad_group_criterion.keyword.text, ad_group_criterion.keyword.match_type,
            ad_group_criterion.negative, ad_group_criterion.cpc_bid_micros, ad_group_criterion.status
            FROM ad_group_criterion
            WHERE campaign.resource_name = '{rn}' AND ad_group_criterion.type = 'KEYWORD'
            AND ad_group_criterion.status != 'REMOVED' AND ad_group.status != 'REMOVED'"""):
        g = groups.get(row.ad_group.name)
        if g is None:
            continue
        k = row.ad_group_criterion
        if k.negative:
            g["negatives"].append([k.keyword.text, k.keyword.match_type.name])
        else:
            g["keywords"].append([k.keyword.text, k.keyword.match_type.name, micros(k.cpc_bid_micros)])
            if k.status.name == "PAUSED":
                g.setdefault("_paused_keywords", []).append([k.keyword.text, k.keyword.match_type.name])
    for row in q(f"""SELECT ad_group.name, ad_group_ad.ad.responsive_search_ad.headlines,
            ad_group_ad.ad.responsive_search_ad.descriptions, ad_group_ad.ad.responsive_search_ad.path1,
            ad_group_ad.ad.responsive_search_ad.path2, ad_group_ad.ad.final_urls, ad_group_ad.status
            FROM ad_group_ad
            WHERE campaign.resource_name = '{rn}' AND ad_group_ad.ad.type = 'RESPONSIVE_SEARCH_AD'
            AND ad_group_ad.status != 'REMOVED' AND ad_group.status != 'REMOVED'"""):
        g = groups.get(row.ad_group.name)
        if g is None:
            continue
        ad = row.ad_group_ad.ad
        rsa = ad.responsive_search_ad
        if row.ad_group_ad.status.name == "PAUSED":
            g["_paused_ads"] = g.get("_paused_ads", 0) + 1
        pins = lambda a: a.pinned_field.name if a.pinned_field.name not in ("UNSPECIFIED", "UNKNOWN") else ""  # noqa: E731
        g["ads"].append({"headlines": [{"text": h.text, "pin": pins(h)} if pins(h) else h.text for h in rsa.headlines],
                         "descriptions": [d.text for d in rsa.descriptions],
                         "final_url": ad.final_urls[0] if ad.final_urls else "",
                         "path1": rsa.path1, "path2": rsa.path2})

    assets = {"sitelinks": [], "callouts": [], "snippets": [], "calls": []}
    for row in q(f"""SELECT campaign_asset.field_type, asset.sitelink_asset.link_text,
            asset.sitelink_asset.description1, asset.sitelink_asset.description2, asset.final_urls,
            asset.callout_asset.callout_text, asset.structured_snippet_asset.header,
            asset.structured_snippet_asset.values, asset.call_asset.phone_number, asset.call_asset.country_code
            FROM campaign_asset WHERE campaign_asset.campaign = '{rn}' AND campaign_asset.status != 'REMOVED'"""):
        a, kind = row.asset, row.campaign_asset.field_type.name
        if kind == "SITELINK":
            assets["sitelinks"].append({"text": a.sitelink_asset.link_text, "desc1": a.sitelink_asset.description1,
                                        "desc2": a.sitelink_asset.description2,
                                        "url": a.final_urls[0] if a.final_urls else ""})
        elif kind == "CALLOUT":
            assets["callouts"].append(a.callout_asset.callout_text)
        elif kind == "STRUCTURED_SNIPPET":
            assets["snippets"].append({"header": a.structured_snippet_asset.header,
                                       "values": list(a.structured_snippet_asset.values)})
        elif kind == "CALL":
            assets["calls"].append({"phone": a.call_asset.phone_number, "country": a.call_asset.country_code})

    return {"campaign": camp, "ad_groups": list(groups.values()), "assets": assets}


def build_client(login_customer_id: str):
    from google.ads.googleads.client import GoogleAdsClient
    return GoogleAdsClient.load_from_dict({
        "client_id": os.environ["GOOGLE_ADS_CLIENT_ID"],
        "client_secret": os.environ["GOOGLE_ADS_CLIENT_SECRET"],
        "refresh_token": os.environ["GOOGLE_ADS_REFRESH_TOKEN"],
        "login_customer_id": login_customer_id.replace("-", ""),
        "use_proto_plus": True,
    })


def verify(plan: dict, client=None) -> Report:
    """Prečíta kampaň z plánu a porovná. Klient z build skriptu (run.client), inak z prostredia."""
    client = client or build_client(plan.get("login_customer_id") or os.environ["GOOGLE_ADS_CUSTOMER_ID"])
    state = fetch_state(client, str(plan["customer_id"]), plan["campaign"]["name"])
    return compare(plan, state)


def verify_or_exit(plan: dict, client=None) -> Report:
    """Pre build skripty: vypíše výsledok; keď nesedí, skončí a kampaň ostane v stave, v akom je (PAUSED)."""
    rep = verify(plan, client)
    print(f"\n## Kontrola oproti plánu: {plan['campaign']['name']}\n\n{rep.markdown()}\n")
    if not rep.ok:
        sys.exit("Kampaň nesedí s plánom: nezapínam. Oprav rozdiely a spusti kontrolu znova.")
    return rep


def main() -> int:
    parser = argparse.ArgumentParser(description="Kontrola založenej kampane oproti plánu (len čítanie).")
    parser.add_argument("--plan", help="JSON s plánom")
    parser.add_argument("--dump", metavar="NÁZOV", help="vypíše stav kampane ako plán (JSON)")
    parser.add_argument("--customer-id")
    parser.add_argument("--login-customer-id")
    args = parser.parse_args()
    if args.dump:
        if not args.customer_id:
            parser.error("--dump potrebuje --customer-id")
        client = build_client(args.login_customer_id or os.environ["GOOGLE_ADS_CUSTOMER_ID"])
        state = fetch_state(client, args.customer_id, args.dump)
        if not state:
            print(f"Kampaň „{args.dump}“ v účte nie je.", file=sys.stderr)
            return 1
        state["customer_id"] = args.customer_id.replace("-", "")
        if args.login_customer_id:
            state["login_customer_id"] = args.login_customer_id
        print(json.dumps(state, ensure_ascii=False, indent=2))
        return 0
    if not args.plan:
        parser.error("zadaj --plan alebo --dump")
    with open(args.plan, encoding="utf-8") as fh:
        plan = json.load(fh)
    if args.customer_id:
        plan["customer_id"] = args.customer_id
    if args.login_customer_id:
        plan["login_customer_id"] = args.login_customer_id
    rep = verify(plan)
    print(f"# Kontrola oproti plánu: {plan['campaign']['name']}\n\n{rep.markdown()}")
    return 0 if rep.ok else 1


if __name__ == "__main__":
    sys.exit(main())
