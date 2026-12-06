"""Regresné testy zámku verzií (scripts/lock_requirements.py, 19. 11. 2026).

Zámok má obsahovať celý strom závislostí priamych balíkov, bez voliteľných extras a bez balíkov, ktoré sú
v .venv náhodou (git-filter-repo). Podmienky na inú verziu Pythonu sa nemajú hlásiť ako „inú platformu“, keď
je balík zamknutý cez inú podmienku (grpcio má pin pre <3.14 aj >=3.14). Bez API a bez siete.
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import lock_requirements as lr  # noqa: E402

META = {
    "google-ads": ["grpcio<2,>=1.59.0", 'grpcio<2,>=1.75.1; python_version >= "3.14"', "PyYAML<7,>=5.1",
                   'nox>=2025; extra == "tests"'],
    "grpcio": ['typing-extensions>=4.12; python_full_version < "3.11"'],
    "PyYAML": None,
    "reportlab": ["pillow>=9", 'uharfbuzz; extra == "shaping"'],
    "pillow": [],
    "pywin-only": [],
}
VERS = {"google-ads": "35.1.0", "grpcio": "1.83.0", "pyyaml": "6.0.3", "reportlab": "5.0.1",
        "pillow": "12.3.0", "git-filter-repo": "2.47.0"}
ENV = {"python_version": "3.13", "python_full_version": "3.13.13", "sys_platform": "darwin",
       "platform_system": "Darwin", "os_name": "posix", "platform_machine": "arm64",
       "platform_python_implementation": "CPython", "implementation_name": "cpython"}


def req(name):
    return META.get(name) if name in META else META.get({"pyyaml": "PyYAML"}.get(lr.norm(name), name))


def ver(name):
    return VERS.get(lr.norm(name))


class ClosureTest(unittest.TestCase):
    def test_tree_without_extras_and_strays(self):
        locked, other = lr.closure(["google-ads", "reportlab"], req, ver, ENV)
        self.assertEqual(sorted(locked), ["google-ads", "grpcio", "pillow", "pyyaml", "reportlab"])
        self.assertNotIn("git-filter-repo", locked)          # v .venv je, nikto ho nepotrebuje
        self.assertNotIn("nox", locked)                       # extra „tests“
        # grpcio je zamknutý cez platnú podmienku, typing-extensions len pre Python < 3.11
        self.assertEqual(other, ['typing-extensions (python_full_version < "3.11")'])

    def test_missing_package_stops(self):
        with self.assertRaises(SystemExit):
            lr.closure(["neexistuje"], lambda n: [], lambda n: None, ENV)


class PinsTest(unittest.TestCase):
    def test_norm(self):
        self.assertEqual(lr.norm("pyasn1_modules"), "pyasn1-modules")
        self.assertEqual(lr.norm("PyYAML"), "pyyaml")

    def test_direct_mismatch(self):
        req_pins = {"google-ads": ("google-ads", "35.1.0"), "requests": ("requests", "2.34.2")}
        lock_pins = {"google-ads": ("google-ads", "31.0.0")}
        self.assertEqual(lr.check_direct_matches(req_pins, lock_pins),
                         ["google-ads: requirements.txt 35.1.0, requirements.lock 31.0.0",
                          "requests: v requirements.lock chýba"])

    def test_repo_lock_matches_requirements(self):
        """Každý priamy pin z requirements.txt je v requirements.lock v tej istej verzii."""
        self.assertEqual(lr.check_direct_matches(lr.parse_pins(lr.REQUIREMENTS), lr.parse_pins(lr.LOCK)), [])

    def test_direct_imports_are_direct_dependencies(self):
        """Balíky, ktoré skripty importujú samy, musia byť v requirements.txt (nie len ako nepriame)."""
        pins = lr.parse_pins(lr.REQUIREMENTS)
        for name in ("google-ads", "google-api-core", "google-auth", "google-auth-oauthlib",
                     "pyyaml", "reportlab", "requests"):
            self.assertIn(name, pins)


if __name__ == "__main__":
    unittest.main()
