#!/usr/bin/env python3
"""
Feed audit – zber a výpočet dát pre command /feed-audit.

Spája Merchant API v1 (celý feed + stav produktov + price benchmark) s Google Ads
(shopping_performance_view za N dní). Nič nemení – len číta a počíta.

Použitie:
  python3 scripts/feed_audit.py --mc 123456789 --ads 1000274009 [--days 30] [--conv-action "Objednávka"] [--out súbor.json]
  python3 scripts/feed_audit.py --mc 123456789                    # bez Ads (len feed)
  python3 scripts/feed_audit.py --mc 123456789 --ads 1000615594 --verify landing_page_error [--fix-date 2026-11-12]
                                                                  # len overenie opravy príčiny (2 kroky)
  python3 scripts/feed_audit.py --mc 123456789 --ads 1000403257 --titles [--titles-group spend|sales|clicks|traffic]
                                [--titles-top 20] [--no-planner] [--titles-out súbor.csv]
                                                                  # len slová do titulkov po produktoch
                                                                  # (scripts/title_words.py: výber, dopyty, hľadanosť)

Výstup:
  - čitateľný súhrn na stdout (sekcie A–I, podklad pre report),
  - kompletné dáta v JSON (--out, default ./feed_audit_<mc>_<dátum>.json),
  - s --ads stav ⛔ príčín s klikmi do operations/feed-fixes/<mc>.json (produkty, podiel pred prepadom; verzované,
    podklad pre --verify po oprave),
  - s --no-save len súhrn na stdout: JSON ani stav príčin sa nezapíše (beh z lokálnej aplikácie, ktorá len číta).

Sekcie:
  A  Prehľad feedu (počty, feed labely, dostupnosť, duplicity)
  B  Stav pre SHOPPING ADS + problémy (⛔ = blokuje Shopping)
  B2 Zamietnutia podľa stratených klikov (ak --ads): ⛔ príčiny podľa klikov dotknutých produktov, týždenný priemer
     4 týždňov pred prepadom → posledných 7 dní, deň zlomu (Poissonov pomer vierohodnosti) a podiel na klikoch
  B3 Vzorka stránok (bez --no-pages): pri landing_page_* a cenových príčinách do 6 stránok na príčinu (najklikanejšie):
     HTTP, presmerovanie, stránka ochrany proti robotom, robots.txt pre Googlebot a Storebot-Google, cena na stránke
     (JSON-LD, itemprop, meta) oproti price a sale_price vo feede vrátane rozdielu ako DPH
  B6 Budúce vynútenie: varovania, ktoré Google dnes hlási bez dopadu (NOT_IMPACTED), ale od známeho dátumu z nich
     bude zamietnutie (UPCOMING_ENFORCEMENT; dnes obrázok pod 500 × 500 px od 31. 1. 2027). Produkty, podiel na
     nákladoch a klikoch za --days (ak --ads), najdrahšie navrchu, dni do termínu.
  C  Pokrytie atribútov (GTIN, brand, kategórie, custom labels, hmotnosť…) + konverzačné atribúty pre AI Mode
     (otázky a odpovede, PDF dokumenty, súvisiace produkty, popularita; varianty len pri skupinách s 2+ produktmi)
  D  Titulky (dĺžka, značka, model/čísla, promo text, duplicity, druh produktu z productTypes v titulku)
  E  Výkon v Ads (ak --ads): produkty bez zobrazení s dôvodom podľa Google Ads (nie je v žiadnej kampani,
     pozastavená skupina, iná chyba, cielené bez zobrazenia), míňajúce bez konverzie, CTR podľa dĺžky titulku
  H  Platené dopyty oproti titulkom (ak --ads; vypisuje sa hneď za E): podiel dopytov Shoppingu a PMax s klikom
     a bez brandu, ktoré majú slovo z niektorého titulku (zhoda na kmeni), chýbajúce slová podľa nákladov
     (podklad pre doplnkový feed) a dopyty bez jediného slova z titulkov. Značka z --brand alebo z konfigurácie.
  I  Strom produktov oproti feedu (ak --ads; za H): item ID v strome zapnutých Shopping a PMax kampaní, ktoré feed nemá.
  F  Ceny vs. trh (price_competitiveness_product_view; závisí od GTIN a spôsobilosti)
  G  Custom labels – hodnoty a (ak --ads) či podľa labelu delí strom produktov niektorej zapnutej kampane
"""
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)
import argparse
import json
import os
import re
import sys
import time
import unicodedata
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from merchant_api import session, list_products, report, shopping_status, api_error, BASE  # noqa: E402

PROMO_RE = re.compile(r"(akci|zľav|zlav|výpred|vypred|sale|free|zdarma|ingyen|akció|kedvezm|sleva|!{1,}|%)", re.I)
# Varovania, z ktorých sa k dátumu stane zamietnutie. Kód: (dátum, čo s tým, zdroj). Nový ohlásený termín sem.
UPCOMING_ENFORCEMENT = {
    "image_too_small_for_high_resolution": (
        "2027-01-31", "nahrať hlavný obrázok aspoň 500 × 500 px (odporúčané 1500 × 1500 px)",
        "support.google.com/merchants/answer/6324350"),
}
# Dôvody, pre ktoré produkt podľa Google Ads nemôže bežať, hoci feed je v poriadku (shopping_product.issues).
NOT_IN_CAMPAIGN = "not_eligible_in_any_campaign"     # rozsah účtu: žiadna zapnutá kampaň produkt neinzeruje
PAUSED_GROUP = "not_eligible_ad_group_paused"        # rozsah kampane: produkt je v pozastavenej skupine
TITLE_VISIBLE = 70      # Shopping zobrazí zhruba prvých 70 znakov titulku (podľa zariadenia 25–70)


def fold(text):
    """Malé písmená bez diakritiky; dĺžka sa zachová, takže pozícia v texte sedí aj na pôvodný titulok."""
    return "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c))


TYPE_QUALIFIER = re.compile(r"\b(pre|pro|k|ku|na|do|s|so|z|zo|od|proti|pod|nad|bez|pri|po)\b")
TYPE_LIST = re.compile(r",|/|\b(a|alebo|i|nebo)\b")


def type_phrases(product_types):
    """Druh produktu z posledného stupňa prvého productTypes ako alternatívy, každá = zoznam významných slov.

    Spresnenie za predložkou sa vynechá („Náhradné diely pre sekčné brány“ → náhradné diely) a zoznam sa rozdelí
    („Tmely, akryláty a silikóny“ → tmely | akryláty | silikóny). Slová kratšie ako 4 znaky a čísla sa nerátajú.
    """
    if not product_types:
        return []
    last = fold(product_types[0].split(">")[-1]).strip()
    head = TYPE_QUALIFIER.split(last, maxsplit=1)[0].strip() or last
    phrases = []
    for part in TYPE_LIST.split(head):
        words = [w for w in re.findall(r"[a-z0-9]+", part or "") if len(w) >= 4 and not w.isdigit()]
        if words:
            phrases.append(words)
    return phrases


def word_stem(w):
    """Kmeň slova na zhodu tvarov: bez posledných dvoch znakov (aspoň 4), slovo do 4 znakov bez posledného.
    peny → pen (pena), brany → bran (brána), reflektory → parape (reflektor)."""
    return w[:len(w) - 1] if len(w) <= 4 else w[:max(4, len(w) - 2)]


# H. Dopyty oproti titulkom: slová, ktoré o produkte nič
# nehovoria (nákupné spojenia, predložky), sa do pokrytia nerátajú. SK, CZ a pár HU.
QUERY_STOPWORDS = {
    "pre", "pro", "pri", "bez", "ako", "jak", "aky", "aka", "ake", "jaky", "jaka", "jake", "alebo", "nebo", "kde",
    "cena", "ceny", "cenu", "cien", "lacno", "lacne", "lacny", "lacna", "levne", "levny", "levna", "predaj",
    "prodej", "kupit", "koupit", "kupa", "eshop", "shop", "obchod", "akcia", "akce", "zlava", "zlavy", "sleva",
    "slevy", "vypredaj", "vyprodej", "bazar", "recenzia", "recenzie", "recenze", "najlepsi", "nejlepsi", "skladom",
    "skladem", "online", "doprava", "zadarmo", "zdarma", "the", "and", "for", "olcso", "akcio", "webshop", "vasarlas",
    "arak", "rendeles", "objednat", "objednavka", "dodanie", "dodani", "slovensko", "bratislava", "praha", "brno",
    "kosice", "budapest", "eur", "euro", "czk", "huf"}
QUERY_TOP = 15


def query_title_coverage(queries, titles, brand):
    """Majú platené dopyty bez brandu slovo z niektorého titulku?

    queries: [{"term", "clicks", "cost", "conv"}] s klikom; titles: titulky feedu; brand: časti značky e-shopu
    (fold). Zhoda na kmeni slova (word_stem): dopyt „reflektory“ pokrýva titulok s „reflektor“. Dopyt je pokrytý, keď má
    aspoň jedno významné slovo v titulkoch. Chýbajúce slová sú súčet za všetky dopyty, v ktorých sú (aj čiastočne
    pokryté), zoradené podľa nákladov: podklad pre doplnkový feed.
    """
    prefixes = set()
    for t in titles:
        for tok in re.findall(r"[a-z0-9]+", fold(t or "")):
            prefixes.update(tok[:i] for i in range(3, len(tok) + 1))
    brand_words = {w for b in brand for w in re.findall(r"[a-z0-9]+", fold(b))}
    brand_compact = {fold(b).replace(" ", "").replace(".", "") for b in brand}
    totals = {"queries": 0, "clicks": 0, "cost": 0.0, "covered_queries": 0, "covered_clicks": 0, "covered_cost": 0.0,
              "brand_queries": 0}
    missing = defaultdict(lambda: {"clicks": 0, "cost": 0.0, "conv": 0.0, "queries": 0, "example": ""})
    uncovered = []
    for q in queries:
        key = fold(q["term"])
        if any(b and b in key.replace(" ", "") for b in brand_compact):
            totals["brand_queries"] += 1
            continue
        words = [w for w in re.findall(r"[a-z0-9]+", key)
                 if len(w) >= 3 and not w.isdigit() and w not in QUERY_STOPWORDS and w not in brand_words]
        if not words:
            continue
        totals["queries"] += 1
        totals["clicks"] += q["clicks"]
        totals["cost"] += q["cost"]
        absent = [w for w in words if (word_stem(w) if len(w) > 3 else w) not in prefixes]   # 3 znaky: celé slovo
        if len(absent) < len(words):
            totals["covered_queries"] += 1
            totals["covered_clicks"] += q["clicks"]
            totals["covered_cost"] += q["cost"]
        else:
            uncovered.append(q)
        for w in set(absent):
            m = missing[w]
            m["clicks"] += q["clicks"]
            m["cost"] += q["cost"]
            m["conv"] += q["conv"]
            m["queries"] += 1
            if not m["example"]:
                m["example"] = q["term"]
    return {"totals": totals,
            "missing": sorted(({"word": w, **m} for w, m in missing.items()), key=lambda m: -m["cost"]),
            "uncovered": sorted(uncovered, key=lambda q: -q["cost"])}


def type_in_title(title, product_types):
    """Je druh produktu (posledný stupeň productTypes) v titulku a v jeho viditeľnej časti?

    Slovo sa ráta ako prítomné, keď niektoré slovo titulku začína jeho kmeňom (bez posledných dvoch znakov, aspoň 4;
    pri slove do 4 znakov bez posledného), takže sedia tvary reflektor / reflektory, brána / brány aj pena / peny. Stačí jedna alternatíva zo zoznamu.
    Vracia {"status", "missing", "pos"}: no_type (bez productTypes), missing (žiadne slovo druhu), late (druh až za
    TITLE_VISIBLE znakmi), partial (časť slov chýba, napr. „sekčné“ pri sekčnej bráne), ok.
    """
    phrases = type_phrases(product_types)
    if not phrases:
        return {"status": "no_type", "missing": [], "pos": None}
    tokens = [(m.group(), m.start()) for m in re.finditer(r"[a-z0-9]+", fold(title))]
    best = None                                   # (počet nájdených, chýbajúce, prvá pozícia)
    for words in phrases:
        found, missing = [], []
        for w in words:
            stem = word_stem(w)
            hits = [pos for tok, pos in tokens if tok.startswith(stem)]
            if hits:
                found.append(min(hits))
            else:
                missing.append(w)
        candidate = (len(found) / len(words), missing, min(found) if found else None)
        if best is None or candidate[0] > best[0]:
            best = candidate
    share, missing, pos = best
    if not share:
        return {"status": "missing", "missing": phrases[0], "pos": None}
    if pos > TITLE_VISIBLE:
        return {"status": "late", "missing": missing, "pos": pos}
    return {"status": "partial" if missing else "ok", "missing": missing, "pos": pos}


# Konverzačné atribúty Merchant Center (GML 5/2026): nepovinné, „primarily for conversational experiences such as
# AI mode“, schválenie ani reklamy neovplyvnia. Názov v API → názov vo feede (doplnkový feed).
CONVERSATIONAL = [("questionsAndAnswers", "question_and_answer"), ("documentLinks", "document_link"),
                  ("relatedProducts", "related_product"), ("popularityRank", "popularity_rank"),
                  ("itemGroupTitle", "item_group_title"), ("variantOptions", "variant_option")]
VARIANT_ONLY = {"itemGroupTitle", "variantOptions"}   # zmysel majú len pri produktoch so skutočnými variantmi


def conversational_coverage(products):
    """Koľko produktov má konverzačné atribúty. Varianty = skupiny item_group_id s aspoň 2 produktmi (niektoré
    feedy majú item_group_id pri každom produkte zvlášť, také „skupiny“ sa nerátajú)."""
    attrs = [p.get("productAttributes", {}) for p in products]
    groups = Counter(a.get("itemGroupId") for a in attrs if a.get("itemGroupId"))
    in_variant = [a for a in attrs if groups.get(a.get("itemGroupId"), 0) >= 2]
    out = {"n": len(attrs), "variant_products": len(in_variant),
           "variant_groups": sum(1 for c in groups.values() if c >= 2), "attributes": {}}
    for api_name, feed_name in CONVERSATIONAL:
        base = in_variant if api_name in VARIANT_ONLY else attrs
        out["attributes"][feed_name] = {"have": sum(1 for a in base if a.get(api_name) not in (None, [], "")),
                                        "base": len(base)}
    return out


def print_conversational(c):
    print("  Konverzačné atribúty pre AI Mode (nepovinné; varianty len v skupinách s 2+ produktmi: "
          f"{c['variant_products']} produktov v {c['variant_groups']} skupinách):")
    for feed_name, v in c["attributes"].items():
        print(f"    {feed_name:22} {v['have']:5} z {v['base']:<5} {pct(v['have'], v['base'])}")


def upcoming_enforcement(agg, perf, today):
    """Varovania z UPCOMING_ENFORCEMENT, ktoré feed má: produkty, náklady a kliky dotknutých produktov za okno
    Ads (perf podľa offer_id malými písmenami), 10 najdrahších a dni do termínu. Bez Ads sú náklady nulové."""
    out = []
    total_cost = sum(v["cost"] for v in perf.values())
    total_clicks = sum(v["clicks"] for v in perf.values())
    for code, (when, fix, source) in UPCOMING_ENFORCEMENT.items():
        a = agg.get(code)
        if not a or not a["offers"]:
            continue
        rows = sorted(({"offer": o, **{k: perf.get(o, {}).get(k, 0) for k in ("cost", "clicks")},
                        "title": perf.get(o, {}).get("title", "")} for o in a["offers"]),
                      key=lambda r: (-r["cost"], -r["clicks"], r["offer"]))
        days_left = (time.mktime(time.strptime(when, "%Y-%m-%d")) - time.mktime(time.strptime(today, "%Y-%m-%d")))
        out.append({"code": code, "date": when, "days_left": round(days_left / 86400), "fix": fix, "source": source,
                    "products": len(a["offers"]), "in_stock": len(a["in_stock"]),
                    "cost": sum(r["cost"] for r in rows), "clicks": sum(r["clicks"] for r in rows),
                    "total_cost": total_cost, "total_clicks": total_clicks,
                    "top": [r for r in rows if r["cost"] or r["clicks"]][:10]})
    return out


def pct(n, d):
    return f"{(100.0 * n / d):.0f} %" if d else "–"


def money(micros):
    try:
        return int(micros) / 1e6
    except (TypeError, ValueError):
        return None


# ---------------- B2, B3 a --verify: zamietnutia podľa stratených klikov, vzorka stránok, overenie opravy ----------------
# Zamietnutie stojí toľko, koľko klikov
# produkty predtým mali: 60 produktov bez klikov počká, 410 produktov, ktoré prišli o 1 200 klikov týždenne, nie.
LOST_DAYS = 91              # denná história klikov produktov (Shopping + PMax) do včerajška
BEFORE_DAYS = 28            # „pred prepadom“ = 4 celé týždne pred dňom zlomu
RECENT_DAYS = 7
DROP_MIN_BEFORE = 14        # zlom hľadáme až po 14 dňoch histórie…
DROP_MIN_AFTER = 3          # …a aspoň 3 dni pred koncom okna
DROP_MIN_LLR = 10.0         # Poissonov pomer vierohodnosti jedného zlomu (≈ p < 0,001 aj po výbere najlepšieho dňa)
DROP_MIN_PCT = 30           # a posledných 7 dní aspoň o 30 % pod 4 týždňami pred zlomom
FIX_PASS_PCT = 2            # 1. krok overenia: zamietnutých pre príčinu < 2 % stavu z auditu
FIX_SHARE_OK = 0.8          # 2. krok: podiel na klikoch aspoň 80 % podielu pred prepadom = vrátil sa (náš prah)
FIX_SHARE_PART = 0.5
FIXES_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "operations", "feed-fixes")
FIXES_KEEP = 12             # koľko auditov na MC držať v operations/feed-fixes/<mc>.json

PAGE_CODES = re.compile(r"landing_page|price_mismatch|price_untrusted|price_updated")
PAGE_SAMPLE = 6             # stránok na príčinu
PAGE_MAX = 24               # stránok spolu za audit
PAGE_PAUSE = 2.0            # s medzi požiadavkami na web klienta (Shopify cez Cloudflare vracia 429 pri rýchlejšom tempe)
PAGE_TIMEOUT = 15
PAGE_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
           "Chrome/130.0 Safari/537.36")
CHALLENGE_RE = re.compile(r"just a moment|attention required|access denied|checking your browser|cf-chl|"
                          r"captcha|ddos-guard|are you a robot|robot or human", re.I)
VAT_RATES = (1.2, 1.21, 1.23, 1.27)


def drop_start(series):
    """Index dňa, od ktorého denné kliky klesli (najstarší deň prvý), alebo None, ak zreteľný zlom nie je.

    Jeden zlom v Poissonovom modeli: deň s najvyšším pomerom vierohodnosti, kde je druhý úsek nižší. Platí, len keď
    pomer prekročí DROP_MIN_LLR a posledných 7 dní je aspoň o DROP_MIN_PCT % pod 4 týždňami pred zlomom.
    """
    import math

    def seg(s, n):
        return s * math.log(s / n) if s > 0 else 0.0

    n, total = len(series), sum(series)
    if total == 0 or n < DROP_MIN_BEFORE + DROP_MIN_AFTER:
        return None
    best, best_k, running = 0.0, None, 0.0
    prefix = [0.0]
    for c in series:
        running += c
        prefix.append(running)
    for k in range(DROP_MIN_BEFORE, n - DROP_MIN_AFTER + 1):
        s1, s2 = prefix[k], total - prefix[k]
        if s2 / (n - k) >= s1 / k:
            continue
        llr = seg(s1, k) + seg(s2, n - k) - seg(total, n)
        if llr > best:
            best, best_k = llr, k
    if best_k is None or best < DROP_MIN_LLR:
        return None
    lo = max(0, best_k - BEFORE_DAYS)
    before = sum(series[lo:best_k]) / (best_k - lo)
    recent = sum(series[-RECENT_DAYS:]) / min(RECENT_DAYS, n)
    if before <= 0 or (before - recent) / before * 100 < DROP_MIN_PCT:
        return None
    return best_k


def cause_impact(dates, daily, offers):
    """Kliky produktov s danou príčinou: pred prepadom (týždenný priemer) → posledných 7 dní, deň zlomu a podiel.

    dates: dni okna vzostupne (ISO), daily: {deň: {item_id: kliky}} (všetky produkty Shoppingu a PMax),
    offers: item ID dotknutých produktov (malými). Podiel = kliky dotknutých / kliky všetkých produktov v tom istom
    okne; celkové kliky obchodu zotavenie neukážu, lebo rozpočet sa presunie na iné produkty.
    """
    offers = set(offers)
    series = [sum(c for i, c in daily.get(d, {}).items() if i in offers) for d in dates]
    totals = [sum(daily.get(d, {}).values()) for d in dates]
    n = len(dates)
    k = drop_start(series)
    lo, hi = (max(0, k - BEFORE_DAYS), k) if k is not None else (max(0, n - RECENT_DAYS - BEFORE_DAYS), n - RECENT_DAYS)
    days_before = max(hi - lo, 1)
    before_week = sum(series[lo:hi]) / days_before * 7
    last7 = sum(series[-RECENT_DAYS:])
    tot_before, tot_now = sum(totals[lo:hi]), sum(totals[-RECENT_DAYS:])
    return {
        "clicks_window": sum(series),
        "drop_day": dates[k] if k is not None else None,
        "before_from": dates[lo] if n else None, "before_to": dates[hi - 1] if hi > lo else None,
        "before_week": round(before_week, 1), "last7": last7,
        "lost_week": round(max(0.0, before_week - last7), 1),
        "share_before": sum(series[lo:hi]) / tot_before if tot_before else None,
        "share_now": last7 / tot_now if tot_now else None,
    }


def fix_verdict(baseline, still_count, share_after, window_complete):
    """Dva kroky overenia opravy: 1. zamietnutých pre príčinu < 2 % stavu z auditu (po 1–3 dňoch),
    2. podiel opravených produktov na klikoch v prvom celom týždni po oprave oproti podielu pred prepadom."""
    limit = baseline["count"] * FIX_PASS_PCT / 100
    step1 = still_count < max(limit, 1)
    sb = baseline.get("share_before")
    if share_after is None or not sb:
        step2 = "bez dát"
    elif share_after >= sb * FIX_SHARE_OK:
        step2 = "vrátil sa"
    elif share_after >= sb * FIX_SHARE_PART:
        step2 = "čiastočne"
    else:
        step2 = "nevrátil sa"
    if not window_complete and step2 != "bez dát":
        step2 += " (týždeň po oprave ešte neuplynul, orientačné)"
    return {"step1": step1, "limit": limit, "step2": step2}


def parse_price(value):
    """„1 299,90 €“, „1299.90“, 12.5 → float; None, ak číslo nie je."""
    if isinstance(value, (int, float)):
        return float(value)
    s = re.sub(r"[^0-9,.]", "", str(value or ""))
    if not s:
        return None
    if "," in s and "." in s:
        dec = "," if s.rfind(",") > s.rfind(".") else "."
        s = s.replace("." if dec == "," else ",", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".") if len(s) - s.rfind(",") - 1 in (1, 2) else s.replace(",", "")
    elif s.count(".") > 1:
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


def page_prices(html):
    """Ceny produktu zo stránky: JSON-LD (Offer, AggregateOffer, priceSpecification), itemprop="price" a meta
    product:price:amount. Vracia (ceny, meny). Cenu, ktorú web dopĺňa skriptom až v prehliadači, nevidí."""
    prices, currencies = [], set()

    def walk(node):
        if isinstance(node, list):
            for x in node:
                walk(x)
        elif isinstance(node, dict):
            if "priceCurrency" in node or str(node.get("@type", "")).endswith("Offer"):
                for key in ("price", "lowPrice", "highPrice"):
                    p = parse_price(node.get(key)) if node.get(key) not in (None, "") else None
                    if p:
                        prices.append(p)
                if node.get("priceCurrency"):
                    currencies.add(str(node["priceCurrency"]).upper())
            for v in node.values():
                walk(v)

    for block in re.findall(r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>", html or "", re.S | re.I):
        try:
            walk(json.loads(block.strip(), strict=False))
        except ValueError:
            continue
    for pat in (r"itemprop=[\"']price[\"'][^>]*content=[\"']([^\"']+)", r"content=[\"']([^\"']+)[\"'][^>]*itemprop=[\"']price[\"']",
                r"property=[\"'](?:product|og):price:amount[\"'][^>]*content=[\"']([^\"']+)"):
        for v in re.findall(pat, html or "", re.I):
            p = parse_price(v)
            if p:
                prices.append(p)
    return sorted(set(round(p, 2) for p in prices)), currencies


def price_verdict(prices, feed_price, sale_price=None):
    """Cena na stránke oproti feedu: (stav, vysvetlenie). Stav: zhoda | bežná cena | DPH | nesedí | nenájdená."""
    if not prices:
        return "nenájdená", "cenu na stránke sme nenašli (JSON-LD, itemprop ani meta); možno ju web dopĺňa skriptom"
    if not feed_price:
        return "nenájdená", "feed cenu nemá"
    eff = sale_price or feed_price

    def near(a, b):
        return abs(a - b) <= max(0.011, b * 0.005)

    if any(near(p, eff) for p in prices):
        return "zhoda", ""
    if sale_price and any(near(p, feed_price) for p in prices):
        return "bežná cena", (f"stránka ukazuje bežnú cenu {feed_price:.2f}, feed zľavu {sale_price:.2f} (sale_price): "
                              f"over, či zľava platí, a sale_price_effective_date")
    for r in VAT_RATES:
        if any(near(p, eff * r) or near(p, eff / r) for p in prices):
            return "DPH", f"rozdiel zodpovedá DPH {round((r - 1) * 100)} %: cena vo feede musí byť s DPH ako na stránke"
    p = min(prices, key=lambda x: abs(x - eff))
    diff = (p - eff) / eff * 100
    hint = " Stránka je lacnejšia: zľava bez sale_price vo feede?" if p < eff and not sale_price else ""
    return "nesedí", f"stránka {p:.2f}, feed {eff:.2f} ({diff:+.0f} %).{hint}"


def same_page(url, final_url):
    from urllib.parse import urlsplit
    a, b = urlsplit(url), urlsplit(final_url or url)
    return a.netloc == b.netloc and a.path.rstrip("/") == b.path.rstrip("/")


def check_pages(samples, robots_cache=None, http=None, pause=PAGE_PAUSE):
    """Otvorí vzorku produktových stránok ako bežný prehliadač: stav HTTP, presmerovanie, stránka ochrany proti
    robotom, robots.txt pre Googlebot a Storebot-Google, cena na stránke oproti feedu.

    samples: [{"code", "offer", "url", "price", "sale_price", "currency", "clicks"}]. Googlebota úplne
    nenapodobníme (firewall overuje IP, nielen User-Agent), takže 403 u nás je vodítko, nie dôkaz; rozhoduje
    Merchant Center. Hlavičku Googlebota preto neposielame.
    """
    import requests
    import robots_txt
    from urllib.parse import urlsplit

    http = http or requests.Session()
    robots_cache = {} if robots_cache is None else robots_cache
    throttled_hosts = set()     # web vrátil 429: ďalšie jeho stránky nezaťažujeme, ostanú nevyhodnotené
    out = []
    for i, s in enumerate(samples):
        row = dict(s)
        parts = urlsplit(s["url"])
        host = f"{parts.scheme}://{parts.netloc}"
        if host in throttled_hosts:
            row.update(status=429, throttled=True, skipped=True, redirected=False, challenge=False,
                       price_status="—", price_note="", robots="ok")
            out.append(row)
            continue
        if i:
            time.sleep(pause)
        if host not in robots_cache:
            robots_cache[host] = robots_txt.fetch(host, session=http)
        state, text, _ = robots_cache[host]
        if state == "unreachable":
            row["robots"] = "robots.txt neodpovedá"
        else:
            res = robots_txt.check(text or "", s["url"], ("Googlebot", "Storebot-Google"))
            bad = [f"{a} ({v['rule']})" for a, v in res.items() if not v["allowed"]]
            row["robots"] = "zakazuje " + ", ".join(bad) if bad else "ok"
        try:
            r = http.get(s["url"], timeout=PAGE_TIMEOUT, headers={"User-Agent": PAGE_UA,
                                                                   "Accept-Language": "sk,cs;q=0.8,hu;q=0.6,en;q=0.4"})
            html = r.text
            if r.status_code == 429:
                # Obmedzenie počtu požiadaviek (napr. Shopify cez Cloudflare, retry-after 60 s) hovorí
                # o nás, nie o produkte. Stránku nehodnotíme a ďalšie stránky toho webu vynecháme.
                throttled_hosts.add(host)
                row.update(status=429, throttled=True, redirected=False, challenge=False, price_status="—",
                           price_note="", retry_after=r.headers.get("retry-after"))
                out.append(row)
                continue
            title = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
            row.update(status=r.status_code, final_url=r.url, redirected=not same_page(s["url"], r.url),
                       title=(title.group(1).strip()[:80] if title else ""),
                       challenge=bool(CHALLENGE_RE.search(title.group(1) if title else "") or
                                      (r.status_code in (403, 429, 503) and CHALLENGE_RE.search(html[:20000]))))
            prices, currencies = page_prices(html) if r.ok else ([], set())
            row["page_prices"] = prices[:6]
            row["price_status"], row["price_note"] = price_verdict(prices, s.get("price"), s.get("sale_price")) \
                if r.ok else ("—", "")
            if r.ok and currencies and s.get("currency") and s["currency"] not in currencies:
                row["price_status"] = "nesedí"
                row["price_note"] = f"mena na stránke {','.join(sorted(currencies))}, vo feede {s['currency']}"
        except Exception as exc:  # timeout, TLS, DNS
            row.update(status=None, error=f"{type(exc).__name__}", redirected=False, challenge=False,
                       price_status="—", price_note="")
        out.append(row)
    return out


def page_problem(row):
    """Krátky popis toho, čo na stránke nesedí (prázdny, ak nič)."""
    if row.get("throttled"):
        return ""               # nevyhodnotené, počíta sa zvlášť
    probs = []
    if row.get("status") is None:
        probs.append(f"neodpovedá ({row.get('error')})")
    elif row["status"] >= 400:
        probs.append(f"HTTP {row['status']}" + (" ochrana proti robotom" if row.get("challenge") else ""))
    elif row.get("challenge"):
        probs.append(f"stránka ochrany proti robotom („{row.get('title')}“)")
    if row.get("redirected"):
        probs.append(f"presmeruje na {row.get('final_url')}")
    if row.get("robots", "ok") != "ok":
        probs.append(f"robots.txt {row['robots']}")
    if row.get("price_status") in ("nesedí", "bežná cena", "DPH"):
        probs.append(f"cena: {row['price_note']}")
    return "; ".join(probs)


def product_daily_clicks(ads_id, days=LOST_DAYS, login_customer_id=None):
    """Denné kliky produktov v Shoppingu a PMax do včerajška: (dni vzostupne, {deň: {item_id: kliky}})."""
    from datetime import date, timedelta
    ga = ads_service(login_customer_id)
    end = date.today() - timedelta(days=1)
    start = end - timedelta(days=days - 1)
    dates = [(start + timedelta(days=i)).isoformat() for i in range(days)]
    daily = defaultdict(lambda: defaultdict(int))
    for r in ga.search(customer_id=ads_id, query=f"""
            SELECT segments.date, segments.product_item_id, campaign.advertising_channel_type, metrics.clicks
            FROM shopping_performance_view
            WHERE segments.date BETWEEN '{dates[0]}' AND '{dates[-1]}'
              AND campaign.advertising_channel_type IN ('SHOPPING', 'PERFORMANCE_MAX') AND metrics.clicks > 0"""):
        daily[r.segments.date][r.segments.product_item_id.lower()] += r.metrics.clicks
    return dates, {d: dict(v) for d, v in daily.items()}


def fixes_path(mc):
    return os.path.join(FIXES_DIR, f"{mc}.json")


def save_fix_baseline(mc, day, entries, path=None):
    """Uloží stav príčin z auditu (produkty, podiel pred prepadom) na neskoršie overenie opravy (--verify)."""
    path = path or fixes_path(mc)
    try:
        with open(path, encoding="utf-8") as fh:
            state = json.load(fh)
    except (FileNotFoundError, ValueError):
        state = {}
    state[day] = entries
    state = {d: state[d] for d in sorted(state)[-FIXES_KEEP:]}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(state, fh, ensure_ascii=False, indent=1, sort_keys=True)
    return path


def ads_service(login_customer_id=None):
    from google.ads.googleads.client import GoogleAdsClient
    client = GoogleAdsClient.load_from_dict({
        "client_id": os.environ["GOOGLE_ADS_CLIENT_ID"],
        "client_secret": os.environ["GOOGLE_ADS_CLIENT_SECRET"],
        "refresh_token": os.environ["GOOGLE_ADS_REFRESH_TOKEN"],
        "login_customer_id": login_customer_id or os.environ["GOOGLE_ADS_CUSTOMER_ID"],
        "use_proto_plus": True,
    })
    return client.get_service("GoogleAdsService")


def ads_search_terms(ads_id, days, login_customer_id=None):
    """Platené dopyty Shoppingu a PMax s klikom vo vyhľadávaní (viditeľné; skryté report nevracia)."""
    ga = ads_service(login_customer_id)
    end = time.strftime("%Y-%m-%d", time.localtime(time.time() - 86400))
    start = time.strftime("%Y-%m-%d", time.localtime(time.time() - days * 86400))
    terms = defaultdict(lambda: {"clicks": 0, "cost": 0.0, "conv": 0.0})
    for r in ga.search(customer_id=ads_id, query=f"""
            SELECT campaign_search_term_view.search_term, segments.ad_network_type, metrics.clicks, metrics.cost_micros,
                   metrics.conversions
            FROM campaign_search_term_view
            WHERE segments.date BETWEEN '{start}' AND '{end}'
              AND campaign.advertising_channel_type IN ('SHOPPING', 'PERFORMANCE_MAX') AND metrics.clicks > 0"""):
        if r.segments.ad_network_type.name not in ("SEARCH", "SEARCH_PARTNERS"):
            continue
        t = terms[r.campaign_search_term_view.search_term]
        t["clicks"] += r.metrics.clicks
        t["cost"] += r.metrics.cost_micros / 1e6
        t["conv"] += r.metrics.conversions
    return [{"term": k, **v} for k, v in terms.items()]


def ads_tree_nodes(ads_id, login_customer_id=None):
    """Uzly stromu produktov s item ID v zapnutých kampaniach: Shopping (ad_group_criterion) aj PMax
    (asset_group_listing_group_filter). Vracia [{"campaign", "group", "item", "included"}]."""
    ga = ads_service(login_customer_id)
    nodes = []
    for r in ga.search(customer_id=ads_id, query="""
            SELECT campaign.name, campaign.experiment_type, ad_group.name, ad_group_criterion.negative,
                   ad_group_criterion.listing_group.case_value.product_item_id.value
            FROM ad_group_criterion
            WHERE ad_group_criterion.type = 'LISTING_GROUP' AND ad_group_criterion.status != 'REMOVED'
              AND campaign.status = 'ENABLED' AND campaign.experiment_type = 'BASE' AND ad_group.status = 'ENABLED'"""):
        item = r.ad_group_criterion.listing_group.case_value.product_item_id.value
        if item:
            nodes.append({"campaign": r.campaign.name, "group": r.ad_group.name, "item": item.lower(),
                          "included": not r.ad_group_criterion.negative})
    for r in ga.search(customer_id=ads_id, query="""
            SELECT campaign.name, campaign.experiment_type, asset_group.name, asset_group_listing_group_filter.type,
                   asset_group_listing_group_filter.case_value.product_item_id.value
            FROM asset_group_listing_group_filter
            WHERE campaign.status = 'ENABLED' AND campaign.experiment_type = 'BASE' AND asset_group.status = 'ENABLED'"""):
        item = r.asset_group_listing_group_filter.case_value.product_item_id.value
        if item:
            nodes.append({"campaign": r.campaign.name, "group": r.asset_group.name, "item": item.lower(),
                          "included": r.asset_group_listing_group_filter.type.name != "UNIT_EXCLUDED"})
    return nodes


def dead_tree_ids(nodes, feed_ids):
    """Item ID v strome produktov, ktoré feed nemá: API ich prijme bez chyby, v UI je pri nich
    červený krížik a nula zobrazení. Zahrnutý mŕtvy uzol nič nezobrazuje: produkt s novým ID padne do vetvy
    „ostatné“ (alebo nikam, ak ju strom vylučuje) a zámer vetvy sa stratí. Vylúčený mŕtvy uzol už nič nevylučuje.
    Typicky po zmene tvaru ID vo feede (napr. „-334“ → „-334_…“), keď strom ostal so starými ID.
    Vracia {"nodes", "dead", "by_campaign": {kampaň: {"included": [...], "excluded": [...]}}}."""
    feed_ids = {i.lower() for i in feed_ids}
    by_campaign = defaultdict(lambda: {"included": [], "excluded": []})
    dead = 0
    for n in nodes:
        if n["item"] not in feed_ids:
            dead += 1
            by_campaign[n["campaign"]]["included" if n["included"] else "excluded"].append(n["item"])
    return {"nodes": len(nodes), "dead": dead, "by_campaign": dict(by_campaign)}


def ads_product_states(ads_id, mc=None, login_customer_id=None):
    """Stav produktov podľa Google Ads (shopping_product v rozsahu účtu) a produkty v pozastavených skupinách.

    Vracia (states, paused): states = {item_id: {"eligible": môže bežať aspoň v jednom riadku, "codes": kódy chýb
    spoločné všetkým riadkom produktu}}, paused = {item_id: [kampane, kde je v pozastavenej skupine]}.
    Dotaz s filtrom kampane vracia celý katalóg, nie len cielené produkty: o cielení hovorí stav a dôvod riadku.
    S mc sa berú len produkty tohto Merchant Center (účet môže mať prepojených viac)."""
    ga = ads_service(login_customer_id)
    states = {}
    for r in ga.search(customer_id=ads_id, query="""
            SELECT shopping_product.merchant_center_id, shopping_product.item_id, shopping_product.status,
                   shopping_product.issues
            FROM shopping_product"""):
        p = r.shopping_product
        if mc and str(p.merchant_center_id) != str(mc):
            continue
        codes = {i.error_code for i in p.issues if i.ads_severity.name == "ERROR"}
        st = states.setdefault(p.item_id.lower(), {"eligible": False, "codes": None})
        st["eligible"] |= p.status.name in ("ELIGIBLE", "ELIGIBLE_LIMITED")
        st["codes"] = codes if st["codes"] is None else st["codes"] & codes
    paused = defaultdict(list)
    camps = [(r.campaign.resource_name, r.campaign.name) for r in ga.search(customer_id=ads_id, query="""
            SELECT campaign.resource_name, campaign.name FROM campaign
            WHERE campaign.advertising_channel_type = 'SHOPPING' AND campaign.status = 'ENABLED'
              AND campaign.experiment_type = 'BASE'""")]
    for rn, name in camps:
        for r in ga.search(customer_id=ads_id, query=f"""
                SELECT shopping_product.item_id, shopping_product.issues
                FROM shopping_product WHERE shopping_product.campaign = '{rn}'"""):
            if any(i.error_code == PAUSED_GROUP for i in r.shopping_product.issues):
                item = r.shopping_product.item_id.lower()
                if name not in paused[item]:
                    paused[item].append(name)
    return states, dict(paused)


def zombie_reasons(zero_ids, states, paused, types=None):
    """Prečo sa schválený produkt na sklade nezobrazuje: rozdelí zero_ids (item ID bez zobrazenia) podľa Google Ads.

    not_in_campaign = žiadna zapnutá kampaň ho neinzeruje (rozhodnutie o štruktúre, nie produkt na oživenie),
    paused_group = to isté, no je v pozastavenej skupine niektorej Shopping kampane (stačí ju zapnúť),
    other = iná chyba podľa Ads (kód → produkty), targeted = môže bežať a nezobrazil sa (zombie v pravom zmysle),
    unknown = Ads produkt nevidí. Chyba produktu má prednosť pred „nie je v žiadnej kampani“, ktoré Google pridáva
    navyše. types = {item_id: typ produktu} pre rozpad not_in_campaign."""
    out = {"not_in_campaign": [], "paused_group": {}, "other": defaultdict(list), "targeted": [], "unknown": []}
    for k in zero_ids:
        st = states.get(k)
        if st is None:
            out["unknown"].append(k)
        elif st["eligible"]:
            out["targeted"].append(k)
        else:
            real = sorted((st["codes"] or set()) - {NOT_IN_CAMPAIGN})
            if real:
                out["other"][real[0]].append(k)
            elif k in paused:
                out["paused_group"][k] = paused[k]
            elif NOT_IN_CAMPAIGN in (st["codes"] or set()):
                out["not_in_campaign"].append(k)
            else:
                out["other"]["bez uvedeného dôvodu"].append(k)
    out["other"] = dict(out["other"])
    out["by_type"] = Counter((types or {}).get(k) or "(bez typu)" for k in out["not_in_campaign"]).most_common()
    return out


def ads_tree_labels(ads_id, login_customer_id=None):
    """Custom labely, podľa ktorých delí strom produktov zapnutých kampaní: {index 0–4: [kampane]}."""
    ga = ads_service(login_customer_id)
    used = defaultdict(list)

    def add(index, campaign):
        if index.name.startswith("INDEX") and campaign not in used[int(index.name[-1])]:
            used[int(index.name[-1])].append(campaign)

    for r in ga.search(customer_id=ads_id, query="""
            SELECT campaign.name, campaign.experiment_type,
                   ad_group_criterion.listing_group.case_value.product_custom_attribute.index
            FROM ad_group_criterion
            WHERE ad_group_criterion.type = 'LISTING_GROUP' AND ad_group_criterion.status != 'REMOVED'
              AND campaign.status = 'ENABLED' AND campaign.experiment_type = 'BASE' AND ad_group.status = 'ENABLED'"""):
        add(r.ad_group_criterion.listing_group.case_value.product_custom_attribute.index, r.campaign.name)
    for r in ga.search(customer_id=ads_id, query="""
            SELECT campaign.name, campaign.experiment_type,
                   asset_group_listing_group_filter.case_value.product_custom_attribute.index
            FROM asset_group_listing_group_filter
            WHERE campaign.status = 'ENABLED' AND campaign.experiment_type = 'BASE' AND asset_group.status = 'ENABLED'"""):
        add(r.asset_group_listing_group_filter.case_value.product_custom_attribute.index, r.campaign.name)
    return dict(used)


def label_usage(filled, used):
    """Label oproti stromu produktov. filled = {index: počet produktov s hodnotou}, used = {index: [kampane]}.
    Vracia {index: text}: label, podľa ktorého nič nedelí, je len údaj vo feede; strom deliaci podľa prázdneho labelu
    pošle všetky produkty do vetvy „ostatné“."""
    out = {}
    for i in range(5):
        camps = used.get(i) or []
        if filled.get(i) and camps:
            out[i] = "v strome: " + ", ".join(camps)
        elif filled.get(i):
            out[i] = "v strome NIE (žiadna zapnutá kampaň podľa neho nedelí)"
        elif camps:
            out[i] = "PRÁZDNY, no strom podľa neho delí: " + ", ".join(camps)
    return out


def account_brand(ads_id):
    """Značka e-shopu z konfigurácie (daily-check-config → keyword-monitor-config, pole brand); [] ak nie je."""
    try:
        from search_structure import load_accounts
        return next((a["brand"] for a in load_accounts() if a["customer_id"] == ads_id), [])
    except Exception:
        return []


def ads_performance(ads_id, days, conv_action=None, login_customer_id=None):
    ga = ads_service(login_customer_id)
    if conv_action:
        # Preklep v názve by potichu vynuloval všetky konverzie — radšej skončiť s chybou.
        names = sorted({r.conversion_action.name for r in ga.search(
            customer_id=ads_id,
            query="SELECT conversion_action.name FROM conversion_action WHERE conversion_action.status = 'ENABLED'")})
        if conv_action not in names:
            raise SystemExit(f"Konverzná akcia '{conv_action}' v účte {ads_id} neexistuje. Dostupné: {', '.join(names)}")
    # Explicitné okno do včerajška (rovnaké pre ľubovoľné --days; dnešok je neúplný).
    end = time.strftime("%Y-%m-%d", time.localtime(time.time() - 86400))
    start = time.strftime("%Y-%m-%d", time.localtime(time.time() - days * 86400))
    cur = next(iter(ga.search(customer_id=ads_id, query="SELECT customer.currency_code FROM customer"))).customer.currency_code
    q = f"""SELECT campaign.advertising_channel_type, segments.product_item_id, segments.product_title, metrics.impressions, metrics.clicks,
              metrics.cost_micros, metrics.conversions, metrics.conversions_value
            FROM shopping_performance_view WHERE segments.date BETWEEN '{start}' AND '{end}'
              AND campaign.advertising_channel_type IN ('SHOPPING', 'PERFORMANCE_MAX')"""
    perf = defaultdict(lambda: {"impr": 0, "clicks": 0, "cost": 0.0, "conv": 0.0, "value": 0.0, "title": ""})
    for r in ga.search(customer_id=ads_id, query=q):
        k = r.segments.product_item_id.lower()
        p = perf[k]
        m = r.metrics
        p["impr"] += m.impressions
        p["clicks"] += m.clicks
        p["cost"] += m.cost_micros / 1e6
        p["conv"] += m.conversions
        p["value"] += m.conversions_value
        p["title"] = r.segments.product_title
    if conv_action:
        # Prepočet konverzií len na zvolenú akciu (napr. keď je add_to_cart primárna konverzia)
        for p in perf.values():
            p["conv"], p["value"] = 0.0, 0.0
        date_filter = q.split("WHERE", 1)[1]
        cq = ("SELECT campaign.advertising_channel_type, segments.product_item_id, segments.conversion_action_name, "
              "metrics.conversions, metrics.conversions_value FROM shopping_performance_view WHERE" + date_filter)
        for r in ga.search(customer_id=ads_id, query=cq + " AND metrics.conversions > 0"):
            if r.segments.conversion_action_name == conv_action:
                p = perf[r.segments.product_item_id.lower()]
                p["conv"] += r.metrics.conversions
                p["value"] += r.metrics.conversions_value
    return dict(perf), cur


def run_verify(args, prods):
    """--verify: dva kroky overenia opravy príčiny oproti stavu z auditu (operations/feed-fixes/<mc>.json)."""
    from datetime import date, timedelta
    code = args.verify
    try:
        with open(fixes_path(args.mc), encoding="utf-8") as fh:
            state = json.load(fh)
    except FileNotFoundError:
        raise SystemExit(f"Stav z auditu nie je ({fixes_path(args.mc)}). Najprv audit s --ads.")
    days = [d for d in sorted(state) if code in state[d] and (not args.baseline_date or d == args.baseline_date)]
    if not days:
        raise SystemExit(f"Príčina {code} v uložených auditoch MC {args.mc} nie je. Uložené: "
                         + "; ".join(f"{d}: {', '.join(sorted(v))}" for d, v in sorted(state.items())))
    day = days[-1]
    base = state[day][code]
    now = set()
    for p in prods:
        for iss in p.get("productStatus", {}).get("itemLevelIssues", []):
            if iss.get("code") == code and iss.get("severity") == "DISAPPROVED" \
                    and iss.get("reportingContext") == "SHOPPING_ADS":
                now.add(p.get("offerId", "").lower())
    still = len(set(base["offers"]) & now)
    print(f"=== OVERENIE OPRAVY: {code} ({base['desc'][:60]}) | MC {args.mc}, audit {day} ===")
    print(f"  Zamietnuté pre Shopping v audite: {base['count']} | dnes z tých istých produktov: {still} | "
          f"dnes spolu s touto príčinou: {len(now)}")
    share_after, complete, label = None, True, "posledných 7 dní"
    if args.ads:
        dates, daily = product_daily_clicks(args.ads, LOST_DAYS, args.login_customer_id)
        if args.fix_date:
            start = (date.fromisoformat(args.fix_date) + timedelta(days=1)).isoformat()
            window = [d for d in dates if d >= start][:RECENT_DAYS]
            complete = len(window) == RECENT_DAYS
            label = f"{len(window)} dní po oprave ({window[0]} – {window[-1]})" if window else "po oprave zatiaľ nič"
        else:
            window = dates[-RECENT_DAYS:]
        offers = set(base["offers"])
        fixed = sum(c for d in window for i, c in daily.get(d, {}).items() if i in offers)
        total = sum(sum(daily.get(d, {}).values()) for d in window)
        share_after = fixed / total if total else None
        print(f"  Kliky produktov z auditu, {label}: {fixed} z {total} ({share_after * 100:.1f} %)" if total else
              f"  Kliky, {label}: žiadne dáta")
        ref = (f"Pred prepadom od {base['drop_day']}" if base.get("drop_day")
               else "Porovnávacie obdobie (audit zreteľný prepad nenašiel)")
        print(f"  {ref} ({base.get('before_from')} – {base.get('before_to')}): podiel "
              f"{(base.get('share_before') or 0) * 100:.1f} %, {base.get('before_week', 0):.0f} klikov/týždeň")
    v = fix_verdict(base, still, share_after, complete)
    print(f"  1. krok (po 1–3 dňoch): {'SPLNENÝ' if v['step1'] else 'NESPLNENÝ'} – zostáva {still} zamietnutých, "
          f"hranica pod {max(v['limit'], 1):.1f} ({FIX_PASS_PCT} % z {base['count']}). Stav v MC môže hneď po "
          f"zmene meškať; produkty sa vracajú, keď ich robot znova navštívi.")
    if args.ads:
        print(f"  2. krok (prvý celý týždeň po oprave): podiel {v['step2']}. Celkové kliky obchodu zotavenie neukážu,"
              f" rozpočet sa medzitým presunul na iné produkty.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mc", required=True, help="Merchant Center ID")
    ap.add_argument("--ads", help="Google Ads customer ID (bez pomlčiek) – voliteľné")
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--conv-action", help="počítať len túto konverznú akciu (presný názov), napr. \"Objednávka\"")
    ap.add_argument("--login-customer-id", help="MCC pre Ads účet pod iným MCC (default: GOOGLE_ADS_CUSTOMER_ID)")
    ap.add_argument("--brand", help="časti značky e-shopu oddelené čiarkou (sekcia H); inak z konfigurácie účtu")
    ap.add_argument("--no-pages", action="store_true", help="vynechať B3 (vzorka produktových stránok z webu klienta)")
    ap.add_argument("--verify", metavar="KÓD", help="len overenie opravy príčiny (napr. landing_page_error) oproti "
                                                    "stavu uloženému auditom v operations/feed-fixes/<mc>.json")
    ap.add_argument("--baseline-date", help="pri --verify: audit, s ktorým porovnať (inak posledný s tou príčinou)")
    ap.add_argument("--fix-date", help="pri --verify: deň opravy; 2. krok berie prvých 7 dní po ňom (inak posledných 7)")
    ap.add_argument("--titles", action="store_true", help="len slová do titulkov po produktoch (vyžaduje --ads)")
    ap.add_argument("--titles-group", choices=["spend", "sales", "clicks", "traffic"], default="spend",
                    help="pri --titles: skupina produktov (náklady, predaje, kliky bez konverzií, málo zobrazení)")
    ap.add_argument("--titles-top", type=int, default=20, help="pri --titles: počet produktov vo výbere")
    ap.add_argument("--titles-out", help="pri --titles: cesta k CSV (default clients/<klient>/reports/data/YYYY-MM-DD_<klient>_titulky-<skupina>.csv; účet mimo konfigurácie ./titulky_<mc>_<skupina>.csv)")
    ap.add_argument("--no-planner", action="store_true", help="pri --titles: bez hľadanosti z Keyword Plannera")
    ap.add_argument("--geo", help="pri --titles: krajina pre Keyword Planner (SK, CZ, HU…); inak z konfigurácie")
    ap.add_argument("--lang", help="pri --titles: jazyk pre Keyword Planner (sk, cs, hu…); inak z konfigurácie")
    ap.add_argument("--out")
    ap.add_argument("--no-save", action="store_true",
                    help="nič nezapísať: bez JSON s dátami a bez stavu príčin v operations/feed-fixes/")
    args = ap.parse_args()
    if args.no_save and (args.titles or args.verify or args.out):
        ap.error("--no-save nejde s --titles, --verify ani --out (tie súbor zapisujú alebo čítajú uložený stav)")
    if args.titles and not args.ads:
        ap.error("--titles potrebuje --ads (výkon produktov a platené dopyty)")
    s = session()
    data = {"mc": args.mc, "ads": args.ads, "days": args.days, "date": time.strftime("%Y-%m-%d")}

    # ---------------- A. Prehľad ----------------
    prods = list_products(s, args.mc)
    if args.verify:
        run_verify(args, prods)
        return
    feed_labels = Counter(p.get("feedLabel") for p in prods)
    by_offer = defaultdict(list)
    for p in prods:
        by_offer[p.get("offerId", "").lower()].append(p)
    # Z duplicitných riadkov (viac feed labelov / jazykov) ber reprezentanta, ktorý je pre Shopping
    # najrelevantnejší: schválený a na sklade. Predtým sa bral prvý riadok a schválený variant mohol vypadnúť.
    rank = {"schválené": 0, "čiastočne (niektoré krajiny)": 1, "čaká na kontrolu": 2,
            "ZAMIETNUTÉ": 3, "bez Shopping destinácie": 4}

    def representative(rows):
        return min(rows, key=lambda p: (
            rank.get(shopping_status(p), 9),
            p.get("productAttributes", {}).get("availability", "").upper().replace(" ", "_") != "IN_STOCK"))

    rep_by_offer = {o: representative(v) for o, v in by_offer.items()}
    uniq = list(rep_by_offer.values())
    multi = sum(1 for v in by_offer.values() if len(v) > 1)
    if args.titles:
        import title_words
        perf, cur = ads_performance(args.ads, args.days, args.conv_action, args.login_customer_id)
        brand = [b.strip() for b in args.brand.split(",") if b.strip()] if args.brand else account_brand(args.ads)
        pool = uniq
        if args.titles_group == "traffic":   # málo zobrazení má zmysel len pri produkte, ktorý sa zobrazovať môže
            pool = [p for p in uniq if shopping_status(p) == "schválené" and
                    p.get("productAttributes", {}).get("availability", "").upper().replace(" ", "_") == "IN_STOCK"]
        title_words.run(args, pool, perf, ads_search_terms(args.ads, args.days, args.login_customer_id), brand, cur)
        return
    avail = Counter(p.get("productAttributes", {}).get("availability", "?") for p in uniq)
    print(f"=== A. PREHĽAD FEEDU (MC {args.mc}) ===")
    print(f"Produktov (riadkov): {len(prods)} | unikátnych offer_id: {len(uniq)}"
          + (f" | {multi} offer_id vo viacerých riadkoch (feed label/jazyk) — výkon z Ads sa páruje len cez offer_id"
             if multi else ""))
    print(f"Feed labely: {dict(feed_labels)}" + ("  ⚠️ viac feed labelov – over duplicitné feedy" if len(feed_labels) > 1 else ""))
    print(f"Dostupnosť: {dict(avail)}")
    data["overview"] = {"rows": len(prods), "unique": len(uniq), "feed_labels": dict(feed_labels), "availability": dict(avail)}

    # ---------------- B. Shopping status + issues ----------------
    st = Counter(shopping_status(p) for p in prods)
    in_stock = [p for p in uniq if p.get("productAttributes", {}).get("availability", "").upper().replace(" ", "_") == "IN_STOCK"]
    st_in = Counter(shopping_status(p) for p in in_stock)
    agg = defaultdict(lambda: {"offers": set(), "ctx": set(), "desc": "", "countries": set(), "in_stock": set()})
    in_stock_ids = {p.get("offerId", "").lower() for p in in_stock}
    for p in prods:
        oid = p.get("offerId", "").lower()
        for iss in p.get("productStatus", {}).get("itemLevelIssues", []):
            a = agg[iss.get("code")]
            a["offers"].add(oid)
            a["desc"] = iss.get("description", "")
            if iss.get("severity") == "DISAPPROVED":
                a["ctx"].add(iss.get("reportingContext", ""))
            a["countries"].update(iss.get("applicableCountries", []))
            if oid in in_stock_ids:
                a["in_stock"].add(oid)
    print("\n=== B. STAV PRE SHOPPING ADS ===")
    print(f"Všetky riadky: {dict(st)}")
    print(f"Len produkty NA SKLADE ({len(in_stock)}): {dict(st_in)}")
    print("Problémy (⛔ = blokuje SHOPPING_ADS) | produktov | z toho na sklade:")
    issues_out = []
    for code, a in sorted(agg.items(), key=lambda x: -len(x[1]["offers"])):
        blocks = "SHOPPING_ADS" in a["ctx"]
        issues_out.append({"code": code, "desc": a["desc"], "products": len(a["offers"]), "in_stock": len(a["in_stock"]),
                           "blocks_shopping": blocks, "countries": sorted(a["countries"])[:10]})
        print(f" {'⛔' if blocks else '  '} {len(a['offers']):5} | {len(a['in_stock']):5} | {code} – {a['desc']}"
              f"{' | ' + ','.join(sorted(a['countries'])[:6]) if a['countries'] else ''}")
    data["shopping_status"] = {"all": dict(st), "in_stock": dict(st_in)}
    data["issues"] = issues_out

    # ---------------- B2. Zamietnutia podľa stratených klikov ----------------
    clicks_window = Counter()
    if args.ads:
        dates, daily = product_daily_clicks(args.ads, LOST_DAYS, args.login_customer_id)
        for d in daily.values():
            clicks_window.update(d)
        print(f"\n=== B2. ZAMIETNUTIA PODĽA STRATENÝCH KLIKOV (⛔ príčiny, Shopping+PMax, {LOST_DAYS} dní do {dates[-1]}) ===")
        print("  Kliky dotknutých produktov: týždenný priemer 4 týždňov pred zlomom → posledných 7 dní. Zlom = odhad dňa,"
              " keď kliky klesli (bez zlomu: 4 týždne pred posledným týždňom). Podiel = podiel na klikoch všetkých"
              " produktov, podklad na overenie opravy. Produkt s viacerými príčinami je v každej.")
        impacts, idle, fixes = [], [], {}
        for x in issues_out:
            if not x["blocks_shopping"]:
                continue
            offers = agg[x["code"]]["offers"]
            imp = cause_impact(dates, daily, offers)
            if not imp["clicks_window"]:
                idle.append(f"{x['code']} ({x['products']})")
                continue
            impacts.append((x, imp))
            fixes[x["code"]] = {"desc": x["desc"], "count": x["products"], "offers": sorted(offers),
                                **{k: imp[k] for k in ("drop_day", "before_from", "before_to", "before_week", "last7",
                                                       "share_before")}}
        impacts.sort(key=lambda t: (-t[1]["lost_week"], -t[1]["clicks_window"]))
        share = lambda v: f"{v * 100:.1f} %" if v is not None else "–"  # noqa: E731
        for x, imp in impacts:
            print(f" ⛔ {x['code']} – {x['desc'][:60]} | {x['products']} produktov ({x['in_stock']} na sklade)")
            print(f"       {LOST_DAYS} dní: {imp['clicks_window']} klikov | pred {imp['before_week']:.0f}/týždeň → "
                  f"7 dní {imp['last7']} | stratené ~{imp['lost_week']:.0f} klikov/týždeň | zlom "
                  f"{imp['drop_day'] or 'bez zreteľného zlomu'} | podiel {share(imp['share_before'])} → "
                  f"{share(imp['share_now'])}")
        if not impacts:
            print("  Žiadna ⛔ príčina nemá produkty s klikmi za toto obdobie.")
        if idle:
            print(f"  Bez klikov za {LOST_DAYS} dní (môžu počkať, kým sa neopravia tie vyššie): {', '.join(idle)}")
        if fixes and args.no_save:
            print("  Stav na overenie opravy sa neuložil (--no-save); uloží ho beh auditu bez tohto prepínača.")
        elif fixes:
            path = save_fix_baseline(args.mc, data["date"], fixes)
            print(f"  Stav na overenie opravy: {os.path.relpath(path)}. Po oprave: o 1–3 dni "
                  f"`feed_audit.py --mc {args.mc} --ads {args.ads} --verify <kód>` (počet zamietnutých), po prvom "
                  f"celom týždni to isté s `--fix-date <deň opravy>` (podiel klikov). Termíny do terminy.csv.")
        data["issue_clicks"] = [{"code": x["code"], **imp} for x, imp in impacts]

    # ---------------- B3. Vzorka stránok (landing page a cena) ----------------
    if not args.no_pages:
        samples = []
        for x in issues_out:
            if not PAGE_CODES.search(x["code"] or ""):
                continue
            offers = sorted(agg[x["code"]]["offers"], key=lambda o: (-clicks_window.get(o, 0), o not in in_stock_ids, o))
            for o in offers[:PAGE_SAMPLE]:
                a = rep_by_offer.get(o, {}).get("productAttributes", {})
                if not a.get("link"):
                    continue
                samples.append({"code": x["code"], "offer": o, "url": a["link"], "clicks": clicks_window.get(o, 0),
                                "price": money((a.get("price") or {}).get("amountMicros")),
                                "sale_price": money((a.get("salePrice") or {}).get("amountMicros")),
                                "currency": (a.get("price") or {}).get("currencyCode"),
                                "sale_dates": a.get("salePriceEffectiveDate")})
        samples = samples[:PAGE_MAX]
        if samples:
            print(f"\n=== B3. VZORKA STRÁNOK (landing page a cena, {len(samples)} stránok ako bežný prehliadač) ===")
            print("  Googlebota úplne nenapodobníme (firewall overuje IP), 403 u nás je vodítko, nie dôkaz. Cena zo"
                  " stránky: JSON-LD, itemprop, meta; cenu dopĺňanú skriptom nevidíme.")
            pages = check_pages(samples)
            by_code = defaultdict(list)
            for r in pages:
                by_code[r["code"]].append(r)
            for code, rows in by_code.items():
                c = Counter()
                for r in rows:
                    if r.get("throttled"):
                        c["nevyhodnotené (web obmedzil požiadavky, 429)"] += 1
                        continue
                    c["HTTP chyba"] += bool(r.get("status") is None or (r.get("status") or 0) >= 400)
                    c["ochrana proti robotom"] += bool(r.get("challenge"))
                    c["presmerovanie"] += bool(r.get("redirected"))
                    c["robots.txt"] += r.get("robots", "ok") != "ok"
                    c["cena nesedí"] += r.get("price_status") in ("nesedí", "bežná cena", "DPH")
                    c["cena nenájdená"] += r.get("price_status") == "nenájdená"
                found = any(c.values())
                no_dates = sum(1 for r in rows if r.get("sale_price") and not r.get("sale_dates"))
                print(f"  {code}: {len(rows)} stránok | " + ", ".join(f"{k} {v}" for k, v in c.items() if v)
                      + ("" if found else "bez nálezu na vzorke (Google mohol stránku vidieť inak, napr. výpadok "
                                          "servera alebo inú cenu v čase kontroly)")
                      + (f" | tip: zľava bez sale_price_effective_date {no_dates} (pri časovo obmedzenej akcii "
                         f"dátumy doplniť, inak zľava platí, kým ju feed nezruší)" if no_dates and "price" in code else ""))
                for r in rows:
                    prob = page_problem(r)
                    if prob:
                        print(f"     {r['clicks']:4} klik | {r['offer'][:24]} | {prob} | {r['url'][:90]}")
            data["page_sample"] = pages

    # ---------------- B6. Budúce vynútenie ----------------
    perf, cur = ({}, "")
    if args.ads:
        perf, cur = ads_performance(args.ads, args.days, args.conv_action, args.login_customer_id)
    upcoming = upcoming_enforcement(agg, perf, time.strftime("%Y-%m-%d"))
    if upcoming:
        print(f"\n=== B6. BUDÚCE VYNÚTENIE (dnes bez dopadu, od termínu zamietnutie) ===")
        for u in upcoming:
            cost = (f" | za {args.days} dní {u['cost']:.0f} {cur} ({pct(u['cost'], u['total_cost'])} nákladov "
                    f"Shoppingu a PMax), {u['clicks']} klikov ({pct(u['clicks'], u['total_clicks'])})" if args.ads else "")
            print(f" ⏳ {u['code']} – od {u['date']} (o {u['days_left']} dní): {u['products']} produktov, "
                  f"{u['in_stock']} na sklade{cost}")
            print(f"    Čo urobiť: {u['fix']}. Zdroj: {u['source']}")
            for o in u["top"]:
                print(f"     {o['cost']:8.1f} {cur} | {o['clicks']:4} klik | {o['offer'][:24]} | {o['title'][:60]}")
        data["upcoming_enforcement"] = upcoming

    # ---------------- C. Pokrytie atribútov ----------------
    def has(p, key):
        v = p.get("productAttributes", {}).get(key)
        return bool(v) and v != [] and v != {}
    fields = ["title", "description", "imageLink", "additionalImageLinks", "brand", "gtins", "mpn", "condition",
              "googleProductCategory", "productTypes", "salePrice", "shippingWeight", "itemGroupId",
              "productHighlights", "productDetails", "color", "size", "material",
              "customLabel0", "customLabel1", "customLabel2", "customLabel3", "customLabel4"]
    cov = {f: sum(1 for p in uniq if has(p, f)) for f in fields}
    ident_false = sum(1 for p in uniq if p.get("productAttributes", {}).get("identifierExists") is False)
    cond = Counter(p.get("productAttributes", {}).get("condition", "(chýba)") for p in uniq)
    desc_short = sum(1 for p in uniq if len(p.get("productAttributes", {}).get("description", "") or "") < 150)
    print("\n=== C. POKRYTIE ATRIBÚTOV (unikátne produkty) ===")
    for f in fields:
        print(f"  {f:22} {cov[f]:5}  {pct(cov[f], len(uniq))}")
    print(f"  identifierExists=false: {ident_false} | condition: {dict(cond)} | popis < 150 znakov: {desc_short}")
    data["coverage"] = {**cov, "identifierExists_false": ident_false, "condition": dict(cond), "desc_short": desc_short, "n": len(uniq)}
    data["conversational"] = conversational_coverage(uniq)
    print_conversational(data["conversational"])

    # ---------------- D. Titulky ----------------
    titles = [(p.get("offerId", "").lower(), p.get("productAttributes", {}).get("title", "") or "",
               (p.get("productAttributes", {}).get("brand") or "").lower()) for p in uniq]
    lens = Counter("<30" if len(t) < 30 else "30–69" if len(t) < 70 else "70–150" if len(t) <= 150 else ">150" for _, t, _ in titles)
    no_brand = [(o, t) for o, t, b in titles if b and b not in t.lower()]
    no_digits = [(o, t) for o, t, _ in titles if not re.search(r"\d", t)]
    promo = [(o, t) for o, t, _ in titles if PROMO_RE.search(t)]
    caps = [(o, t) for o, t, _ in titles if len(t) > 10 and t.upper() == t]
    dup = [t for t, c in Counter(t for _, t, _ in titles).items() if c > 1]
    print("\n=== D. TITULKY ===")
    print(f"  Dĺžka: {dict(lens)} | priemer {sum(len(t) for _, t, _ in titles) / max(len(titles), 1):.0f} znakov")
    print(f"  Bez značky v titulku (hoci brand vyplnený): {len(no_brand)}  napr. {[t for _, t in no_brand[:3]]}")
    print(f"  Bez čísla (model/rozmer/objem): {len(no_digits)}  napr. {[t for _, t in no_digits[:3]]}")
    print(f"  Promo text / výkričník / %: {len(promo)}  napr. {[t for _, t in promo[:3]]}")
    print(f"  CELÉ VEĽKÝMI: {len(caps)} | Duplicitné titulky: {len(dup)}  napr. {dup[:3]}")
    data["titles"] = {"lengths": dict(lens), "no_brand": len(no_brand), "no_digits": len(no_digits), "promo": len(promo),
                      "caps": len(caps), "duplicates": len(dup), "examples": {"no_brand": no_brand[:10], "no_digits": no_digits[:10],
                                                                               "promo": promo[:10], "dup": dup[:10]}}

    # Druh produktu v titulku: posledný stupeň productTypes. Po druhoch, lebo časť productTypes sú len kategórie
    # („Stavebná chémia“), ktoré v titulku byť nemusia; to rozhodne človek pri čítaní.
    by_type = defaultdict(lambda: Counter())
    examples = defaultdict(list)
    for p in uniq:
        a = p.get("productAttributes", {})
        types = a.get("productTypes") or []
        r = type_in_title(a.get("title", "") or "", types)
        key = types[0].split(">")[-1].strip() if types else "(bez productTypes)"
        by_type[key][r["status"]] += 1
        if r["status"] in ("missing", "partial", "late") and len(examples[r["status"]]) < 8:
            examples[r["status"]].append((p.get("offerId", "").lower(), a.get("title", ""), r["missing"], r["pos"]))
    total = Counter()
    for c in by_type.values():
        total.update(c)
    print(f"  Druh produktu (posledný stupeň productTypes) v titulku: chýba celý {total['missing']}, chýba časť "
          f"{total['partial']}, až za {TITLE_VISIBLE}. znakom {total['late']}, v poriadku {total['ok']}, "
          f"bez productTypes {total['no_type']}")
    flagged = sorted(((k, c) for k, c in by_type.items() if c["missing"] + c["partial"] + c["late"]),
                     key=lambda x: -(x[1]["missing"] + x[1]["partial"] + x[1]["late"]))
    for k, c in flagged[:12]:
        n = sum(c.values())
        print(f"     {k[:60]}: {n} produktov | chýba celý {c['missing']}, časť {c['partial']}, neskoro {c['late']}")
    for status, label in (("missing", "chýba celý"), ("partial", "chýba časť"), ("late", f"až za {TITLE_VISIBLE}. znakom")):
        for o, t, miss, pos in examples[status][:3]:
            extra = f" → chýba: {', '.join(miss)}" if status == "partial" else f" → pozícia {pos}" if status == "late" else ""
            print(f"     [{label}] {t[:80]}{extra}")
    data["titles"]["product_type"] = {"total": dict(total), "by_type": {k: dict(c) for k, c in by_type.items()},
                                      "examples": {k: v for k, v in examples.items()}}

    # ---------------- E. Výkon v Ads ----------------
    if args.ads:            # perf a cur načítané v B6
        tot_cost = sum(v["cost"] for v in perf.values())
        approved_in_stock = [p for p in in_stock if shopping_status(p) == "schválené"]
        zero = [p for p in approved_in_stock if perf.get(p.get("offerId", "").lower(), {}).get("impr", 0) == 0]
        spend_no_conv = sorted([(k, v) for k, v in perf.items() if v["conv"] < 0.5 and v["cost"] > 0],
                               key=lambda x: -x[1]["cost"])
        top = sorted(perf.items(), key=lambda x: -x[1]["cost"])[:15]
        ctr_len = defaultdict(lambda: [0, 0])
        for k, v in perf.items():
            L = len(v["title"])
            b = "<30" if L < 30 else "30–69" if L < 70 else "70+"
            ctr_len[b][0] += v["impr"]
            ctr_len[b][1] += v["clicks"]
        print(f"\n=== E. VÝKON V ADS ({args.ads}, posledných {args.days} dní, {cur}, len Shopping+PMax"
              f"{', konverzie: ' + args.conv_action if args.conv_action else ', všetky primárne konverzie'}) ===")
        print(f"  Produktov so zobrazeniami: {sum(1 for v in perf.values() if v['impr'])} | náklad spolu {tot_cost:.0f} {cur}")
        # Zombie = schválený, na sklade, bez zobrazenia (nedostáva peniaze). Míňajú bez konverzie je iná skupina:
        # peniaze dostávajú, nepredávajú. Zjednotené 21. 10. 2026 (playbook feed-audit, sekcia E).
        print(f"  Zombie (schválené NA SKLADE bez jediného zobrazenia): {len(zero)} z {len(approved_in_stock)}"
              f"  napr. {[p.get('productAttributes', {}).get('title', '')[:50] for p in zero[:5]]}")
        zero_ids = [p.get("offerId", "").lower() for p in zero]
        types = {p.get("offerId", "").lower(): ((p.get("productAttributes", {}).get("productTypes") or [""])[0]
                                                .split(">")[0].strip()) for p in approved_in_stock}
        zr = zombie_reasons(zero_ids, *ads_product_states(args.ads, args.mc, args.login_customer_id), types)
        if zero:
            stock_by_type = Counter(types[k] or "(bez typu)" for k in types)
            print(f"  Z nich podľa Google Ads: nie je v žiadnej kampani {len(zr['not_in_campaign'])} (rozhodnutie "
                  f"o štruktúre, nie zombie) | v pozastavenej skupine {len(zr['paused_group'])} | iná chyba "
                  f"{sum(len(v) for v in zr['other'].values())} | cielené a bez zobrazenia {len(zr['targeted'])} "
                  f"(zombie v pravom zmysle) | Ads produkt nevidí {len(zr['unknown'])}")
            if zr["by_type"]:
                print("     mimo kampaní podľa typu produktu: " + "; ".join(
                    f"{t} {n} z {stock_by_type[t]}" for t, n in zr["by_type"][:10]))
            for camp, n in Counter(c for v in zr["paused_group"].values() for c in v).most_common(5):
                print(f"     pozastavená skupina v kampani {camp[:60]}: {n} produktov")
            for code, items in sorted(zr["other"].items(), key=lambda x: -len(x[1]))[:5]:
                print(f"     iná chyba podľa Ads: {code}: {len(items)} produktov")
            if zr["targeted"]:
                tl = {p.get("offerId", "").lower(): p.get("productAttributes", {}).get("title", "") for p in zero}
                print(f"     cielené bez zobrazenia napr. {[tl[k][:50] for k in zr['targeted'][:5]]}")
        nc = sum(v["cost"] for _, v in spend_no_conv)
        print(f"  Míňajú bez konverzie (nie zombie, dostávajú peniaze): {len(spend_no_conv)} produktov, {nc:.0f} {cur} "
              f"({pct(nc, tot_cost)} nákladov). Top:")
        for k, v in spend_no_conv[:8]:
            print(f"     {v['cost']:8.1f} {cur} | {v['clicks']:4} klik | {v['title'][:60]}")
        print("  CTR podľa dĺžky titulku: " + ", ".join(
            f"{b}: {pct(c, i)} ({i} impr)" for b, (i, c) in sorted(ctr_len.items())))
        print("  Top 15 produktov podľa nákladov:")
        for k, v in top:
            roas = v["value"] / v["cost"] if v["cost"] else 0
            print(f"     {v['cost']:8.1f} {cur} | ROAS {roas:5.1f} | CTR {pct(v['clicks'], v['impr']):>5} | {v['title'][:60]}")
        data["ads"] = {"currency": cur, "total_cost": tot_cost, "zero_impr_in_stock": len(zero),
                       "approved_in_stock": len(approved_in_stock),
                       "zero_impr_examples": [p.get("productAttributes", {}).get("title") for p in zero[:20]],
                       "zero_impr_reasons": zr,
                       "spend_no_conv": [(k, v) for k, v in spend_no_conv[:30]], "top": top,
                       "ctr_by_title_len": {b: {"impr": i, "clicks": c} for b, (i, c) in ctr_len.items()}}

        # ---------------- H. Dopyty oproti titulkom ----------------
        brand = [b.strip() for b in args.brand.split(",") if b.strip()] if args.brand else account_brand(args.ads)
        cov_q = query_title_coverage(ads_search_terms(args.ads, args.days, args.login_customer_id),
                                     [p.get("productAttributes", {}).get("title", "") for p in uniq], brand)
        t = cov_q["totals"]
        print(f"\n=== H. PLATENÉ DOPYTY OPROTI TITULKOM (Shopping+PMax, s klikom, bez brandu, {args.days} dní) ===")
        print(f"  Značka e-shopu: {', '.join(brand) if brand else 'nezadaná (--brand), brandové dopyty sa rátajú'}"
              f" | brandových dopytov vynechaných: {t['brand_queries']}")
        print(f"  Dopyt má slovo z niektorého titulku (zhoda na kmeni): {t['covered_queries']} z {t['queries']} dopytov "
              f"({pct(t['covered_queries'], t['queries'])}), {pct(t['covered_clicks'], t['clicks'])} klikov, "
              f"{pct(t['covered_cost'], t['cost'])} nákladov")
        print(f"  Slová z dopytov, ktoré v titulkoch nie sú (podľa nákladov; podklad pre doplnkový feed, nie pokyn:"
              f" pri slove posúď, či ho e-shop predáva):")
        for m in cov_q["missing"][:QUERY_TOP]:
            print(f"     {m['cost']:8.1f} {cur} | {m['clicks']:4} klik | {m['conv']:5.1f} konv | {m['queries']:3} dopytov "
                  f"| {m['word']}  (napr. „{m['example'][:50]}“)")
        print("  Dopyty bez jediného slova z titulkov (top podľa nákladov):")
        for q in cov_q["uncovered"][:10]:
            print(f"     {q['cost']:8.1f} {cur} | {q['clicks']:4} klik | {q['conv']:5.1f} konv | {q['term'][:70]}")
        data["query_coverage"] = {"brand": brand, "totals": t, "missing": cov_q["missing"][:100],
                                  "uncovered": cov_q["uncovered"][:100]}

        # ---------------- I. Strom produktov oproti feedu ----------------
        tree = dead_tree_ids(ads_tree_nodes(args.ads, args.login_customer_id),
                             [p.get("offerId", "") for p in prods])
        print(f"\n=== I. STROM PRODUKTOV OPROTI FEEDU (zapnuté Shopping a PMax kampane, uzly s item ID) ===")
        if not tree["nodes"]:
            print("  Stromy nedelia produkty podľa item ID (len štítky, kategórie, značka…), kontrola sa nevzťahuje.")
        else:
            print(f"  Uzlov s item ID: {tree['nodes']} | item ID, ktoré feed v MC {args.mc} nemá: {tree['dead']}")
            for camp, d in sorted(tree["by_campaign"].items(), key=lambda x: -len(x[1]["included"])):
                print(f"     {camp[:60]}: zahrnuté {len(d['included'])} (nič nezobrazujú, produkt padá do "
                      f"„ostatné“), vylúčené {len(d['excluded'])} (už nič nevylučujú)  "
                      f"napr. {(d['included'] or d['excluded'])[:5]}")
            if tree["dead"]:
                print("  Vetvu prestav z aktuálnych ID feedu (zmenil sa formát ID? porovnaj s A. Prehľadom).")
            if tree["dead"]:
                print("  Ak je účet prepojený s viacerými MC, over ID aj v nich, než vetvu prestavíš.")
        data["tree_vs_feed"] = tree

    # ---------------- F. Ceny vs. trh ----------------
    print("\n=== F. CENY VS. TRH (price_competitiveness_product_view) ===")
    try:
        rows = report(s, args.mc, "SELECT id, offer_id, title, price, benchmark_price, report_country_code "
                                  "FROM price_competitiveness_product_view")
        gt = cov["gtins"]
        print(f"  Riadkov s benchmarkom: {len(rows)} (produkty s GTIN: {gt} z {len(uniq)})")
        above = []
        for r in rows:
            v = r.get("priceCompetitivenessProductView", {})
            pr = money(v.get("price", {}).get("amountMicros"))
            bm = money(v.get("benchmarkPrice", {}).get("amountMicros"))
            if pr and bm:
                diff = (pr - bm) / bm * 100
                cost = perf.get((v.get("offerId") or "").lower(), {}).get("cost", 0)
                above.append((diff, cost, v.get("title", "")[:55], pr, bm))
        above.sort(key=lambda x: (-(x[1] > 0), -x[0]))
        n_above = sum(1 for a in above if a[0] > 5)
        print(f"  Drahší ako trh o >5 %: {n_above} | lacnejší o >5 %: {sum(1 for a in above if a[0] < -5)}")
        for d, c, t, pr, bm in [a for a in above if a[0] > 5][:12]:
            print(f"     {d:+5.0f} % | náklad {c:7.1f} | cena {pr:.2f} vs. trh {bm:.2f} | {t}")
        data["price_benchmark"] = {"rows": len(rows), "above_5pct": n_above, "list": above[:50]}
        if not rows:
            print("  Prázdne: typicky chýbajúce GTIN alebo nesplnená spôsobilosť pre market insights v MC.")
    except SystemExit as e:
        print(f"  Nedostupné: {e}")
        data["price_benchmark"] = {"error": str(e)}

    # ---------------- G. Custom labels ----------------
    print("\n=== G. CUSTOM LABELS – HODNOTY ===")
    cl, filled = {}, {}
    for i in range(5):
        c = Counter(p.get("productAttributes", {}).get(f"customLabel{i}") for p in uniq if has(p, f"customLabel{i}"))
        cl[i] = c.most_common(8)
        filled[i] = sum(c.values())
        print(f"  custom_label_{i}: {pct(sum(c.values()), len(uniq))} | {c.most_common(6)}")
    data["custom_labels"] = cl
    if args.ads:
        usage = label_usage(filled, ads_tree_labels(args.ads, args.login_customer_id))
        for i, text in sorted(usage.items()):
            print(f"  custom_label_{i} {text}")
        if not usage:
            print("  Žiadny label nie je vyplnený a žiadny strom podľa labelu nedelí.")
        data["custom_labels_in_tree"] = usage

    if args.no_save:
        return
    out = args.out or f"feed_audit_{args.mc}_{data['date']}.json"
    json.dump(data, open(out, "w"), ensure_ascii=False, indent=1, default=list)
    print(f"\nDáta uložené: {out}")


if __name__ == "__main__":
    main()
