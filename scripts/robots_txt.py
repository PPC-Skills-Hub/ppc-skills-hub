#!/usr/bin/env python3
"""
robots.txt podľa pravidiel Googlu – smie Googlebot, Storebot-Google a AdsBot-Google na cieľovú stránku?

ÚČEL
    Blokovanie AI robotov v robots.txt (`User-agent: *` + `Disallow: /`) zablokuje aj Googlebot a Storebot-Google,
    ak nemajú vlastnú sekciu. Produkty potom vypadnú zo Shoppingu bez chyby v účte (kliky na 13 % na štyri
    dni). Modul používa denná kontrola (ROBOTS_BLOCK)
    a /feed-audit (vzorka stránok zamietnutých produktov).

PRAVIDLÁ (RFC 9309 a dokumentácia Googlu)
    - Robot berie skupinu so svojím názvom (bez ohľadu na veľkosť písmen), viac skupín s tým istým názvom sa spojí.
      Bez vlastnej skupiny berie `*`. Výnimka: AdsBot-Google `*` ignoruje, riadi sa len skupinou s vlastným názvom.
    - Rozhoduje najdlhšie zhodné pravidlo, pri rovnakej dĺžke vyhráva Allow. Python `urllib.robotparser` berie prvé
      pravidlo v poradí súboru, preto ho nepoužívame („Disallow: /“ + „Allow: /produkty/“ by vyhodnotil zle).
    - `*` v pravidle = ľubovoľné znaky, `$` na konci = koniec URL. Prázdny Disallow nič nezakazuje.
    - robots.txt s 4xx (okrem 429) = bez obmedzenia. 5xx, 429 alebo nedostupný = Google prehľadávanie dočasne
      zastaví, vraciame stav „unreachable“.
    - Neriešime percentové kódovanie ciest a obmedzenie veľkosti súboru (500 KiB).

Len číta (jedna požiadavka na robots.txt hostiteľa).
"""
from __future__ import annotations

import re
from urllib.parse import urlsplit

GOOGLE_AGENTS = ("Googlebot", "Storebot-Google", "AdsBot-Google")
IGNORES_STAR = {"adsbot-google", "adsbot-google-mobile"}   # AdsBot sa riadi len skupinou s vlastným názvom
ROBOTS_TIMEOUT = 15
USER_AGENT = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/130.0 Safari/537.36")


def parse(text: str) -> list[dict]:
    """Skupiny robots.txt: [{"agents": {názvy malými}, "rules": [(allow, cesta)]}].

    Za sebou idúce riadky User-agent tvoria jednu skupinu; pravidlo pred prvým User-agent sa ignoruje.
    """
    groups: list[dict] = []
    current = None
    last_was_agent = False
    for raw in (text or "").lstrip("﻿").splitlines():
        line = raw.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        key, value = (part.strip() for part in line.split(":", 1))
        key = key.lower()
        if key == "user-agent":
            if current is None or not last_was_agent:
                current = {"agents": set(), "rules": []}
                groups.append(current)
            current["agents"].add(value.lower())
            last_was_agent = True
        elif key in ("allow", "disallow"):
            last_was_agent = False
            if current is None:
                continue
            if key == "disallow" and not value:
                continue            # prázdny Disallow = nič nezakazuje
            current["rules"].append((key == "allow", value))
        elif key != "sitemap":      # Sitemap do skupiny nepatrí; iná direktíva (Crawl-delay…) skupinu uzavrie
            last_was_agent = False
    return groups


def rules_for(groups: list[dict], agent: str) -> tuple[list[tuple[bool, str]], str]:
    """Pravidlá, ktoré platia pre robota, a odkiaľ sú: názov skupiny, „*“ alebo „žiadna“."""
    token = agent.lower()
    own = [g for g in groups if token in g["agents"]]
    if own:
        return [r for g in own for r in g["rules"]], agent
    if token in IGNORES_STAR:
        return [], "žiadna"
    star = [g for g in groups if "*" in g["agents"]]
    if star:
        return [r for g in star for r in g["rules"]], "*"
    return [], "žiadna"


def _pattern_regex(pattern: str) -> re.Pattern:
    anchored = pattern.endswith("$")
    body = pattern[:-1] if anchored else pattern
    regex = "".join(".*" if ch == "*" else re.escape(ch) for ch in body)
    return re.compile(regex + ("$" if anchored else ""))


def decide(rules: list[tuple[bool, str]], path: str) -> tuple[bool, str | None]:
    """(smie, rozhodujúce pravidlo) pre cestu s query. Najdlhšie zhodné pravidlo, pri zhode dĺžky Allow."""
    best = None     # (dĺžka, allow, pravidlo)
    for allow, pattern in rules:
        if not pattern.startswith("/") and not pattern.startswith("*"):
            pattern = "/" + pattern
        if _pattern_regex(pattern).match(path):
            cand = (len(pattern), allow, pattern)
            if best is None or cand[0] > best[0] or (cand[0] == best[0] and allow and not best[1]):
                best = cand
    if best is None:
        return True, None
    return best[1], f"{'Allow' if best[1] else 'Disallow'}: {best[2]}"


def url_path(url: str) -> str:
    parts = urlsplit(url)
    return (parts.path or "/") + (f"?{parts.query}" if parts.query else "")


def check(text: str, url: str, agents=GOOGLE_AGENTS) -> dict[str, dict]:
    """{robot: {"allowed", "rule", "group"}} pre jednu URL."""
    groups = parse(text)
    path = url_path(url)
    out = {}
    for agent in agents:
        rules, source = rules_for(groups, agent)
        allowed, rule = decide(rules, path)
        out[agent] = {"allowed": allowed, "rule": rule, "group": source}
    return out


def fetch(host_url: str, session=None) -> tuple[str, str | None, str]:
    """Stiahne robots.txt hostiteľa. Vracia (stav, text, popis): stav ok | none (4xx = bez obmedzenia) | unreachable."""
    import requests
    parts = urlsplit(host_url)
    robots_url = f"{parts.scheme or 'https'}://{parts.netloc}/robots.txt"
    http = session or requests
    try:
        r = http.get(robots_url, timeout=ROBOTS_TIMEOUT, headers={"User-Agent": USER_AGENT})
    except Exception as exc:  # sieť, DNS, TLS
        return "unreachable", None, f"{robots_url}: {type(exc).__name__}"
    if r.status_code == 429 or r.status_code >= 500:
        return "unreachable", None, f"{robots_url}: HTTP {r.status_code}"
    if 400 <= r.status_code < 500:
        return "none", "", f"{robots_url}: HTTP {r.status_code} (bez obmedzenia)"
    return "ok", r.text, robots_url
