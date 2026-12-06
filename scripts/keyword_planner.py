#!/usr/bin/env python3
"""
Google Keyword Planner cez Google Ads API (KeywordPlanIdeaService).

Účel:
  Bezplatný zdroj objemov, sezónnosti, konkurencie a odhadu CPC (v mene účtu, typicky EUR)
  priamo od Googlu. Dopĺňa DataForSEO MCP (intent, keyword difficulty, kľúčové slová
  konkurentov, SERP) – rozdelenie úloh je v skille `google-ads-keyword-research`.
  LEN ČÍTANIE – nič v účtoch nemení, nevytvára ani Keyword Plan.

Režimy:
  ideas    – nové nápady zo seed slov, z URL stránky alebo z celej domény (+ metriky)
  metrics  – historické metriky pre hotový zoznam slov (napr. z DataForSEO, od klienta, z CSV)

Použitie:
  python3 scripts/keyword_planner.py ideas   --geo SK --lang sk --seed "kolagén,kĺbová výživa"
  python3 scripts/keyword_planner.py ideas   --geo SK --lang sk --url https://www.klient.sk/kategoria
  python3 scripts/keyword_planner.py ideas   --geo SK --lang sk --site konkurent.sk
  python3 scripts/keyword_planner.py ideas   --geo SK,CZ --lang all --seed "kolagen" --min-volume 30
  python3 scripts/keyword_planner.py metrics --geo CZ --lang cs --file kw.txt --out /cesta/vystup.csv
  python3 scripts/keyword_planner.py metrics --geo SK --lang sk --keywords "kolagén na kĺby,morský kolagén"

Parametre:
  --geo         kódy krajín oddelené čiarkou (SK, CZ, HU, AT, DE, PL) alebo číselné geoTargetConstant ID.
                Viac krajín = jeden SPOLOČNÝ objem (nie rozpad po krajinách) – na rozpad spusti zvlášť.
  --lang        sk | cs | hu | en | de | pl | all (bez jazykového filtra) alebo číselné ID.
  --network     search (default, len Google Search) | partners (vrátane partnerov vo vyhľadávaní)
  --months      dĺžka historickej série v mesiacoch (default 12, max 48)
  --min-volume  vyradí slová s nižším priemerným mesačným objemom (default 0 = nechá všetko)
  --limit       max. počet nápadov v režime ideas (default 1000)
  --customer-id účet, z ktorého sa volá (predvolene MCC z GOOGLE_ADS_CUSTOMER_ID). Ovplyvní len menu CPC.
  --login-customer-id  MCC (predvolene MCC z GOOGLE_ADS_CUSTOMER_ID); pre účty pod iným MCC)
  --out         cesta k výstupnému CSV (default: systémový temp priečinok)

Výstup:
  CSV (UTF-8 s BOM, otvorí sa v Exceli aj s diakritikou) + súhrn top slov na stdout.
  Stĺpce: keyword, avg_monthly_searches, competition, competition_index, top_bid_low,
  top_bid_high, avg_cpc, currency, peak_month, low_month, yoy_change_pct, concepts,
  close_variants, mesačné objemy (YYYY-MM).

Poznámky:
  - Google zaokrúhľuje objemy do svojich pásiem (880, 1 000, 1 300…). Je to oficiálny zdroj,
    ten istý, z ktorého DataForSEO `kw_data_google_ads_search_volume` len preberá dáta.
  - `concepts` = Google zoskupenie slov do tém/značiek (KEYWORD_CONCEPT) – pomôcka pri STAG.
  - Slová dlhšie ako 80 znakov alebo s viac ako 10 slovami Keyword Planner odmietne – skript ich
    vynechá a vypíše upozornenie.
  - Pri RESOURCE_EXHAUSTED (limit volaní Keyword Plannera) skript čaká a skúša znova.
"""
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)
import argparse
import csv
import os
import sys
import tempfile
import time
from datetime import date, datetime

from google.ads.googleads.client import GoogleAdsClient
from google.ads.googleads.errors import GoogleAdsException

MCC = os.environ.get("GOOGLE_ADS_CUSTOMER_ID", "")

# Overené cez GAQL (language_constant / geo_target_constant) 2026-10-08.
GEO = {"SK": 2703, "CZ": 2203, "HU": 2348, "AT": 2040, "DE": 2276, "PL": 2616}
LANG = {"sk": 1033, "cs": 1021, "hu": 1024, "en": 1000, "de": 1001, "pl": 1030}

MONTHS = ["JANUARY", "FEBRUARY", "MARCH", "APRIL", "MAY", "JUNE", "JULY", "AUGUST",
          "SEPTEMBER", "OCTOBER", "NOVEMBER", "DECEMBER"]
MAX_SEEDS = 20          # limit Keyword Plannera na seed slová v jednej požiadavke
METRICS_BATCH = 10000   # limit slov v GenerateKeywordHistoricalMetrics
MAX_RETRIES = 5


def get_client(login_customer_id):
    return GoogleAdsClient.load_from_dict({
        "client_id": os.environ["GOOGLE_ADS_CLIENT_ID"],
        "client_secret": os.environ["GOOGLE_ADS_CLIENT_SECRET"],
        "refresh_token": os.environ["GOOGLE_ADS_REFRESH_TOKEN"],
        "login_customer_id": login_customer_id,
        "use_proto_plus": True,
    })


def with_retry(fn):
    """Keyword Planner má vlastný prísny limit volaní – pri RESOURCE_EXHAUSTED počkaj a skús znova."""
    for attempt in range(MAX_RETRIES):
        try:
            return fn()
        except GoogleAdsException as e:
            quota = (e.error.code().name == "RESOURCE_EXHAUSTED"
                     or any(err.error_code.quota_error for err in e.failure.errors))
            if not quota or attempt == MAX_RETRIES - 1:
                raise
            wait = 10 * (attempt + 1)
            print(f"  limit Keyword Plannera, čakám {wait} s…", file=sys.stderr)
            time.sleep(wait)


def parse_geo(value):
    ids = []
    for part in [p.strip() for p in value.split(",") if p.strip()]:
        if part.isdigit():
            ids.append(int(part))
        elif part.upper() in GEO:
            ids.append(GEO[part.upper()])
        else:
            sys.exit(f"Neznáma krajina '{part}'. Použi {', '.join(GEO)} alebo číselné ID.")
    return ids


def parse_lang(value):
    v = value.strip().lower()
    if v == "all":
        return None
    if v.isdigit():
        return int(v)
    if v in LANG:
        return LANG[v]
    sys.exit(f"Neznámy jazyk '{value}'. Použi {', '.join(LANG)}, all alebo číselné ID.")


def month_range(client, months):
    """Posledných N ukončených mesiacov (aktuálny mesiac Keyword Planner ešte nemá)."""
    today = date.today()
    end_y, end_m = (today.year, today.month - 1) if today.month > 1 else (today.year - 1, 12)
    start_idx = end_y * 12 + (end_m - 1) - (months - 1)
    start_y, start_m = divmod(start_idx, 12)
    opts = client.get_type("HistoricalMetricsOptions")
    opts.year_month_range.start.year = start_y
    opts.year_month_range.start.month = client.enums.MonthOfYearEnum[MONTHS[start_m]]
    opts.year_month_range.end.year = end_y
    opts.year_month_range.end.month = client.enums.MonthOfYearEnum[MONTHS[end_m - 1]]
    opts.include_average_cpc = True
    return opts


def currency_of(client, customer_id):
    ga = client.get_service("GoogleAdsService")
    for row in ga.search(customer_id=customer_id, query="SELECT customer.currency_code FROM customer"):
        return row.customer.currency_code
    return "?"


def valid_keywords(words):
    """Vyhoď duplicity a slová, ktoré Keyword Planner odmietne (>80 znakov, >10 slov)."""
    seen, ok, skipped = set(), [], []
    for w in words:
        w = " ".join(w.split())
        if not w or w.lower() in seen:
            continue
        seen.add(w.lower())
        (skipped if len(w) > 80 or len(w.split()) > 10 else ok).append(w)
    if skipped:
        print(f"Upozornenie: vynechaných {len(skipped)} slov (>80 znakov alebo >10 slov): "
              f"{'; '.join(skipped[:5])}{'…' if len(skipped) > 5 else ''}", file=sys.stderr)
    return ok


def read_keyword_file(path):
    """TXT (slovo na riadok) alebo CSV – stĺpec keyword/Keyword/Kľúčové slovo, inak prvý stĺpec."""
    with open(path, encoding="utf-8-sig") as f:
        text = f.read()
    if not path.lower().endswith(".csv"):
        return [line for line in text.splitlines() if line.strip()]
    sample = text[:4096]
    delim = ";" if sample.count(";") > sample.count(",") else ","
    rows = list(csv.reader(text.splitlines(), delimiter=delim))
    if not rows:
        return []
    header = [h.strip().lower() for h in rows[0]]
    for name in ("keyword", "kľúčové slovo", "klucove slovo", "search term", "query"):
        if name in header:
            col = header.index(name)
            return [r[col] for r in rows[1:] if len(r) > col]
    return [r[0] for r in rows if r]


def to_row(text, m, currency, concepts="", close_variants=""):
    """Metriky Keyword Plannera → riadok CSV."""
    series = {f"{v.year}-{MONTHS.index(v.month.name) + 1:02d}": v.monthly_searches
              for v in m.monthly_search_volumes if v.month.name in MONTHS}
    peak = max(series, key=series.get) if series else ""
    low = min(series, key=series.get) if series else ""
    # Medziročná zmena: posledné 3 mesiace vs. rovnaké 3 mesiace o rok skôr (len pri sérii ≥ 15 mes.)
    yoy = ""
    keys = sorted(series)
    if len(keys) >= 15:
        recent = sum(series[k] for k in keys[-3:])
        before = sum(series[k] for k in keys[-15:-12])
        if before:
            yoy = round((recent - before) / before * 100)
    row = {
        "keyword": text,
        "avg_monthly_searches": m.avg_monthly_searches if m.avg_monthly_searches else 0,
        "competition": m.competition.name if m.competition else "",
        "competition_index": m.competition_index if m.competition_index else "",
        "top_bid_low": round(m.low_top_of_page_bid_micros / 1e6, 2) if m.low_top_of_page_bid_micros else "",
        "top_bid_high": round(m.high_top_of_page_bid_micros / 1e6, 2) if m.high_top_of_page_bid_micros else "",
        "avg_cpc": round(m.average_cpc_micros / 1e6, 2) if m.average_cpc_micros else "",
        "currency": currency,
        "peak_month": peak,
        "low_month": low,
        "yoy_change_pct": yoy,
        "concepts": concepts,
        "close_variants": close_variants,
    }
    row.update(series)  # mesačné objemy pod kľúčmi YYYY-MM
    return row


def month_columns(rows):
    """Mesiace, za ktoré Google reálne vrátil dáta (posledný mesiac býva s oneskorením)."""
    return sorted({k for r in rows for k in r if len(k) == 7 and k[4] == "-" and k[:4].isdigit()})


def cmd_ideas(client, args, geo_ids, lang_id, currency):
    svc = client.get_service("KeywordPlanIdeaService")
    seeds = valid_keywords([s for s in (args.seed or "").split(",")])
    if len(seeds) > MAX_SEEDS:
        sys.exit(f"Keyword Planner berie max. {MAX_SEEDS} seed slov naraz (zadaných {len(seeds)}). Rozdeľ na viac behov.")
    if not (seeds or args.url or args.site):
        sys.exit("Zadaj --seed, --url alebo --site.")
    if args.site and (seeds or args.url):
        sys.exit("--site sa nedá kombinovať so --seed ani --url (obmedzenie Keyword Plannera).")

    req = client.get_type("GenerateKeywordIdeasRequest")
    req.customer_id = args.customer_id
    if lang_id:
        req.language = f"languageConstants/{lang_id}"
    req.geo_target_constants.extend([f"geoTargetConstants/{g}" for g in geo_ids])
    req.include_adult_keywords = False
    req.keyword_plan_network = network_enum(client, args.network)
    req.historical_metrics_options = month_range(client, args.months)
    req.keyword_annotation.append(client.enums.KeywordPlanKeywordAnnotationEnum.KEYWORD_CONCEPT)
    req.page_size = min(args.limit, 10000)
    if args.site:
        req.site_seed.site = args.site
    elif seeds and args.url:
        req.keyword_and_url_seed.url = args.url
        req.keyword_and_url_seed.keywords.extend(seeds)
    elif args.url:
        req.url_seed.url = args.url
    else:
        req.keyword_seed.keywords.extend(seeds)

    def run():
        out = []
        for idea in svc.generate_keyword_ideas(request=req):
            concepts = "; ".join(
                f"{c.name} [{c.concept_group.name}|{c.concept_group.type_.name}]"
                for c in idea.keyword_annotations.concepts)
            out.append(to_row(idea.text, idea.keyword_idea_metrics, currency, concepts=concepts))
            if len(out) >= args.limit:
                break
        return out

    return with_retry(run)


def cmd_metrics(client, args, geo_ids, lang_id, currency):
    words = []
    if args.keywords:
        words += args.keywords.split(",")
    if args.file:
        words += read_keyword_file(args.file)
    words = valid_keywords(words)
    if not words:
        sys.exit("Zadaj --keywords alebo --file so zoznamom slov.")

    svc = client.get_service("KeywordPlanIdeaService")
    rows, found = [], set()
    for i in range(0, len(words), METRICS_BATCH):
        req = client.get_type("GenerateKeywordHistoricalMetricsRequest")
        req.customer_id = args.customer_id
        req.keywords.extend(words[i:i + METRICS_BATCH])
        if lang_id:
            req.language = f"languageConstants/{lang_id}"
        req.geo_target_constants.extend([f"geoTargetConstants/{g}" for g in geo_ids])
        req.include_adult_keywords = False
        req.keyword_plan_network = network_enum(client, args.network)
        req.historical_metrics_options = month_range(client, args.months)
        resp = with_retry(lambda: svc.generate_keyword_historical_metrics(request=req))
        for r in resp.results:
            found.add(r.text.lower())
            found.update(v.lower() for v in r.close_variants)
            rows.append(to_row(r.text, r.keyword_metrics, currency,
                               close_variants="; ".join(r.close_variants)))
    # Slová bez dát (Google pre ne nemá objem) – nech v tabuľke nechýbajú potichu
    for w in words:
        if w.lower() not in found:
            rows.append({"keyword": w, "avg_monthly_searches": 0, "currency": currency,
                         "concepts": "", "close_variants": "BEZ DÁT v Keyword Planneri"})
    return rows


def network_enum(client, value):
    e = client.enums.KeywordPlanNetworkEnum
    return e.GOOGLE_SEARCH_AND_PARTNERS if value == "partners" else e.GOOGLE_SEARCH


def write_csv(rows, months, path):
    fields = ["keyword", "avg_monthly_searches", "competition", "competition_index", "top_bid_low",
              "top_bid_high", "avg_cpc", "currency", "peak_month", "low_month", "yoy_change_pct",
              "concepts", "close_variants"] + months
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def main():
    p = argparse.ArgumentParser(description="Google Keyword Planner cez Google Ads API (len čítanie).")
    p.add_argument("mode", choices=["ideas", "metrics"])
    p.add_argument("--geo", default="SK")
    p.add_argument("--lang", default="sk")
    p.add_argument("--seed", help="seed slová oddelené čiarkou (max 20)")
    p.add_argument("--url", help="URL stránky ako zdroj nápadov")
    p.add_argument("--site", help="doména – nápady z celého webu (napr. konkurent.sk)")
    p.add_argument("--keywords", help="metrics: slová oddelené čiarkou")
    p.add_argument("--file", help="metrics: TXT (slovo na riadok) alebo CSV so stĺpcom keyword")
    p.add_argument("--network", choices=["search", "partners"], default="search")
    p.add_argument("--months", type=int, default=12)
    p.add_argument("--min-volume", type=int, default=0)
    p.add_argument("--limit", type=int, default=1000)
    p.add_argument("--customer-id", default=MCC)
    p.add_argument("--login-customer-id", default=MCC)
    p.add_argument("--out")
    p.add_argument("--top", type=int, default=25, help="koľko slov vypísať na stdout")
    args = p.parse_args()

    if not 1 <= args.months <= 48:
        sys.exit("--months musí byť 1–48.")
    args.customer_id = args.customer_id.replace("-", "")
    geo_ids, lang_id = parse_geo(args.geo), parse_lang(args.lang)

    client = get_client(args.login_customer_id.replace("-", ""))
    try:
        currency = currency_of(client, args.customer_id)
        if args.mode == "ideas":
            rows = cmd_ideas(client, args, geo_ids, lang_id, currency)
        else:
            rows = cmd_metrics(client, args, geo_ids, lang_id, currency)
    except GoogleAdsException as e:
        for err in e.failure.errors:
            print(f"Chyba API: {err.message}", file=sys.stderr)
        sys.exit(1)

    total = len(rows)
    rows = [r for r in rows if (r.get("avg_monthly_searches") or 0) >= args.min_volume]
    rows.sort(key=lambda r: -(r.get("avg_monthly_searches") or 0))
    months = month_columns(rows)

    out = args.out or os.path.join(
        tempfile.gettempdir(),
        f"kp_{args.mode}_{args.geo.replace(',', '-')}_{args.lang}_{datetime.now():%Y%m%d-%H%M%S}.csv")
    write_csv(rows, months, out)

    print(f"Keyword Planner | {args.mode} | geo {args.geo} | jazyk {args.lang} | sieť {args.network} | "
          f"mena {currency} | séria {months[0] + ' – ' + months[-1] if months else 'bez dát'}")
    print(f"Slov spolu: {total}, po filtri min. objemu {args.min_volume}: {len(rows)}")
    print(f"CSV: {out}\n")
    print(f"{'objem':>7}  {'konk.':>5}  {'CPC low–high':>13}  {'špička':>7}  keyword")
    for r in rows[:args.top]:
        bid = (f"{r['top_bid_low']}–{r['top_bid_high']}" if r.get("top_bid_low") != "" and r.get("top_bid_high")
               else "")
        print(f"{r.get('avg_monthly_searches', 0):>7}  {str(r.get('competition_index', '')):>5}  "
              f"{bid:>13}  {r.get('peak_month', ''):>7}  {r['keyword']}")


if __name__ == "__main__":
    main()
