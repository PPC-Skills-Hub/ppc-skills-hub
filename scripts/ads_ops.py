#!/usr/bin/env python3
"""
Hotové operácie zápisu do Google Ads (nad scripts/ads_write.py)
===============================================================

ÚČEL
    Zmeny, ktoré sa v účtoch opakujú, sa dovtedy písali zakaždým ako nový jednorazový skript. Tu sú ako hotové
    operácie s parametrami: každá prečíta dnešný stav, preskočí, čo v účte už je, ukáže plán a pošle ho cez
    `ads_write.WriteRun` so všetkými jeho poistkami (náhľad cez validate_only je predvolený, zapisuje sa až
    s --apply, pravidlá z briefu, overenie spätným čítaním, log v operations/api-zapisy/, dátumový štítok).

    Operácie:
      umiestnenia    vylúčenie webov, aplikácií, kanálov a videí YouTube: pre celý účet, na kampaniach, alebo
                     v zdieľanom zozname vylúčení (zoznam založí, ak nie je, a pripojí ku kampaniam)
      publika        segmenty v POZOROVANÍ na kampani alebo skupine: zoznamy (--user-list) a segmenty Googlu,
                     teda záujmy a nákupné úmysly (--user-interest). Na úrovni v režime Cielenie zastaví.
      rezim-publik   Pozorovanie alebo Cielenie na kampani či skupine (ostatné rozmery nastavenia nemení)
      popisky        popisky (callouts) pre účet, kampaň alebo skupinu, voliteľne s dátumom od–do
      podstranky     odkazy na podstránky (sitelinks) pre účet, kampaň alebo skupinu, voliteľne s dátumom od–do
      uryvky         štruktúrovaný úryvok (hlavička + hodnoty) pre účet, kampaň alebo skupinu
      rozvrh         rozvrh reklám kampane (dni a hodiny); --replace nahradí existujúci, --clear ho zruší
      dg-kanaly      kanály skupín Demand Gen (YouTube In-feed, In-stream, Shorts, Discover, Gmail, Display)
      page-feed      zoznam stránok so štítkami (page feed): založí ho alebo doplní, pripojí ku kampani a na skupine
                     vie povoliť len stránky s daným štítkom (pre AI Max a dobiehajúce DSA)
      ai-max         AI Max vyhľadávacej kampane po častiach: rozširovanie dopytov (--on / --off), prispôsobenie
                     textu (--texts), rozšírenie URL (--url-expansion) a vyňatie skupiny (--group-off / --group-on)

      strom          strom produktov skupiny Shoppingu alebo skupiny podkladov PMax: bez zmeny ho vypíše s ID uzlov
                     a počtom produktov; so zmenou zahrnie alebo vylúči hodnoty (ID produktu, brand, typ produktu,
                     vlastný štítok), rozdelí jednotku, otočí ju alebo zmení ponuku. Pred odoslaním povie, ktoré
                     produkty pribudnú a vypadnú a v ktorých iných zapnutých kampaniach nové produkty už bežia.
      skupina        nová skupina vo vyhľadávacej kampani so slovami, voliteľne aj s RSA zo schváleného súboru textov.
                     Vzniká pozastavená (zapnutie cez frontu čakajúcich zmien, ktorá otvorí stránky a prečíta texty),
                     s --enabled rovno zapnutá.
      rsa            responzívna reklama zo súboru textov (`clients/<klient>/ads/*.md` alebo CSV pre rsa_lint): nová
                     reklama v skupine, alebo úprava nadpisov, popisov a ciest existujúcej reklamy na mieste. Pred
                     odoslaním pustí kontrolu `rsa_lint.py` oproti briefu a cieľovej stránke; FAIL zastaví.

    Bežná operatíva (rozpočet, cieľ, stav, vylučujúce slová) ostáva vo fronte `pending_changes.py`. Čo tu nie je
    (nová kampaň, konverzné akcie), sa píše ako doteraz samostatným skriptom nad
    ads_write.py. Schválenie platí rovnako: najprv náhľad a návrh, --apply až po súhlase s konkrétnou zmenou.

POUŽITIE
    python3 scripts/ads_ops.py umiestnenia --client <klient> --account --url spam.com --url hry.top --why "…"
    python3 scripts/ads_ops.py umiestnenia --client <klient> --list "Vylúčenia umiestnení" --file zoznam.txt \\
        --campaign-id 111 --campaign-id 222
    python3 scripts/ads_ops.py publika --client <klient> --campaign-id 111 --user-list 9001 --user-interest 80204 \\
        [--set-observation]
    python3 scripts/ads_ops.py rezim-publik --client <klient> --ad-group-id 333 --mode pozorovanie
    python3 scripts/ads_ops.py popisky --client <klient> --campaign-id 111 --text "Doprava zdarma" \\
        --start 2026-12-27 --end 2027-01-06
    python3 scripts/ads_ops.py podstranky --client <klient> --account --link "Výpredaj|https://e.sk/vypredaj|Až −40 %|Do 6. 1."
    python3 scripts/ads_ops.py uryvky --client <klient> --campaign-id 111 --header Typy --value Kosačky --value Píly --value Krovinorezy
    python3 scripts/ads_ops.py rozvrh --client <klient> --campaign-id 111 --days po-pi --from 7:00 --to 20:00 [--replace]
    python3 scripts/ads_ops.py dg-kanaly --client <klient> --campaign-id 444 --off shorts --off display
    python3 scripts/ads_ops.py page-feed --client <klient> --name "Kategórie" --file stranky.txt --campaign-id 111
        # riadok súboru alebo --page: „https://e.sk/kosacky|kosacky,zahrada“ (adresa|štítky)
    python3 scripts/ads_ops.py page-feed --client <klient> --name "Kategórie" --ad-group-id 333 --label kosacky
    python3 scripts/ads_ops.py ai-max --client <klient> --campaign-id 111 --on          # len rozširovanie dopytov
    python3 scripts/ads_ops.py ai-max --client <klient> --campaign-id 111 --texts on    # ďalší krok, až keď prvý obstojí
    python3 scripts/ads_ops.py ai-max --client <klient> --campaign-id 111 --group-off 333
    python3 scripts/ads_ops.py ai-max --client <klient> --campaign-id 111 --off
    python3 scripts/ads_ops.py strom --client <klient> --ad-group-id 333                 # výpis stromu, nič nemení
    python3 scripts/ads_ops.py strom --client <klient> --asset-group-id 555              # to isté pre PMax
    python3 scripts/ads_ops.py strom --client <klient> --ad-group-id 333 --node 2424881814360 --by id \
        --exclude=-228_par/feo/9016 --exclude-file vylucit.txt                           # jednotky pod rozdelenie
        # hodnotu, ktorá sa začína pomlčkou, píš s rovná sa (--exclude=-228…) alebo ju daj do súboru
    python3 scripts/ads_ops.py strom --client <klient> --asset-group-id 555 --node 1000933350 --by typ \
        --include "príslušenstvo k reflektorom"
    python3 scripts/ads_ops.py strom --client <klient> --ad-group-id 333 --node 777 --by brand --exclude lumex \
        --replace                                                                        # rozdelenie jednotky 777
    python3 scripts/ads_ops.py strom --client <klient> --ad-group-id 333 --node 777 --flip --replace
    python3 scripts/ads_ops.py strom --client <klient> --ad-group-id 333 --node 777 --bid 0.35
    python3 scripts/ads_ops.py skupina --client <klient> --campaign-id 111 --name "Solárne panely" \
        --keyword "solárne panely" --keyword "[solárny panel]" --keyword "klimatizácia|broad" --keyword-file slova.txt \
        [--bid 0.60] [--rsa-file clients/<klient>/ads/2026-12-rsa.md --ad "Solárne" --final-url https://e.sk/solarne]
    python3 scripts/ads_ops.py rsa --client <klient> --file clients/<klient>/ads/2026-12-rsa.md --ad 2 \
        --ad-group-id 333 --final-url https://e.sk/solarne [--enabled]                       # nová reklama
    python3 scripts/ads_ops.py rsa --client <klient> --file clients/<klient>/ads/2026-12-rsa.md --ad "Brand" \
        --ad-id 444                                                                          # úprava na mieste

    Spoločné: --client (klient z operations/daily-check-config.json), pri účte mimo konfigurácie navyše
    --customer-id a --login-customer-id; --why dôvod do logu; --apply zapíše; --no-label bez dátumového štítku.
    --file: jedna položka na riadok, prázdne riadky a riadky s # sa preskočia.

OBMEDZENIA
    - Operácia nepozná výkon. Či vylúčenie alebo rozvrh dáva zmysel, hovoria playbooky (display-video-review,
      audience-review, ppc-audit 8.13); tu sa stráži len to, čo sa dá overiť v účte.
    - umiestnenia: adresa sa berie tak, ako je zadaná (bez https:// a lomky na konci); kanál YouTube podľa ID
      kanála (UC…), video podľa ID videa, aplikácia v tvare 1-<id> (iOS) alebo 2-<balík> (Android).
    - publika: podrobné demografické údaje a vlastné segmenty vyhľadávacia kampaň cez API neprijme, pridávajú sa
      ručne (references/google-ads-api-updates.md). Zoznam aj segment sa zadáva číselným ID.
    - popisky, podstranky, uryvky: texty nad limit Googlu a výkričník v popisku zastavia beh pred odoslaním. Text,
      ktorý na tej istej úrovni už je, sa preskočí; rovnaký text na inej úrovni nie.
    - uryvky: hlavička musí byť jedna z pevných hlavičiek Googlu v jazyku účtu (Typy, Značky, Služby…); inú
      Google v náhľade odmietne.
    - rozvrh: hodiny sú v časovom pásme účtu, minúty len 00, 15, 30, 45. --replace a --clear odstraňujú kritériá
      rozvrhu (jediné odstránenie v tomto skripte), preto ich zadaj len po schválení.
    - dg-kanaly: posiela sa vždy všetkých šesť kanálov skupiny. Skupina, ktorá kanály nemá vybrané (beží na
      všetkých), sa číta ako všetko zapnuté. Aspoň jeden kanál musí ostať zapnutý.

    - strom: jedna operácia mení jeden uzol jedným smerom (--node, predvolene koreň). Pod rozdelenie pridá jednotky
      v jeho rozmere; jednotku rozdelí podľa --by a zvyšok („ostatné“) nechá, ako bola. Rozdelenie jednotky, otočenie
      (--flip) a zmena zahrnutia existujúcej hodnoty odstraňujú pôvodný uzol, preto idú len s --replace po schválení.
      Presun vetvy a odstránenie rozdelenia aj s deťmi operácia nerobí. Rozmery: id, brand, typ (úroveň si odvodí
      z vetvy, inak --level), label0 až label4; kategóriu Google, stav a kanál strom číta, nové uzly podľa nich
      nevytvára. Počty a zoznamy produktov sú z katalógu účtu (`shopping_product`) bez ohľadu na to, či je produkt
      schválený a skladom; hodnota, ktorá nesedí na žiadny produkt, je upozornenie, nie zastavenie. Filter produktov
      na úrovni kampane (inventory filter) model nepozná. Prekrytie hovorí len to, že produkt zahŕňa aj iná zapnutá
      skupina toho istého Merchant Center a feed labelu, nie ktorá kampaň v aukcii vyhrá. Pri ručnom CPC musí mať nová zahrnutá
      jednotka ponuku (--bid, v mene účtu), ak ju nemá po kom zdediť. Demand Gen s feedom má strom na skupine ako
      Shopping; operácia ho prijme, na živom účte je preň neoverená.
    - skupina: len vyhľadávacia kampaň (skupina Shoppingu potrebuje strom produktov, PMax má skupiny podkladov).
      Slovo sa zadáva ako „text“ (zhoda z --match, predvolene frázová), „[text]“ presná, „"text"“ frázová alebo
      „text|exact / phrase / broad“. Skupina s rovnakým názvom v kampani zastaví; to isté slovo v inej zapnutej
      skupine kampane je upozornenie. Ponuka skupiny (--bid) má zmysel pri ručnom CPC a stratégii so stropom.
      Bez reklamy skupina nič nezobrazí: pridaj --rsa-file, alebo potom operáciu rsa.
    - rsa: súbor musí po výbere (--ad poradie alebo časť názvu) dať práve jednu RSA; PMax a Demand Gen bloky sa
      neberú. Kontrola textov berie ako podklady brief klienta, text cieľovej stránky a súbory z --facts; číslo
      alebo tvrdenie mimo nich je FAIL a operácia sa zastaví (oprav text alebo doplň podklad). Stránka, ktorá sa
      nedá otvoriť, je upozornenie. Piny sa berú zo súboru; pri úprave na mieste sa nadpisy a popisy nahradia celé,
      takže piny, ktoré v súbore nie sú, zaniknú (náhľad to povie). Cesty a cieľová adresa sa pri úprave menia
      len vtedy, keď ich súbor alebo --final-url uvádza. Nová reklama vzniká pozastavená a zapína sa po kontrole
      (fronta čakajúcich zmien, `add stav --level ad`); starú pozastav až potom, nie v tom istom kroku (skill
      google-ads-rsa-copywriting, „Nasadenie do účtu“). --enabled ju založí rovno zapnutú, ak skupina nemá už
      3 zapnuté RSA. Pri úprave na mieste upozorní na výmenu viac ako 4 nadpisov naraz (ten istý skill: po väčšej
      výmene sa nedá povedať, čo zmena spravila). Úprava na mieste zachová históriu reklamy, Google ju však
      posúdi znova. Či texty zodpovedajú zadaniu z /rsa-review, operácia nevie: to je vec schválenia súboru.
    - page-feed: nová DSA kampaň sa tu nezakladá. Google tvorbu DSA v januári 2027 končí a zvyšné vo februári
      2027 prevedie sám (skill google-ads-search-campaigns, sekcia 3). Zoznam stránok ostáva užitočný pre AI Max.
      Adresa, ktorá v zozname už je, sa preskočí aj s inými štítkami (štítky existujúcej stránky sa nemenia).
      Povolenie stránok podľa štítku (--ad-group-id, --label) Google na bežnej skupine prijme len v kampani
      s AI Max a zapnutým rozšírením URL; operácia to overí vopred. Dynamická skupina (DSA) ho prijme vždy.
    - ai-max: nástroj AI Max je VO VÝVOJI (operations/playbooks/ai-max-skill.md). Operácia stráži poradie a väzby
      funkcií (texty len so zapnutým AI Max, rozšírenie URL len s textami, vypnutie odhlási oboje v tej istej
      požiadavke), nie to, či AI Max kampani pomôže: pripravenosť ukáže `ai_max_review.py`. Zapnutie nastaví texty
      a rozšírenie URL výslovne na vypnuté, kým ich nezadáš. Vylúčenie brandu (brand list), vylúčenia URL a pravidlá
      textov operácia nenastavuje; brand list pripoj hneď po zapnutí. Prevod DSA skupín na AI Max nerobí.
"""
from __future__ import annotations

import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "operations" / "daily-check-config.json"
CALLOUT_MAX, SITELINK_TEXT_MAX, SITELINK_DESC_MAX, SNIPPET_VALUE_MAX = 25, 25, 35, 25
SNIPPET_MIN_VALUES, SNIPPET_MAX_VALUES = 3, 10
DAYS = ["MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY"]
DAY_ALIASES = {"po": 0, "pon": 0, "mon": 0, "ut": 1, "uto": 1, "tue": 1, "st": 2, "str": 2, "wed": 2, "stv": 3, "thu": 3,
               "pi": 4, "pia": 4, "fri": 4, "so": 5, "sob": 5, "sat": 5, "ne": 6, "ned": 6, "sun": 6}
DAY_SK = ["po", "ut", "st", "št", "pi", "so", "ne"]
MINUTES = {0: "ZERO", 15: "FIFTEEN", 30: "THIRTY", 45: "FORTY_FIVE"}
DG_CHANNELS = {"in-feed": "youtube_in_feed", "in-stream": "youtube_in_stream", "shorts": "youtube_shorts",
               "discover": "discover", "gmail": "gmail", "display": "display"}
DG_BASE = "demand_gen_ad_group_settings.channel_controls.selected_channels."
PLACEMENT_FIELDS = ("placement.url", "mobile_application.app_id", "youtube_channel.channel_id", "youtube_video.video_id")
PLACEMENT_SK = {"placement.url": "web", "mobile_application.app_id": "aplikácia",
                "youtube_channel.channel_id": "kanál YouTube", "youtube_video.video_id": "video YouTube"}


MATCHES = {"exact": "EXACT", "presna": "EXACT", "phrase": "PHRASE", "frazova": "PHRASE", "broad": "BROAD",
           "volna": "BROAD"}
KEYWORD_MAX, KEYWORD_WORDS = 80, 10
RSA_PER_GROUP = 3            # najviac zapnutých RSA v skupine (limit Googlu)
RSA_SWAP_MAX = 4             # skill google-ads-rsa-copywriting: pri úprave bežiacej reklamy najviac 3 až 4 nadpisy naraz
TEXTS, URL_EXPANSION = "TEXT_ASSET_AUTOMATION", "FINAL_URL_EXPANSION_TEXT_ASSET_AUTOMATION"
CONVERSION_BIDDING = {"MAXIMIZE_CONVERSIONS", "MAXIMIZE_CONVERSION_VALUE", "TARGET_CPA", "TARGET_ROAS"}
PAGE_LABEL_MAX = 80


class Stop(Exception):
    """Dôvod, prečo operáciu nespustiť; vypíše sa a nič sa neodošle."""


RUNS: list = []      # behy zápisu tohto spustenia: podľa nich main() vie, či chyba prišla pred zápisom alebo po ňom


# ---------- čisté pomocníky (bez API, testované v tests/test_ads_ops.py) ----------

def fold(text: str) -> str:
    return text.lower().translate(str.maketrans("áäčďéíĺľňóôŕšťúýžěřů", "aacdeillnoorstuyzeru"))


def read_items(values: list[str] | None, path: str | None) -> list[str]:
    """Položky z prepínačov a zo súboru (jedna na riadok, # je komentár), bez prázdnych a bez opakovaní."""
    items = list(values or [])
    if path:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            line = line.split("#", 1)[0].strip()
            if line:
                items.append(line)
    seen, out = set(), []
    for item in (i.strip() for i in items):
        if item and item.lower() not in seen:
            seen.add(item.lower())
            out.append(item)
    return out


def placement_of(item: str) -> tuple[str, str]:
    """Položka zoznamu vylúčení → (pole kritéria, hodnota). Rozpozná aplikáciu, kanál a video YouTube, inak web."""
    text = item.strip()
    app = re.match(r"^(?:mobileapp::)?([12]-[\w.]+)$", text)
    if app:
        return "mobile_application.app_id", app.group(1)
    channel = re.search(r"youtube\.com/channel/(UC[\w-]{10,})", text) or re.match(r"^(UC[\w-]{20,})$", text)
    if channel:
        return "youtube_channel.channel_id", channel.group(1)
    video = re.search(r"(?:youtube\.com/watch\?v=|youtu\.be/)([\w-]{6,})", text)
    if video:
        return "youtube_video.video_id", video.group(1)
    url = re.sub(r"^https?://", "", text, flags=re.I).rstrip("/")
    if not re.match(r"^[\w.-]+\.[a-z]{2,}(/\S*)?$", url, re.I):
        raise Stop(f"„{item}“ nie je web, aplikácia (1-… / 2-…), kanál (UC…) ani video YouTube.")
    return "placement.url", url.lower() if "/" not in url else url


def typed_placement(kind: str, item: str) -> tuple[str, str]:
    """Položka z prepínača daného druhu: holé ID videa alebo kanála sa berie podľa prepínača, adresa sa rozpozná."""
    text = item.strip()
    if kind == "youtube_video" and re.fullmatch(r"[\w-]{6,}", text):
        return "youtube_video.video_id", text
    if kind == "youtube_channel" and re.fullmatch(r"[\w-]{10,}", text):
        return "youtube_channel.channel_id", text
    field, value = placement_of(text)
    expected = {"app": "mobile_application.app_id", "youtube_channel": "youtube_channel.channel_id",
                "youtube_video": "youtube_video.video_id"}.get(kind)
    if expected and field != expected:
        raise Stop(f"„{item}“ nevyzerá ako {PLACEMENT_SK[expected]}.")
    return field, value


def split_new(wanted: list[tuple[str, str]], existing: set[tuple[str, str]]) -> tuple[list, list]:
    """(nové, už existujúce); porovnáva sa bez ohľadu na veľkosť písmen."""
    have = {(f, v.lower()) for f, v in existing}
    new = [w for w in wanted if (w[0], w[1].lower()) not in have]
    return new, [w for w in wanted if w not in new]


def check_texts(texts: list[str], limit: int, what: str, no_exclamation: bool = False) -> None:
    bad = [f"„{t}“ ({len(t)} znakov)" for t in texts if not t or len(t) > limit]
    if bad:
        raise Stop(f"{what} nad {limit} znakov alebo prázdny: {', '.join(bad)}")
    if no_exclamation and any("!" in t for t in texts):
        raise Stop(f"{what} s výkričníkom Google zamieta: {', '.join(t for t in texts if '!' in t)}")


def check_dates(start: str | None, end: str | None, today: date | None = None) -> None:
    try:
        s, e = (date.fromisoformat(start) if start else None), (date.fromisoformat(end) if end else None)
    except ValueError:
        raise Stop("Dátum zadaj ako RRRR-MM-DD.") from None
    if s and e and e < s:
        raise Stop(f"Koniec {end} je pred začiatkom {start}.")
    if e and e < (today or date.today()):
        raise Stop(f"Koniec {end} je v minulosti: asset by sa nikdy nezobrazil.")


def parse_sitelink(spec: str) -> dict:
    """„Text|URL|Popis 1|Popis 2“ → polia odkazu. Popisy sú voliteľné, ale len oba naraz."""
    parts = [p.strip() for p in spec.split("|")]
    if len(parts) not in (2, 4) or not parts[0] or not re.match(r"^https?://\S+$", parts[1]):
        raise Stop(f"Odkaz „{spec}“ zadaj ako „Text|https://adresa“ alebo „Text|https://adresa|Popis 1|Popis 2“.")
    check_texts([parts[0]], SITELINK_TEXT_MAX, "Text odkazu")
    out = {"text": parts[0], "url": parts[1]}
    if len(parts) == 4:
        check_texts(parts[2:], SITELINK_DESC_MAX, "Popis odkazu")
        out.update(d1=parts[2], d2=parts[3])
    return out


def parse_days(spec: str) -> list[str]:
    """„po-pi“, „po,st,pi“, „so-ne“ alebo „all“ → názvy dní pre API v poradí týždňa."""
    if fold(spec.strip()) in ("all", "vsetky", "denne"):
        return list(DAYS)
    picked = set()
    for part in fold(spec).replace(" ", "").split(","):
        ends = part.split("-")
        if len(ends) > 2 or any(e not in DAY_ALIASES for e in ends):
            raise Stop(f"Dni „{spec}“ zadaj ako po-pi, so-ne, po,st,pi alebo all.")
        a, b = DAY_ALIASES[ends[0]], DAY_ALIASES[ends[-1]]
        if b < a:
            raise Stop(f"Rozsah dní „{part}“ ide pospiatky.")
        picked.update(range(a, b + 1))
    return [DAYS[i] for i in sorted(picked)]


def parse_time(spec: str) -> tuple[int, str]:
    """„7:00“ → (7, "ZERO"); „24:00“ je koniec dňa."""
    m = re.match(r"^(\d{1,2})(?::(\d{2}))?$", spec.strip())
    hour, minute = (int(m.group(1)), int(m.group(2) or 0)) if m else (-1, -1)
    if not m or hour > 24 or minute not in MINUTES or (hour == 24 and minute):
        raise Stop(f"Čas „{spec}“ zadaj ako H:MM s minútami 00, 15, 30 alebo 45 (najviac 24:00).")
    return hour, MINUTES[minute]


def schedule_fields(campaign: str, days: list[str], start: tuple[int, str], end: tuple[int, str]) -> list[dict]:
    if (end[0], list(MINUTES.values()).index(end[1])) <= (start[0], list(MINUTES.values()).index(start[1])):
        raise Stop("Koniec rozvrhu musí byť po začiatku.")
    return [{"campaign": campaign, "ad_schedule.day_of_week": d, "ad_schedule.start_hour": start[0],
             "ad_schedule.start_minute": start[1], "ad_schedule.end_hour": end[0], "ad_schedule.end_minute": end[1]}
            for d in days]


def dg_channels(current: dict[str, bool], on: list[str], off: list[str]) -> dict[str, bool]:
    """Nové nastavenie šiestich kanálov. Skupina bez vybraných kanálov (všetko False) beží na všetkých."""
    unknown = [c for c in on + off if c not in DG_CHANNELS]
    if unknown:
        raise Stop(f"Neznámy kanál {unknown}; možnosti: {', '.join(DG_CHANNELS)}.")
    if set(on) & set(off):
        raise Stop(f"Kanál je naraz v --on aj --off: {sorted(set(on) & set(off))}.")
    base = dict(current) if any(current.values()) else {f: True for f in DG_CHANNELS.values()}
    new = {f: base.get(f, True) for f in DG_CHANNELS.values()}
    new.update({DG_CHANNELS[c]: True for c in on})
    new.update({DG_CHANNELS[c]: False for c in off})
    if not any(new.values()):
        raise Stop("Aspoň jeden kanál musí ostať zapnutý.")
    return new


def parse_page(spec: str) -> tuple[str, list[str]]:
    """„https://e.sk/kosacky|kosacky,zahrada“ → (adresa, štítky). Štítky sú voliteľné."""
    url, _, labels = spec.partition("|")
    url = url.strip()
    if not re.match(r"^https?://[\w.-]+\.[a-z]{2,}(/\S*)?$", url, re.I):
        raise Stop(f"Stránku „{spec}“ zadaj celou adresou s https://, štítky za zvislou čiarou (adresa|štítok,štítok).")
    out = list(dict.fromkeys(x.strip() for x in labels.split(",") if x.strip()))
    bad = [x for x in out if len(x) > PAGE_LABEL_MAX or ";" in x]
    if bad:
        raise Stop(f"Štítok nad {PAGE_LABEL_MAX} znakov alebo s bodkočiarkou: {bad}")
    return url, out


def automation_plan(current: list[tuple[str, str]], enabled_now: bool, enable: bool | None,
                    texts: bool | None, url: bool | None) -> tuple[bool, list[tuple[str, str]]]:
    """Nový stav AI Max a celé `asset_automation_settings` kampane (posiela sa vždy celé).

    current: [(typ, OPTED_IN | OPTED_OUT)] dnes; enable / texts / url: True, False alebo None (bez zmeny).
    Pravidlá (playbook ai-max, krok 2): zapnutie dá len rozširovanie dopytov, texty a rozšírenie URL ostanú
    výslovne vypnuté, kým ich niekto nezadá; texty len so zapnutým AI Max; rozšírenie URL len s textami; vypnutie
    odhlási texty aj URL v tej istej požiadavke. Ostatné typy automatiky sa nemenia."""
    after = enabled_now if enable is None else enable
    state = {t: st == "OPTED_IN" for t, st in current}
    if not after:
        if texts or url:
            raise Stop("Texty a rozšírenie URL sa dajú zapnúť len pri zapnutom AI Max (pridaj --on).")
        want_texts, want_url = False, False
    else:
        turning_on = after and not enabled_now
        want_texts = texts if texts is not None else (False if turning_on else state.get(TEXTS, False))
        want_url = url if url is not None else (False if turning_on else state.get(URL_EXPANSION, False))
        if texts is False and url is None:
            want_url = False                               # bez textov rozšírenie URL nejde
        if want_url and not want_texts:
            raise Stop("Rozšírenie URL vyžaduje prispôsobenie textu (--texts on). Zapínaj jednu funkciu naraz.")
    state.update({TEXTS: want_texts, URL_EXPANSION: want_url})
    order = [t for t, _ in current] + [t for t in (TEXTS, URL_EXPANSION) if t not in dict(current)]
    return after, [(t, "OPTED_IN" if state[t] else "OPTED_OUT") for t in order]


def restrictions_with_audience(current: list[tuple[str, bool]], observation: bool) -> list[tuple[str, bool]]:
    """Nastavenie cielenia so zmeneným rozmerom AUDIENCE; ostatné rozmery ostávajú, ako sú."""
    return [(d, b) for d, b in current if d != "AUDIENCE"] + [("AUDIENCE", observation)]


def parse_keyword(spec: str, default: str = "phrase") -> tuple[str, str]:
    """„text“, „[text]“, „"text"“ alebo „text|zhoda“ → (text, EXACT | PHRASE | BROAD)."""
    text, _, match = spec.strip().partition("|")
    text, match = text.strip(), fold(match.strip()) or None
    if text.startswith("[") and text.endswith("]"):
        text, match = text[1:-1].strip(), match or "exact"
    elif len(text) > 1 and text[0] == text[-1] == '"':
        text, match = text[1:-1].strip(), match or "phrase"
    match = match or fold(default)
    if match not in MATCHES:
        raise Stop(f"Zhodu „{match}“ nepoznám; možnosti: exact, phrase, broad.")
    if not text or len(text) > KEYWORD_MAX or len(text.split()) > KEYWORD_WORDS or re.search(r"[!@%^*()={};~`<>?\\|]", text):
        raise Stop(f"Slovo „{spec}“ je prázdne, nad {KEYWORD_MAX} znakov, nad {KEYWORD_WORDS} slov alebo má "
                   f"nepovolený znak.")
    return text, MATCHES[match]


def pick_ad(ads: list, selector: str | None):
    """Jedna RSA zo súboru textov: podľa poradia alebo časti názvu; bez výberu musí byť v súbore jediná."""
    rsa = [ad for ad in ads if ad.channel == "rsa"]
    if selector:
        rsa = [ad for i, ad in enumerate(rsa, 1)
               if (selector == str(i) if selector.isdigit() else fold(selector) in fold(ad.name))]
    if len(rsa) != 1:
        names = "; ".join(f"{i}. {ad.name}" for i, ad in enumerate([a for a in ads if a.channel == "rsa"], 1))
        raise Stop(f"Výber „{selector or ''}“ dal {len(rsa)} RSA, treba práve jednu (--ad poradie alebo časť názvu). "
                   f"V súbore: {names or 'žiadna RSA'}.")
    return rsa[0]


def pin_name(kind: str, pin: int | None) -> str | None:
    """Pin zo súboru → názov poľa Googlu (nadpis 1–3, popis 1–2)."""
    if not pin:
        return None
    limit, prefix = (3, "HEADLINE") if kind == "nadpis" else (2, "DESCRIPTION")
    if not 1 <= pin <= limit:
        raise Stop(f"Pin {pin} pri {'nadpise' if kind == 'nadpis' else 'popise'} neexistuje (1 až {limit}).")
    return f"{prefix}_{pin}"


def text_diff(old: list[tuple[str, str | None]], new: list[tuple[str, str | None]]) -> dict:
    """Rozdiel textov reklamy: {"removed", "added", "kept", "pins_lost"}; položky sú (text, pin alebo None)."""
    old_texts, new_texts = [t for t, _ in old], [t for t, _ in new]
    new_pins = dict(new)
    return {"removed": [t for t in old_texts if t not in new_texts], "added": [t for t in new_texts if t not in old_texts],
            "kept": [t for t in old_texts if t in new_texts],
            "pins_lost": [t for t, pin in old if pin and t in new_pins and not new_pins[t]]}


def google_errors(exc) -> list[str]:
    """Chyby z odpovede Googlu ako krátke riadky: kód, správa a pole, ktorého sa týka (rovnaké raz, s počtom)."""
    seen: dict[str, int] = {}
    for e in exc.failure.errors:
        code = e.error_code._pb.WhichOneof("error_code") or "chyba"
        name = getattr(getattr(e.error_code, code, None), "name", "")
        path = ".".join(x.field_name for x in e.location.field_path_elements if x.field_name != "mutate_operations")
        text = f"{code}: {name}. {e.message}" + (f" [{path}]" if path else "")
        seen[text] = seen.get(text, 0) + 1
    return [t + (f" ({n}×)" if n > 1 else "") for t, n in seen.items()]


def scope_of(args) -> tuple[str, list[str]]:
    """Úroveň operácie z prepínačov: ("account" | "campaign" | "ad_group", ID). Práve jedna úroveň."""
    levels = [("account", [""]) if getattr(args, "account", False) else None,
              ("campaign", args.campaign_id) if getattr(args, "campaign_id", None) else None,
              ("ad_group", args.ad_group_id) if getattr(args, "ad_group_id", None) else None]
    levels = [lv for lv in levels if lv]
    if len(levels) != 1:
        raise Stop("Zadaj práve jednu úroveň: --account, --campaign-id alebo --ad-group-id.")
    return levels[0]


# ---------- účet ----------

def account_of(args) -> dict:
    accounts = [a for a in json.loads(CONFIG.read_text(encoding="utf-8"))["accounts"] if a["client"] == args.client]
    if accounts and not args.customer_id:
        return accounts[0]
    if not args.customer_id:
        raise Stop(f"Klient „{args.client}“ nie je v konfigurácii; zadaj --customer-id a --login-customer-id.")
    return {"client": args.client, "customer_id": args.customer_id.replace("-", ""),
            "login_customer_id": args.login_customer_id}


def make_run(args, purpose: str, **allow):
    import ads_write
    account = account_of(args)
    text = purpose + (f" ({args.why})" if args.why else "")
    kwargs = {"apply": args.apply, "login_customer_id": str(account.get("login_customer_id") or "") or None, **allow}
    if args.no_label:
        kwargs["label"] = False
    run = ads_write.WriteRun(args.client, str(account["customer_id"]), text, **kwargs)
    RUNS.append(run)
    return run


def ids_sql(ids: list[str]) -> str:
    bad = [i for i in ids if not re.fullmatch(r"\d+", str(i))]
    if bad:
        raise Stop(f"ID musí byť číslo: {bad}")
    return ", ".join(str(i) for i in ids)


def named(run, level: str, ids: list[str]) -> dict[str, dict]:
    """{id: {"rn", "name", "channel", "restrictions"}} pre kampane alebo skupiny; chýbajúce alebo odstránené zastavia."""
    res = "campaign" if level == "campaign" else "ad_group"
    fields = [f"{res}.id", f"{res}.resource_name", f"{res}.name", f"{res}.status", "campaign.name", "campaign.status",
              "campaign.advertising_channel_type", f"{res}.targeting_setting.target_restrictions"]
    rows = run._search(f"SELECT {', '.join(dict.fromkeys(fields))} FROM {res} WHERE {res}.id IN ({ids_sql(ids)})")
    out = {}
    for r in rows:
        obj = getattr(r, res)
        if obj.status.name == "REMOVED" or r.campaign.status.name == "REMOVED":
            continue
        out[str(obj.id)] = {"rn": obj.resource_name, "channel": r.campaign.advertising_channel_type.name,
                            "name": obj.name if level == "campaign" else f"{r.campaign.name} › {obj.name}",
                            "restrictions": [(t.targeting_dimension.name, bool(t.bid_only))
                                             for t in obj.targeting_setting.target_restrictions]}
    missing = [i for i in ids if str(i) not in out]
    if missing:
        raise Stop(f"{'Kampaň' if level == 'campaign' else 'Skupina'} s ID {missing} v účte nie je alebo je odstránená.")
    return out


def restriction_messages(run, pairs: list[tuple[str, bool]]) -> list:
    out = []
    for dimension, bid_only in pairs:
        tr = run.client.get_type("TargetRestriction")
        tr.targeting_dimension = run.client.enums.TargetingDimensionEnum[dimension]
        tr.bid_only = bid_only
        out.append(tr)
    return out


def finish(run, ops: list, skipped: list[str]) -> int:
    for line in skipped:
        print(f"  už v účte, preskakujem: {line}")
    if not ops:
        print("Nič na zápis: všetko zadané v účte už je.")
        return 0
    run.execute(ops)
    return 0


# ---------- operácie ----------

def op_umiestnenia(args) -> int:
    wanted = [placement_of(i) for i in read_items(args.url, args.file)]
    for kind in ("app", "youtube_channel", "youtube_video"):
        wanted += [typed_placement(kind, i) for i in read_items(getattr(args, kind), None)]
    wanted = list(dict.fromkeys(wanted))
    if not wanted:
        raise Stop("Zadaj aspoň jednu položku (--url, --app, --youtube-channel, --youtube-video alebo --file).")
    modes = sum(bool(x) for x in (args.account, args.list, args.campaign_id and not args.list))
    if modes != 1:
        raise Stop("Zadaj práve jedno: --account, --list „názov“ (s --campaign-id na pripojenie), alebo --campaign-id.")
    where = "celý účet" if args.account else f"zoznam „{args.list}“" if args.list else f"{len(args.campaign_id)} kampaní"
    run = make_run(args, f"Vylúčenie umiestnení ({len(wanted)}): {where}")
    cols = ", ".join("{res}." + f for f in PLACEMENT_FIELDS)

    def existing(res: str, where_sql: str) -> set:
        found = set()
        for r in run._search(f"SELECT {cols.format(res=res)} FROM {res} {where_sql}"):
            crit = getattr(r, res)
            for f in PLACEMENT_FIELDS:
                part, leaf = f.split(".")
                value = getattr(getattr(crit, part), leaf)
                if value:
                    found.add((f, value))
        return found

    ops, skipped = [], []
    if args.account:
        new, have = split_new(wanted, existing("customer_negative_criterion", ""))
        ops = [run.create("customer_negative_criterion", {f: v}) for f, v in new]
        skipped = [f"{PLACEMENT_SK[f]} {v}" for f, v in have]
    elif args.list:
        if "'" in args.list:
            raise Stop("Názov zoznamu nesmie obsahovať apostrof.")
        sets = [r.shared_set.resource_name for r in run._search(
            f"SELECT shared_set.resource_name, shared_set.name, shared_set.type, shared_set.status FROM shared_set "
            f"WHERE shared_set.name = '{args.list}' AND shared_set.status = 'ENABLED' "
            f"AND shared_set.type = 'NEGATIVE_PLACEMENTS'")]
        if sets:
            set_rn = sets[0]
            new, have = split_new(wanted, existing("shared_criterion", f"WHERE shared_set.resource_name = '{set_rn}'"))
            skipped = [f"{PLACEMENT_SK[f]} {v}" for f, v in have]
        else:
            set_rn, new = f"customers/{run.customer_id}/sharedSets/-1", wanted
            print(f"  zoznam „{args.list}“ v účte nie je, založí sa")
            ops.append(run.create("shared_set", {"resource_name": set_rn, "name": args.list, "type_": "NEGATIVE_PLACEMENTS"}))
        ops += [run.create("shared_criterion", {"shared_set": set_rn, f: v}) for f, v in new]
        if args.campaign_id:
            camps = named(run, "campaign", args.campaign_id)
            attached = set() if not sets else {r.campaign.resource_name for r in run._search(
                f"SELECT campaign.resource_name, campaign_shared_set.status FROM campaign_shared_set "
                f"WHERE shared_set.resource_name = '{set_rn}' AND campaign_shared_set.status = 'ENABLED'")}
            for c in camps.values():
                if c["rn"] in attached:
                    skipped.append(f"zoznam pripojený ku kampani {c['name']}")
                else:
                    print(f"  pripojiť ku kampani: {c['name']}")
                    ops.append(run.create("campaign_shared_set", {"campaign": c["rn"], "shared_set": set_rn}))
    else:
        camps = named(run, "campaign", args.campaign_id)
        for cid, c in camps.items():
            new, have = split_new(wanted, existing(
                "campaign_criterion", f"WHERE campaign.id = {cid} AND campaign_criterion.negative = TRUE AND "
                "campaign_criterion.type IN ('PLACEMENT', 'MOBILE_APPLICATION', 'YOUTUBE_CHANNEL', 'YOUTUBE_VIDEO')"))
            ops += [run.create("campaign_criterion", {"campaign": c["rn"], "negative": True, f: v}) for f, v in new]
            skipped += [f"{c['name']}: {PLACEMENT_SK[f]} {v}" for f, v in have]
    return finish(run, ops, skipped)


def op_publika(args) -> int:
    level, ids = scope_of(args)
    if level == "account":
        raise Stop("Publiká sa pridávajú na kampaň (--campaign-id) alebo skupinu (--ad-group-id).")
    lists, interests = args.user_list or [], args.user_interest or []
    if not lists and not interests:
        raise Stop("Zadaj --user-list a/alebo --user-interest (číselné ID).")
    ids_sql(lists + interests)
    run = make_run(args, f"Publiká v pozorovaní ({len(lists)} zoznamov, {len(interests)} segmentov) na {len(ids)} "
                         f"{'kampaniach' if level == 'campaign' else 'skupinách'}")
    targets = named(run, level, ids)
    res = "campaign_criterion" if level == "campaign" else "ad_group_criterion"
    parent = "campaign" if level == "campaign" else "ad_group"
    have = set()
    for r in run._search(
            f"SELECT {parent}.id, {res}.type, {res}.user_list.user_list, {res}.user_interest.user_interest_category "
            f"FROM {res} WHERE {parent}.id IN ({ids_sql(ids)}) AND {res}.type IN ('USER_LIST', 'USER_INTEREST')"
            + ("" if level == "campaign" else f" AND {res}.status != 'REMOVED'")):
        crit = getattr(r, res)
        ref = crit.user_list.user_list or crit.user_interest.user_interest_category
        have.add((str(getattr(r, parent).id), ref))
    ops, skipped = [], []
    for ident, t in targets.items():
        audience = dict(t["restrictions"]).get("AUDIENCE")
        if audience is not True:
            if not args.set_observation:
                state = "Cielenie" if audience is False else "bez nastavenia režimu publík"
                raise Stop(f"{t['name']}: {state}. Publikum na dáta patrí do Pozorovania: pridaj --set-observation "
                           "(nastaví ho v tom istom behu), alebo použi `rezim-publik`.")
            ops.append(run.update(parent, t["rn"], {"targeting_setting.target_restrictions": restriction_messages(
                run, restrictions_with_audience(t["restrictions"], True))}))
            print(f"  {t['name']}: nastaví sa Pozorovanie")
        for field, collection, values in (("user_list.user_list", "userLists", lists),
                                          ("user_interest.user_interest_category", "userInterests", interests)):
            for value in values:
                ref = f"customers/{run.customer_id}/{collection}/{value}"
                if (ident, ref) in have:
                    skipped.append(f"{t['name']}: {collection} {value}")
                else:
                    ops.append(run.create(res, {parent: t["rn"], field: ref}))
    return finish(run, ops, skipped)


def op_rezim_publik(args) -> int:
    level, ids = scope_of(args)
    if level == "account":
        raise Stop("Režim publík sa nastavuje na kampani (--campaign-id) alebo skupine (--ad-group-id).")
    observation = args.mode == "pozorovanie"
    run = make_run(args, f"Režim publík: {'Pozorovanie' if observation else 'Cielenie'} na {len(ids)} "
                         f"{'kampaniach' if level == 'campaign' else 'skupinách'}")
    ops, skipped = [], []
    for t in named(run, level, ids).values():
        if dict(t["restrictions"]).get("AUDIENCE") is observation:
            skipped.append(f"{t['name']} už je v režime {'Pozorovanie' if observation else 'Cielenie'}")
            continue
        if not observation and t["channel"] in ("SEARCH", "SHOPPING"):
            print(f"  POZOR {t['name']}: Cielenie vo vyhľadávacej alebo nákupnej kampani zúži reklamu len na ľudí "
                  "zo segmentov. Bez zámernej kampane pre návštevníkov nechaj Pozorovanie.")
        ops.append(run.update("campaign" if level == "campaign" else "ad_group", t["rn"], {
            "targeting_setting.target_restrictions": restriction_messages(
                run, restrictions_with_audience(t["restrictions"], observation))}))
    return finish(run, ops, skipped)


def _link_assets(args, run, field_type: str, assets: list[tuple[str, dict]], text_field: str) -> int:
    """Založí assety a pripojí ich na zadanú úroveň. assets: [(text na porovnanie, polia assetu)]."""
    level, ids = scope_of(args)
    link_res = {"account": "customer_asset", "campaign": "campaign_asset", "ad_group": "ad_group_asset"}[level]
    targets = {"": {"rn": "", "name": "účet"}} if level == "account" else named(run, level, ids)
    where = "" if level == "account" else f" AND {level}.id IN ({ids_sql(ids)})"
    select_parent = "" if level == "account" else f"{level}.id, "
    have = set()
    for r in run._search(f"SELECT {select_parent}asset.{text_field}, {link_res}.status, {link_res}.field_type "
                         f"FROM {link_res} WHERE {link_res}.field_type = '{field_type}' "
                         f"AND {link_res}.status != 'REMOVED'{where}"):
        part, leaf = text_field.split(".")
        parent_id = "" if level == "account" else str(getattr(r, level).id)
        have.add((parent_id, (getattr(getattr(r.asset, part), leaf) or "").lower()))
    ops, skipped, tmp = [], [], 0
    for ident, t in targets.items():
        for text, fields in assets:
            if (ident, text.lower()) in have:
                skipped.append(f"{t['name']}: „{text}“")
                continue
            tmp -= 1
            asset_rn = f"customers/{run.customer_id}/assets/{tmp}"
            ops.append(run.create("asset", {"resource_name": asset_rn, **fields}))
            link = {"asset": asset_rn, "field_type": field_type}
            if level != "account":
                link[level] = t["rn"]
            ops.append(run.create(link_res, link))
    return finish(run, ops, skipped)


def _dates(args, prefix: str) -> dict:
    check_dates(args.start, args.end)
    return {k: v for k, v in ((f"{prefix}.start_date", args.start), (f"{prefix}.end_date", args.end)) if v}


def op_popisky(args) -> int:
    texts = read_items(args.text, args.file)
    if not texts:
        raise Stop("Zadaj aspoň jeden popisok (--text alebo --file).")
    check_texts(texts, CALLOUT_MAX, "Popisok", no_exclamation=True)
    dates = _dates(args, "callout_asset")
    run = make_run(args, f"Popisky ({len(texts)})" + (f" {args.start or ''}–{args.end or ''}" if dates else ""))
    return _link_assets(args, run, "CALLOUT", [(t, {"callout_asset.callout_text": t, **dates}) for t in texts],
                        "callout_asset.callout_text")


def op_podstranky(args) -> int:
    links = [parse_sitelink(s) for s in read_items(args.link, args.file)]
    if not links:
        raise Stop("Zadaj aspoň jeden odkaz (--link „Text|URL[|Popis 1|Popis 2]“ alebo --file).")
    dates = _dates(args, "sitelink_asset")
    run = make_run(args, f"Odkazy na podstránky ({len(links)})" + (f" {args.start or ''}–{args.end or ''}" if dates else ""))
    assets = []
    for ln in links:
        fields = {"sitelink_asset.link_text": ln["text"], "final_urls": [ln["url"]], **dates}
        if "d1" in ln:
            fields.update({"sitelink_asset.description1": ln["d1"], "sitelink_asset.description2": ln["d2"]})
        assets.append((ln["text"], fields))
    return _link_assets(args, run, "SITELINK", assets, "sitelink_asset.link_text")


def op_uryvky(args) -> int:
    values = read_items(args.value, None)
    if not SNIPPET_MIN_VALUES <= len(values) <= SNIPPET_MAX_VALUES:
        raise Stop(f"Úryvok potrebuje {SNIPPET_MIN_VALUES} až {SNIPPET_MAX_VALUES} hodnôt, zadaných je {len(values)}.")
    check_texts(values, SNIPPET_VALUE_MAX, "Hodnota úryvku")
    run = make_run(args, f"Štruktúrovaný úryvok „{args.header}“ ({len(values)} hodnôt)")
    return _link_assets(args, run, "STRUCTURED_SNIPPET", [(args.header, {
        "structured_snippet_asset.header": args.header, "structured_snippet_asset.values": values})],
        "structured_snippet_asset.header")


def op_rozvrh(args) -> int:
    if not args.campaign_id:
        raise Stop("Zadaj --campaign-id.")
    if args.clear and (args.days or args.time_from or args.time_to):
        raise Stop("--clear rozvrh ruší; dni a hodiny s ním nezadávaj.")
    if not args.clear and not (args.days and args.time_from and args.time_to):
        raise Stop("Zadaj --days, --from a --to (alebo --clear na zrušenie rozvrhu).")
    plan = None if args.clear else (parse_days(args.days), parse_time(args.time_from), parse_time(args.time_to))
    text = "zrušenie" if args.clear else f"{args.days} {args.time_from}–{args.time_to}"
    run = make_run(args, f"Rozvrh reklám ({text}) na {len(args.campaign_id)} kampaniach",
                   allow_remove=bool(args.replace or args.clear))
    camps = named(run, "campaign", args.campaign_id)
    old: dict[str, list] = {cid: [] for cid in camps}
    for r in run._search(
            "SELECT campaign.id, campaign_criterion.resource_name, campaign_criterion.type, "
            "campaign_criterion.ad_schedule.day_of_week, campaign_criterion.ad_schedule.start_hour, "
            "campaign_criterion.ad_schedule.end_hour FROM campaign_criterion "
            f"WHERE campaign.id IN ({ids_sql(args.campaign_id)}) AND campaign_criterion.type = 'AD_SCHEDULE'"):
        s = r.campaign_criterion.ad_schedule
        old[str(r.campaign.id)].append((r.campaign_criterion.resource_name,
                                        f"{DAY_SK[DAYS.index(s.day_of_week.name)]} {s.start_hour}–{s.end_hour}"))
    ops, skipped = [], []
    for cid, c in camps.items():
        if old[cid]:
            print(f"  {c['name']}: dnešný rozvrh {', '.join(t for _, t in old[cid])}")
            if not (args.replace or args.clear):
                raise Stop(f"{c['name']} už rozvrh má. Po schválení pridaj --replace (nahradí ho), alebo --clear.")
            ops += [run.remove("campaign_criterion", rn) for rn, _ in old[cid]]
        elif args.clear:
            skipped.append(f"{c['name']} rozvrh nemá")
        if plan:
            ops += [run.create("campaign_criterion", f) for f in schedule_fields(c["rn"], *plan)]
    return finish(run, ops, skipped)


def op_dg_kanaly(args) -> int:
    if not args.campaign_id and not args.ad_group_id:
        raise Stop("Zadaj --campaign-id (všetky zapnuté skupiny kampane) alebo --ad-group-id.")
    on, off = args.on or [], args.off or []
    if not on and not off:
        raise Stop(f"Zadaj --on a/alebo --off; kanály: {', '.join(DG_CHANNELS)}.")
    run = make_run(args, "Demand Gen kanály: " + ", ".join([f"+{c}" for c in on] + [f"−{c}" for c in off]))
    cols = ", ".join("ad_group." + DG_BASE + f for f in DG_CHANNELS.values())
    where = (f"ad_group.id IN ({ids_sql(args.ad_group_id)})" if args.ad_group_id
             else f"campaign.id IN ({ids_sql(args.campaign_id)}) AND ad_group.status = 'ENABLED'")
    ops, skipped, seen = [], [], 0
    for r in run._search(f"SELECT ad_group.resource_name, ad_group.name, ad_group.status, campaign.name, "
                         f"campaign.advertising_channel_type, {cols} FROM ad_group WHERE {where}"):
        seen += 1
        label = f"{r.campaign.name} › {r.ad_group.name}"
        if r.campaign.advertising_channel_type.name != "DEMAND_GEN":
            raise Stop(f"{label} nie je Demand Gen ({r.campaign.advertising_channel_type.name}).")
        selected = r.ad_group.demand_gen_ad_group_settings.channel_controls.selected_channels
        current = {f: bool(getattr(selected, f)) for f in DG_CHANNELS.values()}
        new = dg_channels(current, on, off)
        effective = current if any(current.values()) else {f: True for f in current}
        if new == effective and any(current.values()):
            skipped.append(f"{label}: kanály už sú takto nastavené")
            continue
        names = {v: k for k, v in DG_CHANNELS.items()}
        print(f"  {label}: zapnuté {', '.join(names[f] for f, v in new.items() if v)}; "
              f"vypnuté {', '.join(names[f] for f, v in new.items() if not v) or 'nič'}")
        ops.append(run.update("ad_group", r.ad_group.resource_name, {DG_BASE + f: v for f, v in new.items()}))
    if not seen:
        raise Stop("Zadané skupiny alebo kampane v účte nie sú (alebo kampaň nemá zapnutú skupinu).")
    return finish(run, ops, skipped)


def op_page_feed(args) -> int:
    pages = [parse_page(x) for x in read_items(args.page, args.file)]
    labels = read_items(args.label, None)
    if labels and not args.ad_group_id:
        raise Stop("--label povoľuje stránky so štítkom na skupine: pridaj --ad-group-id.")
    if args.ad_group_id and not labels:
        raise Stop("Pri --ad-group-id zadaj --label (štítok stránok, ktoré skupina smie použiť).")
    if not pages and not args.campaign_id and not labels:
        raise Stop("Zadaj stránky (--page alebo --file), kampaň na pripojenie (--campaign-id), alebo --ad-group-id a --label.")
    if "'" in args.name:
        raise Stop("Názov zoznamu nesmie obsahovať apostrof.")
    run = make_run(args, f"Zoznam stránok „{args.name}“: {len(pages)} stránok"
                         + (f", {len(args.campaign_id)} kampaní" if args.campaign_id else "")
                         + (f", štítky {', '.join(labels)} na {len(args.ad_group_id)} skupinách" if labels else ""))
    sets = [r.asset_set.resource_name for r in run._search(
        f"SELECT asset_set.resource_name, asset_set.name, asset_set.type, asset_set.status FROM asset_set "
        f"WHERE asset_set.name = '{args.name}' AND asset_set.type = 'PAGE_FEED' AND asset_set.status = 'ENABLED'")]
    ops, skipped, have, known_labels = [], [], set(), set()
    if sets:
        set_rn = sets[0]
        for r in run._search("SELECT asset.page_feed_asset.page_url, asset.page_feed_asset.labels, asset_set_asset.status "
                             f"FROM asset_set_asset WHERE asset_set.resource_name = '{set_rn}' "
                             "AND asset_set_asset.status = 'ENABLED'"):
            have.add(r.asset.page_feed_asset.page_url.rstrip("/").lower())
            known_labels.update(r.asset.page_feed_asset.labels)
    else:
        if not pages:
            raise Stop(f"Zoznam stránok „{args.name}“ v účte nie je; na založenie zadaj stránky (--page alebo --file).")
        set_rn = f"customers/{run.customer_id}/assetSets/-1"
        print(f"  zoznam „{args.name}“ v účte nie je, založí sa")
        ops.append(run.create("asset_set", {"resource_name": set_rn, "name": args.name, "type_": "PAGE_FEED"}))
    tmp = -1
    for url, page_labels in pages:
        known_labels.update(page_labels)
        if url.rstrip("/").lower() in have:
            skipped.append(f"stránka {url}")
            continue
        have.add(url.rstrip("/").lower())
        tmp -= 1
        asset_rn = f"customers/{run.customer_id}/assets/{tmp}"
        fields = {"resource_name": asset_rn, "page_feed_asset.page_url": url}
        if page_labels:
            fields["page_feed_asset.labels"] = page_labels
        ops.append(run.create("asset", fields))
        ops.append(run.create("asset_set_asset", {"asset_set": set_rn, "asset": asset_rn}))
    if args.campaign_id:
        linked = set() if not sets else {r.campaign.resource_name for r in run._search(
            "SELECT campaign.resource_name, campaign_asset_set.status FROM campaign_asset_set "
            f"WHERE asset_set.resource_name = '{set_rn}' AND campaign_asset_set.status = 'ENABLED'")}
        for c in named(run, "campaign", args.campaign_id).values():
            if c["channel"] != "SEARCH":
                raise Stop(f"{c['name']} nie je vyhľadávacia kampaň ({c['channel']}).")
            if c["rn"] in linked:
                skipped.append(f"zoznam pripojený ku kampani {c['name']}")
            else:
                print(f"  pripojiť ku kampani: {c['name']}")
                ops.append(run.create("campaign_asset_set", {"campaign": c["rn"], "asset_set": set_rn}))
    if labels:
        unknown = [x for x in labels if x not in known_labels]
        if unknown:
            raise Stop(f"Štítok {unknown} nemá žiadna stránka zoznamu „{args.name}“ (ani medzi práve pridávanými): "
                       "skupina by nemala čo zobraziť.")
        groups = named(run, "ad_group", args.ad_group_id)
        # Bežná skupina prijme kritérium stránok len v kampani s AI Max a zapnutým rozšírením URL (inak Google
        # vráti AI_MAX_MUST_BE_ENABLED, overené náhľadom 24. 12. 2026); dynamická skupina (DSA) ho prijme vždy.
        for r in run._search("SELECT ad_group.id, ad_group.type, campaign.name, campaign.ai_max_setting.enable_ai_max, "
                             "campaign.asset_automation_settings FROM ad_group "
                             f"WHERE ad_group.id IN ({ids_sql(args.ad_group_id)})"):
            expansion = any(x.asset_automation_type.name == URL_EXPANSION and x.asset_automation_status.name == "OPTED_IN"
                            for x in r.campaign.asset_automation_settings)
            if r.ad_group.type_.name != "SEARCH_DYNAMIC_ADS" and not (r.campaign.ai_max_setting.enable_ai_max and expansion):
                raise Stop(f"{groups[str(r.ad_group.id)]['name']}: povoliť stránky podľa štítku ide na bežnej skupine len "
                           f"v kampani so zapnutým AI Max a rozšírením URL (kampaň {r.campaign.name} ho nemá). Najprv "
                           "`ads_ops.py ai-max --texts on`, potom `--url-expansion on`, každé po vyhodnotení predošlého kroku.")
        used = set()
        for r in run._search("SELECT ad_group.id, ad_group_criterion.type, ad_group_criterion.negative, "
                             "ad_group_criterion.status, ad_group_criterion.webpage.conditions FROM ad_group_criterion "
                             f"WHERE ad_group.id IN ({ids_sql(args.ad_group_id)}) AND ad_group_criterion.type = 'WEBPAGE' "
                             "AND ad_group_criterion.status != 'REMOVED' AND ad_group_criterion.negative = FALSE"):
            for cond in r.ad_group_criterion.webpage.conditions:
                if cond.operand.name == "CUSTOM_LABEL":
                    used.add((str(r.ad_group.id), cond.argument))
        for gid, g in groups.items():
            for label in labels:
                if (gid, label) in used:
                    skipped.append(f"{g['name']}: štítok {label}")
                    continue
                cond = run.client.get_type("WebpageConditionInfo")
                cond.operand = run.client.enums.WebpageConditionOperandEnum.CUSTOM_LABEL
                cond.argument = label
                ops.append(run.create("ad_group_criterion", {"ad_group": g["rn"], "status": "ENABLED",
                                                             "webpage.criterion_name": f"štítok: {label}"[:255],
                                                             "webpage.conditions": [cond]}))
    return finish(run, ops, skipped)


def _on_off(value: str | None) -> bool | None:
    return None if value is None else value == "on"


def op_ai_max(args) -> int:
    if not args.campaign_id:
        raise Stop("Zadaj --campaign-id.")
    if args.on and args.off:
        raise Stop("--on a --off naraz nejde.")
    enable = True if args.on else False if args.off else None
    texts, url = _on_off(args.texts), _on_off(args.url_expansion)
    group_off, group_on = args.group_off or [], args.group_on or []
    if enable is None and texts is None and url is None and not group_off and not group_on:
        raise Stop("Zadaj, čo zmeniť: --on / --off, --texts on|off, --url-expansion on|off, --group-off / --group-on.")
    if set(group_off) & set(group_on):
        raise Stop(f"Skupina je naraz v --group-off aj --group-on: {sorted(set(group_off) & set(group_on))}.")
    parts = [x for x in ("zapnutie" if enable else "vypnutie" if enable is False else "",
                         f"texty {args.texts}" if args.texts else "", f"rozšírenie URL {args.url_expansion}" if args.url_expansion else "",
                         f"vyňaté skupiny {len(group_off)}" if group_off else "", f"vrátené skupiny {len(group_on)}" if group_on else "") if x]
    run = make_run(args, f"AI Max ({', '.join(parts)}) na {len(args.campaign_id)} kampaniach")
    setting_type = type(run.client.get_type("Campaign")).AssetAutomationSetting
    ops, skipped, found = [], [], set()
    for r in run._search(
            "SELECT campaign.id, campaign.resource_name, campaign.name, campaign.status, campaign.advertising_channel_type, "
            "campaign.bidding_strategy_type, campaign.ai_max_setting.enable_ai_max, campaign.asset_automation_settings "
            f"FROM campaign WHERE campaign.id IN ({ids_sql(args.campaign_id)}) AND campaign.status != 'REMOVED'"):
        c = r.campaign
        found.add(str(c.id))
        if c.advertising_channel_type.name != "SEARCH":
            raise Stop(f"{c.name} nie je vyhľadávacia kampaň ({c.advertising_channel_type.name}); AI Max je vrstva nad Search.")
        now_on = bool(c.ai_max_setting.enable_ai_max)
        current = [(x.asset_automation_type.name, x.asset_automation_status.name) for x in c.asset_automation_settings]
        after, plan = automation_plan(current, now_on, enable, texts, url)
        names = {TEXTS: "texty", URL_EXPANSION: "rozšírenie URL"}
        print(f"  {c.name}: AI Max {'zapnutý' if now_on else 'vypnutý'} → {'zapnutý' if after else 'vypnutý'}; "
              + ", ".join(f"{names[t]} {'zapnuté' if st == 'OPTED_IN' else 'vypnuté'}" for t, st in plan if t in names))
        if after and not now_on and c.bidding_strategy_type.name not in CONVERSION_BIDDING:
            print(f"  POZOR {c.name}: stratégia {c.bidding_strategy_type.name} nie je Smart Bidding na konverzie; "
                  "Google ho pre AI Max výslovne uvádza (playbook ai-max, krok 1).")
        fields = {}
        if after != now_on:
            fields["ai_max_setting.enable_ai_max"] = after
        asked = enable is not None or texts is not None or url is not None
        effective = lambda pairs: {t: dict(pairs).get(t) == "OPTED_IN" for t in (TEXTS, URL_EXPANSION)}  # noqa: E731
        # pri zapnutí sa stav textov a URL posiela výslovne; inak len keď sa naozaj mení
        if asked and (after != now_on or effective(plan) != effective(current)) and (after or now_on):
            messages = []
            for kind, status in plan:
                m = setting_type()
                m.asset_automation_type = run.client.enums.AssetAutomationTypeEnum[kind]
                m.asset_automation_status = run.client.enums.AssetAutomationStatusEnum[status]
                messages.append(m)
            fields["asset_automation_settings"] = messages
        if fields:
            ops.append(run.update("campaign", c.resource_name, fields))
        elif enable is not None or texts is not None or url is not None:
            skipped.append(f"{c.name}: AI Max už je takto nastavený")
        if (group_off or group_on) and not after:
            raise Stop(f"{c.name}: vyňatie skupiny má zmysel len pri zapnutom AI Max.")
    missing = [i for i in args.campaign_id if i not in found]
    if missing:
        raise Stop(f"Kampaň s ID {missing} v účte nie je alebo je odstránená.")
    if group_off or group_on:
        for r in run._search(
                "SELECT ad_group.id, ad_group.resource_name, ad_group.name, ad_group.status, campaign.id, campaign.name, "
                "ad_group.ai_max_ad_group_setting.disable_search_term_matching FROM ad_group "
                f"WHERE ad_group.id IN ({ids_sql(group_off + group_on)}) AND ad_group.status != 'REMOVED'"):
            gid, want = str(r.ad_group.id), str(r.ad_group.id) in group_off
            found.add("g" + gid)
            if str(r.campaign.id) not in args.campaign_id:
                raise Stop(f"Skupina {r.ad_group.name} patrí do kampane {r.campaign.name}, ktorá nie je v --campaign-id.")
            if bool(r.ad_group.ai_max_ad_group_setting.disable_search_term_matching) == want:
                skipped.append(f"{r.campaign.name} › {r.ad_group.name}: rozširovanie už je {'vypnuté' if want else 'zapnuté'}")
                continue
            print(f"  {r.campaign.name} › {r.ad_group.name}: rozširovanie dopytov {'vypnúť' if want else 'zapnúť'}")
            ops.append(run.update("ad_group", r.ad_group.resource_name,
                                  {"ai_max_ad_group_setting.disable_search_term_matching": want}))
        gone = [g for g in group_off + group_on if "g" + g not in found]
        if gone:
            raise Stop(f"Skupina s ID {gone} v účte nie je alebo je odstránená.")
    if enable and ops:
        print("  Po zapnutí: pripoj vylúčenie brandu (brand list), skontroluj negatíva a partnerov, do logu a "
              "terminy.csv zapíš dátum vyhodnotenia (zapnutie + 14 dní učenia + okno; playbook ai-max, kroky 2 a 3).")
    return finish(run, ops, skipped)


TREE_LIST = 15            # koľko produktov vypíše náhľad zmeny stromu v každom smere
AFTER_WRITE = ("Zmena v účte je (záznam v operations/api-zapisy/), overenie po nej nedobehlo. NESPÚŠŤAJ znova --apply: "
               "over stav v účte výpisom alebo v rozhraní.")


def _tree_ops(run, pmax: bool, group_rn: str, group_id: str, plan: dict) -> list:
    """Plán z product_tree.plan_change → operácie: odstránenia, potom nové uzly od rodiča k deťom, potom ponuky."""
    import product_tree as pt
    res = "asset_group_listing_group_filter" if pmax else "ad_group_criterion"
    coll = "assetGroupListingGroupFilters" if pmax else "adGroupCriteria"
    enums, temp = run.client.enums, {}
    ops = [run.remove(res, n["rn"]) for n in plan["remove"]]
    for i, n in enumerate(plan["create"], 1):
        temp[n["id"]] = f"customers/{run.customer_id}/{coll}/{group_id}~-{i}"
        mop = run.client.get_type("MutateOperation")
        c = getattr(mop, f"{res}_operation").create
        c.resource_name, parent = temp[n["id"]], temp.get(n["parent"], n["parent"])
        if pmax:
            c.asset_group = group_rn
            c.type_ = enums.ListingGroupFilterTypeEnum[
                {"split": "SUBDIVISION", "in": "UNIT_INCLUDED", "out": "UNIT_EXCLUDED"}[n["kind"]]]
            c.listing_source = enums.ListingGroupFilterListingSourceEnum.SHOPPING
            if parent:
                c.parent_listing_group_filter = parent
            case = c.case_value
        else:
            c.ad_group, c.status = group_rn, enums.AdGroupCriterionStatusEnum.ENABLED
            c.listing_group.type_ = enums.ListingGroupTypeEnum["SUBDIVISION" if n["kind"] == "split" else "UNIT"]
            if parent:
                c.listing_group.parent_ad_group_criterion = parent
            if n["kind"] == "out":
                c.negative = True
            if n["kind"] == "in" and n["bid"]:
                c.cpc_bid_micros = n["bid"]
            case = c.listing_group.case_value
        pt.set_case(case, n)
        ops.append(mop)
    return ops + [run.update("ad_group_criterion", n["rn"], {"cpc_bid_micros": bid}) for n, bid in plan["update"]]


def _tree_overlap(run, pmax: bool, group_id: str, merchant: int, products: dict, added: set) -> list[str]:
    """V ktorých iných zapnutých skupinách toho istého Merchant Center sú novo zahrnuté produkty už zahrnuté."""
    import product_tree as pt
    live = "campaign.status = 'ENABLED' AND campaign.experiment_type = 'BASE'"
    same_mc = {str(r.campaign.id): r.campaign.shopping_setting.feed_label for r in run._search(
        "SELECT campaign.id, campaign.status, campaign.experiment_type, campaign.shopping_setting.merchant_id, "
        f"campaign.shopping_setting.feed_label FROM campaign WHERE {live} "
        f"AND campaign.shopping_setting.merchant_id = {int(merchant)}")}
    lines = []
    for other_pmax, group in ((False, "ad_group"), (True, "asset_group")):
        trees = pt.read_trees(run._search, other_pmax, f"{live} AND {group}.status = 'ENABLED'")
        campaign_of = {str(getattr(r, group).id): str(r.campaign.id) for r in run._search(
            f"SELECT campaign.id, campaign.status, campaign.experiment_type, {group}.id, {group}.status "
            f"FROM {group} WHERE {live} AND {group}.status = 'ENABLED'")} if trees else {}
        for gid, tree in trees.items():
            if (other_pmax == pmax and gid == group_id) or campaign_of.get(gid) not in same_mc:
                continue
            label = same_mc[campaign_of[gid]]              # iný feed label = iný katalóg, produkt tam nebeží
            hit = added & pt.included(tree["nodes"], {i: products[i] for i in added if pt.in_feed(products[i], label)})
            if hit:
                lines.append((len(hit), f"{tree['campaign']} › {tree['name']} ({'PMax' if other_pmax else 'Shopping'}): "
                                        f"{len(hit)} z {len(added)}"))
    return [text for _, text in sorted(lines, reverse=True)]


def op_strom(args) -> int:
    import product_tree as pt
    if bool(args.ad_group_id) == bool(args.asset_group_id):
        raise Stop("Zadaj práve jedno: --ad-group-id (Shopping) alebo --asset-group-id (PMax).")
    pmax = bool(args.asset_group_id)
    group_id, group = (args.asset_group_id or args.ad_group_id), ("asset_group" if pmax else "ad_group")
    include, exclude = read_items(args.include, args.include_file), read_items(args.exclude, args.exclude_file)
    if include and exclude:
        raise Stop("Jedna operácia mení strom jedným smerom: --include alebo --exclude. Druhý smer pusti zvlášť.")
    values, sign = (include or exclude), ("in" if include else "out" if exclude else None)
    if values and not args.by:
        raise Stop(f"K hodnotám zadaj rozmer: --by {' | '.join(pt.BY)}.")
    if pmax and args.bid is not None:
        raise Stop("PMax ponuky na produktoch nemá; --bid platí len pre Shopping.")
    if args.bid is not None and args.bid <= 0:
        raise Stop("--bid musí byť kladná suma v mene účtu.")
    changing = bool(values or args.flip or args.bid is not None)
    what = (f"{'zahrnúť' if include else 'vylúčiť'} {len(values)} podľa {args.by}" if values
            else "otočenie jednotky" if args.flip else "ponuka" if changing else "výpis")
    run = make_run(args, f"Strom produktov skupiny {group_id}: {what}", allow_remove=bool(args.replace))

    rows = list(run._search(
        f"SELECT {group}.id, {group}.name, {group}.resource_name, {group}.status, campaign.name, campaign.status, "
        "campaign.advertising_channel_type, campaign.bidding_strategy_type, campaign.shopping_setting.merchant_id, "
        f"campaign.shopping_setting.feed_label, customer.currency_code FROM {group} WHERE {group}.id = {ids_sql([group_id])}"))
    if not rows or getattr(rows[0], group).status.name == "REMOVED" or rows[0].campaign.status.name == "REMOVED":
        raise Stop(f"Skupina {group_id} v účte nie je alebo je odstránená.")
    row, g = rows[0], getattr(rows[0], group)
    channel, merchant = row.campaign.advertising_channel_type.name, row.campaign.shopping_setting.merchant_id
    if channel not in (("PERFORMANCE_MAX",) if pmax else ("SHOPPING", "DEMAND_GEN")):
        raise Stop(f"{row.campaign.name} je {channel}; strom produktov tu táto operácia nemení.")
    if not merchant:
        raise Stop(f"{row.campaign.name} nemá pripojený Merchant Center, strom produktov nemá mať.")
    currency = row.customer.currency_code

    def money(micros: int) -> str:
        return f"{micros / 1e6:.2f} {currency}".replace(".", ",")

    nodes = pt.read_trees(run._search, pmax, f"{group}.id = {ids_sql([group_id])}").get(str(group_id), {}).get("nodes", [])
    products = pt.catalog(run._search, merchant, row.campaign.shopping_setting.feed_label)
    before = pt.included(nodes, products)
    print(f"{row.campaign.name} › {g.name} ({row.campaign.status.name.lower()} / {g.status.name.lower()}), "
          f"Merchant Center {merchant}: katalóg {len(products)} produktov, strom zahŕňa {len(before)}")
    print("\n".join("  " + line for line in pt.render(nodes, pt.node_counts(nodes, products), money=money)))
    if not changing:
        return 0

    try:
        field, sub = pt.parse_by(args.by, args.level) if args.by else (None, None)
        plan = pt.plan_change(nodes, args.node, field, sub, values, sign,
                              round(args.bid * 1e6) if args.bid is not None else None, args.replace, args.flip)
        _tree_ops(run, pmax, g.resource_name, str(group_id), plan)      # skúška, či sa uzly dajú zložiť
    except pt.TreeStop as stop:
        raise Stop(str(stop)) from None
    # Shopping chce ponuku na každej zahrnutej jednotke, aj keď ju automatická stratégia nepoužije (bez nej
    # FieldError.REQUIRED, overené náhľadom 25. 12. 2026). Jednotka bez dediča vezme jedinú ponuku stromu, ak je len jedna.
    tree_bids = {n["bid"] for n in nodes if n["kind"] == "in" and n["bid"]}
    for n in plan["create"]:
        if channel == "SHOPPING" and n["kind"] == "in" and not n["bid"] and len(tree_bids) == 1:
            n["bid"] = next(iter(tree_bids))
    no_bid = [n for n in plan["create"] if channel == "SHOPPING" and n["kind"] == "in" and not n["bid"]]
    if no_bid:
        manual = row.campaign.bidding_strategy_type.name in ("MANUAL_CPC", "ENHANCED_CPC")
        raise Stop(f"{len(no_bid)} nových zahrnutých jednotiek nemá po kom zdediť ponuku (strom má "
                   f"{len(tree_bids) or 'žiadnu'} rôznych): zadaj --bid v {currency}. "
                   + ("Kampaň má ručné CPC, ponuka rozhoduje." if manual else
                      "Google ju pri Shoppingu vyžaduje, aj keď ju automatická stratégia nepoužije."))
    ops = _tree_ops(run, pmax, g.resource_name, str(group_id), plan)

    after = pt.included(plan["after"], products)
    added, removed = after - before, before - after
    print(f"\nPlán: odstrániť {len(plan['remove'])} uzlov, vytvoriť {len(plan['create'])}, "
          f"zmeniť ponuku {len(plan['update'])}. Zahrnutých produktov {len(before)} → {len(after)}.")
    for n in plan["create"]:
        print(f"  + {pt.dim_text(n['dim'])}: {pt.KIND_SK[n['kind']]}" + (f", ponuka {money(n['bid'])}" if n["bid"] else ""))
    for n, bid in plan["update"]:
        change = f" ({(bid - n['bid']) / n['bid'] * 100:+.0f} %)" if n["bid"] else ""
        print(f"  ~ {pt.dim_text(n['dim'])}: ponuka {money(n['bid'])} → {money(bid)}{change}")
    for title, ids in (("Pribudnú", added), ("Vypadnú", removed)):
        if ids:
            print(f"  {title} ({len(ids)}):")
            for i in sorted(ids)[:TREE_LIST]:
                print(f"    {i}  {products[i]['title'][:70]}")
            if len(ids) > TREE_LIST:
                print(f"    … a ďalších {len(ids) - TREE_LIST}")
    landing = pt.node_counts(plan["after"], products)
    empty = [n for n in plan["create"] if n["kind"] != "split" and n["dim"] and n["dim"][2] is not None
             and not landing.get(n["id"])]
    if empty:
        print(f"  UPOZORNENIE: do {len(empty)} nových jednotiek nepadne žiadny produkt katalógu "
              f"({', '.join('„' + n['dim'][2] + '“' for n in empty[:8])}{'…' if len(empty) > 8 else ''}): hodnota "
              "v katalógu nie je (preklep, úroveň), alebo produkt patrí do inej vetvy stromu.")
    if not after:
        print("  UPOZORNENIE: po zmene strom nezahŕňa žiadny produkt katalógu.")
    if added:
        overlap = _tree_overlap(run, pmax, str(group_id), merchant, products, added)
        if overlap:
            print("  Nové produkty už zahŕňa iná zapnutá skupina:")
            print("\n".join("    " + line for line in overlap))
        else:
            print("  Nové produkty nezahŕňa žiadna iná zapnutá skupina tohto Merchant Center.")
    print()

    finish(run, ops, plan["skipped"])
    if run.apply and ops:
        now = pt.read_trees(run._search, pmax, f"{group}.id = {ids_sql([group_id])}").get(str(group_id), {}).get("nodes", [])
        if pt.signature(now) != pt.signature(plan["after"]):
            sys.exit("STROM PO ZÁPISE NESEDÍ S PLÁNOM (zápis prebehol): pozri ho výpisom tejto operácie a over v účte.")
        print(f"Strom po zápise sedí s plánom: {len(now)} uzlov, zahrnutých produktov {len(pt.included(now, products))}.")
    return 0


def _load_rsa(args, final_url: str | None):
    """Reklama zo súboru textov po kontrole rsa_lint oproti briefu, stránke a --facts. FAIL zastaví."""
    import rsa_lint
    path = Path(args.rsa_file)
    if not path.is_file():
        raise Stop(f"Súbor textov {path} neexistuje.")
    ads = (rsa_lint.parse_csv(path) if path.suffix.lower() == ".csv"
           else rsa_lint.parse_markdown(path.read_text(encoding="utf-8")))
    ad = pick_ad(ads, args.ad)
    parts, sources = [], []
    brief = ROOT / "clients" / args.client / "brief.md"
    for fact in [brief] * brief.is_file() + [Path(f) for f in (args.facts or [])]:
        if not fact.is_file():
            raise Stop(f"Podklad {fact} neexistuje.")
        parts.append(fact.read_text(encoding="utf-8", errors="replace"))
        sources.append(str(fact.relative_to(ROOT)) if fact.is_relative_to(ROOT) else str(fact))
    if final_url:
        try:
            parts.append(rsa_lint.page_text(final_url))
            sources.append(final_url)
        except Exception as exc:
            print(f"  UPOZORNENIE: cieľovú stránku {final_url} sa nepodarilo otvoriť ({str(exc)[:120]}); over ju ručne, "
                  f"jej text nie je medzi podkladmi kontroly.")
    found = rsa_lint.check_ad(ad, "\n".join(parts) if parts else None, [], set())
    fails, warns = [m for lv, m in found if lv == "FAIL"], [m for lv, m in found if lv == "WARN"]
    print(f"Texty: {path} › {ad.name} ({len(ad.of('nadpis'))} nadpisov, {len(ad.of('popis'))} popisov); kontrola "
          f"rsa_lint: {len(fails)} FAIL, {len(warns)} WARN; podklady: {', '.join(sources) or 'žiadne'}")
    for m in warns:
        print(f"  WARN  {m}")
    if fails:
        raise Stop("texty neprešli kontrolou rsa_lint:\n" + "\n".join(f"  FAIL  {m}" for m in fails))
    return ad


def _print_texts(ad) -> None:
    """Texty novej reklamy do náhľadu (výpis operácie ich neukazuje)."""
    for label, kind in (("Nadpisy", "nadpis"), ("Popisy", "popis"), ("Cesty", "cesta")):
        lines = ad.of(kind)
        if lines:
            print(f"  {label}: " + " · ".join(ln.text + (f" [pin {ln.pin}]" if ln.pin else "") for ln in lines))


def _assets(run, lines) -> list:
    out = []
    for ln in lines:
        asset = run.client.get_type("AdTextAsset")
        asset.text = ln.text
        pin = pin_name(ln.kind, ln.pin)
        if pin:
            asset.pinned_field = run.client.enums.ServedAssetFieldTypeEnum[pin]
        out.append(asset)
    return out


def _new_rsa(run, group_rn: str, ad, final_url: str, paused: bool):
    if not re.match(r"^https?://\S+$", final_url or ""):
        raise Stop("Nová reklama potrebuje cieľovú adresu: --final-url https://…")
    mop = run.client.get_type("MutateOperation")
    aga = mop.ad_group_ad_operation.create
    aga.ad_group = group_rn
    aga.status = run.client.enums.AdGroupAdStatusEnum["PAUSED" if paused else "ENABLED"]
    aga.ad.final_urls.append(final_url)
    rsa = aga.ad.responsive_search_ad
    rsa.headlines.extend(_assets(run, ad.of("nadpis")))
    rsa.descriptions.extend(_assets(run, ad.of("popis")))
    paths = [ln.text for ln in ad.of("cesta")][:2]
    if paths:
        rsa.path1 = paths[0]
    if len(paths) > 1:
        rsa.path2 = paths[1]
    return mop


def _pins(assets) -> list[tuple[str, str | None]]:
    return [(a.text, a.pinned_field.name if a.pinned_field.name not in ("UNSPECIFIED", "UNKNOWN") else None)
            for a in assets]


def op_skupina(args) -> int:
    if not args.campaign_id or len(args.campaign_id) != 1:
        raise Stop("Zadaj jednu kampaň: --campaign-id.")
    name = (args.name or "").strip()
    if not name:
        raise Stop("Zadaj názov skupiny: --name.")
    keywords = list(dict.fromkeys(parse_keyword(k, args.match) for k in read_items(args.keyword, args.keyword_file)))
    if not keywords:
        raise Stop("Zadaj aspoň jedno kľúčové slovo (--keyword alebo --keyword-file).")
    if args.bid is not None and args.bid <= 0:
        raise Stop("--bid musí byť kladná suma v mene účtu.")
    if bool(args.rsa_file) != bool(args.final_url):
        raise Stop("Reklamu ku skupine zadaj celú: --rsa-file aj --final-url.")
    run = make_run(args, f"Nová skupina „{name}“ ({len(keywords)} slov{', RSA' if args.rsa_file else ''}, "
                         f"{'zapnutá' if args.enabled else 'pozastavená'})")
    camp = named(run, "campaign", args.campaign_id)[args.campaign_id[0]]
    if camp["channel"] != "SEARCH":
        raise Stop(f"{camp['name']} je {camp['channel']}; táto operácia zakladá skupinu len vo vyhľadávacej kampani.")
    wanted = {(t.lower(), m) for t, m in keywords}
    same = []
    for r in run._search(
            "SELECT ad_group.name, ad_group.status, ad_group_criterion.keyword.text, ad_group_criterion.keyword.match_type, "
            "ad_group_criterion.status, ad_group_criterion.negative, ad_group_criterion.type FROM ad_group_criterion "
            f"WHERE campaign.id = {ids_sql(args.campaign_id)} AND ad_group_criterion.type = 'KEYWORD' "
            "AND ad_group_criterion.negative = FALSE AND ad_group_criterion.status = 'ENABLED' "
            "AND ad_group.status = 'ENABLED'"):
        k = r.ad_group_criterion.keyword
        if (k.text.lower(), k.match_type.name) in wanted:
            same.append(f"{k.text} ({k.match_type.name.lower()}) v skupine {r.ad_group.name}")
    if list(run._search(f"SELECT ad_group.id, ad_group.name, ad_group.status FROM ad_group WHERE campaign.id = "
                        f"{ids_sql(args.campaign_id)} AND ad_group.status != 'REMOVED' AND ad_group.name = '"
                        + name.replace("\\", "\\\\").replace("'", "\\'") + "'")):
        raise Stop(f"Skupina „{name}“ v kampani {camp['name']} už je.")
    ad = _load_rsa(args, args.final_url) if args.rsa_file else None
    print(f"{camp['name']}: nová skupina „{name}“, slová: "
          + ", ".join(f"{t} ({m.lower()})" for t, m in keywords))
    if same:
        print("  UPOZORNENIE: to isté slovo už beží v inej zapnutej skupine kampane: " + "; ".join(same[:8])
              + ("…" if len(same) > 8 else ""))
    if not ad:
        print("  UPOZORNENIE: skupina bez reklamy nič nezobrazí; reklamu doplň operáciou rsa.")
    else:
        _print_texts(ad)
    temp = f"customers/{run.customer_id}/adGroups/-1"
    fields = {"resource_name": temp, "campaign": camp["rn"], "name": name, "type_": "SEARCH_STANDARD",
              "status": "ENABLED" if args.enabled else "PAUSED"}
    if args.bid is not None:
        fields["cpc_bid_micros"] = round(args.bid * 1e6)
    ops = [run.create("ad_group", fields)]
    ops += [run.create("ad_group_criterion", {"ad_group": temp, "status": "ENABLED", "keyword.text": t,
                                              "keyword.match_type": m}) for t, m in keywords]
    if ad:
        ops.append(_new_rsa(run, temp, ad, args.final_url, False))
    run.execute(ops)
    if not run.apply and not args.enabled:
        print("Po zápise skupinu zapni cez frontu: pending_changes.py add stav --level ad_group --status ENABLED.")
    return 0


def op_rsa(args) -> int:
    if bool(args.ad_id) == bool(args.ad_group_id):
        raise Stop("Zadaj práve jedno: --ad-group-id (nová reklama v skupine) alebo --ad-id (úprava na mieste).")
    if args.ad_id and args.enabled:
        raise Stop("--enabled patrí k novej reklame, nie k úprave na mieste.")
    if args.ad_id:
        run = make_run(args, f"RSA {args.ad_id}: úprava textov na mieste zo súboru {Path(args.rsa_file).name}")
        rows = list(run._search(
            "SELECT ad_group_ad.ad.resource_name, ad_group_ad.ad.type, ad_group_ad.ad.final_urls, ad_group_ad.status, "
            "ad_group_ad.ad.responsive_search_ad.headlines, ad_group_ad.ad.responsive_search_ad.descriptions, "
            "ad_group_ad.ad.responsive_search_ad.path1, ad_group_ad.ad.responsive_search_ad.path2, ad_group.name, "
            "campaign.name, campaign.experiment_type FROM ad_group_ad "
            f"WHERE ad_group_ad.ad.id = {ids_sql([args.ad_id])} AND ad_group_ad.status != 'REMOVED' "
            "AND campaign.experiment_type = 'BASE'"))
        if not rows:
            raise Stop(f"Reklama {args.ad_id} v účte nie je alebo je odstránená.")
        cur = rows[0].ad_group_ad.ad
        if cur.type_.name != "RESPONSIVE_SEARCH_AD":
            raise Stop(f"Reklama {args.ad_id} je {cur.type_.name}, nie responzívna reklama vo vyhľadávaní.")
        url = args.final_url or (cur.final_urls[0] if cur.final_urls else None)
        ad = _load_rsa(args, url)
        rsa = cur.responsive_search_ad
        new_h = [(ln.text, pin_name("nadpis", ln.pin)) for ln in ad.of("nadpis")]
        new_d = [(ln.text, pin_name("popis", ln.pin)) for ln in ad.of("popis")]
        old_h, old_d = _pins(rsa.headlines), _pins(rsa.descriptions)
        print(f"{rows[0].campaign.name} › {rows[0].ad_group.name}, reklama {args.ad_id} "
              f"({rows[0].ad_group_ad.status.name.lower()})")
        fields: dict = {}
        for label, old, new, field_name, lines in (("Nadpisy", old_h, new_h, "headlines", ad.of("nadpis")),
                                                  ("Popisy", old_d, new_d, "descriptions", ad.of("popis"))):
            diff = text_diff(old, new)
            if old == new:
                print(f"  {label}: bez zmeny")
                continue
            fields[f"responsive_search_ad.{field_name}"] = _assets(run, lines)
            print(f"  {label}: {len(old)} → {len(new)}, ostáva {len(diff['kept'])}")
            for sign, items in (("−", diff["removed"]), ("+", diff["added"])):
                for text in items:
                    print(f"    {sign} {text}")
            moved = [t for t in diff["kept"] if dict(old)[t] != dict(new)[t]]
            if moved:
                print(f"    piny sa menia pri: {', '.join(moved)}")
            if field_name == "headlines" and len(diff["added"]) > RSA_SWAP_MAX:
                print(f"    UPOZORNENIE: mení sa {len(diff['added'])} nadpisov naraz; pri bežiacej reklame najviac "
                      f"{RSA_SWAP_MAX}, inak sa pri ďalšom /rsa-review nedá povedať, čo zmena spravila.")
            if diff["pins_lost"]:
                print(f"    UPOZORNENIE: pin zanikne pri {len(diff['pins_lost'])} textoch, súbor ho neuvádza: "
                      + ", ".join(diff["pins_lost"]))
        paths = [ln.text for ln in ad.of("cesta")][:2]
        if paths and (paths + [""])[:2] != [rsa.path1, rsa.path2]:
            fields["responsive_search_ad.path1"], fields["responsive_search_ad.path2"] = (paths + [""])[:2]
            print(f"  Cesty: {rsa.path1 or '–'} / {rsa.path2 or '–'} → {' / '.join(paths)}")
        if args.final_url and list(cur.final_urls) != [args.final_url]:
            fields["final_urls"] = [args.final_url]
            print(f"  Cieľová adresa: {', '.join(cur.final_urls) or '–'} → {args.final_url}")
        return finish(run, [run.update("ad", cur.resource_name, fields)] if fields else [], [])

    run = make_run(args, f"Nová RSA v skupine {args.ad_group_id} zo súboru {Path(args.rsa_file).name} "
                         f"({'zapnutá' if args.enabled else 'pozastavená'})")
    group = named(run, "ad_group", [args.ad_group_id])[args.ad_group_id]
    if group["channel"] != "SEARCH":
        raise Stop(f"{group['name']} je {group['channel']}; RSA patrí do vyhľadávacej kampane.")
    ad = _load_rsa(args, args.final_url)
    live = [str(r.ad_group_ad.ad.id) for r in run._search(
        "SELECT ad_group_ad.ad.id, ad_group_ad.ad.type, ad_group_ad.status FROM ad_group_ad "
        f"WHERE ad_group.id = {ids_sql([args.ad_group_id])} AND ad_group_ad.status = 'ENABLED' "
        "AND ad_group_ad.ad.type = 'RESPONSIVE_SEARCH_AD'")]
    print(f"{group['name']}: zapnutých RSA dnes {len(live)} ({', '.join(live) or 'žiadna'}); nová reklama "
          f"{'zapnutá' if args.enabled else 'pozastavená'}, cieľ {args.final_url}")
    _print_texts(ad)
    if args.enabled and len(live) + 1 > RSA_PER_GROUP:
        raise Stop(f"Skupina má {len(live)} zapnutých RSA, Google dovolí {RSA_PER_GROUP}. Založ novú pozastavenú "
                   f"(bez --enabled) a staršiu pozastav cez frontu.")
    if args.enabled and live:
        print("  UPOZORNENIE: dve zapnuté RSA v skupine si delia zobrazenia a nie sú test; cieľom je jedna RSA na skupinu.")
    run.execute([_new_rsa(run, group["rn"], ad, args.final_url, not args.enabled)])
    if not run.apply and not args.enabled:
        print("Po zápise reklamu zapni cez frontu (pending_changes.py add stav --level ad --status ENABLED); "
              "starú pozastav, až keď je nová schválená a zobrazuje sa.")
    return 0


# ---------- príkazový riadok ----------

def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Hotové operácie zápisu do Google Ads (náhľad je predvolený)")
    sub = ap.add_subparsers(dest="op", required=True)

    def base(name: str, func, levels: str = "cg") -> argparse.ArgumentParser:
        p = sub.add_parser(name)
        p.set_defaults(func=func)
        p.add_argument("--client", required=True)
        p.add_argument("--customer-id")
        p.add_argument("--login-customer-id")
        p.add_argument("--why", help="dôvod zmeny (ide do logu zápisov)")
        p.add_argument("--apply", action="store_true", help="zapísať; bez neho len náhľad")
        p.add_argument("--no-label", action="store_true", help="bez dátumového štítku na zmenených kampaniach")
        if "a" in levels:
            p.add_argument("--account", action="store_true", help="úroveň celého účtu")
        if "c" in levels:
            p.add_argument("--campaign-id", action="append")
        if "g" in levels:
            p.add_argument("--ad-group-id", action="append")
        return p

    p = base("umiestnenia", op_umiestnenia, "ac")
    for flag in ("--url", "--app", "--youtube-channel", "--youtube-video"):
        p.add_argument(flag, action="append")
    p.add_argument("--file")
    p.add_argument("--list", help="názov zdieľaného zoznamu vylúčení umiestnení")

    p = base("publika", op_publika)
    p.add_argument("--user-list", action="append")
    p.add_argument("--user-interest", action="append")
    p.add_argument("--set-observation", action="store_true")

    p = base("rezim-publik", op_rezim_publik)
    p.add_argument("--mode", required=True, choices=["pozorovanie", "cielenie"])

    p = base("popisky", op_popisky, "acg")
    p.add_argument("--text", action="append")
    p.add_argument("--file")
    p.add_argument("--start")
    p.add_argument("--end")

    p = base("podstranky", op_podstranky, "acg")
    p.add_argument("--link", action="append")
    p.add_argument("--file")
    p.add_argument("--start")
    p.add_argument("--end")

    p = base("uryvky", op_uryvky, "acg")
    p.add_argument("--header", required=True)
    p.add_argument("--value", action="append")

    p = base("rozvrh", op_rozvrh, "c")
    p.add_argument("--days")
    p.add_argument("--from", dest="time_from")
    p.add_argument("--to", dest="time_to")
    p.add_argument("--replace", action="store_true")
    p.add_argument("--clear", action="store_true")

    p = base("dg-kanaly", op_dg_kanaly)
    p.add_argument("--on", action="append")
    p.add_argument("--off", action="append")

    p = base("page-feed", op_page_feed)
    p.add_argument("--name", required=True, help="názov zoznamu stránok")
    p.add_argument("--page", action="append", help="adresa|štítok,štítok")
    p.add_argument("--file")
    p.add_argument("--label", action="append", help="štítok stránok povolených na skupine (s --ad-group-id)")

    p = base("ai-max", op_ai_max, "c")
    p.add_argument("--on", action="store_true", help="zapnúť AI Max (rozširovanie dopytov)")
    p.add_argument("--off", action="store_true", help="vypnúť AI Max aj s textami a rozšírením URL")
    p.add_argument("--texts", choices=["on", "off"])
    p.add_argument("--url-expansion", choices=["on", "off"])
    p.add_argument("--group-off", action="append", help="ID skupiny, v ktorej rozširovanie dopytov vypnúť")
    p.add_argument("--group-on", action="append", help="ID skupiny, v ktorej rozširovanie znova zapnúť")

    p = base("skupina", op_skupina, "c")
    p.add_argument("--name", help="názov novej skupiny")
    p.add_argument("--keyword", action="append", help="slovo: text, [text], \"text\" alebo text|exact/phrase/broad")
    p.add_argument("--keyword-file")
    p.add_argument("--match", default="phrase", help="zhoda slov bez označenia (predvolene phrase)")
    p.add_argument("--bid", type=float, help="ponuka skupiny v mene účtu")
    p.add_argument("--enabled", action="store_true", help="založiť zapnutú (predvolene pozastavená)")
    p.add_argument("--rsa-file", help="súbor textov s reklamou pre skupinu")
    p.add_argument("--ad", help="ktorá reklama zo súboru: poradie alebo časť názvu")
    p.add_argument("--final-url")
    p.add_argument("--facts", action="append", help="ďalší podklad pre kontrolu textov")

    p = base("rsa", op_rsa, "")
    p.add_argument("--file", dest="rsa_file", required=True, help="súbor textov (markdown zo skillu alebo CSV)")
    p.add_argument("--ad", help="ktorá reklama zo súboru: poradie alebo časť názvu")
    p.add_argument("--ad-group-id", help="skupina, do ktorej pribudne nová reklama")
    p.add_argument("--ad-id", help="existujúca reklama, ktorej texty sa upravia na mieste")
    p.add_argument("--final-url")
    p.add_argument("--enabled", action="store_true", help="novú reklamu založiť zapnutú (predvolene pozastavená)")
    p.add_argument("--facts", action="append", help="ďalší podklad pre kontrolu textov")

    p = base("strom", op_strom, "")
    p.add_argument("--ad-group-id", help="skupina Shoppingu")
    p.add_argument("--asset-group-id", help="skupina podkladov PMax")
    p.add_argument("--node", help="ID uzla z výpisu (predvolene koreň)")
    p.add_argument("--by", help="rozmer nových jednotiek: id, brand, typ, label0 až label4")
    p.add_argument("--level", type=int, help="úroveň typu produktu, keď sa nedá odvodiť z vetvy")
    p.add_argument("--include", action="append", help="hodnota, ktorú zahrnúť")
    p.add_argument("--exclude", action="append", help="hodnota, ktorú vylúčiť")
    p.add_argument("--include-file")
    p.add_argument("--exclude-file")
    p.add_argument("--flip", action="store_true", help="otočiť jednotku (zahrnutá ↔ vylúčená)")
    p.add_argument("--bid", type=float, help="ponuka zahrnutej jednotky v mene účtu (len Shopping)")
    p.add_argument("--replace", action="store_true", help="povoliť odstránenie pôvodného uzla (po schválení)")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    del RUNS[:]
    try:
        return args.func(args)
    except Stop as stop:
        if any(r.written for r in RUNS):
            print(f"ZÁPIS PREBEHOL, krok po ňom sa zastavil: {stop}\n{AFTER_WRITE}")
            return 1
        print(f"ZASTAVENÉ, nič neodoslané: {stop}")
        return 1
    except Exception as exc:
        google = type(exc).__name__ == "GoogleAdsException"
        if any(r.written for r in RUNS):                      # účet je zmenený: chyba je z kroku po zápise
            print(f"ZÁPIS PREBEHOL, krok po ňom zlyhal ({type(exc).__name__}):")
            for line in (google_errors(exc) if google else [str(exc)[:300]]):
                print(f"  - {line}")
            print(AFTER_WRITE)
            return 1
        if not google:
            raise
        print("GOOGLE ZMENU ODMIETOL, nič nezapísané:")      # požiadavka je jedna, prejde celá alebo nič
        for line in google_errors(exc):
            print(f"  - {line}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
