---
description: Denná kontrola účtov na požiadanie – beh nad sledovanými účtami (aj na Windows), výklad nálezov a termínov; keď automatika neprebehla, príčina a dobehnutie
---

Denná kontrola: $ARGUMENTS

Spustí dennú kontrolu sledovaných účtov (`scripts/daily_check.py`, účty a prahy v `operations/daily-check-config.json`)
a vyloží nálezy. Automaticky beží o 9:00 z launchd len na počítači `automation_host` (wrapper
`operations/launchd/daily-check.sh`); tento príkaz ju spustí kedykoľvek a na akomkoľvek počítači, aj na Windows.
Pre kolegov, ktorí automatiku nemajú, je to bežný spôsob dennej kontroly. Skripty účty **len čítajú**. $ARGUMENTS môže obsahovať klienta (`svetloshop`) alebo dátum (`2026-11-20`); bez nich
ide o včerajšok za všetky účty.

## 1. Kde som

1. `git pull` (termíny a konfigurácia účtov musia byť aktuálne).
2. Počítač a interpreter:
   - **macOS:** `PY=.venv/bin/python`, prihlasovacie údaje `source ~/.zshrc`. Automatický počítač je to vtedy, keď
     `scutil --get LocalHostName` = `automation_host`.
   - **Windows** (Claude Code v Git Bash): `PY=.venv/Scripts/python.exe`, pred skriptmi `export PYTHONUTF8=1` (bez neho
     výpis s diakritikou a ⛔ cez rúru spadne na kódovaní). Premenné `GOOGLE_ADS_*` sú v premenných prostredia
     používateľa alebo v `~/.bashrc`, nie v `~/.zshrc`. Windows nikdy nie je `automation_host`.
   - **Kópia bez automatického počítača:** `automation_host` v `operations/daily-check-config.json` je prázdny
     alebo má zástupnú hodnotu `Nazov-pocitaca` (vlastná kópia, v ktorej si automatiku nikto nezapol; vždy na
     Windows). Archívy vtedy nezapisuje nikto iný, preto ich plní tento príkaz (časť 2).
   - Over `GOOGLE_ADS_REFRESH_TOKEN` (len či je nastavená, hodnotu nevypisuj). Chýba → postup v
     `navod-tim.md`, krok 4, alebo `navod-instalacia.md`, krok 3, a skonči. `.venv` chýba alebo nesedí so zámkom → tamže, krok 2.
3. **Len na automatickom počítači:** prebehla dnes automatika? V dnešných riadkoch `operations/daily-check/launchd.log`
   hľadaj `koniec, návratový kód 0` alebo `2`. Je tam → kontrola sa spustí znova (krok 2, aktuálne dáta), reťazec
   archívov už nie. Nie je → krok 2 aj s reťazcom a krok 3 (príčina).

## 2. Beh

Kontrola trvá asi 2 minúty, spúšťaj ju s časovým limitom 10 minút. Spadne s kódom 1 → ukáž chybu, obchádzku nehľadaj.

| Kde | Príkaz | Prečo |
|---|---|---|
| automatický počítač | `$PY scripts/daily_check.py --quiet` | štandardný beh ako o 9:00: `latest.md`, klientske denné reporty, e-mail pri KRITICKOM náleze (ten istý nález v ten deň druhýkrát nepríde, `email-stav.json`) |
| iný počítač (Windows, kolega) | `$PY scripts/daily_check.py --no-notify --no-email --quiet` | notifikácie sú len pre macOS (`osascript`); e-mail by s behom Macu prišiel dvakrát, výsledok vidno tu. E-mail len na požiadanie (bez `--no-email`, s `DAILY_CHECK_SMTP_*` a `daily-check-local.json`) |
| klient alebo dátum v $ARGUMENTS | doplň `--client <klient>` / `--date YYYY-MM-DD` a `--no-notify --no-email` | ručný beh ide do `operations/daily-check/manual/`, spoločný `latest.md` neprepíše a doplní len chýbajúci klientsky report |

Výstup je v `operations/daily-check/` a `clients/<klient>/reports/dailycheck/` na tomto počítači (mimo gitu).

**Automatika dnes neprebehla (len automatický počítač):** po kontrole dobehni zvyšok reťazca wrappera v jeho poradí
a každý krok zapíš do `launchd.log` v jeho tvare, aby ho spúšťač o 30 minút nespustil znova:

```bash
log() { echo "$(date '+%Y-%m-%d %H:%M') $*" >> operations/daily-check/launchd.log; }
log "spúšťam dennú kontrolu (ručne)"          # pred kontrolou z tabuľky
log "koniec, návratový kód $rc (ručne)"        # rc = návratový kód kontroly
$PY scripts/change_archive.py --quiet; log "archív zmien, návratový kód $? (ručne)"
$PY scripts/price_history.py snapshot --quiet; log "história cien, návratový kód $? (ručne)"
$PY scripts/keyword_monitor.py snapshot --if-missing --quiet; log "monitor kľúčových slov, návratový kód $? (ručne)"
```

Monitor slov pri novom mesiaci trvá aj desiatky minút, ten pusti na pozadí.

**Kópia bez automatického počítača:** po kontrole spusti aj archívy, inak sa v tejto kópii neukladajú vôbec
(zmeny staršie ako 30 dní by sa stratili, Sheet zmien by ostal prázdny). Raz denne; keď dnes už bežali
(riadky s dnešným dátumom a „(ručne)“ v `operations/daily-check/launchd.log`), nespúšťaj ich znova:

```bash
mkdir -p operations/daily-check
log() { echo "$(date '+%Y-%m-%d %H:%M') $*" >> operations/daily-check/launchd.log; }
$PY scripts/change_archive.py --quiet; log "archív zmien, návratový kód $? (ručne)"
$PY scripts/price_history.py snapshot --quiet; log "história cien, návratový kód $? (ručne)"
$PY scripts/keyword_monitor.py snapshot --if-missing --quiet; log "monitor kľúčových slov, návratový kód $? (ručne)"
```

Zmenené CSV v `operations/` commitni s ostatnou prácou. Kto pracuje na Macu denne, nech si radšej zapne automatiku
(`navod-instalacia.md`, krok 9): bez nej sa deň, keď príkaz nikto nespustí, v histórii cien stratí.

**Iný počítač, keď automatický existuje: verzované behy nespúšťaj** (archív zmien, história cien, monitor slov). Dva počítače by do tých istých
CSV zapisovali naraz a vznikli by duplicitné riadky (`CLAUDE.md`, „Práca v tíme“). Ak Mac nebeží:

| Beh | Keď Mac nebeží | Kedy to vadí |
|---|---|---|
| archív zmien | Mac dobehne zmeny spätne z `change_event` (30 dní) | Mac mimo prevádzky viac ako ~3 týždne → navrhni používateľovi dočasne presunúť `automation_host` |
| história cien | deň sa stratí, Google drží len dnešnú cenu | prijateľné: história slúži na spätný pohľad, benchmark má diery aj tak |
| monitor slov | dobehne pri ďalšom behu Macu (`--if-missing`) | nevadí |

## 3. Prečo automatika neprebehla (len automatický počítač, keď dnes chýba úspešný beh)

| V dnešnom `launchd.log` | Význam | Čo ďalej |
|---|---|---|
| nič | launchd úlohu nespustil (Mac bol vypnutý, úloha nie je načítaná) | `launchctl print gui/$(id -u)/com.ppcskillshub.daily-check`; chýba → načítať podľa návodu v plist (`bootout` + `bootstrap`), navrhni používateľovi |
| `bez internetu`, `Mac v DarkWake` | spúšťač čakal, pokus nezapočítal | po ručnom behu nič; opakuje sa každý deň → povedz to |
| `iný počítač` | `scutil` nesedí s `automation_host` (premenovaný Mac) | povedz používateľovi oba názvy; zmena `automation_host` je jeho rozhodnutie |
| `koniec, návratový kód 1`, `zasekla` | beh zlyhal | príčina na konci `launchd-stderr.log` a v dnešnom `launchd.log`; tri pokusy minuté = spúšťač dnes už nič neskúsi |
| `CHYBA: … GOOGLE_ADS_*` | wrapper nenašiel údaje v `~/.zshrc` | over riadky `export GOOGLE_ADS_*` v `~/.zshrc` |

**Zameškané dni:** kontrola hodnotí včerajšok. Ak automatika vynechala viac dní (dni bez `koniec, návratový kód`
v logu; na inom počítači podľa používateľa), spusti pre každý vynechaný deň najviac 7 dní dozadu
`$PY scripts/daily_check.py --date YYYY-MM-DD --no-notify --no-email --quiet`.

## 4. Výklad

1. **Stav behu** z hlavičky reportu: ÚPLNÝ / ČIASTOČNÝ / NEÚSPEŠNÝ. Pri čiastočnom vymenuj účty, ktoré sa
   skontrolovať nepodarilo: nemajú nálezy, ale to neznamená, že sú v poriadku.
   Na počítači kolegu je častou príčinou, že jeho Google účet k účtu nemá prístup (chyba oprávnenia v reporte):
   povedz to a odporuč `--client` so svojimi klientmi alebo prístup od správcu účtu, nie opravu skriptu.
2. **Nálezy** od KRITICKÝCH po STREDNÉ, po klientoch. Pri každom povedz, čo znamená (typy sú v `CLAUDE.md`, „Denná
   kontrola účtov“, a v hlavičke `scripts/daily_check.py`), či trvá z predchádzajúcich dní (`clients/<klient>/reports/dailycheck/`)
   a čo overiť ďalej (napr. `CONV_DROP` → GA4 riadok v náleze a `scripts/shift_suspects.py --client <klient>`;
   `EXTERNAL` → kto a čo v `change_event`; `OFFLINE_UPLOAD` → kód chyby v náleze, diagnostika akcie v Ads a oprava
   v nástroji, ktorý upload posiela, napr. serverové meranie, CRM; v Ads sa nič nemení; `ACCESS_CHANGE` → over u klienta,
   či o novom používateľovi, pozvánke alebo manažérskom účte vie; neznámy prístup ber ako možné prevzatie účtu
   (história zmien, cieľové URL, fakturácia) a odobratie navrhni, známe domény a manažérov zapíš do
   `allowed_domains` / `allowed_managers` účtu; `URL_DOMAIN` → kto a kedy URL alebo šablónu zmenil, legitímnu doménu
   do `domains` účtu; `AD_DISAPPROVED` / `ASSET_DISAPPROVED` → nález uvádza príčinu a stránku, položky s tou istou
   príčinou sú jeden riadok a jedna oprava; obchádzku zásady nenavrhuj; `CAMPAIGN_BLOCKED` / `AD_GROUP_BLOCKED` →
   čo kampani alebo skupine chýba, pri novej kampani `scripts/build_verify.py`). Pred výkladom nálezu klienta prečítaj jeho `brief.md` (trvalé výnimky)
   a navrch `log.md` (nález môže byť známy a vysvetlený). Zameškané dni spoj: nález, ktorý trvá viac dní, je jeden.
3. **Termíny** zo sekcie reportu: po termíne a dnes; ponúkni, ktorý vybaviť.
4. **Monitor slov:** prehľad `operations/keyword-monitor/latest.md` z tohto mesiaca prečítaj tiež a povedz, kde sa
   trh hýbe (`CLAUDE.md`, „Mesačný monitor kľúčových slov“).
5. **Iný počítač, snímky stavu:** `feed-stav.json`, `konverzie-stav.json` a `pristupy-stav.json` sú na každom
   počítači vlastné. Kde kontrola beží zriedka, `FEED_DROP` nemá 7 dní na medián a `CONV_SETTINGS` aj `ACCESS_CHANGE`
   porovnávajú s dávnou snímkou (ukážu zmeny za celý čas od nej); prvý beh snímku prístupov len založí. Povedz to
   pri prvom behu na novom počítači.

Report pre klienta z toho nerob. Zmeny v účtoch len navrhni a počkaj na schválenie (pravidlá `CLAUDE.md`).

## 5. Záver

- **Automatický počítač s dobehnutým reťazcom:** zmenené `operations/change-archive/`, `operations/ceny/`
  a `operations/keyword-monitor/` commitni a pushni (správa: ručná denná kontrola a prečo automatika neprebehla).
  Príčina, ktorá sa opakuje, je podnet na opravu wrappera; navrhni ju, nerob ju bez súhlasu.
- **Inak** sú výstupy mimo gitu a necommituje sa nič.
- Rozhodnutie o nájdenom probléme klienta (nie samotný nález) zapíš navrch jeho `clients/<klient>/log.md`, termín
  do `operations/terminy.csv` (`scripts/terminy.py add`).
