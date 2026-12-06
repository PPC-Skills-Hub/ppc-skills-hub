#!/usr/bin/env python3
"""
Export markdown reportu do PDF (backing pre command /export-pdf).

Účel:
    Klientské reporty (audit, weekly check, analýzy) sú v markdowne s tabuľkami,
    zoznamami a slovenskou/českou/maďarskou diakritikou. Štandardné PDF písma
    (Helvetica) diakritiku ako č, ľ, ť, ő nepoznajú, preto sa používa systémové
    TTF písmo Arial z macOS.

Podporované prvky:
    nadpisy #–####, odseky, odrážky a číslované zoznamy (aj vnorené), tabuľky,
    bloky kódu ```, citácie >, oddeľovače ---, inline **tučné**, *kurzíva*,
    `kód` a [odkazy](url). Emoji, ktoré písmo nemá, sa nahradia textom alebo vynechajú.

Použitie:
    python3 scripts/export_pdf.py clients/notebookbazar/reports/2026-09-21_notebookbazar_ppc-audit.md
    python3 scripts/export_pdf.py <vstup.md> --out <vystup.pdf>
"""

import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)
import argparse
import re
import sys
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    HRFlowable, KeepTogether, ListFlowable, ListItem, Paragraph,
    Preformatted, SimpleDocTemplate, Spacer, Table, TableStyle,
)

FONT_DIR = Path("/System/Library/Fonts/Supplemental")
FONTS = {
    "Body": "Arial.ttf",
    "Body-Bold": "Arial Bold.ttf",
    "Body-Italic": "Arial Italic.ttf",
    "Body-BoldItalic": "Arial Bold Italic.ttf",
}
MONO = ("Mono", "Courier New.ttf")  # TTF verzia Courieru — má diakritiku (názvy kampaní v `kóde`)

# Emoji bežné v našich reportoch → textová náhrada (Arial ich nevie vykresliť).
EMOJI_MAP = {
    "✅": "[OK]", "⚠️": "[!]", "⚠": "[!]", "⛔": "[STOP]", "❌": "[X]",
    "🔴": "[P0]", "🟠": "[P1]", "🟡": "[P2]", "🟢": "[OK]", "⏳": "", "🇸🇰": "SK",
    "🇨🇿": "CZ", "🇭🇺": "HU", "📈": "", "📉": "", "💡": "", "👉": "->", "→": "->",
}


def register_fonts() -> None:
    for name, file in FONTS.items():
        pdfmetrics.registerFont(TTFont(name, str(FONT_DIR / file)))
    pdfmetrics.registerFont(TTFont(MONO[0], str(FONT_DIR / MONO[1])))
    pdfmetrics.registerFontFamily(
        "Body", normal="Body", bold="Body-Bold",
        italic="Body-Italic", boldItalic="Body-BoldItalic",
    )


def make_styles() -> dict:
    base = dict(fontName="Body", fontSize=9.5, leading=13, alignment=TA_LEFT)
    return {
        "h1": ParagraphStyle("h1", **{**base, "fontName": "Body-Bold", "fontSize": 17, "leading": 21, "spaceBefore": 4, "spaceAfter": 6}),
        "h2": ParagraphStyle("h2", **{**base, "fontName": "Body-Bold", "fontSize": 13.5, "leading": 17, "spaceBefore": 10, "spaceAfter": 4}),
        "h3": ParagraphStyle("h3", **{**base, "fontName": "Body-Bold", "fontSize": 11.5, "leading": 15, "spaceBefore": 8, "spaceAfter": 3}),
        "h4": ParagraphStyle("h4", **{**base, "fontName": "Body-Bold", "fontSize": 10, "leading": 13, "spaceBefore": 6, "spaceAfter": 2}),
        "body": ParagraphStyle("body", **{**base, "spaceAfter": 4}),
        "quote": ParagraphStyle("quote", **{**base, "leftIndent": 8, "textColor": colors.HexColor("#444444"),
                                           "backColor": colors.HexColor("#f3f5f8"), "borderPadding": (4, 6, 4, 6),
                                           "spaceBefore": 4, "spaceAfter": 6}),
        "cell": ParagraphStyle("cell", **{**base, "fontSize": 8, "leading": 10}),
        "cellh": ParagraphStyle("cellh", **{**base, "fontName": "Body-Bold", "fontSize": 8, "leading": 10}),
        "code": ParagraphStyle("code", fontName=MONO[0], fontSize=7.5, leading=9.5,
                               backColor=colors.HexColor("#f5f5f5"), borderPadding=4,
                               spaceBefore=3, spaceAfter=6),
    }


def clean_emoji(text: str) -> str:
    for k, v in EMOJI_MAP.items():
        text = text.replace(k, v)
    text = text.replace("️", "")
    # zvyšné znaky mimo BMP (emoji) Arial nemá → vynechať
    return "".join(ch for ch in text if ord(ch) < 0x10000)


def inline(text: str) -> str:
    """Markdown inline → reportlab mini-markup (s escapovaním &, <, >)."""
    text = clean_emoji(text)
    codes = []

    def keep_code(m):
        codes.append(m.group(1))
        return f"\x00{len(codes) - 1}\x00"

    text = re.sub(r"`([^`]+)`", keep_code, text)
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    # klikateľné sú len externé odkazy; relatívne cesty a #kotvy ostanú ako text
    text = re.sub(r"\[([^\]]+)\]\(((?:https?|mailto):[^)\s]+)\)", r'<link href="\2" color="#1a56db">\1</link>', text)
    text = re.sub(r"\[([^\]]+)\]\([^)\s]+\)", r"\1", text)
    text = re.sub(r"\*\*\*(.+?)\*\*\*", r"<b><i>\1</i></b>", text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"__(.+?)__", r"<b>\1</b>", text)
    text = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", text)
    text = re.sub(r"~~(.+?)~~", r"<strike>\1</strike>", text)

    def put_code(m):
        c = codes[int(m.group(1))].replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        return f'<font face="{MONO[0]}" size="8" backColor="#f0f0f0">{c}</font>'

    return re.sub(r"\x00(\d+)\x00", put_code, text)


def split_row(line: str) -> list:
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|"):
        line = line[:-1]
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line)]


def build_table(rows: list, styles: dict, width: float) -> Table:
    header, body = rows[0], rows[1:]
    ncols = max(len(r) for r in rows)
    data = [[Paragraph(inline(c), styles["cellh"]) for c in header + [""] * (ncols - len(header))]]
    for r in body:
        data.append([Paragraph(inline(c), styles["cell"]) for c in r + [""] * (ncols - len(r))])
    # šírky stĺpcov podľa dĺžky obsahu (s minimom), spolu = šírka stránky
    lens = [max(6, min(60, max(len(r[i]) if i < len(r) else 0 for r in rows))) for i in range(ncols)]
    total = sum(lens)
    col_w = [width * l / total for l in lens]
    t = Table(data, colWidths=col_w, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8edf3")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#c5ccd6")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#fafbfc")]),
    ]))
    return t


LIST_RE = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$")


def build_list(items: list, styles: dict):
    """items = [(indent, ordered, text)] → vnorený ListFlowable."""
    def build(idx, level_indent):
        flow, ordered = [], items[idx][1]
        while idx < len(items):
            ind, ordd, text = items[idx]
            if ind < level_indent:
                break
            if ind > level_indent:
                sub, idx = build(idx, ind)
                if flow:
                    flow[-1] = ListItem([flow[-1]._flowables[0], sub], leftIndent=12)
                else:
                    flow.append(ListItem(sub, leftIndent=12))
                continue
            flow.append(ListItem(Paragraph(inline(text), styles["body"]), leftIndent=12))
            idx += 1
        lf = ListFlowable(flow, bulletType="1" if ordered else "bullet",
                          start="1" if ordered else "•", leftIndent=12,
                          bulletFormat="%s." if ordered else None,
                          bulletFontName="Body", bulletFontSize=9)
        return lf, idx

    return build(0, items[0][0])[0]


def convert(md_path: Path, pdf_path: Path) -> None:
    register_fonts()
    styles = make_styles()
    doc = SimpleDocTemplate(str(pdf_path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=18 * mm, bottomMargin=18 * mm, title=md_path.stem)
    width = doc.width
    lines = md_path.read_text(encoding="utf-8").splitlines()
    story, para, i = [], [], 0

    def flush_para():
        if para:
            story.append(Paragraph(inline(" ".join(para)), styles["body"]))
            para.clear()

    while i < len(lines):
        raw = lines[i]
        line = raw.rstrip()
        s = line.strip()

        if s.startswith("```"):                      # blok kódu
            flush_para()
            buf, i = [], i + 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                buf.append(lines[i])
                i += 1
            story.append(Preformatted(clean_emoji("\n".join(buf)), styles["code"]))
            i += 1
            continue

        if s.startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|?\s*:?-{2,}", lines[i + 1]):
            flush_para()                             # tabuľka
            rows = [split_row(line)]
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(split_row(lines[i]))
                i += 1
            story.append(build_table(rows, styles, width))
            story.append(Spacer(1, 6))
            continue

        m = re.match(r"^(#{1,6})\s+(.*)$", s)
        if m:                                        # nadpis
            flush_para()
            level = min(len(m.group(1)), 4)
            p = Paragraph(inline(m.group(2)), styles[f"h{level}"])
            if level == 1:
                story.append(KeepTogether([p, HRFlowable(width="100%", thickness=1, color=colors.grey, spaceAfter=6)]))
            else:
                story.append(p)
            i += 1
            continue

        if re.match(r"^(-{3,}|\*{3,}|_{3,})$", s):   # oddeľovač
            flush_para()
            story.append(HRFlowable(width="100%", thickness=0.5, color=colors.lightgrey, spaceBefore=4, spaceAfter=4))
            i += 1
            continue

        if s.startswith(">"):                        # citácia
            flush_para()
            buf = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                buf.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            html = "<br/>".join(inline(b) for b in buf if b.strip()) or "&nbsp;"
            story.append(Paragraph(html, styles["quote"]))
            continue

        if LIST_RE.match(line):                      # zoznam
            flush_para()
            items = []
            while i < len(lines):
                lm = LIST_RE.match(lines[i].rstrip())
                if lm:
                    items.append([len(lm.group(1).expandtabs(4)), lm.group(2)[0].isdigit(), lm.group(3)])
                elif lines[i].strip() and items and lines[i].startswith((" ", "\t")):
                    items[-1][2] += " " + lines[i].strip()   # pokračovanie položky
                else:
                    break
                i += 1
            story.append(build_list(items, styles))
            story.append(Spacer(1, 3))
            continue

        if not s:
            flush_para()
        else:
            para.append(s)
        i += 1

    flush_para()
    doc.build(story)


def main() -> int:
    ap = argparse.ArgumentParser(description="Export markdown reportu do PDF.")
    ap.add_argument("input", help="cesta k .md súboru (prípona .md je voliteľná)")
    ap.add_argument("--out", help="výstupný .pdf (default: vedľa vstupu)")
    args = ap.parse_args()

    src = Path(args.input)
    if src.suffix != ".md":
        src = src.with_suffix(".md")
    if not src.exists():
        print(f"Súbor neexistuje: {src}", file=sys.stderr)
        return 1
    out = Path(args.out) if args.out else src.with_suffix(".pdf")
    convert(src, out)
    print(f"PDF uložený: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
