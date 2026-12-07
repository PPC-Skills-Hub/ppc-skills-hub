#!/usr/bin/env python3
"""
A/B test titulkov a obrázkov produktov v Shoppingu a PMax (Google Ads)
======================================================================

ÚČEL
    Zmerať, či nové titulky (alebo obrázky) produktov naozaj zlepšia výkon. Produkty sa rozdelia na testovú
    a kontrolnú skupinu, testovej sa zmení titulok cez doplnkový feed v Merchant Center a po teste sa zmena
    v testovej skupine porovná so zmenou v kontrolnej. Tri kroky:

      split     rozdelí produkty do skupín a na histórii účtu ukáže, aký rozdiel test pri danej dĺžke
                vôbec zachytí (A/A test). S --save uloží návrh testu a šablónu pre doplnkový feed.
      start     zapíše do návrhu dátum, odkedy sa v reklamách zobrazujú nové titulky.
      evaluate  vyhodnotí test: výkon oboch skupín pred testom a počas neho, rozdiel s intervalom
                a kontrolu, či sa titulky zmenili len v testovej skupine.

    Skript LEN ČÍTA účet a v účte ani v Merchant Center nič nemení. Zapisuje len súbory v
    `operations/shopping-ab-test/<klient>/`. Čítanie výstupu je v `operations/playbooks/shopping-ab-test-skill.md`.

AKO SA DELÍ
    - Jednotka je produkt (pri `cluster model` model so všetkými variantmi, aby varianty jedného produktu
      neboli v oboch skupinách). Do testu idú produkty z katalógu, ktoré mali za posledných 56 dní aspoň jedno
      zobrazenie (s --include-idle aj ostatné).
    - Vrstvy: hodnota atribútu feedu (default product_type_level1; hodnoty s menej než 6 produktmi sa zlúčia)
      × cenové pásmo × pásmo objemu klikov za posledných 56 dní. Cenové pásma (najviac 3, rovnaký počet
      produktov) sa robia len v hodnote atribútu s aspoň 12 produktmi na pásmo, aby vnútri zostali pásma objemu;
      menšie kategórie sa podľa ceny nedelia. Cena = dnešná cena z katalógu (pri modeli medián variantov), len
      v najčastejšej mene účtu. Produkt bez ceny dostane medián svojej kategórie.
      Namiesto ceny môže byť ďalšou vrstvou marža (2 pásma, hranica tam, kde sa marža mení; tabuľka marží ako
      pri bucketingu: margins_file + margin_categories, po ID alebo kategóriách). Marža pridá niečo len vtedy, keď
      sa líši vnútri kategórie vrstiev (marža po hlbšej úrovni product_type alebo po produktoch); marža po tej istej
      kategórii je vyrovnaná už vrstvou atribútu. Bez tabuľky marží sa marža preskočí a test beží s cenou alebo
      bez ďalšej vrstvy; hlavná metrika (kliky) maržu nepotrebuje.
      Ktorá ďalšia vrstva (bez, cena, marža) sa použije, rozhodne A/A test (--extra-strata auto). Na jednom
      účte ďalšia vrstva zachytiteľný rozdiel zúži, na inom rozšíri (dvojice podľa objemu sú v menších vrstvách
      menej podobné), natvrdo zapnutá by teda niekde uškodila. V každej vrstve sa produkty zoradia podľa klikov a po
      dvojiciach sa náhodne rozdelia: z dvoch najväčších produktov ide jeden do testu a druhý do kontroly.
      V účtoch, kde 10 produktov nesie polovicu klikov, by inak výsledok určilo, kam padol jeden ťahúň.
    - Náhoda je odvodená z názvu testu, rozdelenie sa dá zopakovať. Iné rozdelenie: --seed.

AKO SA VYHODNOCUJE
    - Okno testu = od dátumu spustenia do včerajška (alebo --end). Porovnávacie obdobie = rovnako dlhé
      obdobie tesne pred spustením.
    - Odhad: súčet metriky v testovej skupine oproti kontrolnej, počítaný po vrstvách (vážené veľkosťou
      vrstvy). Výkon každého produktu v porovnávacom období slúži na očistenie (CUPED): produkt, ktorý mal
      predtým viac klikov, ich má spravidla aj počas testu, a tento rozdiel sa odpočíta. Sklon očistenia sa
      odhaduje z dát zvlášť pre test a kontrolu (Lin 2013; pri sklone 1 by to bol rozdiel rozdielov).
      Interval sa tým zúži bez skreslenia: na Svetloshop CZ pri 28-dňovom teste zachytiteľný rozdiel klikov
      klesne z ±123 % na ±19 %.
    - Interval: re-randomizácia. To isté delenie (rovnaké vrstvy a dvojice) sa 2 000-krát zopakuje s inou
      náhodou a odhad sa prepočíta; tak vznikne rozdelenie odhadu, keď zmena nemá žiadny účinok. Interval =
      pozorovaný odhad posunutý o krajné 2,5 % tohto rozdelenia (v logaritmickej mierke, t. j. pri
      predpoklade, že zmena násobí výkon testovej skupiny rovnakým pomerom). P-hodnota = podiel opakovaní
      s odhadom aspoň tak vzdialeným od nuly ako pozorovaný.
      Prečo nie bootstrap produktov: vo vrstvách je 9–30 produktov s pár ťahúňmi a bootstrap
      tam interval raz zúži, raz rozšíri (overené 14. 10. 2026: Svetloshop CZ, 14 dní, o 30 % užší než skutočný
      rozptyl odhadu). Re-randomizácia meria rozptyl presne pri tom dizajne, aký test má.
    - Prečo súčet a nie „typický produkt“ (priemer logaritmov s rovnakou váhou produktov): na histórii Svetloshop
      SK, CZ, HU aj notebookbazar zachytil väčšie rozdiely (overené 14. 10. 2026). Šum malých produktov je väčší než
      to, čo by sa ušetrilo na ťahúňoch.
    - Pomerové metriky (miera prekliku, konverzie na klik, ROAS) sa skladajú z odhadov svojich súčtov
      v každom opakovaní, interval preto sedí aj pre ne.
    - Hlavná metrika sú kliky (zobrazenia × miera prekliku; dát je rádovo viac než konverzií). Zobrazenia
      a miera prekliku ukážu, odkiaľ rozdiel prišiel. Konverzie na klik, hodnota na klik a ROAS sú poistka:
      nový titulok, ktorý priláka viac klikov s horším konverzným pomerom, nie je zlepšenie.
    - Verdikt má len hlavná metrika (jedno vopred zvolené porovnanie, korekcia na viacnásobné porovnanie
      netreba). Ostatné riadky sú opis.
    - Pohľad „oproti vlastnej histórii“ (testová skupina počas testu oproti pred ním) je v tabuľke surových
      čísel. Sám o sebe nič nedokazuje, lebo obsahuje sezónu; preto je vedľa neho kontrolná skupina.

A/A TEST PRI ROZDELENÍ
    `split` prejde ten istý postup na histórii, kde sa nič nemenilo: posledných N dní ako „počas testu“,
    N dní pred nimi ako porovnávacie obdobie, vrstvy a dvojice z 56 dní pred oknom (ako pri skutočnom teste),
    pre N = 14, 28, 42 a plánovanú dĺžku. Z rozptylu odhadu pri re-randomizácii vyjde zachytiteľný rozdiel:
    2,8 × smerodajná odchýlka odhadu (80 % sila testu pri 5 % hladine). Dĺžku testu treba zvoliť VOPRED podľa
    tejto tabuľky a výsledok čítať až po nej; priebežné nazeranie a zastavenie, keď to „vyjde“, vyrába
    falošné víťazstvá.

POUŽITIE
    python3 scripts/shopping_ab_test.py split --client svetloshop --test titulky-reflektory
    python3 scripts/shopping_ab_test.py split --client svetloshop --test titulky-reflektory --length 28 --save
    python3 scripts/shopping_ab_test.py start --client svetloshop --test titulky-reflektory --date 2026-10-20
    python3 scripts/shopping_ab_test.py evaluate --client svetloshop --test titulky-reflektory

    --client             klient z operations/daily-check-config.json
    --test               názov testu (malé písmená, pomlčky); určuje súbory aj náhodu rozdelenia
    split:
      --change           title | image (default title); určuje stĺpec šablóny a kontrolu zmien
      --length           plánovaná dĺžka testu v dňoch (default 28)
      --cluster          id | model (default z operations/product-bucketing-config.json, inak id)
      --model-cut-regex  pri cluster model (default z konfigurácie bucketingu)
      --strata-attribute atribút feedu na vrstvy (default product_type_level1)
      --extra-strata     auto | bez | cena | marza (default auto: A/A test pre každý variant, ktorý vytvorí aspoň
                         jedno pásmo, ponechá ten s menším priemerným zachytiteľným rozdielom klikov;
                         bez = vrstvy ako pred 12/2026)
      --margins          CSV s maržami (default margins_file z konfigurácie bucketingu)
      --scope-attribute  atribút na obmedzenie testu (default product_type_level1)
      --scope-values     povolené hodnoty oddelené čiarkou (default celý katalóg)
      --conv-action      presný názov konverznej akcie (default z konfigurácie bucketingu, inak metrics.conversions)
      --label-field      custom_label_0–4: doplní do šablóny stĺpec so skupinou (nepovinné, skontroluje obsadenosť)
      --include-idle     zaradiť aj produkty bez zobrazení za posledných 56 dní
      --seed             iné rozdelenie
      --save             uložiť návrh testu (JSON) a šablónu feedu (CSV); bez neho len náhľad
    start:
      --date             prvý deň, keď sú nové titulky v reklamách (po spracovaní doplnkového feedu)
    evaluate:
      --end              posledný deň okna testu (default včera); pri konverziách s oneskorením posuň dozadu
      --json             uložiť výsledok aj strojovo

NASTAVENIE
    Prihlasovacie údaje z premenných prostredia (viď CLAUDE.md): GOOGLE_ADS_CLIENT_ID,
    GOOGLE_ADS_CLIENT_SECRET, GOOGLE_ADS_REFRESH_TOKEN, GOOGLE_ADS_CUSTOMER_ID.

OBMEDZENIA
    - Zmena titulku mení, na aké dopyty sa produkt zobrazuje, a Smart Bidding rozdeľuje rozpočet medzi
      produkty. Ak test zoberie kontrole zobrazenia (spoločný rozpočet), rozdiel je nadhodnotený. Preto je
      vedľa rozdielu aj surový vývoj kontrolnej skupiny: keď kontrola počas testu nápadne klesá a test rastie,
      ide o presun, nie zisk.
    - Kontrola zmien vidí len titulok (shopping_product.title). Zmenu obrázka API Google Ads neukáže; pri
      teste obrázkov over doplnkový feed v Merchant Center ručne.
    - Produkt, ktorý počas testu vypadne z katalógu alebo zo skladu, ostáva vo svojej skupine (inak by sa
      skupiny prestali dať porovnať).
    - Interval predpokladá rovnaký pomerný účinok na všetky produkty testu. Keď zmena pomôže len pár
      produktom, odhad je priemer a interval je približný.
"""

from __future__ import annotations
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import csv
import hashlib
import json
import math
import os
import random
import re
import statistics
import sys
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

from budget_advisor import cell, sk_num                                     # rovnaký priečinok
from ngram_search_terms import build_client                                 # rovnaký priečinok
from product_bucketing import (ATTRIBUTES, item_margins, make_key_fn,      # rovnaký priečinok
                               pull_catalog, read_margins)
from search_structure import load_accounts                                  # rovnaký priečinok

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "operations" / "shopping-ab-test"
BUCKETING_CONFIG = ROOT / "operations" / "product-bucketing-config.json"

GROUPS = ("TEST", "KONTROLA")
METRICS = ("impressions", "clicks", "cost", "conv", "value")     # poradie v zoznamoch s metrikami
RATIOS = {"ctr": ("clicks", "impressions"), "cvr": ("conv", "clicks"), "vpc": ("value", "clicks"),
          "roas": ("value", "cost")}
LABELS = {"clicks": "Kliky", "impressions": "Zobrazenia", "ctr": "Miera prekliku", "cost": "Náklady",
          "conv": "Konverzie", "value": "Hodnota konverzií", "cvr": "Konverzie na klik", "vpc": "Hodnota na klik",
          "roas": "ROAS"}
PRIMARY = "clicks"

ROUNDS = 2000               # opakovaní re-randomizácie pri vyhodnotení
ROUNDS_AA = 500             # pri A/A teste stačí menej (len šírka rozdelenia)
AA_LENGTHS = (14, 28, 42)   # dĺžky testu v A/A tabuľke (k nim sa pridá plánovaná)
PAIR_DAYS = 56              # z koľkých dní pred testom sa určujú vrstvy a dvojice
MIN_ATTR_UNITS = 6          # hodnota atribútu s menej produktmi sa zlúči do „(ostatné)“
BANDS = 3                   # najviac toľko pásiem objemu v jednej hodnote atribútu
MDE_Z = 1.959964 + 0.841621 # zachytiteľný rozdiel = MDE_Z × smerodajná odchýlka (5 % hladina, 80 % sila)
MIN_TEST_DAYS = 14          # kratší test sa nevyhodnocuje (týždenný cyklus dvakrát)
NULL_SEED = 1_000_003       # posun náhody pre re-randomizáciu, aby sa nekryla s rozdelením testu
BAND_NAMES = {1: ["všetky"], 2: ["vyšší objem", "nižší objem"], 3: ["vysoký objem", "stredný objem", "nízky objem"]}
PRICE_BANDS = 3             # najviac toľko cenových pásiem v jednej hodnote atribútu
EXTRA_MIN_UNITS = 2 * MIN_ATTR_UNITS  # na jedno pásmo ceny či marže aspoň toľko jednotiek (vnútri ešte pásma objemu)
PRICE_NAMES = {2: ["nižšia cena", "vyššia cena"], 3: ["nízka cena", "stredná cena", "vysoká cena"]}
MARGIN_NAMES = ["nižšia marža", "vyššia marža"]
MARGIN_MIN_COVERAGE = 0.8   # pásmo marže len v kategórii, kde maržu pozná aspoň toľko jednotiek
EXTRA = ("bez", "cena", "marza")  # ďalšia vrstva medzi atribútom a objemom
EXTRA_LABELS = {"bez": "bez ďalšej vrstvy", "cena": "cena", "marza": "marža"}
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,60}$")


# ---------- čítanie dát ----------

def pull_daily(ga, customer_id: str, start: str, end: str, conv_action: str | None) -> dict:
    """Denný výkon produktov vo všetkých kampaniach: item_id (malé písmená) -> dátum -> [5 metrík]."""
    daily = defaultdict(lambda: defaultdict(lambda: [0, 0, 0.0, 0.0, 0.0]))
    query = f"""
        SELECT segments.date, segments.product_item_id, metrics.impressions, metrics.clicks,
               metrics.cost_micros, metrics.conversions, metrics.conversions_value
        FROM shopping_performance_view
        WHERE segments.date BETWEEN '{start}' AND '{end}' AND metrics.impressions > 0
    """
    for row in ga.search(customer_id=customer_id, query=query):
        x = daily[row.segments.product_item_id.lower()][row.segments.date]
        m = row.metrics
        x[0] += m.impressions
        x[1] += m.clicks
        x[2] += m.cost_micros / 1e6
        if not conv_action:
            x[3] += m.conversions
            x[4] += m.conversions_value
    if conv_action:
        # Konkrétna akcia cez all_conversions – funguje pre primárnu aj sekundárnu (ako product_bucketing.py).
        query = f"""
            SELECT segments.date, segments.product_item_id, segments.conversion_action_name,
                   metrics.all_conversions, metrics.all_conversions_value
            FROM shopping_performance_view
            WHERE segments.date BETWEEN '{start}' AND '{end}' AND metrics.all_conversions > 0
        """
        seen = Counter()
        for row in ga.search(customer_id=customer_id, query=query):
            seen[row.segments.conversion_action_name] += row.metrics.all_conversions
            if row.segments.conversion_action_name == conv_action:
                x = daily[row.segments.product_item_id.lower()][row.segments.date]
                x[3] += row.metrics.all_conversions
                x[4] += row.metrics.all_conversions_value
        if conv_action not in seen:
            print(f"⚠️  Akcia '{conv_action}' nemá v okne na produktoch žiadne konverzie. Akcie s konverziami: "
                  + ", ".join(f"{n} ({v:.0f})" for n, v in seen.most_common(8)), file=sys.stderr)
    return daily


def pull_prices(ga, customer_id: str) -> dict[str, float]:
    """Dnešná cena položiek: item_id (malé písmená) -> cena. Len položky v najčastejšej mene účtu, aby sa
    v jednom poradí nemiešali eurá s korunami (účet s feedmi pre viac trhov); ostatné ostanú bez ceny."""
    rows = []
    query = "SELECT shopping_product.item_id, shopping_product.price_micros, shopping_product.currency_code " \
            "FROM shopping_product"
    for row in ga.search(customer_id=customer_id, query=query):
        p = row.shopping_product
        if p.price_micros:
            rows.append((p.item_id.lower(), p.price_micros / 1e6, p.currency_code))
    if not rows:
        return {}
    currency = Counter(c for _, _, c in rows).most_common(1)[0][0]
    prices = defaultdict(list)
    for item, price, cur in rows:
        if cur == currency:
            prices[item].append(price)
    return {item: statistics.median(values) for item, values in prices.items()}


def load_margins(cfg: dict, catalog: dict, override: str | None) -> tuple[dict[str, float], str]:
    """Marža položiek v % z tabuľky marží (rovnaká ako pri bucketingu: margins_file + margin_categories,
    po ID alebo kategóriách). Bez tabuľky {} a dôvod. Marža účtu (`margin`) sa nepoužije: je všade rovnaká
    a vrstvu z nej nespravíš."""
    path = override or cfg.get("margins_file")
    if not path:
        return {}, "chýba (konfigurácia bucketingu nemá margins_file)"
    full = Path(path) if Path(path).is_absolute() else ROOT / path
    if not full.exists():
        return {}, f"chýba (súbor {path} na tomto počítači nie je)"
    by_cat, by_id = read_margins(str(full))
    margins = {k: m for k, m in item_margins(catalog, by_cat, by_id, cfg.get("margin_categories"), None).items()
               if m is not None}
    if not margins:
        return {}, f"chýba (tabuľka {path} je prázdna alebo sa nespárovala s katalógom)"
    return margins, f"z {path} ({len(margins)} položiek)"


def window_sums(daily: dict, items: list[str], start: str, end: str) -> list[float]:
    total = [0, 0, 0.0, 0.0, 0.0]
    for item in items:
        for day, x in daily.get(item.lower(), {}).items():
            if start <= day <= end:
                for i in range(5):
                    total[i] += x[i]
    return total


# ---------- rozdelenie ----------

def build_units(catalog: dict, key_fn, strata_attr: str, scope_attr: str, scope_values: set[str]) -> dict:
    """Jednotky testu z katalógu: kľúč -> položky (id, titulok) a najčastejšia hodnota atribútu vrstiev."""
    units = {}
    for key, p in catalog.items():
        if scope_values and (p["attrs"].get(scope_attr) or "").strip().lower() not in scope_values:
            continue
        unit = units.setdefault(key_fn(key), {"items": [], "attrs": Counter()})
        unit["items"].append({"id": p["id"], "title": p["title"]})
        unit["attrs"][(p["attrs"].get(strata_attr) or "(bez hodnoty)").strip().lower()] += 1
    for unit in units.values():
        unit["attr"] = unit.pop("attrs").most_common(1)[0][0]
    return units


def by_volume(units: dict, names: list[str]) -> list[str]:
    return sorted(names, key=lambda n: (-units[n]["hist"][1], -units[n]["hist"][0], n))


def price_split(units: dict, names: list[str], max_bands: int = PRICE_BANDS) -> list[tuple[str | None, list[str]]]:
    """Rozdelí jednotky jednej hodnoty atribútu na cenové pásma s rovnakým počtom jednotiek.
    Pásmo len pri aspoň EXTRA_MIN_UNITS jednotkách na pásmo; inak jedna skupina bez mena (vrstva ako predtým).
    Jednotka bez ceny dostane medián hodnoty atribútu, aby sa nehromadili na kraji poradia."""
    known = sorted(units[n]["price"] for n in names if units[n].get("price"))
    bands = min(max_bands, len(names) // EXTRA_MIN_UNITS) if known else 1
    if bands < 2:
        return [(None, names)]
    median = known[len(known) // 2]
    order = sorted(names, key=lambda n: (units[n].get("price") or median, n))
    size = math.ceil(len(order) / bands)
    return [(PRICE_NAMES[bands][i], order[i * size:(i + 1) * size]) for i in range(bands)]


def margin_split(units: dict, names: list[str]) -> list[tuple[str | None, list[str]]]:
    """Dve pásma marže v jednej hodnote atribútu. Marža býva po kategóriách (pár rôznych hodnôt), preto sa delí
    na hranici, kde sa marža mení, najbližšie k polovici; rovnaká marža ostane v jednom pásme. Pásmo len keď
    maržu pozná aspoň MARGIN_MIN_COVERAGE jednotiek a na každej strane je aspoň EXTRA_MIN_UNITS jednotiek.
    Keď je marža v celej hodnote atribútu rovnaká (marža po tej istej kategórii, ako sú vrstvy), pásmo
    nevznikne: maržu potom vyrovnáva už samotná vrstva atribútu."""
    known = sorted(units[n]["margin"] for n in names if units[n].get("margin"))
    if len(names) < 2 * EXTRA_MIN_UNITS or len(known) < MARGIN_MIN_COVERAGE * len(names):
        return [(None, names)]
    median = known[len(known) // 2]
    order = sorted(names, key=lambda n: (units[n].get("margin") or median, n))
    values = [units[n].get("margin") or median for n in order]
    cuts = [i for i in range(EXTRA_MIN_UNITS, len(order) - EXTRA_MIN_UNITS + 1) if values[i] != values[i - 1]]
    if not cuts:
        return [(None, names)]
    cut = min(cuts, key=lambda i: (abs(i - len(order) / 2), i))
    return [(MARGIN_NAMES[0], order[:cut]), (MARGIN_NAMES[1], order[cut:])]


def extra_split(units: dict, names: list[str], extra: str) -> list[tuple[str | None, list[str]]]:
    if extra == "cena":
        return price_split(units, names)
    if extra == "marza":
        return margin_split(units, names)
    return [(None, names)]


def has_extra_strata(units: dict, extra: str) -> bool:
    """Vznikne pri danej ďalšej vrstve aspoň jedno pásmo? (Inak nemá zmysel porovnávať varianty.)"""
    if extra == "bez":
        return True
    temp = {name: dict(u) for name, u in units.items()}
    stratify(temp, extra)
    return any(u["stratum"].count(" · ") == 2 for u in temp.values())


def aa_score(aa: dict) -> float:
    """Priemerný zachytiteľný rozdiel klikov cez dĺžky A/A testu (jedna dĺžka by vyberala podľa šumu)."""
    values = [r["clicks"] for r in aa.values() if r.get("clicks") is not None]
    return statistics.mean(values) if values else math.inf


def stratify(units: dict, extra: str = "bez") -> None:
    """Vrstva = hodnota atribútu × ďalšia vrstva (pásmo ceny `price` alebo marže `margin`, ak je dosť produktov)
    × pásmo objemu klikov (`hist`). Malé hodnoty atribútu sa zlúčia do „(ostatné)“. Dvojice v `assign` potom
    vyrovnajú objem vo vrstve."""
    by_attr = defaultdict(list)
    for name, unit in units.items():
        by_attr[unit["attr"]].append(name)
    small = [attr for attr, names in by_attr.items() if len(names) < MIN_ATTR_UNITS]
    if len(small) > 1 or (small and len(by_attr) == 1):
        for attr in small:
            by_attr["(ostatné)"].extend(by_attr.pop(attr))
    for attr, names in by_attr.items():
        for extra_name, group in extra_split(units, names, extra):
            group = by_volume(units, group)
            bands = max(1, min(BANDS, len(group) // MIN_ATTR_UNITS))
            size = math.ceil(len(group) / bands)
            prefix = f"{attr} · {extra_name}" if extra_name else attr
            for i, name in enumerate(group):
                units[name]["stratum"] = f"{prefix} · {BAND_NAMES[bands][i // size]}"


def assign(units: dict, seed: int) -> dict[str, str]:
    """V každej vrstve po dvojiciach podľa objemu: jeden z dvojice do testu, druhý do kontroly.
    Dvojice závisia len od vrstvy a `hist`, takže re-randomizácia s inou náhodou zopakuje ten istý dizajn."""
    rng = random.Random(seed)
    by_stratum = defaultdict(list)
    for name, unit in units.items():
        by_stratum[unit["stratum"]].append(name)
    groups = {}
    for stratum in sorted(by_stratum):
        names = by_volume(units, by_stratum[stratum])
        for i in range(0, len(names), 2):
            pair = names[i:i + 2]
            first = GROUPS[0] if rng.random() < 0.5 else GROUPS[1]
            groups[pair[0]] = first
            if len(pair) == 2:
                groups[pair[1]] = GROUPS[1] if first == GROUPS[0] else GROUPS[0]
    return groups


def seed_for(client: str, test: str) -> int:
    return int(hashlib.sha256(f"{client}:{test}".encode()).hexdigest()[:12], 16)


# ---------- odhad ----------

def point(rows: list[tuple], cuped: bool = True) -> dict | None:
    """Odhad súčtov oboch skupín po vrstvách. Riadok = (vrstva, skupina, pred[5], počas[5]).
    Pri `cuped` sa priemer skupiny vo vrstve očistí o to, o koľko mala skupina pred testom viac či menej než
    celá vrstva: ȳ_g − θ_g·(x̄_g − x̄_vrstvy). Sklon θ_g sa odhaduje zvlášť pre test a pre kontrolu (Lin 2013):
    spoločný sklon by účinok zmeny čiastočne pripísal histórii a pri pomernom účinku ho podhodnotil.
    Vracia {skupina: [5 súčtov]}."""
    cells = defaultdict(list)
    for row in rows:
        cells[(row[0], row[1])].append(row)
    strata = {s for s, _ in cells}
    usable = sorted(s for s in strata if all((s, g) in cells for g in GROUPS))
    if not usable:
        return None
    mean = {key: ([sum(r[2][m] for r in rs) / len(rs) for m in range(5)],
                  [sum(r[3][m] for r in rs) / len(rs) for m in range(5)]) for key, rs in cells.items()}
    size = {s: sum(len(cells[(s, g)]) for g in GROUPS) for s in usable}
    stratum_pre = {s: [sum(len(cells[(s, g)]) * mean[(s, g)][0][m] for g in GROUPS) / size[s] for m in range(5)]
                   for s in usable}
    totals = {g: [0.0] * 5 for g in GROUPS}
    for g in GROUPS:
        theta = [0.0] * 5
        if cuped:
            for m in range(5):
                sxx = sxy = 0.0
                for s in usable:
                    mx, my = mean[(s, g)][0][m], mean[(s, g)][1][m]
                    for r in cells[(s, g)]:
                        sxx += (r[2][m] - mx) ** 2
                        sxy += (r[2][m] - mx) * (r[3][m] - my)
                theta[m] = sxy / sxx if sxx > 0 else 0.0
        for s in usable:
            pre, post = mean[(s, g)]
            for m in range(5):
                totals[g][m] += size[s] * (post[m] - theta[m] * (pre[m] - stratum_pre[s][m]))
    return totals


def lifts(totals: dict | None) -> dict:
    """Relatívny rozdiel testu oproti kontrole pre súčty aj pomery. None = nedá sa spočítať."""
    out = {}
    if not totals:
        return {k: None for k in (*METRICS, *RATIOS)}
    t, c = totals[GROUPS[0]], totals[GROUPS[1]]
    for i, name in enumerate(METRICS):
        out[name] = t[i] / c[i] - 1 if c[i] > 0 and t[i] > 0 else None
    for name, (num, den) in RATIOS.items():
        a, b = out[num], out[den]
        out[name] = (1 + a) / (1 + b) - 1 if a is not None and b is not None else None
    return out


def base_rows(units: dict, daily: dict, pre: tuple[str, str], post: tuple[str, str]) -> dict:
    """Výkon jednotiek v oboch obdobiach: meno -> (vrstva, pred[5], počas[5])."""
    rows = {}
    for name, unit in units.items():
        items = [i["id"] for i in unit["items"]]
        rows[name] = (unit["stratum"], window_sums(daily, items, *pre), window_sums(daily, items, *post))
    return rows


def with_groups(base: dict, groups: dict[str, str]) -> list[tuple]:
    return [(s, groups[name], pre, post) for name, (s, pre, post) in base.items()]


def null_logs(units: dict, base: dict, rounds: int, cuped: bool = True) -> dict[str, list[float]]:
    """Rozdelenie odhadu bez účinku: log(1 + rozdiel) pre každú metriku pri `rounds` re-randomizáciách."""
    logs = defaultdict(list)
    for k in range(rounds):
        for name, value in lifts(point(with_groups(base, assign(units, NULL_SEED + k)), cuped)).items():
            if value is not None and value > -1:
                logs[name].append(math.log(1 + value))
    return logs


def estimate(units: dict, base: dict, groups: dict[str, str], rounds: int = ROUNDS) -> dict:
    """Pozorovaný rozdiel, 95 % interval a p-hodnota z re-randomizácie."""
    observed = lifts(point(with_groups(base, groups)))
    logs = null_logs(units, base, rounds)
    result = {}
    for name, value in observed.items():
        values = sorted(logs[name])
        # Interval len keď sa metrika dala spočítať takmer vo všetkých opakovaniach (inak málo dát).
        if value is None or value <= -1 or len(values) < 0.95 * rounds:
            result[name] = {"lift": value, "low": None, "high": None, "p": None}
            continue
        obs = math.log(1 + value)
        q_low, q_high = values[int(0.025 * len(values))], values[min(len(values) - 1, int(0.975 * len(values)))]
        result[name] = {"lift": value, "low": math.exp(obs - q_high) - 1, "high": math.exp(obs - q_low) - 1,
                        "p": sum(1 for v in values if abs(v) >= abs(obs)) / len(values)}
    return result


def detectable(logs: list[float]) -> float | None:
    """Zachytiteľný rozdiel z rozdelenia odhadu bez účinku (80 % sila testu pri 5 % hladine)."""
    if len(logs) < 0.95 * ROUNDS_AA:
        return None
    return math.exp(MDE_Z * statistics.stdev(logs)) - 1


def verdict(r: dict) -> str:
    if r["low"] is None:
        return "málo dát"
    if r["low"] > 0:
        return "test lepší"
    if r["high"] < 0:
        return "test horší"
    return "nedá sa odlíšiť"


def windows(start: date, length: int) -> tuple[tuple[str, str], tuple[str, str]]:
    """(pred, počas): počas = `length` dní od `start`, pred = rovnako dlhé obdobie tesne pred ním."""
    post = (start, start + timedelta(days=length - 1))
    pre = (start - timedelta(days=length), start - timedelta(days=1))
    return tuple(d.isoformat() for d in pre), tuple(d.isoformat() for d in post)


def aa_test(units: dict, daily: dict, yesterday: date, length: int, extra: str = "bez") -> dict:
    """A/A test: okno „počas“ = posledných `length` dní, vrstvy a dvojice z PAIR_DAYS dní pred ním."""
    start = yesterday - timedelta(days=length - 1)
    pair = ((start - timedelta(days=PAIR_DAYS)).isoformat(), (start - timedelta(days=1)).isoformat())
    temp = {name: {"items": u["items"], "attr": u["attr"], "price": u.get("price"), "margin": u.get("margin"),
                   "hist": window_sums(daily, [i["id"] for i in u["items"]], *pair)} for name, u in units.items()}
    stratify(temp, extra)
    base = base_rows(temp, daily, *windows(start, length))
    cuped, plain = null_logs(temp, base, ROUNDS_AA), null_logs(temp, base, ROUNDS_AA, cuped=False)
    return {"clicks": detectable(cuped["clicks"]), "ctr": detectable(cuped["ctr"]),
            "clicks_plain": detectable(plain["clicks"])}


# ---------- výpis ----------

def lift_text(x: float | None) -> str:
    if x is None:
        return "—"
    if round(x * 100, 1) == 0:
        return "0 %"
    return f"{x * 100:+.1f} %".replace(".", ",").replace("-", "−")


def median_text(values: list[float]) -> str:
    return sk_num(statistics.median(values)) if values else "—"


def plusminus(x: float | None) -> str:
    return "—" if x is None else "±" + lift_text(x).lstrip("+")


def interval_text(r: dict) -> str:
    if r["low"] is None:
        return "—"
    return f"{lift_text(r['low'])} až {lift_text(r['high'])}"


def ratio_value(x: list[float], name: str, decimals: int = 2) -> str:
    if name in RATIOS:
        num, den = (METRICS.index(k) for k in RATIOS[name])
        if not x[den]:
            return "—"
        value = x[num] / x[den]
        return f"{value * 100:.2f} %".replace(".", ",") if name in ("ctr", "cvr") else sk_num(value, decimals)
    value = x[METRICS.index(name)]
    return sk_num(value, 1 if name == "conv" else 0)


def shown_metrics(metric: str) -> list[str]:
    guards = ["cvr", "vpc", "roas"] if metric == "value" else ["cvr"]
    return [PRIMARY, "impressions", "ctr", *guards]


def raw_table(rows: list[tuple], metric: str) -> None:
    """Surové čísla oboch skupín pred testom a počas neho (pohľad „oproti vlastnej histórii“)."""
    sums = {(g, w): [0.0] * 5 for g in GROUPS for w in (2, 3)}
    for row in rows:
        for w in (2, 3):
            for m in range(5):
                sums[(row[1], w)][m] += row[w][m]
    print("| Metrika | Test pred | Test počas | Zmena testu | Kontrola pred | Kontrola počas | Zmena kontroly |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    for name in [*shown_metrics(metric), "cost", "conv"] + (["value"] if metric == "value" else []):
        cols = []
        for g in GROUPS:
            before, during = sums[(g, 2)], sums[(g, 3)]
            change = lifts({GROUPS[0]: during, GROUPS[1]: before})[name]
            cols += [ratio_value(before, name), ratio_value(during, name), lift_text(change)]
        print(f"| {LABELS[name]} | " + " | ".join(cols) + " |")


def result_table(result: dict, metric: str) -> None:
    print("| Metrika | Rozdiel test oproti kontrole | 95 % interval | p | Úloha / verdikt |")
    print("|---|---:|---|---:|---|")
    for name in shown_metrics(metric):
        r = result[name]
        role = verdict(r) if name == PRIMARY else ("rozklad klikov" if name in ("impressions", "ctr") else "poistka")
        p = "—" if r["p"] is None else ("< 0,001" if r["p"] < 0.001 else sk_num(r["p"], 3))
        print(f"| {LABELS[name]} | {lift_text(r['lift'])} | {interval_text(r)} | {p} | {role} |")


# ---------- príkazy ----------

def load_account(client: str) -> dict:
    accounts = [a for a in load_accounts() if a["client"] == client]
    if not accounts:
        raise SystemExit(f"Klient '{client}' nie je v operations/daily-check-config.json.")
    account = accounts[0]
    if BUCKETING_CONFIG.exists():
        account["bucketing"] = json.loads(BUCKETING_CONFIG.read_text(encoding="utf-8"))["clients"].get(client, {})
    else:
        account["bucketing"] = {}
    return account


def design_path(client: str, test: str) -> Path:
    return DATA_DIR / client / f"{test}.json"


def ga_service(account: dict):
    return build_client(account.get("login_customer_id") or os.environ["GOOGLE_ADS_CUSTOMER_ID"]) \
        .get_service("GoogleAdsService")


def cmd_split(args, account: dict) -> int:
    path = design_path(args.client, args.test)
    if path.exists():
        print(f"Test '{args.test}' už existuje ({path.relative_to(ROOT)}). Zvoľ iný názov; rozdelenie spusteného "
              f"testu sa nemení.")
        return 1
    cfg = account["bucketing"]
    cluster = args.cluster or cfg.get("group_by", "id")
    if cluster not in ("id", "model"):
        cluster = "id"          # zoskupenie podľa atribútu je na test priveľa hrubé
    cut_regex = args.model_cut_regex or cfg.get("model_cut_regex")
    # Rozsah sa z bucketingu nepreberá: tam patrí ku konkrétnej kampani, test sa týka feedu.
    scope_attr = args.scope_attribute or "product_type_level1"
    scope_values = {v.strip().lower() for v in (args.scope_values or "").split(",") if v.strip()}
    conv_action = args.conv_action if args.conv_action is not None else cfg.get("conv_action")
    for attr in (args.strata_attribute, scope_attr):
        if attr not in ATTRIBUTES:
            raise SystemExit(f"Atribút '{attr}' nepoznám. Povolené: {', '.join(ATTRIBUTES)}.")
    seed = args.seed if args.seed is not None else seed_for(args.client, args.test)

    ga = ga_service(account)
    customer_id = account["customer_id"]
    yesterday = date.today() - timedelta(days=1)
    lengths = sorted(set(AA_LENGTHS) | {args.length})
    history_days = max(max(lengths) + PAIR_DAYS, 2 * max(lengths))
    hist_start = yesterday - timedelta(days=history_days - 1)
    pair = ((yesterday - timedelta(days=PAIR_DAYS - 1)).isoformat(), yesterday.isoformat())
    daily = pull_daily(ga, customer_id, hist_start.isoformat(), yesterday.isoformat(), conv_action)
    catalog = pull_catalog(ga, customer_id)
    key_fn = make_key_fn(cluster, {k: p["title"] for k, p in catalog.items()}, catalog, cut_regex)
    units = build_units(catalog, key_fn, args.strata_attribute, scope_attr, scope_values)
    prices = pull_prices(ga, customer_id) if args.extra_strata in ("auto", "cena") else {}
    margins, margin_note = load_margins(cfg, catalog, args.margins) \
        if args.extra_strata in ("auto", "marza") else ({}, "nepoužitá")
    if args.extra_strata == "marza" and not margins:
        print(f"Marža {margin_note}. Vrstva podľa marže sa nedá spraviť; spusti bez --extra-strata marza "
              f"(auto vyskúša cenu) alebo doplň tabuľku marží.")
        return 1
    for unit in units.values():
        unit["hist"] = window_sums(daily, [i["id"] for i in unit["items"]], *pair)
        for field, source in (("price", prices), ("margin", margins)):
            values = [source[i["id"].lower()] for i in unit["items"] if i["id"].lower() in source]
            unit[field] = round(statistics.median(values), 2) if values else None
    idle = [n for n, u in units.items() if not u["hist"][0]]
    if not args.include_idle:
        for name in idle:
            units.pop(name)
    if len(units) < 4:
        print(f"V rozsahu testu sú len {len(units)} produkty so zobrazeniami. Test nemá zmysel.")
        return 1

    # Ďalšia vrstva: pevná, alebo (auto) variant s najmenším zachytiteľným rozdielom klikov v A/A teste.
    # Varianty, pri ktorých nevznikne ani jedno pásmo (malé kategórie, chýbajúca marža), sa nepočítajú.
    if args.extra_strata == "auto":
        candidates = [e for e in EXTRA if has_extra_strata(units, e)]
    else:
        candidates = [args.extra_strata]
    aa_by = {e: {length: aa_test(units, daily, yesterday, length, e) for length in lengths} for e in candidates}
    extra = min(candidates, key=lambda e: (aa_score(aa_by[e]), EXTRA.index(e)))
    aa = aa_by[extra]
    stratify(units, extra)
    groups = assign(units, seed)
    for name, group in groups.items():
        units[name]["group"] = group

    # --- výpis ---
    items = sum(len(u["items"]) for u in units.values())
    print(f"# {account['name']} — návrh A/B testu „{args.test}“ ({'titulky' if args.change == 'title' else 'obrázky'})\n")
    print(f"Beh {date.today().isoformat()} · vrstvy a dvojice z {pair[0]} až {pair[1]} ({PAIR_DAYS} dní) · jednotka: "
          f"{'model so variantmi' if cluster == 'model' else 'produkt (ID)'} · rozsah: "
          f"{', '.join(sorted(scope_values)) + f' ({scope_attr})' if scope_values else 'celý katalóg'} · "
          f"konverzie: {conv_action or 'metrics.conversions'} · ďalšia vrstva: {EXTRA_LABELS[extra]}"
          f"{' (auto podľa A/A testu)' if args.extra_strata == 'auto' else ''} · marža: {margin_note}")
    print(f"Jednotiek v teste: {len(units)} ({items} položiek feedu). Bez zobrazení za {PAIR_DAYS} dní "
          f"{'zaradených' if args.include_idle else 'vynechaných'}: {len(idle)}.\n")

    print("## Vrstvy a rozdelenie\n")
    fields = [f for f, source in (("price", prices), ("margin", margins)) if source]
    names = {"price": "ceny", "margin": "marže"}
    print("| Vrstva | Test | Kontrola | Kliky test | Kliky kontrola |"
          + "".join(f" Medián {names[f]} test | Medián {names[f]} kontrola |" for f in fields))
    print("|---|---:|---:|---:|---:|" + "---:|---:|" * len(fields))
    strata = defaultdict(lambda: {g: [0, 0, {f: [] for f in fields}] for g in GROUPS})
    for unit in units.values():
        counts = strata[unit["stratum"]][unit["group"]]
        counts[0] += 1
        counts[1] += unit["hist"][1]
        for f in fields:
            if unit.get(f):
                counts[2][f].append(unit[f])

    def medians(cells: dict) -> str:
        return "".join(f" {median_text(cells['TEST'][f])} | {median_text(cells['KONTROLA'][f])} |" for f in fields)
    for stratum in sorted(strata):
        s = strata[stratum]
        print(f"| {cell(stratum)} | {s['TEST'][0]} | {s['KONTROLA'][0]} | {sk_num(s['TEST'][1])} "
              f"| {sk_num(s['KONTROLA'][1])} |" + medians({g: s[g][2] for g in GROUPS}))
    every = {g: {f: [v for s in strata.values() for v in s[g][2][f]] for f in fields} for g in GROUPS}
    print(f"| **Spolu** | {sum(s['TEST'][0] for s in strata.values())} "
          f"| {sum(s['KONTROLA'][0] for s in strata.values())} | {sk_num(sum(s['TEST'][1] for s in strata.values()))} "
          f"| {sk_num(sum(s['KONTROLA'][1] for s in strata.values()))} |" + medians(every))
    if args.extra_strata in ("auto", "cena") and not prices:
        print("\n⚠️ Katalóg nevrátil ceny; vrstva podľa ceny sa nedá spraviť.")

    print("\n## A/A test na histórii: aký rozdiel test zachytí\n")
    print("Ten istý postup na histórii, kde sa nič nemenilo. Zachytiteľný rozdiel = rozdiel, ktorý test danej "
          "dĺžky odhalí s 80 % pravdepodobnosťou; menší účinok vyjde ako „nedá sa odlíšiť“.\n")
    print("| Dĺžka testu | Zachytiteľný rozdiel klikov | Zachytiteľný rozdiel miery prekliku "
          "| Bez očistenia históriou (kliky) |")
    print("|---:|---:|---:|---:|")
    for length in lengths:
        mark = " ← plán" if length == args.length else ""
        print(f"| {length} dní{mark} | {plusminus(aa[length]['clicks'])} | {plusminus(aa[length]['ctr'])} "
              f"| {plusminus(aa[length]['clicks_plain'])} |")
    if args.extra_strata == "auto":
        print("\nĎalšia vrstva podľa A/A testu (zachytiteľný rozdiel klikov, priemer dĺžok / pri pláne; vyhráva "
              "menší):\n")
        for e in EXTRA:
            if e in aa_by:
                mark = " ← použitá" if e == extra else ""
                print(f"- {EXTRA_LABELS[e]}: {plusminus(aa_score(aa_by[e]))} / "
                      f"{plusminus(aa_by[e][args.length]['clicks'])}{mark}")
            elif e == "marza" and not margins:
                print(f"- marža: nepočítaná, marža {margin_note}")
            else:
                print(f"- {EXTRA_LABELS[e]}: nepočítaná, žiadna kategória sa podľa nej nedá rozdeliť (treba aspoň "
                      f"{2 * EXTRA_MIN_UNITS} produktov v kategórii"
                      + (", pri marži aspoň dve rôzne marže a 80 % produktov s maržou)" if e == "marza" else ")"))

    # --- obsadenosť labelu ---
    if args.label_field:
        index = int(args.label_field[-1])
        label_values = Counter(catalog[i["id"].lower()]["labels"][index] for u in units.values() for i in u["items"])
        label_values.pop("", None)
        if label_values:
            print(f"\n⚠️ {args.label_field} je obsadený pri {sum(label_values.values())} položkách "
                  f"({', '.join(f'{v} ({n})' for v, n in label_values.most_common(5))}). Doplnkový feed by ho "
                  f"prepísal; zvoľ iný label alebo test bez labelu (vyhodnotenie label nepotrebuje).")

    if not args.save:
        print("\nNáhľad. Návrh testu a šablónu feedu uloží `--save`.")
        return 0

    # --- uloženie ---
    path.parent.mkdir(parents=True, exist_ok=True)
    design = {
        "client": args.client, "name": account["name"], "customer_id": customer_id,
        "login_customer_id": account.get("login_customer_id"), "metric": account.get("metric", "value"),
        "test": args.test, "change": args.change, "created": date.today().isoformat(), "seed": seed,
        "length": args.length, "start": None, "pair_window": list(pair),
        "cluster": cluster, "model_cut_regex": cut_regex if cluster == "model" else None,
        "strata_attribute": args.strata_attribute, "extra_strata": extra, "scope": {"attribute": scope_attr, "values": sorted(scope_values)},
        "conv_action": conv_action, "label_field": args.label_field,
        "aa": {str(k): v for k, v in aa.items()},
        "units": {name: {"group": u["group"], "stratum": u["stratum"], "attr": u["attr"], "price": u["price"],
                         "margin": u["margin"], "hist": u["hist"], "items": u["items"]} for name, u in sorted(units.items())},
    }
    path.write_text(json.dumps(design, ensure_ascii=False, indent=1), encoding="utf-8")
    template = path.with_name(f"{args.test}_skupiny.csv")
    new_col = "novy_title" if args.change == "title" else "novy_image_link"
    with template.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        header = ["id", "skupina", "vrstva", f"kliky_{PAIR_DAYS}d", "title_aktualny", new_col]
        writer.writerow(header + ([args.label_field] if args.label_field else []))
        for name, u in sorted(units.items(), key=lambda kv: (kv[1]["group"] != "TEST", -kv[1]["hist"][1], kv[0])):
            for item in u["items"]:
                label = [f"ABT_{args.test}_{u['group']}"] if args.label_field else []
                writer.writerow([item["id"], u["group"], u["stratum"], int(u["hist"][1]), item["title"], ""] + label)
    print(f"\nUložené: `{path.relative_to(ROOT)}` (návrh testu) a `{template.relative_to(ROOT)}` (šablóna: "
          f"`{new_col}` vyplniť len pri skupine TEST).")
    print(f"Po spustení doplnkového feedu: `python3 scripts/shopping_ab_test.py start --client {args.client} "
          f"--test {args.test} --date YYYY-MM-DD`.")
    return 0


def cmd_start(args, account: dict) -> int:
    path = design_path(args.client, args.test)
    if not path.exists():
        print(f"Test '{args.test}' neexistuje. Najprv `split --save`.")
        return 1
    design = json.loads(path.read_text(encoding="utf-8"))
    start = date.fromisoformat(args.date)
    if start.isoformat() < design["created"]:
        print(f"Dátum spustenia {start} je pred založením testu ({design['created']}).")
        return 1
    previous = design.get("start")
    design["start"] = start.isoformat()
    path.write_text(json.dumps(design, ensure_ascii=False, indent=1), encoding="utf-8")
    end = start + timedelta(days=design["length"] - 1)
    print(f"Test „{args.test}“: spustenie {start}" + (f" (predtým {previous})" if previous else "")
          + f". Plánovaný koniec {end} ({design['length']} dní); vyhodnotiť najskôr {end + timedelta(days=1)}.")
    return 0


def cmd_evaluate(args, account: dict) -> int:
    path = design_path(args.client, args.test)
    if not path.exists():
        print(f"Test '{args.test}' neexistuje.")
        return 1
    design = json.loads(path.read_text(encoding="utf-8"))
    if not design.get("start"):
        print("Test nemá dátum spustenia. Zapíš ho cez `start --date`.")
        return 1
    start = date.fromisoformat(design["start"])
    end = date.fromisoformat(args.end) if args.end else date.today() - timedelta(days=1)
    length = (end - start).days + 1
    if length < 1:
        print(f"Test ešte nebeží (spustenie {start}).")
        return 1
    pre, post = windows(start, length)
    ga = ga_service({**account, "login_customer_id": design.get("login_customer_id")})
    daily = pull_daily(ga, design["customer_id"], pre[0], post[1], design.get("conv_action"))
    units = design["units"]
    groups = {name: u["group"] for name, u in units.items()}
    base = base_rows(units, daily, pre, post)
    result = estimate(units, base, groups)

    # Kontrola zmien titulkov: v teste sa majú zmeniť, v kontrole nie.
    changed = None
    if design["change"] == "title":
        catalog = pull_catalog(ga, design["customer_id"])
        changed = {g: {"changed": 0, "same": 0, "missing": 0} for g in GROUPS}
        for unit in units.values():
            for item in unit["items"]:
                now = catalog.get(item["id"].lower())
                key = "missing" if not now else ("changed" if now["title"] != item["title"] else "same")
                changed[unit["group"]][key] += 1

    metric = design.get("metric", "value")
    print(f"# {design['name']} — vyhodnotenie A/B testu „{design['test']}“ "
          f"({'titulky' if design['change'] == 'title' else 'obrázky'})\n")
    print(f"Beh {date.today().isoformat()} · test {post[0]} až {post[1]} ({length} dní) · porovnávacie obdobie "
          f"{pre[0]} až {pre[1]} · jednotiek {len(units)} "
          f"(test {sum(1 for g in groups.values() if g == 'TEST')}, "
          f"kontrola {sum(1 for g in groups.values() if g == 'KONTROLA')}) · konverzie: "
          f"{design.get('conv_action') or 'metrics.conversions'}")
    if length < MIN_TEST_DAYS:
        print(f"\n⛔ Test beží {length} dní, menej než {MIN_TEST_DAYS}. Čísla nižšie sú len kontrola chodu, "
              f"nie výsledok.")
    elif length < design["length"]:
        print(f"\n⚠️ Pred plánovaným koncom ({length} z {design['length']} dní). Priebežný pohľad, nerozhodovať: "
              f"zastavenie testu, keď to „vyjde“, vyrába falošné víťazstvá.")
    plan = design.get("aa", {}).get(str(design["length"]), {})
    if plan.get("clicks") is not None:
        print(f"Pri návrhu mal test zachytiť rozdiel klikov asi {plusminus(plan['clicks'])} "
              f"(A/A test na {design['length']} dňoch).")

    if changed:
        print("\n## Kontrola zmeny titulkov\n")
        print("| Skupina | Titulok zmenený | Bez zmeny | Už nie je v katalógu |")
        print("|---|---:|---:|---:|")
        for g in GROUPS:
            print(f"| {g.capitalize()} | {changed[g]['changed']} | {changed[g]['same']} | {changed[g]['missing']} |")
        test_total = changed["TEST"]["changed"] + changed["TEST"]["same"]
        if test_total and changed["TEST"]["changed"] / test_total < 0.8:
            print(f"\n⚠️ Zmenu má len {changed['TEST']['changed']} z {test_total} položiek testu. Over doplnkový "
                  f"feed v Merchant Center; výsledok je zriedený.")
        if changed["KONTROLA"]["changed"]:
            print(f"\n⚠️ V kontrole sa zmenil titulok pri {changed['KONTROLA']['changed']} položkách (Mergado, "
                  f"úprava na webe?). Kontrola je znečistená, rozdiel je podhodnotený.")

    print("\n## Výsledok\n")
    result_table(result, metric)
    print("\nRozdiel je po očistení o výkon každého produktu v porovnávacom období a po vrstvách; interval a p "
          "sú z re-randomizácie. Verdikt má len hlavná metrika (kliky); zobrazenia a miera prekliku ukazujú, "
          "odkiaľ rozdiel prišiel, poistky, či nové titulky neprivádzajú horších návštevníkov.")

    print("\n## Surové čísla: pred testom a počas neho\n")
    raw_table(with_groups(base, groups), metric)
    print("\nZmena testu sama o sebe obsahuje sezónu; preto je vedľa nej kontrola. Keď kontrola počas testu "
          "nápadne klesá a test rastie, ide skôr o presun zobrazení medzi produktmi než o zisk.")

    if args.json:
        Path(args.json).write_text(json.dumps({"design": {k: v for k, v in design.items() if k != "units"},
                                               "window": {"pre": pre, "post": post}, "result": result,
                                               "titles": changed}, ensure_ascii=False, indent=2), encoding="utf-8")
    # Vyhodnotenie po celom plánovanom okne uzavrie termín v scripts/terminy.py (priebežný pohľad nie).
    if length >= design["length"] and not design.get("evaluated"):
        design["evaluated"] = date.today().isoformat()
        path.write_text(json.dumps(design, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="A/B test titulkov a obrázkov produktov (Google Ads)")
    parser.add_argument("mode", choices=["split", "start", "evaluate"])
    parser.add_argument("--client", required=True)
    parser.add_argument("--test", required=True)
    parser.add_argument("--change", choices=["title", "image"], default="title")
    parser.add_argument("--length", type=int, default=28)
    parser.add_argument("--cluster", choices=["id", "model"])
    parser.add_argument("--model-cut-regex")
    parser.add_argument("--strata-attribute", default="product_type_level1")
    parser.add_argument("--extra-strata", choices=["auto", *EXTRA], default="auto")
    parser.add_argument("--margins")
    parser.add_argument("--scope-attribute")
    parser.add_argument("--scope-values")
    parser.add_argument("--conv-action")
    parser.add_argument("--label-field", choices=[f"custom_label_{i}" for i in range(5)])
    parser.add_argument("--include-idle", action="store_true")
    parser.add_argument("--seed", type=int)
    parser.add_argument("--save", action="store_true")
    parser.add_argument("--date")
    parser.add_argument("--end")
    parser.add_argument("--json")
    args = parser.parse_args()

    if not SLUG_RE.match(args.test):
        print("Názov testu: malé písmená bez diakritiky, číslice a pomlčky (napr. titulky-reflektory).")
        return 1
    if args.length < MIN_TEST_DAYS:
        print(f"Test kratší než {MIN_TEST_DAYS} dní sa nevyhodnocuje.")
        return 1
    if args.mode == "start" and not args.date:
        print("Zadaj --date (prvý deň, keď sú nové titulky v reklamách).")
        return 1
    account = load_account(args.client)
    return {"split": cmd_split, "start": cmd_start, "evaluate": cmd_evaluate}[args.mode](args, account)


if __name__ == "__main__":
    sys.exit(main())
