#!/usr/bin/env python3
"""
Fronta čakajúcich zmien: návrh → náhľad v účte → schválenie → nahratie (Google Ads)
===================================================================================

ÚČEL
    Pravidlo „Claude navrhuje, človek schvaľuje“ ako zoznam. Navrhnutá zmena bežnej operatívy sa nezapíše do
    účtu, ale do fronty klienta (`operations/cakajuce-zmeny/<klient>.json`). Človek si zmeny pozrie (príkazom
    `list` alebo v rozhraní nad týmto skriptom), nechá si v účte spraviť náhľad a nahrá len tie, ktoré schváli. Zápis ide
    cez `scripts/ads_write.py` so všetkými jeho poistkami a logom v `operations/api-zapisy/<klient>.csv`.

    Druhy zmien (bežná operatíva; všetko ostatné ostáva na samostatný zápisový skript po schválení):
      rozpocet   denný rozpočet kampane (poistka ads_write: najviac ±20 % naraz)
      ciel       cieľ tROAS alebo tCPA kampane, ktorá cieľ už má (najviac ±20 %); názov kampane so stratégiou
                 v tvare `…_troas450_…` sa premenuje v tej istej zmene
      stav       pozastavenie alebo zapnutie kampane, skupiny, kľúčového slova alebo reklamy
      negativum  vylučujúce slovo na kampani, skupine alebo v zdieľanom zozname

    Do fronty NEPATRÍ: zmena stratégie ponúk, štart alebo zrušenie cieľa, portfóliová stratégia, konverzné akcie
    a ciele, nová kampaň, texty reklám, assety, odstraňovanie. Poistky ads_write by ich zastavili; `add` ich
    odmietne už pri návrhu.

    Postup nahratia má dva kroky a druhý bez prvého nejde:
      1. `preview` prečíta dnešné hodnoty v účte, pustí zmeny cez poistky a cez Google s validate_only (nič sa
         nezapíše) a vydá kľúč náhľadu, ktorý platí PREVIEW_MINUTES minút pre presne tieto zmeny;
      2. `upload --apply --token <kľúč>` znova prečíta účet a zapíše len vtedy, keď sa hodnoty od náhľadu
         nezmenili. Zmeny idú v jednej požiadavke: buď prejdú všetky, alebo žiadna.

POUŽITIE
    # návrh (číta účet, aby zmenu pomenoval a uložil dnešnú hodnotu; do účtu nezapisuje)
    python3 scripts/pending_changes.py add rozpocet  --client <klient> --campaign-id 123 --amount 12.5 --why "…"
    python3 scripts/pending_changes.py add ciel      --client <klient> --campaign-id 123 --troas 480 --why "…"
    python3 scripts/pending_changes.py add stav      --client <klient> --level keyword --id 456~789 --status PAUSED --why "…"
    python3 scripts/pending_changes.py add negativum --client <klient> --campaign-id 123 --match phrase \\
        --text "zadarmo" --text "bazár" --why "…"
        # --ad-group-id alebo --shared-set-id namiesto --campaign-id; --source "clients/<klient>/reports/…"
    python3 scripts/pending_changes.py list    --client <klient> [--all]
    python3 scripts/pending_changes.py preview --client <klient> [--ids a,b]        # náhľad v účte, nič nezapíše
    python3 scripts/pending_changes.py upload  --client <klient> --ids a,b --token <kľúč> --apply
    python3 scripts/pending_changes.py reject  --client <klient> --id a --reason "…"

    --json   strojový výstup
    --author kto zmenu navrhol (claude-code, chat, meno); predvolene claude-code

    Zapnutie reklamy, skupiny, kampane alebo slova s vlastnou adresou: `add` aj `preview` otvoria cieľové
    stránky toho, čo začne bežať (najviac ENABLE_URL_LIMIT adries), a prečítajú texty reklám. Nefunkčná alebo
    presmerovaná stránka a text s minulým rokom či sezónou mimo obdobia sú UPOZORNENIE (poznámka pri zmene,
    začiatok výpisu náhľadu), nie zastavenie: rozhoduje človek, ktorý zmenu schvaľuje.

    Pravidlá z briefu: `add` pripíše do poznámky pravidlá z `clients/<klient>/brief.md`, ktorých sa zmena týka
    (scripts/brief_rules.py), náhľad ich vypíše všetky. Aj toto je len upozornenie.

    Strom produktov: pri zapnutí kampane PMax s feedom a pri Standard Shoppingu upozorní na skupinu bez stromu
    a na strom, ktorý všetko vylučuje (scripts/product_tree.py).

    Očakávanie a verdikt (od 2026-12-25): návrh rozpočtu a cieľa musí povedať, čo od zmeny čakáme, merateľne
    (`--expect "náklady +15 %, ROAS ostane nad 400 %"`); pri stave a vylučujúcich slovách je to voliteľné. Po nahratí
    sa zmena zapíše do `operations/rozhodnutia/<klient>.csv` (verzované: zmena, dôvod, očakávanie, dátum kontroly)
    a termín kontroly očakávanie zopakuje. Po vyhodnotení (`change_impact.py` alebo iný príkaz z termínu) zapíš
    verdikt k tej istej zmene:
        python3 scripts/pending_changes.py verdict --client <klient> --id a --result potvrdene|nepotvrdene|pasmo|nevyhodnotene \
            --note "náklady +12 %, ROAS 410 → 405 %, v pásme kolísania" [--next ponechat|vratit|upravit]
        python3 scripts/pending_changes.py decisions [--client <klient>] [--open]    # čo čaká na verdikt a ako dopadli
    „pasmo“ = výsledok sa nedá odlíšiť od bežného kolísania (pri našich objemoch častý a plnohodnotný výsledok),
    „nevyhodnotene“ = vyhodnotiť sa nedalo (ďalší zásah, zmena merania, málo dát); dôvod do --note.

    Termín kontroly: po nahratí skript zapíše do `operations/terminy.csv`, kedy zmenu vyhodnotiť a čím (--no-term
    ho vypne). Lehoty sú z playbookov: rozpočet, pozastavenie a vylučujúce slová 14 dní (7 pri 100+ konverziách
    kampane za 30 dní), cieľ kým kampaň nazbiera 50 konverzií (najmenej 14 / 7, najviac 30 dní), zapnutá kampaň
    2 dni (či beží). Víkend sa posúva na pondelok. Ďalšia zmena tej istej kampane termín posunie.

OBMEDZENIA
    - Fronta je pracovný stav na tomto počítači a neverzionuje sa; nahraté zmeny sú v `operations/api-zapisy/`.
    - Návrh nepozná výkon: či zmena dáva zmysel, rozhodujú playbooky (90-dňová poistka pri vylučujúcich slovách,
      prahy a kroky pri rozpočte a cieli). `add` stráži len to, čo sa nedá nahrať.
    - Zdieľaný rozpočet mení všetky kampane, ktoré ho používajú; návrh to uvedie.
    - Po premenovaní kampane spusti `utm_setup.py --sync-only` (náhľad, potom `--apply`), ako pri každom premenovaní.

    - Kontrola pri zapnutí otvára stránky bez prehliadača a bez sledovacích parametrov; web chránený proti
      robotom (HTTP 403, 429) nezhodnotí a povie to. Pri kampani číta len reklamy a skupiny, ktoré sú v nej zapnuté.

    - Verdikt nepočíta skript: je to záver človeka alebo Clauda nad výstupom vyhodnotenia, s číslami v poznámke.
      Prehľad `decisions` počíta verdikty po druhoch zmien; pri pár zmenách je to zoznam pozorovaní, nie dôkaz,
      čo funguje. Zmeny mimo fronty (stratégia, texty, strom, zápisy cez ads_ops.py) v rozhodnutiach nie sú.
"""
from __future__ import annotations

import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import contextlib
import csv
import hashlib
import io
import json
import os
import re
import sys
import time
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QUEUE_DIR = ROOT / "operations" / "cakajuce-zmeny"
CONFIG_PATH = ROOT / "operations" / "daily-check-config.json"
PREVIEW_MINUTES = 15
ENABLE_URL_LIMIT = 10               # koľko cieľových adries najviac otvoriť pri kontrole zapnutia
LOCK_WAIT_S = 20                    # ako dlho čakať, kým frontu uvoľní iný beh (nahratie ju drží celé)
REVIEW_DAYS, REVIEW_DAYS_FAST, FAST_CONV = 14, 7, 100   # playbook bidding: čakanie po zmene; 7 dní pri 100+ konverziách
TARGET_CONV, TARGET_MAX_DAYS = 50, 30                   # … po zmene cieľa až 50 konverzií, najviac 30 dní
RUNNING_DAYS = 2                    # playbook rozbeh, brána B1: zapnutá kampaň, či sa zobrazuje
KEEP_DONE = 200                     # koľko vybavených zmien ostáva vo fronte ako história
OPEN, UPLOADED, REJECTED = "čaká", "nahraté", "zamietnuté"
DECISIONS_DIR = ROOT / "operations" / "rozhodnutia"
DECISION_COLS = ["id", "nahrate", "druh", "zmena", "dovod", "ocakavanie", "kontrola", "verdikt", "vyhodnotene",
                 "poznamka", "dalej"]
EXPECT_REQUIRED = ("rozpocet", "ciel")      # páky s merateľnou odozvou: očakávanie je súčasť návrhu
EXPECT_MAX = 300
VERDICTS = {"potvrdene": "potvrdené", "nepotvrdene": "nepotvrdené", "pasmo": "v pásme", "nevyhodnotene": "nevyhodnotené"}
NEXT_STEPS = {"ponechat": "ponechať", "vratit": "vrátiť", "upravit": "upraviť"}
KINDS = ("rozpocet", "ciel", "stav", "negativum")
# Čo smie ísť cez frontu: zdroj → polia. Všetko ostatné `add` nevyrobí a `validate_item` odmietne.
ALLOWED_UPDATE = {
    "campaign_budget": {"amount_micros"},
    "campaign": {"status", "name", "target_roas.target_roas", "maximize_conversion_value.target_roas",
                 "target_cpa.target_cpa_micros", "maximize_conversions.target_cpa_micros"},
    "ad_group": {"status"},
    "ad_group_criterion": {"status"},
    "ad_group_ad": {"status"},
}
ALLOWED_CREATE = {"campaign_criterion", "ad_group_criterion", "shared_criterion"}
STATUSES = ("PAUSED", "ENABLED")
MATCHES = {"exact": "EXACT", "phrase": "PHRASE", "broad": "BROAD", "presna": "EXACT", "frazova": "PHRASE", "volna": "BROAD"}
MATCH_SK = {"EXACT": "presná", "PHRASE": "frázová", "BROAD": "voľná"}
TARGET_PATHS = {  # typ stratégie kampane → (cesta cieľa tROAS, cesta cieľa tCPA)
    "TARGET_ROAS": ("target_roas.target_roas", None),
    "MAXIMIZE_CONVERSION_VALUE": ("maximize_conversion_value.target_roas", None),
    "TARGET_CPA": (None, "target_cpa.target_cpa_micros"),
    "MAXIMIZE_CONVERSIONS": (None, "maximize_conversions.target_cpa_micros"),
}
LEVELS = {"campaign": ("campaign", "campaigns", "kampaň"), "ad_group": ("ad_group", "adGroups", "skupina"),
          "keyword": ("ad_group_criterion", "adGroupCriteria", "kľúčové slovo"),
          "ad": ("ad_group_ad", "adGroupAds", "reklama")}


class Invalid(Exception):
    """Návrh alebo krok, ktorý sa nedá urobiť; text ide používateľovi."""


# ---------- čisté pomocníky (testované v tests/test_pending_changes.py) ----------

def sk_num(x: float, decimals: int = 2) -> str:
    return f"{x:,.{decimals}f}".replace(",", " ").replace(".", ",")


def pct_text(new: float, old: float) -> str:
    """Zmena v percentách so znamienkom; pod jedno percento s desatinou, aby +0,4 % nevyzeralo ako nič."""
    change = (new - old) / old * 100
    shown = f"{change:+.1f}" if abs(change) < 1 else f"{change:+.0f}"
    return shown.replace("-", "−").replace(".", ",") + " %"


def step_problem(new: float, old: float, limit_pct: float, what: str) -> str:
    """Krok nad poistku ads_write sa do fronty nedostane: nahrať by sa aj tak nedal („“ = v poriadku)."""
    change = abs(new - old) / old * 100
    if change > limit_pct + 1e-6:
        return (f"{what} sa mení o {change:.0f} %, poistka dovolí najviac {limit_pct:.0f} % naraz. Rozdeľ zmenu na "
                f"kroky, alebo ju po schválení sprav v Claude Code.")
    return ""


def same_target(a: dict, b: dict) -> bool:
    """Dve úpravy toho istého poľa tej istej položky: druhá by v jednej dávke prepísala prvú."""
    return (a.get("kind") == b.get("kind") == "update" and a.get("resource_name") == b.get("resource_name")
            and bool(set(a.get("fields") or {}) & set(b.get("fields") or {})))


def renamed_for_target(name: str, kind: str, target: float) -> str | None:
    """Nový názov kampane, keď má stratégiu s číslom v názve (`shop_conv_troas450_sk_x`); inak None.
    `kind` je "roas" (target ako podiel, 4,8 = 480 %) alebo "cpa" (v mene účtu)."""
    token = f"troas{round(target * 100)}" if kind == "roas" else f"tcpa{round(target)}"
    prefix = "troas" if kind == "roas" else "tcpa"
    parts = name.split("_")
    hits = [i for i, p in enumerate(parts) if re.fullmatch(prefix + r"\d+", p)]
    if len(hits) != 1 or parts[hits[0]] == token:
        return None
    parts[hits[0]] = token
    return "_".join(parts)


def validate_item(item: dict) -> None:
    """Zmena vo fronte smie niesť len povolený zdroj a polia; súbor fronty sa dá upraviť aj ručne."""
    op = item.get("operacia") or {}
    kind, res, fields = op.get("kind"), op.get("resource"), op.get("fields") or {}
    if item.get("druh") not in KINDS or not isinstance(fields, dict) or not fields:
        raise Invalid(f"Zmena {item.get('id', '?')}: neznámy druh alebo prázdna operácia.")
    if kind == "update":
        if res not in ALLOWED_UPDATE or not set(fields) <= ALLOWED_UPDATE[res] or not op.get("resource_name"):
            raise Invalid(f"Zmena {item.get('id', '?')}: úprava {res} {sorted(fields)} cez frontu nejde.")
        if "status" in fields and fields["status"] not in STATUSES:
            raise Invalid(f"Zmena {item.get('id', '?')}: stav len PAUSED alebo ENABLED (odstránenie cez frontu nejde).")
    elif kind == "create":
        if res not in ALLOWED_CREATE or fields.get("negative") is False or not fields.get("keyword.text"):
            raise Invalid(f"Zmena {item.get('id', '?')}: vytvoriť sa dá len vylučujúce slovo.")
        if res != "shared_criterion" and fields.get("negative") is not True:
            raise Invalid(f"Zmena {item.get('id', '?')}: slovo na kampani alebo skupine musí byť vylučujúce.")
    else:
        raise Invalid(f"Zmena {item.get('id', '?')}: operácia {kind!r} cez frontu nejde.")


def preview_token(ids: list[str], before: dict, when: datetime) -> str:
    """Kľúč náhľadu: viaže zoznam zmien, dnešné hodnoty v účte a čas."""
    payload = json.dumps([sorted(ids), before, when.isoformat(timespec="seconds")], sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:32]


def token_problem(stored: dict | None, ids: list[str], token: str, now: datetime) -> str:
    """Prečo náhľad neplatí pre toto nahratie („“ = platí)."""
    if not stored or not token or stored.get("token") != token:
        return "Náhľad pre tieto zmeny neexistuje alebo je starší než posledný; sprav náhľad znova."
    if sorted(stored.get("ids", [])) != sorted(ids):
        return "Náhľad bol pre iný výber zmien; sprav náhľad znova."
    if now - datetime.fromisoformat(stored["cas"]) > timedelta(minutes=PREVIEW_MINUTES):
        return f"Náhľad je starší než {PREVIEW_MINUTES} minút; sprav ho znova."
    return ""


def values_before(infos: list[dict], current: dict) -> dict:
    """Dnešné hodnoty všetkých menených polí po položkách. Dve zmeny tej istej položky (cieľ a stav kampane)
    sa zlučujú po poliach, inak by druhá zakryla pôvodnú hodnotu prvej."""
    out: dict[str, dict] = {}
    for i in infos:
        if i["kind"] == "update":
            rn = i["resource_name"]
            out.setdefault(rn, {}).update({p: (current.get(rn) or {}).get(p) for p in i["fields"]})
    return out


def changed_since(before: dict, now_values: dict) -> list[str]:
    """Polia, ktorých hodnota v účte je iná než pri náhľade."""
    out = []
    for rn, fields in before.items():
        for path, old in fields.items():
            new = (now_values.get(rn) or {}).get(path)
            same = abs(float(old) - float(new)) < 1e-6 * max(1.0, abs(float(old))) if isinstance(old, (int, float)) \
                and isinstance(new, (int, float)) and not isinstance(old, bool) else old == new
            if not same:
                out.append(f"{rn}: {path} bolo {old}, teraz {new}")
    return out


# ---------- súbor fronty ----------

def queue_path(client: str) -> Path:
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", client or ""):
        raise Invalid("Neplatný kľúč klienta.")
    return QUEUE_DIR / f"{client}.json"


def _try_lock(fh) -> None:
    """Neblokujúci výlučný zámok súboru; obsadený = OSError. Pri páde procesu ho uvoľní systém."""
    if os.name == "nt":
        import msvcrt
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _unlock(fh) -> None:
    if os.name == "nt":
        import msvcrt
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl
        fcntl.flock(fh, fcntl.LOCK_UN)


@contextlib.contextmanager
def queue_lock(client: str, wait: float | None = None):
    """Výlučný prístup k fronte klienta medzi procesmi (aplikácia, chat, príkazový riadok). Každá zmena súboru je
    načítanie, úprava a uloženie pod jedným zámkom; volania API okrem nahratia patria pred zámok."""
    path = queue_path(client).with_suffix(".lock")
    path.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + (LOCK_WAIT_S if wait is None else wait)
    with open(path, "a+", encoding="utf-8") as fh:
        while True:
            try:
                _try_lock(fh)
                break
            except OSError as exc:
                if time.monotonic() >= deadline:
                    raise Invalid("S frontou klienta práve pracuje iný beh (napríklad nahratie). Nič sa nezmenilo, "
                                  "skús to o chvíľu znova.") from exc
                time.sleep(0.1)
        try:
            yield
        finally:
            _unlock(fh)


def load(client: str) -> dict:
    path = queue_path(client)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"zmeny": [], "nahlad": None}
    except ValueError as exc:
        raise Invalid(f"Súbor fronty {path.name} nie je platný JSON.") from exc
    data.setdefault("zmeny", [])
    data.setdefault("nahlad", None)
    return data


def save(client: str, data: dict) -> None:
    path = queue_path(client)
    path.parent.mkdir(parents=True, exist_ok=True)
    done = [z for z in data["zmeny"] if z.get("stav") != OPEN]
    keep = {id(z) for z in done[-KEEP_DONE:]}
    data["zmeny"] = [z for z in data["zmeny"] if z.get("stav") == OPEN or id(z) in keep]
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def account_of(client: str) -> dict:
    with open(CONFIG_PATH, encoding="utf-8") as fh:
        accounts = [a for a in json.load(fh)["accounts"] if a.get("client") == client]
    if not accounts:
        raise Invalid(f"Klient '{client}' nie je v operations/daily-check-config.json; frontu majú len sledované účty.")
    return accounts[0]


def check_expect(kind: str, expect: str | None) -> str:
    """Očakávanie návrhu, očistené. Pri rozpočte a cieli je povinné a musí niesť číslo, inak sa nedá vyhodnotiť."""
    expect = " ".join(str(expect or "").split())[:EXPECT_MAX]
    if kind in EXPECT_REQUIRED and (len(expect) < 10 or not re.search(r"\d", expect)):
        raise Invalid("Očakávanie (--expect): čo má zmena spraviť, merateľne, napr. „náklady +15 %, ROAS ostane nad "
                      "400 %“. Pri rozpočte a cieli je povinné; podľa neho sa zmena po lehote vyhodnotí.")
    return expect


def new_item(kind: str, text: str, why: str, source: str, author: str, operation: dict, before: dict, batch: str = "",
             note: str = "", now: datetime | None = None, expect: str = "") -> dict:
    why = " ".join(str(why or "").split())
    if len(why) < 10:
        raise Invalid("Dôvod zmeny (--why): aspoň 10 znakov, s číslom alebo nálezom, z ktorého zmena vychádza.")
    item = {"id": uuid.uuid4().hex[:10], "vytvorene": (now or datetime.now()).isoformat(timespec="seconds"),
            "autor": " ".join(str(author or "claude-code").split())[:40], "druh": kind, "popis": text, "dovod": why[:600],
            "zdroj": " ".join(str(source or "").split())[:200], "poznamka": note, "davka": batch,
            "ocakavanie": " ".join(str(expect or "").split())[:EXPECT_MAX],
            "operacia": operation, "pred": before, "stav": OPEN}
    validate_item(item)
    return item


def enable_warnings(results: list[dict], skipped: int, texts: list[dict], today: date) -> list[str]:
    """Upozornenia pred zapnutím. results: výstup asset_coverage.check_link_urls (uses = zoznam miest);
    texts: [{"where", "text"}] riadky reklám, ktoré začnú bežať. Prázdny zoznam = nič nenašiel."""
    import asset_coverage as ac
    out = []
    for r in results:
        where = "; ".join(r["uses"][:2]) + (f" a ďalšie {len(r['uses']) - 2}" if len(r["uses"]) > 2 else "")
        if r["problem"]:
            out.append(f"Cieľová stránka {r['url']}: {r['problem']} ({where})")
        elif ac.normalize_url(r["final"]) != ac.normalize_url(r["url"]):
            out.append(f"Cieľová stránka {r['url']} presmeruje na {r['final']}; daj do reklamy konečnú adresu ({where})")
    seen = set()
    for t in texts:
        reasons = []
        year, season = ac.stale_year(t["text"], today), ac.stale_season(t["text"], today)
        if year:
            reasons.append(f"rok {year}")
        if season:
            reasons.append(f"sezóna mimo obdobia („{season}“)")
        if reasons and (t["where"], t["text"]) not in seen:
            seen.add((t["where"], t["text"]))
            out.append(f"Text „{t['text']}“: {', '.join(reasons)} ({t['where']})")
    if skipped:
        out.append(f"Neotvorených adries nad limit {ENABLE_URL_LIMIT}: {skipped}; over ich `account_diagnostics.py` po zapnutí")
    return out


def level_of(resource_name: str) -> tuple[str, str] | None:
    """customers/1/adGroupAds/3~4 → ("ad", "3~4"); iný zdroj None."""
    m = re.fullmatch(r"customers/\d+/(\w+)/(\d+(?:~\d+)?)", resource_name or "")
    by_collection = {v[1]: k for k, v in LEVELS.items()}
    return (by_collection[m.group(1)], m.group(2)) if m and m.group(1) in by_collection else None


# ---------- návrhy (čítajú účet) ----------

def _ga(account: dict):
    import budget_advisor as ba
    client = ba.build_client(str(account.get("login_customer_id") or os.environ.get("GOOGLE_ADS_CUSTOMER_ID", "")))
    return client.get_service("GoogleAdsService")


def _one(ga, customer_id: str, query: str):
    rows = list(ga.search(customer_id=customer_id, query=query))
    if not rows:
        raise Invalid("Položka sa v účte nenašla; over ID.")
    return rows[0]


def build_budget(ga, cid: str, campaign_id: str, amount: float) -> tuple[str, dict, dict, str]:
    row = _one(ga, cid, f"""SELECT campaign.name, campaign_budget.resource_name, campaign_budget.amount_micros,
                            campaign_budget.explicitly_shared, campaign_budget.period, customer.currency_code
                            FROM campaign WHERE campaign.id = {int(campaign_id)}""")
    if row.campaign_budget.period.name != "DAILY":
        raise Invalid("Kampaň má celkový rozpočet na obdobie, nie denný; zmenu sprav v Claude Code.")
    if amount <= 0:
        raise Invalid("Rozpočet musí byť kladná suma.")
    old, cur = row.campaign_budget.amount_micros, row.customer.currency_code
    new = int(round(amount * 1_000_000))
    if new == old:
        raise Invalid("Kampaň už tento denný rozpočet má.")
    import ads_write as aw
    problem = step_problem(new, old, aw.BUDGET_JUMP_PCT, "Rozpočet")
    if problem:
        raise Invalid(problem)
    text = f"Denný rozpočet kampane {row.campaign.name}: {sk_num(old / 1e6)} → {sk_num(new / 1e6)} {cur} ({pct_text(new, old)})"
    note = "Zdieľaný rozpočet: zmena platí pre všetky kampane, ktoré ho používajú." if row.campaign_budget.explicitly_shared else ""
    op = {"kind": "update", "resource": "campaign_budget", "resource_name": row.campaign_budget.resource_name,
          "fields": {"amount_micros": new}}
    return text, op, {"amount_micros": old}, note


def build_target(ga, cid: str, campaign_id: str, troas: float | None, tcpa: float | None) -> tuple[str, dict, dict, str]:
    if (troas is None) == (tcpa is None):
        raise Invalid("Zadaj buď --troas (v %), alebo --tcpa (v mene účtu).")
    row = _one(ga, cid, f"""SELECT campaign.resource_name, campaign.name, campaign.bidding_strategy_type,
                            campaign.bidding_strategy, campaign.target_roas.target_roas,
                            campaign.maximize_conversion_value.target_roas, campaign.target_cpa.target_cpa_micros,
                            campaign.maximize_conversions.target_cpa_micros, customer.currency_code
                            FROM campaign WHERE campaign.id = {int(campaign_id)}""")
    c = row.campaign
    if c.bidding_strategy:
        raise Invalid("Kampaň je v portfóliovej stratégii; jej cieľ sa mení na portfóliu, v Claude Code.")
    paths = TARGET_PATHS.get(c.bidding_strategy_type.name)
    path = paths and (paths[0] if troas is not None else paths[1])
    if not path:
        raise Invalid(f"Stratégia kampane ({c.bidding_strategy_type.name}) tento druh cieľa nemá; zmena stratégie "
                      f"cez frontu nejde.")
    obj = c
    for part in path.split("."):
        obj = getattr(obj, part)
    old = obj
    if not old:
        raise Invalid("Kampaň zatiaľ cieľ nemá. Štart cieľa je zmena toho, na čo optimalizuje Smart Bidding; "
                      "navrhni ju a sprav v Claude Code.")
    kind = "roas" if troas is not None else "cpa"
    new = troas / 100 if kind == "roas" else int(round(tcpa * 1_000_000))
    if new <= 0 or abs(new - old) < 1e-9:
        raise Invalid("Nový cieľ musí byť kladný a iný než dnešný.")
    import ads_write as aw
    problem = step_problem(new, old, aw.TARGET_JUMP_PCT, "Cieľ")
    if problem:
        raise Invalid(problem)
    fields, before = {path: new}, {path: old}
    shown = (f"tROAS {sk_num(old * 100, 0)} % → {sk_num(troas, 0)} %" if kind == "roas"
             else f"tCPA {sk_num(old / 1e6)} → {sk_num(tcpa)} {row.customer.currency_code}")
    name = renamed_for_target(c.name, kind, troas / 100 if kind == "roas" else tcpa)
    note = ""
    if name:
        fields["name"], before["name"] = name, c.name
        note = f"Kampaň sa premenuje na {name}. Po nahratí spusti utm_setup.py --sync-only (náhľad, potom --apply)."
    text = f"Cieľ kampane {c.name}: {shown} ({pct_text(new, old)})"
    return text, {"kind": "update", "resource": "campaign", "resource_name": c.resource_name, "fields": fields}, before, note


def build_status(ga, cid: str, level: str, ident: str, status: str) -> tuple[str, dict, dict, str]:
    if level not in LEVELS or status not in STATUSES:
        raise Invalid("Úroveň: campaign, ad_group, keyword alebo ad; stav: PAUSED alebo ENABLED.")
    res, collection, label = LEVELS[level]
    if not re.fullmatch(r"\d+(~\d+)?", ident or "") or ("~" in ident) != (level in ("keyword", "ad")):
        raise Invalid("ID: číslo kampane alebo skupiny; pri slove a reklame <ID skupiny>~<ID slova alebo reklamy>.")
    rn = f"customers/{cid}/{collection}/{ident}"
    names = {"campaign": "campaign.name", "ad_group": "ad_group.name, campaign.name",
             "keyword": "ad_group_criterion.keyword.text, ad_group_criterion.negative, ad_group.name, campaign.name",
             "ad": "ad_group_ad.ad.id, ad_group.name, campaign.name"}[level]
    row = _one(ga, cid, f"SELECT {res}.resource_name, {res}.status, {names} FROM {res} WHERE {res}.resource_name = '{rn}'")
    obj = getattr(row, res)
    old = obj.status.name
    if old == status:
        raise Invalid(f"Položka už je v stave {status}.")
    if old == "REMOVED":
        raise Invalid("Položka je odstránená.")
    if level == "keyword" and row.ad_group_criterion.negative:
        raise Invalid("Toto je vylučujúce slovo; jeho stav sa nemení.")
    what = {"campaign": lambda: row.campaign.name, "ad_group": lambda: f"{row.ad_group.name} ({row.campaign.name})",
            "keyword": lambda: f"„{row.ad_group_criterion.keyword.text}“ ({row.campaign.name} › {row.ad_group.name})",
            "ad": lambda: f"{row.ad_group_ad.ad.id} ({row.campaign.name} › {row.ad_group.name})"}[level]()
    verb = "Pozastaviť" if status == "PAUSED" else "Zapnúť"
    note = "Zapnutá kampaň začne míňať rozpočet." if (level, status) == ("campaign", "ENABLED") else ""
    if status == "ENABLED":
        found = enable_check(ga, cid, [(level, ident)])
        note = " ".join(filter(None, [note] + [f"POZOR: {w}." for w in found[:5]]
                               + ([f"A ďalšie upozornenia: {len(found) - 5} (uvidíš v náhľade)."] if len(found) > 5 else [])))
    return (f"{verb}: {label} {what}", {"kind": "update", "resource": res, "resource_name": rn, "fields": {"status": status}},
            {"status": old}, note)


def fetch_enable_targets(ga, cid: str, level: str, ident: str) -> tuple[dict[str, list[str]], list[dict]]:
    """Čo začne bežať po zapnutí položky: ({url: [kde]}, [{"where", "text"}]). Pri kampani a skupine len
    reklamy a skupiny, ktoré sú v nej zapnuté; pri slove len jeho vlastná adresa."""
    urls: dict[str, list[str]] = {}
    texts: list[dict] = []

    def add(url: str, where: str) -> None:
        if url and where not in urls.setdefault(url.split("#", 1)[0], []):
            urls[url.split("#", 1)[0]].append(where)

    if level == "keyword":
        rn = f"customers/{cid}/adGroupCriteria/{ident}"
        for row in ga.search(customer_id=cid, query=f"""
                SELECT ad_group_criterion.keyword.text, ad_group_criterion.final_urls FROM ad_group_criterion
                WHERE ad_group_criterion.resource_name = '{rn}'"""):
            for url in row.ad_group_criterion.final_urls:
                add(url, f"slovo „{row.ad_group_criterion.keyword.text}“")
        return urls, texts
    scope = {"ad": f"ad_group_ad.resource_name = 'customers/{cid}/adGroupAds/{ident}'",
             "ad_group": f"ad_group.id = {ident} AND ad_group_ad.status = 'ENABLED'",
             "campaign": f"campaign.id = {ident} AND ad_group.status = 'ENABLED' AND ad_group_ad.status = 'ENABLED'"}[level]
    for row in ga.search(customer_id=cid, query=f"""
            SELECT campaign.id, ad_group.id, ad_group.name, ad_group.status, ad_group_ad.status, ad_group_ad.ad.id,
                   ad_group_ad.ad.final_urls, ad_group_ad.ad.responsive_search_ad.headlines,
                   ad_group_ad.ad.responsive_search_ad.descriptions, ad_group_ad.ad.responsive_search_ad.path1,
                   ad_group_ad.ad.responsive_search_ad.path2
            FROM ad_group_ad WHERE {scope}"""):
        ad = row.ad_group_ad.ad
        where = f"reklama {ad.id}, skupina {row.ad_group.name}"
        for url in ad.final_urls:
            add(url, where)
        rsa = ad.responsive_search_ad
        for text in [a.text for a in rsa.headlines] + [a.text for a in rsa.descriptions] + [rsa.path1, rsa.path2]:
            if text:
                texts.append({"where": where, "text": text})
    if level == "campaign":
        for row in ga.search(customer_id=cid, query=f"""
                SELECT campaign.id, asset_group.name, asset_group.status, asset_group.final_urls
                FROM asset_group WHERE campaign.id = {ident} AND asset_group.status = 'ENABLED'"""):
            for url in row.asset_group.final_urls:
                add(url, f"skupina podkladov {row.asset_group.name}")
    return urls, texts


def tree_check(ga, cid: str, level: str, ident: str) -> list[str]:
    """Strom produktov toho, čo sa zapína. Vlastné zlyhanie, aby nezhodilo kontrolu stránok a textov."""
    import product_tree
    try:
        return product_tree.check(ga, cid, **{f"{level}_id": ident})
    except Exception as exc:  # noqa: BLE001
        return [f"Strom produktov sa nepodarilo overiť ({type(exc).__name__}); over ho ručne"]


def enable_check(ga, cid: str, targets: list[tuple[str, str]], today: date | None = None) -> list[str]:
    """Upozornenia pre položky, ktoré sa zapínajú ([(úroveň, ID)]). Zlyhanie kontroly zmenu nezastaví:
    vráti jeden riadok, že sa overiť nepodarilo."""
    try:
        import asset_coverage as ac
        urls: dict[str, list[str]] = {}
        texts: list[dict] = []
        for level, ident in targets:
            found, lines = fetch_enable_targets(ga, cid, level, ident)
            for url, where in found.items():
                urls.setdefault(url, []).extend(w for w in where if w not in urls.get(url, []))
            texts += lines
        chosen = sorted(urls)[:ENABLE_URL_LIMIT]
        results = ac.check_link_urls({u: urls[u] for u in chosen}) if chosen else []
        trees = []
        for level, ident in targets:
            if level in ("campaign", "ad_group"):
                trees += tree_check(ga, cid, level, ident)
        return trees + enable_warnings(results, len(urls) - len(chosen), texts, today or date.today())
    except Exception as exc:  # noqa: BLE001  (kontrola je doplnok, nesmie zastaviť návrh ani náhľad)
        return [f"Cieľové stránky a texty sa pred zapnutím nepodarilo overiť ({type(exc).__name__}); over ich ručne"]


def build_negative(ga, cid: str, text: str, match: str, campaign_id=None, ad_group_id=None, shared_set_id=None
                   ) -> tuple[str, dict, dict, str]:
    word = " ".join(str(text or "").split())
    mt = MATCHES.get(str(match or "").lower())
    if not 1 <= len(word) <= 80 or len(word.split()) > 10 or not mt:
        raise Invalid("Vylučujúce slovo: 1 až 80 znakov, najviac 10 slov; zhoda exact, phrase alebo broad.")
    if sum(x is not None for x in (campaign_id, ad_group_id, shared_set_id)) != 1:
        raise Invalid("Zadaj práve jedno z --campaign-id, --ad-group-id, --shared-set-id.")
    kw = {"keyword.text": word, "keyword.match_type": mt}
    if campaign_id is not None:
        row = _one(ga, cid, f"SELECT campaign.resource_name, campaign.name FROM campaign WHERE campaign.id = {int(campaign_id)}")
        where, res = f"kampaň {row.campaign.name}", "campaign_criterion"
        fields = {"campaign": row.campaign.resource_name, "negative": True, **kw}
    elif ad_group_id is not None:
        row = _one(ga, cid, f"SELECT ad_group.resource_name, ad_group.name, campaign.name FROM ad_group WHERE ad_group.id = {int(ad_group_id)}")
        where, res = f"skupina {row.ad_group.name} ({row.campaign.name})", "ad_group_criterion"
        fields = {"ad_group": row.ad_group.resource_name, "negative": True, **kw}
    else:
        row = _one(ga, cid, f"SELECT shared_set.resource_name, shared_set.name, shared_set.type FROM shared_set "
                            f"WHERE shared_set.id = {int(shared_set_id)}")
        if row.shared_set.type_.name != "NEGATIVE_KEYWORDS":
            raise Invalid("Zdieľaná množina nie je zoznam vylučujúcich slov.")
        where, res = f"zoznam {row.shared_set.name}", "shared_criterion"
        fields = {"shared_set": row.shared_set.resource_name, **kw}
    return (f"Vylučujúce slovo „{word}“ ({MATCH_SK[mt]} zhoda): {where}", {"kind": "create", "resource": res,
            "resource_name": "", "fields": fields}, {}, "")


# ---------- náhľad a nahratie ----------

def _selected(data: dict, ids: list[str] | None) -> list[dict]:
    open_items = [z for z in data["zmeny"] if z.get("stav") == OPEN]
    if not ids:
        chosen = open_items
    else:
        by_id = {z["id"]: z for z in open_items}
        missing = [i for i in ids if i not in by_id]
        if missing:
            raise Invalid(f"Zmena {missing[0]} vo fronte nečaká (už nahratá, zamietnutá alebo neexistuje).")
        chosen = [by_id[i] for i in ids]
    if not chosen:
        raise Invalid("Vo fronte nečaká žiadna zmena.")
    for item in chosen:
        validate_item(item)
    return chosen


def _run(client: str, account: dict, items: list[dict], apply: bool):
    """Pustí zmeny cez ads_write. Vracia (run, operácie, infos, dnešné hodnoty, text výstupu, chyba)."""
    import ads_write as aw
    purpose = (f"Fronta zmien ({len(items)}): " + "; ".join(z["popis"] for z in items))[:300]
    run = aw.WriteRun(client, str(account["customer_id"]), purpose, apply=apply,
                      login_customer_id=str(account.get("login_customer_id") or os.environ.get("GOOGLE_ADS_CUSTOMER_ID", "")))
    ops = []
    for z in items:
        op = z["operacia"]
        ops.append(run.update(op["resource"], op["resource_name"], op["fields"]) if op["kind"] == "update"
                   else run.create(op["resource"], op["fields"]))
    run.hints = [z["popis"] for z in items]
    infos = [aw.describe(m) for m in ops]
    current = run.read(infos)
    return run, ops, infos, current


def _execute(run, ops) -> tuple[list[str], str, str]:
    """Spustí execute() a zachytí jeho výpis aj zastavenie poistkou. Vracia (výsledky, výpis, chyba)."""
    out = io.StringIO()
    results, error = [], ""
    try:
        with contextlib.redirect_stdout(out):
            results = run.execute(ops)
    except SystemExit as exc:                     # poistka alebo nesúlad pri overení
        error = str(exc.code) if exc.code not in (None, 0) else ""
    except Exception as exc:  # noqa: BLE001      # odmietnutie Googlom, výpadok API
        error = " ".join(str(exc).split())[:1500] or type(exc).__name__
    return results, out.getvalue().strip(), error.strip()


def preview(client: str, ids: list[str] | None, now: datetime | None = None) -> dict:
    now = now or datetime.now()
    data, account = load(client), account_of(client)
    items = _selected(data, ids)
    run, ops, infos, current = _run(client, account, items, apply=False)
    _, text, error = _execute(run, ops)
    before = values_before(infos, current)
    enabling = [level_of(z["operacia"]["resource_name"]) for z in items
                if z["operacia"]["kind"] == "update" and z["operacia"]["fields"].get("status") == "ENABLED"]
    warnings = enable_check(_ga(account), str(account["customer_id"]), [t for t in enabling if t]) if enabling else []
    if warnings:
        text = "UPOZORNENIE pred zapnutím (zmenu nezastavuje, rozhodni pred nahratím):\n" \
               + "\n".join(f"- {w}" for w in warnings) + "\n\n" + text
    token = "" if error else preview_token([z["id"] for z in items], before, now)
    with queue_lock(client):                   # účet sa čítal dlho: fronta sa medzitým mohla zmeniť, preto čerstvé načítanie
        data = load(client)
        waiting = {z["id"]: z["operacia"] for z in data["zmeny"] if z.get("stav") == OPEN}
        if any(waiting.get(z["id"]) != z["operacia"] for z in items):
            raise Invalid("Niektorá z vybraných zmien sa počas náhľadu vybavila alebo zmenila; načítaj frontu a sprav náhľad znova.")
        data["nahlad"] = None if error else {"token": token, "ids": [z["id"] for z in items], "pred": before,
                                             "cas": now.isoformat(timespec="seconds")}
        save(client, data)
    return {"ok": not error, "token": token, "ids": [z["id"] for z in items], "vystup": text, "chyba": error,
            "upozornenia": warnings, "plati_do": (now + timedelta(minutes=PREVIEW_MINUTES)).isoformat(timespec="minutes") if token else ""}


def review_days(kind: str, fields: dict, level: str, conv_30: float | None) -> int:
    """O koľko dní zmenu skontrolovať (lehoty z playbookov). conv_30: konverzie kampane za 30 dní, None = nezistené."""
    base = REVIEW_DAYS_FAST if (conv_30 or 0) >= FAST_CONV else REVIEW_DAYS
    if kind == "ciel":
        need = -(-TARGET_CONV * 30 // conv_30) if conv_30 else TARGET_MAX_DAYS
        return int(min(TARGET_MAX_DAYS, max(base, need)))
    if kind == "stav" and fields.get("status") == "ENABLED" and level == "campaign":
        return RUNNING_DAYS
    return base


def working_day(day: date) -> date:
    return day + timedelta(days={5: 2, 6: 1}.get(day.weekday(), 0))


def review_plan(client: str, account: dict, items: list[dict], campaigns: list[dict | None], today: date) -> list[dict]:
    """Termíny kontroly k nahratým zmenám, jeden na kampaň (alebo zdieľaný zoznam), s najneskorším dátumom.
    campaigns[i]: {"id", "name", "conv"} kampaň i-tej zmeny, None = zdieľaný zoznam alebo sa nezistila."""
    plan: dict[str, dict] = {}
    for z, camp in zip(items, campaigns):
        op = z["operacia"]
        level = (level_of(op["resource_name"]) or ("", ""))[0]
        day = working_day(today + timedelta(days=review_days(z["druh"], op["fields"], level, (camp or {}).get("conv"))))
        key = camp["id"] if camp else op["fields"].get("shared_set") or op["resource_name"] or z["id"]
        p = plan.setdefault(key, {"key": key, "day": day, "what": [], "words": 0, "kinds": set(), "camp": camp, "enabled": False,
                                     "paused": False, "expect": [], "ids": []})
        p["day"] = max(p["day"], day)
        p["kinds"].add(z["druh"])
        p["enabled"] |= level == "campaign" and op["fields"].get("status") == "ENABLED"
        p["paused"] |= level == "campaign" and op["fields"].get("status") == "PAUSED"
        if z.get("ocakavanie") and z["ocakavanie"] not in p["expect"]:
            p["expect"].append(z["ocakavanie"])
        p["ids"].append(z["id"])
        if z["druh"] == "negativum":
            p["words"] += 1
            p["where"] = z["popis"].split(" zhoda): ", 1)[-1]
        else:
            p["what"].append(z["popis"])
    out = []
    for p in plan.values():
        if p["words"]:
            p["what"].append(f"vylučujúce slová ({p['words']}), {p['where']}")
        name = (p["camp"] or {}).get("name", "").replace('"', "").replace(":", " ")
        since = today.isoformat()
        if p["paused"]:                        # kampaň už nebeží: otázka je, čo to spravilo s účtom
            how = f"python3 scripts/weekly_compare.py --client {client}"
        elif p["kinds"] & {"rozpocet", "ciel"}:
            how = f"python3 scripts/change_impact.py --client {client} --since {since}"
        elif p["enabled"]:
            how = f"python3 scripts/account_diagnostics.py --client {client}"
            p["what"].append("či sa zobrazuje; ďalšie brány podľa rozbeh-kampane-skill.md")
        elif p["kinds"] == {"negativum"} or not name:
            how = (f"python3 scripts/negative_conflicts.py --customer-id {account['customer_id']} --login-customer-id "
                   f"{account.get('login_customer_id') or '1000782080'} --leaks")
        else:
            how = f'python3 scripts/change_impact.py --client {client} --change "{since}:{name}:zmena z fronty"'
        what = "; ".join(p["what"])[:400]
        if p["expect"]:
            what += f"; očakávanie: {'; '.join(p['expect'])}"[:300]
        what += f"; verdikt zapíš: pending_changes.py verdict --client {client} --id {p['ids'][0]}"
        out.append({"key": p["key"], "day": p["day"], "what": what, "how": how, "ids": p["ids"]})
    return out


def campaigns_of(ga, cid: str, items: list[dict]) -> list[dict | None]:
    """Kampaň každej zmeny s konverziami za posledných 30 dní. Zdieľaný rozpočet = kampaň s najväčším počtom konverzií."""
    cache: dict[str, dict | None] = {}
    out = []
    for z in items:
        op = z["operacia"]
        rn, fields = op["resource_name"], op["fields"]
        parent = rn or str(fields.get("campaign") or fields.get("ad_group") or "")
        where = None
        if "/campaignBudgets/" in parent:
            where = f"campaign.campaign_budget = '{parent}'"
        elif m := re.search(r"/campaigns/(\d+)", parent):
            where = f"campaign.id = {m.group(1)}"
        elif m := re.search(r"/(?:adGroups|adGroupAds|adGroupCriteria)/(\d+)", parent):
            row = next(iter(ga.search(customer_id=cid, query=f"SELECT campaign.id FROM ad_group WHERE ad_group.id = {m.group(1)}")), None)
            where = f"campaign.id = {row.campaign.id}" if row else None
        if where and where not in cache:
            rows = [{"id": str(r.campaign.id), "name": r.campaign.name, "conv": r.metrics.conversions} for r in ga.search(
                customer_id=cid, query=f"SELECT campaign.id, campaign.name, metrics.conversions, campaign.campaign_budget "
                                       f"FROM campaign WHERE {where} AND segments.date DURING LAST_30_DAYS")]
            cache[where] = max(rows, key=lambda r: r["conv"], default=None)
        out.append(cache.get(where) if where else None)
    return out


def schedule_reviews(client: str, account: dict, items: list[dict], today: date) -> list[dict]:
    """Zapíše termíny kontroly. Účet je už zmenený, preto zlyhanie čítania len predĺži lehotu a nič nezhodí."""
    import terminy
    try:
        camps = campaigns_of(_ga(account), str(account["customer_id"]), items)
    except Exception:  # noqa: BLE001
        camps = [None] * len(items)
    return [dict(terminy.upsert_review(client, p["key"].rsplit("/", 1)[-1], p["day"], p["what"], p["how"],
                                       f"operations/api-zapisy/{client}.csv", today), ids=p["ids"])
            for p in review_plan(client, account, items, camps, today)]


def upload(client: str, ids: list[str], token: str, now: datetime | None = None, term: bool = True) -> dict:
    """Zapíše vybrané zmeny. Zámok drží celý čas: dva behy nenahrajú to isté a nikto medzitým zmenu nezamietne."""
    if not ids:
        raise Invalid("Zadaj zmeny na nahratie (--ids).")
    now = now or datetime.now()
    with queue_lock(client):
        out = _upload_locked(client, ids, token, now)
    out["terminy"] = []
    if not out["zapisane"]:
        return out
    done = {z["id"]: z for z in load(client)["zmeny"]}
    items = [done[i] for i in out["ids"]]
    if term:
        try:
            out["terminy"] = schedule_reviews(client, account_of(client), items, now.date())
        except Exception as exc:  # noqa: BLE001  (zmena je v účte; chýbajúci termín z nej nesmie spraviť chybu nahratia)
            out["termin_chyba"] = f"Termín kontroly sa nepodarilo zapísať ({type(exc).__name__}); pridaj ho ručne cez terminy.py add."
    try:
        with queue_lock(client):
            out["rozhodnutia"] = record_decisions(client, items, out["terminy"], now.date())
    except Exception as exc:  # noqa: BLE001  (to isté: záznam rozhodnutia je pomôcka, nahratie už prebehlo)
        out["rozhodnutia_chyba"] = f"Záznam do operations/rozhodnutia sa nepodaril ({type(exc).__name__}: {exc})."
    return out


# ---------- rozhodnutia: čo sme zmenili, čo sme čakali a ako to dopadlo ----------

def decisions_path(client: str) -> Path:
    queue_path(client)                              # tá istá kontrola kľúča klienta ako pri fronte
    return DECISIONS_DIR / f"{client}.csv"


def read_decisions(client: str) -> list[dict]:
    try:
        with open(decisions_path(client), encoding="utf-8", newline="") as fh:
            return [{c: r.get(c) or "" for c in DECISION_COLS} for r in csv.DictReader(fh)]
    except FileNotFoundError:
        return []


def write_decisions(client: str, rows: list[dict]) -> None:
    path = decisions_path(client)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".csv.tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=DECISION_COLS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    os.replace(tmp, path)


def decision_rows(items: list[dict], terms: list[dict], today: date) -> list[dict]:
    """Nahraté zmeny ako riadky rozhodnutí. Dávka vylučujúcich slov je jedno rozhodnutie (ID prvého slova)."""
    rows, batches = [], {}
    for z in items:
        check = next((t["datum"] for t in terms if z["id"] in (t.get("ids") or []) or z["popis"] in t.get("co", "")),
                     terms[0]["datum"] if len(terms) == 1 else "")
        if z.get("davka") and z["davka"] in batches:
            row = batches[z["davka"]]
            row["_n"] += 1
            where = z["popis"].split(" zhoda): ", 1)[-1]
            row["zmena"] = f"vylučujúce slová ({row['_n']}), {where}"
            continue
        row = {"id": z["id"], "nahrate": today.isoformat(), "druh": z["druh"], "zmena": z["popis"], "dovod": z["dovod"],
               "ocakavanie": z.get("ocakavanie", ""), "kontrola": check, "verdikt": "", "vyhodnotene": "",
               "poznamka": "", "dalej": "", "_n": 1}
        if z.get("davka"):
            batches[z["davka"]] = row
        rows.append(row)
    return [{c: r[c] for c in DECISION_COLS} for r in rows]


def record_decisions(client: str, items: list[dict], terms: list[dict], today: date) -> list[str]:
    """Pripíše nahraté zmeny do operations/rozhodnutia/<klient>.csv; volá sa pod zámkom. Vracia ID rozhodnutí."""
    rows = read_decisions(client)
    have = {r["id"] for r in rows}
    new = [r for r in decision_rows(items, terms, today) if r["id"] not in have]
    if new:
        write_decisions(client, rows + new)
    return [r["id"] for r in new]


def verdict(client: str, item_id: str, result: str, note: str, next_step: str = "", force: bool = False,
            today: date | None = None) -> dict:
    """Zapíše verdikt k nahratej zmene: potvrdené / nepotvrdené / v pásme / nevyhodnotené, s číslami v poznámke."""
    if result not in VERDICTS:
        raise Invalid(f"Verdikt (--result): {', '.join(VERDICTS)}.")
    if next_step and next_step not in NEXT_STEPS:
        raise Invalid(f"Ďalší krok (--next): {', '.join(NEXT_STEPS)}.")
    note = " ".join(str(note or "").split())
    if len(note) < 10 or (result != "nevyhodnotene" and not re.search(r"\d", note)):
        raise Invalid("Poznámka (--note): čo sa namerané stalo, s číslami (pri „nevyhodnotene“ dôvod), aspoň 10 znakov.")
    with queue_lock(client):
        rows = read_decisions(client)
        row = next((r for r in rows if r["id"] == item_id), None)
        if row is None:
            raise Invalid(f"Rozhodnutie {item_id} v operations/rozhodnutia/{client}.csv nie je (ID je ID nahratej zmeny "
                          f"z fronty; zoznam dá príkaz decisions).")
        if row["verdikt"] and not force:
            raise Invalid(f"Zmena už verdikt má ({row['verdikt']}, {row['vyhodnotene']}); prepíše ho --force.")
        row.update(verdikt=VERDICTS[result], vyhodnotene=(today or date.today()).isoformat(), poznamka=note[:600],
                   dalej=NEXT_STEPS.get(next_step, ""))
        write_decisions(client, rows)
        data = load(client)                         # kópia do fronty, kým tam zmena ešte je (zobrazí ju aplikácia)
        for z in data["zmeny"]:
            if z["id"] == item_id:
                z.update(verdikt=row["verdikt"], verdikt_poznamka=row["poznamka"], vyhodnotene=row["vyhodnotene"],
                         dalej=row["dalej"])
                save(client, data)
    return {"ok": True, "rozhodnutie": row}


def decisions_overview(clients: list[str], today: date, only_open: bool = False) -> dict:
    """{"cakaju": rozhodnutia bez verdiktu (najstaršia kontrola prvá), "hotove", "suhrn": {druh: {verdikt: počet}}}."""
    waiting, done, summary = [], [], {}
    for client in clients:
        for r in read_decisions(client):
            r = dict(r, klient=client)
            if r["verdikt"]:
                done.append(r)
                summary.setdefault(r["druh"], {}).setdefault(r["verdikt"], 0)
                summary[r["druh"]][r["verdikt"]] += 1
            else:
                r["po_termine"] = bool(r["kontrola"]) and r["kontrola"] <= today.isoformat()
                waiting.append(r)
    waiting.sort(key=lambda r: (r["kontrola"] or "9999", r["nahrate"]))
    return {"cakaju": waiting, "hotove": [] if only_open else sorted(done, key=lambda r: r["vyhodnotene"], reverse=True),
            "suhrn": {} if only_open else summary}


def print_decisions(out: dict) -> None:
    print(f"Čaká na verdikt: {len(out['cakaju'])}")
    for r in out["cakaju"]:
        when = f"kontrola {r['kontrola']}" + (" (PO TERMÍNE)" if r["po_termine"] else "") if r["kontrola"] else "bez termínu"
        print(f"- [{r['id']}] {r['klient']} · nahraté {r['nahrate']} · {when} · {r['zmena']}")
        print(f"    očakávanie: {r['ocakavanie'] or '(neuvedené)'}")
    if out["hotove"]:
        print(f"\nVyhodnotené: {len(out['hotove'])}")
        for r in out["hotove"]:
            print(f"- [{r['id']}] {r['klient']} · {r['vyhodnotene']} · {r['verdikt']}"
                  + (f" → {r['dalej']}" if r["dalej"] else "") + f" · {r['zmena']}")
            print(f"    očakávanie: {r['ocakavanie'] or '(neuvedené)'} | namerané: {r['poznamka']}")
    if out["suhrn"]:
        print("\nVerdikty podľa druhu zmeny (pozorovania, nie dôkaz):")
        for kind, counts in sorted(out["suhrn"].items()):
            print(f"  {kind}: " + ", ".join(f"{v} {n}" for v, n in sorted(counts.items())))


def _upload_locked(client: str, ids: list[str], token: str, now: datetime) -> dict:
    data, account = load(client), account_of(client)
    items = _selected(data, ids)
    problem = token_problem(data.get("nahlad"), [z["id"] for z in items], token, now)
    if problem:
        raise Invalid(problem)
    run, ops, infos, current = _run(client, account, items, apply=True)
    moved = changed_since(data["nahlad"]["pred"], current)
    if moved:
        raise Invalid("Účet sa od náhľadu zmenil, nič som nenahral: " + "; ".join(moved)[:600] + ". Sprav náhľad znova.")
    results, text, error = _execute(run, ops)
    written = bool(results) or "Mutate prijatý" in text
    stamp = now.isoformat(timespec="seconds")
    if written:          # účet je zmenený, aj keby overenie nesedelo: zmena z fronty odchádza a chyba ostáva pri nej
        for z, rn in zip(items, results or [""] * len(items)):
            z.update(stav=UPLOADED, vybavene=stamp, vysledok=rn, overenie=error or "overené spätným čítaním")
        data["nahlad"] = None
        save(client, data)
    return {"ok": written and not error, "zapisane": written, "ids": [z["id"] for z in items], "vystup": text,
            "chyba": error, "premenovane": any("name" in z["operacia"]["fields"] for z in items)}


def reject(client: str, item_id: str, reason: str, now: datetime | None = None) -> dict:
    reason = " ".join(str(reason or "").split())
    if len(reason) < 5:
        raise Invalid("Dôvod zamietnutia: aspoň 5 znakov (aby sa návrh neopakoval).")
    with queue_lock(client):
        data = load(client)
        item = next((z for z in data["zmeny"] if z["id"] == item_id and z.get("stav") == OPEN), None)
        if not item:
            raise Invalid("Zmena vo fronte nečaká.")
        item.update(stav=REJECTED, vybavene=(now or datetime.now()).isoformat(timespec="seconds"), dovod_zamietnutia=reason[:400])
        data["nahlad"] = None
        save(client, data)
    return {"ok": True, "id": item_id}


def add(client: str, kind: str, args: dict) -> list[dict]:
    """Vytvorí návrh (pri vylučujúcich slovách jeden na každé slovo) a uloží ho do fronty."""
    account = account_of(client)
    cid = str(account["customer_id"])
    ga = _ga(account)
    built = []
    if kind == "rozpocet":
        built.append(build_budget(ga, cid, args["campaign_id"], args["amount"]))
    elif kind == "ciel":
        built.append(build_target(ga, cid, args["campaign_id"], args.get("troas"), args.get("tcpa")))
    elif kind == "stav":
        built.append(build_status(ga, cid, args["level"], args["id"], args["status"]))
    elif kind == "negativum":
        texts = list(dict.fromkeys(t for t in args.get("text") or [] if t.strip()))
        if not texts or len(texts) > 100:
            raise Invalid("Zadaj 1 až 100 vylučujúcich slov (--text, opakovane).")
        built += [build_negative(ga, cid, t, args["match"], args.get("campaign_id"), args.get("ad_group_id"),
                                 args.get("shared_set_id")) for t in texts]
    else:
        raise Invalid(f"Druh zmeny: {', '.join(KINDS)}.")
    with queue_lock(client):
        return _append(client, kind, args, built)


def brief_note(client: str, text: str, op: dict) -> str:
    """Pravidlá z briefu do poznámky návrhu: dve najbližšie, ostatné ukáže náhľad („“ = nič sa netýka)."""
    import brief_rules
    found = brief_rules.check(client, [brief_rules.change_of(op, None, text)])
    if not found:
        return ""
    more = f" | ďalšie pravidlá: {len(found) - 2} (uvidíš v náhľade)" if len(found) > 2 else ""
    return "Pravidlá z briefu: " + " | ".join(found[:2]) + more


def _append(client: str, kind: str, args: dict, built: list[tuple]) -> list[dict]:
    """Pripíše hotové návrhy do fronty; volá sa pod zámkom."""
    data = load(client)
    open_ops = [z["operacia"] for z in data["zmeny"] if z.get("stav") == OPEN]
    waiting = {json.dumps(o, sort_keys=True) for o in open_ops}
    batch = uuid.uuid4().hex[:8] if len(built) > 1 else ""
    items = []
    for text, op, before, note in built:
        if json.dumps(op, sort_keys=True) in waiting:
            raise Invalid(f"Rovnaká zmena už vo fronte čaká: {text}")
        if any(same_target(op, o) for o in open_ops):
            raise Invalid(f"Pre tú istú položku už vo fronte čaká iná zmena toho istého poľa; najprv ju nahraj alebo "
                          f"zamietni ({text}).")
        note = " ".join(filter(None, [note, brief_note(client, text, op)]))
        items.append(new_item(kind, text, args.get("why"), args.get("source"), args.get("author"), op, before, batch, note,
                              expect=check_expect(kind, args.get("expect"))))
    data["zmeny"] += items
    data["nahlad"] = None                      # nový stav fronty: starý náhľad už neplatí
    save(client, data)
    return items


# ---------- príkazový riadok ----------

def print_items(items: list[dict]) -> None:
    for z in items:
        print(f"- [{z['id']}] {z['stav']} · {z['popis']}")
        print(f"    dôvod: {z['dovod']}" + (f" · zdroj: {z['zdroj']}" if z.get("zdroj") else "")
              + f" · navrhol {z['autor']} {z['vytvorene'][:16].replace('T', ' ')}")
        if z.get("ocakavanie"):
            print(f"    očakávanie: {z['ocakavanie']}")
        if z.get("verdikt"):
            print(f"    verdikt: {z['verdikt']} · {z.get('verdikt_poznamka', '')}")
        if z.get("poznamka"):
            print(f"    pozn.: {z['poznamka']}")
        if z.get("dovod_zamietnutia"):
            print(f"    zamietnuté: {z['dovod_zamietnutia']}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Fronta čakajúcich zmien (návrh, náhľad, nahratie)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("--client", required=True)
        p.add_argument("--json", action="store_true", dest="as_json")

    p_add = sub.add_parser("add")
    kinds = p_add.add_subparsers(dest="kind", required=True)
    for kind in KINDS:
        p = kinds.add_parser(kind)
        common(p)
        p.add_argument("--why", required=True)
        p.add_argument("--expect", default="", required=kind in EXPECT_REQUIRED,
                       help="čo od zmeny čakáme, merateľne (podľa toho sa po lehote vyhodnotí)")
        p.add_argument("--source", default="")
        p.add_argument("--author", default="claude-code")
        if kind in ("rozpocet", "ciel"):
            p.add_argument("--campaign-id", required=True)
        if kind == "rozpocet":
            p.add_argument("--amount", type=float, required=True)
        if kind == "ciel":
            p.add_argument("--troas", type=float)
            p.add_argument("--tcpa", type=float)
        if kind == "stav":
            p.add_argument("--level", required=True, choices=sorted(LEVELS))
            p.add_argument("--id", required=True)
            p.add_argument("--status", required=True, choices=STATUSES)
        if kind == "negativum":
            p.add_argument("--text", action="append", required=True)
            p.add_argument("--match", required=True)
            p.add_argument("--campaign-id")
            p.add_argument("--ad-group-id")
            p.add_argument("--shared-set-id")
    p_list = sub.add_parser("list")
    common(p_list)
    p_list.add_argument("--all", action="store_true", help="aj nahraté a zamietnuté")
    p_prev = sub.add_parser("preview")
    common(p_prev)
    p_prev.add_argument("--ids", default="")
    p_up = sub.add_parser("upload")
    common(p_up)
    p_up.add_argument("--ids", required=True)
    p_up.add_argument("--token", required=True)
    p_up.add_argument("--no-term", action="store_true", help="nezapísať termín kontroly do operations/terminy.csv")
    p_up.add_argument("--apply", action="store_true", help="zapísať do účtu; bez neho skript nič nenahrá")
    p_rej = sub.add_parser("reject")
    common(p_rej)
    p_rej.add_argument("--id", required=True)
    p_rej.add_argument("--reason", required=True)
    p_ver = sub.add_parser("verdict")
    common(p_ver)
    p_ver.add_argument("--id", required=True)
    p_ver.add_argument("--result", required=True, choices=sorted(VERDICTS))
    p_ver.add_argument("--note", required=True, help="čo sa namerané stalo, s číslami")
    p_ver.add_argument("--next", default="", choices=["", *sorted(NEXT_STEPS)], help="čo so zmenou ďalej")
    p_ver.add_argument("--force", action="store_true", help="prepísať existujúci verdikt")
    p_dec = sub.add_parser("decisions")
    p_dec.add_argument("--client")
    p_dec.add_argument("--json", action="store_true", dest="as_json")
    p_dec.add_argument("--open", action="store_true", help="len zmeny bez verdiktu")
    args = parser.parse_args()
    ids = [i for i in getattr(args, "ids", "").split(",") if i]

    try:
        if args.cmd == "add":
            out = {"pridane": add(args.client, args.kind, vars(args))}
            text = lambda: (print(f"Do fronty pridané ({len(out['pridane'])}); nič nie je nahraté, čaká na schválenie:"),  # noqa: E731
                            print_items(out["pridane"]))
        elif args.cmd == "list":
            data = load(args.client)
            items = [z for z in data["zmeny"] if args.all or z.get("stav") == OPEN]
            out = {"zmeny": items, "cakaju": sum(1 for z in data["zmeny"] if z.get("stav") == OPEN)}
            text = lambda: (print(f"Fronta {args.client}: čaká {out['cakaju']}"), print_items(items))  # noqa: E731
        elif args.cmd == "preview":
            out = preview(args.client, ids or None)
            text = lambda: print(out["vystup"] + (f"\n\nZASTAVENÉ: {out['chyba']}" if out["chyba"] else  # noqa: E731
                                                  f"\n\nKľúč náhľadu (platí {PREVIEW_MINUTES} min): {out['token']}\n"
                                                  f"Nahratie: upload --client {args.client} --ids {','.join(out['ids'])} "
                                                  f"--token {out['token']} --apply"))
        elif args.cmd == "upload":
            if not args.apply:
                raise Invalid("Bez --apply sa nič nenahrá. Náhľad dáva príkaz preview.")
            out = upload(args.client, ids, args.token, term=not args.no_term)
            text = lambda: print(out["vystup"] + (f"\n\nCHYBA: {out['chyba']}" if out["chyba"] else "")  # noqa: E731
                                 + "".join(f"\nTermín kontroly {t['datum']}{'' if t['novy'] else ' (doplnený)'}: {t['co']}"
                                           for t in out["terminy"])
                                 + (f"\n{out['termin_chyba']}" if out.get("termin_chyba") else "")
                                 + (f"\nZapísané do operations/rozhodnutia/{args.client}.csv: {', '.join(out['rozhodnutia'])}"
                                    if out.get("rozhodnutia") else "")
                                 + (f"\n{out['rozhodnutia_chyba']}" if out.get("rozhodnutia_chyba") else ""))
        elif args.cmd == "verdict":
            out = verdict(args.client, args.id, args.result, args.note, args.next, args.force)
            text = lambda: print(f"Verdikt zapísaný: {out['rozhodnutie']['verdikt']} · {out['rozhodnutie']['zmena']}\n"  # noqa: E731
                                 "Termín kontroly uzavri cez terminy.py done, ak už nečaká na inú zmenu tej istej kampane.")
        elif args.cmd == "decisions":
            clients = [args.client] if args.client else sorted(p.stem for p in DECISIONS_DIR.glob("*.csv"))
            out = decisions_overview(clients, date.today(), args.open)
            text = lambda: print_decisions(out)  # noqa: E731
        else:
            out = reject(args.client, args.id, args.reason)
            text = lambda: print("Zamietnuté, vo fronte ostáva ako záznam.")  # noqa: E731
    except Invalid as exc:
        if getattr(args, "as_json", False):
            print(json.dumps({"ok": False, "chyba": str(exc)}, ensure_ascii=False))
        else:
            print(f"NEDÁ SA: {exc}")
        return 1
    if args.as_json:
        print(json.dumps(out, ensure_ascii=False, default=str))
    else:
        text()
    return 0 if out.get("ok", True) else 1


if __name__ == "__main__":
    sys.exit(main())
