"""Regresné testy poistky prostredia (scripts/venv_guard.py, 19. 11. 2026).

Prípad z praxe: `source ~/.zshrc` dal Homebrew Python (google-ads 31.0.0) v PATH pred `.venv`
(google-ads 35.1.0) a `python3 scripts/shopping_query_product.py` spadol na chýbajúci developer token.
Poistka má taký beh preniesť do `.venv`, nič nerobiť pri importe z testov a nezacykliť sa pri rozbitom `.venv`.
Testy bežia bez sieťových volaní; posledný spustí skutočný podproces cez iný Python, ak je k dispozícii.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import venv_guard as vg  # noqa: E402


class DecideTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.scripts = self.tmp / "scripts"
        self.venv = self.tmp / ".venv"
        (self.venv / "bin").mkdir(parents=True)
        self.scripts.mkdir()
        self.py = self.venv / "bin" / "python"
        self.py.write_text("")
        self.main = str(self.scripts / "shopping_query_product.py")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def d(self, prefix, main, py, env=None):
        return vg.decide(str(prefix), main, py, env or {}, scripts_dir=self.scripts, venv_dir=self.venv)

    def test_homebrew_python_with_venv_reexecs(self):
        self.assertEqual(self.d("/opt/homebrew/opt/python@3.13/Frameworks/Python.framework/Versions/3.13",
                                self.main, self.py), "reexec")

    def test_running_in_venv_is_ok(self):
        self.assertEqual(self.d(self.venv, self.main, self.py), "ok")

    def test_import_from_tests_is_skipped(self):
        self.assertEqual(self.d("/usr", str(self.tmp / "tests" / "test_x.py"), self.py), "skip")
        self.assertEqual(self.d("/usr", None, self.py), "skip")      # python -c / interaktívne

    def test_missing_venv(self):
        self.assertEqual(self.d("/usr", self.main, None), "missing")

    def test_no_loop_after_reexec(self):
        self.assertEqual(self.d("/usr", self.main, self.py, {vg.REEXEC_FLAG: "1"}), "loop")

    def test_windows_layout(self):
        shutil.rmtree(self.venv / "bin")
        (self.venv / "Scripts").mkdir()
        (self.venv / "Scripts" / "python.exe").write_text("")
        self.assertEqual(vg.venv_python(self.venv), self.venv / "Scripts" / "python.exe")


class RequirementsTest(unittest.TestCase):
    def test_parse_and_mismatch(self):
        with tempfile.TemporaryDirectory() as t:
            req = Path(t) / "requirements.txt"
            req.write_text("# komentár\ngoogle-ads==35.1.0\nGoogle-Auth == 2.56.2  # pin\nreportlab>=5\npyasn1_modules==0.4.2\n")
            pins = vg.parse_requirements(req)
        self.assertEqual(pins, {"google-ads": "35.1.0", "google-auth": "2.56.2", "pyasn1-modules": "0.4.2"})
        bad = vg.requirement_mismatches(pins, {"google-ads": "31.0.0", "google-auth": "2.56.2", "pyasn1-modules": "0.4.2"})
        self.assertEqual(bad, ["google-ads: je 31.0.0, má byť 35.1.0"])
        self.assertEqual(vg.requirement_mismatches(pins, {"google-auth": "2.56.2", "pyasn1-modules": "0.4.2"}),
                         ["google-ads: chýba, má byť 35.1.0"])

    def test_repo_lock_is_checked_as_whole_tree(self):
        pins = vg.parse_requirements()               # zámok, ak existuje
        self.assertIn("google-ads", pins)
        self.assertIn("grpcio", pins)                # nepriama závislosť: kontroluje sa celý strom


class AllEntryScriptsGuardedTest(unittest.TestCase):
    """Každý spúšťaný skript v scripts/ musí mať poistku pred prvým importom Google knižníc."""

    def test_guard_before_other_imports(self):
        missing = []
        for p in sorted((ROOT / "scripts").glob("*.py")):
            if p.name == "venv_guard.py":
                continue
            s = p.read_text(encoding="utf-8")
            if "__main__" not in s:
                continue
            lines = [ln for ln in s.splitlines() if ln.startswith(("import ", "from "))
                     and not ln.startswith("from __future__")]
            if not lines or not lines[0].startswith("import venv_guard"):
                missing.append(p.name)
        self.assertEqual(missing, [], "chýba `import venv_guard` ako prvý import")


class ReexecIntegrationTest(unittest.TestCase):
    """Skript spustený iným Pythonom skončí v .venv (skutočný podproces)."""

    def test_foreign_python_ends_in_venv(self):
        venv_py = vg.venv_python()
        if venv_py is None:
            self.skipTest("repozitár nemá .venv")
        foreign = next((c for c in ("/usr/bin/python3", "/opt/homebrew/bin/python3", shutil.which("python3"))
                        if c and Path(c).exists() and not vg._same(
                            subprocess.run([c, "-c", "import sys;print(sys.prefix)"], capture_output=True,
                                           text=True).stdout.strip(), vg.VENV_DIR)), None)
        if foreign is None:
            self.skipTest("iný Python než .venv nie je k dispozícii")
        env = {k: v for k, v in os.environ.items() if k != vg.REEXEC_FLAG}
        out = subprocess.run([foreign, str(ROOT / "scripts" / "terminy.py"), "--help"],
                             capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertNotIn("[venv_guard] chýba", out.stderr)


if __name__ == "__main__":
    unittest.main()
