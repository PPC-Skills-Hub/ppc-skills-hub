#!/usr/bin/env python3
"""
Merchant API v1 – čítanie Merchant Center cez service account.

Prístup:
  - Service account: <service-account>@<projekt>.iam.gserviceaccount.com
  - Kľúč: ~/.claude/credentials/merchant-service-account.json (chmod 600)
  - Cloud projekt musí byť zaregistrovaný
    (developerRegistration:registerGcp) k jednému MC; registrácia platí aj pre ostatné MC.
  - V každom MC, ktoré chceme čítať, musí byť service account pridaný ako
    používateľ: „Prístup len na čítanie" + „Výkonnosť a štatistiky".
  - LEN ČÍTANIE. Scope `content` technicky dovoľuje zápis, ale MC rola je read-only.

API: Merchant API v1 (NIE Content API for Shopping, NIE v1beta – obe sú mŕtve).

Použitie:
  python3 scripts/merchant_api.py account   <MC_ID>
  python3 scripts/merchant_api.py issues    <MC_ID>          # zamietnuté/obmedzené produkty podľa issue
  python3 scripts/merchant_api.py report    <MC_ID> "<query>" # Reports API (SQL-like, ako GAQL)

Príklad reportu:
  python3 scripts/merchant_api.py report 100000001 \
    "SELECT id, offer_id, title, price, benchmark_price, report_country_code FROM price_competitiveness_product_view"

Reporty a ich limity:
  - Tabuľky: price_competitiveness_product_view, price_insights_product_view, best_sellers_product_cluster_view,
    best_sellers_brand_view, product_performance_view.
  - Cenové benchmarky sa párujú cez GTIN: produkt bez GTIN riadok nemá. Market-insight tabuľky majú v MC vlastnú
    spôsobilosť. Dáta feedu majú oneskorenie.
  - Pri zamietnutiach rozhoduje stav pre SHOPPING_ADS (issues ho označí ⛔); schválenie „len pre Display“ znamená,
    že v Shoppingu produkt nebeží.
  - Pod jedným feed labelom môže byť viac dátových zdrojov (dve aplikácie e-shopu, iný trh): produkty páruj podľa
    dataSource, nie len podľa feed labelu a ID.
"""
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)
import json
import os
import sys
from collections import Counter, defaultdict

from google.auth.transport.requests import AuthorizedSession
from google.oauth2 import service_account

KEY = os.path.expanduser("~/.claude/credentials/merchant-service-account.json")   # rovnaké miesto u každého
SCOPES = ["https://www.googleapis.com/auth/content"]
BASE = "https://merchantapi.googleapis.com"


TIMEOUT = 60  # s — bez timeoutu by visiaci request zasekol aj denné/automatické behy


class _TimeoutSession(AuthorizedSession):
    def request(self, method, url, *args, **kwargs):
        kwargs.setdefault("timeout", TIMEOUT)
        return super().request(method, url, *args, **kwargs)


def session():
    creds = service_account.Credentials.from_service_account_file(KEY, scopes=SCOPES)
    return _TimeoutSession(creds)


def api_error(r):
    try:
        msg = r.json().get("error", {}).get("message", r.text)
    except ValueError:
        msg = r.text
    return f"HTTP {r.status_code}: {msg[:500]}"


def get_account(s, mc):
    r = s.get(f"{BASE}/accounts/v1/accounts/{mc}")
    if not r.ok:
        raise SystemExit(api_error(r))
    return r.json()


def list_products(s, mc):
    """Všetky spracované produkty vrátane productStatus (issues, destinations)."""
    out, token = [], None
    while True:
        params = {"pageSize": 1000}
        if token:
            params["pageToken"] = token
        r = s.get(f"{BASE}/products/v1/accounts/{mc}/products", params=params)
        if not r.ok:
            raise SystemExit(api_error(r))
        d = r.json()
        out += d.get("products", [])
        token = d.get("nextPageToken")
        if not token:
            return out


def report(s, mc, query):
    out, token = [], None
    while True:
        body = {"query": query, "pageSize": 1000}
        if token:
            body["pageToken"] = token
        r = s.post(f"{BASE}/reports/v1/accounts/{mc}/reports:search", json=body)
        if not r.ok:
            raise SystemExit(api_error(r))
        d = r.json()
        out += d.get("results", [])
        token = d.get("nextPageToken")
        if not token:
            return out


def cmd_account(s, mc):
    a = get_account(s, mc)
    print(f"Účet: {a.get('accountName')} | ID {a.get('accountId')} | "
          f"jazyk {a.get('languageCode')} | časová zóna {a.get('timeZone', {}).get('id')}")
    issues, token = [], None
    while True:
        params = {"pageSize": 100}
        if token:
            params["pageToken"] = token
        r = s.get(f"{BASE}/accounts/v1/accounts/{mc}/issues", params=params)
        if not r.ok:
            # Nesmie to vyzerať ako „účet bez problémov" — kontrola je NEÚPLNÁ.
            raise SystemExit("NEÚPLNÉ: problémy účtu sa nepodarilo načítať — " + api_error(r))
        d = r.json()
        issues += d.get("accountIssues", [])
        token = d.get("nextPageToken")
        if not token:
            break
    print(f"Problémy na úrovni účtu: {len(issues)}")
    for i in issues:
        print(f"  - [{i.get('severity')}] {i.get('title')}")


def shopping_status(p):
    """Stav produktu pre SHOPPING_ADS (to, čo reálne ovplyvňuje Shopping/PMax feed)."""
    ps = p.get("productStatus", {})
    for d in ps.get("destinationStatuses", []):
        if d.get("reportingContext") == "SHOPPING_ADS":
            if d.get("approvedCountries") and d.get("disapprovedCountries"):
                return "čiastočne (niektoré krajiny)"
            if d.get("approvedCountries"):
                return "schválené"
            if d.get("disapprovedCountries"):
                return "ZAMIETNUTÉ"
            if d.get("pendingCountries"):
                return "čaká na kontrolu"
    return "bez Shopping destinácie"


def cmd_issues(s, mc):
    prods = list_products(s, mc)
    status_count = Counter()
    by_issue = defaultdict(set)
    issue_meta = {}
    for p in prods:
        status_count[shopping_status(p)] += 1
        for iss in p.get("productStatus", {}).get("itemLevelIssues", []):
            ctx = iss.get("reportingContext", "")
            key = (iss.get("code"), iss.get("severity"), ctx)
            by_issue[key].add(p.get("offerId"))
            issue_meta[key] = (iss.get("description"), ",".join(iss.get("applicableCountries", [])))
    print(f"Produktov spolu: {len(prods)}")
    print("Stav pre SHOPPING ADS:")
    for k, v in status_count.most_common():
        print(f"  {k}: {v}")
    # Zoskupenie: pre každý problém ukáž, či zasahuje Shopping ads
    agg = defaultdict(lambda: {"offers": set(), "ctx": set(), "desc": "", "countries": set(), "sev": set()})
    for (code, sev, ctx), offers in by_issue.items():
        a = agg[code]
        a["offers"] |= offers
        a["sev"].add(sev)
        a["desc"] = issue_meta[(code, sev, ctx)][0]
        if sev == "DISAPPROVED":
            a["ctx"].add(ctx)
        if issue_meta[(code, sev, ctx)][1]:
            a["countries"].add(issue_meta[(code, sev, ctx)][1])
    print("\nProblémy podľa typu (počet produktov) – ⛔ = blokuje SHOPPING ADS:")
    for code, a in sorted(agg.items(), key=lambda x: -len(x[1]["offers"])):
        flag = "⛔" if "SHOPPING_ADS" in a["ctx"] else "  "
        where = f" | zamietnuté pre: {','.join(sorted(a['ctx']))}" if a["ctx"] else ""
        cc = f" | krajiny: {','.join(sorted(a['countries']))}" if a["countries"] else ""
        print(f" {flag}{len(a['offers']):5}  [{'/'.join(sorted(a['sev']))}] {code} – {a['desc']}{where}{cc}")


def cmd_report(s, mc, query):
    rows = report(s, mc, query)
    print(f"Riadkov: {len(rows)}")
    for r in rows[:50]:
        print(json.dumps(r, ensure_ascii=False))


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    cmd, mc = sys.argv[1], sys.argv[2]
    s = session()
    if cmd == "account":
        cmd_account(s, mc)
    elif cmd == "issues":
        cmd_issues(s, mc)
    elif cmd == "report":
        cmd_report(s, mc, sys.argv[3])
    else:
        print(__doc__)
