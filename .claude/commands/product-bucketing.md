---
description: Bucketing produktov (PLATINUM/GOLD/SILVER/BRONZE) pre Shopping/PMax – analýza so spätným testom, návrh labelov, kampaní, rozpočtov a tROAS
---

Bucketing produktov pre klienta $ARGUMENTS.

1. **Identifikuj klienta.** Ak $ARGUMENTS je prázdne, opýtaj sa. Prečítaj `clients/<klient>/brief.md` (sortiment, marža,
   feed nástroj, meranie, trvalé pravidlá – napr. či je PMax povolený) a vrch `clients/<klient>/log.md` (zmeny merania!).
   Rozpočet z briefu (sekcia `Budget`); ak tam chýba, opýtaj sa.
2. **Konfigurácia:** ak klient nie je v `operations/product-bucketing-config.json`, pridaj ho (popis kľúčov je
   v `_comment`). Povinné: `customer_id`, `campaign_ids` (produktové kampane **podľa ID**; brand, novinky a ručné
   stromy nie). Podľa klienta: `login_customer_id` (iné MCC), `exclude_campaign_ids`, `conv_action` (viac primárnych
   akcií alebo zmena merania), `margin` / `target_roas`, `scope_attribute` + `scope_values` (len časť sortimentu),
   `group_by` (`id` / `model` / `attribute` – tabuľka v playbooku, sekcia 4). Ak si nie si istý zoskupením, spusti
   prvý beh s `id` a riaď sa riadkom ŽIVOTNOSŤ. **Marža po kategóriách alebo produktoch** (ak ju klient dodal):
   `margins_file` (CSV, export hárku „Marže“ alebo `id;marža`, v `clients/<klient>/inputs/`) a `margin_categories`
   (kategória → hodnoty `product_type`). Skript potom pridá alternatívu podľa marže (playbook, sekcia 5).
3. **Beh:** `python3 scripts/product_bucketing.py --client <klient> --out-dir <scratchpad>/pb`.
   Ak týždenný prehľad ukáže zlom v meraní, spusti ešte čisté okno: `--conv-action "<akcia>" --end <posledný čistý deň>`.
   Pri ďalšom cykle pridaj `--previous <CSV z minulého cyklu>` (počet presunov).
4. Prečítaj `operations/frameworks/core-ppc-reasoning.md`, `operations/playbooks/product-bucketing-skill.md`
   a `references/pmax-tactics.md` (sekcia *Product bucketing*). Vyhodnoť podľa playbooku.
5. **Výstup** do `clients/<klient>/reports/YYYY-MM-DD_<klient>_product-bucketing.md`. CSV labelov prilož len pri
   verdikte „deliť“ (do `clients/<klient>/reports/data/`).
6. **Log:** verdikt a kľúčové čísla navrch do `clients/<klient>/log.md`.

Len čítanie. Labely, supplemental feed, kampane, rozpočty ani tROAS nemeníme. Zmeny navrhni a počkaj na schválenie
(pravidlá CLAUDE.md). Denné udržiavanie labelov po zavedení: `google-ads-scripts/product-bucketing-monitor.js`
(Sheet klienta; CONFIG cez `--print-ads-config`, do konfigurácie
najprv doplň `spreadsheet_url` a `window_days` zo schválenej analýzy).
