#!/usr/bin/env python3
"""
E-mailové upozornenia dennej kontroly
=====================================

ÚČEL
    Pošle e-mail, keď denná kontrola (scripts/daily_check.py) nájde nález od nastavenej závažnosti
    (predvolene len KRITICKÉ) alebo keď sa nepodarilo skontrolovať žiadny účet (stav behu NEÚSPEŠNÝ).
    macOS notifikácia zostáva; e-mail je pre prípady, keď notifikáciu nikto nevidí.

    Rovnaký nález sa neposiela každý deň: prvý raz, keď sa objaví, a znova až po repeat_after_days
    dňoch, ak stále trvá. Čo sa poslalo, je v operations/daily-check/email-stav.json (neverzionuje sa).
    Nález, ktorý zmizne na viac ako GRACE_DAYS dní a vráti sa, sa berie ako nový.

NASTAVENIE
    1. Odosielací Gmail s dvojstupňovým overením, heslo aplikácie z myaccount.google.com/apppasswords.
    2. Do ~/.zshrc (launchd wrapper načítava riadky export DAILY_CHECK_*):
           export DAILY_CHECK_SMTP_USER="odosielatel@gmail.com"
           export DAILY_CHECK_SMTP_PASSWORD="xxxx xxxx xxxx xxxx"
    3. V operations/daily-check-config.json blok "email" (adresáti, prah, opakovanie).
    Overenie: python3 scripts/daily_check.py --test-email

    Odosiela len štandardný beh (všetky účty za včerajšok), ručné a historické behy nie.
    Chýbajúce heslo alebo zlyhané odoslanie dennú kontrolu nezastaví; zapíše sa do logu a príde
    macOS notifikácia. Neodoslaný nález sa skúsi poslať znova pri ďalšom behu.
"""

from __future__ import annotations

import json
import os
import smtplib
import ssl
import sys
from datetime import date
from email.message import EmailMessage
from pathlib import Path

SEVERITY_ORDER = {"KRITICKÉ": 0, "VYSOKÉ": 1, "STREDNÉ": 2, "INFO": 3}

# Nález, ktorý chýbal najviac toľko dní (napr. jeden čiastočný beh), sa po návrate berie ako pokračujúci.
GRACE_DAYS = 2

SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 465

DEFAULTS = {"to": [], "min_severity": "KRITICKÉ", "on_failed_run": True, "repeat_after_days": 3}


def email_config(config: dict) -> dict:
    """Blok "email" z daily-check-config.json doplnený o predvolené hodnoty."""
    cfg = dict(DEFAULTS)
    cfg.update({k: v for k, v in config.get("email", {}).items() if not k.startswith("_")})
    return cfg


def select_items(per_account: list[tuple[dict, list]], min_severity: str,
                 failed_run: bool, on_failed_run: bool, failures: list[str]) -> list[dict]:
    """Nálezy, ktoré patria do e-mailu, ako slovníky s kľúčom na deduplikáciu.

    Kľúč je klient + typ + miesto (kampaň/účet), bez textu správy: čísla v správe sa menia každý deň,
    nález je však ten istý."""
    limit = SEVERITY_ORDER.get(min_severity, 0)
    items = []
    for account, alerts in per_account:
        for a in alerts:
            if SEVERITY_ORDER.get(a.severity, 9) <= limit:
                items.append({
                    "key": f"{account['client']}|{a.kind}|{a.scope}",
                    "account": account["name"],
                    "severity": a.severity,
                    "kind": a.kind,
                    "scope": a.scope,
                    "message": a.message,
                })
    if failed_run and on_failed_run:
        items.append({
            "key": "_beh|NEÚSPEŠNÝ",
            "account": "Denná kontrola",
            "severity": "KRITICKÉ",
            "kind": "RUN_FAILED",
            "scope": "všetky účty",
            "message": "Nepodarilo sa skontrolovať žiadny účet. " + " ".join(_plain(f) for f in failures[:3]),
        })
    items.sort(key=lambda i: SEVERITY_ORDER.get(i["severity"], 9))
    return items


def plan(items: list[dict], state: dict, today: date, repeat_after_days: int) -> tuple[list[dict], dict]:
    """Rozhodne, čo poslať, a vráti nový stav.

    Vracia (to_send, new_state). Každá položka v to_send má navyše "since" (deň, odkedy nález trvá)
    a "new" (True = objavil sa dnes). Stav sa má uložiť len vtedy, keď sa e-mail odoslal alebo nebolo
    čo posielať; po zlyhanom odoslaní ostáva starý, aby sa nález poslal znova."""
    new_state: dict = {}
    to_send: list[dict] = []
    for item in items:
        prev = state.get(item["key"])
        continuing = bool(prev) and (today - date.fromisoformat(prev["last_seen"])).days <= GRACE_DAYS
        first = prev["first"] if continuing else today.isoformat()
        last_sent = prev.get("last_sent") if continuing else None
        due = last_sent is None or (today - date.fromisoformat(last_sent)).days >= repeat_after_days
        if due:
            to_send.append({**item, "since": first, "new": not continuing})
            last_sent = today.isoformat()
        new_state[item["key"]] = {"first": first, "last_seen": today.isoformat(), "last_sent": last_sent}
    # Nálezy, ktoré dnes nie sú, chvíľu podržíme (čiastočný beh, výkyv), potom zabudneme.
    for key, prev in state.items():
        if key not in new_state and (today - date.fromisoformat(prev["last_seen"])).days <= GRACE_DAYS:
            new_state[key] = prev
    return to_send, new_state


def _plain(text: str) -> str:
    """Markdown z reportu na čistý text do e-mailu."""
    return text.replace("**", "").replace("`", "").lstrip("- ").strip()


def _d(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day}. {d.month}."


def compose(to_send: list[dict], target_day: date, run_status: str, checked: int, total: int,
            other_counts: dict, failures: list[str], report_path: Path) -> tuple[str, str]:
    """Predmet a text e-mailu."""
    accounts: list[str] = []
    for i in to_send:
        if i["account"] not in accounts:
            accounts.append(i["account"])
    n = len(to_send)
    word = "kritický" if n == 1 else ("kritické" if 2 <= n <= 4 else "kritických")
    if all(i["kind"] == "RUN_FAILED" for i in to_send):
        subject = f"⛔ Google Ads: denná kontrola {target_day.day}. {target_day.month}. zlyhala"
    else:
        names = ", ".join(accounts[:3]) + (f" a ďalší {len(accounts) - 3}" if len(accounts) > 3 else "")
        subject = f"⛔ Google Ads: {n} {word} – {names}"

    lines = [
        f"Denná kontrola Google Ads za {target_day.day}. {target_day.month}. {target_day.year}",
        f"Stav behu: {run_status}, skontrolované {checked} z {total} účtov",
        "",
    ]
    for i in to_send:
        when = "nové" if i["new"] else f"trvá od {_d(i['since'])}"
        where = "" if i["scope"] in ("účet", "všetky účty") else f" · {i['scope']}"
        lines += [f"• {i['account']} – {i['kind']}{where} ({when})", f"  {i['message']}", ""]
    rest = []
    if other_counts.get("critical_old"):
        rest.append(f"kritické už nahlásené skôr: {other_counts['critical_old']}")
    if other_counts.get("high"):
        rest.append(f"vysoké: {other_counts['high']}")
    if other_counts.get("other"):
        rest.append(f"ostatné: {other_counts['other']}")
    if rest:
        lines += ["Ďalšie nálezy v reporte – " + ", ".join(rest) + ".", ""]
    if failures and run_status != "NEÚSPEŠNÝ":
        lines += ["Neskontrolované účty (bez nálezov neznamená v poriadku):"]
        lines += [f"  {_plain(f)}" for f in failures] + [""]
    lines += [f"Report: {report_path}", "",
              "Rovnaký nález sa znova pošle, len ak trvá aj po niekoľkých dňoch. Skript účty len číta."]
    return subject, "\n".join(lines)


def send(cfg: dict, subject: str, body: str) -> tuple[bool, str]:
    """Odošle e-mail cez Gmail SMTP. Vracia (úspech, popis pre log)."""
    user = os.environ.get("DAILY_CHECK_SMTP_USER", "").strip()
    password = os.environ.get("DAILY_CHECK_SMTP_PASSWORD", "").replace(" ", "").strip()
    to = [a for a in cfg.get("to", []) if a]
    if not to:
        return False, "v konfigurácii chýbajú adresáti (email.to)"
    if not user or not password:
        return False, "chýbajú premenné DAILY_CHECK_SMTP_USER / DAILY_CHECK_SMTP_PASSWORD"
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"Denná kontrola Google Ads <{user}>"
    msg["To"] = ", ".join(to)
    msg.set_content(body)
    try:
        with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, context=ssl.create_default_context(), timeout=30) as s:
            s.login(user, password)
            s.send_message(msg)
    except Exception as exc:
        return False, f"{type(exc).__name__} — {str(exc)[:200]}"
    return True, f"odoslané na {', '.join(to)}: {subject}"


def load_state(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_state(path: Path, state: dict) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def log(text: str) -> None:
    print(f"[email] {text}", file=sys.stderr)
