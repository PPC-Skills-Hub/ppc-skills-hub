#!/usr/bin/env python3
"""
Rozpočet, cieľ, alebo nič (Google Ads)
======================================

ÚČEL
    Pre každú bežiacu kampaň účtu povie, či má zmysel hýbať rozpočtom, cieľom (tROAS/tCPA), alebo ničím,
    a prečo. Pravidlá sú prepisom štandardu nástroja z `operations/playbooks/bidding-strategy-selector-skill.md`
    (sekcie „Metodika škálovania“ a „Framework nastavenia cieľov“), aby rovnaké dáta dali vždy rovnaký verdikt.

    Výstup má štyri časti:
      1. VERDIKT PO KAMPANIACH podľa pravidiel nižšie.
         1b. PODIEL ZOBRAZENÍ ZA 12 TÝŽDŇOV (vyhľadávacie kampane): prvé a posledné 4 týždne, podiel aj obe straty
         vážené oprávnenými zobrazeniami. Hlási pohyb o 10+ bodov a ktorá strata ho spôsobila, vrátane výmeny
         (hodnotenie sa zlepšilo a začal brzdiť rozpočet), ktorú jednorazový pohľad neukáže.
         1c. STROP CPC (Search a Shopping): strop oproti priemernému CPC za 90 dní a pásmu 2–4× z
         references/bidding-tactics.md. Označí príliš tesný, bez účinku, chýbajúci tam, kde ho štandard vyžaduje
         (Max. kliknutia, brand na podiel zobrazení), a pri tROAS/tCPA bez stropu navrhne hygienický strop 3×.
         Search na portfóliu Max. konverzií/hodnoty bez cieľa: strop NEPLATÍ (Google ho tam ignoruje).
         Stĺpec „Hraničné CPC“: najvyššia cena za klik, pri ktorej kampaň ešte nie je v strate. E-shop s maržou:
         hodnota konverzií ÷ kliky ÷ DPH × marža (to isté ako hodnota konverzie bez DPH × marža × miera konverzie).
         Lead gen s `--goal-cpa`: cieľová cena za konverziu × miera konverzie. Z tvrdých konverzií za 90 dní;
         pod 30 konverziami s intervalom, pod 5 „málo dát“. Strop nad hraničným CPC dostane poznámku.
      2. ČO BY ZMENA PRINIESLA (prevodový pomer) z dvoch zdrojov vedľa seba:
         a) simulácie Googlu (`campaign_simulation`): odozva na +20 % rozpočtu alebo −10 % cieľa. Google ich
            počíta len pre časť kampaní; kde chýbajú, skript to povie.
         b) naše vlastné zmeny z archívu: čo sme po zmene naozaj namerali (`scripts/change_impact.py`),
            prepočítané na +10 % páky. Spoločný odhad až od 8 použiteľných zmien.
      3. ROZDELENIE FIXNÉHO ROZPOČTU (len s `--monthly-budget`): tempo čerpania oproti mesačnému rozpočtu a kam
         presunúť peniaze. Rozhoduje výnos z ĎALŠIEHO eura, nie priemerný ROAS, inak vždy „vyhrá“ brand.
         Kde majú aspoň dve kampane simuláciu rozpočtu, spočíta sa aj rozdelenie s najvyšším súčtom prínosu;
         vypíše sa, len ak sľubuje aspoň +3 % oproti dnešnému.
      4. PRIESTOR NA RAST PRI CIELI: pre kampane s cieľom a simuláciou rozpočtu strop, po ktorý každý krok simulácie
         plní cieľ na ĎALŠOM eure (výnos ďalšieho eura ≥ tROAS, cena ďalšej konverzie ≤ tCPA). Mesačne navyše
         náklady a prínos, pesimisticky s ďalším eurom o 30 % horším. Za posledný bod simulácie sa neextrapoluje;
         keď je najbližší bod nad 2× rozpočtu, strop sa neurčí (jeden krok a meranie). Mimo výpočtu ostávajú brand
         na podiel zobrazení, zdieľané rozpočty a verdikty MÁLO DÁT, ROZPOČET NEPRIDÁVAŤ, PREVERIŤ, BEZ CIEĽA.
         S `--growth-to N` plán po fázach: každá kampaň s priestorom +20 % rozpočtu na fázu, najviac po strop,
         ďalšia fáza po čakacej dobe; prvá najskôr po konci čakania kampaní. Keď simulácie N neunesú, povie, koľko
         chýba a že to musí prísť z rozšírenia, nie z rozpočtu.
         4c. ÚČET PO MESIACOCH (od 15. 12. 2026, samostatne `--months-only`): hraničný ROAS / CPA za posledných 12
         celých mesiacov, zmena prínosu ÷ zmena nákladov z denných priemerov, oproti predošlému mesiacu a oproti
         rovnakému mesiacu vlani (bez sezóny). Pri pohybe útraty pod 15 % sa pomer neráta (šum). Pásmo = 80. percentil
         pohybu prínosu na euro v mesiacoch s takmer rovnakou útratou (od 4 takých dvojíc); pomer dostane interval
         a „príčinu mimo rozpočtu“, keď euro navyše nesie viac než priemer o viac ako pásmo (klesajúce výnosy to nie
         sú). Nedobehnutý mesiac sa dorovná krivkou oneskorenia. S maržou zisk po reklame denne a jeho zmena.

    Skript LEN ČÍTA a v účte nič nemení. Verdikt je podklad: navrhuje Claude, schvaľuje používateľ.

PRAVIDLÁ VERDIKTU (prvé, ktoré platí)
    PREVERIŤ             – Google hlási stratégiu ako chybne nastavenú (MISCONFIGURED_*); najprv opraviť.
    ČAKAŤ                – v kampani sa pred menej než 14 dňami (7 pri 100+ konverziách mesačne) menil rozpočet,
                           cieľ, stratégia, strop ceny, stav alebo ciele konverzií (zdroj: archív zmien), alebo
                           Google hlási, že sa stratégia učí. Rozpočet sa ráta, len keď sa za posledných 14 dní
                           spolu zmenil o viac než 20 % (čistá zmena, dve úpravy po +10 % sa sčítajú); menšia
                           zmena je len poznámka. Po zmene cieľa (tROAS/tCPA) alebo stratégie sa čaká aj, kým
                           kampaň (portfólio) nazbiera 50 konverzií, najviac 30 dní. Rátajú
                           sa skutočné konverzie od dňa po zásahu z dennej série (pri portfóliu všetky jeho kampane),
                           bez dobiehajúcich posledných dní; zvyšok sa odhadne z tempa po zásahu (od 7 dní), inak
                           z tempa okna. Kampaň, ktorej aspoň 20 % konverzií príde 7 a viac dní po kliku, čaká
                           o 7 dní dlhšie (učí sa na oneskorenom signáli). Pri viacerých zásahoch platí ten, ktorého
                           čakanie skončí najneskôr (staršia zmena cieľa môže čakať dlhšie než novší rozpočet).
                           V dôvode je aj to, čo by vyšlo bez čakania.
                           Iné zmeny nastavení (siete, cielenie polohy, termíny, frekvencia) čakanie nespúšťajú,
                           sú len uvedené ako poznámka.
    MÁLO DÁT             – kampaň s cieľom má pod 30 konverzií za 30 dní; štandard je bežať bez cieľa. Pri portfóliu
                           sa ráta súčet jeho kampaní. Kampaň s cieľom účtu (--goal-*) pod 5 konverziami tiež:
                           plnenie je náhoda (pri tCPA výnimka, ak minula 3× cieľovú cenu).
    ZVÝŠIŤ ROZPOČET pri strate 30 %+ zobrazení na hodnotení (mimo PMax) dôvod dodá, že rozpočet rieši len časť.
                           Kampaň s tROAS a 30 až 49 konverziami verdikt dostane, ale dôvod uvedie, že je pod
                           štandardom playbooku pre tROAS (50).
    ZVÝŠIŤ ROZPOČET      – kampaň brzdí rozpočet A cieľ plní (30 dní ≥ 100 %, posledných 14 dní ≥ 90 %).
                           Krok +10 až +20 %. Brand na cieľový podiel zobrazení: stačí, že ho brzdí rozpočet.
    ROZPOČET NEPRIDÁVAŤ  – kampaň brzdí rozpočet, ale cieľ plní pod 85 %. Viac peňazí by kúpilo drahší výkon.
    UVOĽNIŤ CIEĽ         – rozpočet nebrzdí, cieľ prekračuje o 15 %+ (14 dní ≥ 100 %) a aspoň 20 % zobrazení
                           stráca na hodnotení. Krok −5 až −10 % tROAS (resp. +5 až +10 % tCPA). Len pri kampani
                           s vlastným tROAS/tCPA; pri cieli účtu (--goal-*) to dôvod len spomenie.
                           Pri tROAS dôvod zníženie spočíta vopred: o koľko musí narásť útrata, aby zisk po reklame
                           ostal rovnaký (z dosiahnutého ROAS a marže), a varuje pred cieľom pod bodom zvratu. Bez
                           marže povie, pri akej marži je nový cieľ na nule, a potrebný rast pre niekoľko marží.
    ZVÝŠIŤ CIEĽ          – len tROAS: rozpočet nebrzdí, cieľ prekonáva o 30 %+ (14 dní o 20 %+), na hodnotení stráca
                           pod 20 % zobrazení, kampaň (portfólio) má 50+ konverzií a výkon nestojí na jednom dni.
                           Cesta „viac zisku“: rozpočet ostáva, cieľ +10 až +20 %, nie nad 90 % dosiahnutého
                           ROAS. Dôvod uvedie, o koľko smie útrata klesnúť pri marži. Pri tCPA len poznámka v dôvode.
    PREVERIŤ             – rozpočet nebrzdí a cieľ plní pod 85 % v oboch oknách. Pred zásahom vylúčiť meranie,
                           feed, sezónu a konkurenciu; skript páku nenavrhuje.
    ROZPOČET NEČERPANÝ   – kampaň míňa pod 60 % rozpočtu. Zmena rozpočtu by nič nezmenila.
    BEZ CIEĽA            – kampaň nemá tROAS/tCPA a nebol zadaný cieľ účtu. Skript povie len, či ju brzdí rozpočet.
    NIČ                  – nič z uvedeného.
    Nikdy sa nenavrhuje rozpočet aj cieľ naraz. „Brzdí rozpočet“ = Google hlási BUDGET_CONSTRAINED alebo kampaň
    stráca aspoň 20 % zobrazení pre rozpočet. Kampaň, ktorá rozpočet míňa celý, ale Google ju takto nehlási,
    sa za brzdenú neráta; výstup to povie. Čerpanie sa počíta oproti dnešnému rozpočtu za dni od jeho poslednej
    zmeny (najviac posledných 14 dní okna).
    Ak jeden deň tvorí viac než polovicu hodnoty konverzií kampane v okne, výstup na to upozorní: plnenie cieľa
    vtedy stojí na jednej objednávke alebo na chybne poslanej hodnote.

    Plnenie cieľa sa počíta po DOZRETÍ: surový výsledok okna sa vydelí odhadovanou zrelosťou (koľko konverzií
    z klikov daného veku už stihlo dobehnúť, podľa `segments.conversion_lag_bucket` účtu). Vo výstupe sú obe čísla.

SIGNÁL PRE BIDDING (kontroly pred verdiktom)
    - Mäkké konverzie: zobrazenie stránky, košík, začatie objednávky, zapojenie, trasa, odchodový klik, stiahnutie
      a pokračovanie na YouTube, ak sú započítané v konverziách. Do verdiktu (počet, plnenie cieľa, prah 30) nejdú
      a dôvod kampane ich vymenuje: Smart Bidding sa na nich učí, hoci nie sú nákup ani dopyt. Hlavička vypíše
      takéto akcie v účte (košíky sa v konverziách vedľa nákupov objavujú častejšie, než by sa čakalo).
    - Pri účte na počet konverzií hlavička upozorní na započítané dopytové akcie s počítaním „každá“ (MANY_PER_CLICK):
      jeden človek sa ráta viackrát. Pri e-shope naopak na nákup s „jedna“ (opakované objednávky sa nerátajú).
    - Konverzné okno: akcia, ktorej aspoň 10 % konverzií príde v poslednej tretine okna (oneskorenie z klikov
      spred 91–180 dní, od 30 konverzií), má okno kratšie než predajný cyklus.
    - Učenie dlhšie, než by malo: Google hlási učenie dlhšie ako 1,5× očakávanej dĺžky (min(50 / denné konverzie,
      3 × priemerné oneskorenie)) a aspoň 14 dní → PREVERIŤ namiesto ČAKAŤ. Začiatok = posledná zmena stratégie,
      stavu kampane alebo konverzných cieľov v archíve, inak „najmenej od“ začiatku archívu. Zmena cieľa, stropu
      ani rozpočtu učenie podľa Googlu nespúšťa (nápoveda „About Smart Bidding learning“, overené 30. 12. 2026).
    - Stav stratégie podľa Googlu (`bidding_strategy_system_status`): brzdí strop CPC (so stropom a priemerným CPC),
      málo vyhľadávaní, učenie, chybné nastavenie. Ide do dôvodu kampane.
    - Portfólio: cieľ a strop sa čítajú z portfóliovej stratégie; krok cieľa mení všetky jej kampane. Preto sa
      UVOĽNIŤ / ZVÝŠIŤ CIEĽ pri portfóliu s viacerými kampaňami posúdi aj za portfólio ako celok (súčet výkonu,
      straty vážené nákladmi): keď vyjde aj za celok, návrh je jeden pre portfólio; keď nie, alebo kampane ťahajú
      opačne, verdikt je PREVERIŤ s rozpadom. Kampaň portfólia v čakacej dobe pozdrží krok cieľa aj ostatným.
    - Prah pre cieľ (brána B4 plánu rozbehu): kampaň bez vlastného cieľa s 30 konverziami (lead gen, tCPA) alebo
      50 (e-shop, tROAS) za 30 dní dostane v dôvode „PRAH SPLNENÝ“ s návrhom štartu cieľa z dozretého výkonu
      (tCPA o 10–20 % nad cenou, tROAS o 10–20 % pod ROAS), pri nerovnomerných týždňoch „PRAH SPLNENÝ NEROVNOMERNE“.
    - Medzikrok od 15 konverzií: kampaň Searchu alebo Shoppingu na Manual CPC či Max. kliknutiach (bez brandu a zombie)
      dostane návrh Max. hodnoty (e-shop) / Max. konverzií (lead gen) bez cieľa; spoľahlivé meranie over podľa playbooku.
    - Keď je v čakacej dobe aspoň polovica kampaní, výstup odporučí zmrazenie: ďalšie zásahy zbierať a urobiť
      naraz po konci najdlhšej čakacej doby.

POUŽITIE
    python3 scripts/budget_advisor.py --client svetloshop
    python3 scripts/budget_advisor.py --client notebookbazar --monthly-budget 3500
    python3 scripts/budget_advisor.py --client novostav --goal-cpa 12 --monthly-budget 600
    python3 scripts/budget_advisor.py --client svetloshop --goal-roas 350 --json /cesta/vystup.json
    python3 scripts/budget_advisor.py --client novostav --goal-cpa 15 --growth-to 900
    python3 scripts/budget_advisor.py --client notebookbazar --months-only                 # len časť 4c

    --client          klient z operations/daily-check-config.json (povinné)
    --monthly-budget  mesačný rozpočet účtu v mene účtu (z briefu klienta, sekcia Budget)
    --growth-to       cieľové mesačné náklady účtu: plán rastu po fázach v časti 4
    --months-only     len časť 4c (účet po mesiacoch), rýchle, bez verdiktov kampaní
    --goal-roas       cieľ účtu v % pre kampane bez vlastného tROAS (z briefu)
    --goal-cpa        cieľová cena za konverziu pre kampane bez vlastného tCPA (z briefu)
    --metric          auto | value | conv (ako v change_impact.py; auto = `metric` účtu v konfigurácii,
                      inak odhad z dát). Cieľ, ktorý k metrike nesedí, sa nepoužije a výstup to povie.
    --lag-days        koľko posledných dní vynechať (default 3, zhodne s core-ppc-reasoning.md)
    --margin          marža v % pre bod zvratu a zníženie tROAS (inak pole `margin` účtu v konfigurácii, z briefu)
    --value-vat       1 + DPH, ak sú hodnoty konverzií s DPH, napr. 1.23 (inak pole `value_vat` účtu)
    --returns         podiel vrátených a stornovaných objednávok v % do bodu zvratu (inak pole `returns` účtu)
    --json            uložiť výsledok aj strojovo

OBMEDZENIA
    - Simulácie sú model Googlu z jedného týždňa. Sú smer, nie prognóza; meniť po krokoch a výsledok overiť
      cez `change_impact.py`.
    - Pri lead gene sa ráta POČET konverzií, nie kvalita dopytov. Rozdelenie podľa kriviek preto neplatí, ak sa
      kampane líšia kvalitou konverzií (typicky PMax s klikmi na e-mail a telefón oproti Search). Kvalitu ukáže
      command `/lead-review`.
    - Časť 4b (krivka z vlastnej histórie) je orientačná: týždne sa líšia aj sezónou, akciami a zmenami v kampani.
      Počíta sa len pri 8+ týždňoch, rozptyle útraty ≥ 1,5× a R² ≥ 0,25; do plánu rastu nevstupuje.
    - Pri PMax nie je strata zobrazení pre rozpočet spoľahlivá; skript sa opiera o stav BUDGET_CONSTRAINED a o čerpanie:
      PMax s vlastným rozpočtom, ktorá míňa 95 %+ rozpočtu, sa ráta ako brzdená, aj keď ju Google nehlási.
      PMax na zdieľanom rozpočte touto cestou nie.
    - Keď 30-dňové okno zasiahne týždeň Black Friday (7 dní pred piatkom až Cyber Monday), hlavička a návrhy cieľa
      (UVOĽNIŤ, ZVÝŠIŤ, PRAH SPLNENÝ) upozornia, že výpredaj nie je východisko pre cieľ.
    - Zmenu merania (výmena konverznej akcie, výpadok košíka) skript nevidí. Mäkké akcie v konverziách áno, ale len
      podľa kategórie akcie: akcia s nesprávnou kategóriou (napr. košík ako „Nákup“) prejde. Pred zásahom pozri
      `clients/<klient>/log.md`.
    - Zmeny cieľa portfólia archív zmien nezachytí (sleduje kampane a rozpočty), čakaciu dobu po nich skript nevidí.
    - Odporúčania rozpočtu od Googlu (`recommendation`, CAMPAIGN_BUDGET) sa zámerne nepoužívajú ako náhrada chýbajúcej
      simulácie: overené 16. 10. 2026, varianty sú väčšinou lineárne (2× rozpočet = 2× konverzie pri rovnakej cene)
      a bez hodnoty konverzií. Cena ďalšej konverzie by vyšla rovná priemeru, čo je chyba, ktorej sa skript vyhýba.
    - Čakacia doba sa opiera o archív zmien; zásahy spred jeho začiatku skript nepozná.
"""

from __future__ import annotations
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import csv
import json
import math
import os
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

from google.ads.googleads.client import GoogleAdsClient

sys.path.insert(0, str(Path(__file__).resolve().parent))
import change_impact  # noqa: E402  voľba metriky, vyhodnotenie našich minulých zmien, zisk po reklame

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "operations" / "daily-check-config.json"
ARCHIVE_DIR = ROOT / "operations" / "change-archive"
COVERAGE_PATH = ARCHIVE_DIR / "_pokrytie.json"

# Prahy pravidiel. Zdroj: bidding-strategy-selector-skill.md a CLAUDE.md („Objemy dát a smart bidding“).
WINDOW_DAYS = 30
RECENT_DAYS = 14
MIN_CONV_FOR_MAXCONV = 15       # Search a Shopping: od tohto počtu Max. konverzie / hodnota bez cieľa
START_CVR = 0.03                # pevná miera konverzie pre prah nízkeho rozpočtu, nie z účtu
START_MIN_CLICKS = round(MIN_CONV_FOR_MAXCONV / START_CVR)   # 500 klikov mesačne: pod tým Max. kliknutia so stropom
MIN_CONV_FOR_TARGET = 30        # pod týmto počtom konverzií za 30 dní nemá kampaň bežať s cieľom
MIN_CONV_FOR_TROAS = 50         # štandard playbooku pre tROAS; medzi 30 a 50 verdikt platí, dôvod to však uvedie
COOLDOWN_DAYS = 14              # min. čakanie medzi zásahmi
COOLDOWN_DAYS_HIGH_VOLUME = 7   # pri 100+ konverziách mesačne
HIGH_VOLUME_CONV = 100
BUDGET_LOST_LIMITED = 0.20      # strata zobrazení pre rozpočet, od ktorej kampaň berieme ako brzdenú
MEETS_30, MEETS_14 = 1.00, 0.90
BELOW = 0.85
EXCEEDS_30, EXCEEDS_14 = 1.15, 1.00
# ZVÝŠIŤ CIEĽ (cesta „viac zisku“, Target ROAS, 21. 10. 2026): kampaň prekonáva tROAS o 30 %+ (references/bidding-tactics.md), posledných 14 dní o 20 %+, rozpočet ju nebrzdí a na hodnotení stráca málo.
# Krok +10 až +20 %, nový cieľ nie nad 90 % dosiahnutého ROAS (heuristika).
RAISE_30, RAISE_14 = 1.30, 1.20
RAISE_STEP = (0.10, 0.20)
RAISE_CAP = 0.90
SALE_DAYS_BEFORE = 7            # Black Friday týždeň v okne: od 7 dní pred piatkom po Cyber Monday
RANK_LOST_HEADROOM = 0.20
RANK_LOST_LIMIT = 0.30          # pri ZVÝŠIŤ ROZPOČET: od tejto straty na hodnotení rozpočet rieši len časť problému
MIN_JUDGE_CONV = 5              # pod týmto počtom konverzií sa plnenie cieľa účtu neposudzuje (MÁLO DÁT)
UNUSED_UTILIZATION = 0.60
FULL_UTILIZATION = 0.95         # míňa prakticky celý rozpočet
DOMINANT_DAY_SHARE = 0.5        # jeden deň s takýmto podielom na hodnote okna
DOMINANT_MIN_CONV = 5           # pod týmto počtom konverzií je dominantný deň samozrejmosť, nie nález
ASPIRATIONAL = 1.20             # cieľ viac než 20 % nad dosahovaným výkonom
BUDGET_STEP = (1.10, 1.20)
TARGET_STEP = (0.05, 0.10)
TIS_GAP = 0.10                  # brand na cieľový podiel: o 10+ bodov pod cieľom = cieľ neplní
TIS_CAP_PRESSURE = 0.70         # priemerné CPC od 70 % stropu: brzdou je strop, nie hodnotenie
TIS_LOCATIONS = {"ANYWHERE_ON_PAGE": "kdekoľvek na stránke", "TOP_OF_PAGE": "navrchu",
                 "ABSOLUTE_TOP_OF_PAGE": "na absolútnom vrchu"}
SIM_BUDGET_UP = 1.20            # odozva sa ukazuje na +20 % rozpočtu
SIM_TARGET_LOOSEN = 0.90        # a na −10 % tROAS (+10 % tCPA)
WEAK_SIM_CONV = 3.0             # simulácia postavená na menej konverziách za týždeň je len orientačná
MIN_ALLOCATION_GAIN = 0.03      # prerozdelenie podľa kriviek sa vypíše, len ak sľubuje aspoň +3 %
MONTH_DAYS = 30.4
LATE_LAG_DAYS = 8               # konverzia v košíku oneskorenia s hornou hranicou 8+ dní prišla 7 a viac dní po kliku
LATE_SHARE = 0.20               # od tohto podielu neskorých konverzií sa čakacia doba predĺži
LATE_EXTRA_DAYS = 7
LATE_MIN_CONV = 10              # pod týmto počtom konverzií v okne oneskorenia sa podiel kampane nepočíta
CONTACT_WARN_SHARE = 0.5        # lead gen: od tohto podielu kategórie „Kontakt“ návrh upozorní na kliky namiesto dopytov
SOFT_NOTE_SHARE = 0.05          # od tohto podielu mäkkých konverzií sa spomenú v dôvode kampane
FREEZE_SHARE = 0.5              # od tohto podielu kampaní v čakacej dobe výstup odporučí zmrazenie
IS_TREND_WEEKS = 12             # trend podielu zobrazení: celé týždne po–ne
IS_BLOCK_WEEKS = 4              # porovnávajú sa prvé a posledné 4 týždne
IS_MOVE_POINTS = 10             # pohyb podielu alebo straty, ktorý sa hlási (percentuálne body)
IS_MIN_BLOCK_IMPRESSIONS = 200  # blok s menej zobrazeniami je pritenký na posun
GROWTH_STEP = BUDGET_STEP[1]    # plán rastu: fáza = +20 % rozpočtu kampane, ďalšia po čakacej dobe
LOW_CASE = 1.30                 # pesimistický odhad: každé ďalšie euro o 30 % horšie než v simulácii
MAX_PHASES = 12
# Krivka klesajúcich výnosov z vlastnej histórie (časť 4b), len pre kampane bez použiteľnej simulácie.
CURVE_WEEKS = 26                # celé týždne dozadu
CURVE_MIN_WEEKS = 8
CURVE_MIN_SPREAD = 1.5          # najvyššia ÷ najnižšia týždenná útrata; inak sa krivka nedá odlíšiť od priamky
CURVE_MIN_R2 = 0.25
CURVE_WEAK_R2 = 0.5             # pod tým sa výsledok označí ako slabá zhoda
CURVE_EXTRAPOLATE = 1.5         # strop najviac 1,5 × najvyššia týždenná útrata v histórii
# Účet po mesiacoch (časť 4c): hraničný ROAS / CPA medzi mesiacmi a oproti rovnakému mesiacu vlani.
MONTHS_BACK = 12                # koľko posledných celých mesiacov ukázať (dotaz ťahá o 13 viac kvôli porovnaniu s vlaňajškom)
MONTH_MIN_SHIFT = 0.15          # pracovný prah: pri menšom pohybe dennej útraty je pomer rozdielov prevažne šum
MONTH_NOISE_MIN = 4             # pásmo kolísania až zo 4 dvojíc mesiacov s takmer rovnakou útratou
COARSE_GAP = 2.0                # najbližší bod simulácie nad 2× rozpočtu: na malý krok je simulácia priveľmi hrubá
# Verdikty (bez čakania) s miestom v pláne. ZVÝŠIŤ CIEĽ tam ostáva ako predtým NIČ: plán rastu je cesta „viac tržieb“,
# o tom, či ísť po tržbách, alebo po zisku, rozhoduje používateľ s klientom.
GROWTH_VERDICTS = {"ZVÝŠIŤ ROZPOČET", "NIČ", "UVOĽNIŤ CIEĽ", "ZVÝŠIŤ CIEĽ", "ROZPOČET NEČERPANÝ"}
# Strop CPC oproti priemernému CPC (references/bidding-tactics.md, „Pravidlá Smart Biddingu po zmene“):
# pásmo 2–4×, hygiena 3×, 1,5–2× len ako zámerný strop proti rastu CPC. Priemer z 90 dní, 30 je na malej kampani hluk.
CAP_WINDOW_DAYS = 90
MARGINAL_MIN_CONV = 5           # pod týmto počtom konverzií za 90 dní sa hraničné CPC nepočíta (málo dát)
CAP_MIN_CLICKS = 100            # pod týmto počtom klikov za 90 dní je priemerné CPC priveľmi náhodné na pomer
CAP_CREEP = 1.5
CAP_LOW = 2.0
CAP_HIGH = 4.0
CAP_HYGIENE = 3.0
CAP_CHANNELS = {"SEARCH", "SHOPPING"}
CAP_BY_DESIGN = {"TARGET_SPEND", "TARGET_IMPRESSION_SHARE"}   # strop je tu hlavné nastavenie, pomer 2–4× neplatí
# Search: strop na portfóliu Max. konverzií / Max. hodnoty BEZ cieľa Google ignoruje (dokumentácia Google Ads API
# „Bid strategy types“, 14. 10. 2026; v účtoch sa to potvrdilo: kliky aj niekoľkonásobne nad stropom).
# S cieľom na portfóliu strop drží (v účte s tROAS na portfóliu ani jeden klik nad stropom).
CAP_IGNORED = {"MAXIMIZE_CONVERSIONS", "MAXIMIZE_CONVERSION_VALUE"}
# Prah pre cieľ (brána B4 plánu rozbehu, operations/playbooks/rozbeh-kampane-skill.md): kampaň bez vlastného cieľa
# s 30 (tCPA) / 50 (tROAS) konverziami. Štart cieľa podľa bidding playbooku: tCPA na aktuálnej cene až 20 % nad ňou,
# tROAS na aktuálnom ROAS až 20 % pod ním. Rovnomernosť: žiadny zo 4 týždňov pod polovicou priemerného týždňa.
READY_STRATEGIES = {"MAXIMIZE_CONVERSIONS", "MAXIMIZE_CONVERSION_VALUE", "TARGET_SPEND", "MANUAL_CPC"}
START_BUFFER = (0.10, 0.20)
UNEVEN_WEEK = 0.5
# Učenie dlhšie, než by malo (references/bidding-tactics.md, „Dĺžka učenia“): očakávané ≈ min(50 / denné konverzie,
# 3 × konverzný cyklus). Upozorní sa, keď trvá viac ako 1,5× toľko a aspoň 14 dní. Začiatok = posledná zmena
# stratégie, stavu kampane alebo konverzných cieľov v archíve. Rozpočet, cieľ (tROAS, tCPA, podiel zobrazení) ani
# strop CPC stav „Učenie“ podľa Googlu nespúšťajú (overené 30. 12. 2026), preto medzi pákami nie sú: zmena cieľa
# počas učenia by inak začiatok posunula a dlhé učenie skryla. Odhad 50 konverzií / 3 cykly je náš štandard, Google
# dnes uvádza stav najviac 7 dní.
LEARNING_CONV = 50
LEARNING_CYCLES = 3
LEARNING_SLACK = 1.5
LEARNING_MIN_DAYS = 14
LEARNING_LEVERS = {"strategia", "stav", "ciele_konverzii"}
# Konverzné okno: keď aspoň 10 % konverzií akcie príde v poslednej tretine okna, okno odrezáva neskoré konverzie.
# Oneskorenie z klikov spred 91–180 dní (aj 90-dňové okno je dozreté), od 30 konverzií akcie.
WINDOW_TAIL = 0.10
WINDOW_TAIL_FROM = 2 / 3
WINDOW_MIN_CONV = 30

# Mäkké konverzné akcie: krok k nákupu alebo dopytu, nie výsledok (kategórie Google Ads).
SOFT_CATEGORIES = {"PAGE_VIEW": "zobrazenie stránky", "ADD_TO_CART": "košík", "BEGIN_CHECKOUT": "začatie objednávky",
                   "ENGAGEMENT": "zapojenie", "GET_DIRECTIONS": "trasa", "OUTBOUND_CLICK": "odchodový klik",
                   "DOWNLOAD": "stiahnutie", "YOUTUBE_FOLLOW_ON_VIEWS": "pokračovanie na YouTube"}


def soft_by(rows, key) -> dict:
    """Mäkké akcie z riadkov dotazu so segments.conversion_action_category: {key(riadok): {"conv", "value"}}.
    Kategória sa nedá spojiť s klikmi a nákladmi v jednom dotaze, preto ju skripty čítajú zvlášť a odčítajú."""
    out: dict = defaultdict(lambda: {"conv": 0.0, "value": 0.0})
    for r in rows:
        if r.segments.conversion_action_category.name in SOFT_CATEGORIES:
            k = key(r)
            out[k]["conv"] += r.metrics.conversions
            out[k]["value"] += r.metrics.conversions_value
    return out


def subtract_soft(entry: dict | None, soft: dict | None) -> None:
    """Odčíta mäkké akcie z konverzií (a hodnoty) riadku, aby rozhodovanie stálo na nákupoch a dopytoch
    (audit 5. 11. 2026, nález 5). Odčítané ostávajú v entry["soft"]; surové konverzie = conv + soft."""
    if entry is None or not soft or not soft["conv"]:
        return
    entry["soft"] = entry.get("soft", 0.0) + soft["conv"]
    entry["conv"] = max(round(entry["conv"] - soft["conv"], 6), 0.0)
    if "value" in entry:
        entry["value"] = max(round(entry["value"] - soft["value"], 6), 0.0)


# Dopytové akcie: pri nich má byť počítanie „jedna“ (ONE_PER_CLICK), inak sa jeden človek ráta viackrát.
LEAD_CATEGORIES = {"PHONE_CALL_LEAD", "SUBMIT_LEAD_FORM", "CONTACT", "BOOK_APPOINTMENT", "REQUEST_QUOTE", "SIGNUP",
                   "IMPORTED_LEAD", "QUALIFIED_LEAD", "CONVERTED_LEAD"}

# Zásahy do ponúk a rozpočtu, po ktorých sa čaká (playbook: „čakaj 14 dní medzi úpravami“).
COOLDOWN_LEVERS = {"rozpocet", "priradeny_rozpocet", "troas", "tcpa", "max_cpc", "tis", "strategia", "stav",
                   "ciele_konverzii"}
# Zmena rozpočtu spúšťa čakanie, len keď sa rozpočet za posledných 14 dní spolu zmení o viac než 20 %
# (používateľ 16. 10. 2026). Menšia sa vedie ako poznámka.
# Po zmene cieľa alebo stratégie sa čaká aj na 50 konverzií, najviac 30 dní:
# kampaň s 50 konverziami mesačne by po 14 dňoch menila cieľ na ~25 konverziách. Rozpočet ostáva na 14 / 7 dňoch.
TARGET_WAIT_LEVERS = {"troas", "tcpa", "strategia"}
TARGET_WAIT_CONV = 50
TARGET_WAIT_MAX_DAYS = 30
TARGET_RATE_MIN_DAYS = 7        # odhad zvyšku z tempa po zmene až od 7 dní dát po nej, dovtedy tempo okna
BUDGET_NET_CHANGE = 0.20
BUDGET_NET_DAYS = 14
SMALL_BUDGET_LEVER = "rozpocet do 20 %"
# Zmeny nastavení, ktoré čakanie nespúšťajú, ale vo výstupe sa spomenú, ak padli do okna alebo po ňom.
# Automatické migrácie Googlom (AI Max, voľná zhoda) sa tiež len spomenú: výkon pred a po nie je ten istý režim.
NOTE_LEVERS = {"siete", "poloha", "terminy", "frekvencia", SMALL_BUDGET_LEVER, "ai_max_migracia", "zhoda_migracia"}

# Horná hranica dní pre každý košík oneskorenia konverzie; tabuľka je v change_impact.py, ktorý tento skript importuje.
LAG_BUCKET_DAYS = change_impact.LAG_BUCKET_DAYS


def savings_donors(rows: list[dict]) -> list[dict]:
    """Kampane, z ktorých brať pri šetrení: ROZPOČET NEPRIDÁVAŤ a PREVERIŤ s plnením cieľa.

    Rozpor v portfóliu nie je slabý výkon (kampaň cieľ prekonáva, len sa nezhoduje s ostatnými). PREVERIŤ bez plnenia
    cieľa (brand na cieľový podiel zobrazení: verdikt je o strope CPC, nie o návratnosti) medzi darcov nepatrí;
    predtým na ňom časť 3 spadla.
    """
    return [c for c in rows
            if c["verdict"] in ("ROZPOČET NEPRIDÁVAŤ", "PREVERIŤ")
            and not c.get("portfolio_conflict")
            and c.get("ratio_main") is not None]


def build_client(login_customer_id: str) -> GoogleAdsClient:
    return GoogleAdsClient.load_from_dict({
        "client_id": os.environ["GOOGLE_ADS_CLIENT_ID"],
        "client_secret": os.environ["GOOGLE_ADS_CLIENT_SECRET"],
        "refresh_token": os.environ["GOOGLE_ADS_REFRESH_TOKEN"],
        "login_customer_id": login_customer_id,
        "use_proto_plus": True,
    })


# ---------- čítanie dát ----------

def overlapping_marks(rows: list[dict], start: date, end: date) -> list[dict]:
    """Vylúčenia dát a sezónne úpravy, ktoré zasahujú do okna [start, end]. Dátumy sú ISO reťazce."""
    return [r for r in rows if r["start"] <= end.isoformat() and r["end"] >= start.isoformat()]


def fetch_bidding_marks(ga, customer_id: str) -> list[dict]:
    """Nastavené vylúčenia dát a sezónne úpravy (scripts/bidding_events.py). Smart Bidding tieto dni číta inak."""
    rows = []
    for r in ga.search(customer_id=customer_id, query="""SELECT bidding_data_exclusion.name, bidding_data_exclusion.status,
            bidding_data_exclusion.start_date_time, bidding_data_exclusion.end_date_time FROM bidding_data_exclusion"""):
        e = r.bidding_data_exclusion
        if e.status.name != "REMOVED":
            rows.append({"kind": "vylúčenie dát", "name": e.name, "start": e.start_date_time[:10], "end": e.end_date_time[:10]})
    for r in ga.search(customer_id=customer_id, query="""SELECT bidding_seasonality_adjustment.name, bidding_seasonality_adjustment.status,
            bidding_seasonality_adjustment.start_date_time, bidding_seasonality_adjustment.end_date_time
            FROM bidding_seasonality_adjustment"""):
        a = r.bidding_seasonality_adjustment
        if a.status.name != "REMOVED":
            rows.append({"kind": "sezónna úprava", "name": a.name, "start": a.start_date_time[:10], "end": a.end_date_time[:10]})
    return rows


def fetch_campaigns(ga, customer_id: str, prefix: str | None) -> dict[str, dict]:
    """Bežiace kampane s nastavením: stratégia, cieľ, rozpočet, stav podľa Googlu."""
    query = """
        SELECT campaign.id, campaign.name, campaign.advertising_channel_type, campaign.bidding_strategy_type,
               campaign.bidding_strategy, campaign.primary_status, campaign.primary_status_reasons,
               campaign.bidding_strategy_system_status,
               campaign.target_roas.target_roas, campaign.maximize_conversion_value.target_roas,
               campaign.target_cpa.target_cpa_micros, campaign.maximize_conversions.target_cpa_micros,
               campaign.target_spend.cpc_bid_ceiling_micros, campaign.target_impression_share.cpc_bid_ceiling_micros,
               campaign.target_roas.cpc_bid_ceiling_micros, campaign.target_cpa.cpc_bid_ceiling_micros,
               campaign.target_impression_share.location,
               campaign.target_impression_share.location_fraction_micros,
               campaign_budget.resource_name, campaign_budget.amount_micros, campaign_budget.explicitly_shared,
               campaign_budget.period, campaign_budget.total_amount_micros,
               campaign.start_date_time, campaign.end_date_time
        FROM campaign
        WHERE campaign.status = 'ENABLED' AND campaign.experiment_type = 'BASE'
    """
    out = {}
    for row in ga.search(customer_id=customer_id, query=query):
        c, b = row.campaign, row.campaign_budget
        if prefix and not c.name.startswith(prefix):
            continue
        troas = c.target_roas.target_roas or c.maximize_conversion_value.target_roas
        tcpa = (c.target_cpa.target_cpa_micros or c.maximize_conversions.target_cpa_micros) / 1e6
        strategy = c.bidding_strategy_type.name
        start = date.fromisoformat(c.start_date_time[:10]) if c.start_date_time else None
        end = date.fromisoformat(c.end_date_time[:10]) if c.end_date_time else None
        # Celkový rozpočet na obdobie kampane (CUSTOM_PERIOD): amount_micros je 0. Ako denný rozpočet berieme
        # rovnomerný podiel celku na dni kampane; čerpanie (budget_pacing.py) ho ráta zo zvyšku celku.
        total = b.total_amount_micros / 1e6 if b.period.name == "CUSTOM_PERIOD" else 0.0
        days = (end - start).days + 1 if total and start and end and end >= start else 0
        budget = total / days if days else b.amount_micros / 1e6
        out[str(c.id)] = {
            "id": str(c.id), "name": c.name, "channel": c.advertising_channel_type.name, "strategy": strategy,
            "portfolio": c.bidding_strategy or None,
            "status": c.primary_status.name, "reasons": [r.name for r in c.primary_status_reasons],
            "system_status": c.bidding_strategy_system_status.name,
            "cap": max(c.target_spend.cpc_bid_ceiling_micros, c.target_impression_share.cpc_bid_ceiling_micros,
                       c.target_roas.cpc_bid_ceiling_micros, c.target_cpa.cpc_bid_ceiling_micros) / 1e6 or None,
            "target_kind": "roas" if troas else "cpa" if tcpa else None,
            "target": troas or tcpa or None, "target_source": "kampaň" if (troas or tcpa) else None,
            "budget": budget, "budget_resource": b.resource_name, "shared": b.explicitly_shared,
            "budget_total": total or None, "start": start, "end_date": end,
            # Brand na cieľový podiel zobrazení sa neriadi návratnosťou; jeho ROAS je vždy vysoký a nič nehovorí.
            "brand_tis": strategy == "TARGET_IMPRESSION_SHARE",
            # Cieľ podielu: kde na stránke (kdekoľvek, vrch, absolútny vrch) a koľko. Pri inej stratégii prázdne.
            "tis_location": c.target_impression_share.location.name if strategy == "TARGET_IMPRESSION_SHARE" else None,
            "tis_target": (c.target_impression_share.location_fraction_micros / 1e6
                           if strategy == "TARGET_IMPRESSION_SHARE" else None),
        }
    return out


def fetch_ad_group_targets(ga, customer_id: str, start: date, end: date) -> tuple[list[dict], dict[str, float]]:
    """Účinný cieľ zapnutých skupín (aj odkiaľ je) a ich náklady v okne.

    Vlastný cieľ skupiny prebíja cieľ kampane aj portfólia (kampaň s jedinou aktívnou skupinou s vlastným cieľom
    sa inak hodnotí oproti nesprávnemu cieľu). Náklady sú zvlášť, lebo dotaz s metrikami nevráti
    skupinu bez zobrazení.
    """
    query = """
        SELECT campaign.id, ad_group.id, ad_group.name,
               ad_group.effective_target_roas, ad_group.effective_target_roas_source,
               ad_group.effective_target_cpa_micros, ad_group.effective_target_cpa_source
        FROM ad_group
        WHERE campaign.status = 'ENABLED' AND ad_group.status = 'ENABLED'
    """
    groups = []
    for row in ga.search(customer_id=customer_id, query=query):
        a = row.ad_group
        groups.append({"campaign_id": str(row.campaign.id), "ad_group_id": str(a.id), "name": a.name,
                       "roas": a.effective_target_roas or None, "roas_source": a.effective_target_roas_source.name,
                       "cpa": a.effective_target_cpa_micros / 1e6 or None,
                       "cpa_source": a.effective_target_cpa_source.name})
    cost_query = f"""
        SELECT ad_group.id, metrics.cost_micros FROM ad_group
        WHERE campaign.status = 'ENABLED' AND ad_group.status = 'ENABLED'
          AND segments.date BETWEEN '{start}' AND '{end}'
    """
    costs: dict[str, float] = defaultdict(float)
    for row in ga.search(customer_id=customer_id, query=cost_query):
        costs[str(row.ad_group.id)] += row.metrics.cost_micros / 1e6
    return groups, costs


def apply_ad_group_targets(campaigns: dict[str, dict], groups: list[dict], costs: dict[str, float]) -> None:
    """Kampani, ktorej aspoň jedna zapnutá skupina má vlastný cieľ, nastaví účinný cieľ za skupiny.

    Účinný cieľ = priemer účinných cieľov zapnutých skupín vážený nákladmi v okne (bez nákladov prostý priemer);
    skupina bez vlastného cieľa v ňom vystupuje s cieľom kampane. target_source = "skupiny", pôvodný cieľ kampane
    alebo portfólia ostane v campaign_target (výpis ho uvedie ako neplatný).
    """
    by_campaign: dict[str, list[dict]] = defaultdict(list)
    for g in groups:
        by_campaign[g["campaign_id"]].append(g)
    for cid, members in by_campaign.items():
        c = campaigns.get(cid)
        if not c:
            continue
        kind = c.get("target_kind")
        if kind not in ("roas", "cpa"):
            continue
        key = "roas" if kind == "roas" else "cpa"
        own = [g for g in members if g[f"{key}_source"] == "AD_GROUP" and g[key]]
        if not own:
            continue
        valued = [g for g in members if g[key]]
        weights = [costs.get(g["ad_group_id"], 0.0) for g in valued]
        if sum(weights) > 0:
            target = sum(g[key] * w for g, w in zip(valued, weights)) / sum(weights)
        else:
            target = sum(g[key] for g in valued) / len(valued)
        c.update(campaign_target=c.get("target"), campaign_target_source=c.get("target_source"),
                 target=target, target_source="skupiny",
                 ad_group_targets=[{"name": g["name"], "target": g[key], "own": g in own,
                                    "cost": costs.get(g["ad_group_id"], 0.0)} for g in valued])


def ad_group_target_note(c: dict) -> str:
    """Krátky popis cieľa zo skupín do stĺpca Stratégia a do kroku cieľa."""
    def val(x: float) -> str:
        return f"{x * 100:.0f} %" if c["target_kind"] == "roas" else sk_num(x, 2)
    own = [g for g in c.get("ad_group_targets", []) if g["own"]]
    names = ", ".join(f"{g['name']} {val(g['target'])}" for g in own[:3]) + (" …" if len(own) > 3 else "")
    base = c.get("campaign_target")
    where = {"portfólio": "portfólia"}.get(c.get("campaign_target_source"), "kampane")
    return f"vlastný cieľ skupín: {names}" + (f"; cieľ {where} {val(base)} neplatí" if base else "")


def fetch_is_weekly(ga, customer_id: str, last_sunday: date, prefix: str | None) -> dict[str, dict]:
    """Týždenný podiel zobrazení vyhľadávacích kampaní za IS_TREND_WEEKS celých týždňov (po–ne).

    Vracia kampaň → {"name", "weeks": {pondelok: [zobrazenia, oprávnené, strata rozpočet × opr., strata hodnotenie × opr.]}}.
    Oprávnené zobrazenia = zobrazenia ÷ podiel; podiely sa nikdy nepriemerujú priamo, len vážia oprávnenými.
    """
    start = last_sunday - timedelta(days=7 * IS_TREND_WEEKS - 1)
    query = f"""
        SELECT campaign.id, campaign.name, segments.week, metrics.impressions, metrics.search_impression_share,
               metrics.search_budget_lost_impression_share, metrics.search_rank_lost_impression_share
        FROM campaign
        WHERE segments.date BETWEEN '{start.isoformat()}' AND '{last_sunday.isoformat()}'
          AND campaign.advertising_channel_type = 'SEARCH' AND campaign.status = 'ENABLED'
          AND campaign.experiment_type = 'BASE' AND metrics.impressions > 0
    """
    out: dict[str, dict] = {}
    for row in ga.search(customer_id=customer_id, query=query):
        if prefix and not row.campaign.name.startswith(prefix):
            continue
        c = out.setdefault(str(row.campaign.id), {"name": row.campaign.name, "weeks": {}})
        m = row.metrics
        week = c["weeks"].setdefault(row.segments.week, [0.0, 0.0, 0.0, 0.0])
        if m.search_impression_share:        # chýbajúci podiel (málo oprávnených zobrazení) nie je nula
            eligible = m.impressions / m.search_impression_share
            week[0] += m.impressions
            week[1] += eligible
            week[2] += m.search_budget_lost_impression_share * eligible
            week[3] += m.search_rank_lost_impression_share * eligible
    return out


def is_trend(weeks: dict[str, list[float]], all_weeks: list[str]) -> dict | None:
    """Prvé a posledné IS_BLOCK_WEEKS týždne okna: podiel, strata pre rozpočet a na hodnotení vážené oprávnenými.

    `all_weeks` sú všetky týždne okna (aj tie, v ktorých kampaň nebežala). Vracia None pre kampaň bez dát
    v oboch blokoch; "thin" pri bloku pod IS_MIN_BLOCK_IMPRESSIONS zobrazení (posun sa nevyhodnocuje).
    """
    def block(selection: list[str]) -> dict:
        t = [sum(weeks.get(w, [0.0] * 4)[i] for w in selection) for i in range(4)]
        if not t[1]:
            return {"share": None, "budget": None, "rank": None, "impressions": t[0]}
        return {"share": t[0] / t[1], "budget": t[2] / t[1], "rank": t[3] / t[1], "impressions": t[0]}

    first, last = block(all_weeks[:IS_BLOCK_WEEKS]), block(all_weeks[-IS_BLOCK_WEEKS:])
    if first["share"] is None and last["share"] is None:
        return None
    thin = min(first["impressions"], last["impressions"]) < IS_MIN_BLOCK_IMPRESSIONS
    moves = {} if thin else {k: (last[k] - first[k]) * 100 for k in ("share", "budget", "rank")}
    return {"first": first, "last": last, "thin": thin, "moves": moves,
            "flag": not thin and any(abs(v) >= IS_MOVE_POINTS for v in moves.values())}


def is_cause(moves: dict[str, float]) -> str:
    """Čo pohyb spôsobilo: príčinou je strata, ktorá sa pohla, podiel je len prejav."""
    budget, rank = moves["budget"], moves["rank"]
    if budget >= IS_MOVE_POINTS and rank <= -IS_MOVE_POINTS:
        return "výmena: hodnotenie sa zlepšilo, teraz brzdí rozpočet"
    if rank >= IS_MOVE_POINTS and budget <= -IS_MOVE_POINTS:
        return "výmena: rozpočet už nebrzdí, teraz brzdí hodnotenie (ponuka, cieľ, kvalita)"
    parts = []
    if budget >= IS_MOVE_POINTS:
        parts.append("pribudla strata pre rozpočet")
    if budget <= -IS_MOVE_POINTS:
        parts.append("ubudla strata pre rozpočet")
    if rank >= IS_MOVE_POINTS:
        parts.append("pribudla strata na hodnotení (ponuka, cieľ, kvalita, konkurencia)")
    if rank <= -IS_MOVE_POINTS:
        parts.append("ubudla strata na hodnotení")
    if parts:
        return "; ".join(parts)
    # Žiadna strata sa sama nepohla o 10 bodov: pohyb podielu je súčet menších pohybov oboch.
    return (f"obe straty spolu: rozpočet {budget:+.0f}, hodnotenie {rank:+.0f} bodov"
            if abs(budget) + abs(rank) >= IS_MOVE_POINTS / 2
            else "straty sa takmer nezmenili; pohyb podielu ide z inde (pozri, či sa zmenil dopyt alebo cielenie)")


def fetch_portfolios(ga, customer_id: str) -> dict[str, dict]:
    """Portfóliové stratégie: resource_name → názov, druh a výška cieľa, strop CPC."""
    query = """
        SELECT bidding_strategy.resource_name, bidding_strategy.name,
               bidding_strategy.target_roas.target_roas, bidding_strategy.maximize_conversion_value.target_roas,
               bidding_strategy.target_cpa.target_cpa_micros, bidding_strategy.maximize_conversions.target_cpa_micros,
               bidding_strategy.target_roas.cpc_bid_ceiling_micros,
               bidding_strategy.maximize_conversion_value.cpc_bid_ceiling_micros,
               bidding_strategy.target_cpa.cpc_bid_ceiling_micros,
               bidding_strategy.maximize_conversions.cpc_bid_ceiling_micros,
               bidding_strategy.target_spend.cpc_bid_ceiling_micros
        FROM bidding_strategy
        WHERE bidding_strategy.status = 'ENABLED'
    """
    out = {}
    for row in ga.search(customer_id=customer_id, query=query):
        b = row.bidding_strategy
        troas = b.target_roas.target_roas or b.maximize_conversion_value.target_roas
        tcpa = (b.target_cpa.target_cpa_micros or b.maximize_conversions.target_cpa_micros) / 1e6
        cap = max(b.target_roas.cpc_bid_ceiling_micros, b.maximize_conversion_value.cpc_bid_ceiling_micros,
                  b.target_cpa.cpc_bid_ceiling_micros, b.maximize_conversions.cpc_bid_ceiling_micros,
                  b.target_spend.cpc_bid_ceiling_micros) / 1e6
        out[b.resource_name] = {"name": b.name, "target_kind": "roas" if troas else "cpa" if tcpa else None,
                                "target": troas or tcpa or None, "cap": cap or None}
    return out


def fetch_conversion_mix(ga, customer_id: str, start: date, end: date
                         ) -> tuple[dict[str, dict[date, dict]], dict[str, dict[str, float]]]:
    """Mäkké konverzie (SOFT_CATEGORIES) po kampaniach a dňoch a ich kategórie za okno.

    Vracia (soft[kampaň][deň] = {"conv", "value"}, kategórie[kampaň][kategória] = konverzie). metrics.conversions
    obsahuje len akcie, ktoré idú do biddingu kampane, takže tu je presne to, na čom sa Smart Bidding učí.
    """
    query = f"""
        SELECT campaign.id, segments.date, segments.conversion_action_category,
               metrics.conversions, metrics.conversions_value
        FROM campaign
        WHERE segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'
          AND campaign.experiment_type = 'BASE' AND metrics.conversions > 0
    """
    soft: dict[str, dict[date, dict]] = defaultdict(lambda: defaultdict(lambda: {"conv": 0.0, "value": 0.0}))
    categories: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for row in ga.search(customer_id=customer_id, query=query):
        category = row.segments.conversion_action_category.name
        if category not in SOFT_CATEGORIES:
            continue
        cid, day = str(row.campaign.id), date.fromisoformat(row.segments.date)
        soft[cid][day]["conv"] += row.metrics.conversions
        soft[cid][day]["value"] += row.metrics.conversions_value
        categories[cid][category] += row.metrics.conversions
    return soft, categories


def fetch_contact(ga, customer_id: str, start: date, end: date) -> dict[str, float]:
    """Konverzie kategórie „Kontakt“ po kampaniach za okno (metrics.conversions, teda to, čo ide do biddingu)."""
    out: dict[str, float] = defaultdict(float)
    for r in ga.search(customer_id=customer_id, query=f"""
            SELECT campaign.id, segments.conversion_action_category, metrics.conversions FROM campaign
            WHERE segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'
              AND segments.conversion_action_category = 'CONTACT'
              AND campaign.experiment_type = 'BASE' AND metrics.conversions > 0"""):
        out[str(r.campaign.id)] += r.metrics.conversions
    return out


def fetch_counted_actions(ga, customer_id: str) -> list[dict]:
    """Konverzné akcie, ktoré idú do stĺpca Konverzie (include_in_conversions_metric)."""
    query = """
        SELECT conversion_action.name, conversion_action.category, conversion_action.counting_type,
               conversion_action.click_through_lookback_window_days
        FROM conversion_action
        WHERE conversion_action.status = 'ENABLED' AND conversion_action.include_in_conversions_metric = TRUE
    """
    return [{"name": r.conversion_action.name, "category": r.conversion_action.category.name,
             "counting": r.conversion_action.counting_type.name,
             "window": r.conversion_action.click_through_lookback_window_days}
            for r in ga.search(customer_id=customer_id, query=query)]


def fetch_action_lag(ga, customer_id: str, today: date) -> dict[str, dict[int, float]]:
    """Oneskorenie konverzií po akciách z klikov spred 91–180 dní: akcia → {horná hranica košíka v dňoch: konverzie}."""
    query = f"""
        SELECT segments.conversion_action_name, segments.conversion_lag_bucket, metrics.conversions
        FROM customer
        WHERE segments.date BETWEEN '{(today - timedelta(days=180)).isoformat()}'
          AND '{(today - timedelta(days=91)).isoformat()}'
    """
    out: dict[str, dict[int, float]] = defaultdict(lambda: defaultdict(float))
    for r in ga.search(customer_id=customer_id, query=query):
        days = LAG_BUCKET_DAYS.get(r.segments.conversion_lag_bucket.name)
        if days:
            out[r.segments.conversion_action_name][days] += r.metrics.conversions
    return out


def remove_soft(daily: dict[str, dict[date, dict]], soft: dict[str, dict[date, dict]]) -> None:
    """Odpočíta mäkké konverzie z denných čísel kampaní (na mieste). Výkon potom stojí len na nákupoch a dopytoch."""
    for cid, days in soft.items():
        for day, s in days.items():
            m = daily.get(cid, {}).get(day)
            if m:
                m["conv"] = max(m["conv"] - s["conv"], 0.0)
                m["value"] = max(m["value"] - s["value"], 0.0)


def fetch_daily(ga, customer_id: str, start: date, end: date) -> dict[str, dict[date, dict]]:
    query = f"""
        SELECT campaign.id, segments.date, metrics.cost_micros, metrics.clicks,
               metrics.conversions, metrics.conversions_value
        FROM campaign
        WHERE segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'
          AND campaign.experiment_type = 'BASE'
    """
    daily: dict[str, dict[date, dict]] = defaultdict(dict)
    for row in ga.search(customer_id=customer_id, query=query):
        daily[str(row.campaign.id)][date.fromisoformat(row.segments.date)] = {
            "cost": row.metrics.cost_micros / 1e6, "clicks": row.metrics.clicks,
            "conv": row.metrics.conversions, "value": row.metrics.conversions_value}
    return daily


def fetch_cpc(ga, customer_id: str, start: date, end: date) -> dict[str, tuple[float, int]]:
    """Náklady a kliky kampaní za okno (bez segmentu dňa, Google ich sčíta sám): kampaň → (náklady, kliky)."""
    query = f"""
        SELECT campaign.id, metrics.cost_micros, metrics.clicks
        FROM campaign
        WHERE segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'
          AND campaign.experiment_type = 'BASE' AND metrics.clicks > 0
    """
    return {str(r.campaign.id): (r.metrics.cost_micros / 1e6, r.metrics.clicks)
            for r in ga.search(customer_id=customer_id, query=query)}


def fetch_hard_conversions(ga, customer_id: str, start: date, end: date) -> dict[str, tuple[float, float]]:
    """Tvrdé konverzie a ich hodnota za okno: kampaň → (konverzie, hodnota), bez mäkkých akcií (SOFT_CATEGORIES).

    Zvlášť od fetch_cpc: segment konverznej akcie sa nedá spojiť s nákladmi ani klikmi."""
    out: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0])
    for r in ga.search(customer_id=customer_id, query=f"""
        SELECT campaign.id, segments.conversion_action_category, metrics.conversions, metrics.conversions_value
        FROM campaign
        WHERE segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'
          AND campaign.experiment_type = 'BASE' AND metrics.conversions > 0
    """):
        if r.segments.conversion_action_category.name in SOFT_CATEGORIES:
            continue
        out[str(r.campaign.id)][0] += r.metrics.conversions
        out[str(r.campaign.id)][1] += r.metrics.conversions_value
    return {cid: (conv, value) for cid, (conv, value) in out.items()}


def marginal_cpc(clicks: int, conv: float, value: float, has_value: bool, margin: float | None, vat: float,
                 goal_cpa: float | None) -> dict | None:
    """Hraničné CPC bežiacej kampane (časť 1c): cena za klik, pri ktorej je kampaň na nule.

    E-shop s maržou: hodnota ÷ kliky ÷ DPH × marža (zisk po reklame nula). Lead gen s cieľovou cenou za
    konverziu: cieľ × konverzie ÷ kliky (CPC, pri ktorom kampaň cieľ ešte plní). Pomery zo súčtov za okno.
    Vracia None bez marže / cieľa alebo bez klikov; {"cpc": None, "note"} pod MARGINAL_MIN_CONV konverziami;
    inak {"cpc", "low", "high", "kind"}, kde low–high je 95 % interval z počtu konverzií (Poisson, normálne
    priblíženie) a vypĺňa sa len pod MIN_CONV_FOR_TARGET konverziami, keď je bod sám priveľmi neistý.
    """
    if not clicks:
        return None
    if has_value and margin:
        per_conv, kind = (value / conv / vat * margin if conv else 0.0), "bod zvratu"
    elif not has_value and goal_cpa:
        per_conv, kind = goal_cpa, "pri cieľovej cene za konverziu"
    else:
        return None
    if conv < MARGINAL_MIN_CONV or per_conv <= 0:
        return {"cpc": None, "kind": kind,
                "note": f"málo dát ({sk_num(conv, 1)} konverzií za {CAP_WINDOW_DAYS} dní)"}
    out = {"cpc": per_conv * conv / clicks, "low": None, "high": None, "kind": kind}
    if conv < MIN_CONV_FOR_TARGET:
        half = 1.96 * math.sqrt(conv)
        out["low"], out["high"] = per_conv * max(conv - half, 0.0) / clicks, per_conv * (conv + half) / clicks
    return out


def marginal_cpc_cell(m: dict | None) -> str:
    """Bunka stĺpca „Hraničné CPC“."""
    if m is None:
        return "—"
    if m["cpc"] is None:
        return m["note"]
    if m["low"] is not None:
        return f"{sk_num(m['cpc'], 2)} ({sk_num(m['low'], 2)}–{sk_num(m['high'], 2)})"
    return sk_num(m["cpc"], 2)


def cap_vs_marginal(cap: float | None, m: dict | None) -> str:
    """Poznámka k stropu oproti hraničnému CPC. Prázdna, keď strop alebo hraničné CPC chýba, alebo strop
    neprevyšuje hornú hranicu intervalu (pri málo konverziách sa nedá povedať, že je nad)."""
    if not cap or not m or m["cpc"] is None:
        return ""
    if cap > (m["high"] if m["high"] is not None else m["cpc"]):
        return (f"; strop {sk_num(cap, 2)} je nad hraničným CPC {sk_num(m['cpc'], 2)} ({m['kind']}): pred stratovým "
                f"klikom nechráni")
    return ""


def fetch_impression_share(ga, customer_id: str, start: date, end: date) -> dict[str, dict]:
    """Podiel zobrazení za celé okno (pomery sa nedajú sčítať po dňoch). Display má vlastné metriky."""
    query = f"""
        SELECT campaign.id, metrics.search_impression_share, metrics.search_budget_lost_impression_share,
               metrics.search_rank_lost_impression_share, metrics.content_budget_lost_impression_share,
               metrics.search_top_impression_share, metrics.search_absolute_top_impression_share,
               metrics.content_rank_lost_impression_share
        FROM campaign
        WHERE segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'
          AND campaign.experiment_type = 'BASE'
    """
    out = {}
    for row in ga.search(customer_id=customer_id, query=query):
        m = row.metrics
        out[str(row.campaign.id)] = {
            "share": m.search_impression_share,
            # Podiel podľa miesta na stránke: brand na cieľový podiel sa hodnotí tam, kam cieľ mieri.
            "share_by_location": {"ANYWHERE_ON_PAGE": m.search_impression_share,
                                  "TOP_OF_PAGE": m.search_top_impression_share,
                                  "ABSOLUTE_TOP_OF_PAGE": m.search_absolute_top_impression_share},
            "lost_budget": max(m.search_budget_lost_impression_share, m.content_budget_lost_impression_share),
            "lost_rank": max(m.search_rank_lost_impression_share, m.content_rank_lost_impression_share)}
    return out


def fetch_lag_curve(ga, customer_id: str, today: date, prefix: str | None, has_value: bool
                    ) -> tuple[list[tuple[int, float]], dict[str, float]]:
    """Dobiehanie konverzií z klikov spred 60–150 dní.

    Vracia (krivka účtu [(dní od kliku, podiel, ktorý dovtedy dobehol)], podiel neskorých konverzií po kampaniach).
    Neskorá = 7 a viac dní po kliku; podiel sa ráta z počtu konverzií a len pri kampani s LATE_MIN_CONV+.
    """
    start, end = today - timedelta(days=150), today - timedelta(days=60)
    query = f"""
        SELECT campaign.id, campaign.name, segments.conversion_lag_bucket, metrics.conversions,
               metrics.conversions_value
        FROM campaign
        WHERE segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'
          AND campaign.experiment_type = 'BASE'
    """
    by_days: dict[int, float] = defaultdict(float)
    per_campaign: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0])     # [všetky, neskoré]
    for row in ga.search(customer_id=customer_id, query=query):
        if prefix and not row.campaign.name.startswith(prefix):
            continue
        days = LAG_BUCKET_DAYS.get(row.segments.conversion_lag_bucket.name)
        if days:
            by_days[days] += row.metrics.conversions_value if has_value else row.metrics.conversions
            counts = per_campaign[str(row.campaign.id)]
            counts[0] += row.metrics.conversions
            if days >= LATE_LAG_DAYS:
                counts[1] += row.metrics.conversions
    late = {cid: n_late / n for cid, (n, n_late) in per_campaign.items() if n >= LATE_MIN_CONV}
    total = sum(by_days.values())
    if total <= 0:
        return [], late
    curve, running = [], 0.0
    for days in sorted(by_days):
        running += by_days[days]
        curve.append((days, running / total))
    return curve, late


def fetch_simulations(ga, customer_id: str) -> dict[str, list[dict]]:
    """Simulácie Googlu podľa kampane: rozpočet a cieľ. Metóda UNIFORM má body v absolútnych hodnotách cieľa.

    tCPA má aj metódu SCALING: body sú násobky dnešného cieľa (0,75×, 1×, 1,25×…), cieľ kampane aj jej skupín sa
    v nej škáluje spolu. Uložíme násobok a na eurá ho prepočíta `response` z cieľa kampane. Pre tROAS ani rozpočet
    Google násobok v bodoch nemá (Google Ads API v23–v26), tam ostáva len UNIFORM. Kampaň môže mať simuláciu cieľa
    len v tvare SCALING; skript ju predtým zahodil ako „bez simulácie“."""
    query = """
        SELECT campaign_simulation.campaign_id, campaign_simulation.type, campaign_simulation.modification_method,
               campaign_simulation.start_date, campaign_simulation.end_date,
               campaign_simulation.budget_point_list.points,
               campaign_simulation.target_roas_point_list.points,
               campaign_simulation.target_cpa_point_list.points
        FROM campaign_simulation
    """
    sims: dict[str, list[dict]] = defaultdict(list)
    for row in ga.search(customer_id=customer_id, query=query):
        s = row.campaign_simulation
        kind, method = s.type_.name, s.modification_method.name
        scaling = method == "SCALING" and kind == "TARGET_CPA"
        if (method != "UNIFORM" and not scaling) or kind not in ("BUDGET", "TARGET_ROAS", "TARGET_CPA"):
            continue
        if kind == "BUDGET":
            points = [{"x": p.budget_amount_micros / 1e6, "cost": p.cost_micros / 1e6, "clicks": float(p.clicks),
                       "conv": p.biddable_conversions, "value": p.biddable_conversions_value}
                      for p in s.budget_point_list.points]
        elif kind == "TARGET_ROAS":
            points = [{"x": p.target_roas, "cost": p.cost_micros / 1e6, "clicks": float(p.clicks),
                       "conv": p.biddable_conversions, "value": p.biddable_conversions_value}
                      for p in s.target_roas_point_list.points]
        else:
            points = [{"x": p.target_cpa_scaling_modifier if scaling else p.target_cpa_micros / 1e6,
                       "cost": p.cost_micros / 1e6, "clicks": float(p.clicks),
                       "conv": p.biddable_conversions, "value": p.biddable_conversions_value}
                      for p in s.target_cpa_point_list.points]
        if len(points) >= 2:
            sims[str(s.campaign_id)].append({"kind": kind, "start": s.start_date, "end": s.end_date,
                                             "scaling": scaling, "points": sorted(points, key=lambda p: p["x"])})
    return sims


def read_archive(client: str) -> list[dict]:
    path = ARCHIVE_DIR / f"{client}.csv"
    if not path.exists():
        return []
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def small_budget_changes(rows: list[dict]) -> set[str]:
    """event_id zmien rozpočtu, ktoré čakaciu dobu nespúšťajú: čistá zmena za posledných BUDGET_NET_DAYS dní
    (nová suma oproti sume pred prvou zmenou v tom okne) je najviac BUDGET_NET_CHANGE.

    Čistá zmena, nie jednotlivý zápis: dve úpravy po +10 % do dvoch týždňov sú spolu +21 % a druhá čakanie spustí.
    Nový rozpočet (bez sumy „pred“) a nečitateľná suma sa berú ako veľká zmena.
    """
    def amount(text: str) -> float | None:
        try:
            return float(text.replace(",", ".")) if text else None
        except ValueError:
            return None

    events: dict[str, list[tuple[str, dict]]] = defaultdict(list)
    for r in rows:
        if r["paka"] == "rozpocet":
            for cid in r["kampan_id"].split(";"):
                if cid:
                    events[cid].append((r["cas"], r))
    small_per_campaign: dict[str, set[str]] = defaultdict(set)
    big: set[str] = set()
    for cid, items in events.items():
        items.sort(key=lambda x: x[0])
        for when, r in items:
            moment = datetime.fromisoformat(when)
            window = [x for t, x in items if moment - timedelta(days=BUDGET_NET_DAYS) < datetime.fromisoformat(t) <= moment]
            first_old, new = amount(window[0]["pred"]), amount(r["po"])
            if first_old and new is not None and abs(new / first_old - 1) <= BUDGET_NET_CHANGE:
                small_per_campaign[r["event_id"]].add(cid)
            else:
                big.add(r["event_id"])
    # Zdieľaný rozpočet je jeden zápis pre viac kampaní; malý je len vtedy, keď je malý pre všetky.
    return {event_id for event_id in small_per_campaign if event_id not in big}


def change_days(client: str, levers: set[str], rows: list[dict] | None = None,
                small_budget: set[str] = frozenset()) -> dict[str, dict[date, list[str]]]:
    """kampan_id → {deň zásahu z `levers`: páky toho dňa} z archívu zmien, všetky dni.

    Zmena rozpočtu zo `small_budget` sa vedie ako páka SMALL_BUDGET_LEVER (poznámka, nie čakanie).
    """
    rows = read_archive(client) if rows is None else rows
    by_campaign: dict[str, dict[date, set]] = defaultdict(lambda: defaultdict(set))
    for r in rows:
        lever = SMALL_BUDGET_LEVER if r["event_id"] in small_budget else r["paka"]
        if lever in levers:
            for cid in r["kampan_id"].split(";"):
                if cid:
                    by_campaign[cid][date.fromisoformat(r["cas"][:10])].add(lever)
    return {cid: {day: sorted(found) for day, found in days.items()} for cid, days in by_campaign.items()}


def last_changes(client: str, levers: set[str], rows: list[dict] | None = None,
                 small_budget: set[str] = frozenset()) -> dict[str, tuple[date, list[str]]]:
    """kampan_id → (deň posledného zásahu z `levers`, páky toho dňa) z archívu zmien.

    Na čakaciu dobu nestačí (zásahy majú rôzne dlhé čakanie, staršia zmena cieľa môže čakať dlhšie než novší
    rozpočet), tam sa berú všetky dni z change_days().
    """
    return {cid: (max(days), days[max(days)])
            for cid, days in change_days(client, levers, rows, small_budget).items()}


# ---------- výpočty ----------

def window_sum(series: dict[date, dict], start: date, end: date) -> dict:
    total = {"cost": 0.0, "clicks": 0.0, "conv": 0.0, "value": 0.0}
    day = start
    while day <= end:
        m = series.get(day)
        if m:
            for k in total:
                total[k] += m[k]
        day += timedelta(days=1)
    return total


def arrived_share(curve: list[tuple[int, float]], age_days: int) -> float:
    """Podiel konverzií, ktoré z kliku starého `age_days` už dobehli. Košík rátame až po jeho hornej hranici."""
    share = 0.0
    for days, cumulative in curve:
        if days <= age_days:
            share = cumulative
    return share


def maturity(curve: list[tuple[int, float]], series: dict[date, dict], start: date, end: date, today: date) -> float:
    """Zrelosť okna: priemer dobehnutého podielu po dňoch, vážený nákladmi dňa. 1.0, ak krivku nepoznáme."""
    if not curve:
        return 1.0
    weight = arrived = 0.0
    day = start
    while day <= end:
        cost = series.get(day, {}).get("cost", 0.0)
        weight += cost
        arrived += cost * arrived_share(curve, (today - day).days)
        day += timedelta(days=1)
    return arrived / weight if weight else 1.0


def target_ratio(kind: str, target: float, sums: dict, mature: float) -> tuple[float | None, float | None]:
    """(surové plnenie cieľa, plnenie po dozretí). 1.0 = presne na cieli, viac = lepšie než cieľ."""
    if not sums["cost"]:
        return None, None
    if kind == "roas":
        raw = (sums["value"] / sums["cost"]) / target
    else:
        raw = target / (sums["cost"] / sums["conv"]) if sums["conv"] else 0.0
    return raw, raw / mature if mature else raw


def interpolate(points: list[dict], x: float) -> dict | None:
    """Lineárna interpolácia bodov simulácie. None mimo rozsahu simulácie."""
    if x < points[0]["x"] or x > points[-1]["x"]:
        return None
    for a, b in zip(points, points[1:]):
        if a["x"] <= x <= b["x"]:
            t = 0.0 if b["x"] == a["x"] else (x - a["x"]) / (b["x"] - a["x"])
            return {k: a[k] + (b[k] - a[k]) * t for k in ("cost", "clicks", "conv", "value")}
    return dict(points[-1])


def rel(after: float, before: float) -> float | None:
    return None if not before else (after - before) / before


def response(sim: dict, campaign: dict, has_value: bool) -> dict | None:
    """Odozva podľa simulácie: +20 % rozpočtu alebo uvoľnenie cieľa o 10 %."""
    kind, points = sim["kind"], sim["points"]
    if kind == "BUDGET":
        now, new, lever = campaign["budget"], campaign["budget"] * SIM_BUDGET_UP, "rozpočet"
    elif kind == "TARGET_ROAS" and campaign["target_kind"] == "roas":
        now, new, lever = campaign["target"], campaign["target"] * SIM_TARGET_LOOSEN, "tROAS"
    elif kind == "TARGET_CPA" and campaign["target_kind"] == "cpa":
        now, new, lever = campaign["target"], campaign["target"] / SIM_TARGET_LOOSEN, "tCPA"
    else:
        return None
    if sim.get("scaling"):
        # Body sú násobky dnešného cieľa: na eurá ich prepočíta cieľ, s ktorým kampaň dnes ide do aukcie.
        points = [p | {"x": p["x"] * now} for p in points]
    base, changed = interpolate(points, now), interpolate(points, new)
    if base is None or changed is None:
        return {"lever": lever, "now": now, "new": new, "out_of_range": True, "start": sim["start"], "end": sim["end"],
                "range": [points[0]["x"], points[-1]["x"]]}
    # Kampane optimalizované na počet konverzií majú v simulácii nulovú hodnotu: vtedy rátame konverzie.
    by_value = has_value and any(p["value"] > 0 for p in points)
    gain_key = "value" if by_value else "conv"
    d_cost, d_gain = changed["cost"] - base["cost"], changed[gain_key] - base[gain_key]
    if by_value:
        marginal = d_gain / d_cost if d_cost > 0 else None                  # výnos z ďalšieho eura
        average = base["value"] / base["cost"] if base["cost"] else None
    else:
        marginal = d_cost / d_gain if d_gain > 0 else None                  # cena ďalšej konverzie
        average = base["cost"] / base["conv"] if base["conv"] else None
    return {"lever": lever, "now": now, "new": new, "start": sim["start"], "end": sim["end"], "by_value": by_value,
            "weak": any(p["conv"] > 0 for p in points) and base["conv"] < WEAK_SIM_CONV,
            "cost": rel(changed["cost"], base["cost"]), "gain": rel(changed[gain_key], base[gain_key]),
            "clicks": rel(changed["clicks"], base["clicks"]), "d_cost": d_cost, "d_gain": d_gain,
            "marginal": marginal, "average": average, "base": base}


def target_wait_days(c: dict) -> int | None:
    """Odhad: koľko dní kampaň (pri portfóliu všetky jeho kampane) zbiera TARGET_WAIT_CONV konverzií pri tempe
    okna, najviac TARGET_WAIT_MAX_DAYS. None bez konverzií v okne (potom platí strop). Na plán (rast po fázach);
    aktuálny verdikt počíta skutočné konverzie po zásahu (wait_end)."""
    daily = c.get("pool_conv", c["main"]["conv"]) / WINDOW_DAYS
    if daily <= 0:
        return None
    return min(TARGET_WAIT_MAX_DAYS, int(-(-TARGET_WAIT_CONV // daily)))   # zaokrúhlené nahor


def cooldown_days(c: dict, levers: list[str] | set[str] = ()) -> int:
    """Čakacia doba kampane po zásahu: 14 dní, 7 pri 100+ konverziách. Po zmene cieľa alebo stratégie aspoň čas na
    50 konverzií, najviac 30 dní. +7 pri neskorých konverziách."""
    days = COOLDOWN_DAYS_HIGH_VOLUME if c["main"]["conv"] >= HIGH_VOLUME_CONV else COOLDOWN_DAYS
    if TARGET_WAIT_LEVERS & set(levers):
        days = max(days, int(target_wait_days(c) or TARGET_WAIT_MAX_DAYS))
    if (c.get("late_share") or 0.0) >= LATE_SHARE:
        days += LATE_EXTRA_DAYS
    return days


def wait_end(c: dict, day: date, levers: list[str], today: date) -> tuple[date, str]:
    """Koniec čakacej doby po zásahu `day` a doplnok do dôvodu (prázdny pri zásahu bez čakania na konverzie).

    Po zmene cieľa alebo stratégie: skutočné konverzie od dňa po zásahu z dennej série `conv_series` (pri portfóliu
    súčet jeho kampaní), aspoň 14 / 7 dní, najviac TARGET_WAIT_MAX_DAYS, +7 pri neskorých konverziách. Séria končí
    pred dobiehajúcimi dňami (`series_end`): 50 konverzií musia ukázať dozreté dni, odhad čakanie neukončí. Kým ich
    kampaň nemá, koniec sa odhadne z tempa po zásahu (od TARGET_RATE_MIN_DAYS dní), inak z tempa okna, a to od dnes
    (chýbajúce dni ukáže beh až po ich dozretí). Bez série (plán rastu, staršie volania) odhad cooldown_days."""
    late = LATE_EXTRA_DAYS if (c.get("late_share") or 0.0) >= LATE_SHARE else 0
    base = COOLDOWN_DAYS_HIGH_VOLUME if c["main"]["conv"] >= HIGH_VOLUME_CONV else COOLDOWN_DAYS
    if not TARGET_WAIT_LEVERS & set(levers):
        return day + timedelta(days=base + late), ""
    series = c.get("conv_series")
    if series is None:
        cooldown = cooldown_days(c, levers)
        if cooldown <= cooldown_days(c):
            return day + timedelta(days=cooldown), ""
        if target_wait_days(c) is None:
            return day + timedelta(days=cooldown), (f" (po zmene cieľa {TARGET_WAIT_CONV} konverzií, kampaň v okne "
                                                    f"žiadnu nemá; najviac {TARGET_WAIT_MAX_DAYS} dní)")
        per_day = c.get("pool_conv", c["main"]["conv"]) / WINDOW_DAYS
        return day + timedelta(days=cooldown), (
            f" ({TARGET_WAIT_CONV} konverzií po zmene cieľa pri {sk_num(per_day, 1)} denne"
            + (f", najviac {TARGET_WAIT_MAX_DAYS} dní" if target_wait_days(c) == TARGET_WAIT_MAX_DAYS else "") + ")")
    counted_to = c["series_end"]
    got, reached, d = 0.0, None, day + timedelta(days=1)
    while d <= counted_to:
        got += series.get(d, 0.0)
        if got >= TARGET_WAIT_CONV:
            reached = d
            break
        d += timedelta(days=1)
    cap = day + timedelta(days=TARGET_WAIT_MAX_DAYS)
    if reached:
        conv_end = reached + timedelta(days=1)
        text = f"{TARGET_WAIT_CONV} konverzií po zmene nazbierala {reached.isoformat()}"
    else:
        observed = (counted_to - day).days
        after = observed >= TARGET_RATE_MIN_DAYS and got > 0
        rate = got / observed if after else c.get("pool_conv", c["main"]["conv"]) / WINDOW_DAYS
        conv_end = today + timedelta(days=math.ceil((TARGET_WAIT_CONV - got) / rate)) if rate > 0 else cap
        text = (f"po zmene {sk_num(got, 1)} z {TARGET_WAIT_CONV} konverzií v dozretých dňoch do "
                f"{counted_to.isoformat()}, "
                + (f"ďalej {sk_num(rate, 1)} denne podľa tempa {'po zmene' if after else 'okna'}" if rate > 0
                   else "kampaň v okne konverzie nemá"))
    until = min(cap, max(day + timedelta(days=base), conv_end))
    if until == cap and conv_end >= cap:
        text += f", najviac {TARGET_WAIT_MAX_DAYS} dní"
    elif until > conv_end:
        text += f", platí minimum {base} dní"
    return until + timedelta(days=late), f" ({text})"


def decide(c: dict, today: date) -> tuple[str, str]:
    """Verdikt a dôvod pre jednu kampaň. Čakanie má prednosť, ale dôvod uvedie aj to, čo by vyšlo bez neho."""
    system_status = c.get("system_status") or ""
    if system_status.startswith("MISCONFIGURED"):
        c["underlying"] = "PREVERIŤ"
        return "PREVERIŤ", (f"Google hlási stratégiu ako chybne nastavenú ({system_status}), často chýba konverzná "
                            f"akcia pre cieľ kampane; najprv opraviť, verdikt o rozpočte a cieli až potom")
    verdict, reason = decide_lever(c)
    c["underlying"] = verdict
    volume = c.get("pool_conv", c["main"]["conv"])
    if (own_target(c) and c["target_kind"] == "roas" and verdict != "MÁLO DÁT" and volume < MIN_CONV_FOR_TROAS):
        reason += (f". Pod štandardom pre tROAS: {sk_num(volume, 1)} z {MIN_CONV_FOR_TROAS} konverzií "
                   f"za {WINDOW_DAYS} dní, plnenie cieľa stojí na tenkom podklade")
    wait = None
    late = c.get("late_share") or 0.0
    late_text = ""
    if late >= LATE_SHARE:
        late_text = f" (+{LATE_EXTRA_DAYS}, lebo {late * 100:.0f} % konverzií príde 7 a viac dní po kliku)"
    # Všetky zásahy, nielen posledný: staršia zmena cieľa (čaká na 50 konverzií) môže skončiť neskôr než novší rozpočet.
    changes = c.get("changes") or (dict([c["last_change"]]) if c.get("last_change") else {})
    ends = sorted(((*wait_end(c, day, levers, today), day, levers) for day, levers in changes.items()),
                  key=lambda x: (x[0], x[2]))
    if ends:
        until, conv_text, day, levers = ends[-1]
        if today < until:
            c["wait_until"] = until
            latest = max(changes)
            later = (f"; neskorší zásah {latest.isoformat()} ({', '.join(changes[latest])}) by čakal kratšie"
                     if latest > day else "")
            wait = (f"zásah {day.isoformat()} ({', '.join(levers)}), čakacia doba {(until - day).days} dní{conv_text}"
                    f"{late_text}, hodnotiť od {until.isoformat()}{later}")
    if wait is None and ("BIDDING_STRATEGY_LEARNING" in c["reasons"] or system_status.startswith("LEARNING")):
        lc = c.get("learning")
        if lc and lc["overdue"]:
            since = (f"od {lc['since'].isoformat()} (posledná zmena stratégie, stavu či konverzných cieľov)" if lc["known"] else
                     f"najmenej od {lc['since'].isoformat()} (začiatok archívu zmien)")
            return "PREVERIŤ", (f"Google hlási učenie {since}, teda {lc['days']} dní; očakávané ~{lc['expected']:.0f} "
                                f"dní (menšie z {LEARNING_CONV} konverzií pri {sk_num(lc['daily'], 1)} denne a "
                                f"{LEARNING_CYCLES} cyklov po {sk_num(lc['cycle'], 1)} dňa). Dlhé učenie býva príliš "
                                f"prísny cieľ, málo konverzií alebo opakované zmeny (aj na portfóliu, tie archív "
                                f"nevidí). Bez učenia by vyšlo {verdict}: {reason}")
        wait = "Google hlási, že sa stratégia učí" + (
            f" ({lc['days']} dní, očakávané ~{lc['expected']:.0f})" if lc and lc["known"] else "")
    if wait:
        return "ČAKAŤ", f"{wait}. Bez čakania by vyšlo {verdict}: {reason}"
    return verdict, reason


TARGET_VERDICTS = {"UVOĽNIŤ CIEĽ", "ZVÝŠIŤ CIEĽ"}


def portfolio_view(members: list[dict]) -> dict:
    """Portfólio ako jedna kampaň pre decide_lever: súčty výkonu a rozpočtov, straty a zrelosť vážené nákladmi."""
    first = members[0]
    keys = ("cost", "clicks", "conv", "value")
    main = {k: sum(c["main"].get(k, 0.0) for c in members) for k in keys}
    recent = {k: sum(c["recent"].get(k, 0.0) for c in members) for k in keys}

    def weighted(key: str, window: str = "main") -> float:
        cost = sum(c[window]["cost"] for c in members)
        return sum(c.get(key, 0.0) * c[window]["cost"] for c in members) / cost if cost else 0.0

    _, r30 = target_ratio(first["target_kind"], first["target"], main, weighted("mature_main") or 1.0)
    _, r14 = target_ratio(first["target_kind"], first["target"], recent, weighted("mature_recent", "recent") or 1.0)
    budget, daily = sum(c["budget"] for c in members), sum(c["daily_cost"] for c in members)
    return {"budget": budget, "daily_cost": daily, "utilization": daily / budget if budget else 0.0,
            "reasons": [], "lost_budget": weighted("lost_budget"), "lost_rank": weighted("lost_rank"),
            "channel": None, "shared": False, "brand_tis": False,
            "target_kind": first["target_kind"], "target": first["target"], "target_source": "portfólio",
            "portfolio_name": first.get("portfolio_name"), "pool_size": first.get("pool_size"),
            "pool_conv": first.get("pool_conv"), "main": main, "recent": recent, "ratio_main": r30, "ratio_recent": r14,
            "dominant": next((c["dominant"] for c in members if c.get("dominant")), None)}


def reconcile_portfolios(rows: list[dict], today: date) -> None:
    """Cieľ portfólia je jeden pre všetky jeho kampane: krok cieľa (UVOĽNIŤ / ZVÝŠIŤ) sa posúdi za portfólio ako celok.

    Kampane ostávajú rozpadom. Krok, ktorý vychádza aj za celok, dostane spoločný návrh (urobiť raz). Krok, ktorý za
    celok nevychádza alebo ide proti inej kampani, je PREVERIŤ s vysvetlením. Kampaň portfólia v čakacej dobe
    pozdrží krok cieľa aj ostatným (zmena by zasiahla aj ju). Rozpočty ostávajú po kampaniach."""
    groups: dict[str, list[dict]] = defaultdict(list)
    for c in rows:
        if c.get("target_source") == "portfólio" and c.get("pool_size", 1) > 1:
            groups[c["portfolio"]].append(c)
    for members in groups.values():
        steps = [c for c in members if c["verdict"] in TARGET_VERDICTS]
        if not steps:
            continue
        name, n = members[0].get("portfolio_name", ""), members[0].get("pool_size", len(members))
        whole, whole_reason = decide_lever(portfolio_view(members))
        waiting = [c for c in members if c.get("wait_until") and c["wait_until"] > today]
        others = "; ".join(f"{c['name']} {c['verdict']}" for c in members)
        opposite = len({c["verdict"] for c in steps}) > 1        # jedna kampaň uvoľniť, iná zvýšiť
        for c in steps:
            own = f"{c['verdict']}: {c['reason']}"
            if waiting:
                until = max(w["wait_until"] for w in waiting)
                c["verdict"], c["wait_until"] = "ČAKAŤ", until
                c["reason"] = (f"kampaň {', '.join(w['name'] for w in waiting)} toho istého portfólia {name} je v čakacej "
                               f"dobe do {until.isoformat()}; krok cieľa portfólia by zasiahol aj ju. Bez čakania by "
                               f"vyšlo {own}")
            elif whole == c["verdict"] and not opposite:
                c["reason"] = (f"portfólio {name} ako celok ({n} kampaní): {whole_reason}. Krok urob raz za portfólio. "
                               f"Kampaň samotná: {c['reason']}")
            else:
                c["verdict"], c["portfolio_conflict"] = "PREVERIŤ", True
                c["reason"] = (f"cieľ portfólia {name} je spoločný pre {n} kampaní a za portfólio ako celok vychádza "
                               f"{whole} ({whole_reason}); kampane: {others}. Krok cieľa pre jednu kampaň urobiť nedá: "
                               f"rozhodni za portfólio, prípadne kampaň presuň do vlastného portfólia. "
                               f"Kampaň samotná: {own}")


def freeze_until(rows: list[dict]) -> date | None:
    """Koniec najdlhšej čakacej doby, ak čaká aspoň FREEZE_SHARE kampaní (najmenej dve). Inak None."""
    waiting = [c for c in rows if c.get("verdict") == "ČAKAŤ"]
    if len(waiting) < 2 or len(waiting) < FREEZE_SHARE * len(rows):
        return None
    dates = [c["wait_until"] for c in waiting if c.get("wait_until")]
    return max(dates) if dates else None


def own_target(c: dict) -> bool:
    """Cieľ je nastavenie v Google Ads (kampane alebo portfólia), nie cieľ účtu z briefu."""
    return c.get("target_source") in ("kampaň", "portfólio", "skupiny")


def status_note(c: dict) -> str:
    """Stav stratégie podľa Googlu, ktorý vysvetľuje verdikt (strop CPC, málo vyhľadávaní). Prázdny, ak nie je čo."""
    status = c.get("system_status") or ""
    if status == "LIMITED_BY_CPC_BID_CEILING":
        cap = f" {sk_num(c['cap'], 2)}" if c.get("cap") else ""
        cpc = c["main"]["cost"] / c["main"]["clicks"] if c["main"].get("clicks") else None
        cpc_text = f" pri priemernom CPC {sk_num(cpc, 2)}" if cpc else ""
        return (f"Google hlási, že ju brzdí strop CPC{cap}{cpc_text}; na hodnotení stráca "
                f"{c.get('lost_rank', 0) * 100:.0f} % zobrazení. Zvýšenie stropu je zásah do ponúk (čakacia doba)")
    if status == "LIMITED_BY_INVENTORY":
        return "Google hlási málo vyhľadávaní; rozpočet ani cieľ veľa objemu nepridajú"
    return ""


def window_tail(lag: dict[int, float], window: int) -> float | None:
    """Podiel konverzií akcie v poslednej tretine konverzného okna (košíky, ktoré celé ležia v nej). None pod
    WINDOW_MIN_CONV konverziami alebo bez okna."""
    total = sum(lag.values())
    if not window or total < WINDOW_MIN_CONV:
        return None
    lowers = dict(zip(sorted(LAG_BUCKET_DAYS.values()), [0] + sorted(LAG_BUCKET_DAYS.values())[:-1]))
    tail = sum(conv for upper, conv in lag.items()
               if lowers[upper] >= window * WINDOW_TAIL_FROM and upper <= window)
    return tail / total


def cycle_days(curve: list[tuple[int, float]]) -> float | None:
    """Konverzný cyklus = priemerné oneskorenie konverzie z krivky účtu (stred košíka), aspoň 1 deň."""
    if not curve:
        return None
    mean, prev_days, prev_share = 0.0, 0, 0.0
    for days, cumulative in curve:
        mean += (cumulative - prev_share) * (prev_days + days) / 2
        prev_days, prev_share = days, cumulative
    return max(1.0, mean)


def learning_check(daily_conv: float, cycle: float | None, since: date | None, today: date) -> dict | None:
    """Očakávaná dĺžka učenia a či ju kampaň prekročila. None bez krivky oneskorenia alebo bez začiatku."""
    if cycle is None or since is None:
        return None
    expected = LEARNING_CYCLES * cycle
    if daily_conv > 0:
        expected = min(LEARNING_CONV / daily_conv, expected)
    days = (today - since).days
    return {"days": days, "expected": expected,
            "overdue": days >= LEARNING_MIN_DAYS and days > LEARNING_SLACK * expected}


def weekly_conv(series: dict[date, dict], end: date) -> list[float]:
    """Konverzie v štyroch týždňoch končiacich dňom `end` (od najstaršieho)."""
    return [window_sum(series, end - timedelta(days=7 * (4 - i) - 1), end - timedelta(days=7 * (3 - i)))["conv"]
            for i in range(4)]


def start_strategy(clicks_month: float) -> str:
    """Štart nebrandovej Search alebo Shopping kampane bez dát (bidding playbook, „Štart bez dát“).
    Rozhoduje počet klikov zaokrúhlený tak, ako ho text vypíše: medzivýpočet 499,99999999999994 by inak dal
    „500 klikov mesačne, pod 500“ a Max. kliknutia."""
    low = round(clicks_month) < START_MIN_CLICKS
    return (f"{'Max. kliknutia so stropom CPC' if low else 'Manual CPC'} ({sk_num(clicks_month)} klikov mesačne, "
            f"{'pod' if low else 'od'} {START_MIN_CLICKS})")


def contact_note(contact: float, conv: float) -> str:
    """Lead gen: podiel kategórie „Kontakt“ na konverziách návrhu. Býva v nej skutočný dopyt aj klik na telefón či
    e-mail, preto nie je mäkká; od polovice treba najprv overiť, čo to je (klikov môže byť mnohonásobne viac
    než formulárov)."""
    share = contact / conv if conv else 0.0
    if not contact:
        return ""
    text = f". Kategória „Kontakt“ tvorí {share * 100:.0f} % konverzií ({sk_num(contact, 1)} z {sk_num(conv, 1)})"
    if share >= CONTACT_WARN_SHARE:
        text += ": najprv over, či sú to dopyty, alebo len kliky na telefón a e-mail"
    return text


def max_conv_ready(c: dict, has_value: bool) -> str:
    """Medzikrok Max. konverzie / hodnota bez cieľa od 15 konverzií (Search a Shopping na Manual CPC či Max. kliknutiach).
    Mimo neho: brand, zombie a iné kanály. Rovnomernosť sa nehodnotí, 3–4 konverzie týždenne sú náhoda."""
    from landing_page_priority import is_brand_campaign                 # import tu, ten modul importuje tento
    conv, name = c["main"]["conv"], c.get("name", "")
    if (c["strategy"] not in ("TARGET_SPEND", "MANUAL_CPC") or c.get("channel") not in CAP_CHANNELS
            or conv < MIN_CONV_FOR_MAXCONV or "zombie" in name.lower() or is_brand_campaign(name, [])):
        return ""
    kind = "Max. hodnota konverzií" if has_value else "Max. konverzie"
    quality = "" if has_value else " a kvalitu dopytov (/lead-review)"
    return (f"PRAH SPLNENÝ: {sk_num(conv, 1)} konverzií za {WINDOW_DAYS} dní (od {MIN_CONV_FOR_MAXCONV}); ďalší krok: "
            f"{kind} bez cieľa, najprv over spoľahlivé meranie (bidding playbook){quality}. "
            f"Zmena stratégie spúšťa čakaciu dobu, schvaľuje používateľ")


def target_ready(c: dict, has_value: bool, weeks: list[float]) -> str:
    """Kampaň bez vlastného cieľa, ktorá dosiahla prah pre cieľ (brána B4 plánu rozbehu). Prázdny reťazec inak.

    E-shop: od 50 konverzií tROAS. Lead gen: od 30 tCPA. Pod prahom medzikrok od 15 (max_conv_ready).
    Nerovnomerné týždne (niektorý pod polovicou priemeru) = podľa playbooku zatiaľ bez cieľa.
    """
    if c.get("brand_tis") or own_target(c) or c["strategy"] not in READY_STRATEGIES:
        return ""
    conv, mature = c["main"]["conv"], c.get("mature_main") or 1.0
    if has_value:
        if conv >= MIN_CONV_FOR_TROAS and c["main"]["cost"] and c["main"]["value"]:
            roas = c["main"]["value"] / mature / c["main"]["cost"]
            step = (f"tROAS {roas * (1 - START_BUFFER[1]) * 100:.0f}–{roas * (1 - START_BUFFER[0]) * 100:.0f} % "
                    f"(dosahovaný po dozretí {roas * 100:.0f} %)")
        else:
            return max_conv_ready(c, has_value)
    else:
        if conv < MIN_CONV_FOR_TARGET:
            return max_conv_ready(c, has_value)
        cpa = c["main"]["cost"] / (conv / mature)
        step = (f"tCPA {sk_num(cpa * (1 + START_BUFFER[0]), 2)}–{sk_num(cpa * (1 + START_BUFFER[1]), 2)} "
                f"(dosahovaná po dozretí {sk_num(cpa, 2)}); pri lead gene najprv over kvalitu dopytov (/lead-review)")
    weekly = "/".join(sk_num(w, 0) for w in weeks)
    if weeks and min(weeks) < UNEVEN_WEEK * sum(weeks) / len(weeks):
        return (f"PRAH SPLNENÝ NEROVNOMERNE: {sk_num(conv, 1)} konverzií za {WINDOW_DAYS} dní, po týždňoch {weekly}; "
                f"podľa playbooku zatiaľ bez cieľa, znova o mesiac")
    return (f"PRAH SPLNENÝ: {sk_num(conv, 1)} konverzií za {WINDOW_DAYS} dní, po týždňoch {weekly}; ďalší krok: "
            f"{step}. Zmena stratégie spúšťa čakaciu dobu, schvaľuje používateľ")


def cap_check(c: dict, cost90: float, clicks90: int) -> dict | None:
    """Strop CPC oproti priemernému CPC za 90 dní (časť 1c). None pre kampaň, ktorej sa kontrola netýka.

    Vracia {"state", "ratio", "cpc", "clicks", "text"}. Stavy pri tROAS/tCPA a Max. konverziách/hodnote:
    PRÍLIŠ TESNÝ (pod 1,5×), TESNÝ (1,5–2×, v poriadku len ako zámer proti rastu CPC), V PÁSME (2–4×),
    BEZ ÚČINKU (nad 4×), BEZ STROPU. Pri Max. kliknutiach a brande na podiel zobrazení je strop hlavné nastavenie:
    CHÝBA, ZÁMER (do 4×), BEZ ÚČINKU. MÁLO KLIKOV, keď priemer stojí na menej než CAP_MIN_CLICKS klikoch.
    NEPLATÍ: Search na portfóliu Max. konverzií/hodnoty bez cieľa, kde Google strop ignoruje (CAP_IGNORED); bez
    stropu tam skript hygienický strop nenavrhuje, lebo by nič neobmedzil.
    Ručná CPC (ponuky sú strop samy) a kanály bez stropu (PMax, Display, Video) sa nekontrolujú.
    """
    if c.get("channel") not in CAP_CHANNELS or c["strategy"] == "MANUAL_CPC":
        return None
    cap, design = c.get("cap"), c["strategy"] in CAP_BY_DESIGN
    if not cap and not design and c["strategy"] not in (
            "TARGET_ROAS", "TARGET_CPA", "MAXIMIZE_CONVERSION_VALUE", "MAXIMIZE_CONVERSIONS"):
        return None
    cpc = cost90 / clicks90 if clicks90 else None
    out = {"ratio": cap / cpc if cap and cpc else None, "cpc": cpc, "clicks": clicks90}
    where = f" na portfóliu {c['portfolio_name']}" if c.get("portfolio_name") else ""
    limited = (". Google hlási, že strop kampaň brzdí" if c.get("system_status") == "LIMITED_BY_CPC_BID_CEILING"
               else "")
    ignored = c["channel"] == "SEARCH" and c["strategy"] in CAP_IGNORED and not own_target(c)
    protect = ("ak ochranu treba: Max. kliknutia so stropom, alebo cieľ na portfóliu (tCPA od 30, tROAS od 50 "
               "konverzií), pri ktorom strop drží")
    if ignored and cap:
        return out | {"state": "NEPLATÍ",
                      "text": f"strop{where} Google v Searchi pri Max. konverziách/hodnote bez cieľa ignoruje "
                              f"(dokumentácia Google Ads API; v účtoch kliky aj niekoľkonásobne nad stropom), "
                              f"proti drahým klikom kampaň chránená nie je; {protect}"}
    # Pri Max. kliknutiach a brande je nízky pomer zámer; pár klikov tu nevadí, „bez účinku“ sa posúdi až z dát.
    if design and cap and (clicks90 < CAP_MIN_CLICKS or out["ratio"] <= CAP_HIGH):
        return out | {"state": "ZÁMER", "text": "strop je hlavné nastavenie stratégie, pomer 2–4× sa naň neuplatňuje"
                                                + (limited + "; kým kampaň míňa rozpočet, je to zámer" if limited else "")}
    if clicks90 < CAP_MIN_CLICKS:
        return out | {"state": "MÁLO KLIKOV",
                      "text": f"{clicks90} klikov za {CAP_WINDOW_DAYS} dní, pomer by bol náhoda" + limited}
    hygiene = sk_num(cpc * CAP_HYGIENE, 2)
    if not cap:
        if design:
            how = ("odvoď ho z hraničného CPC (marža × miera konverzie, playbook bidding-strategy-selector)"
                   if c["strategy"] == "TARGET_SPEND" else
                   "pri brande nižší než 2× priemerného CPC a sleduj, či cieľ podielu drží")
            return out | {"state": "CHÝBA", "text": f"štandard tu strop vyžaduje; {how}"}
        if ignored:
            return out | {"state": "BEZ STROPU",
                          "text": f"strop sa tu nastaviť nedá: cez portfólio ho Google v Searchi pri Max. "
                                  f"konverziách/hodnote bez cieľa ignoruje; {protect}"}
        how = ("nastaviť ho ide len cez portfóliovú stratégiu" if not c.get("portfolio_name")
               else f"nastaví sa{where}")
        return out | {"state": "BEZ STROPU",
                      "text": f"poistka proti absurdným klikom: hygienický strop {CAP_HYGIENE:.0f}× = {hygiene}; {how}"}
    ratio = out["ratio"]
    if ratio > CAP_HIGH:
        return out | {"state": "BEZ ÚČINKU",
                      "text": f"nad {CAP_HIGH:.0f}× priemerného CPC nič neobmedzuje; hygienický strop "
                              f"{CAP_HYGIENE:.0f}× = {hygiene}{where}" + limited}
    if ratio < CAP_CREEP:
        return out | {"state": "PRÍLIŠ TESNÝ",
                      "text": f"pod {sk_num(CAP_CREEP, 1)}× škrtí aj bežné aukcie a Smart Bidding nemá kde ponúknuť "
                              f"viac na dobrý dopyt; pásmo {sk_num(cpc * CAP_LOW, 2)}–{sk_num(cpc * CAP_HIGH, 2)}"
                              f"{where}" + limited}
    if ratio < CAP_LOW:
        return out | {"state": "TESNÝ",
                      "text": f"{sk_num(CAP_CREEP, 1)}–{sk_num(CAP_LOW, 0)}× je v poriadku len ako zámerný strop proti "
                              f"rastu CPC; inak pásmo {sk_num(cpc * CAP_LOW, 2)}–{sk_num(cpc * CAP_HIGH, 2)}" + limited}
    return out | {"state": "V PÁSME", "text": "strop v pásme 2–4× priemerného CPC" + limited}


def tis_gap(c: dict) -> dict | None:
    """Brand na cieľový podiel zobrazení: dosiahnutý podiel na mieste, kam cieľ mieri, oproti cieľu.

    None bez cieľa alebo bez nameraného podielu. „short“, keď je dosiahnutý podiel o TIS_GAP a viac pod cieľom.
    Príčina: rozpočet rieši decide_lever skôr; tu strop CPC (Google ho hlási, alebo priemerné CPC je od
    TIS_CAP_PRESSURE stropu), inak hodnotenie (kvalita reklamy, konkurent v aukcii). Do 12/2026 skript cieľ
    s dosiahnutým podielom neporovnával a brand mimo rozpočtu dostal vždy NIČ, aj keď bol ďaleko pod cieľom.
    Prahy zo skillu bid-strategy-auditor, pracovné."""
    target, location = c.get("tis_target"), c.get("tis_location")
    achieved = c.get("tis_achieved")
    if not target or achieved is None or location not in TIS_LOCATIONS:
        return None
    where = TIS_LOCATIONS[location]
    head = f"cieľ {target * 100:.0f} % {where}, dosiahnuté {achieved * 100:.0f} %"
    if round(target - achieved, 6) < TIS_GAP:
        return {"short": False, "text": head}
    clicks, cost, cap = c["main"].get("clicks") or 0, c["main"]["cost"], c.get("cap")
    cpc = cost / clicks if clicks else None
    if c.get("system_status") == "LIMITED_BY_CPC_BID_CEILING":
        cause = f"Google hlási, že ho brzdí strop CPC {sk_num(cap, 2) if cap else ''}".rstrip()
        fix = "zvýšiť strop, alebo znížiť cieľ na dosiahnuteľnú úroveň"
    elif cap and cpc and cpc >= cap * TIS_CAP_PRESSURE:
        cause = (f"priemerné CPC {sk_num(cpc, 2)} je na {cpc / cap * 100:.0f} % stropu {sk_num(cap, 2)}, "
                 f"brzdou je zrejme strop")
        fix = "zvýšiť strop, alebo znížiť cieľ na dosiahnuteľnú úroveň"
    else:
        cause = "strop nebrzdí, brzdou je hodnotenie (kvalita reklamy, konkurent v aukcii)"
        fix = "scripts/brand_watch.py a export Štatistík aukcií brandovej kampane"
    return {"short": True, "text": f"{head} ({TIS_GAP * 100:.0f}+ bodov pod cieľom); {cause}; ďalší krok: {fix}"}


def decide_lever(c: dict) -> tuple[str, str]:
    """Verdikt podľa výkonu a rozpočtu, bez ohľadu na čakaciu dobu. Poradie pravidiel je záväzné (viď hlavička)."""
    budget_text = f"{sk_num(c['budget'], 1)}"
    reported = "BUDGET_CONSTRAINED" in c["reasons"] or c["lost_budget"] >= BUDGET_LOST_LIMITED
    # PMax stratu zobrazení pre rozpočet takmer nehlási: brzdu pri nej
    # spoznáme podľa čerpania. Search a Shopping ju hlásia, tam míňanie celého rozpočtu brzdou nie je.
    pmax_full = (c.get("channel") == "PERFORMANCE_MAX" and not c.get("shared")
                 and c["utilization"] >= FULL_UTILIZATION)
    limited = reported or pmax_full
    c["limited"] = limited
    # Kampaň môže míňať celý rozpočet a Google ju aj tak nehlási ako obmedzenú; nie je to to isté ako „nebrzdí“.
    free = ("rozpočet míňa celý, Google ju však nehlási ako obmedzenú" if c["utilization"] >= FULL_UTILIZATION
            else "rozpočet ju nebrzdí")
    if c["lost_budget"] >= 0.01 and reported:
        lost = f"stráca {c['lost_budget'] * 100:.0f} % zobrazení pre rozpočet"
    elif reported:
        lost = "Google ju hlási ako obmedzenú rozpočtom"
    else:
        lost = (f"míňa {c['utilization'] * 100:.0f} % rozpočtu (PMax stratu zobrazení pre rozpočet takmer "
                f"nehlási, brzdu berieme z čerpania)")
    if c["brand_tis"]:
        gap = tis_gap(c)
        if limited:
            return "ZVÝŠIŤ ROZPOČET", (f"brand na cieľový podiel zobrazení {lost}; krok na "
                                       f"{sk_num(c['budget'] * BUDGET_STEP[0], 1)}–{sk_num(c['budget'] * BUDGET_STEP[1], 1)}"
                                       + (f"; {gap['text']}" if gap else ""))
        if gap and gap["short"]:
            return "PREVERIŤ", f"brand na cieľový podiel zobrazení, {free}; {gap['text']}"
        return "NIČ", f"brand na cieľový podiel zobrazení, {free}" + (f"; {gap['text']}" if gap else "")

    if c["target_kind"] is None:
        if limited:
            return "BEZ CIEĽA", f"{lost}, ale bez cieľa sa nedá povedať, či sa oplatí pridať (zadaj --goal-roas/--goal-cpa)"
        if c["utilization"] < UNUSED_UTILIZATION:
            return "ROZPOČET NEČERPANÝ", (f"míňa {sk_num(c['daily_cost'], 1)} z {budget_text} denne "
                                          f"({c['utilization'] * 100:.0f} %); zmena rozpočtu by nič nezmenila")
        return "BEZ CIEĽA", f"nemá tROAS/tCPA; {free}"

    volume = c.get("pool_conv", c["main"]["conv"])
    if own_target(c) and volume < MIN_CONV_FOR_TARGET:
        pool = (f" (súčet {c['pool_size']} kampaní portfólia)" if c.get("target_source") == "portfólio"
                and c.get("pool_size", 1) > 1 else "")
        return "MÁLO DÁT", (f"{sk_num(volume, 1)} konverzií za {WINDOW_DAYS} dní{pool} pri stratégii s cieľom; "
                            f"štandard je pod {MIN_CONV_FOR_TARGET} bežať bez cieľa" + (f"; {lost}" if limited else ""))

    # Cieľ účtu z briefu na pár konverziách: plnenie je náhoda. Výnimka pri tCPA: kampaň, ktorá minula 3× cieľovú
    # cenu bez konverzie, sa posúdiť dá (core-ppc-reasoning.md: prvok bez konverzie sa hodnotí od 3-násobku cieľovej ceny).
    if (c["target_source"] == "účet" and c["main"]["conv"] < MIN_JUDGE_CONV
            and not (c["target_kind"] == "cpa" and c["main"]["cost"] >= 3 * c["target"])):
        return "MÁLO DÁT", (f"{sk_num(c['main']['conv'], 1)} konverzií za {WINDOW_DAYS} dní: plnenie cieľa účtu sa "
                            f"z toho posúdiť nedá, ako zdroj ani cieľ presunu rozpočtu ju neber"
                            + (f"; {lost}" if limited else ""))

    r30, r14 = c["ratio_main"], c["ratio_recent"]
    if r30 is None or r14 is None:
        return "NIČ", "v okne nemá náklady"
    fill = f"po dozretí plní cieľ na {r30 * 100:.0f} % (posledných {RECENT_DAYS} dní {r14 * 100:.0f} %)"
    aspirational = ""
    if r30 > 0 and 1 / r30 > ASPIRATIONAL:
        aspirational = (f"; cieľ je o {(1 / r30 - 1) * 100:.0f} % nad dosahovaným výkonom "
                        f"(štandard: najviac {(ASPIRATIONAL - 1) * 100:.0f} %)")
    if limited:
        if r30 >= MEETS_30 and r14 >= MEETS_14:
            rank = ""
            if c["lost_rank"] >= RANK_LOST_LIMIT and c.get("channel") != "PERFORMANCE_MAX":
                rank = (f". Na hodnotení však stráca {c['lost_rank'] * 100:.0f} % zobrazení: pridaný rozpočet kúpi "
                        f"len podiel stratený pre rozpočet, zvyšok rieši ponuka, kvalita reklám a kľúčových slov")
            return "ZVÝŠIŤ ROZPOČET", (f"{lost} a {fill}; krok na "
                                       f"{sk_num(c['budget'] * BUDGET_STEP[0], 1)}–{sk_num(c['budget'] * BUDGET_STEP[1], 1)}"
                                       + rank)
        if r30 < BELOW:
            return "ROZPOČET NEPRIDÁVAŤ", f"{lost}, ale {fill}{aspirational}"
        return "NIČ", f"{lost}, {fill}: na pridanie málo, na zásah do cieľa tiež"
    headroom = r30 >= EXCEEDS_30 and r14 >= EXCEEDS_14 and c["lost_rank"] >= RANK_LOST_HEADROOM
    if headroom and own_target(c):
        low, high = TARGET_STEP
        if c["target_kind"] == "roas":
            step = f"tROAS na {c['target'] * (1 - high) * 100:.0f}–{c['target'] * (1 - low) * 100:.0f} %"
        else:
            step = f"tCPA na {sk_num(c['target'] * (1 + low), 1)}–{sk_num(c['target'] * (1 + high), 1)}"
        if c.get("target_source") == "portfólio":
            step += (f" v portfóliu {c.get('portfolio_name', '')}"
                     + (f" (zmení všetkých {c['pool_size']} jeho kampaní)" if c.get("pool_size", 1) > 1 else ""))
        elif c.get("target_source") == "skupiny":
            step += f" na skupinách, ktoré majú vlastný cieľ ({ad_group_target_note(c)})"
        return "UVOĽNIŤ CIEĽ", (f"{fill}, {free} a {c['lost_rank'] * 100:.0f} % zobrazení stráca na "
                                f"hodnotení; krok: {step}")
    # Cieľ účtu (--goal-*) nie je nastavenie kampane: uvoľniť niet čo. Zaviesť cieľ je iné rozhodnutie (objem dát).
    no_target = (f"; {c['lost_rank'] * 100:.0f} % zobrazení stráca na hodnotení, ale vlastný cieľ kampaň nemá, "
                 f"uvoľniť niet čo (zavedenie cieľa je samostatné rozhodnutie)") if headroom else ""
    raise_note = ""
    if own_target(c) and r30 >= RAISE_30 and r14 >= RAISE_14 and c["lost_rank"] < RANK_LOST_HEADROOM:
        volume = c.get("pool_conv", c["main"]["conv"])
        if c["target_kind"] == "cpa":
            raise_note = ("; cieľ prekonáva o viac než 30 %, sprísnenie tCPA by však znížilo počet dopytov: "
                          "pri lead gene rozhoduje kvalita dopytov a kapacita klienta, nie skript")
        elif c.get("dominant"):
            raise_note = "; cieľ prekonáva o viac než 30 %, ale výkon stojí na jednom dni, cieľ podľa toho nezvyšovať"
        elif volume < MIN_CONV_FOR_TROAS:
            raise_note = (f"; cieľ prekonáva o viac než 30 %, na zvýšenie tROAS však treba aspoň {MIN_CONV_FOR_TROAS} "
                          f"konverzií za {WINDOW_DAYS} dní (má {sk_num(volume, 1)})")
        else:
            low, high = RAISE_STEP
            achieved = c["target"] * r30
            top = min(c["target"] * (1 + high), achieved * RAISE_CAP)
            step = f"tROAS na {c['target'] * (1 + low) * 100:.0f}–{top * 100:.0f} %"
            if c.get("target_source") == "portfólio":
                step += (f" v portfóliu {c.get('portfolio_name', '')}"
                         + (f" (zmení všetkých {c['pool_size']} jeho kampaní)" if c.get("pool_size", 1) > 1 else ""))
            elif c.get("target_source") == "skupiny":
                step += f" na skupinách, ktoré majú vlastný cieľ ({ad_group_target_note(c)})"
            spend =(f"; míňa len {c['utilization'] * 100:.0f} % rozpočtu, objem po zvýšení ešte klesne"
                     if c["utilization"] < UNUSED_UTILIZATION else "")
            return "ZVÝŠIŤ CIEĽ", (f"{fill}, {free} a na hodnotení stráca len {c['lost_rank'] * 100:.0f} % zobrazení: "
                                   f"väčší objem tu nie je, cieľ môže ísť hore (cesta „viac zisku“, rozpočet ostáva); "
                                   f"krok: {step}{spend}. Kontrola: zisk po reklame neklesne a útrata neklesne viac, "
                                   f"než dovoľuje bod zvratu")
    if r30 < BELOW and r14 < BELOW:
        return "PREVERIŤ", f"{fill}; {free}{aspirational}; najprv vylúčiť meranie, feed, sezónu a konkurenciu"
    if c["utilization"] < UNUSED_UTILIZATION:
        return "ROZPOČET NEČERPANÝ", (f"míňa {sk_num(c['daily_cost'], 1)} z {budget_text} denne "
                                      f"({c['utilization'] * 100:.0f} %); {fill}{no_target}{raise_note}")
    return "NIČ", f"{fill}; {free}{no_target}{raise_note}"


def cut_pricing(c: dict, minfo: dict) -> str:
    """Zníženie tROAS spočítané vopred: o koľko musí narásť útrata,
    aby zisk po reklame ostal rovnaký. Nižší cieľ zníži výnos aj na predajoch, ktoré kampaň už má.
    Východisko je dozretý dosiahnutý ROAS, nie dnešný cieľ: kampaň s verdiktom UVOĽNIŤ CIEĽ ho prekonáva."""
    if c.get("underlying") != "UVOĽNIŤ CIEĽ" or c["target_kind"] != "roas" or not c.get("ratio_main"):
        return ""
    now = c["target"] * c["ratio_main"]
    low, high = TARGET_STEP
    new_low, new_high = c["target"] * (1 - high), c["target"] * (1 - low)
    m, vat = minfo["margin"], minfo["vat"]
    head = (f"Spočítať pred znížením: dosiahnutý ROAS {now * 100:.0f} % → cieľ "
            f"{new_low * 100:.0f}–{new_high * 100:.0f} %")
    if m is None:
        zero = vat / new_low
        grid = [(g, change_impact.required_spend_growth(now, new_low, g, vat)) for g in change_impact.MARGIN_GRID]
        grid_text = ", ".join(f"pri marži {g * 100:.0f} % +{x * 100:.0f} %" for g, x in grid if x is not None)
        return (f"{head}; marža nie je zadaná, cieľ {new_low * 100:.0f} % je na nule pri marži {zero * 100:.0f} %"
                + (f"; útrata musí narásť na rovnaký zisk (cieľ {new_low * 100:.0f} %): {grid_text}" if grid_text else "")
                + ". O znížení rozhoduje marža klienta")
    breakeven = change_impact.breakeven_roas(m, vat)
    if new_low <= breakeven:
        return (f"{head}; bod zvratu je {breakeven * 100:.0f} % (marža {m * 100:.0f} %): nižší cieľ by kupoval "
                f"predaje so stratou, nezniž ho pod {breakeven * 100:.0f} %")
    need = [change_impact.required_spend_growth(now, t, m, vat) for t in (new_high, new_low)]
    if None in need:
        return f"{head}; kampaň je pod bodom zvratu {breakeven * 100:.0f} % už teraz, znižovanie cieľa zisk nevráti"
    return (f"{head}; pri marži {m * 100:.0f} % (bod zvratu {breakeven * 100:.0f} %) musí útrata narásť aspoň o "
            f"{need[0] * 100:.0f}–{need[1] * 100:.0f} %, inak zisk po reklame klesne. Číslo zapíš k zmene, "
            f"výsledok over cez change_impact.py (zisk po reklame)")


def sale_window(start: date, end: date) -> tuple[date, date] | None:
    """Týždeň Black Friday (7 dní pred piatkom až Cyber Monday), ak zasahuje do okna [start, end]. 
    výsledok výpredaja nikdy nie je východisko pre cieľ, je to odľahlá hodnota."""
    for year in sorted({start.year, end.year}):
        nov30 = date(year, 11, 30)
        friday = nov30 - timedelta(days=(nov30.weekday() - 4) % 7)          # posledný piatok novembra
        lo, hi = friday - timedelta(days=SALE_DAYS_BEFORE), friday + timedelta(days=3)
        if lo <= end and hi >= start:
            return lo, hi
    return None


def raise_pricing(c: dict, minfo: dict) -> str:
    """Zvýšenie tROAS v cene zisku: o koľko smie útrata klesnúť, aby zisk po reklame neklesol. Porovnáva dnešný
    a nový cieľ, lebo po 17. 8. 2026 kampaň k dnešnému cieľu časom klesne aj sama."""
    if c.get("underlying") != "ZVÝŠIŤ CIEĽ" or c["target_kind"] != "roas" or not c.get("ratio_main"):
        return ""
    low = c["target"] * (1 + RAISE_STEP[0])
    top = min(c["target"] * (1 + RAISE_STEP[1]), c["target"] * c["ratio_main"] * RAISE_CAP)
    m, vat = minfo["margin"], minfo["vat"]
    head = f"V cene zisku: cieľ {c['target'] * 100:.0f} % → {low * 100:.0f}–{top * 100:.0f} %"
    if m is None:
        return (f"{head}; marža nie je zadaná, dnešný cieľ je na nule pri marži {vat / c['target'] * 100:.0f} %. "
                f"Úbytok útraty, ktorý zisk ešte unesie, sa bez marže spočítať nedá")
    breakeven = change_impact.breakeven_roas(m, vat)
    if c["target"] <= breakeven:
        return (f"{head}; dnešný cieľ je pod bodom zvratu {breakeven * 100:.0f} % (marža {m * 100:.0f} %): "
                f"pri ňom by každá objednávka navyše bola strata, zvýšenie je namieste")
    allowed = [-change_impact.required_spend_growth(c["target"], t, m, vat) for t in (low, top)]
    return (f"{head}; pri marži {m * 100:.0f} % (bod zvratu {breakeven * 100:.0f} %) smie útrata klesnúť najviac o "
            f"{allowed[0] * 100:.0f}–{allowed[1] * 100:.0f} %, inak zisk po reklame klesne. Over cez change_impact.py")


def best_allocation(curves: dict[str, list[dict]], total: float, gain_key: str) -> dict[str, float] | None:
    """Rozdelenie `total` medzi kampane s najvyšším súčtom prínosu podľa kriviek (dynamické programovanie na mriežke).

    Postup po krokoch (každé ďalšie euro dostane kampaň s najvyšším prírastkom) je jednoduchší, no správny je
    len pri krivkách, ktoré všade klesajú; simulácie Googlu také vždy nie sú, preto sa prehľadávajú všetky
    rozdelenia na mriežke po 0,5 % súčtu. Každá kampaň ostáva v rozsahu svojej simulácie. None, ak sa to nedá."""
    ids = list(curves)
    steps = 200
    unit = total / steps
    if unit <= 0:
        return None

    def gain(cid: str, k: int) -> float | None:
        point = interpolate(curves[cid], k * unit)
        return None if point is None else point[gain_key]

    # best[k] = (najvyšší prínos pri k jednotkách rozdelených medzi doteraz spracované kampane, ich rozdelenie)
    best: dict[int, tuple[float, list[int]]] = {0: (0.0, [])}
    for cid in ids:
        nxt: dict[int, tuple[float, list[int]]] = {}
        for used, (value, parts) in best.items():
            for k in range(0, steps - used + 1):
                g = gain(cid, k)
                if g is None:
                    continue
                if used + k not in nxt or value + g > nxt[used + k][0]:
                    nxt[used + k] = (value + g, parts + [k])
        best = nxt
    if steps not in best:
        return None
    return {cid: k * unit for cid, k in zip(ids, best[steps][1])}


def sim_days(sim: dict) -> int:
    """Počet dní, za ktoré simulácia udáva náklady a prínos (zvyčajne týždeň, niekedy jeden deň)."""
    return (date.fromisoformat(sim["end"]) - date.fromisoformat(sim["start"])).days + 1


def efficient_ceiling(points: list[dict], now: float, kind: str, target: float, gain_key: str) -> dict | None:
    """Najvyšší denný rozpočet, po ktorý každý krok simulácie plní cieľ na ĎALŠOM eure, nie v priemere.

    Kroky idú od dnešného rozpočtu po ďalších bodoch simulácie. Medzi dvoma bodmi je interpolácia lineárna, cena
    ďalšieho eura je v celom úseku rovnaká, preto strop padne vždy na bod. Za posledný bod sa neextrapoluje.
    `stop` je prvý krok, ktorý cieľ nesplní (alebo už nemíňa viac); None znamená, že simulácia skončila skôr.
    None, ak je dnešný rozpočet mimo rozsahu simulácie."""
    base = interpolate(points, now)
    if base is None:
        return None
    above = [p for p in points if p["x"] > now]
    if above and above[0]["x"] > now * COARSE_GAP:
        # Najbližší bod je ďaleko (napr. viac než desaťnásobok dnešného rozpočtu). Priemer cez taký skok o malom kroku
        # nič nepovie; strop sa neurčí, platí jeden krok a meranie.
        return {"ceiling": now, "steps": [], "stop": None, "coarse": above[0]["x"], "extra_cost": 0.0, "extra_gain": 0.0}
    ceiling, prev, steps, stop = now, base, [], None
    for p in points:
        if p["x"] <= now:
            continue
        d_cost, d_gain = p["cost"] - prev["cost"], p[gain_key] - prev[gain_key]
        if d_cost <= 0:
            stop = {"x": p["x"], "marginal": None, "spends": False}
            break
        if kind == "roas":
            marginal = d_gain / d_cost
            ok = marginal >= target
        else:
            marginal = d_cost / d_gain if d_gain > 0 else None
            ok = marginal is not None and marginal <= target
        if not ok:
            stop = {"x": p["x"], "marginal": marginal, "spends": True}
            break
        steps.append({"x": p["x"], "marginal": marginal})
        ceiling, prev = p["x"], p
    top = interpolate(points, ceiling)
    return {"ceiling": ceiling, "steps": steps, "stop": stop, "coarse": None,
            "extra_cost": top["cost"] - base["cost"], "extra_gain": top[gain_key] - base[gain_key]}


def weekly_points(series: dict[date, dict], end: date, gain_key: str, weeks: int = None) -> list[tuple[float, float]]:
    """(náklady, prínos) za celé týždne po–ne, ktoré skončili najneskôr v `end`, najviac `weeks` dozadu.
    Týždne bez nákladov vypadnú (kampaň nebežala, nie je to bod krivky)."""
    weeks = weeks or CURVE_WEEKS
    last_sunday = end - timedelta(days=(end.weekday() + 1) % 7)
    out = []
    for w in range(weeks):
        sunday = last_sunday - timedelta(days=7 * w)
        days = [sunday - timedelta(days=i) for i in range(7)]
        cost = sum(series.get(d, {}).get("cost", 0.0) for d in days)
        gain = sum(series.get(d, {}).get(gain_key, 0.0) for d in days)
        if cost > 0:
            out.append((cost, gain))
    return out


def history_curve(points: list[tuple[float, float]], kind: str, target: float, now_daily: float) -> dict:
    """Krivka klesajúcich výnosov z vlastnej histórie kampane, pre kampane bez simulácie Googlu.

    Model prínos = b + a · ln(náklady) na týždenných bodoch (najmenšie štvorce). Ďalšie euro pri týždennej útrate s
    prinesie a / s (ROAS ďalšieho eura), pri počte konverzií je cena ďalšej konverzie s / a. Strop = útrata, pri
    ktorej ďalšie euro práve plní cieľ: s* = a ÷ cieľ ROAS (resp. a × cieľ CPA), denne s* / 7.
    Poistky: aspoň CURVE_MIN_WEEKS týždňov, útrata sa musí dosť meniť (max/min ≥ CURVE_MIN_SPREAD, inak sa krivka
    nedá odlíšiť od priamky), a > 0, R² ≥ CURVE_MIN_R2. Za CURVE_EXTRAPOLATE × najvyššiu týždennú útratu sa
    neextrapoluje. Týždne sa líšia aj sezónou a zmenami v kampani: výsledok je orientačný, nie plán."""
    pts = [(c, g) for c, g in points if c > 0]
    out = {"weeks": len(pts)}
    if len(pts) < CURVE_MIN_WEEKS:
        return out | {"skipped": f"len {len(pts)} týždňov s útratou (treba {CURVE_MIN_WEEKS})"}
    lo, hi = min(c for c, _ in pts), max(c for c, _ in pts)
    out.update(lo_daily=lo / 7, hi_daily=hi / 7)
    if hi / lo < CURVE_MIN_SPREAD:
        return out | {"skipped": f"útrata sa takmer nemenila ({sk_num(lo / 7, 1)}–{sk_num(hi / 7, 1)}/deň), "
                                 f"krivka sa z nej určiť nedá"}
    xs = [math.log(c) for c, _ in pts]
    ys = [g for _, g in pts]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    a = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    b = my - a * mx
    ss_tot = sum((y - my) ** 2 for y in ys)
    r2 = 1 - sum((y - (a * x + b)) ** 2 for x, y in zip(xs, ys)) / ss_tot if ss_tot else 0.0
    out.update(a=a, b=b, r2=r2)
    if a <= 0 or r2 < CURVE_MIN_R2:
        return out | {"skipped": f"vyššia útrata v histórii neprinášala viac (R² {r2:.2f})" if a <= 0
                      else f"krivka zle sedí na týždne (R² {r2:.2f}, treba {CURVE_MIN_R2})"}
    now_w = now_daily * 7
    out["marginal_now"] = a / now_w if kind == "roas" else now_w / a
    ceiling_w = a / target if kind == "roas" else a * target
    limit_w = hi * CURVE_EXTRAPOLATE
    out["ceiling_daily"] = min(ceiling_w, limit_w) / 7
    out["beyond_history"] = ceiling_w > limit_w
    out["below_history"] = ceiling_w < lo
    return out


def month_start(d: date) -> date:
    return d.replace(day=1)


def add_months(d: date, n: int) -> date:
    """Prvý deň mesiaca o n mesiacov posunutého (n môže byť záporné)."""
    y, m = divmod(d.year * 12 + d.month - 1 + n, 12)
    return date(y, m + 1, 1)


def fetch_monthly(ga, customer_id: str, start: date, end: date, prefix: str | None) -> dict[str, dict]:
    """Účet po mesiacoch bez mäkkých konverzií (SOFT_CATEGORIES): mesiac 'YYYY-MM' → {cost, conv, value}.

    Dva dotazy: segment kategórie konverznej akcie sa nedá spojiť s nákladmi. Pri zdieľanom účte (prefix) len
    kampane s prefixom. Experimentálne ramená (experiment_type != BASE) sa nerátajú."""
    out: dict[str, dict] = defaultdict(lambda: {"cost": 0.0, "conv": 0.0, "value": 0.0})
    span = f"segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'"
    for r in ga.search(customer_id=customer_id, query=f"""
            SELECT campaign.name, segments.month, metrics.cost_micros FROM campaign
            WHERE {span} AND campaign.experiment_type = 'BASE' AND metrics.cost_micros > 0"""):
        if prefix and not r.campaign.name.startswith(prefix):
            continue
        out[r.segments.month[:7]]["cost"] += r.metrics.cost_micros / 1e6
    for r in ga.search(customer_id=customer_id, query=f"""
            SELECT campaign.name, segments.month, segments.conversion_action_category,
                   metrics.conversions, metrics.conversions_value FROM campaign
            WHERE {span} AND campaign.experiment_type = 'BASE' AND metrics.conversions > 0"""):
        if (prefix and not r.campaign.name.startswith(prefix)) \
                or r.segments.conversion_action_category.name in SOFT_CATEGORIES:
            continue
        out[r.segments.month[:7]]["conv"] += r.metrics.conversions
        out[r.segments.month[:7]]["value"] += r.metrics.conversions_value
    return dict(out)


def month_maturity(curve: list[tuple[int, float]], first: date, today: date) -> float:
    """Koľko konverzií mesiaca už dobehlo (krivka oneskorenia účtu, dni mesiaca rovnako vážené)."""
    last = add_months(first, 1) - timedelta(days=1)
    days = {first + timedelta(days=i): {"cost": 1.0} for i in range((last - first).days + 1)}
    return maturity(curve, days, first, last, today)


def marginal_step(prev: dict, cur: dict, has_value: bool, minfo: dict | None, band: float | None = None) -> dict:
    """Čo prinieslo euro navyše medzi dvoma obdobiami. prev/cur: {cost_day, gain_day[, profit_day]} (denné priemery,
    rôzna dĺžka mesiacov sa tak vyruší). Pomery zo súčtov rozdielov, nie z priemeru pomerov.

    band = bežné kolísanie prínosu pri nezmenenej útrate (podiel, `month_noise_band`). Prínos sa môže pohnúť
    o band × prínos predošlého obdobia aj bez zmeny útraty; z toho interval hraničného pomeru (low, high).

    Vracia {d_cost (podiel), kind, marginal, low, high, d_profit_day, breakeven_margin}. kind:
      noise     – útrata sa pohla menej než MONTH_MIN_SHIFT, pomer by bol šum,
      flat      – útrata sa pohla, prínos sa nepohol nad bežné kolísanie (smer sa nedá povedať),
      up        – útrata vyššia; marginal = výnos ďalšieho eura (ROAS) alebo cena ďalšej konverzie,
      up_loss   – útrata vyššia a prínos nižší nad kolísanie: peniaze navyše nepriniesli nič,
      down      – útrata nižšia; marginal = čo stálo ušetrené euro (ROAS) alebo ušetrené na stratenej konverzii,
      down_gain – útrata nižšia a prínos vyšší nad kolísanie,
      other_up / other_down – prínos na euro navyše (resp. stratený na ušetrenom eure) je nad priemerom predošlého
                  obdobia viac než o kolísanie: pohyb nevysvetlí útrata, ale iná príčina (len s pásmom)."""
    d_cost = cur["cost_day"] - prev["cost_day"]
    d_gain = cur["gain_day"] - prev["gain_day"]
    noise = (band or 0.0) * prev["gain_day"]
    out = {"d_cost": d_cost / prev["cost_day"] if prev["cost_day"] else None, "marginal": None, "low": None,
           "high": None, "band": band, "d_profit_day": None, "breakeven_margin": None}
    if "profit_day" in cur and "profit_day" in prev:
        out["d_profit_day"] = cur["profit_day"] - prev["profit_day"]
    if out["d_cost"] is None or abs(out["d_cost"]) < MONTH_MIN_SHIFT:
        return out | {"kind": "noise"}
    if d_cost > 0 and d_gain <= 0:
        return out | {"kind": "up_loss" if -d_gain > noise else "flat"}
    if d_cost < 0 and d_gain >= 0:
        return out | {"kind": "down_gain" if d_gain > noise else "flat"}
    out["kind"] = "up" if d_cost > 0 else "down"
    out["marginal"] = d_gain / d_cost if has_value else d_cost / d_gain
    if band is not None:
        # Interval: prínos ± kolísanie. Pri CPA sa neurčí, keď kolísanie pripúšťa aj nulu konverzií navyše.
        g_lo, g_hi = d_gain - noise, d_gain + noise
        if has_value:
            out["low"], out["high"] = sorted((g_lo / d_cost, g_hi / d_cost))
        elif g_lo * g_hi > 0:
            out["low"], out["high"] = sorted((d_cost / g_lo, d_cost / g_hi))
        # Klesajúce výnosy: euro navyše nesie menej než priemer, ušetrené euro stálo menej než priemer. Opačný smer
        # nad kolísanie = prínos sa pohol inak, než by vysvetlila útrata (sezóna, akcia, meranie, veľká objednávka).
        avg = prev["gain_day"] / prev["cost_day"]                      # prínos na euro v predošlom období
        per_euro = d_gain / d_cost
        if per_euro > avg * (1 + band):
            out["kind"] = "other_up" if d_cost > 0 else "other_down"
    if has_value and minfo and not minfo.get("margin"):
        # Pri akej marži je zisk z peňazí navyše nulový: hodnota bez DPH × m = náklady navyše.
        out["breakeven_margin"] = minfo.get("vat", 1.0) * d_cost / d_gain
    return out


def month_noise_band(points: list[tuple[dict, dict]]) -> float | None:
    """Bežné kolísanie prínosu medzi susednými mesiacmi pri útrate pohnutej menej než MONTH_MIN_SHIFT: 80. percentil
    |zmena prínosu na euro| (relatívna zmena ROAS či konverzií na euro). Rovnaká konvencia ako pásmo v change_impact
    (10.–90. percentil). None pod MONTH_NOISE_MIN takými dvojicami: interval sa potom neuvádza."""
    moves = []
    for prev, cur in points:
        if prev["cost_day"] and prev["gain_day"] and abs(cur["cost_day"] / prev["cost_day"] - 1) < MONTH_MIN_SHIFT:
            moves.append(abs((cur["gain_day"] / cur["cost_day"]) / (prev["gain_day"] / prev["cost_day"]) - 1))
    if len(moves) < MONTH_NOISE_MIN:
        return None
    moves.sort()
    return moves[min(len(moves) - 1, int(round(0.8 * (len(moves) - 1))))]


def monthly_marginal(months: dict[str, dict], first: date, last: date, has_value: bool, minfo: dict | None,
                     maturities: dict[str, float] | None = None) -> tuple[list[dict], float | None]:
    """Riadky časti 4c od `first` po `last` (prvé dni mesiacov). Ku každému mesiacu krok oproti predošlému mesiacu
    a oproti rovnakému mesiacu vlani (odstráni sezónu, ak sú dáta). Nedobehnutý mesiac sa dorovná zrelosťou.
    Vracia (riadky, pásmo bežného kolísania z celej histórie v `months`)."""
    def point(d: date) -> dict | None:
        key = d.strftime("%Y-%m")
        m = months.get(key)
        if not m or m["cost"] <= 0:
            return None
        days = (add_months(d, 1) - d).days
        mature = (maturities or {}).get(key, 1.0) or 1.0
        gain = (m["value"] if has_value else m["conv"]) / mature
        p = {"cost_day": m["cost"] / days, "gain_day": gain / days, "mature": mature, "cost": m["cost"], "gain": gain}
        if has_value and minfo and minfo.get("margin"):
            p["profit_day"] = change_impact.profit_after_ads(gain, m["cost"], minfo["margin"], minfo.get("vat", 1.0)) / days
        return p

    keys = sorted(months)
    pairs = []
    if keys:
        d = date.fromisoformat(keys[0] + "-01")
        while d < last:
            a, b = point(d), point(add_months(d, 1))
            if a and b:
                pairs.append((a, b))
            d = add_months(d, 1)
    band = month_noise_band(pairs)

    rows = []
    d = first
    while d <= last:
        cur = point(d)
        if cur:
            prev, year = point(add_months(d, -1)), point(add_months(d, -12))
            rows.append({"month": d.strftime("%Y-%m"), **cur,
                         "ratio": (cur["gain"] / cur["cost"] if has_value else cur["cost"] / cur["gain"])
                         if cur["gain"] else None,
                         "vs_prev": marginal_step(prev, cur, has_value, minfo, band) if prev else None,
                         "vs_year": marginal_step(year, cur, has_value, minfo, band) if year else None})
        d = add_months(d, 1)
    return rows, band


def step_text(step: dict | None, has_value: bool) -> str:
    """Bunka tabuľky 4c."""
    if not step:
        return "—"
    shift = f"útrata {sk_pct(step['d_cost'])}"
    word = "hodnota" if has_value else "konverzie"
    if step["kind"] == "noise":
        return f"{shift}, pomer by bol šum"
    if step["kind"] == "flat":
        return f"{shift}, {word} v pásme bežného kolísania"
    if step["kind"] == "up_loss":
        return f"{shift}, {word} klesla" if has_value else f"{shift}, konverzií menej"
    if step["kind"] == "other_up":
        return (f"{shift}, {word} {'rástla' if has_value else 'rástli'} oveľa viac, než vysvetlí útrata: príčina mimo "
                f"rozpočtu (sezóna, akcia, meranie, veľká objednávka)")
    if step["kind"] == "other_down":
        return (f"{shift}, {word} {'klesla' if has_value else 'klesli'} oveľa viac, než vysvetlí útrata: príčina mimo "
                f"rozpočtu (sezóna, meranie, výpadok)")
    if step["kind"] == "down_gain":
        return f"{shift}, {word} napriek tomu vyššia" if has_value else f"{shift}, konverzií napriek tomu viac"
    m, lo, hi = step["marginal"], step.get("low"), step.get("high")
    if has_value:
        # Bez slova „euro“: tá istá tabuľka ide aj pre účty v korunách a forintoch.
        core = (f"peniaze navyše priniesli {m * 100:.0f} %" if step["kind"] == "up"
                else f"ušetrené peniaze stáli {m * 100:.0f} % hodnoty")
        if lo is not None:
            core += (f" (pásmo {max(lo, 0) * 100:.0f}–{hi * 100:.0f} %, aj nula)" if lo <= 0
                     else f" (pásmo {lo * 100:.0f}–{hi * 100:.0f} %)")
    else:
        core = (f"konverzia navyše za {sk_num(m, 2)}" if step["kind"] == "up"
                else f"ušetrené {sk_num(m, 2)} na každej stratenej konverzii")
        core += (f" (pásmo {sk_num(lo, 2)}–{sk_num(hi, 2)})" if lo is not None
                 else " (pásmo neurčené, aj nula konverzií navyše)" if step.get("band") else "")
    if step.get("breakeven_margin") and step["kind"] == "up":
        core += (", stratové pri akejkoľvek marži" if step["breakeven_margin"] >= 1
                 else f", na nule pri marži {step['breakeven_margin'] * 100:.0f} %")
    return f"{shift}, {core}"


def signed_num(x: float | None) -> str:
    if x is None:
        return "—"
    return ("+" if x > 0 else "−" if x < 0 else "") + sk_num(abs(x))


def print_monthly_marginal(rows: list[dict], band: float | None, has_value: bool, minfo: dict | None, currency: str,
                           n_months: int, title: str = "### 4c. Účet po mesiacoch") -> None:
    """Tabuľka časti 4c a pomôcka na čítanie. title = nadpis (change_history.py ho má ako vlastnú časť)."""
    has_profit = any("profit_day" in r for r in rows)
    print(f"\n{title}: čo priniesli peniaze navyše (posledných {n_months} celých mesiacov, {currency})\n")
    print(f"Hraničný {'ROAS' if has_value else 'CPA'} = zmena {'hodnoty' if has_value else 'nákladov'} ÷ zmena "
          f"{'nákladov' if has_value else 'konverzií'} medzi mesiacmi, z denných priemerov (dĺžka mesiaca sa vyruší). "
          f"Priemerný {'ROAS' if has_value else 'CPA'} skryje, že peniaze navyše už nenesú. Pri útrate, ktorá sa pohla "
          f"menej ako o {MONTH_MIN_SHIFT * 100:.0f} %, sa pomer neráta. Stĺpec „oproti vlani“ porovnáva s rovnakým "
          f"mesiacom minulého roka a odstraňuje sezónu; medzi susednými mesiacmi sa sezóna prejaví ako efekt rozpočtu. "
          f"Bez mäkkých konverzií, vrátane brandu.")
    if band is not None:
        print(f"Pásmo: {'hodnota na jednotku nákladov sa' if has_value else 'počet konverzií na jednotku nákladov sa'} v mesiacoch s takmer "
              f"rovnakou útratou {'pohla' if has_value else 'pohol'} až o {band * 100:.0f} % (80. percentil za {MONTHS_BACK + 12} mesiacov). O toľko sa môže pohnúť aj bez "
              f"zmeny rozpočtu; pomer, ktorého pásmo siaha k nule, sa od náhody odlíšiť nedá.\n")
    else:
        print(f"Pásmo kolísania sa nedá určiť (menej než {MONTH_NOISE_MIN} dvojice mesiacov s takmer rovnakou "
              f"útratou), pomery ber ako veľmi hrubé.\n")
    profit_head = " | Zisk po reklame/deň (zmena)" if has_profit else ""
    print(f"| Mesiac | Náklady/deň | {'ROAS' if has_value else 'CPA'} | Oproti predošlému mesiacu "
          f"| Oproti rovnakému mesiacu vlani{profit_head} |")
    print("|---|---:|---:|---|---|" + ("---|" if has_profit else ""))
    for r in rows:
        ratio = (f"{r['ratio'] * 100:.0f} %" if has_value else sk_num(r["ratio"], 2)) if r["ratio"] else "—"
        month = r["month"] + (f" (dobieha, {r['mature'] * 100:.0f} %)" if r["mature"] < 0.95 else "")
        profit = ""
        if has_profit:
            dp = (r["vs_prev"] or {}).get("d_profit_day")
            profit = f" | {sk_num(r.get('profit_day'))} ({signed_num(dp)})"
        print(f"| {month} | {sk_num(r['cost_day'], 1)} | {ratio} | {cell(step_text(r['vs_prev'], has_value))} "
              f"| {cell(step_text(r['vs_year'], has_value))}{profit} |")
    if has_value and minfo and minfo.get("margin"):
        be = change_impact.breakeven_roas(minfo["margin"], minfo.get("vat", 1.0))
        print(f"\nBod zvratu pri marži {minfo['margin'] * 100:.0f} %{change_impact.returns_text(minfo)}: ROAS {be * 100:.0f} %. Euro navyše pod ním zisk "
              f"znížilo, aj keď priemerný ROAS ostal nad ním.")
    elif has_value:
        print("\nBez marže (pole `margin` účtu alebo `--margin`) sa zisk nedá spočítať; „na nule pri marži“ hovorí, "
              "pri akej marži peniaze navyše vyšli nastojato.")
    print("Smer, nie dôkaz: medzi mesiacmi sa mení aj sezóna, akcie, ceny a meranie (pozri log klienta). Pre jednotlivú "
          "zmenu rozpočtu či cieľa platí `change_impact.py`.")


def run_monthly(ga, customer_id: str, prefix: str | None, today: date, has_value: bool | None, minfo: dict | None,
                currency: str, curve: list[tuple[int, float]] | None, account: dict | None = None,
                metric: str = "auto", title: str = "### 4c. Účet po mesiacoch") -> list[dict]:
    """Časť 4c celá: dotaz, výpočet a výpis. has_value=None = rozhodnúť podľa `account` a dát (change_impact.value_metric).
    Vracia riadky (do JSON)."""
    last = add_months(month_start(today), -1)                 # posledný celý mesiac
    first = add_months(last, -(MONTHS_BACK - 1))
    months = fetch_monthly(ga, customer_id, add_months(first, -12), add_months(last, 1) - timedelta(days=1), prefix)
    if has_value is None:
        cost = sum(m["cost"] for m in months.values())
        value = sum(m["value"] for m in months.values())
        has_value, _ = change_impact.value_metric(account or {}, value, cost, metric)
    if curve is None:
        curve, _ = fetch_lag_curve(ga, customer_id, today, prefix, has_value)
    maturities = {}
    d = first
    while d <= last:
        maturities[d.strftime("%Y-%m")] = month_maturity(curve, d, today)
        d = add_months(d, 1)
    rows, band = monthly_marginal(months, first, last, has_value, minfo, maturities)
    if rows:
        print_monthly_marginal(rows, band, has_value, minfo, currency, MONTHS_BACK, title)
    else:
        print(f"\n{title}\n\nZa posledných {MONTHS_BACK} mesiacov účet nič neminul.")
    return rows


def plan_phases(funded: list[dict], base_spend: float, target_spend: float | None, first_day: date,
                wait_days: int) -> list[dict]:
    """Fázy rastu: v každej dostane každá kampaň s priestorom +20 % rozpočtu, najviac po svoj strop.

    `funded`: {id, now, ceiling, points, gain_key, scale}, kde scale prepočíta obdobie simulácie na mesiac.
    Náklady a prínos navyše sa pripočítajú k skutočnému mesačnému výkonu účtu (`base_spend`), nie k bodu simulácie.
    Končí, keď mesačné náklady dosiahnu `target_spend` alebo sa priestor minie."""
    budgets = {f["id"]: f["now"] for f in funded}
    phases: list[dict] = []
    day = first_day
    for n in range(1, MAX_PHASES + 1):
        new = {f["id"]: min(budgets[f["id"]] * GROWTH_STEP, f["ceiling"]) for f in funded}
        if all(new[fid] <= budgets[fid] + 1e-9 for fid in new):
            break
        budgets = new
        extra_cost = extra_gain = 0.0
        for f in funded:
            base, now = interpolate(f["points"], f["now"]), interpolate(f["points"], budgets[f["id"]])
            extra_cost += (now["cost"] - base["cost"]) * f["scale"]
            extra_gain += (now[f["gain_key"]] - base[f["gain_key"]]) * f["scale"]
        phases.append({"n": n, "day": day, "budgets": dict(budgets), "spend": base_spend + extra_cost,
                       "extra_cost": extra_cost, "extra_gain": extra_gain, "extra_gain_low": extra_gain / LOW_CASE})
        if target_spend and base_spend + extra_cost >= target_spend:
            break
        day += timedelta(days=wait_days)
    return phases


# ---------- výpis ----------

def sk_num(x: float | None, decimals: int = 0) -> str:
    if x is None:
        return "—"
    return f"{x:,.{decimals}f}".replace(",", " ").replace(".", ",")


def sk_pct(x: float | None, signed: bool = True) -> str:
    if x is None:
        return "—"
    if round(x * 100) == 0:
        return "0 %"        # bez „+0 %“ a „−0 %“
    return (f"{x * 100:+.0f} %" if signed else f"{x * 100:.0f} %").replace("-", "−")


def cell(text: str) -> str:
    return text.replace("|", "\\|")


def strategy_text(c: dict) -> str:
    names = {"TARGET_ROAS": "tROAS", "MAXIMIZE_CONVERSION_VALUE": "Max. hodnota", "TARGET_CPA": "tCPA",
             "MAXIMIZE_CONVERSIONS": "Max. konverzie", "TARGET_SPEND": "Max. kliknutia", "MANUAL_CPC": "Ručná CPC",
             "TARGET_IMPRESSION_SHARE": "Cieľový podiel zobrazení", "MANUAL_CPM": "Ručná CPM",
             "TARGET_CPV": "Cieľová CPV", "TARGET_CPM": "Cieľová CPM"}
    text = names.get(c["strategy"], c["strategy"])
    if c["target_kind"] == "roas":
        text += f", cieľ {c['target'] * 100:.0f} %"
    elif c["target_kind"] == "cpa":
        text += f", cieľ {sk_num(c['target'], 2)}"
    if c["target_source"] == "účet":
        text += " (cieľ účtu)"
    elif c["target_source"] == "portfólio":
        text += f" (portfólio {c.get('portfolio_name', '')})"
    elif c["target_source"] == "skupiny":
        text += f" ({ad_group_target_note(c)})"
    if c.get("cap"):
        text += f", strop CPC {sk_num(c['cap'], 2)}"
    return text


def performance_text(c: dict, has_value: bool) -> str:
    m = c["main"]
    if has_value:
        eff = f"ROAS {sk_num(m['value'] / m['cost'] * 100)} %" if m["cost"] else "ROAS —"
    else:
        eff = f"cena za konv. {sk_num(m['cost'] / m['conv'], 2)}" if m["conv"] else "cena za konv. —"
    text = f"{sk_num(m['cost'])} · {sk_num(m['conv'], 1)} konv. · {eff}"
    if c["ratio_main_raw"] is not None and c["target_kind"]:
        text += f" · surovo {c['ratio_main_raw'] * 100:.0f} % cieľa"
    return text


def main() -> int:
    parser = argparse.ArgumentParser(description="Rozpočet, cieľ, alebo nič (Google Ads)")
    parser.add_argument("--client", required=True)
    parser.add_argument("--monthly-budget", type=float)
    parser.add_argument("--goal-roas", type=float, help="cieľ účtu v percentách pre kampane bez tROAS")
    parser.add_argument("--goal-cpa", type=float, help="cieľová cena za konverziu pre kampane bez tCPA")
    parser.add_argument("--growth-to", type=float, help="cieľové mesačné náklady účtu pre plán rastu (časť 4)")
    parser.add_argument("--metric", choices=["auto", "value", "conv"], default="auto")
    parser.add_argument("--lag-days", type=int, default=3)
    parser.add_argument("--margin", type=float, help="marža v %% (prednosť pred `margin` účtu v konfigurácii)")
    parser.add_argument("--value-vat", type=float, help="1 + DPH v hodnote konverzií, napr. 1.23")
    parser.add_argument("--returns", type=float, help="podiel vrátených a stornovaných objednávok v %% (inak `returns` účtu)")
    parser.add_argument("--months-only", action="store_true",
                        help="len časť 4c: hraničný ROAS / CPA účtu po mesiacoch (rýchle, bez verdiktov)")
    parser.add_argument("--json")
    args = parser.parse_args()

    with open(CONFIG_PATH, encoding="utf-8") as fh:
        accounts = [a for a in json.load(fh)["accounts"] if a["client"] == args.client]
    if not accounts:
        print(f"Klient '{args.client}' nie je v konfigurácii.")
        return 1
    account = accounts[0]
    try:
        minfo = change_impact.margin_setup(account, args.margin, args.value_vat, args.returns)
    except ValueError as exc:
        print(f"Chybná marža alebo DPH: {exc}")
        return 1
    customer_id, prefix = account["customer_id"], account.get("campaign_prefix")
    ga = build_client(account.get("login_customer_id", os.environ.get("GOOGLE_ADS_CUSTOMER_ID", ""))).get_service("GoogleAdsService")
    currency = next(iter(ga.search(
        customer_id=customer_id, query="SELECT customer.currency_code FROM customer"))).customer.currency_code

    today = date.today()
    if args.months_only:
        print(f"# Účet po mesiacoch: {args.client} ({customer_id}), {currency}, beh {today.isoformat()}")
        rows = run_monthly(ga, customer_id, prefix, today, None, minfo, currency, None, account, args.metric)
        if args.json:
            Path(args.json).write_text(json.dumps({"client": args.client, "run": today.isoformat(), "months": rows},
                                                  ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        return 0
    end = today - timedelta(days=args.lag_days + 1)          # posledné dni vynechávame kvôli dobiehaniu konverzií
    start = end - timedelta(days=WINDOW_DAYS - 1)
    recent_start = end - timedelta(days=RECENT_DAYS - 1)

    campaigns = fetch_campaigns(ga, customer_id, prefix)
    portfolios = fetch_portfolios(ga, customer_id)
    daily = fetch_daily(ga, customer_id, start, end)
    # Mäkké konverzie (košík, zobrazenie stránky…) do verdiktu nejdú: odpočítajú sa z denných čísel kampaní.
    soft, soft_categories = fetch_conversion_mix(ga, customer_id, start, end)
    remove_soft(daily, soft)
    counted_actions = fetch_counted_actions(ga, customer_id)
    shares = fetch_impression_share(ga, customer_id, start, end)
    cpc90 = fetch_cpc(ga, customer_id, end - timedelta(days=CAP_WINDOW_DAYS - 1), end)
    hard90 = fetch_hard_conversions(ga, customer_id, end - timedelta(days=CAP_WINDOW_DAYS - 1), end)
    simulations = fetch_simulations(ga, customer_id)
    archive = read_archive(args.client)
    small_budget = small_budget_changes(archive)
    changes = change_days(args.client, COOLDOWN_LEVERS, archive, small_budget)
    learning_changes = last_changes(args.client, LEARNING_LEVERS, archive)
    coverage = json.loads(COVERAGE_PATH.read_text(encoding="utf-8")).get(args.client, {}) if COVERAGE_PATH.exists() else {}
    archive_since = date.fromisoformat(coverage["od"]) if coverage.get("od") else None
    notes = last_changes(args.client, NOTE_LEVERS, archive, small_budget)
    budget_changes = last_changes(args.client, {"rozpocet", "priradeny_rozpocet"}, archive)   # čerpanie: každá zmena

    total_cost = sum(m["cost"] for cid in campaigns for m in daily.get(cid, {}).values())
    total_value = sum(m["value"] for cid in campaigns for m in daily.get(cid, {}).values())
    has_value, metric_source = change_impact.value_metric(account, total_value, total_cost, args.metric)
    contact = {} if has_value else fetch_contact(ga, customer_id, start, end)
    curve, late_shares = fetch_lag_curve(ga, customer_id, today, prefix, has_value)
    cycle = cycle_days(curve)
    action_lag = fetch_action_lag(ga, customer_id, today)

    # Portfólio: cieľ a strop z portfóliovej stratégie, objem pre prah 30 konverzií za všetky jej kampane.
    pool_conv: dict[str, float] = defaultdict(float)
    pool_size: dict[str, int] = defaultdict(int)
    pool_series: dict[str, dict[date, float]] = defaultdict(lambda: defaultdict(float))   # konverzie portfólia po dňoch
    for cid, c in campaigns.items():
        if c["portfolio"]:
            pool_conv[c["portfolio"]] += window_sum(daily.get(cid, {}), start, end)["conv"]
            pool_size[c["portfolio"]] += 1
            for day, m in daily.get(cid, {}).items():
                pool_series[c["portfolio"]][day] += m["conv"]
    for c in campaigns.values():
        p = portfolios.get(c["portfolio"]) if c["portfolio"] else None
        if p:
            c.update(portfolio_name=p["name"], cap=p["cap"] or c["cap"],
                     pool_conv=pool_conv[c["portfolio"]], pool_size=pool_size[c["portfolio"]],
                     pool_series=pool_series[c["portfolio"]])
            if p["target_kind"]:
                c.update(target_kind=p["target_kind"], target=p["target"], target_source="portfólio")
    # Vlastný cieľ skupiny prebíja cieľ kampane aj portfólia: hodnotí sa oproti tomu, s čím bidding naozaj pracuje.
    groups, group_costs = fetch_ad_group_targets(ga, customer_id, start, end)
    apply_ad_group_targets(campaigns, groups, group_costs)

    own = change_impact.analyze(args.client, account, ga, {"rozpocet", "troas", "tcpa"}, None, None, 26,
                                "value" if has_value else "conv", today)

    sale = sale_window(start, end)
    rows = []
    for cid, c in campaigns.items():
        series = daily.get(cid, {})
        c["main"] = window_sum(series, start, end)
        c["recent"] = window_sum(series, recent_start, end)
        if not c["main"]["cost"]:
            continue  # zapnutá, ale v okne nič neminula
        if c["target_kind"] is None and not c["brand_tis"]:
            # Kampaň bez vlastného cieľa: použije sa cieľ účtu z briefu, ak bol zadaný a sedí k metrike účtu.
            if args.goal_roas and has_value:
                c.update(target_kind="roas", target=args.goal_roas / 100, target_source="účet")
            elif args.goal_cpa and not has_value:
                c.update(target_kind="cpa", target=args.goal_cpa, target_source="účet")
        share = shares.get(cid, {"share": 0.0, "lost_budget": 0.0, "lost_rank": 0.0})
        c.update(lost_budget=share["lost_budget"], lost_rank=share["lost_rank"], share=share["share"])
        if c.get("tis_location"):
            c["tis_achieved"] = share.get("share_by_location", {}).get(c["tis_location"])
        c["pace"] = c["main"]["cost"] / WINDOW_DAYS      # denné tempo za celé okno (na mesačný prepočet)
        # Čerpanie oproti DNEŠNÉMU rozpočtu: len dni od jeho poslednej zmeny, najviac posledných 14 dní okna.
        util_start = recent_start
        if cid in budget_changes and budget_changes[cid][0] + timedelta(days=1) > util_start:
            util_start = budget_changes[cid][0] + timedelta(days=1)
        if (end - util_start).days + 1 < 3:
            util_start = recent_start                     # po zmene je priveľmi málo dní, berieme celých 14
        util_days = (end - util_start).days + 1
        c["daily_cost"] = window_sum(series, util_start, end)["cost"] / util_days
        c["utilization"] = c["daily_cost"] / c["budget"] if c["budget"] else 0.0
        c["dominant"] = None
        # Kampaň s pár objednávkami má dominantný deň vždy; upozornenie má zmysel až od 5 konverzií.
        if has_value and c["main"]["value"] > 0 and c["main"]["conv"] >= DOMINANT_MIN_CONV:
            top_day, top_value = max(((d, m["value"]) for d, m in series.items() if start <= d <= end),
                                     key=lambda x: x[1])
            if top_value / c["main"]["value"] >= DOMINANT_DAY_SHARE:
                c["dominant"] = (top_day, top_value / c["main"]["value"], top_value)
        c["mature_main"] = maturity(curve, series, start, end, today)
        c["mature_recent"] = maturity(curve, series, recent_start, end, today)
        if c["target_kind"]:
            c["ratio_main_raw"], c["ratio_main"] = target_ratio(c["target_kind"], c["target"], c["main"], c["mature_main"])
            _, c["ratio_recent"] = target_ratio(c["target_kind"], c["target"], c["recent"], c["mature_recent"])
        else:
            c["ratio_main_raw"] = c["ratio_main"] = c["ratio_recent"] = None
        c["changes"] = changes.get(cid, {})
        c["last_change"] = (max(c["changes"]), c["changes"][max(c["changes"])]) if c["changes"] else None
        # Konverzie po zásahu sa rátajú zo skutočnej dennej série (pri portfóliu súčet kampaní), okno končí pred
        # dobiehajúcimi dňami.
        c["conv_series"] = c.get("pool_series") or {day: m["conv"] for day, m in series.items()}
        c["series_end"] = end
        c["late_share"] = late_shares.get(cid)
        # Začiatok učenia: posledná zmena stratégie, stavu či konverzných cieľov z archívu, inak začiatok archívu.
        since, known = (learning_changes[cid][0], True) if cid in learning_changes else (archive_since, False)
        conv_per_day = c.get("pool_conv", c["main"]["conv"]) / WINDOW_DAYS
        lc = learning_check(conv_per_day, cycle, since, today)
        c["learning"] = lc and lc | {"since": since, "known": known, "daily": conv_per_day, "cycle": cycle}
        # Zmena nastavenia sa spomenie, len ak padla do okna alebo po ňom; staršia je už vo výkone zahrnutá celá.
        note = notes.get(cid)
        c["last_note"] = note if note and note[0] >= start else None
        c["verdict"], c["reason"] = decide(c, today)
        pricing = (cut_pricing(c, minfo) or raise_pricing(c, minfo)) if has_value else ""
        if pricing:
            c["reason"] += ". " + pricing
        if status_note(c):
            c["reason"] += ". " + status_note(c)
        c["target_ready"] = target_ready(c, has_value, weekly_conv(series, end))
        if c["target_ready"] and not has_value:
            c["target_ready"] += contact_note(contact.get(cid, 0.0), c["main"]["conv"])
        if c["target_ready"]:
            c["reason"] += ". " + c["target_ready"]
        if sale and (c["underlying"] in ("UVOĽNIŤ CIEĽ", "ZVÝŠIŤ CIEĽ") or c["target_ready"]):
            c["reason"] += (f". POZOR: okno obsahuje týždeň Black Friday ({sale[0].isoformat()} až {sale[1].isoformat()}); "
                            f"výpredaj nie je východisko pre cieľ, krok cieľa urob až z okna bez neho")
        soft_total = sum(soft_categories.get(cid, {}).values())
        c["soft_conv"] = soft_total
        if soft_total and soft_total / (soft_total + c["main"]["conv"]) >= SOFT_NOTE_SHARE:
            kinds = ", ".join(f"{SOFT_CATEGORIES[k]} {sk_num(v, 1)}" for k, v in
                              sorted(soft_categories[cid].items(), key=lambda x: -x[1]))
            c["reason"] += (f". POZOR: v konverziách kampane je aj {sk_num(soft_total, 1)} mäkkých ({kinds}), "
                            f"{soft_total / (soft_total + c['main']['conv']) * 100:.0f} % z nich. Verdikt ich "
                            f"nepočíta, Smart Bidding sa však na nich učí: prepnúť na sekundárne (pozri log)")
        # Pri verdikte o rozpočte alebo cieli hneď uviesť, čo sme pri vlastnej zmene tej istej páky namerali.
        lever_of = {"ZVÝŠIŤ ROZPOČET": "rozpocet", "ROZPOČET NEPRIDÁVAŤ": "rozpocet",
                    "UVOĽNIŤ CIEĽ": "troas" if c["target_kind"] == "roas" else "tcpa",
                    "ZVÝŠIŤ CIEĽ": "troas"}.get(c["underlying"])
        seen = [o for o in own["observations"] if cid in o["ids"] and o["paka"] == lever_of and o["usable"]]
        if seen:
            o = seen[-1]
            band = "" if o["gain_in_band"] is None else (", v rámci bežného kolísania" if o["gain_in_band"]
                                                         else ", mimo bežného kolísania")
            c["reason"] += (f". Vlastná skúsenosť: {o['day']} zmena o {sk_pct(o['change'])} → náklady {sk_pct(o['cost'])}, "
                            f"{'hodnota' if has_value else 'konverzie'} {sk_pct(o['gain'])}{band}")
        if c["dominant"]:
            day, share, value = c["dominant"]
            c["reason"] += (f". POZOR: {day.isoformat()} tvorí {share * 100:.0f} % hodnoty konverzií okna "
                            f"({sk_num(value)}); výkon stojí na jednom dni, over objednávku")
        c["responses"] = [r for r in (response(s, c, has_value) for s in simulations.get(cid, [])) if r]
        c["cap_check"] = cap_check(c, *cpc90.get(cid, (0.0, 0)))
        if c["cap_check"]:
            c["marginal_cpc"] = marginal_cpc(cpc90.get(cid, (0.0, 0))[1], *hard90.get(cid, (0.0, 0.0)), has_value,
                                             minfo["margin"], minfo["vat"], args.goal_cpa)
            c["cap_check"]["text"] += cap_vs_marginal(c.get("cap"), c["marginal_cpc"])
        rows.append(c)
    rows.sort(key=lambda c: -c["main"]["cost"])
    reconcile_portfolios(rows, today)

    metric_text = change_impact.metric_text(has_value, metric_source)
    print(f"# {account['name']} — rozpočet, cieľ, alebo nič\n")
    print(f"Beh {today.isoformat()} · okno {start.isoformat()} až {end.isoformat()} (posledných {args.lag_days} dní "
          f"vynechaných) · mena {currency} · hodnotené cez {metric_text} · archív zmien od {coverage.get('od', '?')}")
    if curve:
        marks = ", ".join(f"do {d} dní {arrived_share(curve, d) * 100:.0f} %" for d in (3, 7, 14, 30))
        account_series: dict[date, dict] = defaultdict(lambda: {"cost": 0.0})
        for c in rows:
            for day, m in daily.get(c["id"], {}).items():
                account_series[day]["cost"] += m["cost"]
        print(f"Dobiehanie konverzií ({'hodnota' if has_value else 'počet'}): {marks}. Zrelosť okna: {WINDOW_DAYS} dní "
              f"{maturity(curve, account_series, start, end, today) * 100:.0f} %, posledných {RECENT_DAYS} dní "
              f"{maturity(curve, account_series, recent_start, end, today) * 100:.0f} %. Plnenie cieľa je prepočítané na dozreté.")
    else:
        print("Dobiehanie konverzií sa nedalo určiť (žiadne konverzie spred 60–150 dní); plnenie cieľa je surové.")
    if has_value:
        print(change_impact.margin_header(minfo))
    if sale:
        print(f"**Okno obsahuje týždeň Black Friday** ({sale[0].isoformat()} až {sale[1].isoformat()}). Výkon výpredaja nie "
              f"je východisko pre cieľ (zmeny cieľa podľa tohto okna nerob); rozpočtové verdikty čítaj so sezónou.")
    marks = overlapping_marks(fetch_bidding_marks(ga, customer_id), start, end)
    if marks:
        print("**Okno je poznačené:** " + "; ".join(f"{m['kind']} „{m['name']}“ {m['start']} až {m['end']}" for m in marks)
              + ". Výsledok týchto dní ber opatrne.")
    print("Skript v účte nič nemení. Zmenu merania nevidí: pred zásahom pozri log klienta.")
    soft_total = sum(c["soft_conv"] for c in rows)
    if soft_total:
        soft_actions = sorted({f"{a['name']} ({SOFT_CATEGORIES[a['category']]})" for a in counted_actions
                               if a["category"] in SOFT_CATEGORIES})
        print(f"**POZOR, signál pre bidding:** v konverziách kampaní je {sk_num(soft_total, 1)} mäkkých konverzií "
              f"(košík, zobrazenie stránky a pod.)"
              + (f"; v stĺpci Konverzie účtu sú akcie {', '.join(soft_actions)}" if soft_actions else
                 "; ako primárne ich majú ciele kampaní")
              + ". Výkon a verdikty nižšie ich nepočítajú.")
    if not has_value:
        many = sorted(a["name"] for a in counted_actions
                      if a["category"] in LEAD_CATEGORIES and a["counting"] == "MANY_PER_CLICK")
        if many:
            print(f"Dopytové akcie s počítaním „každá“ (jeden človek sa môže rátať viackrát): {', '.join(many)}. "
                  f"Pri dopytoch má byť „jedna“; zmena sa robí v Google Ads.")
    if has_value:
        once = sorted(a["name"] for a in counted_actions if a["category"] == "PURCHASE" and a["counting"] == "ONE_PER_CLICK")
        if once:
            print(f"Nákupné akcie s počítaním „jedna“: {', '.join(once)}. Druhá objednávka z toho istého kliku sa "
                  f"neráta; na e-shope má byť „každá“.")
    for a in counted_actions:
        tail = window_tail(action_lag.get(a["name"], {}), a["window"])
        if tail is not None and tail >= WINDOW_TAIL:
            print(f"**Konverzné okno je krátke:** {a['name']} má okno {a['window']} dní a {tail * 100:.0f} % jej "
                  f"konverzií príde v poslednej tretine okna (kliky spred 91–180 dní). Neskoršie konverzie sa nerátajú "
                  f"vôbec; predĺženie (najviac 90 dní) schvaľuje používateľ, je to zmena merania.")
    # Cieľ účtu, ktorý nesedí k metrike, sa nepoužije. Bez tejto vety by to vo výstupe nebolo vidno.
    unused = "--goal-roas" if args.goal_roas and not has_value else "--goal-cpa" if args.goal_cpa and has_value else None
    if unused:
        print(f"**POZOR: {unused} sa nepoužil.** Účet sa hodnotí cez {metric_text}. Ak to nesedí, pridaj "
              f"`--metric {'value' if unused == '--goal-roas' else 'conv'}` alebo oprav `metric` účtu v konfigurácii.")
    print()

    print("## 1. Verdikt po kampaniach\n")
    print("| Kampaň | Stratégia | Výkon za okno | Rozpočet/deň (čerpanie) | Verdikt | Dôvod |")
    print("|---|---|---|---|---|---|")
    for c in rows:
        budget = f"{sk_num(c['budget'], 1)}{' zdieľaný' if c['shared'] else ''} ({c['utilization'] * 100:.0f} %)"
        print(f"| {cell(c['name'])} | {strategy_text(c)} | {performance_text(c, has_value)} | {budget} "
              f"| **{c['verdict']}** | {cell(c['reason'])} |")
    freeze = freeze_until(rows)
    if freeze:
        waiting = sum(1 for c in rows if c["verdict"] == "ČAKAŤ")
        print(f"\n**Zmrazenie:** {waiting} z {len(rows)} kampaní je v čakacej dobe. Ďalšie zásahy do rozpočtov a cieľov "
              f"zbierať a urobiť naraz od {freeze.isoformat()}; každý zásah medzitým posúva deň, od ktorého sa výsledok dá vyhodnotiť.")

    noted: dict[tuple, list[str]] = defaultdict(list)
    for c in rows:
        if c["last_note"]:
            noted[(c["last_note"][0], ", ".join(c["last_note"][1]))].append(c["name"])
    for (day, levers), names in sorted(noted.items()):
        where = "po konci okna, vo výkone ešte nie je" if day > end else "v okne, výkon ju obsahuje len sčasti"
        count = "v 1 kampani" if len(names) == 1 else f"v {len(names)} kampaniach"
        print(f"\nZmena nastavenia {day.isoformat()} ({levers}) {count}: {where}. Čakaciu dobu nespúšťa.")

    # --- 1b. Podiel zobrazení za 12 týždňov: ktorá strata sa pohla
    last_sunday = today - timedelta(days=today.isoweekday())
    first_monday = last_sunday - timedelta(days=7 * IS_TREND_WEEKS - 1)
    all_weeks = [(first_monday + timedelta(days=7 * i)).isoformat() for i in range(IS_TREND_WEEKS)]
    trends = {cid: (data["name"], is_trend(data["weeks"], all_weeks))
              for cid, data in fetch_is_weekly(ga, customer_id, last_sunday, prefix).items()}
    trends = {cid: (name, t) for cid, (name, t) in trends.items() if t}
    if trends:
        print(f"\n## 1b. Podiel zobrazení vo vyhľadávaní: prvé a posledné {IS_BLOCK_WEEKS} týždne z {IS_TREND_WEEKS} "
              f"({all_weeks[0]} až {last_sunday.isoformat()})\n")
        flagged = [(name, t) for name, t in trends.values() if t["flag"]]
        if flagged:
            print("| Kampaň | Podiel zobrazení | Strata pre rozpočet | Strata na hodnotení | Príčina |")
            print("|---|---|---|---|---|")
            for name, t in sorted(flagged, key=lambda x: -max(abs(v) for v in x[1]["moves"].values())):
                f, l = t["first"], t["last"]
                print(f"| {cell(name)} | {f['share'] * 100:.0f} → {l['share'] * 100:.0f} % | {f['budget'] * 100:.0f} → "
                      f"{l['budget'] * 100:.0f} % | {f['rank'] * 100:.0f} → {l['rank'] * 100:.0f} % | {is_cause(t['moves'])} |")
        quiet = len([t for _, t in trends.values() if not t["flag"] and not t["thin"]])
        thin = [name for name, t in trends.values() if t["thin"]]
        print(f"\nKampaní s pohybom o {IS_MOVE_POINTS} a viac bodov: {len(flagged)}, bez takého pohybu: {quiet}"
              + (f", priveľmi málo zobrazení na porovnanie: {cell('; '.join(thin))}" if thin else "")
              + ". Príčinou je strata, ktorá sa pohla, podiel je len prejav; podiely sú vážené oprávnenými zobrazeniami. "
              "Konkurentov ukáže len export Štatistík aukcií z rozhrania.")

    # --- 1c. Strop CPC oproti priemernému CPC za 90 dní
    caps = [c for c in rows if c["cap_check"]]
    if caps:
        print(f"\n## 1c. Strop CPC oproti priemernému CPC za {CAP_WINDOW_DAYS} dní\n")
        print("| Kampaň | Stratégia | Strop | Priemerné CPC (kliky) | Pomer | Hraničné CPC | Stav | Čo s tým |")
        print("|---|---|---:|---|---:|---|---|---|")
        for c in caps:
            k = c["cap_check"]
            print(f"| {cell(c['name'])} | {strategy_text(c).split(',')[0]} | {sk_num(c.get('cap'), 2)} "
                  f"| {sk_num(k['cpc'], 2)} ({k['clicks']}) | {'—' if k['ratio'] is None else sk_num(k['ratio'], 1) + '×'} "
                  f"| {marginal_cpc_cell(c.get('marginal_cpc'))} | **{k['state']}** | {cell(k['text'])} |")
        print(f"\nPásmo z references/bidding-tactics.md: {sk_num(CAP_LOW, 0)}–{sk_num(CAP_HIGH, 0)}× priemerného CPC, "
              f"hygiena {sk_num(CAP_HYGIENE, 0)}×, {sk_num(CAP_CREEP, 1)}–{sk_num(CAP_LOW, 0)}× len zámerne proti rastu "
              f"CPC. Strop obmedzuje ponuku, nie zaplatenú cenu: kliky nad ním kampaň nekúpi lacnejšie, prestane ich "
              f"kupovať. Pred sezónou stropy zdvihni; pri sezónnom účte ber priemer z minuloročnej špičky (ručne). "
              f"Zmena stropu spúšťa čakaciu dobu.")
        if any(c.get("marginal_cpc") for c in caps):
            what = (f"hodnota konverzií bez DPH{' a vratiek' if minfo['returns'] else ''} × marža ÷ kliky, pri ňom je zisk po reklame nula" if has_value else
                    "cieľová cena za konverziu (--goal-cpa) × konverzie ÷ kliky, nad ním kampaň cieľ neplní")
            print(f"\nHraničné CPC: {what}; tvrdé konverzie za {CAP_WINDOW_DAYS} dní, v zátvorke 95 % interval pod "
                  f"{MIN_CONV_FOR_TARGET} konverziami. Je to priemer kampane: jednotlivé slovo či produkt znesie viac "
                  f"alebo menej. Pri cieli tROAS / tCPA len informácia, ponuky riadi cieľ"
                  + ("" if minfo["vat_known"] or not has_value else "; DPH v hodnote konverzií nie je zadaná, ráta sa "
                     "ako bez DPH (pole value_vat)") + ".")
        else:
            print("\nHraničné CPC sa neráta: " + ("chýba marža (pole `margin` účtu alebo --margin)." if has_value
                                                   else "chýba cieľová cena za konverziu (--goal-cpa, z briefu)."))

    print("\n## 2. Čo by zmena priniesla\n")
    print("### a) Podľa simulácií Googlu\n")
    with_sim = [c for c in rows if c["responses"]]
    if with_sim:
        print("| Kampaň | Zmena | Náklady | Prínos | Ďalšie euro oproti priemeru | Týždeň simulácie |")
        print("|---|---|---:|---|---|---|")
        for c in with_sim:
            for r in c["responses"]:
                if r["lever"] == "rozpočet":
                    change = f"rozpočet {sk_num(r['now'], 1)} → {sk_num(r['new'], 1)}"
                elif r["lever"] == "tROAS":
                    change = f"tROAS {r['now'] * 100:.0f} % → {r['new'] * 100:.0f} %"
                else:
                    change = f"tCPA {sk_num(r['now'], 2)} → {sk_num(r['new'], 2)}"
                if r.get("out_of_range"):
                    print(f"| {cell(c['name'])} | {change} | — | — | mimo rozsahu simulácie "
                          f"({sk_num(r['range'][0], 1)}–{sk_num(r['range'][1], 1)}) | {r['start']} – {r['end']} |")
                    continue
                if r["by_value"]:
                    gain = f"hodnota {sk_pct(r['gain'])}"
                    extra = ("—" if r["marginal"] is None else
                             f"výnos {sk_num(r['marginal'] * 100)} % (priemer kampane "
                             f"{'—' if r['average'] is None else sk_num(r['average'] * 100) + ' %'})")
                else:
                    gain = f"konverzie {sk_pct(r['gain'])}"
                    extra = ("žiadna konverzia navyše" if r["marginal"] is None else
                             f"ďalšia konverzia za {sk_num(r['marginal'], 2)} (priemer kampane "
                             f"{'—' if r['average'] is None else sk_num(r['average'], 2)})")
                if r["weak"]:
                    extra += f". Slabý podklad: simulácia stojí na {sk_num(r['base']['conv'], 1)} konverzie za týždeň"
                print(f"| {cell(c['name'])} | {change} | {sk_pct(r['cost'])} | {gain} "
                      f"| {extra} | {r['start']} – {r['end']} |")
        print("\nModel Googlu z jedného týždňa: smer, nie prognóza. „Ďalšie euro“ je to, čo prinesú peniaze navyše; "
              "priemer je za celú kampaň a pri rozhodovaní o pridaní zavádza.")
    else:
        print("Google pre kampane tohto účtu simuláciu rozpočtu ani cieľa neponúka.")
    without = [c["name"] for c in rows if not c["responses"]]
    if without and with_sim:
        print(f"\nBez použiteľnej simulácie ({len(without)} z {len(rows)}): {cell('; '.join(without))}.")

    print("\n### b) Podľa našich vlastných zmien\n")
    if own["observations"]:
        print(change_impact.render_observations(own["observations"], has_value))
        print(f"\nDetail každej zmeny: `python3 scripts/change_impact.py --client {args.client}`.")
    else:
        skipped = len(own["results"])
        print("V archíve zatiaľ nie je žiadna vyhodnotiteľná zmena rozpočtu ani cieľa"
              + (f" ({skipped} je príliš čerstvých alebo príliš blízko seba)." if skipped else "."))

    allocation = None
    if args.monthly_budget:
        print("\n## 3. Rozdelenie fixného rozpočtu\n")
        pace = sum(c["pace"] for c in rows) * MONTH_DAYS
        ceiling = sum({c["budget_resource"]: c["budget"] for c in rows}.values()) * MONTH_DAYS
        diff = pace - args.monthly_budget
        print(f"Mesačný rozpočet {sk_num(args.monthly_budget)} {currency}. Tempo podľa okna {sk_num(pace)} "
              f"({sk_pct(diff / args.monthly_budget)} oproti rozpočtu). Nastavené denné rozpočty dovolia najviac "
              f"{sk_num(ceiling)} mesačne.")
        receivers = [c for c in rows if c["verdict"] == "ZVÝŠIŤ ROZPOČET"]
        free = [(c, c["budget"] - c["daily_cost"]) for c in rows
                if not c["limited"] and c["utilization"] < UNUSED_UTILIZATION]
        # Rozpor v portfóliu nie je slabý výkon: kampaň cieľ prekonáva, len sa nezhoduje s ostatnými.
        weak = savings_donors(rows)
        if receivers:
            print("\n**Kam pridať (plnia cieľ a brzdí ich rozpočet):** "
                  + cell("; ".join(f"{c['name']} (+{sk_num(c['budget'] * (BUDGET_STEP[0] - 1), 1)} až "
                                   f"+{sk_num(c['budget'] * (BUDGET_STEP[1] - 1), 1)}/deň)" for c in receivers)) + ".")
        else:
            print("\n**Kam pridať:** žiadna kampaň teraz nespĺňa podmienku (plní cieľ a brzdí ju rozpočet).")
        if free:
            print("**Nečerpané rozpočty (zníženie nič nestojí, ale ani neuvoľní reálne peniaze):** "
                  + cell("; ".join(f"{c['name']} ({sk_num(amount, 1)}/deň nevyužitých)" for c, amount in free)) + ".")
        if weak:
            print("**Odkiaľ brať, ak treba šetriť (neplnia cieľ):** "
                  + cell("; ".join(f"{c['name']} (po dozretí plní cieľ na {c['ratio_main'] * 100:.0f} %)"
                                   for c in weak)) + ".")
        if diff > 0 and not weak:
            print("Tempo je nad rozpočtom a žiadna kampaň výrazne nezaostáva za cieľom: krátiť pomerne, nie podľa ROAS.")

        gain_key = "value" if has_value else "conv"
        # Zdieľaný rozpočet je jedna suma pre viac kampaní: po kampaniach sa rozdeliť nedá, preto do kriviek nejde.
        curves = {c["id"]: next(s["points"] for s in simulations[c["id"]] if s["kind"] == "BUDGET")
                  for c in rows if any(s["kind"] == "BUDGET" for s in simulations.get(c["id"], []))
                  and not c["brand_tis"] and not c["shared"]}
        curves = {cid: pts for cid, pts in curves.items() if pts[-1][gain_key] > 0}
        shared_out = [c["name"] for c in rows if c["shared"] and any(s["kind"] == "BUDGET"
                                                                     for s in simulations.get(c["id"], []))]
        if shared_out:
            print(f"\nKampane so zdieľaným rozpočtom sa do prerozdelenia nepočítajú (zmena by zmenila všetky kampane "
                  f"zdieľaného rozpočtu): {cell('; '.join(shared_out))}.")
        if len(curves) >= 2:
            names = {c["id"]: c for c in rows}
            total = sum(names[cid]["budget"] for cid in curves)
            allocation = best_allocation(curves, total, gain_key)
            now_points = {cid: interpolate(curves[cid], names[cid]["budget"]) for cid in curves}
            if allocation and all(now_points.values()):
                now_gain = sum(point[gain_key] for point in now_points.values())
                new_gain = sum(interpolate(curves[cid], allocation[cid])[gain_key] for cid in curves)
            if not allocation or not all(now_points.values()):
                allocation = None
                print("\nKrivky Googlu sa na prerozdelenie nedajú použiť: dnešné rozpočty sú mimo rozsahu simulácií.")
            elif (rel(new_gain, now_gain) or 0) < MIN_ALLOCATION_GAIN:
                print(f"\n**Podľa kriviek Googlu** je dnešné rozdelenie medzi {len(curves)} kampaňami so simuláciou "
                      f"rozpočtu blízko najlepšiemu: iné by pri rovnakom súčte {sk_num(total, 1)}/deň prinieslo "
                      f"najviac {sk_pct(rel(new_gain, now_gain))}, čo je pod rozlíšením simulácie.")
                allocation = None
            else:
                print(f"\n**Podľa kriviek Googlu** (len kampane so simuláciou rozpočtu, rovnaký súčet "
                      f"{sk_num(total, 1)}/deň, rozdelenie s najvyšším súčtom prínosu):\n")
                print("| Kampaň | Rozpočet teraz | Podľa kriviek | Smer |")
                print("|---|---:|---:|---|")
                for cid in curves:
                    now_b, new_b = names[cid]["budget"], allocation[cid]
                    direction = "pridať" if new_b > now_b * 1.05 else "ubrať" if new_b < now_b * 0.95 else "nechať"
                    print(f"| {cell(names[cid]['name'])} | {sk_num(now_b, 1)} | {sk_num(new_b, 1)} | {direction} |")
                print(f"\nOdhad za týždeň: {'hodnota' if has_value else 'konverzie'} {sk_num(now_gain, 0 if has_value else 1)} → "
                      f"{sk_num(new_gain, 0 if has_value else 1)} ({sk_pct(rel(new_gain, now_gain))}). Ber ako smer: meniť "
                      f"po krokoch 10–20 %, rešpektovať čakaciu dobu z časti 1 a výsledok overiť.")
                if not has_value:
                    print("\n**Pozor, lead gen:** krivky rátajú počet konverzií, nie kvalitu dopytov. Ak sa kampane "
                          "líšia kvalitou konverzií (typicky PMax s klikmi na e-mail a telefón oproti Search), toto "
                          "rozdelenie neplatí. Kvalitu ukáže `/lead-review`.")
        else:
            print("\nSimuláciu rozpočtu majú menej než dve porovnateľné kampane, prerozdelenie podľa kriviek sa "
                  "nedá spočítať. Platia pravidlá vyššie.")

    # --- 4. Priestor na rast pri cieli: po aký rozpočet ďalšie euro ešte plní cieľ.
    gain_key = "value" if has_value else "conv"
    gain_word = "hodnota" if has_value else "konverzie"
    base_spend = sum(c["pace"] for c in rows) * MONTH_DAYS
    base_gain = sum(c["main"][gain_key] for c in rows) * MONTH_DAYS / WINDOW_DAYS
    headroom, excluded, curve_candidates = [], defaultdict(list), []
    for c in rows:
        sim = next((s for s in simulations.get(c["id"], []) if s["kind"] == "BUDGET"), None)
        if c["brand_tis"]:
            excluded["brand na cieľový podiel zobrazení (strop je dopyt po značke)"].append(c["name"])
        elif c["shared"]:
            excluded["zdieľaný rozpočet"].append(c["name"])
        elif not c["target_kind"]:
            excluded["bez cieľa (zadaj --goal-roas/--goal-cpa)"].append(c["name"])
        elif (c["target_kind"] == "roas") != has_value:
            excluded["cieľ nesedí k metrike účtu"].append(c["name"])
        elif c["underlying"] not in GROWTH_VERDICTS:
            excluded[f"verdikt {c['underlying']}"].append(c["name"])
        elif not sim:
            excluded["bez simulácie rozpočtu" + (" (pri ZVÝŠIŤ ROZPOČET jeden krok a meranie; orientačne časť 4b)"
                                                 if c["underlying"] == "ZVÝŠIŤ ROZPOČET" else " (orientačne časť 4b)")
                     ].append(c["name"])
            curve_candidates.append(c)
        elif not any(p[gain_key] > 0 for p in sim["points"]):
            excluded[f"simulácia bez {'hodnoty' if has_value else 'konverzií'}"].append(c["name"])
        else:
            result = efficient_ceiling(sim["points"], c["budget"], c["target_kind"], c["target"], gain_key)
            if result is None:
                excluded["dnešný rozpočet mimo rozsahu simulácie"].append(c["name"])
                continue
            base_point = interpolate(sim["points"], c["budget"])
            headroom.append({"c": c, "sim": sim, "scale": MONTH_DAYS / sim_days(sim), **result,
                             "weak": base_point["conv"] < WEAK_SIM_CONV})

    def target_text(c: dict) -> str:
        source = {"účet": "účtu", "portfólio": "portfólia", "skupiny": "skupín"}.get(c["target_source"], "kampane")
        return (f"ROAS {c['target'] * 100:.0f} % ({source})" if c["target_kind"] == "roas"
                else f"CPA {sk_num(c['target'], 2)} ({source})")

    def marginal_text(h: dict) -> str:
        stop = h["stop"]
        if h["coarse"]:
            return (f"najbližší bod simulácie až pri {sk_num(h['coarse'], 1)}/deň: cena ďalšieho eura pri malom kroku "
                    f"sa nedá určiť, jeden krok a meranie")
        if stop is None:
            last = h["sim"]["points"][-1]["x"]
            return f"simulácia končí pri {sk_num(last, 1)}/deň, strop môže byť vyššie"
        if not stop["spends"]:
            return f"nad {sk_num(h['ceiling'], 1)}/deň už viac nemíňa"
        if stop["marginal"] is None:
            return f"krok na {sk_num(stop['x'], 1)}/deň neprinesie konverziu"
        m = stop["marginal"]
        what = f"výnos {m * 100:.0f} %" if h["c"]["target_kind"] == "roas" else f"konverzia za {sk_num(m, 2)}"
        return f"krok na {sk_num(stop['x'], 1)}/deň: {what}"

    def blended(spend: float, gain: float) -> str:
        if has_value:
            return f"ROAS {gain / spend * 100:.0f} %" if spend else "—"
        return f"CPA {sk_num(spend / gain, 2)}" if gain else "—"

    print("\n## 4. Priestor na rast pri cieli\n")
    if headroom:
        print("Po aký denný rozpočet každé ďalšie euro podľa simulácie Googlu ešte plní cieľ kampane (nie v priemere, "
              "ale na peniazoch navyše). Mesačné čísla sú prepočet týždňa simulácie.\n")
        print(f"| Kampaň | Cieľ | Rozpočet/deň teraz → strop | Navyše mesačne: náklady / {gain_word} "
              f"| Za stropom | Simulácia |")
        print("|---|---|---|---|---|---|")
        for h in sorted(headroom, key=lambda h: -h["extra_cost"] * h["scale"]):
            c = h["c"]
            room = (f"{sk_num(c['budget'], 1)} → {sk_num(h['ceiling'], 1)}" if h["ceiling"] > c["budget"]
                    else f"{sk_num(c['budget'], 1)} (strop neurčený)" if h["coarse"]
                    else f"{sk_num(c['budget'], 1)} (žiadny priestor)")
            extra = (f"+{sk_num(h['extra_cost'] * h['scale'])} / +{sk_num(h['extra_gain'] * h['scale'], 0 if has_value else 1)}"
                     if h["ceiling"] > c["budget"] else "—")
            weak = ", slabý podklad" if h["weak"] else ""
            print(f"| {cell(c['name'])} | {target_text(c)} | {room} | {extra} | {marginal_text(h)} "
                  f"| {h['sim']['start']} – {h['sim']['end']}{weak} |")
        extra_cost = sum(h["extra_cost"] * h["scale"] for h in headroom)
        extra_gain = sum(h["extra_gain"] * h["scale"] for h in headroom)
        weak_cost = sum(h["extra_cost"] * h["scale"] for h in headroom if h["weak"])
        digits = 0 if has_value else 1
        if extra_cost > 0:
            print(f"\nÚčet dnes míňa {sk_num(base_spend)} {currency} mesačne ({blended(base_spend, base_gain)}). Pri "
                  f"cieli kampaní sa podľa simulácií dá pridať {sk_num(extra_cost)} mesačne, {gain_word} navyše "
                  f"{sk_num(extra_gain, digits)} (pesimisticky {sk_num(extra_gain / LOW_CASE, digits)}, ak je každé "
                  f"ďalšie euro o {(LOW_CASE - 1) * 100:.0f} % horšie)"
                  + (f"; z toho {sk_num(weak_cost)} na slabom podklade (pod {sk_num(WEAK_SIM_CONV)} konverzie "
                     f"v simulácii)" if weak_cost else "") + ".")
        else:
            print(f"\nÚčet dnes míňa {sk_num(base_spend)} {currency} mesačne ({blended(base_spend, base_gain)}). "
                  f"Žiadna simulácia nepodloží pri cieli ďalšie peniaze (dôvod v stĺpci „Za stropom“).")
    else:
        print("Žiadna kampaň s cieľom nemá simuláciu rozpočtu, z ktorej by sa dal priestor spočítať.")
    for reason, names in excluded.items():
        print(f"\nMimo výpočtu, {reason}: {cell('; '.join(names))}.")

    # --- 4b. Orientačne z vlastnej histórie: kampane bez simulácie alebo s príliš hrubou simuláciou
    curve_candidates += [h["c"] for h in headroom if h["coarse"]]
    curves = []
    if curve_candidates:
        hist = fetch_daily(ga, customer_id, end - timedelta(days=7 * CURVE_WEEKS + 7), end)
        soft_hist, _ = fetch_conversion_mix(ga, customer_id, end - timedelta(days=7 * CURVE_WEEKS + 7), end)
        remove_soft(hist, soft_hist)
        for c in curve_candidates:
            curves.append({"c": c, **history_curve(weekly_points(hist.get(c["id"], {}), end, gain_key),
                                                   c["target_kind"], c["target"], c["daily_cost"])})
        print(f"\n### 4b. Orientačne z vlastnej histórie (kampane bez použiteľnej simulácie Googlu)\n")
        print(f"Krivka klesajúcich výnosov z {CURVE_WEEKS} celých týždňov kampane: {gain_word} = b + a · ln(náklady). "
              f"Týždne sa líšia aj sezónou, akciami a zmenami v kampani, preto je to smer, nie plán: do plánu rastu "
              f"nevstupuje a pri zmene rozpočtu platí jeden krok (+10–20 %) a meranie cez `change_impact.py`.\n")
        print("| Kampaň | Cieľ | Míňa/deň (rozpočet) | Ďalšie euro pri dnešnej útrate | Odhad stropu/deň | Podklad |")
        print("|---|---|---|---|---|---|")
        for k in curves:
            c = k["c"]
            basis = (f"{k['weeks']} týždňov" + (f", útrata {sk_num(k['lo_daily'], 1)}–{sk_num(k['hi_daily'], 1)}/deň"
                                                 if "lo_daily" in k else "")
                     + (f", R² {k['r2']:.2f}" if "r2" in k else "")
                     + (", slabá zhoda" if "r2" in k and not k.get("skipped") and k["r2"] < CURVE_WEAK_R2 else ""))
            spend = f"{sk_num(c['daily_cost'], 1)} ({sk_num(c['budget'], 1)})"
            if k.get("skipped"):
                print(f"| {cell(c['name'])} | {target_text(c)} | {spend} | — | nedá sa určiť: {k['skipped']} | {basis} |")
                continue
            m = k["marginal_now"]
            marginal = (f"výnos {m * 100:.0f} %" if c["target_kind"] == "roas" else f"konverzia za {sk_num(m, 2)}")
            if k["below_history"]:
                room = f"pod {sk_num(k['lo_daily'], 1)}: ďalšie euro neplní cieľ v celom rozsahu histórie"
            elif k["beyond_history"]:
                room = f"aspoň {sk_num(k['ceiling_daily'], 1)} (za hranicou histórie sa nedá povedať)"
            elif k["ceiling_daily"] < c["daily_cost"]:
                room = f"{sk_num(k['ceiling_daily'], 1)}: dnešná útrata je nad ním, ďalšie euro cieľ neplní"
            else:
                room = f"{sk_num(k['ceiling_daily'], 1)}"
            print(f"| {cell(c['name'])} | {target_text(c)} | {spend} | {marginal} | {room} | {basis} |")

    monthly_rows = run_monthly(ga, customer_id, prefix, today, has_value, minfo, currency, curve)

    if args.growth_to:
        target_spend = args.growth_to
        print(f"\n### Plán rastu na {sk_num(target_spend)} {currency} mesačne\n")
        funded_rows = [h for h in headroom if h["ceiling"] > h["c"]["budget"]]
        expansion = ("Ten musí prísť z rozšírenia, nie z rozpočtu: kandidáti na presnú zhodu (`search_structure.py`, "
                     "časť 5), témy trhu bez pokrytia (`keyword_monitor.py gap`), test nového typu kampane najviac "
                     "za 10 % rozpočtu. Alebo uvoľniť cieľ, čo je rozhodnutie klienta.")
        if target_spend <= base_spend:
            print(f"Účet už teraz míňa {sk_num(base_spend)} mesačne, čo je nad cieľom plánu.")
        elif not funded_rows:
            print(f"Žiadna kampaň nemá spočítaný priestor pri cieli (dôvody pri kampaniach vyššie). Chýba celých "
                  f"{sk_num(target_spend - base_spend)} mesačne. {expansion}")
        else:
            wait = max(cooldown_days(h["c"]) for h in funded_rows)
            first_day = max([today] + [h["c"]["wait_until"] for h in funded_rows if h["c"].get("wait_until")])
            funded = [{"id": h["c"]["id"], "now": h["c"]["budget"], "ceiling": h["ceiling"], "points": h["sim"]["points"],
                       "gain_key": gain_key, "scale": h["scale"]} for h in funded_rows]
            phases = plan_phases(funded, base_spend, target_spend, first_day, wait)
            names = {h["c"]["id"]: h["c"]["name"] for h in funded_rows}
            print(f"| Fáza | Od | Rozpočty/deň | Náklady mesačne | {gain_word.capitalize()} navyše (pesimisticky) | Účet |")
            print("|---|---|---|---:|---|---|")
            previous = {f["id"]: f["now"] for f in funded}
            for p in phases:
                moved = "; ".join(f"{names[fid]} {sk_num(previous[fid], 1)} → {sk_num(b, 1)}"
                                  for fid, b in p["budgets"].items() if b > previous[fid] + 1e-9)
                previous = p["budgets"]
                digits = 0 if has_value else 1
                print(f"| {p['n']} | {p['day'].isoformat()} | {cell(moved)} | {sk_num(p['spend'])} "
                      f"| +{sk_num(p['extra_gain'], digits)} ({sk_num(p['extra_gain_low'], digits)}) "
                      f"| {blended(p['spend'], base_gain + p['extra_gain'])} |")
            reached = phases and phases[-1]["spend"] >= target_spend
            top = phases[-1]["spend"] if phases else base_spend
            if reached:
                print(f"\nCieľ {sk_num(target_spend)} mesačne: fáza {phases[-1]['n']}, najskôr od "
                      f"{phases[-1]['day'].isoformat()}. Vyhodnotenie poslednej fázy o {wait} dní neskôr.")
            else:
                print(f"\n**Pri cieli kampaní simulácie unesú najviac {sk_num(top)} mesačne** "
                      f"({sk_pct(rel(top, base_spend))} oproti dnešku). Chýba {sk_num(target_spend - top)} mesačne. "
                      f"{expansion}")
            steps_needed = 0
            grown = base_spend
            while grown < target_spend and steps_needed < 50:
                grown *= GROWTH_STEP
                steps_needed += 1
            print(f"\nTempo: fáza = +{(GROWTH_STEP - 1) * 100:.0f} % rozpočtu každej kampane s priestorom, ďalšia po "
                  f"{wait} dňoch a po kontrole z playbooku (príjemca míňa, plní cieľ, účet nestratil). Aj keby priestor "
                  f"nebol problém, cesta z {sk_num(base_spend)} na {sk_num(target_spend)} je aspoň {steps_needed} "
                  f"{'fáza' if steps_needed == 1 else 'fázy' if steps_needed < 5 else 'fáz'} "
                  f"(~{(steps_needed - 1) * wait} dní do poslednej). Prínos je odhad zo simulácií z jedného týždňa: "
                  f"sezónu nepozná (pozri sezónnosť tém v keyword monitore) a pri lead gene ráta počet, nie kvalitu.")

    if args.json:
        Path(args.json).write_text(json.dumps(
            {"client": args.client, "run": today.isoformat(), "window": [start.isoformat(), end.isoformat()],
             "currency": currency, "has_value": has_value, "margin": minfo, "lag_curve": curve,
             # denné série a zásahy majú dátum ako kľúč (JSON ho nevie); zásahy sú v archíve zmien
             "campaigns": [{k: v for k, v in c.items() if k not in ("conv_series", "pool_series", "changes")}
                           for c in rows],
             "own_changes": own["observations"], "allocation": allocation,
             "headroom": [{k: v for k, v in h.items() if k not in ("c", "sim")} | {"id": h["c"]["id"]}
                          for h in headroom],
             "history_curves": [{k: v for k, v in x.items() if k != "c"} | {"id": x["c"]["id"]} for x in curves],
             "months": monthly_rows},
            ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
