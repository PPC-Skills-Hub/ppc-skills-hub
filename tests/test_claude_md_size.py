"""Veľkosť CLAUDE.md: súbor sa načíta do každého rozhovoru, preto nesmie znova narásť.

Pravidlo (CLAUDE.md, Preferencie, „Kód a skripty“): nová funkcia dostane v CLAUDE.md najviac dva riadky (kedy ju použiť
a odkaz), detail ide do hlavičky skriptu a playbooku. Keď test zlyhá, presuň detail tam, nezvyšuj hranicu bez používateľa.

CHANGELOG
    2026-12-16  Prvá verzia po skrátení CLAUDE.md z 96 kB na 50 kB
.
"""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIMIT_BYTES = 50 * 1024   # dohodnutá hranica


class ClaudeMdSizeTest(unittest.TestCase):
    def test_claude_md_under_limit(self):
        size = (ROOT / "CLAUDE.md").stat().st_size
        self.assertLessEqual(
            size, LIMIT_BYTES,
            f"CLAUDE.md má {size} B, hranica je {LIMIT_BYTES} B. Detail novej funkcie presuň do hlavičky skriptu "
            "alebo playbooku a v CLAUDE.md nechaj najviac dva riadky.")


if __name__ == "__main__":
    unittest.main()
