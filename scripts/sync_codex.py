#!/usr/bin/env python3
"""
Synchronizácia Codex kópie pracovného priestoru z Claude verzie.

Účel:
    Ten istý pracovný priestor používa Claude Code (CLAUDE.md, .claude/skills/) aj Codex
    (AGENTS.md, .agents/skills/). Zdrojom pravdy je VŽDY Claude verzia. Tento skript z nej
    vygeneruje Codex kópiu, aby sa obe verzie nerozchádzali (v 09/2026 sa rozišli
    o dva mesiace úprav — DSA, pinning RSA, creatives, git, denná kontrola…).

Čo robí:
    - CLAUDE.md             → AGENTS.md
    - .claude/skills/*/     → .agents/skills/*/  (celé priečinky, nie len SKILL.md)
    - pri kopírovaní nahradí len pomenovanie agenta a odkazy medzi verziami:
        "Claude Code" / "Claude" (ako meno agenta) → "Codex"
        CLAUDE.md ↔ AGENTS.md, .claude/skills/ → .agents/skills/
      Cesty, ktoré existujú len raz (.claude/commands/, ~/.claude/credentials/,
      repozitár nástroja), NEMENÍ.
    - text medzi značkami <!-- sync:verbatim --> a <!-- /sync:verbatim --> skopíruje doslova,
      bez prepisu názvov (značky v kópii nezostanú). Je to pre vety, ktoré hovoria o oboch
      verziách naraz: prepis by v nich zamenil zdroj a kópiu.
    - do AGENTS.md pridá úvodnú poznámku pre Codex (commandy = súbory na prečítanie).

Použitie:
    python3 scripts/sync_codex.py           # vygeneruje Codex kópiu
    python3 scripts/sync_codex.py --check   # len overí, či je kópia aktuálna (exit 1 = rozdiel)

Kedy spúšťať:
    Po každej úprave CLAUDE.md alebo skillu v .claude/skills/ (pred commitom).
    Codex kópiu nikdy neupravuj ručne — zmeny sa pri ďalšom behu prepíšu.
"""

import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)
import argparse
import filecmp
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC_SKILLS = ROOT / ".claude" / "skills"
DST_SKILLS = ROOT / ".agents" / "skills"
TEXT_SUFFIXES = {".md", ".txt", ".csv", ".json", ".yaml", ".yml", ".py", ".js", ".html"}

AGENTS_HEADER = """> **Poznámka pre Codex:** tento súbor sa generuje z `CLAUDE.md` skriptom `scripts/sync_codex.py` — needituj ho ručne,
> zmeny rob v `CLAUDE.md` a skript spusti znova. Operatívne „commandy" (`ppc-audit`, `weekly-check`, `feed-audit`…)
> sú súbory v `.claude/commands/<nazov>.md`: keď ťa používateľ požiada o daný úkon, prečítaj príslušný súbor a postupuj
> podľa neho (`$ARGUMENTS` = účet alebo klient, ktorého používateľ uviedol). Skilly na tvorbu kampaní sú v `.agents/skills/`.

"""


VERBATIM = re.compile(r"<!-- sync:verbatim -->(.*?)<!-- /sync:verbatim -->", re.DOTALL)


def to_codex(text: str) -> str:
    """Prepíše pomenovanie agenta a odkazy medzi verziami, cesty nechá. Úseky medzi značkami
    sync:verbatim skopíruje doslova."""
    parts = VERBATIM.split(text)   # párne indexy = bežný text, nepárne = doslovné úseky
    return "".join(part if i % 2 else translate(part) for i, part in enumerate(parts))


def translate(text: str) -> str:
    text = text.replace("CLAUDE.md", "\x00AGENTS\x00").replace("AGENTS.md", "CLAUDE.md")
    text = text.replace("\x00AGENTS\x00", "AGENTS.md")
    text = text.replace(".claude/skills/", ".agents/skills/")
    text = re.sub(r"\bClaude Code\b", "Codex", text)
    # "Claude" ako meno agenta; nie súčasť cesty/identifikátora (.claude, Claude-…)
    text = re.sub(r"(?<![\w./-])Claude(?![\w/-])", "Codex", text)
    return text


def build(out_root: Path) -> None:
    """Vygeneruje Codex kópiu do out_root (AGENTS.md + .agents/skills/)."""
    agents = to_codex((ROOT / "CLAUDE.md").read_text(encoding="utf-8"))
    # hlavičku vlož hneď pod prvý nadpis
    first_nl = agents.index("\n") + 1
    agents = agents[:first_nl] + "\n" + AGENTS_HEADER + agents[first_nl:].lstrip("\n")
    (out_root / "AGENTS.md").write_text(agents, encoding="utf-8")

    dst = out_root / ".agents" / "skills"
    for src in sorted(SRC_SKILLS.rglob("*")):
        if src.is_dir() or src.name == ".DS_Store":
            continue
        target = dst / src.relative_to(SRC_SKILLS)
        target.parent.mkdir(parents=True, exist_ok=True)
        if src.suffix in TEXT_SUFFIXES:
            target.write_text(to_codex(src.read_text(encoding="utf-8")), encoding="utf-8")
        else:
            shutil.copy2(src, target)


def tree_diff(a: Path, b: Path) -> list:
    """Zoznam relatívnych ciest, ktoré sa medzi dvoma stromami líšia."""
    files_a = {p.relative_to(a) for p in a.rglob("*") if p.is_file() and p.name != ".DS_Store"}
    files_b = {p.relative_to(b) for p in b.rglob("*") if p.is_file() and p.name != ".DS_Store"}
    diff = sorted(str(p) for p in files_a ^ files_b)
    diff += sorted(str(p) for p in files_a & files_b if not filecmp.cmp(a / p, b / p, shallow=False))
    return diff


def main() -> int:
    ap = argparse.ArgumentParser(description="Synchronizácia Codex kópie z Claude verzie.")
    ap.add_argument("--check", action="store_true", help="len overiť, nič nezapisovať")
    args = ap.parse_args()

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        build(tmp)
        diffs = tree_diff(tmp / ".agents" / "skills", DST_SKILLS) if DST_SKILLS.exists() else ["(.agents/skills chýba)"]
        agents_path = ROOT / "AGENTS.md"
        if not agents_path.exists() or not filecmp.cmp(tmp / "AGENTS.md", agents_path, shallow=False):
            diffs.insert(0, "AGENTS.md")

        if args.check:
            if diffs:
                print("Codex kópia NIE JE aktuálna:\n  " + "\n  ".join(diffs))
                print("Spusti: python3 scripts/sync_codex.py")
                return 1
            print("Codex kópia je aktuálna.")
            return 0

        if DST_SKILLS.exists():
            shutil.rmtree(DST_SKILLS)
        shutil.copytree(tmp / ".agents" / "skills", DST_SKILLS)
        shutil.copy2(tmp / "AGENTS.md", agents_path)
        print(f"Synchronizované ({len(diffs)} zmenených súborov):\n  " + "\n  ".join(diffs) if diffs else "Bez zmien.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
