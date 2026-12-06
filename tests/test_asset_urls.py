"""Regresné testy kontroly cieľových stránok assetov (scripts/asset_coverage.py, 31. 10. 2026).

HTTP chyba, ochrana proti robotom, presmerovanie na úvod alebo inú doménu, chybový titulok a čítanie titulku.
Web sa nevolá, odpoveď nahrádza falošná session:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import asset_coverage as ac  # noqa: E402

URL = "https://www.notebookbazar.sk/co-su-použite-pocitace"


def res(status=200, final=URL, title="Čo sú použité počítače | Notebookbazar", error=None):
    return {"status": status, "final": final, "title": title, "error": error}


class UrlProblemTest(unittest.TestCase):
    def test_ok_and_www_variant(self):
        self.assertIsNone(ac.url_problem(URL, res()))
        self.assertIsNone(ac.url_problem(URL, res(final="https://notebookbazar.sk/co-su-použite-pocitace")))

    def test_http_errors(self):
        self.assertEqual(ac.url_problem(URL, res(status=404)), "HTTP 404")
        self.assertIn("ochrana webu proti robotom", ac.url_problem(URL, res(status=403)))
        self.assertEqual(ac.url_problem(URL, res(error="ConnectTimeout")), "nedostupná (ConnectTimeout)")

    def test_redirects(self):
        self.assertIn("úvodnú stránku", ac.url_problem(URL, res(final="https://www.notebookbazar.sk/")))
        self.assertIsNone(ac.url_problem("https://svetloshop.sk/", res(final="https://svetloshop.sk/")))   # úvod na úvod je OK
        self.assertIn("inú doménu (shop.example.com)", ac.url_problem(URL, res(final="https://shop.example.com/x")))

    def test_error_title(self):
        self.assertIn("vyzerá ako chyba", ac.url_problem(URL, res(title="Stránka nenájdená – Notebookbazar")))
        self.assertIn("vyzerá ako chyba", ac.url_problem(URL, res(title="Chyba 404")))
        self.assertIsNone(ac.url_problem(URL, res(title="Notebooky 14 palcov 4048 Ultra")))   # 4048 nie je 404


class FakeResponse:
    def __init__(self, body: bytes, status=200, url=URL, encoding="utf-8"):
        self.body, self.status_code, self.url, self.encoding = body, status, url, encoding

    def iter_content(self, size):
        yield self.body[:size]

    def close(self):
        pass


class FakeSession:
    def __init__(self, response=None, exc=None):
        self.response, self.exc = response, exc

    def get(self, url, **kwargs):
        if self.exc:
            raise self.exc
        return self.response


class CheckUrlTest(unittest.TestCase):
    def test_title_unescaped_and_collapsed(self):
        body = "<html><head><title>\n  Krídlové  záhradné brány &amp; pohony\n</title></head>".encode()
        r = ac.check_url(FakeSession(FakeResponse(body)), URL)
        self.assertEqual((r["status"], r["title"], r["error"]), (200, "Krídlové záhradné brány & pohony", None))

    def test_exception_becomes_error(self):
        r = ac.check_url(FakeSession(exc=TimeoutError("x")), URL)
        self.assertEqual((r["status"], r["error"]), (None, "TimeoutError"))


if __name__ == "__main__":
    unittest.main()
