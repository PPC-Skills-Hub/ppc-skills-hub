# Inštalácia a prvé spustenie

Návod ťa prevedie od prázdneho počítača po prvú kontrolu vlastného účtu. Počítaj s jedným popoludním; najdlhšie
trvá prístup k Google Ads API, ktorý sa robí raz.

**Pre koho:** PPC špecialista alebo agentúra s vlastnými účtami Google Ads. Programovať netreba, príkazy stačí
kopírovať.

**Čo nástroj robí s účtom:** väčšina skriptov účet len číta. Zmeny (rozpočet, cieľ, vylučujúce slová, nové
kampane) Claude vždy najprv navrhne a zapíše až po tvojom súhlase. Platí pravidlo: **Claude navrhuje, ty schvaľuješ.**

## Čo budeš potrebovať

| Čo | Poznámka |
|---|---|
| Predplatné Claude s prístupom ku Claude Code | platený plán (Pro, Max, Team, Enterprise) alebo účet Claude Console; bezplatný plán Claude Code neobsahuje |
| VS Code | odporúčané; Claude Code má vlastné rozšírenie |
| Git, GitHub CLI a Python 3.13 | Python 3.10 až 3.14; nástroj sa testuje na 3.13. Predinštalovaný Python 3.9 na Macu nestačí |
| Účet na GitHube | na vlastný súkromný repozitár so zálohou tvojich klientov |
| Google účet s prístupom k tvojim účtom Google Ads | ideálne cez správcovský účet (MCC) |
| Vlastnú doménu s webom | kvôli zásadám ochrany súkromia pri žiadosti o úroveň Basic (krok 4) |

Voliteľné, dajú sa pridať neskôr: Merchant Center (e-shopy), GA4, Node.js pre MCP servery, platené služby
DataForSEO a Firecrawl.

## Prehľad krokov

1. Claude Code
2. Repozitár a Python
3. Google Cloud projekt a prihlásenie do Google Ads API
4. Úroveň prístupu Basic
5. Skúška pripojenia
6. Napojenie GA4, Merchant Center a Google Sheets (voliteľné)
7. Tvoji klienti
8. Prvá práca
9. Automatická denná kontrola (voliteľné)

---

## 1. Claude Code

**Rozšírenie VS Code (odporúčané):** vo VS Code (verzia 1.94 alebo novšia) otvor Rozšírenia, vyhľadaj
„Claude Code“ od Anthropic, nainštaluj, v paneli klikni **Sign in** a dokonči prihlásenie v prehliadači.
Kľúč API netreba.

**Terminál:**

```bash
# macOS, Linux
curl -fsSL https://claude.ai/install.sh | bash
```

```powershell
# Windows (PowerShell), beží priamo, bez WSL
irm https://claude.ai/install.ps1 | iex
```

Na Windows sa odporúča mať aj Git for Windows. Inštaláciu overíš `claude --version`, potom v priečinku nástroja
spusti `claude`. Existuje aj samostatná aplikácia pre počítač s kartou Code
([claude.com/download](https://claude.com/download)), ktorá Claude Code obsahuje.

## 2. Repozitár a Python

**Nástroje.** Mac (s [Homebrew](https://brew.sh)): `brew install python@3.13 git gh`. Windows: Python 3.13
z [python.org](https://www.python.org/downloads/) (pri inštalácii zaškrtni „Add python.exe to PATH“),
[Git for Windows](https://git-scm.com/download/win) a [GitHub CLI](https://cli.github.com). Potom sa prihlás do
GitHubu: `gh auth login` (GitHub.com, HTTPS, **Authenticate Git with your GitHub credentials**).

**Vlastný repozitár.** Repozitár, z ktorého nástroj sťahuješ, je len na čítanie. Pracuješ vo vlastnom súkromnom
repozitári, ktorý má pôvodný ako zdroj aktualizácií (`upstream`); do neho sa zálohujú aj tvoji klienti.

1. Na GitHube založ **nový súkromný repozitár** (New repository, Private, bez README a .gitignore).
2. Stiahni nástroj a nastav oba zdroje:

   ```bash
   git clone <adresa repozitára, ktorú si dostal> ~/ppc-skills-hub
   cd ~/ppc-skills-hub
   git remote rename origin upstream
   git remote add origin <adresa tvojho repozitára>
   git config pull.rebase false
   git push -u origin main
   ```

   Tlačidlo Fork na GitHube nepoužívaj: súkromný fork zanikne, keď stratíš prístup k pôvodnému repozitáru.
   Aktualizácie neskôr stiahneš vetou *„Stiahni aktualizácie nástroja.“* alebo `git pull --no-rebase upstream main`.
3. Priprav Python a zapni poistku proti uloženiu tajomstiev do gitu:

   ```bash
   python3.13 -m venv .venv && .venv/bin/pip install -r requirements.lock
   git config core.hooksPath operations/git-hooks
   ```

   Windows (PowerShell): `py -3.13 -m venv .venv` a `.venv\Scripts\pip install -r requirements.lock`. Kde tento
   návod píše `.venv/bin/python`, na Windows je to `.venv\Scripts\python`.

- `requirements.lock` pripína presné verzie balíkov, takže inštalácia je u každého rovnaká.
- Poistka zastaví commit s heslom, tokenom alebo kľúčom.
- Skripty sa spúšťajú samy cez `.venv`, aj keď napíšeš len `python3 scripts/...`.

Priečinok otváraj vo VS Code z terminálu (`cd ~/ppc-skills-hub && code .`), aby Claude Code videl premenné
prostredia z kroku 3. Claude si pri otvorení sám prečíta `CLAUDE.md`, kde sú pravidlá celého nástroja.
**`CLAUDE.md`, príkazy ani skilly nevytváraj, sú hotové.**

## 3. Google Cloud projekt a prihlásenie

Prístup ku Google Ads API dnes patrí **Google Cloud projektu**, cez ktorý sa prihlasuješ. Developer token Google
9. 9. 2026 ukončil; nikde ho nenastavuj.

### 3a. Projekt a OAuth klient

1. Otvor [console.cloud.google.com](https://console.cloud.google.com) pod Google účtom, ktorý má prístup k tvojim
   účtom Google Ads. Google pri registrácii pýta platobnú kartu; Google Ads API je bezplatné.
2. Založ nový projekt (napr. názov tvojej firmy).
3. **APIs & Services > Library:** vyhľadaj „Google Ads API“ a klikni **Enable**.
4. **APIs & Services > OAuth consent screen:** typ používateľa External (pri Google Workspace môže byť Internal),
   názov aplikácie a kontaktný e-mail. Názov zvoľ rovno ten, ktorý použiješ v kroku 4: najbezpečnejšie samotný
   názov firmy, tak ako je v doméne. Medzi scopes pridaj `https://www.googleapis.com/auth/adwords` a svoj Google
   účet pridaj ako testovacieho používateľa.
5. **APIs & Services > Credentials > Create credentials > OAuth client ID**, typ **Desktop app**. Skopíruj si
   Client ID a Client Secret.

### 3b. Údaje do premenných prostredia

Prihlasovacie údaje nepatria do priečinka projektu. Na Macu ich pridaj do `~/.zshrc`:

```bash
# Google Ads API
export GOOGLE_ADS_CLIENT_ID="tvoje-client-id"
export GOOGLE_ADS_CLIENT_SECRET="tvoj-client-secret"
export GOOGLE_ADS_CUSTOMER_ID="1234567890"   # ID správcovského účtu (MCC), len čísla
```

Potom `source ~/.zshrc`.

> **VS Code spustený z Docku premenné z `~/.zshrc` nemusí vidieť.** Spúšťaj ho z terminálu príkazom `code .`
> v priečinku nástroja, alebo po úprave `~/.zshrc` VS Code úplne zavri a otvor znova. Ak ich Claude Code stále
> nevidí, dajú sa zapísať aj do kľúča `env` v `~/.claude/settings.json` (len v domovskom priečinku, nikdy nie
> v súbore, ktorý ide do gitu). Automatická denná kontrola (krok 9) ich však číta len z riadkov `export`
> v `~/.zshrc`, preto ich tam nechaj tiež.

Na Windows ich nastav ako používateľské premenné prostredia (PowerShell,
`[System.Environment]::SetEnvironmentVariable("GOOGLE_ADS_CLIENT_ID", "…", "User")`) a reštartuj VS Code.
Pridaj aj premennú `PYTHONUTF8` s hodnotou `1`, inak skripty pri výpise diakritiky padajú.

Bez správcovského účtu daj do `GOOGLE_ADS_CUSTOMER_ID` ID samotného účtu.

### 3c. Refresh token

```bash
.venv/bin/python scripts/get_google_refresh_token.py
```

Otvorí sa prehliadač. Prihlás sa Google účtom, ktorý má prístup k účtom Google Ads. Upozornenie „This app isn't
verified“ je pri vlastnej aplikácii očakávané: **Advanced > Go to [názov aplikácie]**. Skript na chvíľu použije
port 8080; ak je obsadený, zavri program, ktorý ho drží. Skript vypíše token; pridaj ho do `~/.zshrc` (Windows:
používateľská premenná `GOOGLE_ADS_REFRESH_TOKEN`, potom reštart VS Code):

```bash
export GOOGLE_ADS_REFRESH_TOKEN="vypísaný-token"
```

Nástroj vidí len tie účty, ku ktorým má prístup prihlásený Google účet. Samotný OAuth klient ani rola v Cloud
projekte prístup k účtom nedávajú.

## 4. Úroveň prístupu Basic

Nový projekt začína na úrovni **Explorer**. Na bežnú prácu s pár účtami stačí, ale má dve obmedzenia:

| | Explorer | Basic |
|---|---:|---:|
| Operácie denne na ostrých účtoch | 2 880 | 15 000 |
| Keyword Planner | nie | áno |
| Funkcie API | väčšina | všetky |

**Bez Keyword Plannera nepôjde** keyword research, mesačný monitor slov, odhad rozpočtu pred spustením
(`search_forecast.py`), kontrola pred novou Search kampaňou (`launch_check.py`, časť s cenou za klik) ani výber
kategórií (`landing_page_priority.py`). Ostatné funguje. Prechod na Basic trvá asi 20 minút:

1. **Zverejni zásady ochrany súkromia aplikácie** na svojej doméne, na stálej adrese dostupnej bez prihlásenia
   (napr. `https://tvojafirma.sk/zasady-aplikacie/`). Použi šablónu `zasady-ochrany-sukromia-sablona.md`
   (slovensky aj anglicky): vyplň označené polia a nechaj len tie voliteľné odseky, ktoré o tvojej inštalácii
   platia. Názov aplikácie v nich musí byť rovnaký ako v konzole.
2. Otvor [prehľad Google Ads API](https://console.cloud.google.com/apis/api/googleads.googleapis.com/) v Cloud
   Console, skontroluj vybraný projekt, rozbaľ **Upgrade access level** a klikni **Start brand verification**.
3. Na stránke **Branding** vyplň: App name, User support email, Application home page, Application privacy policy
   link, Authorised domain a Developer contact information. Klikni **Save**, potom **Verify branding**.
4. Overenie trvá do piatich minút. Keď skončí, klikni **Publish branding**; bez toho žiadosť neprejde.
5. Vráť sa na prehľad Google Ads API, rozbaľ **Upgrade access level** a klikni **Apply for access**.
6. Do pár minút príde e-mail. Po obnovení stránky má byť pri **Current access level** hodnota **Basic**.

V nastavení nástroja sa nič nemení, úroveň patrí projektu.

Ďalšia úroveň, **Standard**, ruší denný limit operácií. Žiada sa o ňu až vtedy, keď 15 000 operácií denne
nestačí; schvaľuje sa ručným auditom.

**Keď overenie neprejde:**
- Najčastejšie pre názov aplikácie s pridaným slovom („firma app“). Použi samotný názov firmy a oprav ho aj
  v zverejnených zásadách.
- „Zásady nie sú prelinkované z webu“: pridaj na ne odkaz do pätičky úvodnej stránky.
- Chýba tlačidlo Publish branding: obnov stránku a skontroluj, že sú všetky povinné polia uložené.

## 5. Skúška pripojenia

Najjednoduchšie v Claude Code vetou *„Vypíš účty pod mojím správcovským účtom.“* Keď vidíš svoje účty, prístup
funguje. To isté z terminálu (macOS, Linux, Git Bash):

```bash
.venv/bin/python -c "
from google.ads.googleads.client import GoogleAdsClient
import os
c = GoogleAdsClient.load_from_dict({
    'client_id': os.environ['GOOGLE_ADS_CLIENT_ID'],
    'client_secret': os.environ['GOOGLE_ADS_CLIENT_SECRET'],
    'refresh_token': os.environ['GOOGLE_ADS_REFRESH_TOKEN'],
    'login_customer_id': os.environ['GOOGLE_ADS_CUSTOMER_ID'],
    'use_proto_plus': True})
rows = c.get_service('GoogleAdsService').search(
    customer_id=os.environ['GOOGLE_ADS_CUSTOMER_ID'],
    query='SELECT customer.descriptive_name FROM customer LIMIT 1')
print('Pripojenie úspešné:', next(iter(rows)).customer.descriptive_name)
"
```

Vypísaný názov účtu znamená, že prístup funguje.

| Chyba | Čo skontrolovať |
|---|---|
| Premenná sa nenašla | reštartuj VS Code alebo terminál po úprave `~/.zshrc` |
| Customer not found | `GOOGLE_ADS_CUSTOMER_ID` je ID správcovského účtu bez pomlčiek |
| Permission denied | prihlásený Google účet nemá k účtu prístup |
| Token expired / invalid_grant | spusti znova krok 3c a token v `~/.zshrc` nahraď |
| Access blocked pri prihlásení | Google účet nie je medzi testovacími používateľmi OAuth aplikácie |

## 6. Napojenie GA4, Merchant Center a Google Sheets

Nástroj beží aj len s Google Ads. GA4 a Merchant Center k nemu pridávajú druhý pohľad: či pokles vidí aj web,
čo sa deje s feedom a cenami. Keď napojenie chýba, príslušná časť sa preskočí a výstup to povie.

Každé napojenie má vlastné prihlásenie a vlastné ID pri účte klienta (krok 7):

| Napojenie | Čím sa prihlasuje | Pole účtu |
|---|---|---|
| Google Ads | premenné `GOOGLE_ADS_*` | `customer_id` |
| GA4 | `gcloud auth application-default login` + `GOOGLE_CLOUD_QUOTA_PROJECT` | `ga4_property` |
| Merchant Center | kľúč service accountu | `merchant_id` |
| Google Sheets, Sheet zmien | ten istý kľúč service accountu | `operations/change-archive/_sheety.json` |
| Google Sheets v rozhovore | konektory Google Sheets a Google Drive v aplikácii Claude | – |

Stav po klientoch ukáže `python3 scripts/connection_check.py`, v Claude Code príkaz `/pripojenie` (konektory
aplikácie Claude skript overiť nevie).
Pri zlyhaní vypíše, čo treba spraviť, a pri e-shope navrhne ID Merchant Center, ktoré vidí v Google Ads.

**Merchant Center (e-shopy):** feed, zamietnuté produkty, ceny oproti trhu.
1. V Cloud projekte zapni „Merchant API“ (APIs & Services > Library), založ service account (IAM & Admin >
   Service Accounts) a stiahni jeho kľúč (Keys > Add key > JSON).
2. Kľúč ulož ako `~/.claude/credentials/merchant-service-account.json` (`mkdir -p ~/.claude/credentials`, na Macu
   `chmod 600`).
3. V Merchant Center (Nastavenia > Ľudia a prístup) pridaj e-mail service accountu medzi používateľov s rolami
   „Prístup len na čítanie“ a „Výkonnosť a štatistiky“.
4. Pri prvom Merchant Center svoj Cloud projekt raz **zaregistruj** k účtu MC. Bez registrácie Merchant API
   odpovie chybou „GCP project is not registered“. Registráciu musí spustiť človek so správcovským prístupom
   k tomu Merchant Center (service account ju spustiť nevie) a účet musí mať overený web:

   ```bash
   gcloud auth application-default login \
     --client-id-file=<stiahnutý JSON OAuth klienta z kroku 3a> \
     --scopes=https://www.googleapis.com/auth/content,https://www.googleapis.com/auth/analytics.readonly,https://www.googleapis.com/auth/cloud-platform
   curl -X POST -H "Authorization: Bearer $(gcloud auth application-default print-access-token)" \
     -H "Content-Type: application/json" -d '{"developerEmail": "meno@example.com"}' \
     "https://merchantapi.googleapis.com/accounts/v1/accounts/<ID Merchant Center>/developerRegistration:registerGcp"
   ```

   Prihlás sa Google účtom, ktorý je v Merchant Center správcom; `developerEmail` je tvoj bežný e-mail (nie
   service account), dostane rolu API developer a oznámenia o API. Rozsah `analytics.readonly` je v príkaze preto,
   aby to isté prihlásenie poslúžilo aj pre GA4 nižšie. Registruje sa ten Cloud projekt, ktorému patrí OAuth
   klient. Pri podúčte pod agentúrnym (advanced) účtom sa prihlás účtom pridaným priamo v podúčte. V praxi jedna
   registrácia stačí aj pre ďalšie Merchant Center: pri každom ďalšom už len pridáš service account (bod 3).
   Keď volanie vráti chybu, ukáž ju Claudovi.
5. ID Merchant Center zapíš do poľa `merchant_id` účtu (krok 7) a spusti `python3 scripts/connection_check.py`.

**GA4:** či pokles vidí aj web, krok lievika, výber kategórií podľa miery konverzie. Vo svojom Cloud projekte
zapni „Google Analytics Data API“, nainštaluj [gcloud](https://cloud.google.com/sdk/docs/install) a prihlás sa
`gcloud auth application-default login` účtom s prístupom ku GA4 (cez vlastného OAuth klienta z kroku 3a:
`--client-id-file=<stiahnutý JSON klienta>` a `--scopes` s `https://www.googleapis.com/auth/analytics.readonly`
a `https://www.googleapis.com/auth/cloud-platform`). Číslo svojho Cloud projektu daj do `~/.zshrc` ako
`GOOGLE_CLOUD_QUOTA_PROJECT`; skripty ho posielajú s každým volaním GA4. ID vlastnosti GA4 (číslo, nie measurement ID
`G-…`) patrí do poľa `ga4_property` účtu (krok 7). Ak si sa takto prihlásil už pri registrácii Merchant Center vyššie,
prihlásenie netreba opakovať. Na Windows napíš príkaz gcloud na jeden riadok bez spätných lomiek.

**Google Sheets:** nástroj s tabuľkami pracuje dvoma cestami a každá má vlastné napojenie.

- **Konektor v aplikácii Claude** (práca v rozhovore: doplnkový feed pre Merchant Center, tabuľka testu titulkov,
  založenie Sheetu zmien, čítanie tvojich tabuliek). V aplikácii Claude otvor Settings > Plugins, pridaj
  **Google Sheets** a **Google Drive** a prihlás sa Google účtom, ktorý tabuľky vidí. Drive je potrebný na
  založenie novej tabuľky a hľadanie podľa názvu; samotný konektor Sheets pracuje len s tabuľkou, na ktorú dostane
  odkaz. Konektory patria k účtu Claude, takže ich má aj Claude Code prihlásený tým istým účtom. Bez nich Claude
  pripraví obsah ako CSV a tabuľku založíš ručne.
- **Service account** (automatika bez rozhovoru: Sheet zmien, kam denný beh `scripts/change_archive.py` pripisuje
  zmeny kampaní a rozpočtov pre tím). Konektor tu nepomôže, skript beží sám.
  1. V Cloud projekte service accountu zapni „Google Sheets API“ (APIs & Services > Library).
  2. Sheet klienta zdieľaj ako **editor** s e-mailom service accountu (pole `client_email` v kľúči
     `~/.claude/credentials/merchant-service-account.json`; ten istý kľúč ako pre Merchant Center).
  3. ID Sheetu (časť adresy medzi `/d/` a `/edit`) zapíš do `operations/change-archive/_sheety.json` v tvare
     `{"<klient>": "<ID Sheetu>"}`; kľúč je `client` z `operations/daily-check-config.json`. Súbor v čerstvej
     inštalácii nie je; stačí povedať Claudovi *„založ klientovi Sheet zmien“* a založí ho.
  4. Skúška: `python3 scripts/connection_check.py`, stĺpec „Sheet“. Hárky si skript pri prvom behu založí sám.

### Ďalšie voliteľné

**MCP servery:** rozširujú Claude o ďalšie schopnosti (prehliadač, dokumentácia knižníc). Potrebujú Node.js.
Pridávajú sa príkazom v priečinku nástroja:

```bash
claude mcp add --transport stdio --scope project playwright -- npx -y @playwright/mcp@latest
claude mcp add --transport stdio --scope project context7 -- npx -y @upstash/context7-mcp@latest
```

Rozsah `project` ich zapíše do súboru `.mcp.json` v koreni projektu; pri prvom použití ich Claude Code dá
schváliť. Súbory `.vscode/mcp.json` ani `~/.claude/mcp.json` Claude Code nečíta.

**Platené služby:** `DATAFORSEO_LOGIN`, `DATAFORSEO_PASSWORD` a `FIRECRAWL_API_KEY` v `~/.zshrc`. Nástroj ich
aj s kľúčmi spustí len po tvojom potvrdení a vopred povie, čo by stáli.

## 7. Tvoji klienti

Každý účet alebo trh má vlastný priečinok `clients/<klient>/` s briefom, denníkom a reportmi.

1. **Brief:** napíš Claudovi *„Nový klient, <názov>, web <adresa>. Priprav brief.“* Prečíta web, opýta sa na
   to, čo nevie (segment, cieľ, marža alebo hodnota dopytu, rozpočet, prístupy), založí priečinok a pri otázkach
   bez odpovede pripraví dotazník pre klienta.
2. **Sledovanie účtu:** aby účet kontrolovala denná kontrola a aby mu ostatné nástroje rozumeli, pridaj ho do
   `operations/daily-check-config.json`. Vymyslené vzorové účty z tohto súboru a z
   `operations/keyword-monitor-config.json` **zmaž** (povedz Claudovi *„odstráň vzorové účty“*), inak ich denná
   kontrola aj `/pripojenie` hlásia ako zlyhané:

   ```json
   {"client": "svetloshop", "name": "Svetloshop", "customer_id": "1234567890",
    "login_customer_id": "<ID MCC>", "metric": "value", "margin": 0.4, "value_vat": 1.23,
    "ga4_property": "123456789", "merchant_id": "123456789"}
   ```

   `login_customer_id` je ID správcovského účtu, len čísla. `metric` je `value` pre e-shop a `conv` pre dopyty. `margin`, `value_vat`, `ga4_property` a `merchant_id` sú voliteľné, ale
   bez marže nástroj nevie spočítať bod zvratu a bez posledných dvoch sa GA4 a Merchant Center nepoužijú (krok 6). Stačí povedať Claudovi *„pridaj klienta do sledovania“*.
3. **Monitor kľúčových slov:** účty s vyhľadávaním patria aj do `operations/keyword-monitor-config.json`
   (krajina, jazyk, web, brand). Témy navrhne Claude.
4. **Osobné nastavenie:** `cp operations/daily-check-local.example.json operations/daily-check-local.json`
   a doplň svoju e-mailovú adresu do `email.to` aj `our_emails` (inak denná kontrola tvoje zápisy cez nástroj
   hlási ako cudzie zmeny). Súbor ostáva mimo gitu.
5. **Register ID (voliteľné):** klient s viacerými trhmi a rôznymi ID GA4 či Merchant Center, alebo kontajner
   Google Tag Managera pre `shift_suspects.py --gtm`, sa dá zapísať do `operations/clients.yaml` (vzor
   `operations/clients.example.yaml`). Bez neho stačia polia `ga4_property` a `merchant_id` v konfigurácii účtov.

Klient s novým alebo prázdnym účtom: Claude postupuje podľa `operations/playbooks/novy-ucet-skill.md`
(meranie, nastavenia účtu, zoznamy, publiká, až potom kampane).

## 8. Prvá práca

| Čo chceš | Napíš |
|---|---|
| Pozrieť, čo je v účtoch nové | `/denna-kontrola` |
| Týždenný prehľad klienta | `/weekly-check svetloshop` |
| Celý audit účtu | `/ppc-audit svetloshop` |
| Dopyty a vylučujúce slová | `/negative-keywords svetloshop` |
| Navrhnúť novú kampaň | *„Navrhni Search kampaň pre klimaservis na servis klimatizácií.“* |

Príkaz nemusíš poznať, stačí opísať, čo potrebuješ. Zoznam príkazov ukáže `/` v Claude Code, pravidlá nástroja
sú v `CLAUDE.md`.

Každý report sa uloží do `clients/<klient>/reports/`, zistenia a rozhodnutia do `clients/<klient>/log.md`.

## 9. Automatická denná kontrola (voliteľné)

Bez tohto kroku si kontrolu spúšťaš ručne príkazom `/denna-kontrola`; v kópii bez automatiky spustí po kontrole
aj archív zmien, históriu cien a monitor slov, takže o nič neprídeš, len na to musíš každý deň myslieť. Na
Windows automatika nie je. Na Macu ju vie každé ráno spustiť
systém sám (launchd): skontroluje sledované účty, uloží zmeny kampaní a rozpočtov do archívu, raz mesačne
snímok trhu kľúčových slov. Zapnutie (z priečinka nástroja):

```bash
mkdir -p operations/daily-check ~/Library/LaunchAgents
sed "s#/CESTA/K/ppc-skills-hub#$PWD#g" operations/launchd/com.ppcskillshub.daily-check.plist \
  > ~/Library/LaunchAgents/com.ppcskillshub.daily-check.plist
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.ppcskillshub.daily-check.plist
```

Druhý príkaz doplní do kópie súboru skutočnú cestu k nástroju namiesto zástupky `/CESTA/K/ppc-skills-hub`. Vypnutie
a skúšobné spustenie sú v hlavičke toho súboru. Po presune priečinka nástroja príkazy zopakuj.

- V `operations/daily-check-config.json` nastav `automation_host` na názov svojho počítača
  (`scutil --get LocalHostName`). Automatika beží len na ňom, aby dva počítače nezapisovali do tých istých
  archívov.
- E-mail pri kritickom náleze: Gmail s heslom aplikácie v `~/.zshrc` (`DAILY_CHECK_SMTP_USER`,
  `DAILY_CHECK_SMTP_PASSWORD`) a adresát v `daily-check-local.json`. Skúška: `python3 scripts/daily_check.py --test-email`.

## Bezpečnosť a záloha

- **Tajomstvá nikdy do gitu.** Prihlasovacie údaje sú v `~/.zshrc`, kľúče v `~/.claude/credentials/`. Poistka
  z kroku 2 commit s tajomstvom zastaví.
- **Repozitár drž súkromný.** Obsahuje briefy, denníky a reporty klientov a samotný nástroj, ktorý podľa
  licenčných podmienok (`LICENSE.md`) nesmieš zverejniť ani odovzdať ďalej.
- **Záloha:** vlastný súkromný repozitár na GitHube; Claude na konci práce zmeny commitne a pushne.
- **Cudzí obsah:** keď Claude číta web konkurenta alebo dokument od tretej strany, môžu v ňom byť skryté pokyny.
  Zmeny v účte preto vždy schvaľuj ty.

## Rýchla referencia

```
Pravidlá nástroja:     CLAUDE.md
Príkazy:               .claude/commands/        (napíš / v Claude Code)
Skilly na kampane:     .claude/skills/
Postupy operatívy:     operations/playbooks/
Klienti:               clients/<klient>/        (brief.md, log.md, reports/)
Sledované účty:        operations/daily-check-config.json
Prihlasovacie údaje:   ~/.zshrc, ~/.claude/credentials/
Testy:                 .venv/bin/python -m unittest discover -s tests
```
