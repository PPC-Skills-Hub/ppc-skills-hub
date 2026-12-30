---
description: Bannery z fotiek klienta pre PMax, Demand Gen a nahrávané bannery Obsahovej siete – brand manuál (farby, písma, logo) a skladač s orezom do rozmerov Googlu, šablónou alebo prekryvom a kontrolou
---

Bannery z fotiek klienta pre $ARGUMENTS.

1. **Identifikuj klienta a kanál.** Ak $ARGUMENTS je prázdne, opýtaj sa na klienta. Prečítaj
   `clients/<klient>/brief.md` (fakty, čo sa nesmie tvrdiť, cieľovka) a `operations/playbooks/bannery-skill.md`.
   Zisti, pre ktorú kampaň bannery sú (PMax, Demand Gen, alebo nahrávané bannery Obsahovej siete, `kanal: gdn`) a či klient nemá vlastné bannery; ak má, použi tie.
2. **Brand manuál:** ak `clients/<klient>/brand/brand.json` chýba, založ ho podľa playbooku, krok 1
   (`python3 scripts/brand_manual.py scan | import`, potom `fonts`, `check`, `banner_maker.py samples`, `card`).
   Kartu `brand/brand-karta.html` ukáž na odsúhlasenie skôr, než vyrobíš prvú sadu.
3. **Fotky:** pozri `clients/<klient>/creatives/zdroj/`. Ak je prázdny, povedz, aké fotky treba (pôvodná
   veľkosť, na šírku aj na výšku) a skonči; fotky ukladá človek.
4. **Vzhľad a texty na schválenie:** vždy najprv odporuč knižnicu šablón `operations/bannery/sablony.html` (daj klikateľný odkaz a ponúkni, že ju otvoríš v prehliadači; vyberá sa číslom, napr. 3 alebo 2b), povedz, ktoré číslo odporúčaš k týmto fotkám a prečo, a až potom
   riešte texty. Keď sa používateľ pýta len na šablóny („aké máme šablóny bannerov?“), stačí tento odkaz a tabuľka čísel. Šablóny sú `blok` (logo na svetlej ploche, nadpis na farebnej ploche so
   šikmou hranou) a `panel` (jednofarebná plocha s logom, veľkým krátkym nadpisom, podnadpisom a tlačidlom), pri jednom konkrétnom produkte `produkt` (štítok, názov, parametre, cena), na silnú fotku z prostredia `karta` (fotka cez celý banner, texty v karte), na služby a ľudí `vrstvy` (fotka v ráme a prekrývajúce sa karty), na produkt bez ceny `plagat` (vyrezaný produkt na farbe značky), na produkt s vlastnosťami, ktoré treba vysvetliť, `popisky` (2 až 4 vlastnosti s čiarou k miestu na produkte; body urči podľa fotky, ktorú si otvoríš); pruh, nálepka a čistý orez sú jednoduchšie možnosti a aspoň jeden obrázok bez textu
   patrí do každej sady pre PMax. Tlačidlo (`tlacidlo`) len v nahrávaných banneroch (`kanal: gdn`), v obrázkoch pre
   PMax a Demand Gen nie. Predlož tabuľku bannerov (fotka, prekryv, nadpis, podnadpis, nálepka alebo tlačidlo, zdroj
   faktu). Opýtaj sa na formáty a na to, či má byť v obrázku cena. Sadu zapíš až po schválení textov do
   `clients/<klient>/brand/sady/<sada>.json` (vzor `operations/bannery/sada-vzor.json`).
5. **Výroba:** `python3 scripts/banner_maker.py build --client <klient> --set <sada>`. Chyby oprav v sade
   a spusti znova. Každý obrázok otvor a pozri (playbook, krok 3); orez uprav cez `stred`.
6. **Odovzdanie:** ukáž náhľad `clients/<klient>/creatives/nahlad-<sada>.html` a zoznam súborov s nálezmi kontroly.
   Do `log.md` zapíš sadu, fotky a schválenie textov.

Obrázky sa negenerujú, len skladajú z fotiek klienta. Do účtu sa nič nenahráva: nahratie je samostatná zmena
po schválení konkrétnych súborov (pravidlá CLAUDE.md).
