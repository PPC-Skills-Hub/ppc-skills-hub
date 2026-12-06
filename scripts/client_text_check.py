#!/usr/bin/env python3
"""
Kontrola textu pre klienta pred odovzdaním (komentár k reportu, klientsky výstup weekly checku)
==============================================================================================

ÚČEL
    Strojovo overí pravidlá klientskych textov z CLAUDE.md („Reporty a texty pre klienta bez nástrojov“, „V reportingu
    brand, nie značka“) a z playbooku `operations/playbooks/mesacny-komentar-skill.md` („Pravidlá textu“), ktoré sa
    dovtedy kontrolovali len odhadom. Hlavná kontrola: každé číslo v texte musí byť v zdrojoch (výstup
    `monthly_report.py`, report klienta, rozpočet z registra…). Jedno nesprávne číslo a klient prestane veriť zvyšku.

    FAIL (pred odoslaním opraviť):
      - číslo, ktoré v žiadnom zdroji z --numbers nie je (po zaokrúhlení na zobrazené miesta; pri „približne“,
        „takmer“, „vyše“… stačí do 10 %). Dátumy, roky, časy, poradové čísla, ID a čísla do 10 bez jednotky
        sa nekontrolujú (zhodu by našli náhodou).
      - nástroje: Claude, Anthropic, Codex, API, MCP, GAQL, skript, Python (zdroj dát = „reklamné účty
        Google Ads a Meta Ads“); domény ako zdroj návštev (claude.ai, chatgpt.com) sú v poriadku
      - „značka“ v akomkoľvek tvare (v reportingu „brand“, používateľ 21. 10. 2026)
      - sebaobviňujúce slová a nadpisy: omylom, nedopatrením, našou chybou, zabudli, prehliadli, nerovnomerne,
        privysoký, „Čo nefungovalo“ (CLAUDE.md: odchýlka ako riadená úprava)
      - interné kódy a verdikty skriptov (CONV_DROP, TARGET_ROAS, PREVERIŤ, UVOĽNIŤ CIEĽ, PRAH SPLNENÝ…)
      - e-mailová adresa (žiadne mená ani e-maily z histórie zmien)
    WARN: skratka (CTR, CPC, CPA, ROAS, CPM, QS…) bez vysvetlenia pri prvom výskyte, interný názov kampane
          (`s_lead_maxclicks_sk_…`), text dlhší ako --max-words.
    INFO: počet slov, počet skontrolovaných a preskočených čísel, miesta [overiť], ktoré ostali v texte.

    Kontroluje sa len text pre klienta: úvod pre používateľa pred prvou čiarou `---` a sekcia „Interné poznámky“
    sa preskočia (tvar súboru z playbooku). `--section` zúži kontrolu na jednu sekciu (napr. „Google Ads“ v súbore,
    kde je aj Meta časť od kolegu), `--whole` skontroluje celý súbor. Bloky [overiť …] sa nekontrolujú.

    Skript len číta zadané súbory. Čistý beh potvrdí čísla a pravidlá, nie že príbeh textu je správny.

POUŽITIE
    .venv/bin/python scripts/monthly_report.py --client klimaservis --month 2026-10 --monthly-budget 850 \\
        > /tmp/klimaservis-2026-10.txt
    python3 scripts/client_text_check.py clients/klimaservis/reporty/2026-10_komentare-k-reportu.md \\
        --numbers /tmp/klimaservis-2026-10.txt --numbers clients/klimaservis/brief.md

    --numbers    súbor so zdrojovými číslami (výstup skriptu, PDF reportu z Data Studia cez pdftotext, rozpočet,
                 návrh kampane); opakovateľné
    --allow      číslo, ktoré smie byť v texte bez zdroja (telefón, číslo z e-mailu klienta); opakovateľné
    --section    kontrolovať len sekciu s nadpisom, ktorý obsahuje tento text
    --whole      kontrolovať celý súbor
    --max-words  WARN nad týmto počtom slov (playbook: ako predošlý komentár, bez predlohy 300–500)

    Exit kód 1 pri aspoň jednom FAIL, inak 0.
"""
from __future__ import annotations

import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

from text_checks import Sources, find_numbers, fold, is_hedged, number_matches, source_values   # rovnaký priečinok

SMALL_INT = 10              # celé čísla do 10 bez jednotky sa nekontrolujú (zhodu by našli v zdroji náhodou)

# (vzor na texte bez diakritiky, čo s tým) — FAIL
TOOLS = [
    # Doména (claude.ai) je zdroj návštev v GA4, nie nástroj; ChatGPT nepoužívame, v texte býva len ako zdroj návštev.
    (r"\bclaude\b(?!\.ai)", "Claude"), (r"\banthropic\b", "Anthropic"), (r"\bcodex\b", "Codex"), (r"\bapi\b", "API"), (r"\bmcp\b", "MCP"), (r"\bgaql\b", "GAQL"),
    (r"\bskript\w*", "skript"), (r"\bpython\w*", "Python"),
]
BRAND_RE = re.compile(r"\bznac(?:k|ie|ke|ku|kou|iek|kam|kach|kami|ky)\w*")
BRAND_EXCEPT: tuple[str, ...] = ()    # výnimky (začiatok textu bez diakritiky), ak ich používateľ povie
SELF_BLAME = [
    (r"\bomylom\b", "omylom"), (r"\bnedopatren\w*", "nedopatrením"), (r"\bnasou chybou\b|\bnasa chyba\b", "naša chyba"),
    (r"\bchybou\b", "chybou"), (r"\bzabudli\b|\bzabudol\b|\bzabudla\b", "zabudli"),
    (r"\bprehliadli\b|\bprehliadol\b", "prehliadli"), (r"\bnerovnomern\w*", "nerovnomerne"),
    (r"\bprivysok\w*|\bprinizk\w*", "privysoký / prinízky"), (r"\bco nefungovalo\b", "„Čo nefungovalo“ (nadpis "
                                                                                      "„Kde vidíme priestor na zlepšenie“)"),
]
VERDICTS = ["PREVERIŤ", "ZVÝŠIŤ ROZPOČET", "ROZPOČET NEPRIDÁVAŤ", "UVOĽNIŤ CIEĽ", "ZVÝŠIŤ CIEĽ", "ČAKAŤ",
            "PRAH SPLNENÝ", "NEPLATÍ", "KRITICKÉ", "ZMENA MERANIA", "JEDEN DEŇ", "V PÁSME"]
CODE_RE = re.compile(r"\b[A-Z][A-Z0-9]+(?:_[A-Z0-9]+)+\b")
CAMPAIGN_RE = re.compile(r"\b[a-z]{1,6}_[a-z0-9]+_[a-z0-9_-]+\b")
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
ABBREVIATIONS = ["CTR", "CPC", "CPA", "CPM", "CVR", "ROAS", "tROAS", "tCPA", "QS", "AOV", "KPI", "LP", "PNO"]
VERIFY_RE = re.compile(r"\[\s*overi[tť][^\]]*\]", re.I)


def read_source(path: Path) -> str:
    """Text zdroja; PDF (report z Data Studia) cez `pdftotext`, ak je v systéme."""
    if path.suffix.lower() == ".pdf":
        tool = shutil.which("pdftotext")
        if not tool:
            sys.exit(f"{path}: na čítanie PDF chýba pdftotext (brew install poppler); vlož čísla ako text.")
        return subprocess.run([tool, "-layout", str(path), "-"], capture_output=True, text=True, check=True).stdout
    return path.read_text(encoding="utf-8", errors="replace")


def client_part(text: str, section: str | None, whole: bool) -> str:
    """Text pre klienta: bez úvodu pre používateľa (pred prvou čiarou ---) a bez sekcie Interné poznámky."""
    lines = text.splitlines()
    if section:
        out, level = [], None
        for ln in lines:
            m = re.match(r"(#+)\s+(.*)", ln)
            if m and level is not None and len(m.group(1)) <= level:
                break
            if m and level is None and fold(section) in fold(m.group(2)):
                level = len(m.group(1))
            if level is not None:
                out.append(ln)
        lines = out
    elif not whole:
        first_rule = next((i for i, ln in enumerate(lines[:30]) if ln.strip() == "---"), None)
        if first_rule is not None:
            lines = lines[first_rule + 1:]
    if not whole:
        cut = next((i for i, ln in enumerate(lines)
                    if re.match(r"#+\s+.*intern\w* poznamk", fold(ln))), None)
        if cut is not None:
            lines = lines[:cut]
    return "\n".join(lines)


def sentence_at(text: str, start: int, end: int) -> str:
    """Úryvok okolo nálezu (na jeden riadok výpisu)."""
    a = max(0, start - 45)
    b = min(len(text), end + 45)
    return ("…" if a else "") + re.sub(r"\s+", " ", text[a:b]).strip() + ("…" if b < len(text) else "")


def check(text: str, sources: set[float], allow: set[float], max_words: int | None) -> list[tuple[str, str]]:
    res: list[tuple[str, str]] = []
    plain = text.replace("**", "").replace("__", "")
    verify = VERIFY_RE.findall(plain)
    body = VERIFY_RE.sub(lambda m: " " * len(m.group(0)), plain)
    folded = fold(body)

    # Čísla oproti zdrojom
    checked = skipped = 0
    for n in find_numbers(body):
        if not n.unit and n.scale == 1 and n.decimals == 0 and n.value <= SMALL_INT:
            skipped += 1
            continue
        checked += 1
        if any(abs(n.value * n.scale - a) < 1e-6 for a in allow):
            continue
        if not number_matches(n, sources, hedged=is_hedged(body, n.start)):
            res.append(("FAIL", f"číslo „{n.raw}“ nie je v zdrojoch: {sentence_at(body, n.start, n.end)}"))
    res.append(("INFO", f"čísla: {checked} skontrolovaných, {skipped} preskočených (do {SMALL_INT} bez jednotky); "
                        f"dátumy, roky, časy a poradové čísla sa nekontrolujú."))

    # Slová
    for pattern, name in TOOLS:
        for m in re.finditer(pattern, folded):
            res.append(("FAIL", f"nástroj v texte pre klienta ({name}); zdroj dát = „reklamné účty Google Ads a "
                                f"Meta Ads“: {sentence_at(body, m.start(), m.end())}"))
    for m in BRAND_RE.finditer(folded):
        if not folded[m.start():].startswith(BRAND_EXCEPT):
            res.append(("FAIL", f"„{body[m.start():m.end()]}“ → v reportingu „brand“ (brandová kampaň, brandové "
                                f"vyhľadávania, brand konkurenta): {sentence_at(body, m.start(), m.end())}"))
    for pattern, name in SELF_BLAME:
        for m in re.finditer(pattern, folded):
            res.append(("FAIL", f"sebaobviňujúce slovo ({name}); odchýlku podaj ako riadenú úpravu a čo s ňou "
                                f"robíme: {sentence_at(body, m.start(), m.end())}"))
    for v in VERDICTS:
        for m in re.finditer(r"(?<!\w)" + re.escape(v) + r"(?!\w)", body):
            res.append(("FAIL", f"interný verdikt „{v}“, preformuluj: {sentence_at(body, m.start(), m.end())}"))
    for m in CODE_RE.finditer(body):
        res.append(("FAIL", f"interný kód „{m.group(0)}“: {sentence_at(body, m.start(), m.end())}"))
    for m in EMAIL_RE.finditer(body):
        res.append(("FAIL", f"e-mailová adresa v texte pre klienta: {m.group(0)}"))
    for m in CAMPAIGN_RE.finditer(body):
        res.append(("WARN", f"interný názov kampane „{m.group(0)}“; klientovi popisný názov: "
                            f"{sentence_at(body, m.start(), m.end())}"))

    # Skratky: pri prvom výskyte vysvetlené („miera prekliku (CTR)“ alebo „CTR (miera prekliku)“)
    for ab in ABBREVIATIONS:
        m = re.search(r"(?<![\w-])" + re.escape(ab) + r"(?![\w-])", body)
        if not m:
            continue
        opened = body[:m.start()].rstrip().endswith("(")          # „(ROAS, hodnota nákupov…)“, „miera prekliku (CTR)“
        after = body[m.end():].lstrip().startswith("(")            # „CTR (miera prekliku)“
        if not (opened or after):
            res.append(("WARN", f"skratka {ab} bez vysvetlenia pri prvom výskyte: "
                                f"{sentence_at(body, m.start(), m.end())}"))

    words = len(re.findall(r"[^\W\d_]+", re.sub(r"(?m)^#+.*$", " ", body)))
    res.append(("INFO", f"{words} slov textu pre klienta."))
    if max_words and words > max_words:
        res.append(("WARN", f"text má {words} slov, viac ako --max-words {max_words}."))
    if verify:
        res.append(("INFO", f"{len(verify)} miest [overiť] ostáva v texte; pred odoslaním vybaviť a odstrániť."))
    return res


def main() -> int:
    ap = argparse.ArgumentParser(description="Kontrola textu pre klienta pred odovzdaním (len číta).")
    ap.add_argument("file", type=Path)
    ap.add_argument("--numbers", action="append", default=[], type=Path)
    ap.add_argument("--allow", action="append", default=[])
    ap.add_argument("--section")
    ap.add_argument("--whole", action="store_true")
    ap.add_argument("--max-words", type=int)
    a = ap.parse_args()

    text = client_part(a.file.read_text(encoding="utf-8"), a.section, a.whole)
    if not text.strip():
        print("V súbore som nenašiel text pre klienta (skús --section alebo --whole).")
        return 1
    sources = Sources()
    for p in a.numbers:
        sources.merge(source_values(read_source(p.expanduser())))
    allow = source_values(" ".join(a.allow))

    print(f"Text: {a.file}" + (f", sekcia „{a.section}“" if a.section else "")
          + f"\nZdroje čísel: {', '.join(map(str, a.numbers)) if a.numbers else 'žiadne'}")
    res = check(text, sources, allow, a.max_words)
    if not a.numbers:
        res = [r for r in res if not r[1].startswith("číslo „")]
        res.append(("WARN", "bez --numbers sa čísla neoverili; zadaj výstup monthly_report.py a ďalšie zdroje."))
    order = ("FAIL", "WARN", "INFO")
    for level, msg in sorted(res, key=lambda r: order.index(r[0])):
        print(f"{level:<5} {msg}")
    fails = sum(1 for r in res if r[0] == "FAIL")
    warns = sum(1 for r in res if r[0] == "WARN")
    print(f"\nKontrola: {fails} FAIL, {warns} WARN." + (" Opraviť všetky FAIL a spustiť znova." if fails else ""))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
