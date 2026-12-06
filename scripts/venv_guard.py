"""Poistka prostredia: každý skript nástroja beží v Pythone z `.venv` repozitára.

Prečo (19. 11. 2026): `python3` v termináli môže byť iný Python, než pre ktorý sú balíky nástroja (napr. Homebrew
Python, ktorý `~/.zshrc` dáva v PATH pred `.venv`). Ten mal `google-ads` 31.0.0, ktorý bez developer tokenu
(Google ho 9. 9. 2026 ukončil) spadne na `ValueError: A required field ... developer_token`. Launchd volá
`.venv/bin/python` natvrdo, ručné behy a príkazy v dokumentácii (`python3 scripts/...`) nie.

Použitie: v každom spúšťanom skripte v `scripts/` ako prvý import (po `from __future__ import ...`):

    import venv_guard  # noqa: F401  (spustí skript cez .venv, scripts/venv_guard.py)

Čo robí pri importe:
- Skript beží v `.venv` → nič, len pri nesúlade verzií so zámkom `requirements.lock` (celý strom závislostí)
  vypíše na stderr upozornenie.
- Skript beží v inom Pythone a `.venv` existuje → spustí ten istý skript s tými istými argumentmi znova cez
  `.venv` (os.execve: rovnaký proces, stdin/stdout, pracovný priečinok aj premenné prostredia ostávajú).
- `.venv` chýba → upozornenie s návodom na založenie a skript pokračuje (časti bez Google knižníc fungujú).
- Modul importovaný z testov alebo iného kódu (hlavný súbor nie je v `scripts/`) → nič; testy sa spúšťajú
  cez `.venv/bin/python -m unittest`.
- Poistka proti slučke: ak opätovné spustenie neskončilo v `.venv` (rozbitý `.venv`), vypíše upozornenie
  a pokračuje, znova sa nespúšťa.

Nič nezapisuje a nesiaha na sieť. Testy: tests/test_venv_guard.py.

- 2026-11-19: prvá verzia.
- 2026-11-19: kontrola verzií podľa requirements.lock (celý strom), názvy balíkov podľa PEP 503.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
ROOT = SCRIPTS_DIR.parent
VENV_DIR = ROOT / ".venv"
REQUIREMENTS = ROOT / "requirements.txt"
LOCK = ROOT / "requirements.lock"            # úplný strom verzií (scripts/lock_requirements.py)
REEXEC_FLAG = "PPC_TOOL_VENV_REEXEC"   # nastaví sa len pre opätovne spustený proces
SETUP_HINT = "python3 -m venv .venv && .venv/bin/pip install -r requirements.lock"


def venv_python(venv_dir: Path = VENV_DIR) -> Path | None:
    """Interpreter v .venv (macOS/Linux `bin/python`, Windows `Scripts/python.exe`), ak existuje."""
    for rel in ("bin/python", "Scripts/python.exe"):
        candidate = venv_dir / rel
        if candidate.exists():
            return candidate
    return None


def _same(a: Path | str | None, b: Path | str | None) -> bool:
    if a is None or b is None:
        return False
    try:
        return Path(a).resolve() == Path(b).resolve()
    except OSError:
        return False


def decide(prefix: str, main_file: str | None, venv_py: Path | None, env: dict,
           scripts_dir: Path = SCRIPTS_DIR, venv_dir: Path = VENV_DIR) -> str:
    """Čo urobiť: 'skip' | 'ok' | 'reexec' | 'missing' | 'loop'. Čistá funkcia kvôli testom."""
    if not main_file or not _same(Path(main_file).parent, scripts_dir):
        return "skip"                      # import z testov / iného kódu, nie spustený skript nástroja
    if _same(prefix, venv_dir):
        return "ok"
    if env.get(REEXEC_FLAG):
        return "loop"                      # už sme raz preskočili a stále nie sme v .venv
    if venv_py is None:
        return "missing"
    return "reexec"


def parse_requirements(path: Path | None = None) -> dict[str, str]:
    """Pripnuté verzie `balík==verzia` zo zámku (inak z requirements.txt); komentáre a iné tvary preskočí."""
    if path is None:
        path = LOCK if LOCK.exists() else REQUIREMENTS
    pins: dict[str, str] = {}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return pins
    for line in lines:
        m = re.match(r"^\s*([A-Za-z0-9_.\-]+)\s*==\s*([^\s#;]+)", line)
        if m:
            pins[re.sub(r"[-_.]+", "-", m.group(1)).lower()] = m.group(2)
    return pins


def requirement_mismatches(pins: dict[str, str], installed: dict[str, str | None]) -> list[str]:
    """Zoznam `balík: je X, má byť Y` pre balíky, ktoré chýbajú alebo majú inú verziu."""
    out = []
    for name, want in sorted(pins.items()):
        have = installed.get(name)
        if have != want:
            out.append(f"{name}: {'chýba' if have is None else 'je ' + have}, má byť {want}")
    return out


def _installed_versions(names) -> dict[str, str | None]:
    from importlib import metadata
    result: dict[str, str | None] = {}
    for name in names:
        try:
            result[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            result[name] = None
    return result


def _warn(msg: str) -> None:
    print(f"[venv_guard] {msg}", file=sys.stderr)


def check_requirements() -> None:
    pins = parse_requirements()
    if not pins:
        return
    bad = requirement_mismatches(pins, _installed_versions(pins))
    if bad:
        _warn("balíky nesedia s requirements.lock (" + "; ".join(bad) + "). Oprava: "
              f"{venv_python() or '.venv/bin/python'} -m pip install -r requirements.lock")


def ensure() -> None:
    main = sys.modules.get("__main__")
    main_file = getattr(main, "__file__", None)
    py = venv_python()
    action = decide(sys.prefix, main_file, py, os.environ)

    if action == "skip":
        return
    if action == "ok":
        os.environ.pop(REEXEC_FLAG, None)   # podprocesy nech sa rozhodujú samy
        check_requirements()
        return
    if action == "loop":
        os.environ.pop(REEXEC_FLAG, None)
        _warn(f"opätovné spustenie cez .venv neskončilo v .venv (beží {sys.executable}). "
              f".venv je asi poškodený, založ ho znova: {SETUP_HINT}")
        check_requirements()
        return
    if action == "missing":
        _warn(f"chýba .venv v {ROOT}; skript beží v {sys.executable} a časti s Google Ads/GA4 môžu zlyhať. "
              f"Založenie: {SETUP_HINT}")
        check_requirements()
        return

    # reexec: ten istý skript a argumenty, len iný interpreter
    argv = [str(py), str(Path(main_file).resolve()), *sys.argv[1:]]
    env = dict(os.environ)
    env[REEXEC_FLAG] = "1"
    sys.stdout.flush()
    sys.stderr.flush()
    if os.name == "nt":                     # Windows nemá skutočný exec, spustí podproces a vráti jeho kód
        sys.exit(subprocess.call(argv, env=env))
    os.execve(str(py), argv, env)


ensure()
