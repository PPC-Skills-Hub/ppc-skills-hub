"""
Slová do titulkov po produktoch – režim `feed_audit.py --titles`.

Účel:
  Sekcia H auditu feedu hovorí, ktoré hľadané slová chýbajú v titulkoch za celý účet. Tento modul to isté robí
  po produktoch: vyberie skupinu produktov, priradí im platené dopyty Shoppingu a PMax a vypíše slová, ktoré ľudia
  hľadajú a titulok ich nemá. Výstup je podklad pre návrh nových titulkov do doplnkového feedu, nie hotové titulky:
  tie píše Claude podľa Shopping skillu a schvaľuje človek.

Ako sa dopyt priradí produktu:
  Google Ads nevracia dvojicu dopyt × produkt. Dopyt bez brandu sa preto priradí každému produktu, s ktorým má
  spoločné aspoň 2 významné slová (dopyt s jedným významným slovom 1) v titulku alebo v productTypes; zhoda je
  na kmeni slova ako v sekcii H. Kliky a náklady pri slove sú teda kliky DOPYTOV, ku ktorým produkt patrí, nie kliky
  produktu, a ten istý dopyt sa ráta viacerým produktom. Slovo, ktoré rozlišuje varianty (farba, rozmer), sa takto
  ponúkne aj produktu, ktorý ním nie je; preto stĺpec „v titulkoch druhu“ a povinná kontrola človekom.
  Dopyt, ktorému v produkte chýba slovo z názvu iného druhu vo feede, sa nepriradí (hľadá iný tovar).

Skupiny výberu (--titles-group):
  spend    najvyššie náklady (predvolené)
  sales    najvyššia hodnota konverzií (bez hodnoty počet konverzií)
  clicks   veľa klikov, málo konverzií: z 3× toľkých najklikanejších tie s najnižšou mierou konverzie
  traffic  málo zobrazení oproti vlastnému druhu: pod 25 % mediánu zobrazení produktov toho istého productTypes

Použitie (spúšťa sa cez feed_audit.py, modul sám sa nespúšťa):
  python3 scripts/feed_audit.py --mc 123456789 --ads 1000403257 --titles [--titles-group spend] [--titles-top 20]
                                [--days 30] [--no-planner] [--geo SK --lang sk] [--titles-out súbor.csv]

Výstup:
  - stdout: výber a jeho podiel na nákladoch, hľadanosť značiek, po produktoch chýbajúce slová a dopyty,
  - CSV (UTF-8 s BOM) so stĺpcami pre Sheet návrhov: id, title, výkon, chýbajúce slová, dopyty, novy_title,
    zdovodnenie (posledné dva prázdne, vyplní sa pri návrhu).
  Len číta. Keyword Planner je zadarmo, má prísny limit volaní: jedno volanie na beh, najviac PLANNER_MAX fráz.
"""
import csv
import json
import os
import re
from collections import defaultdict
from statistics import median

from feed_audit import QUERY_STOPWORDS, TITLE_VISIBLE, fold, word_stem

TITLES_TOP = 20            # produktov vo výbere
MIN_SHARED = 2             # spoločné významné slová dopytu a produktu; dopyt s jedným slovom 1
WORDS_PER_PRODUCT = 8      # chýbajúcich slov na produkt vo výpise
QUERIES_PER_PRODUCT = 3    # príkladov dopytov na produkt (idú aj do Keyword Plannera)
CLICKS_POOL = 3            # skupina clicks: výber z 3× toľkých najklikanejších produktov
TRAFFIC_TYPE_MIN = 50      # skupina traffic: druh musí mať medián aspoň 50 zobrazení, inak niet s čím porovnať
TRAFFIC_RATIO = 0.25       # …a produkt pod 25 % mediánu svojho druhu
PLANNER_MAX = 400          # fráz do jedného volania Keyword Plannera
WORD_MIN_CLICKS = 3        # slovo sa vypíše od 3 klikov dopytov alebo od 1 konverzie; pod tým je to šum
# Slová dopytu, ktoré o produkte nič nehovoria a v H ostávajú (tam sa rátajú náklady dopytov, nie návrh titulku).
EXTRA_STOPWORDS = {"najlacnejsi", "najlacnejsie", "najlacnejsia", "nejlevnejsi", "kolko", "kolik", "stoji", "stoja",
                   "navod", "montaz", "rozmery", "skusenosti", "zkusenosti", "diskusia", "diskuze"}
# Obchody a trhoviská, ktoré ľudia píšu do dopytu („reflektory obi“). Do titulku nepatria; či sa oplatí dopyt
# vylúčiť, rieši sekcia H a playbook negatív. Zoznam je orientačný, konkurentov klienta dopĺňa posúdenie človekom.
RETAILERS = {"obi", "hornbach", "bauhaus", "baumax", "merkury", "market", "ikea", "jysk", "lidl", "kaufland", "tesco",
             "alza", "mall", "datart", "nay", "heureka", "allegro", "emag", "mountfield", "stavmat", "mobelix", "kika",
             "sconto", "decodom", "asko", "siko", "dek", "praktiker", "leroy", "merlin", "amazon", "temu", "aliexpress"}
GROUPS = ("spend", "sales", "clicks", "traffic")
GROUP_NAMES = {"spend": "najvyššie náklady", "sales": "najvyššie predaje", "clicks": "veľa klikov, málo konverzií",
               "traffic": "málo zobrazení oproti vlastnému druhu"}
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def tokens(text):
    return re.findall(r"[a-z0-9]+", fold(text or ""))


def key_of(word):
    """Kľúč zhody ako v sekcii H: kmeň slova, slovo do 3 znakov celé."""
    return word_stem(word) if len(word) > 3 else word


def prefixes_of(texts):
    """Všetky predpony (od 3 znakov) slov v textoch; kmeň dopytu sa hľadá medzi nimi."""
    out = set()
    for t in texts:
        for tok in tokens(t):
            out.update(tok[:i] for i in range(3, len(tok) + 1))
    return out


def prepare_queries(queries, brand):
    """Dopyty bez brandu s významnými slovami: [{"term", "words", "clicks", "cost", "conv"}]."""
    brand_words = {w for b in brand for w in tokens(b)}
    brand_compact = {fold(b).replace(" ", "").replace(".", "") for b in brand}
    out = []
    for q in queries:
        key = fold(q["term"])
        if any(b and b in key.replace(" ", "") for b in brand_compact):
            continue
        words = []
        for w in tokens(key):
            if (len(w) >= 3 and not w.isdigit() and w not in QUERY_STOPWORDS and w not in EXTRA_STOPWORDS
                    and w not in brand_words and w not in words):
                words.append(w)
        if words:
            out.append({**q, "words": words})
    return out


def product_rows(feed_products, perf):
    """Produkty feedu (reprezentant na offer_id) s výkonom: jeden slovník na produkt."""
    rows = []
    for p in feed_products:
        a = p.get("productAttributes", {})
        oid = p.get("offerId", "")
        m = perf.get(oid.lower(), {})
        types = a.get("productTypes") or []
        rows.append({"id": oid, "title": a.get("title") or "", "types": types, "brand": a.get("brand") or "",
                     "type": types[0].split(">")[-1].strip() if types else "",
                     "impr": m.get("impr", 0), "clicks": m.get("clicks", 0), "cost": m.get("cost", 0.0),
                     "conv": m.get("conv", 0.0), "value": m.get("value", 0.0)})
    return rows


def select_products(rows, group="spend", top=TITLES_TOP):
    """Výber skupiny produktov podľa jedného zo štyroch kritérií."""
    if group == "spend":
        return sorted((r for r in rows if r["cost"] > 0), key=lambda r: -r["cost"])[:top]
    if group == "sales":
        metric = "value" if any(r["value"] > 0 for r in rows) else "conv"
        return sorted((r for r in rows if r[metric] > 0), key=lambda r: -r[metric])[:top]
    if group == "clicks":
        pool = sorted((r for r in rows if r["clicks"] > 0), key=lambda r: -r["clicks"])[:top * CLICKS_POOL]
        return sorted(pool, key=lambda r: (r["conv"] / r["clicks"], -r["clicks"]))[:top]
    if group == "traffic":
        by_type = defaultdict(list)
        for r in rows:
            if r["type"]:
                by_type[r["type"]].append(r["impr"])
        med = {t: median(v) for t, v in by_type.items() if len(v) >= 3}
        picked = []
        for r in rows:
            m = med.get(r["type"], 0)
            if m >= TRAFFIC_TYPE_MIN and r["impr"] < m * TRAFFIC_RATIO:
                picked.append({**r, "type_median": m})
        return sorted(picked, key=lambda r: (r["impr"] / r["type_median"], -r["type_median"]))[:top]
    raise ValueError(f"Neznáma skupina {group}")


def type_title_index(rows):
    """Pre každý druh (posledný stupeň productTypes) predpony slov každého titulku: podiel slova v titulkoch druhu."""
    idx = defaultdict(list)
    for r in rows:
        idx[r["type"]].append(prefixes_of([r["title"]]))
    return idx


def type_vocab(rows):
    """Kľúče slov z názvu druhu (posledný stupeň productTypes) pre každý druh vo feede.

    Dopyt, ktorému v produkte chýba slovo z názvu INÉHO druhu, hľadá iný tovar („žiarovky na plastové okná“ nie je
    dopyt na tesnenie na plastové okná, hoci majú dve spoločné slová) a produktu sa nepriradí.
    """
    vocab = defaultdict(set)
    for r in rows:
        if r["type"]:
            vocab[r["type"]].update(key_of(w) for w in tokens(r["type"]) if len(w) >= 3 and not w.isdigit())
    return vocab


def feed_brand_words(rows):
    """Slová značiek z atribútu brand celého feedu (od 3 znakov, nie čísla)."""
    return {w for r in rows for w in tokens(r["brand"]) if len(w) >= 3 and not w.isdigit()}


def late_words(title, words):
    """Slová dopytov, ktoré titulok má, ale až za viditeľnou časťou (TITLE_VISIBLE znakov)."""
    folded = fold(title)
    late = []
    for w in words:
        hit = re.search(r"(?<![a-z0-9])" + re.escape(key_of(w)), folded)
        if hit and hit.start() >= TITLE_VISIBLE and w not in late:
            late.append(w)
    return late


def product_words(product, queries, type_index, brand_words, vocab=None):
    """Chýbajúce slová jedného produktu z dopytov, ku ktorým patrí.

    Vracia {"assigned", "missing": [{"word", "clicks", "cost", "conv", "queries", "example", "type_share",
    "other_brand", "retailer"}], "queries": [dopyty s chýbajúcim slovom], "late": [slová za 70. znakom]}.
    """
    title_pref = prefixes_of([product["title"]])
    match_pref = title_pref | prefixes_of(product["types"])
    own_brand = set(tokens(product["brand"]))
    siblings = type_index.get(product["type"], [])
    own_type = {key_of(w) for ty in product["types"] for w in tokens(ty)}
    foreign = set().union(*(v for ty, v in (vocab or {}).items() if ty != product["type"])) - own_type
    missing = defaultdict(lambda: {"clicks": 0, "cost": 0.0, "conv": 0.0, "queries": 0, "example": "",
                                   "forms": defaultdict(int)})
    with_gap, present, assigned = [], [], 0
    for q in queries:
        shared = [w for w in q["words"] if key_of(w) in match_pref]
        if len(shared) < min(MIN_SHARED, len(q["words"])):
            continue
        absent = [w for w in q["words"] if key_of(w) not in title_pref]
        if any(key_of(w) in foreign for w in absent):     # dopyt na iný druh tovaru
            continue
        assigned += 1
        present += [w for w in q["words"] if key_of(w) in title_pref]
        if absent:
            with_gap.append({"term": q["term"], "clicks": q["clicks"], "cost": q["cost"], "conv": q["conv"],
                             "absent": absent})
        for w in absent:
            m = missing[key_of(w)]                        # tvary jedného slova (notebook, notebooky) spolu
            m["forms"][w] += q["clicks"]
            m["clicks"] += q["clicks"]
            m["cost"] += q["cost"]
            m["conv"] += q["conv"]
            m["queries"] += 1
            if not m["example"]:
                m["example"] = q["term"]
    # Tvary jedného slova majú rôzne dlhý kmeň (notebo / noteboo): kratší kmeň, ktorý je predponou dlhšieho, ich spojí.
    merged = {}
    for key in sorted(missing, key=len):
        base = next((k for k in merged if len(k) >= 4 and key.startswith(k)), None)
        if base is None:
            merged[key] = missing[key]
            continue
        b, m = merged[base], missing[key]
        for field in ("clicks", "cost", "conv", "queries"):
            b[field] += m[field]
        for form, clicks in m["forms"].items():
            b["forms"][form] += clicks
    out = []
    for key, m in merged.items():
        forms = m.pop("forms")
        w = max(forms, key=lambda f: (forms[f], -len(f)))     # najklikanejší tvar
        share = sum(1 for s in siblings if key in s) / len(siblings) if siblings else 0.0
        if m["clicks"] < WORD_MIN_CLICKS and m["conv"] < 1:
            continue
        out.append({"word": w, **m, "type_share": share, "retailer": bool(set(forms) & RETAILERS),
                    "other_brand": bool(set(forms) & brand_words) and not set(forms) & own_brand})
    # Podľa klikov: konverzie dopytov s pár klikmi sú šum, slúžia ako druhé kritérium.
    out.sort(key=lambda m: (m["retailer"] or m["other_brand"], -m["clicks"], -m["conv"], -m["cost"]))
    with_gap = [q for q in with_gap if not all(w in RETAILERS for w in q["absent"])]
    with_gap.sort(key=lambda q: (-q["clicks"], -q["conv"]))
    return {"assigned": assigned, "missing": out, "queries": with_gap, "late": late_words(product["title"], present)}


def default_out(ads_id, mc, group, today=None):
    """Kam uložiť CSV, keď --titles-out nie je zadané: priečinok klienta (reports/data), nie koreň repozitára.

    Účet mimo operations/daily-check-config.json alebo bez priečinka klienta: aktuálny priečinok ako doteraz.
    """
    import datetime
    name = f"titulky_{mc}_{group}.csv"
    try:
        with open(os.path.join(ROOT, "operations", "daily-check-config.json"), encoding="utf-8") as fh:
            client = next((a["client"] for a in json.load(fh)["accounts"] if a["customer_id"] == ads_id), None)
    except (OSError, ValueError, KeyError):
        client = None
    folder = os.path.join(ROOT, "clients", client) if client else None
    if not folder or not os.path.isdir(folder):
        return os.path.join(".", name)
    day = (today or datetime.date.today()).isoformat()
    return os.path.join(folder, "reports", "data", f"{day}_{client}_titulky-{group}.csv")


def account_locale(ads_id):
    """Krajina a jazyk účtu z konfigurácie monitora slov (pre Keyword Planner); (None, None), ak účet nemá záznam."""
    try:
        with open(os.path.join(ROOT, "operations", "daily-check-config.json"), encoding="utf-8") as fh:
            client = next((a["client"] for a in json.load(fh)["accounts"] if a["customer_id"] == ads_id), None)
        with open(os.path.join(ROOT, "operations", "keyword-monitor-config.json"), encoding="utf-8") as fh:
            cfg = json.load(fh).get("clients", {}).get(client, {})
        return cfg.get("geo"), cfg.get("lang")
    except (OSError, ValueError, KeyError):
        return None, None


def planner_volumes(phrases, geo, lang, customer_id, login_customer_id):
    """Priemerná mesačná hľadanosť fráz z Keyword Plannera (12 mesiacov, len Google Search). {fráza malými: objem}."""
    import keyword_planner as kp
    login = login_customer_id or os.environ["GOOGLE_ADS_CUSTOMER_ID"]
    client = kp.get_client(login)
    words = kp.valid_keywords(phrases)[:PLANNER_MAX]
    if not words:
        return {}
    req = client.get_type("GenerateKeywordHistoricalMetricsRequest")
    req.customer_id = customer_id
    req.keywords.extend(words)
    lang_id = kp.parse_lang(lang)
    if lang_id:
        req.language = f"languageConstants/{lang_id}"
    req.geo_target_constants.extend(f"geoTargetConstants/{g}" for g in kp.parse_geo(geo))
    req.include_adult_keywords = False
    req.keyword_plan_network = kp.network_enum(client, "search")
    req.historical_metrics_options = kp.month_range(client, 12)
    svc = client.get_service("KeywordPlanIdeaService")
    resp = kp.with_retry(lambda: svc.generate_keyword_historical_metrics(request=req))
    volumes = {}
    for r in resp.results:
        v = int(r.keyword_metrics.avg_monthly_searches or 0)
        volumes[r.text.lower()] = v
        for variant in r.close_variants:      # Google spája blízke tvary do jedného riadku s jedným objemom
            volumes.setdefault(variant.lower(), v)
    return volumes


def vol_text(volumes, phrase):
    if volumes is None:
        return "—"
    v = volumes.get(phrase.lower())
    return "bez dát" if v is None else f"{v:,}".replace(",", " ")


def run(args, feed_products, perf, queries, brand, cur):
    """Režim --titles: výber produktov, chýbajúce slová, hľadanosť, výpis a CSV."""
    rows = product_rows(feed_products, perf)
    selected = select_products(rows, args.titles_group, args.titles_top)
    total_cost = sum(r["cost"] for r in rows)
    print(f"\n=== SLOVÁ DO TITULKOV PO PRODUKTOCH (MC {args.mc}, Ads {args.ads}, {args.days} dní, Shopping + PMax) ===")
    print(f"Skupina: {GROUP_NAMES[args.titles_group]} | produktov: {len(selected)} | "
          f"podiel na nákladoch: {sum(r['cost'] for r in selected) / total_cost * 100 if total_cost else 0:.0f} % "
          f"z {total_cost:.0f} {cur}")
    if not selected:
        print("Výber je prázdny (skupina nemá produkty s dátami v tomto okne).")
        return
    prepared = prepare_queries(queries, brand)
    print(f"Dopytov s klikom bez brandu: {len(prepared)} | značka e-shopu: "
          f"{', '.join(brand) if brand else 'nezadaná (--brand), brandové dopyty sa rátajú'}")
    print("Kliky, náklady a konverzie pri slove patria DOPYTOM, ku ktorým produkt patrí (spoločné aspoň "
          f"{MIN_SHARED} slová s titulkom alebo druhom), nie produktu; ten istý dopyt sa ráta viacerým produktom.")
    type_index, brands, vocab = type_title_index(rows), feed_brand_words(rows), type_vocab(rows)
    results = [(r, product_words(r, prepared, type_index, brands, vocab)) for r in selected]

    # Keyword Planner: príklady dopytov s chýbajúcim slovom a značky vybraných produktov, jedno volanie.
    volumes = None
    geo, lang = args.geo, args.lang
    if not (geo and lang):
        cfg_geo, cfg_lang = account_locale(args.ads)
        geo, lang = geo or cfg_geo, lang or cfg_lang
    product_brands = sorted({r["brand"].strip() for r in selected if r["brand"].strip()}, key=str.lower)
    if args.no_planner:
        print("Keyword Planner vynechaný (--no-planner): hľadanosť fráz a značiek chýba.")
    elif not (geo and lang):
        print("Keyword Planner vynechaný: účet nemá krajinu a jazyk v operations/keyword-monitor-config.json, "
              "zadaj --geo a --lang.")
    else:
        phrases = product_brands + [q["term"] for _, res in results for q in res["queries"][:QUERIES_PER_PRODUCT]]
        try:
            volumes = planner_volumes(phrases, geo, lang, args.ads, args.login_customer_id)
            print(f"Hľadanosť: Keyword Planner, {geo} / {lang}, priemer 12 mesiacov, len Google Search "
                  f"(Google objemy zaokrúhľuje a blízke tvary spája).")
        except Exception as e:  # limit alebo výpadok Keyword Plannera nemá zhodiť zvyšok výstupu
            print(f"Keyword Planner zlyhal ({str(e)[:160]}); pokračujem bez hľadanosti.")

    if product_brands:
        print("\nZnačky vybraných produktov (značka dopredu len vtedy, keď sa hľadá; inak na koniec titulku):")
        for b in product_brands:
            n = sum(1 for r in selected if r["brand"].strip() == b)
            print(f"   {b:28} | {n:3} produktov | hľadanosť/mes.: {vol_text(volumes, b)}")

    for r, res in results:
        roas = f" | ROAS {r['value'] / r['cost']:.1f}" if r["cost"] and r["value"] else ""
        print(f"\n--- {r['id']} | {r['title']}")
        print(f"    {r['cost']:.1f} {cur} | {r['impr']} zobr. | {r['clicks']} klik | {r['conv']:.1f} konv{roas} | "
              f"druh: {r['type'] or '—'} | značka: {r['brand'] or '—'} | titulok {len(r['title'])} znakov")
        if not res["assigned"]:
            print("    Žiadny dopyt sa nepriradil: titulok ani productTypes nemajú slová, ktoré ľudia hľadajú "
                  "(typicky kód namiesto názvu). Začni druhom produktu, sekcia D auditu.")
            continue
        if not res["missing"]:
            print(f"    Priradených dopytov: {res['assigned']}, všetky ich slová titulok má.")
        else:
            print(f"    Priradených dopytov: {res['assigned']}. Slová, ktoré titulok nemá:")
            print("       slovo                | kliky | náklady | konv | dopytov | v titulkoch druhu | poznámka")
            for m in res["missing"][:WORDS_PER_PRODUCT]:
                note = ("obchod alebo trhovisko, do titulku nepatrí" if m["retailer"]
                        else "značka iného produktu vo feede, do titulku nepatrí" if m["other_brand"]
                        else "rozlišuje varianty? over, či platí pre tento produkt" if m["type_share"] >= 0.005
                        else "v titulkoch druhu nie je vôbec")
                print(f"       {m['word'][:20]:20} | {m['clicks']:5} | {m['cost']:7.1f} | {m['conv']:4.1f} | "
                      f"{m['queries']:7} | {m['type_share'] * 100:15.0f} % | {note}")
            print("    Dopyty s chýbajúcim slovom (kliky, konverzie, hľadanosť/mes.):")
            for q in res["queries"][:QUERIES_PER_PRODUCT]:
                print(f"       „{q['term'][:60]}“ | {q['clicks']} klik | {q['conv']:.1f} konv | {vol_text(volumes, q['term'])}")
        if res["late"]:
            print(f"    V titulku až za {TITLE_VISIBLE}. znakom: {', '.join(res['late'][:8])}")

    out = args.titles_out or default_out(args.ads, args.mc, args.titles_group)
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "title", "naklady", "zobrazenia", "kliky", "konverzie", "hodnota", "druh", "brand",
                    "brand_hladanost", "chybajuce_slova", "dopyty", "za_70_znakom", "novy_title", "zdovodnenie"])
        for r, res in results:
            words = "; ".join(f"{m['word']} ({m['clicks']} klik, {m['conv']:.1f} konv)"
                              for m in res["missing"][:WORDS_PER_PRODUCT] if not (m["other_brand"] or m["retailer"]))
            qs = "; ".join(f"{q['term']} ({q['clicks']} klik, {vol_text(volumes, q['term'])}/mes.)"
                           for q in res["queries"][:QUERIES_PER_PRODUCT])
            w.writerow([r["id"], r["title"], f"{r['cost']:.2f}", r["impr"], r["clicks"], f"{r['conv']:.1f}",
                        f"{r['value']:.2f}", r["type"], r["brand"],
                        vol_text(volumes, r["brand"].strip()) if r["brand"].strip() else "",
                        words, qs, ", ".join(res["late"]), "", ""])
    print(f"\nCSV pre Sheet návrhov: {out}  (stĺpce novy_title a zdovodnenie sú prázdne; návrh podľa Shopping skillu, "
          "„Product Titles“, každé slovo over oproti atribútom a stránke produktu)")
