#!/usr/bin/env python3
"""Úplný zámok verzií Python balíkov nástroja: requirements.txt → requirements.lock.

Prečo (19. 11. 2026): `requirements.txt` pripína len balíky, ktoré nástroj používa priamo. Ich závislosti
(grpcio, protobuf, proto-plus…) by sa pri novej inštalácii stiahli v práve najnovšej verzii, takže dve inštalácie
v rôznych dňoch by neboli rovnaké. `requirements.lock` pripína celý strom závislostí presne tak, ako je overený
v `.venv` (testy prešli, skripty bežia). Inštaluje sa z neho:

    python3 -m venv .venv && .venv/bin/pip install -r requirements.lock

Postup pri zmene balíka:
    1. uprav verziu v requirements.txt (alebo pridaj nový balík, ktorý skript importuje priamo),
    2. .venv/bin/pip install -r requirements.txt
    3. spusti testy (.venv/bin/python -m unittest discover -s tests) a dotknuté skripty,
    4. .venv/bin/python scripts/lock_requirements.py        (prepíše requirements.lock)
    5. commitni oba súbory spolu. Pre-commit hook pri zmene jedného z nich spustí --check.

Použitie:
    .venv/bin/python scripts/lock_requirements.py            vygeneruje requirements.lock z .venv
    .venv/bin/python scripts/lock_requirements.py --check    overí, že zámok sedí s requirements.txt a .venv

Zámok obsahuje len balíky, ktoré naozaj potrebujú priame závislosti (nie všetko, čo je náhodou v .venv,
napr. git-filter-repo). Voliteľné „extras“ sa nepočítajú. Závislosť s podmienkou na inú platformu alebo
verziu Pythonu (napr. len Windows) v .venv nie je a do zámku sa nedostane; skript ju vypíše, aby sa vedelo,
kde pip pri inštalácii vyberie verziu sám. Nič nezapisuje mimo requirements.lock, na sieť nesiaha.

- 2026-11-19: prvá verzia.
"""

from __future__ import annotations
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import platform
import re
import sys
from datetime import date
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REQUIREMENTS = ROOT / "requirements.txt"
LOCK = ROOT / "requirements.lock"

try:                                    # pip je v každom .venv; samostatný `packaging` tam byť nemusí
    from packaging.markers import Marker
    from packaging.requirements import Requirement
except ImportError:                     # pragma: no cover - závisí od prostredia
    from pip._vendor.packaging.markers import Marker  # type: ignore
    from pip._vendor.packaging.requirements import Requirement  # type: ignore


def norm(name: str) -> str:
    """Názov balíka podľa PEP 503 (PyYAML = pyyaml, pyasn1_modules = pyasn1-modules)."""
    return re.sub(r"[-_.]+", "-", name).lower()


def parse_pins(path: Path) -> dict[str, tuple[str, str]]:
    """{normalizovaný názov: (názov ako v súbore, verzia)} pre riadky `balík==verzia`."""
    pins: dict[str, tuple[str, str]] = {}
    if not path.exists():
        return pins
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\s*([A-Za-z0-9_.\-]+)\s*==\s*([^\s#;]+)", line)
        if m:
            pins[norm(m.group(1))] = (m.group(1), m.group(2))
    return pins


def marker_applies(marker: str | None, env: dict | None = None) -> tuple[bool, bool]:
    """(platí tu, je to voliteľný extra). Extra sa nepočíta nikdy, ostatné podmienky podľa prostredia."""
    if not marker:
        return True, False
    if "extra" in marker:
        try:
            if not Marker(marker).evaluate({**(env or {}), "extra": ""}):
                return False, True
        except Exception:
            return False, True
    return bool(Marker(marker).evaluate(env)), False


def closure(direct: list[str], requires, version, env: dict | None = None):
    """Všetky balíky potrebné pre `direct` (BFS cez metadáta). Vracia (zámok, preskočené pre inú platformu).

    requires(name) -> zoznam požiadaviek ako v metadátach, version(name) -> verzia alebo None.
    Funkcie sa podávajú zvonka, aby sa dalo testovať na modelových metadátach.
    """
    locked: dict[str, tuple[str, str]] = {}
    other_platform: set[str] = set()
    queue = list(direct)
    while queue:
        name = queue.pop(0)
        key = norm(name)
        if key in locked:
            continue
        ver = version(name)
        if ver is None:
            raise SystemExit(f"Balík {name} nie je v .venv nainštalovaný. Spusti: "
                             f".venv/bin/pip install -r requirements.txt")
        locked[key] = (name, ver)
        for raw in requires(name) or []:
            req = Requirement(raw)
            applies, is_extra = marker_applies(str(req.marker) if req.marker else None, env)
            if is_extra:
                continue
            if not applies:
                other_platform.add((norm(req.name), f"{req.name} ({req.marker})"))
                continue
            if norm(req.name) not in locked:
                queue.append(req.name)
    # balík zamknutý cez inú, platnú podmienku nie je „len pre inú platformu“
    return locked, sorted(label for key, label in other_platform if key not in locked)


def _meta_version(name: str) -> str | None:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None


def _meta_name(name: str) -> str:
    try:
        return metadata.metadata(name)["Name"]
    except metadata.PackageNotFoundError:
        return name


def render(locked: dict[str, tuple[str, str]], direct: set[str], other_platform: list[str]) -> str:
    py = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    lines = [
        "# Úplný zámok verzií (priame závislosti z requirements.txt + všetko, čo potrebujú).",
        "# GENEROVANÝ SÚBOR, needitovať ručne: .venv/bin/python scripts/lock_requirements.py",
        "# Inštalácia: python3 -m venv .venv && .venv/bin/pip install -r requirements.lock",
        f"# Overené: {date.today().isoformat()}, Python {py}, {platform.system()} {platform.machine()}.",
    ]
    if other_platform:
        lines.append("# Len pre inú platformu/verziu Pythonu (pip vyberie verziu sám): " + ", ".join(other_platform))
    lines.append("")
    for key in sorted(locked):
        name, ver = locked[key]
        tag = "" if key not in direct else "    # priama závislosť"
        lines.append(f"{_meta_name(name)}=={ver}{tag}")
    return "\n".join(lines) + "\n"


def check_direct_matches(req_pins: dict, lock_pins: dict) -> list[str]:
    """Priame piny z requirements.txt, ktoré v zámku chýbajú alebo majú inú verziu."""
    out = []
    for key, (name, ver) in sorted(req_pins.items()):
        if key not in lock_pins:
            out.append(f"{name}: v requirements.lock chýba")
        elif lock_pins[key][1] != ver:
            out.append(f"{name}: requirements.txt {ver}, requirements.lock {lock_pins[key][1]}")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Zámok verzií Python balíkov (requirements.lock)")
    ap.add_argument("--check", action="store_true", help="len overiť, nič nezapisovať")
    args = ap.parse_args()

    req = parse_pins(REQUIREMENTS)
    if not req:
        print("requirements.txt nemá žiadne piny `balík==verzia`.", file=sys.stderr)
        return 1

    # .venv musí mať presne verzie z requirements.txt, inak by zámok popisoval iný stav, než je zadaný
    stale = [f"{n}: v .venv {_meta_version(n) or 'chýba'}, zadané {v}"
             for n, v in req.values() if _meta_version(n) != v]
    if stale:
        print("V .venv nie sú verzie z requirements.txt (" + "; ".join(stale) + ").\n"
              "Najprv: .venv/bin/pip install -r requirements.txt", file=sys.stderr)
        return 1

    locked, other = closure([n for n, _ in req.values()], metadata.requires, _meta_version)
    text = render(locked, set(req), other)

    if args.check:
        problems = check_direct_matches(req, parse_pins(LOCK))
        current = parse_pins(LOCK)
        want = {k: v for k, (_, v) in locked.items()}
        have = {k: v for k, (_, v) in current.items()}
        if want != have:
            diff = sorted(set(want.items()) ^ set(have.items()))
            problems.append("zámok nesedí so stromom závislostí v .venv: " + ", ".join(f"{k}=={v}" for k, v in diff))
        if problems:
            print("requirements.lock nie je aktuálny:\n- " + "\n- ".join(problems) +
                  "\nOprava: .venv/bin/python scripts/lock_requirements.py", file=sys.stderr)
            return 1
        print(f"requirements.lock je aktuálny ({len(locked)} balíkov).")
        return 0

    LOCK.write_text(text, encoding="utf-8")
    print(f"Zapísané {LOCK.name}: {len(locked)} balíkov ({len(req)} priamych).")
    if other:
        print("Len pre inú platformu/verziu Pythonu, bez pinu: " + ", ".join(other))
    return 0


if __name__ == "__main__":
    sys.exit(main())
