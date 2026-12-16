#!/usr/bin/env python3
"""
Termíny rozbehnutých vecí: čo treba skontrolovať, vyhodnotiť alebo vykonať k dátumu
====================================================================================

ÚČEL
    Jedno miesto pre všetko, čo má termín a inak by ostalo len v logu klienta: vyhodnotenie zmeny po 14 a 30 dňoch,
    plánovaná zmena rozpočtu od 1. v mesiaci, overenie pilotu, koniec dočasného nástroja. Zoznam je verzovaný
    (`operations/terminy.csv`), takže ho vidí aj kolega. Skript ukáže, čo je po termíne, dnes a v najbližších dňoch.

    A/B testy Shoppingu (`operations/shopping-ab-test/<klient>/*.json`) dopĺňa sám, netreba ich zapisovať:
      - test bez dátumu začiatku (návrh uložený, `start` chýba) → „zapísať začiatok“ 2 dni po vytvorení návrhu,
      - test so začiatkom → „vyhodnotiť“ deň po konci plánovaného okna.

    Výpis je súčasťou dennej kontroly (sekcia „Termíny“ v latest.md, notifikácia pri termíne dnes alebo po termíne)
    a weekly checku. Skript nič nemení v účtoch; zapisuje len do `operations/terminy.csv` (príkazy add a done).

POUŽITIE
    python3 scripts/terminy.py                         # po termíne, dnes a najbližších 7 dní, všetci klienti
    python3 scripts/terminy.py --client svetloshop --days 30
    python3 scripts/terminy.py --all                   # aj vybavené a zrušené
    python3 scripts/terminy.py add --date 2026-11-01 --client klimaservis --what "Meranie QS po 14 dňoch" \\
        --how "python3 scripts/quality_score.py --client klimaservis --measure 2026-10-18" --source "clients/klimaservis/log.md 2026-10-19"
    python3 scripts/terminy.py done --id klimaservis-2026-11-01-meranie-qs --note "QS 1 → 3"

    Kedy zapisovať (CLAUDE.md): vždy, keď sa v logu klienta objaví niečo s dátumom do budúcnosti (vyhodnotiť,
    zmeniť od, overiť po). Po vybavení `done` s poznámkou; výsledok patrí do logu klienta.

STĹPCE operations/terminy.csv (oddeľovač ;)
    id;datum;klient;co;ako;zdroj;stav;vybavene
    stav = otvorené | hotové | zrušené; vybavene = dátum a krátka poznámka.
"""

from __future__ import annotations
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import csv
import json
import re
import sys
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TERMS_PATH = ROOT / "operations" / "terminy.csv"
AB_DIR = ROOT / "operations" / "shopping-ab-test"
COLS = ["id", "datum", "klient", "co", "ako", "zdroj", "stav", "vybavene"]
OPEN = "otvorené"
AB_START_GRACE = 2        # dni po uložení návrhu, keď už má byť začiatok testu zapísaný


def slug(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:40]


def read_terms(path: Path = TERMS_PATH) -> list[dict]:
    if not path.exists():
        return []
    with open(path, encoding="utf-8-sig", newline="") as f:
        return [dict(r) for r in csv.DictReader(f, delimiter=";")]


def write_terms(rows: list[dict], path: Path = TERMS_PATH) -> None:
    rows = sorted(rows, key=lambda r: (r["datum"], r["klient"], r["id"]))
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS, delimiter=";", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    tmp.replace(path)


def ab_test_terms(ab_dir: Path = AB_DIR) -> list[dict]:
    """Termíny z návrhov A/B testov: chýbajúci začiatok alebo vyhodnotenie po konci okna."""
    out = []
    for p in sorted(ab_dir.glob("*/*.json")):
        try:
            t = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(t, dict) or "test" not in t or t.get("evaluated"):
            continue
        client, test = t.get("client") or p.parent.name, t["test"]
        rel = str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p)
        if not t.get("start"):
            created = date.fromisoformat(t.get("created") or date.today().isoformat())
            out.append({"id": f"ab-{client}-{test}-start", "datum": (created + timedelta(days=AB_START_GRACE)).isoformat(),
                        "klient": client, "co": f"A/B test `{test}` nemá zapísaný začiatok: over v Ads, odkedy sa "
                        f"zobrazujú nové titulky, a zapíš ho", "ako": f"python3 scripts/shopping_ab_test.py start "
                        f"--client {client} --test {test} --date <prvý deň>", "zdroj": rel, "stav": OPEN, "vybavene": ""})
        else:
            end = date.fromisoformat(t["start"]) + timedelta(days=int(t.get("length") or 28) - 1)
            out.append({"id": f"ab-{client}-{test}-evaluate", "datum": (end + timedelta(days=1)).isoformat(),
                        "klient": client, "co": f"A/B test `{test}`: koniec okna {end.strftime('%-d. %-m.')}, vyhodnotiť "
                        f"(pri oneskorených konverziách radšej o pár dní neskôr)", "ako": f"/shopping-ab-test {client} "
                        f"(python3 scripts/shopping_ab_test.py evaluate --client {client} --test {test})",
                        "zdroj": rel, "stav": OPEN, "vybavene": ""})
    return out


def due(rows: list[dict], today: date, days: int, client: str | None = None) -> dict[str, list[dict]]:
    """Otvorené termíny rozdelené na po termíne, dnes a najbližších `days` dní (bez dátumu nič neprepadne)."""
    out = {"po_termine": [], "dnes": [], "coskoro": []}
    for r in rows:
        if r.get("stav", OPEN) != OPEN or (client and r["klient"] not in (client, "všetci")):
            continue
        try:
            d = date.fromisoformat(r["datum"])
        except ValueError:
            continue
        if d < today:
            out["po_termine"].append(r)
        elif d == today:
            out["dnes"].append(r)
        elif d <= today + timedelta(days=days):
            out["coskoro"].append(r)
    for k in out:
        out[k].sort(key=lambda r: (r["datum"], r["klient"]))
    return out


def all_terms(client: str | None = None) -> list[dict]:
    rows = read_terms() + ab_test_terms()
    return [r for r in rows if not client or r["klient"] in (client, "všetci")]


def render(groups: dict[str, list[dict]], today: date, heading: str = "## Termíny") -> str:
    """Markdown sekcia; prázdny reťazec, keď nič nie je po termíne, dnes ani čoskoro."""
    if not any(groups.values()):
        return ""
    lines = [heading, ""]
    labels = {"po_termine": "⛔ Po termíne", "dnes": "📌 Dnes", "coskoro": "Najbližšie dni"}
    for key, label in labels.items():
        if not groups[key]:
            continue
        lines.append(f"**{label}**\n")
        for r in groups[key]:
            d = date.fromisoformat(r["datum"])
            late = f" (o {(today - d).days} d)" if key == "po_termine" else ""
            how = f" · `{r['ako']}`" if r.get("ako") and not r["ako"].startswith("/") else (f" · {r['ako']}" if r.get("ako") else "")
            lines.append(f"- {d.strftime('%-d. %-m.')}{late} · **{r['klient']}**: {r['co']}{how}")
        lines.append("")
    return "\n".join(lines)


def daily_section(today: date, client: str | None = None, days: int = 3) -> tuple[str, int]:
    """Pre dennú kontrolu: (markdown, počet termínov dnes a po termíne). Chyba v zozname dennú kontrolu nezastaví."""
    groups = due(all_terms(client), today, days, client)
    return render(groups, today), len(groups["po_termine"]) + len(groups["dnes"])


def cmd_list(args) -> int:
    today = date.fromisoformat(args.today) if args.today else date.today()
    rows = all_terms(args.client)
    if args.all:
        print("| Dátum | Klient | Čo | Stav | Vybavené |\n|---|---|---|---|---|")
        for r in sorted(rows, key=lambda r: r["datum"]):
            print(f"| {r['datum']} | {r['klient']} | {r['co']} | {r.get('stav', OPEN)} | {r.get('vybavene', '')} |")
        return 0
    text = render(due(rows, today, args.days, args.client), today, f"# Termíny — {today.strftime('%-d. %-m. %Y')}")
    print(text or f"Nič po termíne, dnes ani v najbližších {args.days} dňoch.")
    later = [r for r in rows if r.get("stav", OPEN) == OPEN and r["datum"] > (today + timedelta(days=args.days)).isoformat()]
    if later:
        print(f"\nĎalej otvorených: {len(later)} (najbližší {min(r['datum'] for r in later)}; `--days 60` ich ukáže).")
    return 0


def upsert_review(client: str, key: str, day: date, what: str, how: str, source: str, today: date,
                  path: Path | None = None) -> dict:
    """Kontrola po nahratej zmene; `key` = kampaň alebo zoznam, ktorého sa týka. Keď pre ten istý kľúč už čaká
    kontrola, ktorá ešte neprišla na rad, doplní sa do nej a platí neskorší dátum (čaká sa od poslednej zmeny).
    Termín po termíne sa nemení, aby sa neodkladal donekonečna. Vracia riadok a či vznikol nový."""
    path = path or TERMS_PATH
    rows = read_terms(path)
    prefix = f"zmena-{client}-{slug(key)}-"
    for r in rows:
        if r["id"].startswith(prefix) and r["stav"] == OPEN and r["datum"] > today.isoformat():
            if what not in r["co"]:
                r["co"] = f"{r['co']}; potom {today.strftime('%-d. %-m.')} {what}"[:700]
            r["datum"], r["ako"] = max(r["datum"], day.isoformat()), how
            write_terms(rows, path)
            return {"datum": r["datum"], "co": r["co"], "novy": False}
    rid, n = prefix + today.isoformat(), 2
    while any(r["id"] == rid for r in rows):
        rid, n = f"{prefix}{today.isoformat()}-{n}", n + 1
    row = {"id": rid, "datum": day.isoformat(), "klient": client, "co": f"Kontrola po zmene {today.strftime('%-d. %-m.')}: {what}"[:700],
           "ako": how, "zdroj": source, "stav": OPEN, "vybavene": ""}
    write_terms(rows + [row], path)
    return {"datum": row["datum"], "co": row["co"], "novy": True}


def cmd_add(args) -> int:
    rows = read_terms()
    date.fromisoformat(args.date)
    rid = args.id or f"{args.client}-{args.date}-{slug(args.what)}"
    if any(r["id"] == rid for r in rows):
        print(f"Termín {rid} už existuje.")
        return 1
    rows.append({"id": rid, "datum": args.date, "klient": args.client, "co": args.what, "ako": args.how or "",
                 "zdroj": args.source or "", "stav": OPEN, "vybavene": ""})
    write_terms(rows)
    print(f"Pridané: {rid}")
    return 0


def cmd_done(args) -> int:
    rows = read_terms()
    for r in rows:
        if r["id"] == args.id:
            r["stav"] = "zrušené" if args.cancel else "hotové"
            r["vybavene"] = f"{date.today().isoformat()} {args.note or ''}".strip()
            write_terms(rows)
            print(f"{r['stav'].capitalize()}: {args.id}")
            return 0
    print(f"Termín {args.id} v {TERMS_PATH.relative_to(ROOT)} nie je (A/B testy sa uzatvárajú v ich návrhu).")
    return 1


def main() -> int:
    ap = argparse.ArgumentParser(description="Termíny rozbehnutých vecí (operations/terminy.csv + A/B testy)")
    ap.add_argument("--client")
    ap.add_argument("--days", type=int, default=7, help="koľko dní dopredu ukázať (default 7)")
    ap.add_argument("--all", action="store_true", help="všetky termíny vrátane vybavených")
    ap.add_argument("--today", help=argparse.SUPPRESS)
    sub = ap.add_subparsers(dest="cmd")
    a = sub.add_parser("add", help="pridať termín")
    a.add_argument("--date", required=True)
    a.add_argument("--client", required=True)
    a.add_argument("--what", required=True)
    a.add_argument("--how")
    a.add_argument("--source")
    a.add_argument("--id")
    d = sub.add_parser("done", help="označiť termín ako vybavený")
    d.add_argument("--id", required=True)
    d.add_argument("--note")
    d.add_argument("--cancel", action="store_true", help="zrušený namiesto vybavený")
    args = ap.parse_args()
    if args.cmd == "add":
        return cmd_add(args)
    if args.cmd == "done":
        return cmd_done(args)
    return cmd_list(args)


if __name__ == "__main__":
    sys.exit(main())
