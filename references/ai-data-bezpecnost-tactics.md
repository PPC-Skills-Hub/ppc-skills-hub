# Destilát taktík — dáta klientov a bezpečnosť pri práci s AI nástrojmi

> Destilát k tomu, **cez akého spracovateľa idú klientské dáta** pri práci s Claude Code, MCP a API skriptmi:
> typy citlivých dát, nastavenie Claude Code cez Google Cloud Agent Platform (Vertex), regióny, náklady,
> ochrana tajomstiev. Načítaj ho, keď ide o prácu s osobnými údajmi (Customer Match, CRM, GA4
> s identifikátormi), keď klient žiada DPA alebo EU spracovanie, alebo pri nastavovaní nového klientského
> priečinka.
>
> **Poznámka o povahe taktík:** to, čo je nižšie, sú **odporúčania a jedna z možností, nie striktné ani jediné
> správne postupy** (viď *Povaha taktík* v `CLAUDE.md`). Nie je to právne posúdenie: body o zmluvách, GDPR
> a podmienkach poskytovateľov pred použitím voči klientovi over v origináli alebo s právnikom.

## Taktiky

### Rozlíš dva typy citlivých dát

- **Osobné údaje:** exporty z CRM a e-shopu, zoznamy zákazníkov pre Customer Match, GA4 user ID a client ID,
  cookie ID, IP adresy, serverové logy, texty od zákazníkov (tikety, chaty, recenzie).
- **Bez osobných údajov, ale pod NDA:** tržby, marže, výkon kampaní, cenníky, obchodné plány.
- Každý typ má inú úroveň rizika a iné nároky na spracovateľa.
- Výkonové dáta bez osobných údajov (kampane, náklady, tržby, feed) sú otázka dôvernosti a zmluvy s klientom, nie
  GDPR. Over, či zmluva s klientom dovoľuje subdodávateľov a AI nástroje.

### Pro/Max nie sú určené na klientské osobné údaje

- Spotrebiteľské podmienky nemajú DPA, vypnutie tréningu je iba prepínač v účte (nie zmluvný záväzok) a región
  sa nedá zvoliť. Minimum je mať tréning v nastaveniach claude.ai vypnutý.
- Team/Enterprise DPA majú, EU región spracovania nie.
- **Tréning je od 9/2025 predvolene zapnutý:** prepínač „Help improve Claude“ treba vypnúť ručne. Pri zapnutom
  tréningu Anthropic dáta uchováva 5 rokov, pri vypnutom 30 dní. Vypnutie neplatí spätne na dáta, ktoré už boli
  poskytnuté; zmazaná konverzácia sa na budúci tréning nepoužije. Stav prepínača sa z nástroja overiť nedá,
  kontroluje ho človek.

### Komerčné podmienky: Team, Enterprise, API

- DPA je súčasťou komerčných podmienok automaticky (odkazom), netreba ho zvlášť podpisovať.
- Na kóde a promptoch z Claude Code sa netrénuje, ak sa zákazník sám neprihlási.
- Uchovávanie štandardne 30 dní. Nulová retencia je len pre Claude Code na Enterprise, zapína ju Anthropic pre celú
  organizáciu.
- **Región:** priame API má `inference_geo` len `global` a `us`, pracovný priestor len `us`. Spracovanie v EÚ ide
  cez Vertex, Bedrock alebo Foundry (viď nižšie).
- Zmeny spotrebiteľských podmienok (tréning, 5 rokov) sa na komerčné služby nevzťahujú.
- Body o podmienkach sú zo stavu k 11/2026 a zo súhrnov dokumentácie, nie z plného znenia zmlúv; pred použitím
  voči klientovi ich over v origináli (Commercial Terms, Data Processing Addendum, dokumentácia Claude Code
  „Data usage“).

### Claude Code cez Agent Platform / Vertex v GCP projekte klienta

- Keď klient vyžaduje DPA a EU spracovanie: model sa zapne v **GCP projekte, ktorý vlastní a platí klient**.
  Správca kampaní potom obsluhuje dáta klienta nástrojom klienta.
- Predpoklady: GCP s billingom, `gcloud`, `gcloud services enable aiplatform.googleapis.com`, model povolený
  v Model Garden.
- Odporúčaná konfigurácia je na úrovni priečinka klienta: `.claude/settings.local.json` s blokom `env`
  (`CLAUDE_CODE_USE_VERTEX=1`, `ANTHROPIC_VERTEX_PROJECT_ID`, `CLOUD_ML_REGION=eu`, voliteľne
  `ANTHROPIC_DEFAULT_SONNET_MODEL`). Po spustení over v banneri „Google Vertex AI“.
- Jednorazová session (premenné pred `claude`) sa hodí na vyskúšanie. Globálne nastavenie cez `/login` platí aj
  pre Code tab v Claude Desktop, kde nie je overené, kde sa ukladá konverzácia.
- **Región:** single region drží dáta v jednej krajine, EU multi-region kdekoľvek v EU (býva rýchlejší).
  Nie každý model podporuje každý región. Zlá kombinácia vráti chybu 429.

### Náklady: budget v GCP je iba upozornenie

- Platí sa za tokeny cez Cloud Billing, filtrovateľné podľa modelu. Budgets & Alerts nie sú strop a náklady sa
  zobrazujú s oneskorením až 24 h.
- Pri intenzívnej práci (Opus, dlhé session) môže platba za tokeny výrazne prevýšiť predplatné.
 

### Ochrana tajomstiev a minimalizácia

- Predvolene Claude súbory v projekte (napr. `.env`) číta. Odporúča sa `permissions.deny`.
- `Bash(cat …)` sa dá obísť a `Read(*.pem)` pravdepodobne chytí iba koreň projektu (istejšie `**/*.pem`).
  Spoľahlivejšie je držať tajomstvá mimo projektu, ako to robí tento repozitár (`~/.zshrc`, na Windows
  používateľské premenné prostredia; kľúče v `~/.claude/credentials/`), alebo použiť sandbox.
- Posielaj modelu iba nevyhnutné dáta, osobné údaje anonymizuj, aj pri EU spracovaní.
- API skripty (`google-ads`, GA4) idú k Googlu priamo. Do modelu sa dostane iba to, čo sa vypíše do kontextu,
  preto agregované výstupy namiesto surových riadkov s identifikátormi.

## Na čo si dať pozor

- **Chat v aplikácii (claude.ai, desktop, mobil) sa na Vertex prepnúť nedá.** Klientské dáta vložené do chatu
  žiadne z týchto záruk nemajú.
- **MCP konektory sú samostatní spracovatelia** (DataForSEO, Exa, Firecrawl, Apify…). Výsledky nástrojov idú do
  kontextu modelu. Prepnutie modelu na Vertex nemení, kam dáta posiela samotný MCP server.
- **Pri prihlásení cez Vertex nie sú dostupné claude.ai konektory** (MCP viazané na účet claude.ai).
  Lokálne MCP servery a API skripty fungujú ďalej.
- **Google Ads API nemá oprávnenie len na čítanie.** Token vždy nesie čítanie aj zápis a dosiahne každý účet,
  ktorý vidí prihlásený používateľ, pri manažérskom účte všetky pod ním. Nástroj „len na čítanie“ je taký len
  preto, že nemá funkcie na zápis; kto získa jeho token, zapisovať môže. Pre čisté reportovanie cez cudzí nástroj
  použi používateľa s rolou „Len na čítanie“ v Google Ads. Nepoužívané prístupy ruš na
  myaccount.google.com/permissions. Zápis stráži `scripts/ads_write.py` (účet mimo sledovaných zastaví).
- **Customer Match a iné zoznamy zákazníkov** nespracúvaj cez model na Pro/Max. Nahraj ich priamo v Google Ads
  alebo skriptom, ktorý ich nevypisuje do kontextu.
- **Evidencia dopytov s kontaktmi (`/lead-review`)** je to isté: do kontextu len súčty alebo riadky bez mena,
  e-mailu a telefónu. Platí aj pre e-maily a súbory čítané cez konektory Gmail a Drive.
- **Voči klientovi je správca kampaní (agentúra aj freelancer) pri osobných údajoch sprostredkovateľ** a poskytovateľ modelu je ďalší
  sprostredkovateľ: treba DPA s ním a súhlas klienta s ďalším sprostredkovateľom (čl. 28 GDPR). Na Pro/Max sa to
  splniť nedá. Rolu pri konkrétnom klientovi a znenie zmluvy posúdi právnik.
- **Zákazy čítania a sandbox v nastaveniach Claude Code** nie sú predvolene zapnuté. Bez nich ochrana stojí na tom,
  že tajomstvá v projekte nie sú.
- **Zásady Googlu pre vývojárov z 31. 8. 2026** (Google Ads Developer Policies, predtým Google Ads API Policy)
  zakazujú „programmatic proxies“, medzi ktoré rátajú aj MCP servery, ak len sprostredkúvajú prístup k API cez
  cudzí prístup. Vlastné automatizované použitie a nástroj, ktorý si používateľ pripojí vlastnými prístupovými
  údajmi, to podľa dostupných výkladov neobmedzuje; znenie zásad over v origináli.

## Kedy použiť

- **Bežná práca (štruktúra, copy, súhrnné metriky kampaní):** stačí bežné nastavenie, s vypnutým tréningom a bez
  osobných údajov v kontexte.
- **Klient výslovne vyžaduje DPA a EU spracovanie, alebo ide o CRM/GA4 dáta s identifikátormi:** samostatný
  priečinok klienta s Vertex konfiguráciou v jeho GCP projekte.
- **Klient chce DPA, ale EU región nie je podmienka:** zvážiť Anthropic API (Console), ktoré má komerčné
  podmienky s DPA a štandardne sa na ňom netrénuje.

## Sporné / názory sa líšia

- **EU rezidencia ako podmienka GDPR.** Často sa prezentuje ako cesta k súladu s GDPR.
  GDPR však prenos mimo EU dovoľuje pri právnom základe (SCC, DPF), takže EU región je skôr
  požiadavka konkrétneho klienta. Platí: ak to klient zmluvne žiada, Vertex v EU; inak stačí spracovateľ s DPA.
