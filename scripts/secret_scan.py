#!/usr/bin/env python3
"""
Kontrola tajomstiev pred commitom
=================================

ÚČEL
    Repozitár sa denne pushuje na GitHub. Token alebo heslo v commite sa z histórie ťažko odstraňuje a treba ho
    hneď zneplatniť, preto commit zastavíme skôr. Hľadá:
      - tvary známych tajomstiev (refresh a access token Google, client secret, API kľúč Google, súkromný kľúč
        service accountu, tokeny GitHub, Anthropic, OpenAI, Firecrawl, Slack, heslo v URL),
      - presné hodnoty tajných premenných z ~/.zshrc (názov končí na TOKEN, SECRET, PASSWORD alebo _KEY),
      - súbory, ktoré do repozitára nepatria (.env, *.pem, *.p12, *.key, *service-account*.json, client_secret*.json,
        token.json).
    Hodnotu tajomstva nikdy nevypíše, len súbor, riadok a druh.

POUŽITIE
    python3 scripts/secret_scan.py --staged     # pridané riadky v staged zmenách (volá pre-commit hook)
    python3 scripts/secret_scan.py --all        # všetky verzované súbory (jednorazová kontrola)
    python3 scripts/secret_scan.py súbor …      # vybrané súbory

    Falošný nález: na koniec riadku daj komentár `secret-scan: ignore`. Výnimočne `git commit --no-verify`.

NASTAVENIE
    Hook je v operations/git-hooks/pre-commit. Zapína sa raz na každom počítači:
        git config core.hooksPath operations/git-hooks
    Potrebuje len Python 3 bez balíkov (beží aj z VS Code, kde ~/.zshrc nie je načítaný: súbor číta priamo).
"""

from __future__ import annotations
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ZSHRC = Path.home() / ".zshrc"
IGNORE_MARK = "secret-scan: ignore"
MIN_VALUE_LEN = 12          # kratšie hodnoty premenných by hlásili náhodné zhody
MAX_FILE_BYTES = 5_000_000  # pri --all väčšie súbory preskočíme (exporty, obrázky)

PATTERNS = [
    ("refresh token Google", re.compile(r"\b1//0[0-9A-Za-z_\-]{30,}")),
    ("access token Google", re.compile(r"\bya29\.[0-9A-Za-z_\-]{20,}")),
    ("client secret Google", re.compile(r"\bGOCSPX-[0-9A-Za-z_\-]{20,}")),
    ("API kľúč Google", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}")),
    ("súkromný kľúč", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |ENCRYPTED )?PRIVATE KEY-----")),
    ("token GitHub", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36}\b|\bgithub_pat_[A-Za-z0-9_]{50,}")),
    ("API kľúč Anthropic", re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{20,}")),
    ("API kľúč OpenAI", re.compile(r"\bsk-(?!ant-)(?:proj-)?[A-Za-z0-9_\-]{32,}")),
    ("API kľúč Firecrawl", re.compile(r"\bfc-[0-9a-f]{32}\b")),
    ("token Slack", re.compile(r"\bxox[abprs]-[A-Za-z0-9\-]{10,}")),
    ("heslo v URL", re.compile(r"[a-z][a-z0-9+.\-]*://[^/\s:@'\"]+:[^/\s:@'\"]{6,}@")),
]
SECRET_VAR = re.compile(r"(TOKEN|SECRET|PASSWORD|PASSWD|_KEY)$")
# Hodnota ako v shelli: v úvodzovkách celá, bez nich po prvú medzeru
EXPORT_LINE = re.compile(r"""^\s*export\s+([A-Z_][A-Z0-9_]*)=(?:"([^"]*)"|'([^']*)'|(\S*))""")
FORBIDDEN_FILES = re.compile(r"(^|/)(\.env(\..+)?|token\.json|client_secret[^/]*\.json|[^/]*service-account[^/]*\.json"
                             r"|[^/]+\.(pem|p12|key))$")


def known_secret_values(zshrc: Path = ZSHRC, environ: dict | None = None) -> dict[str, str]:
    """{hodnota: názov premennej} tajných premenných z ~/.zshrc a prostredia (len hodnoty od MIN_VALUE_LEN znakov).
    Hodnota s medzerami (heslo aplikácie Gmail „abcd efgh …“) sa hľadá aj bez nich."""
    pairs = []
    try:
        for line in zshrc.read_text(encoding="utf-8", errors="replace").splitlines():
            m = EXPORT_LINE.match(line)
            if m and SECRET_VAR.search(m.group(1)):
                pairs.append((m.group(1), next(g for g in m.groups()[1:] if g is not None)))
    except OSError:
        pass
    pairs += [(n, v) for n, v in (os.environ if environ is None else environ).items() if SECRET_VAR.search(n)]
    found: dict[str, str] = {}
    for name, value in pairs:
        for variant in {value, value.replace(" ", "")}:
            if len(variant) >= MIN_VALUE_LEN:
                found.setdefault(variant, name)
    return found


def scan_line(text: str, values: dict[str, str]) -> list[str]:
    """Druhy tajomstiev na riadku (prázdne, ak nič alebo riadok má značku IGNORE_MARK)."""
    if IGNORE_MARK in text:
        return []
    kinds = [kind for kind, rx in PATTERNS if rx.search(text)]
    kinds += [f"hodnota premennej {name}" for value, name in values.items() if value in text]
    return kinds


def staged_lines(repo: Path) -> list[tuple[str, int, str]]:
    """Pridané riadky v staged zmenách: (súbor, číslo riadku v novej verzii, text)."""
    diff = subprocess.run(["git", "diff", "--cached", "-U0", "--no-color", "--no-ext-diff", "--diff-filter=ACMR"],
                          cwd=repo, capture_output=True, text=True, errors="replace", check=True).stdout
    out, path, lineno = [], None, 0
    for line in diff.splitlines():
        if line.startswith("+++ "):
            path = line[6:] if line.startswith("+++ b/") else None
        elif line.startswith("@@"):
            m = re.search(r"\+(\d+)", line)
            lineno = int(m.group(1)) if m else 0
        elif line.startswith("+") and path:
            out.append((path, lineno, line[1:]))
            lineno += 1
    return out


def file_lines(repo: Path, paths: list[str]) -> list[tuple[str, int, str]]:
    """Riadky vybraných súborov; binárne a príliš veľké preskočí."""
    out = []
    for rel in paths:
        p = repo / rel
        try:
            if not p.is_file() or p.stat().st_size > MAX_FILE_BYTES:
                continue
            raw = p.read_bytes()
        except OSError:
            continue
        if b"\0" in raw[:8192]:
            continue
        for i, line in enumerate(raw.decode("utf-8", errors="replace").splitlines(), 1):
            out.append((rel, i, line))
    return out


def scan(lines: list[tuple[str, int, str]], names: list[str], values: dict[str, str]) -> list[str]:
    """Nálezy ako riadky `súbor:riadok: druh` (bez hodnoty tajomstva)."""
    findings = [f"{name}: súbor tohto typu do repozitára nepatrí" for name in names if FORBIDDEN_FILES.search(name)]
    for path, lineno, text in lines:
        for kind in scan_line(text, values):
            findings.append(f"{path}:{lineno}: {kind}")
    return findings


def git(repo: Path, *args: str) -> list[str]:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True).stdout.splitlines()


def main() -> int:
    parser = argparse.ArgumentParser(description="Kontrola tajomstiev pred commitom")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--staged", action="store_true", help="pridané riadky v staged zmenách (pre-commit hook)")
    mode.add_argument("--all", action="store_true", help="všetky verzované súbory")
    parser.add_argument("files", nargs="*")
    args = parser.parse_args()

    values = known_secret_values()
    if args.all:
        names = git(ROOT, "ls-files")
        lines = file_lines(ROOT, names)
    elif args.files:
        names = args.files
        lines = file_lines(Path.cwd(), names)
    else:
        names = git(ROOT, "diff", "--cached", "--name-only", "--diff-filter=A")
        lines = staged_lines(ROOT)

    findings = scan(lines, names, values)
    if not findings:
        return 0
    print("Kontrola tajomstiev: commit zastavený, v zmenách je niečo, čo vyzerá ako tajomstvo.\n", file=sys.stderr)
    for f in findings:
        print("  " + f, file=sys.stderr)
    print("\nTajomstvo patrí do ~/.zshrc alebo ~/.claude/credentials/, nie do repozitára. Falošný nález: na koniec "
          f"riadku daj komentár `{IGNORE_MARK}`, výnimočne `git commit --no-verify`.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
