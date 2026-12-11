#!/usr/bin/env python3
"""
Pokrytie assetov vo vyhľadávacích kampaniach (Google Ads)
=========================================================

ÚČEL
    Pre každú aktívnu Search kampaň spočíta, koľko assetov (rozšírení reklamy) má reálne k dispozícii
    každá jej aktívna reklamná skupina: odkazy na podstránky, popisky, štruktúrované úryvky, názov
    firmy, logo, obrázky, telefonát, lokalita, formulár, promo a cena. Kampaň dostane stav podľa
    svojej NAJSLABŠEJ skupiny, aby jedna dobre vybavená skupina nezakryla prázdnu.

    Lokalita sa nepripája ako jednotlivý asset, ale ako sada lokalít z prepojeného Firemného
    profilu Google. Skript preto zisťuje, či je taká sada pripojená k účtu alebo ku kampani.

    Pravidlá úrovní (podľa nápovede Google Ads, overené 12. 10. 2026):
        odkazy na podstránky    vyššie úrovne sa zobrazujú spolu s nižšími -> účet + kampaň + skupina
        popisky, štr. úryvky    užšia úroveň bráni zobrazeniu vyššej -> berie sa len najužšia sada,
                                ktorú skupina má (skupina, inak kampaň, inak účet)
        ostatné typy            účet + kampaň + skupina (zjednodušenie)
    Ten istý asset pripojený na viacerých úrovniach sa ráta raz (podľa ID assetu).

    Do počtu idú len pripojenia, ktoré Google schválil (ELIGIBLE, LIMITED). Pripojenia, ktoré ešte
    neposúdil (PENDING, UNKNOWN), sa uvádzajú zvlášť ako neoverené. Zamietnuté (NOT_ELIGIBLE) sa
    nerátajú a vypíšu sa na konci.

    LIMIT: počet pripojených assetov nezaručuje zobrazenie. Rozvrhy assetov a výber lokalít skript
    nevidí, tie over v rozhraní.

    Kvalita assetov (všetky typy kampaní, pripojenia na účte a v zapnutých kampaniach a skupinách):
        neaktuálne      koncový dátum po termíne alebo do 7 dní (odkaz, popisok, promo), minulý rok
                        v texte a sezóna, ktorá podľa kalendára skončila (podnet, nie chyba)
        tá istá stránka odkaz na podstránku vedie tam, kam reklamy tej istej skupiny alebo kampane
                        (pri odkaze na účte reklamy ktorejkoľvek Search kampane); Google taký odkaz
                        nemusí zobraziť a používateľovi nič nové neponúka
        od Googlu       pripojenia so zdrojom „automaticky vytvorené“ po type a úrovni so zobrazeniami
                        a klikmi za 30 dní; čo ponechať a čo nahradiť vlastným, je podnet na posúdenie
        skrytá sada     popisky a štruktúrované úryvky: užšia sada pod cieľom bráni zobrazeniu väčšej
                        sady o úroveň vyššie (pri odkazoch na podstránky to neplatí, viď pravidlá úrovní)

    Cieľové stránky: skript otvorí každú cieľovú URL assetov pripojených na účte a v zapnutých kampaniach
    a skupinách (všetky typy kampaní, aj PMax), každú raz. Hlási HTTP chybu, nedostupnosť, presmerovanie na
    úvodnú stránku (podstránka asi zrušená) alebo na inú doménu a titulok, ktorý vyzerá ako chyba („stránka
    nenájdená“). Vedľa textov odkazov na podstránky vypíše titulok stránky, aby sa dal porovnať sľub so stránkou
    (rozšírenie môže znieť dobre a viesť na mŕtvu stránku). Google nefunkčnú stránku často zamietne sám,
    nie vždy hneď. HTTP 403 alebo 429 môže byť ochrana webu proti robotom, over v prehliadači.

    Skript len číta. Nič do účtu nezapisuje. Návrh textov: skill `google-ads-search-assets`.

POUŽITIE
    python3 scripts/asset_coverage.py --customer-id 1234567890
    python3 scripts/asset_coverage.py --customer-id 1234567890 --login-customer-id 1234567890
    python3 scripts/asset_coverage.py --customer-id 1234567890 --campaign-contains "VA | OSVETA |"

    --customer-id        ID účtu bez pomlčiek (povinné)
    --login-customer-id  MCC, cez ktoré sa k účtu pristupuje (default: GOOGLE_ADS_CUSTOMER_ID = hlavné MCC).
                         Účty pod iným MCC vyžadujú vlastné MCC, napr. 1000804825.
    --campaign-contains  filter na podreťazec v názve kampane (zdieľané účty)
    --no-url-check       neotvárať cieľové stránky assetov
    --no-quality         bez časti „Kvalita assetov“ (neaktuálne, tá istá stránka, od Googlu)
    --json               ulož kompletný výstup aj ako JSON

NASTAVENIE
    Prihlasovacie údaje sa berú z premenných prostredia (viď CLAUDE.md):
    GOOGLE_ADS_CLIENT_ID, GOOGLE_ADS_CLIENT_SECRET,
    GOOGLE_ADS_REFRESH_TOKEN, GOOGLE_ADS_CUSTOMER_ID.
"""

import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)
import argparse
import html
import json
import os
import re
import sys
import time
from collections import defaultdict
from datetime import date, timedelta
from urllib.parse import parse_qsl, urlencode, urlparse

from google.ads.googleads.client import GoogleAdsClient

# Typ assetu -> (názov, prah „v poriadku", prah „slabé", povinný pre každý účet?, poznámka k prahu).
# Pod prahom „slabé" je stav ❌ (pri povinných) alebo „—" (pri voliteľných).
ASSET_TYPES = {
    "SITELINK": ("Odkazy na podstránky", 6, 2, True,
                 "pod 2 sa nezobrazia vôbec; desktop ukáže až 6, mobil až 8 (Google)"),
    "CALLOUT": ("Popisky", 4, 2, True,
                "zobrazí sa až 10; aspoň 4 je odporúčanie z praxe"),
    "STRUCTURED_SNIPPET": ("Štruktúrované úryvky", 2, 1, True,
                           "desktop ukáže až 2 hlavičky, mobil 1 (Google)"),
    "BUSINESS_NAME": ("Názov firmy", 1, 1, True,
                      "bez neho Google ukáže doménu s ikonou glóbusu; treba overenie inzerenta"),
    "BUSINESS_LOGO": ("Logo firmy", 1, 1, True,
                      "bez neho Google ukáže ikonu glóbusu; treba overenie inzerenta"),
    "AD_IMAGE": ("Obrázky", 4, 1, True,
                 "Google odporúča aspoň 4 (štvorec aj na šírku); účet musí mať aspoň 60 dní"),
    "CALL": ("Telefonát", 1, 1, False, "podľa typu biznisu, pri službách takmer vždy"),
    "LOCATION": ("Lokalita", 1, 1, False,
                 "pri firme s prevádzkou; treba prepojiť Firemný profil Google"),
    "LEAD_FORM": ("Formulár", 1, 1, False, "len ak má kto leady z formulára spracovať"),
    "PROMOTION": ("Promo akcia", 1, 1, False, "len pri reálnej časovo obmedzenej akcii"),
    "PRICE": ("Cena", 1, 1, False, "len pri pevných cenách"),
}

# Stavy pripojenia: schválené sa rátajú do pokrytia, neposúdené sa uvádzajú zvlášť.
CONFIRMED = {"ELIGIBLE", "LIMITED"}
UNCONFIRMED = {"PENDING", "UNSPECIFIED", "UNKNOWN"}

# Typy, pri ktorých užšia úroveň bráni zobrazeniu vyššej (skupina > kampaň > účet).
NARROWEST_WINS = {"CALLOUT", "STRUCTURED_SNIPPET"}

ACCOUNT = ("account", 0)

# Cieľové stránky assetov
URL_TIMEOUT = 15            # s
URL_PAUSE = 0.5             # s medzi požiadavkami, nech web klienta nezaťažujeme
URL_READ_BYTES = 200_000    # titulok je v hlavičke stránky, celú stránku netreba
USER_AGENT = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/130.0 Safari/537.36")
ERROR_TITLE = re.compile(r"\b404\b|nenájden|nenasl|neexist|nenalezen|nebyla nalezena|nem található|nem létez|"
                         r"not found|page not found", re.I)
BOT_BLOCK = {401, 403, 429, 503}
REDIRECT_CHAIN = 2          # od koľkých presmerovaní za sebou je to poznámka (každé pridáva čas načítania)

# Kvalita assetov
END_SOON_DAYS = 7           # koncový dátum do toľkých dní = „končí čoskoro“
AUTO_SOURCE = "AUTOMATICALLY_CREATED"
AUTO_EXAMPLES = 5           # koľko automatických assetov vypísať menovite
PERF_DAYS = 30
# Parametre sledovania, ktoré nemenia stránku (porovnanie odkazu so stránkou reklamy).
TRACKING_PARAM = re.compile(r"^(utm_.*|gclid|gbraid|wbraid|gad_.*|gclsrc|dclid|fbclid|msclkid|srsltid|_gl|mc_cid|mc_eid)$",
                            re.I)
# Rok, nie cena „2025,00“, „2025 Kč“ ani kód.
YEAR_RE = re.compile(r"(?<!\d)(20\d\d)(?![.,]?\d)(?!\s?(?:€|eur|kč|czk|ft|huf|zł|pln|,-))", re.I)
# Sezóna v texte: (vzor, začiatok, koniec) ako (mesiac, deň). Mimo okna je text podnetom na kontrolu.
# Okná sú široké zámerne (pohyblivé sviatky, predpredaj), aby nález nevznikal počas akcie.
SEASONS = [
    (re.compile(r"black\s*friday|čierny piatok|cierny piatok|černý pátek", re.I), (10, 15), (12, 2)),
    (re.compile(r"cyber\s*monday", re.I), (10, 15), (12, 5)),
    (re.compile(r"mikuláš|mikulas|télapó", re.I), (11, 1), (12, 6)),
    (re.compile(r"viano|vánoc|vanoc|karácsony|christmas|xmas", re.I), (10, 15), (12, 26)),
    (re.compile(r"silvest|szilveszter|new year", re.I), (12, 1), (1, 2)),
    (re.compile(r"valentín|valentin|valentýn", re.I), (1, 10), (2, 14)),
    (re.compile(r"veľk\w* noc|velk\w* noc|velikono|húsvét|easter", re.I), (2, 15), (4, 30)),
    (re.compile(r"deň matiek|den matek|anyák napja", re.I), (4, 10), (5, 15)),
    (re.compile(r"späť do školy|zpět do školy|back to school", re.I), (7, 1), (9, 15)),
    (re.compile(r"letn\w+ výpreda|letní výprod|letn\w+ zľav|nyári", re.I), (5, 15), (9, 15)),
    (re.compile(r"zimn\w+ výpreda|zimní výprod|zimn\w+ zľav|téli", re.I), (11, 15), (3, 15)),
]


def normalize_url(url: str) -> str:
    """Adresa na porovnanie stránok: bez schémy, www, koncového lomítka, kotvy a parametrov sledovania.
    Ostatné parametre ostávajú (môžu meniť obsah stránky), zoradené."""
    u = urlparse(url.strip())
    host = u.netloc.lower().removeprefix("www.")
    path = u.path.rstrip("/")
    query = sorted((k, v) for k, v in parse_qsl(u.query, keep_blank_values=True) if not TRACKING_PARAM.match(k))
    return host + path + ("?" + urlencode(query) if query else "")


def end_date_state(end: str, today: date) -> str | None:
    """Koncový dátum assetu (YYYY-MM-DD): „skončil“, „končí čoskoro“ alebo None."""
    if not end:
        return None
    try:
        d = date.fromisoformat(end[:10])
    except ValueError:
        return None
    if d < today:
        return f"skončil {d.day}. {d.month}. {d.year}"
    if d <= today + timedelta(days=END_SOON_DAYS):
        return f"končí {d.day}. {d.month}. {d.year}"
    return None


def stale_year(text: str, today: date) -> int | None:
    """Najstarší minulý rok v texte („Novinky 2025“ v roku 2026). Čísla v cenách a kódoch sa neberú."""
    years = [int(y) for y in YEAR_RE.findall(text or "") if 2015 <= int(y) < today.year]
    return min(years) if years else None


def stale_season(text: str, today: date) -> str | None:
    """Sezóna v texte, ktorej okno podľa kalendára práve neplatí. Vracia nájdený výraz."""
    md = (today.month, today.day)
    for pattern, start, end in SEASONS:
        m = pattern.search(text or "")
        if not m:
            continue
        inside = start <= md <= end if start <= end else (md >= start or md <= end)
        if not inside:
            return m.group(0)
    return None


def stale_reasons(link: dict, today: date) -> list[str]:
    """Prečo je pripojený asset neaktuálny (prázdny zoznam = v poriadku)."""
    reasons = []
    state = end_date_state(link.get("end_date", ""), today)
    if state:
        reasons.append(f"koncový dátum: {state}")
    year = stale_year(link.get("text", ""), today)
    if year:
        reasons.append(f"v texte rok {year}")
    season = stale_season(link.get("text", ""), today)
    if season:
        reasons.append(f"sezóna mimo obdobia („{season}“)")
    return reasons


def same_page_links(links: list[dict], ad_urls: dict) -> list[dict]:
    """Odkazy na podstránky, ktoré vedú na tú istú stránku ako reklamy.

    ad_urls: {("ad_group", id) | ("campaign", id) | "all": {normalizované URL reklám}}. Odkaz skupiny sa porovnáva
    s reklamami skupiny, odkaz kampane s reklamami kampane, odkaz účtu s reklamami všetkých Search kampaní."""
    out = []
    for link in links:
        if link["field_type"] != "SITELINK":
            continue
        if link["level"] == "skupina":
            ads = ad_urls.get(("ad_group", link["ad_group_id"]), set())
        elif link["level"] == "kampaň":
            ads = ad_urls.get(("campaign", link["campaign_id"]), set())
        else:
            ads = ad_urls.get("all", set())
        hits = sorted({u for u in link["final_urls"] if normalize_url(u) in ads})
        if hits:
            out.append({**link, "same_as_ad": hits})
    return out


def hidden_wider_set(asset_type: str, account: set, campaign: set, ad_group: set) -> dict | None:
    """Popisky a štruktúrované úryvky: užšia sada pod cieľom skrýva väčšiu sadu vyššie.
    Vracia {used, used_n, hidden, hidden_n} alebo None. Pri ostatných typoch None (zobrazujú sa spolu)."""
    if asset_type not in NARROWEST_WINS:
        return None
    levels = [("skupina", ad_group), ("kampaň", campaign), ("účet", account)]
    used = next(((name, ids) for name, ids in levels if ids), None)
    if not used or len(used[1]) >= ASSET_TYPES[asset_type][1]:
        return None
    above = levels[[name for name, _ in levels].index(used[0]) + 1:]
    wider = max(above, key=lambda x: len(x[1]), default=None)
    if not wider or len(wider[1]) <= len(used[1]):
        return None
    return {"used": used[0], "used_n": len(used[1]), "hidden": wider[0], "hidden_n": len(wider[1])}


def summarize_auto(links: list[dict], perf: dict) -> list[dict]:
    """Pripojenia vytvorené Googlom po type a úrovni: počet, zobrazenia a kliky, príklady podľa zobrazení."""
    groups: dict[tuple, dict] = {}
    for link in links:
        if link["source"] != AUTO_SOURCE:
            continue
        g = groups.setdefault((link["field_type"], link["level"]),
                              {"field_type": link["field_type"], "level": link["level"], "count": 0,
                               "impressions": 0, "clicks": 0, "items": []})
        imp, clicks = perf.get(link["key"], (0, 0))
        g["count"] += 1
        g["impressions"] += imp
        g["clicks"] += clicks
        g["items"].append({"text": link.get("label") or link["text"] or f"asset {link['asset_id']}",
                           "where": link["where"],
                           "impressions": imp, "clicks": clicks})
    for g in groups.values():
        g["items"].sort(key=lambda x: -x["impressions"])
        g["served"] = sum(1 for x in g["items"] if x["impressions"])
    return sorted(groups.values(), key=lambda g: (-g["impressions"], g["field_type"], g["level"]))


def fetch_asset_details(ga, customer_id: str, campaign_contains: str | None = None) -> list[dict]:
    """Pripojenia assetov (účet, zapnuté kampane a skupiny, všetky typy kampaní) s textom, koncom platnosti,
    zdrojom a cieľovými URL."""
    fields = ("asset.id, asset.name, asset.final_urls, asset.sitelink_asset.link_text, "
              "asset.sitelink_asset.description1, asset.sitelink_asset.description2, asset.sitelink_asset.end_date, "
              "asset.callout_asset.callout_text, asset.callout_asset.end_date, "
              "asset.promotion_asset.promotion_target, asset.promotion_asset.end_date, "
              "asset.structured_snippet_asset.header, asset.structured_snippet_asset.values, "
              "asset.image_asset.full_size.url")
    sources = [
        ("účet", "customer_asset", "", "customer_asset.status = 'ENABLED'"),
        ("kampaň", "campaign_asset", ", campaign.id, campaign.name, campaign.status, campaign.experiment_type",
         "campaign_asset.status = 'ENABLED' AND campaign.status = 'ENABLED' AND campaign.experiment_type = 'BASE'"),
        ("skupina", "ad_group_asset",
         ", campaign.id, campaign.name, campaign.status, campaign.experiment_type, ad_group.id, ad_group.name, "
         "ad_group.status",
         "ad_group_asset.status = 'ENABLED' AND campaign.status = 'ENABLED' AND campaign.experiment_type = 'BASE' "
         "AND ad_group.status = 'ENABLED'"),
    ]
    out = []
    for level, res, extra, where in sources:
        query = f"SELECT {fields}, {res}.field_type, {res}.source{extra} FROM {res} WHERE {where}"
        for row in ga.search(customer_id=customer_id, query=query):
            if level != "účet" and campaign_contains and campaign_contains.lower() not in row.campaign.name.lower():
                continue
            a, link = row.asset, getattr(row, res)
            text = " ".join(t for t in (
                a.sitelink_asset.link_text, a.sitelink_asset.description1, a.sitelink_asset.description2,
                a.callout_asset.callout_text, a.promotion_asset.promotion_target,
                a.structured_snippet_asset.header, " ".join(a.structured_snippet_asset.values)) if t)
            campaign_id = row.campaign.id if level != "účet" else 0
            ad_group_id = row.ad_group.id if level == "skupina" else 0
            out.append({
                "level": level, "campaign_id": campaign_id, "ad_group_id": ad_group_id,
                "where": ("účet" if level == "účet" else f"kampaň {row.campaign.name}" if level == "kampaň"
                          else f"skupina {row.ad_group.name} ({row.campaign.name})"),
                "field_type": link.field_type.name, "source": link.source.name, "asset_id": a.id,
                "key": (level, campaign_id, ad_group_id, a.id, link.field_type.name),
                # text = čo vidí používateľ (kontrola roka a sezóny); label = krátke označenie do výpisu.
                # Názov assetu do kontroly nejde: obrázky ho majú s dátumom nahratia.
                "text": text,
                "label": (a.sitelink_asset.link_text or a.callout_asset.callout_text
                          or a.promotion_asset.promotion_target or a.structured_snippet_asset.header
                          or a.name or a.image_asset.full_size.url or f"asset {a.id}"),
                "end_date": (a.sitelink_asset.end_date or a.callout_asset.end_date or a.promotion_asset.end_date),
                "final_urls": list(a.final_urls),
            })
    return out


def fetch_asset_perf(ga, customer_id: str) -> dict:
    """Zobrazenia a kliky pripojení za posledných 30 dní: {kľúč pripojenia: (zobrazenia, kliky)}."""
    end = date.today() - timedelta(days=1)
    start = end - timedelta(days=PERF_DAYS - 1)
    dates = f"segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'"
    sources = [("účet", "customer_asset", ""), ("kampaň", "campaign_asset", ", campaign.id"),
               ("skupina", "ad_group_asset", ", campaign.id, ad_group.id")]
    out: dict[tuple, tuple] = {}
    for level, res, extra in sources:
        query = (f"SELECT asset.id, {res}.field_type{extra}, metrics.impressions, metrics.clicks FROM {res} "
                 f"WHERE {dates}")
        for row in ga.search(customer_id=customer_id, query=query):
            key = (level, row.campaign.id if level != "účet" else 0, row.ad_group.id if level == "skupina" else 0,
                   row.asset.id, getattr(row, res).field_type.name)
            imp, clicks = out.get(key, (0, 0))
            out[key] = (imp + row.metrics.impressions, clicks + row.metrics.clicks)
    return out


def fetch_ad_urls(ga, customer_id: str) -> dict:
    """Cieľové stránky bežiacich reklám Search kampaní, normalizované: po skupine, po kampani a všetky."""
    out: dict = defaultdict(set)
    for row in ga.search(customer_id=customer_id, query="""
            SELECT campaign.id, ad_group.id, ad_group_ad.ad.final_urls
            FROM ad_group_ad
            WHERE ad_group_ad.status = 'ENABLED' AND ad_group.status = 'ENABLED'
              AND campaign.status = 'ENABLED' AND campaign.experiment_type = 'BASE'
              AND campaign.advertising_channel_type = 'SEARCH'"""):
        for url in row.ad_group_ad.ad.final_urls:
            norm = normalize_url(url)
            out[("ad_group", row.ad_group.id)].add(norm)
            out[("campaign", row.campaign.id)].add(norm)
            out["all"].add(norm)
    return dict(out)


def type_label(field_type: str) -> str:
    return ASSET_TYPES.get(field_type, (field_type.lower().replace("_", " "),))[0]


def asset_quality(ga, args, today: date | None = None) -> dict:
    """Časť „Kvalita assetov“: neaktuálne, tá istá stránka ako reklama, vytvorené Googlom. Vypíše a vráti nálezy."""
    today = today or date.today()
    links = fetch_asset_details(ga, args.customer_id, args.campaign_contains)
    stale = [{**link, "reasons": reasons} for link in links if (reasons := stale_reasons(link, today))]
    same = same_page_links(links, fetch_ad_urls(ga, args.customer_id))
    has_auto = any(link["source"] == AUTO_SOURCE for link in links)
    auto = summarize_auto(links, fetch_asset_perf(ga, args.customer_id) if has_auto else {})

    print(f"\nKvalita assetov ({len(links)} pripojení na účte a v zapnutých kampaniach a skupinách):")
    if stale:
        print(f"  Neaktuálne ({len(stale)}): uprav alebo odpoj; sezóna a rok sú podnet, over text.")
        for s in stale[:20]:
            print(f"    ⚠️ {type_label(s['field_type'])} „{s['label'][:70]}“ · {s['where']} · {'; '.join(s['reasons'])}")
        if len(stale) > 20:
            print(f"    … a ďalších {len(stale) - 20} (všetky sú v --json)")
    else:
        print("  Neaktuálne: žiadne (koncový dátum, minulý rok ani sezóna mimo obdobia).")
    if same:
        print(f"  Odkaz na tú istú stránku ako reklama ({len(same)}): nahraď inou podstránkou, používateľ na "
              "tejto stránke po kliknutí na reklamu už je.")
        for s in same[:20]:
            print(f"    ⚠️ „{s['label'][:60]}“ · {s['where']} → {s['same_as_ad'][0]}")
        if len(same) > 20:
            print(f"    … a ďalších {len(same) - 20} (všetky sú v --json)")
    else:
        print("  Odkaz na tú istú stránku ako reklama: žiadny.")
    if auto:
        print(f"  Vytvorené Googlom (zdroj „automaticky vytvorené“, výkon za {PERF_DAYS} dní):")
        for g in auto:
            ctr = f", CTR {g['clicks'] / g['impressions'] * 100:.1f} %".replace(".", ",") if g["impressions"] else ""
            print(f"    {type_label(g['field_type'])} · {g['level']}: pripojení {g['count']}, so zobrazeniami "
                  f"{g['served']}, zobrazenia {g['impressions']}, kliky {g['clicks']}{ctr}")
            for item in g["items"][:AUTO_EXAMPLES]:
                if item["impressions"]:
                    print(f"        „{item['text'][:90]}“ · {item['where']}: {item['impressions']} zobr., "
                          f"{item['clicks']} klikov")
        print("    Podnet: čo sa zobrazuje a sedí s ponukou, ponechaj; čo je mimo ponuky alebo značky, odstráň "
              "a typ doplň vlastným. Rozhoduje človek po pohľade na asset, výkon tu je len vodidlo.")
    else:
        print("  Vytvorené Googlom: žiadne pripojenie so zdrojom „automaticky vytvorené“.")
    strip = lambda rows: [{k: v for k, v in r.items() if k != "key"} for r in rows]   # noqa: E731
    return {"links": len(links), "stale": strip(stale), "same_page": strip(same), "auto_created": auto}


def fetch_link_urls(ga, customer_id: str, campaign_contains: str | None = None) -> dict[str, list[dict]]:
    """Cieľové URL assetov pripojených na účte, v zapnutých kampaniach a skupinách: {url: [{typ, text, kde}]}."""
    fields = "asset.id, asset.type, asset.name, asset.final_urls, asset.sitelink_asset.link_text"
    sources = [
        ("účet", f"SELECT {fields}, customer_asset.field_type FROM customer_asset "
                 f"WHERE customer_asset.status = 'ENABLED'", "customer_asset"),
        # experiment_type = BASE: ramená ukončených experimentov majú stav ENABLED, ale nezobrazujú sa (CLAUDE.md);
        # ich odkazy by sa hlásili ako chyby, hoci reklamy nebežia.
        ("kampaň", f"SELECT {fields}, campaign.name, campaign.status, campaign.experiment_type, "
                   f"campaign_asset.field_type FROM campaign_asset WHERE campaign_asset.status = 'ENABLED' "
                   f"AND campaign.status = 'ENABLED' AND campaign.experiment_type = 'BASE'", "campaign_asset"),
        ("skupina", f"SELECT {fields}, campaign.name, campaign.status, campaign.experiment_type, ad_group.name, "
                    f"ad_group.status, ad_group_asset.field_type FROM ad_group_asset "
                    f"WHERE ad_group_asset.status = 'ENABLED' AND campaign.status = 'ENABLED' "
                    f"AND campaign.experiment_type = 'BASE' AND ad_group.status = 'ENABLED'", "ad_group_asset"),
    ]
    out: dict[str, list[dict]] = defaultdict(list)
    for level, query, link in sources:
        for row in ga.search(customer_id=customer_id, query=query):
            if level != "účet" and campaign_contains and campaign_contains.lower() not in row.campaign.name.lower():
                continue
            if level == "účet":
                where = "účet"
            elif level == "kampaň":
                where = f"kampaň {row.campaign.name}"
            else:
                where = f"skupina {row.ad_group.name} ({row.campaign.name})"
            field_type = getattr(row, link).field_type.name
            text = row.asset.sitelink_asset.link_text or row.asset.name or ""
            for url in row.asset.final_urls:
                entry = {"type": field_type, "text": text, "where": where}
                if entry not in out[url]:
                    out[url].append(entry)
    return dict(out)


def check_url(session, url: str) -> dict:
    """Otvorí URL (GET s presmerovaniami): {status, final, title, error}."""
    try:
        r = session.get(url, timeout=URL_TIMEOUT, allow_redirects=True, stream=True,
                        headers={"User-Agent": USER_AGENT, "Accept-Language": "sk,cs;q=0.8,hu;q=0.6,en;q=0.4"})
        head = next(r.iter_content(URL_READ_BYTES), b"")
        r.close()
        text = head.decode(r.encoding or "utf-8", errors="replace")
        m = re.search(r"<title[^>]*>(.*?)</title>", text, re.I | re.S)
        title = " ".join(html.unescape(m.group(1)).split()) if m else ""
        return {"status": r.status_code, "final": r.url, "title": title, "error": None,
                "hops": len(getattr(r, "history", None) or [])}
    except Exception as exc:  # timeout, DNS, SSL…
        return {"status": None, "final": url, "title": "", "error": type(exc).__name__, "hops": 0}


def redirect_note(result: dict) -> str | None:
    """Reťaz presmerovaní: stránka funguje, ale každý skok pridáva čas načítania."""
    hops = result.get("hops") or 0
    return f"reťaz {hops} presmerovaní, do assetu daj konečnú adresu" if hops >= REDIRECT_CHAIN else None


def url_problem(url: str, result: dict) -> str | None:
    """Čo je so stránkou zle (None = v poriadku)."""
    if result["error"]:
        return f"nedostupná ({result['error']})"
    status = result["status"]
    if status >= 400:
        return (f"HTTP {status} (môže byť ochrana webu proti robotom, over v prehliadači)" if status in BOT_BLOCK
                else f"HTTP {status}")
    start, final = urlparse(url), urlparse(result["final"])
    host = lambda u: u.netloc.lower().removeprefix("www.")   # noqa: E731
    if host(final) != host(start):
        return f"presmeruje na inú doménu ({final.netloc})"
    if final.path in ("", "/") and start.path not in ("", "/"):
        return "presmeruje na úvodnú stránku (podstránka asi zrušená)"
    if ERROR_TITLE.search(result["title"]):
        return f"titulok vyzerá ako chyba: „{result['title'][:80]}“"
    return None


def check_link_urls(urls: dict[str, list[dict]]) -> list[dict]:
    """Otvorí každú URL raz. Vracia [{url, uses, status, final, title, error, problem}], problémy prvé."""
    import requests
    session = requests.Session()
    results = []
    for i, (url, uses) in enumerate(sorted(urls.items())):
        if i:
            time.sleep(URL_PAUSE)
        res = check_url(session, url)
        results.append({"url": url, "uses": uses, **res, "problem": url_problem(url, res),
                        "note": redirect_note(res)})
    return sorted(results, key=lambda r: (r["problem"] is None, r["url"]))


def url_check(ga, args) -> list[dict]:
    """Otvorí cieľové stránky assetov účtu a vypíše výsledok."""
    urls = fetch_link_urls(ga, args.customer_id, args.campaign_contains)
    if not urls:
        print("\nCieľové stránky assetov: žiadny pripojený asset s cieľovou URL.")
        return []
    results = check_link_urls(urls)
    print_url_results(results)
    return results


def print_url_results(results: list[dict]) -> None:
    bad = [r for r in results if r["problem"]]
    print(f"\nCieľové stránky assetov ({len(results)} URL, každá otvorená raz):")
    for r in bad:
        uses = "; ".join(f"{u['type'].lower()} „{u['text']}“ ({u['where']})" for u in r["uses"][:3])
        print(f"  ❌ {r['problem']}: {r['url']}\n       ← {uses}")
    if len(results) > len(bad):
        print(f"  ✅ v poriadku: {len(results) - len(bad)}")
    for r in results:
        if not r["problem"] and r.get("note"):
            print(f"  ⚠️ {r['note']}: {r['url']} → {r['final']}")
    sitelinks = [(u["text"], r) for r in results for u in r["uses"] if u["type"] == "SITELINK"]
    if sitelinks:
        print("\nOdkazy na podstránky: text → titulok cieľovej stránky (sedí sľub so stránkou?):")
        seen = set()
        for text, r in sorted(sitelinks, key=lambda x: x[0].lower()):
            if (text, r["url"]) in seen:
                continue
            seen.add((text, r["url"]))
            print(f"  „{text}“ → „{r['title'] or '(bez titulku)'}“  {r['url']}")


def build_client(login_customer_id: str) -> GoogleAdsClient:
    return GoogleAdsClient.load_from_dict({
        "client_id": os.environ["GOOGLE_ADS_CLIENT_ID"],
        "client_secret": os.environ["GOOGLE_ADS_CLIENT_SECRET"],
        "refresh_token": os.environ["GOOGLE_ADS_REFRESH_TOKEN"],
        "login_customer_id": login_customer_id,
        "use_proto_plus": True,
    })


def fetch_campaigns(ga, customer_id: str, campaign_contains: str | None) -> dict:
    """Aktívne Search kampane (bez arm-kampaní experimentov), kľúč campaign.id."""
    query = """
        SELECT campaign.id, campaign.name
        FROM campaign
        WHERE campaign.status = 'ENABLED'
          AND campaign.experiment_type = 'BASE'
          AND campaign.advertising_channel_type = 'SEARCH'
    """
    campaigns = {}
    for row in ga.search(customer_id=customer_id, query=query):
        if campaign_contains and campaign_contains.lower() not in row.campaign.name.lower():
            continue
        campaigns[row.campaign.id] = row.campaign.name
    return campaigns


def fetch_ad_groups(ga, customer_id: str) -> dict:
    """Aktívne reklamné skupiny Search kampaní: campaign.id -> {ad_group.id: názov}.
    Bez väzby na assety, aby v zozname zostali aj skupiny, ktoré žiadne vlastné nemajú."""
    query = """
        SELECT campaign.id, ad_group.id, ad_group.name
        FROM ad_group
        WHERE ad_group.status = 'ENABLED'
          AND campaign.status = 'ENABLED'
          AND campaign.experiment_type = 'BASE'
          AND campaign.advertising_channel_type = 'SEARCH'
    """
    ad_groups = defaultdict(dict)
    for row in ga.search(customer_id=customer_id, query=query):
        ad_groups[row.campaign.id][row.ad_group.id] = row.ad_group.name
    return ad_groups


def fetch_links(ga, customer_id: str):
    """Pripojenia assetov na troch úrovniach podľa ID assetu.
    Vracia (schválené, neposúdené, zamietnuté); prvé dve sú {(úroveň, id): {typ: {ID assetov}}}."""
    confirmed = defaultdict(lambda: defaultdict(set))
    pending = defaultdict(lambda: defaultdict(set))
    rejected = []

    def note(key, level, name, link, asset_id):
        status = link.primary_status.name
        if status in CONFIRMED:
            confirmed[key][link.field_type.name].add(asset_id)
        elif status in UNCONFIRMED:
            pending[key][link.field_type.name].add(asset_id)
        else:
            reasons = ", ".join(r.name for r in link.primary_status_reasons) or "bez udania dôvodu"
            rejected.append({"level": level, "where": name, "type": link.field_type.name,
                             "status": status, "reasons": reasons})

    for row in ga.search(customer_id=customer_id, query="""
            SELECT asset.id, customer_asset.field_type, customer_asset.status,
                   customer_asset.primary_status, customer_asset.primary_status_reasons
            FROM customer_asset
            WHERE customer_asset.status = 'ENABLED'"""):
        note(ACCOUNT, "účet", "účet", row.customer_asset, row.asset.id)

    for row in ga.search(customer_id=customer_id, query="""
            SELECT asset.id, campaign.id, campaign.name, campaign.status,
                   campaign_asset.field_type, campaign_asset.status,
                   campaign_asset.primary_status, campaign_asset.primary_status_reasons
            FROM campaign_asset
            WHERE campaign_asset.status = 'ENABLED' AND campaign.status = 'ENABLED'"""):
        note(("campaign", row.campaign.id), "kampaň", row.campaign.name, row.campaign_asset, row.asset.id)

    for row in ga.search(customer_id=customer_id, query="""
            SELECT asset.id, campaign.id, campaign.status, ad_group.id, ad_group.name, ad_group.status,
                   ad_group_asset.field_type, ad_group_asset.status,
                   ad_group_asset.primary_status, ad_group_asset.primary_status_reasons
            FROM ad_group_asset
            WHERE ad_group_asset.status = 'ENABLED'
              AND campaign.status = 'ENABLED' AND ad_group.status = 'ENABLED'"""):
        note(("ad_group", row.ad_group.id), "skupina", row.ad_group.name, row.ad_group_asset, row.asset.id)

    return confirmed, pending, rejected


def fetch_locations(ga, customer_id: str, confirmed) -> None:
    """Sady lokalít (Firemný profil a pod.) pripojené k účtu a ku kampaniam. Zapíše ich medzi
    schválené pripojenia pod typom LOCATION (ID = názov zdroja sady)."""
    for row in ga.search(customer_id=customer_id, query="""
            SELECT customer_asset_set.asset_set, asset_set.type, customer_asset_set.status
            FROM customer_asset_set
            WHERE customer_asset_set.status = 'ENABLED'"""):
        if "LOCATION" in row.asset_set.type_.name:
            confirmed[ACCOUNT]["LOCATION"].add(row.customer_asset_set.asset_set)

    for row in ga.search(customer_id=customer_id, query="""
            SELECT campaign.id, campaign.status, campaign_asset_set.asset_set, asset_set.type,
                   campaign_asset_set.status
            FROM campaign_asset_set
            WHERE campaign_asset_set.status = 'ENABLED' AND campaign.status = 'ENABLED'"""):
        if "LOCATION" in row.asset_set.type_.name:
            confirmed[("campaign", row.campaign.id)]["LOCATION"].add(row.campaign_asset_set.asset_set)


def available(asset_type: str, account: set, campaign: set, ad_group: set) -> set:
    """ID assetov daného typu, ktoré má jedna reklamná skupina k dispozícii."""
    if asset_type in NARROWEST_WINS:
        # Užšia úroveň bráni zobrazeniu vyššej, stačí na to jediný asset.
        return ad_group or campaign or account
    return account | campaign | ad_group


def verdict(asset_type: str, count: int) -> str:
    _, ok, weak, required, _ = ASSET_TYPES[asset_type]
    if count >= ok:
        return "✅"
    if count >= weak:
        return "⚠️"
    return "❌" if required else "—"


def span(values) -> str:
    """Rozsah počtov naprieč skupinami: „3" alebo „0–6"."""
    low, high = min(values), max(values)
    return str(low) if low == high else f"{low}–{high}"


def main() -> int:
    parser = argparse.ArgumentParser(description="Pokrytie assetov v Search kampaniach")
    parser.add_argument("--customer-id", required=True)
    parser.add_argument("--login-customer-id", default=os.environ.get("GOOGLE_ADS_CUSTOMER_ID"))
    parser.add_argument("--campaign-contains")
    parser.add_argument("--no-url-check", action="store_true", help="neotvárať cieľové stránky assetov")
    parser.add_argument("--no-quality", action="store_true", help="bez časti Kvalita assetov")
    parser.add_argument("--json")
    args = parser.parse_args()

    ga = build_client(args.login_customer_id).get_service("GoogleAdsService")

    campaigns = fetch_campaigns(ga, args.customer_id, args.campaign_contains)
    if not campaigns:
        print(f"Účet {args.customer_id}: žiadna aktívna Search kampaň, pokrytie assetov sa nehodnotí.")
        if not args.no_quality:     # assety účtu a PMax starnú aj bez Searchu
            asset_quality(ga, args)
        if not args.no_url_check:   # odkazy na účte a v PMax sa zobrazujú aj bez Searchu
            url_check(ga, args)
        return 0

    ad_groups = fetch_ad_groups(ga, args.customer_id)
    confirmed, pending, rejected = fetch_links(ga, args.customer_id)
    fetch_locations(ga, args.customer_id, confirmed)

    print(f"Účet {args.customer_id} | {len(campaigns)} aktívnych Search kampaní")
    print("Na úrovni účtu: " + (", ".join(
        f"{ASSET_TYPES[t][0].lower()} {len(confirmed[ACCOUNT][t])}"
        for t in ASSET_TYPES if confirmed[ACCOUNT][t]) or "nič"))
    print()

    result = {"customer_id": args.customer_id,
              "account_level": {t: len(ids) for t, ids in confirmed[ACCOUNT].items()},
              "campaigns": [], "rejected": rejected}
    worst = {}   # typ -> najnižší počet naprieč kampaňami
    hidden_sets = []   # popisky a úryvky: užšia sada pod cieľom skrýva väčšiu vyššie
    for campaign_id, name in sorted(campaigns.items(), key=lambda kv: kv[1]):
        # Kampaň bez aktívnej skupiny sa posúdi podľa účtu a kampane.
        groups = ad_groups.get(campaign_id) or {None: "(bez aktívnej skupiny)"}
        print(f"{name} · aktívne skupiny: {len(ad_groups.get(campaign_id, {}))}")
        row = {"campaign": name, "ad_groups": len(ad_groups.get(campaign_id, {})), "assets": {}}
        for asset_type, (label, ok, _weak, required, _note) in ASSET_TYPES.items():
            acc = confirmed[ACCOUNT][asset_type]
            camp = confirmed[("campaign", campaign_id)][asset_type]
            own = {gid: confirmed[("ad_group", gid)][asset_type] for gid in groups}
            counts = {gid: len(available(asset_type, acc, camp, own[gid])) for gid in groups}
            count = min(counts.values())
            unconfirmed = set().union(pending[ACCOUNT][asset_type],
                                      pending[("campaign", campaign_id)][asset_type],
                                      *(pending[("ad_group", gid)][asset_type] for gid in groups))
            state = verdict(asset_type, count)
            worst[asset_type] = min(worst.get(asset_type, count), count)
            weakest = sorted(groups[gid] for gid in groups if counts[gid] == count)
            uneven = count < max(counts.values())
            row["assets"][asset_type] = {
                "count": count, "best_ad_group": max(counts.values()),
                "account": len(acc), "campaign": len(camp),
                "ad_group_own": span([len(ids) for ids in own.values()]),
                "unconfirmed": len(unconfirmed), "verdict": state,
                "weakest_ad_groups": weakest if uneven else [],
            }
            detail = (f"účet {len(acc)}, kampaň {len(camp)}, "
                      f"skupiny {span([len(ids) for ids in own.values()])}")
            if unconfirmed:
                detail += f"; +{len(unconfirmed)} neoverených"
            target = f"cieľ {ok}+" if required else "voliteľné"
            print(f"  {state:<2} {label:<22} {count:>3}  ({target}; {detail})")
            if uneven:
                more = f" a {len(weakest) - 3} ďalších" if len(weakest) > 3 else ""
                print(f"       najslabšie skupiny ({len(weakest)} z {len(groups)}, najlepšia má "
                      f"{max(counts.values())}): {', '.join(weakest[:3])}{more}")
            hidden = {}
            for gid in groups:
                h = hidden_wider_set(asset_type, acc, camp, own[gid])
                if h:
                    hidden.setdefault((h["used"], h["used_n"], h["hidden"], h["hidden_n"]), []).append(groups[gid])
            for (used, used_n, above, above_n), names in hidden.items():
                where = "" if used != "skupina" else f" v {len(names)} skupinách ({', '.join(sorted(names)[:3])})"
                print(f"       ⚠️ užšia sada ({used} {used_n}){where} skrýva väčšiu vyššie ({above} {above_n}): "
                      f"doplň ju na {ok}+, alebo ju odpoj")
                hidden_sets.append({"campaign": name, "type": asset_type, "used": used, "used_n": used_n,
                                    "hidden": above, "hidden_n": above_n,
                                    "ad_groups": sorted(names) if used == "skupina" else []})
            row["assets"][asset_type]["hidden_wider_set"] = bool(hidden)
        result["campaigns"].append(row)
        print()

    gaps = [t for t in ASSET_TYPES if ASSET_TYPES[t][3] and worst[t] < ASSET_TYPES[t][1]]
    if gaps:
        print("Čo doplniť (aspoň v jednej reklamnej skupine pod cieľom):")
        for asset_type in gaps:
            label, ok, _weak, _required, note = ASSET_TYPES[asset_type]
            print(f"  {label}: najmenej {worst[asset_type]}, cieľ {ok}+ — {note}")
    else:
        print("Všetky povinné typy assetov sú vo všetkých reklamných skupinách na cieli.")
    optional = [ASSET_TYPES[t][0].lower() for t in ASSET_TYPES if not ASSET_TYPES[t][3] and worst[t] == 0]
    if optional:
        print(f"Voliteľné, zatiaľ nepoužité: {', '.join(optional)} — zváž podľa typu biznisu.")

    if rejected:
        print(f"\nZamietnuté alebo nezobrazované pripojenia ({len(rejected)}) — do počtov sa nerátajú:")
        for r in rejected[:20]:
            print(f"  {ASSET_TYPES.get(r['type'], (r['type'],))[0]} · {r['level']} „{r['where']}“ · "
                  f"{r['status']} ({r['reasons']})")
        if len(rejected) > 20:
            print(f"  … a ďalších {len(rejected) - 20} (všetky sú v --json)")

    result["hidden_sets"] = hidden_sets
    if not args.no_quality:
        result["quality"] = asset_quality(ga, args)

    if not args.no_url_check:
        result["urls"] = url_check(ga, args)

    print("\nLIMIT: počet je za najslabšiu skupinu kampane a ráta len schválené pripojenia. Rozvrhy "
          "a výber lokalít over v rozhraní.")

    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(result, fh, ensure_ascii=False, indent=2)
        print(f"\nJSON uložený: {args.json}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
