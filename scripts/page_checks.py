#!/usr/bin/env python3
"""
Strojová kontrola obsahu cieľovej stránky z HTML (bez API, bez skóre)
====================================================================

ÚČEL
    Čo sa dá o cieľovej stránke platenej návštevnosti overiť jedným GET požiadavkom, bez úsudku a bez známky.
    Modul volajú iné skripty (quality_score.py časť 5a, launch_check.py bod 10); samostatne sa nespúšťa.
    Každá kontrola má tri výsledky: áno, nie, neoverené. „Neoverené“ nie je nález.

      - slová kľúčového slova v <title> a v <h1> (kmene bez diakritiky, text_checks.stem)
      - čísla z bežiacich nadpisov reklamy prítomné v texte stránky (text_checks.find_numbers; rok a čísla bez
        jednotky pod 10 sa neporovnávajú)
      - formulár v HTML a počet jeho viditeľných polí (len číslo, bez hodnotenia; vyhľadávanie a newsletter
        sa nepočítajú)
      - odkaz na telefón (href="tel:"), meta viewport, hodnotenie v štruktúrovaných dátach (je / nie je)
      - cieľom je článok alebo blog (podľa cesty URL)
      - pri účte na dopyty: stránka bez formulára aj bez telefónu

OBMEDZENIA
    - Vidí len HTML zo servera. Formulár, telefón alebo obsah, ktorý dopĺňa skript v prehliadači, tu chýba:
      pri značkách vkladaného formulára (iframe, známi poskytovatelia) je výsledok „neoverené“, inak „v HTML nie je“
      s poznámkou, že ho treba pozrieť v prehliadači. Stav skladaný skriptom (odpočet, akcia) sa z HTML nehodnotí.
    - 401, 403, 429 a 503 znamenajú ochranu proti robotom, nie chybu stránky: všetko je „neoverené“.
    - Nehodnotí rýchlosť, poradie prvkov na obrazovke, zrozumiteľnosť ponuky ani dôveryhodnosť. To ostáva ručne
      (operations/playbooks/ppc-audit-skill.md, krok 6).
    - Zhoda slov je hrubá (kmeň slova); je to podnet na pohľad, nie verdikt o relevantnosti.
"""

from __future__ import annotations

import html
import re
from html.parser import HTMLParser
from urllib.parse import urlparse

import text_checks  # rovnaký priečinok

USER_AGENT = "Mozilla/5.0 (kontrola landing page)"
TIMEOUT = 15
READ_BYTES = 1_500_000
BOT_BLOCK = (401, 403, 429, 503)
STOPWORDS = {"a", "i", "na", "v", "vo", "pre", "pro", "s", "so", "z", "zo", "do", "od", "k", "ku", "o", "za", "pri",
             "u", "po", "to", "je", "sa", "se", "the", "and", "for", "es", "az", "egy"}
WORD_COVER = 0.5                # slovo „je“ v texte, keď je v ňom aspoň polovica jeho kmeňov
ARTICLE_PATH = re.compile(r"/(blog|clanok|clanky|clanek|magazin|novinky|aktuality|poradna|radce|"
                          r"article|articles|news|hirek|cikk)(/|$)", re.I)
EMBEDDED_FORM = re.compile(r"hsforms|hubspot|typeform|jotform|docs\.google\.com/forms|calendly|tally\.so|"
                           r"formstack|wufoo|getform|formspree|leadhub|ecomail|smartemailing|mailchimp|"
                           r"<iframe[^>]+(form|contact|kontakt)", re.I)
SEARCH_NAMES = {"q", "s", "search", "query", "hladat", "hledat", "string", "keyword"}
SKIP_TYPES = {"hidden", "submit", "button", "reset", "image", "search"}
NUMBER_MIN = 10                 # číslo bez jednotky pod touto hodnotou je bežné aj náhodou, neporovnáva sa


class _Forms(HTMLParser):
    """Formuláre a ich viditeľné polia."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.forms: list[dict] = []
        self.current: dict | None = None

    def handle_starttag(self, tag: str, attrs: list) -> None:
        a = {k: (v or "") for k, v in attrs}
        if tag == "form":
            self.current = {"fields": 0, "names": [], "types": [], "role": a.get("role", "").lower(),
                            "id": (a.get("id", "") + " " + a.get("class", "") + " " + a.get("action", "")).lower()}
            self.forms.append(self.current)
        elif self.current is not None and tag in ("input", "select", "textarea"):
            kind = a.get("type", "text").lower() if tag == "input" else tag
            if kind in SKIP_TYPES and kind != "search":
                return
            self.current["fields"] += 1
            self.current["names"].append(a.get("name", "").lower())
            self.current["types"].append(kind)

    def handle_endtag(self, tag: str) -> None:
        if tag == "form":
            self.current = None


def is_side_form(form: dict) -> bool:
    """Vyhľadávanie alebo prihlásenie na newsletter: nie je to formulár na dopyt ani objednávku."""
    if form["role"] == "search" or "search" in form["types"] or "search" in form["id"]:
        return True
    names = [n for n in form["names"] if n]
    if form["fields"] <= 1 and (not names or names[0] in SEARCH_NAMES or "search" in names[0]):
        return True
    return form["fields"] <= 2 and ("newsletter" in form["id"] or "subscribe" in form["id"]
                                    or "odber" in form["id"])


def visible_text(doc: str) -> str:
    """Text stránky bez skriptov, štýlov a značiek, s meta popisom."""
    meta = " ".join(re.findall(r'<meta[^>]+(?:name|property)=["\'](?:description|og:title|og:description)["\'][^>]*'
                               r'content=["\']([^"\']*)', doc, re.I))
    body = re.sub(r"(?is)<(script|style|noscript|template)[^>]*>.*?</\1>", " ", doc)
    body = re.sub(r"(?s)<[^>]+>", " ", body)
    return " ".join(html.unescape(meta + " " + body).split())


def page_facts(doc: str, url: str) -> dict:
    """Fakty zo statického HTML. {title, h1, text, viewport, tel, form_fields, form_embedded, rating, article}.

    form_fields: počet viditeľných polí najväčšieho formulára (0 = v HTML žiadny); form_embedded: stránka nesie
    značky formulára vkladaného skriptom alebo v iframe (počet polí sa potom nedá zistiť)."""
    m = re.search(r"<title[^>]*>(.*?)</title>", doc, re.I | re.S)
    h1 = [" ".join(html.unescape(re.sub(r"(?s)<[^>]+>", " ", h)).split())
          for h in re.findall(r"<h1[^>]*>(.*?)</h1>", doc, re.I | re.S)]
    parser = _Forms()
    try:
        parser.feed(doc)
    except Exception:                 # rozbité HTML: formuláre ostanú, aké sa stihli načítať
        pass
    main = [f["fields"] for f in parser.forms if f["fields"] and not is_side_form(f)]
    return {
        "title": " ".join(html.unescape(m.group(1)).split()) if m else "",
        "h1": [h for h in h1 if h],
        "text": visible_text(doc),
        "viewport": bool(re.search(r'<meta[^>]+name=["\']viewport["\']', doc, re.I)),
        "tel": bool(re.search(r'href=["\']tel:', doc, re.I)),
        "form_fields": max(main) if main else 0,
        "form_embedded": bool(EMBEDDED_FORM.search(doc)),
        "rating": bool(re.search(r'aggregateRating|itemprop=["\']ratingValue', doc, re.I)),
        "article": bool(ARTICLE_PATH.search(urlparse(url).path or "")),
    }


def stems(text: str) -> set[str]:
    return {text_checks.stem(w) for w in re.findall(r"\w+", text_checks.fold(text))
            if w not in STOPWORDS and len(w) > 2 and not w.isdigit()}


def words_in(words: str, text: str) -> bool | None:
    """Je aspoň polovica kmeňov slov `words` v `text`? None, keď `words` nemá čo porovnať."""
    want = stems(words)
    if not want:
        return None
    have = stems(text)
    hit = sum(1 for w in want if w in have or any(h.startswith(w) or w.startswith(h) for h in have if len(h) >= 4))
    return hit / len(want) >= WORD_COVER


def numbers_missing(headlines: list[str], page_text: str) -> list[str] | None:
    """Čísla z nadpisov reklamy, ktoré v texte stránky nie sú. None, keď nadpisy žiadne porovnateľné číslo nemajú.

    Rok (1900–2100) a číslo bez jednotky pod NUMBER_MIN sa neporovnáva."""
    sources = text_checks.source_values(page_text)
    seen, missing, any_number = set(), [], False
    for line in headlines:
        for n in text_checks.find_numbers(line):
            value = n.value * n.scale
            if (not n.unit and (value < NUMBER_MIN or 1900 <= value <= 2100)) or n.raw in seen:
                continue
            seen.add(n.raw)
            any_number = True
            if not text_checks.number_matches(n, sources):
                missing.append(n.raw.strip())
    return missing if any_number else None


def fetch(session, url: str) -> dict:
    """Jeden GET s presmerovaniami: {status, final, html, error}. html je None pri chybe alebo ochrane proti robotom."""
    try:
        r = session.get(url, timeout=TIMEOUT, allow_redirects=True, stream=True,
                        headers={"User-Agent": USER_AGENT, "Accept-Language": "sk,cs;q=0.8,hu;q=0.6,en;q=0.4"})
        raw = b""
        for chunk in r.iter_content(65536):
            raw += chunk
            if len(raw) >= READ_BYTES:
                break
        r.close()
        doc = raw.decode(r.encoding or "utf-8", errors="replace")
        return {"status": r.status_code, "final": r.url, "error": None,
                "html": doc if r.status_code < 400 else None}
    except Exception as exc:          # sieť, certifikát, časový limit
        return {"status": None, "final": url, "html": None, "error": type(exc).__name__}


def status_text(res: dict, url: str) -> str:
    """Stavový kód ako poznámka (rovnaký tvar, aký časť 5 quality_score.py vypisovala doteraz)."""
    if res["error"]:
        return f"nedostupné ({res['error']})"
    strip = lambda u: u.split("?")[0].rstrip("/")   # noqa: E731
    if res["status"] >= 400:
        return f"{res['status']}" + (" (ochrana proti robotom? rozhoduje Google)" if res["status"] in BOT_BLOCK else "")
    return f"{res['status']}" + (f" → {res['final']}" if strip(res["final"]) != strip(url) else "")


def yes_no(value: bool | None) -> str:
    return "neoverené" if value is None else "áno" if value else "nie"


def form_text(facts: dict) -> str:
    if facts["form_fields"]:
        return f"{facts['form_fields']} polí"
    if facts["form_embedded"]:
        return "neoverené (vkladaný skriptom)"
    return "v HTML nie je"


def review(facts: dict | None, keyword: str, headlines: list[str], lead_gen: bool) -> dict:
    """Riadok kontroly jednej stránky. Bez HTML (chyba, ochrana proti robotom) je všetko „neoverené“.

    {"in_title", "in_h1", "numbers", "form", "tel", "viewport", "rating", "notes"}: prvé dve a tel, viewport,
    rating sú áno / nie / neoverené; numbers je text; notes zoznam nálezov na pohľad."""
    if facts is None:
        return {"in_title": "neoverené", "in_h1": "neoverené", "numbers": "neoverené", "form": "neoverené",
                "tel": "neoverené", "viewport": "neoverené", "rating": "neoverené", "notes": []}
    in_title = words_in(keyword, facts["title"]) if keyword else None
    in_h1 = (words_in(keyword, " ".join(facts["h1"])) if facts["h1"] else False) if keyword else None
    missing = numbers_missing(headlines, facts["text"])
    notes = []
    if keyword and in_title is False and in_h1 is False:
        notes.append(f"slovo „{keyword}“ nie je v title ani v H1")
    if not facts["h1"]:
        notes.append("stránka nemá H1 v HTML")
    if missing:
        notes.append("čísla z nadpisov reklamy, ktoré na stránke nie sú: " + ", ".join(missing))
    if facts["article"]:
        notes.append("cieľom je článok alebo blog")
    if lead_gen and not facts["form_fields"] and not facts["tel"]:
        notes.append("bez formulára aj telefónu v HTML" + (" (formulár možno vkladá skript, over v prehliadači)"
                                                           if facts["form_embedded"] else ", over v prehliadači"))
    if not facts["viewport"]:
        notes.append("chýba meta viewport (mobil)")
    return {"in_title": yes_no(in_title), "in_h1": yes_no(in_h1),
            "numbers": "neoverené" if missing is None else "áno" if not missing else "nie",
            "form": form_text(facts), "tel": yes_no(facts["tel"]), "viewport": yes_no(facts["viewport"]),
            "rating": "je" if facts["rating"] else "nie je", "notes": notes}
