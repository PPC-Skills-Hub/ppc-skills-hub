#!/usr/bin/env python3
"""
ÚČEL
    Ceny zo stránok e-shopov (aj konkurencie) zadarmo, bez platených služieb.
      product   cena, ktorú zákazník dnes zaplatí: akciová a bežná (prečiarknutá) cena, cena „od“, varianty, mena,
                s DPH alebo bez, dostupnosť a platnosť akcie (priceValidUntil v minulosti = akcia skončila)
      category  zoznam produktov s cenami zo stránky kategórie (aj ďalšie strany)
      compare   ceny z kategórie konkurenta oproti našim produktom v účte (shopping_product), párovanie značka + rad
                + číslo modelu (landing_page_priority.match_offers, to isté ako /market-expansion), vážené nákladmi

    Prečo: benchmark Merchant Center má len produkt
    s GTIN, ktorý predávajú aj iní (Svetloshop SK ~7 % nákladov), a ceny v SERP sú platené (DataForSEO). Stránka kategórie
    konkurenta je zadarmo a pokryje aj produkty bez GTIN, ak majú značku a číslo modelu.

ZDROJE CENY NA STRÁNKE KATEGÓRIE (berie sa ten s najviac produktmi, vo výstupe ako „metóda“)
    shopify      verejné /collections/<handle>/products.json (cena, compare_at_price, dostupnosť)
    woocommerce  verejné Store API /wp-json/wc/store/v1/products?category=<id> (cena, bežná, akciová)
    json-ld      Product s offers v štruktúrovaných dátach
    microdata    itemtype schema.org/Product s itemprop price
    tiles        dlaždice v HTML: cena s menou a jeden odkaz na produkt v tom istom bloku; prečiarknutá cena (del, s,
                 trieda old/original/before…) = bežná, text „bez DPH“ = bez DPH. Heuristika: zoznam over pohľadom.
    Cenu, ktorú web dopĺňa až skriptom v prehliadači, skript nevidí (Firecrawl by ju videl, je platený a tu nie je).

POUŽITIE
    python3 scripts/page_prices.py product <URL> [<URL> …]
    python3 scripts/page_prices.py category <URL> [--pages 3] [--out zoznam.csv]
    python3 scripts/page_prices.py compare --client notebookbazar --url <kategória konkurenta> [--url …] [--pages 3]
        [--days 30] [--out porovnanie.csv]

    Slušnosť: robots.txt (skupina `*`) sa dodržiava vždy, medzi požiadavkami je pauza (--pause, predvolene 2 s),
    najviac 10 strán kategórie. Len čítanie: účet sa číta cez Google Ads API, stránky cez HTTP GET.

VÝSTUP
    Tabuľka na obrazovku, s --out aj CSV. compare: náš produkt, naša cena, cena konkurenta, rozdiel, náklady za --days
    dní; súhrn: koľko produktov a akú časť nákladov sa podarilo spárovať a medián rozdielu. Produkty vlastnej značky
    alebo bez čísla modelu sa spárovať nedajú (povie to súhrn).
"""

from __future__ import annotations
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import csv
import json
import re
import statistics
import sys
import time
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))

ROOT = Path(__file__).resolve().parent.parent
USER_AGENT = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/126.0 Safari/537.36")
TIMEOUT = 30
MAX_PAGES = 10
VAT_RATES = (1.2, 1.21, 1.23, 1.27)

CURRENCY_SIGNS = {"€": "EUR", "eur": "EUR", "kč": "CZK", "czk": "CZK", "ft": "HUF", "huf": "HUF", "zł": "PLN",
                  "pln": "PLN", "lei": "RON", "ron": "RON", "$": "USD", "usd": "USD"}
_CUR = r"(?:€|eur\b|kč|czk\b|ft\b|huf\b|zł|pln\b|lei\b|ron\b)"
_NUM = r"\d{1,3}(?:[   .]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?"
PRICE_RE = re.compile(rf"(?:(?P<c1>{_CUR})\s?(?P<n1>{_NUM})|(?P<n2>{_NUM})\s?(?:,-\s?|,–\s?)?(?P<c2>{_CUR}))"
                      rf"(?!\s*/)", re.I)
OLD_HINT = re.compile(r"old|before|original|standard|regular|crossed|strike|was|common|retail|list-?price|"
                      r"pred|povod|puvod|bezn|bezn|eredeti|regi|full-?price", re.I)
NET_HINT = re.compile(r"bez\s*dph|bez\s*dph|bezdph|excl|without[-_ ]?vat|net{1,2}o|áfa\s*nélkül|nett[oó]\b|novat|"
                      r"price-?net|price-?without", re.I)
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
SKIP_TEXT = {"script", "style", "noscript", "template", "svg"}


# ---------------------------------------------------------------------------------------------- čísla a mena

def parse_number(text) -> float | None:
    """„1 299,90“, „1.299“, „12 990“, 12.5 → float (rovnaké pravidlo ako feed_audit.parse_price, aj s medzerami)."""
    if isinstance(text, (int, float)):
        return float(text)
    s = re.sub(r"[   ]", "", str(text or ""))
    s = re.sub(r"[^0-9,.]", "", s)
    if not s:
        return None
    if "," in s and "." in s:
        dec = "," if s.rfind(",") > s.rfind(".") else "."
        s = s.replace("." if dec == "," else ",", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".") if len(s) - s.rfind(",") - 1 in (1, 2) else s.replace(",", "")
    elif s.count(".") > 1 or (s.count(".") == 1 and len(s) - s.rfind(".") - 1 == 3):
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


def find_prices(text: str) -> list[tuple[float, str]]:
    """Ceny s menou v texte: [(suma, mena)]. Cena za jednotku („€/m²“) a nula sa nerátajú."""
    out = []
    for m in PRICE_RE.finditer(text or ""):
        num = m.group("n1") or m.group("n2")
        cur = (m.group("c1") or m.group("c2") or "").lower()
        value = parse_number(num)
        if value and value > 0:
            out.append((value, CURRENCY_SIGNS.get(cur, cur.upper())))
    return out


# ---------------------------------------------------------------------------------------------- mini DOM

class Node:
    __slots__ = ("tag", "attrs", "children", "parent", "own_text")

    def __init__(self, tag: str, attrs: dict, parent: "Node | None"):
        self.tag, self.attrs, self.parent = tag, attrs, parent
        self.children: list[Node] = []
        self.own_text: list[str] = []

    def text(self) -> str:
        if self.tag in SKIP_TEXT:
            return ""
        parts = list(self.own_text)
        for c in self.children:
            parts.append(c.text())
        return " ".join(p for p in parts if p).strip()

    def iter(self):
        yield self
        for c in self.children:
            yield from c.iter()

    def classes(self) -> str:
        return " ".join(str(self.attrs.get(k) or "") for k in ("class", "id", "data-testid"))


class _Builder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#root", {}, None)
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = Node(tag, {k: (v or "") for k, v in attrs}, self.stack[-1])
        self.stack[-1].children.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.stack[-1].children.append(Node(tag, {k: (v or "") for k, v in attrs}, self.stack[-1]))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):     # neuzavreté značky v ceste sa zavrú s rodičom
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        data = data.strip()
        if data:
            self.stack[-1].own_text.append(data)


def parse_html(html: str) -> Node:
    b = _Builder()
    try:
        b.feed(html or "")
        b.close()
    except Exception:   # rozbité HTML: berieme, čo sa načítalo
        pass
    return b.root


# ---------------------------------------------------------------------------------------------- JSON-LD a mikrodáta

def jsonld_blocks(html: str) -> list:
    out = []
    for block in re.findall(r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>", html or "", re.S | re.I):
        try:
            out.append(json.loads(block.strip(), strict=False))
        except ValueError:
            continue
    return out


def _walk(node, found: list, kind: str):
    if isinstance(node, list):
        for x in node:
            _walk(x, found, kind)
    elif isinstance(node, dict):
        types = node.get("@type")
        types = types if isinstance(types, list) else [types]
        if any(str(t).split("/")[-1] == kind for t in types):
            found.append(node)
        for v in node.values():
            if isinstance(v, (list, dict)):
                _walk(v, found, kind)


def _short(value) -> str:
    return str(value or "").rstrip("/").split("/")[-1]


def offer_info(offers) -> dict:
    """Offer / AggregateOffer / zoznam ponúk → cena, bežná cena, od–do, mena, dostupnosť, platnosť, varianty."""
    offers = offers if isinstance(offers, list) else [offers] if offers else []
    info = {"price": None, "regular_price": None, "low": None, "high": None, "currency": None,
            "availability": None, "valid_until": None, "vat_included": None, "variants": []}
    for o in offers:
        if not isinstance(o, dict):
            continue
        kind = _short(o.get("@type"))
        cur = o.get("priceCurrency")
        if kind == "AggregateOffer":
            info["low"] = parse_number(o.get("lowPrice")) or info["low"]
            info["high"] = parse_number(o.get("highPrice")) or info["high"]
            info["currency"] = info["currency"] or cur
            if o.get("offers"):
                sub = offer_info(o["offers"])
                info["variants"] += sub["variants"]
            continue
        price = parse_number(o.get("price")) if o.get("price") not in (None, "") else None
        regular = None
        specs = o.get("priceSpecification") or []
        for spec in specs if isinstance(specs, list) else [specs]:
            if not isinstance(spec, dict):
                continue
            ptype = _short(spec.get("priceType"))
            value = parse_number(spec.get("price")) if spec.get("price") not in (None, "") else None
            if ptype in ("StrikethroughPrice", "ListPrice", "SRP", "MSRP"):
                regular = value
            elif value and price is None:
                price = value
            if spec.get("valueAddedTaxIncluded") is not None:
                info["vat_included"] = str(spec["valueAddedTaxIncluded"]).lower() in ("true", "1")
            cur = cur or spec.get("priceCurrency")
        if price is None:
            continue
        info["variants"].append({"name": o.get("name") or o.get("sku") or "", "sku": o.get("sku") or "",
                                 "price": price, "regular_price": regular,
                                 "availability": _short(o.get("availability")) or None})
        info["currency"] = info["currency"] or cur
        info["valid_until"] = info["valid_until"] or o.get("priceValidUntil")
    if info["variants"]:
        prices = [v["price"] for v in info["variants"]]
        main = min(info["variants"], key=lambda v: v["price"])
        info["price"] = main["price"]
        info["regular_price"] = main["regular_price"]
        info["availability"] = main["availability"]
        if len(set(prices)) > 1:
            info["low"], info["high"] = min(prices), max(prices)
    elif info["low"]:
        info["price"] = info["low"]
    if len(info["variants"]) <= 1:
        info["variants"] = []
    return info


def jsonld_products(html: str, base_url: str) -> list[dict]:
    found: list = []
    for block in jsonld_blocks(html):
        _walk(block, found, "Product")
    items = []
    for p in found:
        o = offer_info(p.get("offers"))
        if not o["price"]:
            continue
        brand = p.get("brand")
        brand = brand.get("name") if isinstance(brand, dict) else brand
        items.append({"name": str(p.get("name") or "").strip(), "url": urljoin(base_url, str(p.get("url") or "")),
                      "price": o["price"], "regular_price": o["regular_price"], "currency": o["currency"],
                      "availability": o["availability"], "brand": brand or "",
                      "gtin": p.get("gtin13") or p.get("gtin") or p.get("gtin14") or p.get("gtin8") or "",
                      "valid_until": o["valid_until"], "vat_included": o["vat_included"], "variants": o["variants"],
                      "low": o["low"], "high": o["high"], "sku": p.get("sku") or "",
                      "price_from": bool(o["low"] and o["high"] and o["high"] > o["low"])})
    return items


def microdata_products(root: Node, base_url: str) -> list[dict]:
    items = []
    for n in root.iter():
        if "schema.org/product" not in n.attrs.get("itemtype", "").lower():
            continue
        name = url = price = cur = regular = None
        price_from = False
        for d in n.iter():
            prop = d.attrs.get("itemprop", "")
            value = d.attrs.get("content") or d.text()
            if prop == "name" and not name:
                name = value
            elif prop == "url" and not url:
                url = d.attrs.get("href") or d.attrs.get("content")
            elif prop in ("price", "lowPrice") and price is None:
                price = parse_number(d.attrs.get("content") or (find_prices(d.text())[0][0] if find_prices(d.text())
                                                                else d.text()))
                price_from = prop == "lowPrice"
            elif prop == "priceCurrency" and not cur:
                cur = value
        if not url:
            link = next((d for d in n.iter() if d.tag == "a" and d.attrs.get("href")), None)
            url = link.attrs["href"] if link else ""
        if price:
            items.append({"name": (name or "").strip(), "url": urljoin(base_url, url or ""), "price": price,
                          "regular_price": regular, "currency": cur, "availability": None, "price_from": price_from})
    return items


# ---------------------------------------------------------------------------------------------- dlaždice v HTML

def _product_links(node: Node, page_url: str, memo: dict) -> frozenset:
    """Odkazy na produkty v podstrome (ten istý web, nie košík, účet, filter ani stránkovanie). Memo podľa id uzla."""
    key = id(node)
    if key in memo:
        return memo[key]
    links = set()
    if node.tag == "a":
        href = node.attrs.get("href", "")
        full = urljoin(page_url, href)
        parts, base = urlsplit(full), urlsplit(page_url)
        path = parts.path.rstrip("/")
        if (href and not href.startswith(("#", "javascript:", "mailto:", "tel:")) and parts.netloc == base.netloc
                and path and path != base.path.rstrip("/")
                and not re.search(r"/(cart|kosik|košík|basket|login|account|ucet|wishlist|compare|porovna)", path, re.I)
                and not re.search(r"(^|[?&])(page|p|strana|sort|order|filter)=", parts.query or "")):
            links.add(f"{parts.netloc}/{path.split('/')[-1]}")   # /collections/x/products/y = /products/y
    for c in node.children:
        links |= _product_links(c, page_url, memo)
    memo[key] = frozenset(links)
    return memo[key]


def _is_old(node: Node, stop: Node) -> bool:
    n = node
    while n is not None and n is not stop.parent:
        if n.tag in ("del", "s", "strike") or OLD_HINT.search(n.classes()):
            return True
        n = n.parent
    return False


def _is_net(node: Node) -> bool:
    near = " ".join([node.classes(), " ".join(node.own_text),
                     node.parent.classes() if node.parent else "",
                     " ".join(node.parent.own_text) if node.parent else ""])
    return bool(NET_HINT.search(near))


def _tile_name(tile: Node, link: str) -> str:
    best = ""
    for d in tile.iter():
        if d.tag in ("h2", "h3", "h4") and len(d.text()) > len(best):
            best = d.text()
    if best:
        return best
    for d in tile.iter():
        if d.tag == "a":
            for cand in (d.attrs.get("title", ""), d.text()):
                if len(cand) > len(best) and not find_prices(cand):
                    best = cand
        if d.tag == "img" and not best:
            best = d.attrs.get("alt", "")
    return re.sub(r"\s+", " ", best).strip()


CHROME_TAGS = {"nav", "header", "footer", "aside", "select", "option", "label"}
CHROME_CLASS = re.compile(r"(^|[\s_-])(menu|navbar|nav|navigation|filters?|breadcrumbs?|footer|sidebar|minicart|"
                          r"megamenu|submenu)([\s_-]|$)", re.I)


def _in_chrome(node: Node) -> bool:
    """Cena v menu, navigácii, filtri, hlavičke či päte stránky (napr. „Notebooky do 100 €“) nie je cena produktu."""
    n = node
    while n is not None:
        if n.tag in CHROME_TAGS or CHROME_CLASS.search(n.classes()):
            return True
        n = n.parent
    return False


def _tile_url(tile: Node, page_url: str, key: str) -> str:
    for d in tile.iter():
        if d.tag == "a" and d.attrs.get("href"):
            full = urljoin(page_url, d.attrs["href"])
            if f"{urlsplit(full).netloc}/{urlsplit(full).path.rstrip('/').split('/')[-1]}" == key:
                return full.split("#")[0]
    return "https://" + key


def tile_products(root: Node, page_url: str) -> list[dict]:
    """Dlaždice: blok s cenou (aj viacerými), v ktorom je práve jeden odkaz na produkt. Najširší taký blok."""
    memo: dict = {}
    price_nodes = []
    for n in root.iter():
        if n.tag in SKIP_TEXT:
            continue
        own = " ".join(n.own_text)
        if own and find_prices(own) and not _in_chrome(n):
            price_nodes.append(n)
    tiles: dict[int, tuple[Node, str, list[Node]]] = {}
    for pn in price_nodes:
        tile, n = None, pn
        while n is not None and n.tag != "#root":
            links = _product_links(n, page_url, memo)
            if len(links) > 1:
                break
            if len(links) == 1:
                tile = n
            n = n.parent
        if tile is None:
            continue
        link = next(iter(_product_links(tile, page_url, memo)))
        tiles.setdefault(id(tile), (tile, link, []))[2].append(pn)

    items, seen = [], set()
    for tile, link, nodes in tiles.values():
        if link in seen:
            continue
        current, old, net = [], [], []
        for pn in nodes:
            for value, cur in find_prices(" ".join(pn.own_text)):
                (old if _is_old(pn, tile) else net if _is_net(pn) else current).append((value, cur))
        main = current or net
        if not main:
            continue
        price, cur = main[0]
        regular = max((v for v, _ in old), default=None)
        name = _tile_name(tile, link)
        if len(name) < 3:
            continue
        seen.add(link)
        items.append({"name": name, "url": _tile_url(tile, page_url, link), "price": price,
                      "regular_price": regular if regular and regular > price else None, "currency": cur,
                      "availability": None, "vat_included": False if (not current and net) else None})
    return items


# ---------------------------------------------------------------------------------------------- platformy

def shopify_products(fetcher: "Fetcher", page_url: str, html: str, pages: int) -> list[dict]:
    m = re.search(r"/collections/([^/?#]+)", urlsplit(page_url).path)
    if not m or not re.search(r"cdn\.shopify\.com|/cdn/shop/|Shopify\.(?:shop|theme|routes)|shopify-section", html or ""):
        return []
    base = f"{urlsplit(page_url).scheme}://{urlsplit(page_url).netloc}"
    cur = re.search(r'Shopify\.currency\s*=\s*\{[^}]*"active"\s*:\s*"([A-Z]{3})"', html or "")
    cur = cur.group(1) if cur else (re.search(r'og:price:currency"\s+content="([A-Z]{3})', html or "") or [None, None])[1]
    items = []
    for page in range(1, pages + 1):
        r = fetcher.get(f"{base}/collections/{m.group(1)}/products.json?limit=250&page={page}")
        if r.status_code != 200:
            break
        products = r.json().get("products", [])
        for p in products:
            items += shopify_variant_items(p, base, cur)
        if len(products) < 250:
            break
    return items


def shopify_variant_items(p: dict, base: str, cur: str | None) -> list[dict]:
    """Produkt z products.json → ponuka za každý variant s vlastným názvom, SKU a cenou. Najlacnejší variant pod
    názvom celého produktu by k jeho konfigurácii priradil cudziu cenu (kontrola 19. 11. 2026, bod 4). Dostupné
    varianty, ak nejaký je, inak všetky. Názov variantu sa pripojí k názvu produktu (Default Title nie)."""
    variants = p.get("variants") or []
    avail = [v for v in variants if v.get("available")] or variants
    url = f"{base}/products/{p.get('handle')}"
    out = []
    for v in avail:
        price, regular = parse_number(v.get("price")), parse_number(v.get("compare_at_price"))
        if not price:
            continue
        vtitle = str(v.get("title") or "").strip()
        named = vtitle and vtitle.lower() != "default title"
        out.append({"name": f"{p.get('title', '')} {vtitle}".strip() if named else p.get("title", ""),
                    "url": f"{url}?variant={v['id']}" if len(variants) > 1 and v.get("id") else url,
                    "price": price, "regular_price": regular if regular and regular > price else None,
                    "currency": cur, "brand": p.get("vendor", ""), "sku": v.get("sku") or "",
                    "availability": "InStock" if v.get("available") else "OutOfStock"})
    return out


def woocommerce_products(fetcher: "Fetcher", page_url: str, html: str, pages: int) -> list[dict]:
    if "woocommerce" not in (html or "").lower():
        return []
    parts = urlsplit(page_url)
    base = f"{parts.scheme}://{parts.netloc}"
    slug = unquote(parts.path.rstrip("/").split("/")[-1])
    r = fetcher.get(f"{base}/wp-json/wc/store/v1/products/categories?per_page=100")
    if r.status_code != 200:
        return []
    cat = next((c for c in r.json() if c.get("slug") == slug), None)
    if not cat:
        return []
    items = []
    for page in range(1, pages + 1):
        r = fetcher.get(f"{base}/wp-json/wc/store/v1/products?category={cat['id']}&per_page=100&page={page}")
        if r.status_code != 200:
            break
        products = r.json()
        for p in products:
            pr = p.get("prices") or {}
            unit = 10 ** int(pr.get("currency_minor_unit", 2) or 0)
            price = (parse_number(pr.get("price")) or 0) / unit
            regular = (parse_number(pr.get("regular_price")) or 0) / unit
            if price <= 0:
                continue
            rng = pr.get("price_range") or {}
            low, high = parse_number(rng.get("min_amount")), parse_number(rng.get("max_amount"))
            items.append({"name": re.sub(r"<[^>]+>", "", p.get("name", "")), "url": p.get("permalink", ""),
                          "price": price, "regular_price": regular if regular > price else None,
                          "currency": pr.get("currency_code"),
                          "availability": "InStock" if p.get("is_in_stock") else "OutOfStock",
                          "price_from": bool(low and high and high > low)})   # variabilný produkt: cena „od“
        if len(products) < 100:
            break
    return items


# ---------------------------------------------------------------------------------------------- sťahovanie

class Fetcher:
    """HTTP s robots.txt (skupina `*`) a pauzou medzi požiadavkami."""

    def __init__(self, pause: float = 2.0, http=None):
        import requests
        self.http = http or requests.Session()
        self.pause = pause
        self.robots: dict[str, tuple[str, str | None]] = {}
        self.last = 0.0

    def allowed(self, url: str) -> tuple[bool, str]:
        import robots_txt
        host = urlsplit(url).netloc
        if host not in self.robots:
            state, text, _ = robots_txt.fetch(url, self.http)
            self.robots[host] = (state, text)
        state, text = self.robots[host]
        if state != "ok":
            return True, ""      # bez robots.txt alebo nedostupný: bez obmedzenia (nedostupný = opatrne, len 1 stránka)
        verdict = robots_txt.check(text, url, agents=("*",))["*"]
        return verdict["allowed"], verdict.get("rule") or ""

    def get(self, url: str):
        ok, rule = self.allowed(url)
        if not ok:
            raise PermissionError(f"robots.txt zakazuje {url} (pravidlo {rule}); stránku nečítam")
        wait = self.pause - (time.time() - self.last)
        if wait > 0:
            time.sleep(wait)
        for attempt in range(3):    # 429 = web nás brzdí: počkať (Retry-After, inak 15 a 30 s) a skúsiť znova
            r = self.http.get(url, timeout=TIMEOUT, headers={"User-Agent": USER_AGENT,
                                                             "Accept-Language": "sk,cs;q=0.8"})
            self.last = time.time()
            if r.status_code != 429 or attempt == 2:
                return r
            retry = r.headers.get("Retry-After", "")
            time.sleep(min(int(retry), 60) if retry.isdigit() else 15 * (attempt + 1))
        return r


def next_page(root: Node, url: str) -> str | None:
    for n in root.iter():
        if n.tag in ("link", "a") and "next" in n.attrs.get("rel", "").lower().split() and n.attrs.get("href"):
            return urljoin(url, n.attrs["href"])
    return None


def category_items(fetcher: Fetcher, url: str, pages: int = 1) -> tuple[list[dict], str, list[str]]:
    """Produkty z kategórie: (položky, metóda, poznámky). Berie zdroj s najviac produktmi z prvej strany, ďalšie
    strany cez rel=next (pri Shopify a WooCommerce stránkuje ich rozhranie)."""
    pages = max(1, min(pages, MAX_PAGES))
    notes = []
    r = fetcher.get(url)
    if r.status_code != 200:
        return [], "", [f"HTTP {r.status_code} pre {url}"]
    html, final = r.text, r.url
    for name, fn in (("shopify", shopify_products), ("woocommerce", woocommerce_products)):
        try:
            items = fn(fetcher, final, html, pages)
        except PermissionError as exc:   # robots.txt zakazuje rozhranie: ostáva HTML
            notes.append(f"{name}: {exc}")
            items = []
        except Exception as exc:   # rozhranie vypnuté alebo iné: pokračuje sa HTML
            notes.append(f"{name}: {type(exc).__name__}")
            items = []
        if items:
            return items, name, notes
    method, items, page_url = "", [], final
    for page in range(pages):
        root = parse_html(html)
        candidates = {"json-ld": jsonld_products(html, page_url), "microdata": microdata_products(root, page_url),
                      "tiles": tile_products(root, page_url)}
        if not method:
            method = max(candidates, key=lambda k: len(candidates[k]))
        found = candidates[method]
        known = {i["url"] for i in items}
        items += [i for i in found if i["url"] not in known]
        nxt = next_page(root, page_url)
        if page + 1 >= pages or not nxt or nxt == page_url:
            break
        r = fetcher.get(nxt)
        if r.status_code != 200:
            notes.append(f"HTTP {r.status_code} pre {nxt}")
            break
        html, page_url = r.text, r.url
    if not items:
        notes.append("cenu sme na stránke nenašli; web ju možno dopĺňa skriptom až v prehliadači")
    return items, method, notes


RELATED_CLASS = re.compile(r"related|upsell|cross-?sell|recommend|similar|podobn|suvisiac|carousel|slider|recent", re.I)


def html_product_price(root: Node) -> dict | None:
    """Stránka produktu bez štruktúrovaných dát: najmenší blok okolo nadpisu h1, v ktorom je cena (mimo menu,
    súvisiacich produktov a karuselov). Prečiarknutá cena = bežná, text „bez DPH“ = bez DPH."""
    h1 = next((n for n in root.iter() if n.tag == "h1" and n.text()), None)
    if h1 is None:
        return None

    def price_nodes(scope: Node) -> list[Node]:
        out = []
        for n in scope.iter():
            if n.tag in SKIP_TEXT or not n.own_text or not find_prices(" ".join(n.own_text)) or _in_chrome(n):
                continue
            a, related = n, False
            while a is not None and a is not scope:
                if RELATED_CLASS.search(a.classes()):
                    related = True
                    break
                a = a.parent
            if not related:
                out.append(n)
        return out

    scope, nodes = h1, []
    while scope is not None and not nodes:
        nodes = price_nodes(scope)
        if not nodes:
            scope = scope.parent
    if not nodes:
        return None
    current, old, net = [], [], []
    for pn in nodes:
        for value, cur in find_prices(" ".join(pn.own_text)):
            (old if _is_old(pn, scope) else net if _is_net(pn) else current).append((value, cur))
    main = current or net
    if not main:
        return None
    price, cur = main[0]
    regular = max((v for v, _ in old), default=None)
    return {"name": re.sub(r"\s+", " ", h1.text()), "price": price, "currency": cur,
            "regular_price": regular if regular and regular > price else None,
            "vat_included": False if (not current and net) else None}


def product_info(fetcher: Fetcher, url: str) -> dict:
    r = fetcher.get(url)
    out = {"url": url, "status": r.status_code, "final_url": r.url}
    if r.status_code != 200:
        return out
    html = r.text
    items = jsonld_products(html, r.url)
    method = "json-ld"
    if not items:
        items, method = microdata_products(parse_html(html), r.url), "microdata"
    if not items:
        m = re.search(r'property=["\'](?:product|og):price:amount["\'][^>]*content=["\']([^"\']+)', html, re.I)
        c = re.search(r'property=["\'](?:product|og):price:currency["\'][^>]*content=["\']([^"\']+)', html, re.I)
        if m and parse_number(m.group(1)):
            items, method = [{"name": "", "price": parse_number(m.group(1)), "regular_price": None,
                              "currency": c.group(1) if c else None}], "meta"
    if not items:
        found = html_product_price(parse_html(html))
        if found:
            items, method = [found], "html"
    if not items:
        out["note"] = "cenu sme nenašli (JSON-LD, mikrodáta, meta ani pri nadpise); web ju možno dopĺňa skriptom"
        return out
    item = max(items, key=lambda i: len(i.get("variants") or []) + bool(i.get("name")))
    out.update(item)
    out["method"] = method
    vu = str(item.get("valid_until") or "")[:10]
    out["expired"] = bool(re.match(r"\d{4}-\d{2}-\d{2}$", vu)) and vu < date.today().isoformat()
    return out


# ---------------------------------------------------------------------------------------------- porovnanie s účtom

CONFIG_SIZE = re.compile(r"(\d+)\s?(gb|tb)\b")
CPU_TIER = re.compile(r"\b(i[3579]|ryzen\s?[3579]|r[3579])\b")
GRADE_WORDS = {"a", "b", "c", "d"}
# Slová, ktoré robia z modelu iné zariadenie (Latitude 7320 Detachable ≠ Latitude 7320), a dotyková verzia. Strana
# s ním a strana bez neho sa nepárujú, resp. dotyk len ako rovnaký model (notebookbazar oproti konkurent-a.sk 19. 11. 2026).
DEVICE_WORDS = {"detachable", "rugged", "x360", "flip", "convertible"}
TOUCH_WORDS = {"touch", "dotykovy", "touchscreen"}


OS_RE = re.compile(r"\b(?:windows|win)\s?\d+(?:\s(?:pro|home))?\b|\b(?:ios|macos|chromeos)\b")


def _tokens(text: str) -> list[str]:
    """Slová bez diakritiky; operačný systém („Windows 11“) sa vynechá, jeho číslo nie je číslo modelu."""
    from ngram_search_terms import fold
    return re.findall(r"[a-z0-9]+", OS_RE.sub(" ", fold(text or "")))


def config_of(text: str) -> tuple[frozenset, frozenset]:
    """Konfigurácia z textu: veľkosti pamäte a disku (16GB, 256GB, 1TB) a rad procesora (i5, Ryzen 7)."""
    from ngram_search_terms import fold
    t = fold(text or "").replace("-", " ")
    sizes = frozenset(f"{n}{u}" for n, u in CONFIG_SIZE.findall(re.sub(r"(?<=[a-z])(?=\d)", " ", t)))
    tiers = frozenset(x.replace(" ", "") for x in CPU_TIER.findall(t))
    return sizes, tiers


def match_level(title: str, brand: str, offer_text: str) -> str | None:
    """Zhoda nášho produktu s ponukou konkurenta: „presná“ (model aj konfigurácia), „model“ (rovnaký model, iná alebo
    neuvedená konfigurácia), None. Model ako v landing_page_priority.match_offers: značka, rad za značkou, časti
    s písmenami aj číslicami (L14, G8, M1) všetky, samotné čísla aspoň z polovice (Gen 3, 840, 2020), žiadny variant
    navyše (Pro, Max…). Konfigurácia (16GB, 256GB, i5) a stav (B, C) sa do modelu nerátajú."""
    from landing_page_priority import VARIANT_WORDS, core_title, model_line
    core = core_title(title)
    ours = _tokens(core)
    sizes, tiers = config_of(core)
    config_tokens = {s for s in sizes} | {t for t in tiers}
    # číslo za „ryzen“ je rad procesora, nie číslo modelu: inak „845 G8 Ryzen 5“ prešlo ako „835 G8 Ryzen 5“
    # (polovica čísel modelu splnená päťkou; notebookbazar oproti konkurent-a.sk 19. 11. 2026)
    model = [t for i, t in enumerate(ours) if any(c.isdigit() for c in t) and t not in config_tokens
             and not CONFIG_SIZE.fullmatch(t) and not re.fullmatch(r"\d{4,5}[a-z]{1,2}\d?", t)
             and not (t.isdigit() and i and ours[i - 1] == "ryzen")]
    mixed = {t for t in model if not t.isdigit()}
    pure = {t for t in model if t.isdigit()}
    if not (mixed or pure):
        return None
    their_list = _tokens(offer_text)
    theirs = set(their_list)
    brand_tokens = set(_tokens(brand))
    if brand_tokens and not brand_tokens <= theirs:
        return None
    line = model_line(core, brand) - GRADE_WORDS
    need_pure = len(pure) if not mixed else -(-len(pure) // 2)
    if not mixed <= theirs or len(pure & theirs) < need_pure or not line <= theirs:
        return None
    if (theirs & VARIANT_WORDS) - set(ours):
        return None
    if (theirs ^ set(ours)) & DEVICE_WORDS:          # Detachable, Rugged, x360 na jednej strane = iné zariadenie
        return None
    # variant hneď za číslom modelu, ktorý my nemáme: „M1 Pro“ ≠ „M1“, hoci „Pro“ máme v „MacBook Pro“
    our_pairs = set(zip(ours, ours[1:]))
    for t, nxt in zip(their_list, their_list[1:]):
        if t in mixed | pure and nxt in VARIANT_WORDS and (t, nxt) not in our_pairs:
            return None
    their_sizes, their_tiers = config_of(offer_text)
    same_sizes = sizes and their_sizes and sizes == their_sizes
    # rad procesora uvedený na oboch stranách a rovnaký, alebo nikde (MacBook M1: čip je v modeli); chýba na jednej
    # strane = neoverené, len zhoda modelu (kontrola 19. 11. 2026, bod 3)
    same_tier = tiers == their_tiers
    # konkrétny procesor (1145G7, 11800H), keď ho uvádzajú obe strany, sa musí zhodovať; rad i5 pri rovnakom modeli
    # a generácii notebooku bez neho stačí
    ours_cpu, their_cpu = cpu_models(core), cpu_models(offer_text)
    same_cpu = not ours_cpu or not their_cpu or ours_cpu == their_cpu
    same_touch = bool(set(ours) & TOUCH_WORDS) == bool(theirs & TOUCH_WORDS)    # dotyková verzia je konfigurácia
    return "presná" if same_sizes and same_tier and same_cpu and same_touch else "model"


CPU_MODEL = re.compile(r"\b\d{4,5}[a-z]{1,2}\d?\b")


def cpu_models(text: str) -> frozenset:
    """Označenia procesora z textu: 1145G7, 11800H, 8250U, 5650U (i5-1145G7 aj core-i5-1145g7 v adrese)."""
    from ngram_search_terms import fold
    return frozenset(CPU_MODEL.findall(fold(text or "").replace("-", " ").replace("_", " ")))


def offer_text(item: dict) -> str:
    """Názov ponuky + slová z adresy produktu (konkurent má v dlaždici často len model, konfiguráciu v adrese)."""
    slug = urlsplit(item.get("url") or "").path.rstrip("/").split("/")[-1]
    return f"{item.get('name', '')} {unquote(slug).replace('-', ' ').replace('_', ' ')}"


def compare_items(ours: list[dict], theirs: list[dict]) -> list[dict]:
    """Naše produkty (title, brand, price, currency, cost) oproti ponukám konkurenta. Ku každému najlacnejšia ponuka
    s presnou zhodou, inak s rovnakým modelom (level „model“). Ponuka v inej mene sa nepáruje, cena „od“
    (price_from: rozpätie variantov) najviac ako rovnaký model."""
    texts = [(t, offer_text(t)) for t in theirs]
    rows = []
    for p in ours:
        exact, model = [], []
        for t, text in texts:
            if t.get("currency") and p.get("currency") and t["currency"] != p["currency"]:
                continue
            level = match_level(p["title"], p.get("brand", ""), text)
            if level == "presná" and t.get("price_from"):
                level = "model"           # cena „od“ (rozpätie variantov) patrí neznámemu variantu
            if level == "presná":
                exact.append(t)
            elif level == "model":
                model.append(t)
        hits, level = (exact, "presná") if exact else (model, "model") if model else ([], "")
        best = min(hits, key=lambda t: t["price"]) if hits else None
        rows.append({**p, "level": level, "matches": len(hits), "their_price": best["price"] if best else None,
                     "their_name": best["name"] if best else "", "their_url": best["url"] if best else "",
                     "diff_pct": (p["price"] - best["price"]) / best["price"] * 100 if best and best["price"] else None})
    return rows


def compare_summary(rows: list[dict]) -> dict:
    """Súhrn: medián rozdielu len z presných zhôd (rovnaký model aj konfigurácia); zhoda len modelu sa počíta zvlášť."""
    exact = [r for r in rows if r.get("level") == "presná"]
    model = [r for r in rows if r.get("level") == "model"]
    cost = sum(r.get("cost", 0) for r in rows)
    diffs = [r["diff_pct"] for r in exact]
    return {"products": len(rows), "matched": len(exact), "model_only": len(model), "cost": cost,
            "matched_cost": sum(r.get("cost", 0) for r in exact),
            "model_cost": sum(r.get("cost", 0) for r in model),
            "median_diff": statistics.median(diffs) if diffs else None,
            "cheaper": sum(d < -5 for d in diffs), "same": sum(-5 <= d <= 5 for d in diffs),
            "dearer": sum(d > 5 for d in diffs)}


def fetch_our_products(client_key: str, days: int) -> tuple[list[dict], str, str]:
    """Produkty účtu zo shopping_product a náklady za `days` dní (shopping_performance_view).
    Vracia (produkty, názov účtu, mena účtu); cena produktu je v mene feedu, náklady v mene účtu."""
    from datetime import timedelta
    import daily_check
    cfg = daily_check.load_config()
    account = next((a for a in cfg["accounts"] if a["client"] == client_key), None)
    if not account:
        raise SystemExit(f"Klient „{client_key}“ nie je v operations/daily-check-config.json.")
    ga = daily_check.build_client(account["login_customer_id"]).get_service("GoogleAdsService")
    cid = account["customer_id"]
    account_currency = next(iter(ga.search(customer_id=cid, query="SELECT customer.currency_code FROM customer"))
                            ).customer.currency_code
    products = []
    for r in ga.search(customer_id=cid, query="""
            SELECT shopping_product.merchant_center_id, shopping_product.feed_label, shopping_product.channel,
                   shopping_product.item_id, shopping_product.title, shopping_product.brand,
                   shopping_product.price_micros, shopping_product.currency_code
            FROM shopping_product"""):
        sp = r.shopping_product
        products.append({"mc": sp.merchant_center_id, "feed_label": sp.feed_label, "channel": sp.channel.name,
                         "item_id": sp.item_id, "title": sp.title, "brand": sp.brand,
                         "price": sp.price_micros / 1e6, "currency": sp.currency_code})
    end = date.today() - timedelta(days=1)
    start = end - timedelta(days=days - 1)
    costs = [{"mc": r.segments.product_merchant_id, "feed_label": r.segments.product_feed_label,
              "channel": r.segments.product_channel.name, "item_id": r.segments.product_item_id,
              "cost": r.metrics.cost_micros / 1e6}
             for r in ga.search(customer_id=cid, query=f"""
            SELECT segments.product_merchant_id, segments.product_feed_label, segments.product_channel,
                   segments.product_item_id, metrics.cost_micros FROM shopping_performance_view
            WHERE segments.date BETWEEN '{start}' AND '{end}' AND metrics.cost_micros > 0""")]
    merged, conflicts = merge_products(products, costs)
    if conflicts:
        print(f"Produkty s rovnakým MC, feed labelom a ID, ale inou cenou (napr. viac jazykov): {conflicts}; "
              f"z porovnania vynechané, cenu nevyberám podľa poradia.")
    return merged, account["name"], account_currency


def product_key(row: dict) -> tuple[str, str, str]:
    """Identita produktu v Shoppingu: MC, feed label, ID (ako price_history.key_of). Samotné ID nestačí: jeden účet
    môže mať to isté ID v dvoch MC alebo trhoch (notebookbazar: MC notebookbazar v EUR a MC notebookbazarcz v CZK, 705 ID, 19. 11. 2026)."""
    return str(row["mc"]), row.get("feed_label") or "", str(row["item_id"]).lower()


def merge_products(products: list[dict], costs: list[dict]) -> tuple[list[dict], int]:
    """Naše produkty (kanál ONLINE, s cenou) s nákladmi priradenými podľa plnej identity (product_key).
    Rovnaká identita s inou cenou alebo menou (napr. viac jazykov pod jedným feed labelom) = konflikt: produkt sa
    vynechá, nevyberá sa podľa poradia. Vracia (produkty, počet konfliktov)."""
    out: dict[tuple, dict] = {}
    conflict: set[tuple] = set()
    for p in products:
        if p.get("channel", "ONLINE") != "ONLINE" or not p.get("price"):
            continue
        k = product_key(p)
        if k in out and (out[k]["price"], out[k]["currency"]) != (p["price"], p["currency"]):
            conflict.add(k)
        out.setdefault(k, {"mc": str(p["mc"]), "feed_label": p.get("feed_label") or "", "item_id": p["item_id"],
                           "title": p["title"], "brand": p.get("brand", ""), "price": p["price"],
                           "currency": p["currency"], "cost": 0.0})
    for c in costs:
        if c.get("channel", "ONLINE") != "ONLINE":
            continue
        p = out.get(product_key(c))
        if p:
            p["cost"] += c["cost"]
    return [p for k, p in out.items() if k not in conflict], len(conflict)


# ---------------------------------------------------------------------------------------------- výpis

def money(v, cur="") -> str:
    return "—" if v is None else f"{v:,.2f}".replace(",", " ").replace(".", ",") + (f" {cur}" if cur else "")


def print_items(items: list[dict], method: str, notes: list[str], url: str):
    print(f"Kategória: {url}")
    print(f"Metóda: {method or '—'} · produktov: {len(items)}" + ("" if not notes else " · " + "; ".join(notes)))
    print()
    print("| Produkt | Cena | Bežná | Mena | Dostupnosť |")
    print("|---|---:|---:|---|---|")
    for i in items:
        price = ("od " if i.get("price_from") else "") + money(i["price"])
        print(f"| {i['name'][:70].replace('|', '/')} | {price} | {money(i.get('regular_price'))} | "
              f"{i.get('currency') or '—'} | {i.get('availability') or '—'} |")


def write_csv(path: Path, rows: list[dict], fields: list[str]):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    print(f"\nZapísané: {path}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Ceny zo stránok e-shopov (len čítanie)")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("product", help="cena na stránke produktu")
    p.add_argument("urls", nargs="+")
    p = sub.add_parser("category", help="zoznam produktov s cenami z kategórie")
    p.add_argument("url")
    p.add_argument("--pages", type=int, default=1)
    p.add_argument("--out", type=Path)
    p = sub.add_parser("compare", help="kategória konkurenta oproti našim produktom v účte")
    p.add_argument("--client", required=True)
    p.add_argument("--url", action="append", required=True)
    p.add_argument("--pages", type=int, default=3)
    p.add_argument("--days", type=int, default=30)
    p.add_argument("--all", action="store_true", help="vypísať aj nespárované produkty")
    p.add_argument("--out", type=Path)
    for sp in sub.choices.values():
        sp.add_argument("--pause", type=float, default=2.0, help="sekundy medzi požiadavkami (min. 1)")
    args = parser.parse_args()
    fetcher = Fetcher(pause=max(1.0, args.pause))

    try:
        if args.cmd == "product":
            for url in args.urls:
                info = product_info(fetcher, url)
                print(f"\n{url}")
                if info.get("status") != 200 or not info.get("price"):
                    print(f"  HTTP {info.get('status')} · {info.get('note', 'cena nenájdená')}")
                    continue
                cur = info.get("currency") or ""
                print(f"  {info.get('name') or '—'} ({info['method']})")
                line = f"  cena {money(info['price'], cur)}"
                if info.get("regular_price") and info["regular_price"] > info["price"]:
                    line += (f", bežná {money(info['regular_price'], cur)} "
                             f"(zľava {(1 - info['price'] / info['regular_price']) * 100:.0f} %)")
                if info.get("low") and info.get("high") and info["high"] > info["low"]:
                    line += f", od {money(info['low'], cur)} do {money(info['high'], cur)}"
                print(line)
                extra = []
                if info.get("availability"):
                    extra.append(f"dostupnosť {info['availability']}")
                if info.get("vat_included") is not None:
                    extra.append("s DPH" if info["vat_included"] else "BEZ DPH")
                if info.get("valid_until"):
                    extra.append(f"platí do {str(info['valid_until'])[:10]}"
                                 + (" — AKCIA SKONČILA, cena v dátach je stará" if info.get("expired") else ""))
                if info.get("gtin"):
                    extra.append(f"GTIN {info['gtin']}")
                if extra:
                    print("  " + " · ".join(extra))
                for v in info.get("variants") or []:
                    print(f"    variant {v['name'] or v['sku']}: {money(v['price'], cur)}"
                          + (f" (bežná {money(v['regular_price'], cur)})" if v.get("regular_price") else ""))
            return 0

        if args.cmd == "category":
            items, method, notes = category_items(fetcher, args.url, args.pages)
            print_items(items, method, notes, args.url)
            if args.out:
                write_csv(args.out, items, ["name", "url", "price", "regular_price", "currency", "availability"])
            return 0 if items else 1

        theirs = []
        for url in args.url:
            items, method, notes = category_items(fetcher, url, args.pages)
            print(f"Konkurent: {url} · metóda {method or '—'} · produktov {len(items)}"
                  + ("" if not notes else " · " + "; ".join(notes)))
            theirs += items
        if not theirs:
            print("Ceny konkurenta sa nepodarilo načítať, porovnanie nie je.")
            return 1
        ours, name, acc_cur = fetch_our_products(args.client, args.days)
        their_cur = statistics.mode([t["currency"] for t in theirs if t.get("currency")] or [""])
        other = [p for p in ours if their_cur and p.get("currency") and p["currency"] != their_cur]
        ours = [p for p in ours if p not in other]
        rows = compare_items(ours, theirs)
        s = compare_summary(rows)
        share = lambda c: f"{(c / s['cost'] * 100) if s['cost'] else 0:.0f} %"
        print(f"\n{name}: {s['products']} produktov v {their_cur or 'mene konkurenta'}"
              + (f" ({len(other)} v inej mene vynechaných)" if other else "")
              + f", náklady za {args.days} dní {money(s['cost'], acc_cur)}.")
        print(f"Presná zhoda (model aj konfigurácia): {s['matched']} produktov, {money(s['matched_cost'], acc_cur)} "
              f"nákladov ({share(s['matched_cost'])}). Len rovnaký model: {s['model_only']} "
              f"({money(s['model_cost'], acc_cur)}, {share(s['model_cost'])}), do mediánu sa nerátajú.")
        if s["median_diff"] is not None:
            print(f"Medián rozdielu pri presnej zhode: {s['median_diff']:+.1f} % (kladný = sme drahší). "
                  f"Lacnejší o 5 %+: {s['cheaper']}, ±5 %: {s['same']}, drahší o 5 %+: {s['dearer']}.")
        print("Spárovať sa dá len produkt so značkou a číslom modelu v titulku; vlastná značka a produkty bez čísla "
              "ostanú nespárované. Stav (A/B/C), záruka a doprava sa neporovnávajú; ceny konkurenta môžu byť bez DPH "
              "(pozri jeho stránku).\n")
        shown = sorted([r for r in rows if r["their_price"] or args.all],
                       key=lambda r: (r.get("level") != "presná", -r.get("cost", 0)))
        print(f"| Náš produkt | Naša cena | Zhoda | Konkurent | Cena konkurenta | Rozdiel | Náklady ({acc_cur}) |")
        print("|---|---:|---|---|---:|---:|---:|")
        for r in shown[:60]:
            diff = f"{r['diff_pct']:+.0f} %" if r["diff_pct"] is not None else "—"
            print(f"| {r['title'][:55].replace('|', '/')} | {money(r['price'])} | {r.get('level') or '—'} | "
                  f"{(r['their_name'] or '—')[:45].replace('|', '/')} | {money(r['their_price'])} | {diff} | "
                  f"{money(r.get('cost', 0))} |")
        if args.out:
            write_csv(args.out, rows, ["mc", "feed_label", "item_id", "title", "brand", "price", "currency", "cost",
                                       "level", "matches",
                                       "their_name", "their_price", "their_url", "diff_pct"])
        return 0
    except PermissionError as exc:
        print(str(exc))
        return 1


if __name__ == "__main__":
    sys.exit(main())
