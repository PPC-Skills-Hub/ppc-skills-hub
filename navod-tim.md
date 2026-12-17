# Pripojenie v tíme

Návod pre člena tímu, ktorému nástroj spravuje **správca tímu**: ten drží hlavný repozitár PPC Skills Hub, Google
Cloud projekt s prístupom ku Google Ads API a z neho rozdáva prihlásenia. Ty pracuješ na **svojich klientoch** vo
**vlastnej kópii** nástroja. Aktualizácie nástroja si sťahuješ od správcu, svojich klientov zálohuješ k sebe.

Kto nástroj zriaďuje sám, bez správcu, postupuje podľa `navod-instalacia.md` (vlastný Cloud projekt). Kto už vlastný
prístup ku Google Ads API má a nástroj berie od správcu, začne časťou „Keď už máš vlastný prístup ku Google Ads API“.

Počítaj s asi 45 minútami. Príkazy sú pre Mac; kde sa Windows líši, je to uvedené.

## Čo dostaneš od správcu

Súbory posiela cez správcu hesiel, nie e-mailom ani chatom.

| Čo | Na čo |
|---|---|
| Prístup na čítanie k hlavnému repozitáru na GitHube a jeho adresa | odtiaľ sťahuješ nástroj a jeho aktualizácie |
| JSON súbor tvojho OAuth klienta | prihlásenie do Google Ads a GA4; je v ňom Client ID aj Client Secret |
| Číslo Cloud projektu | premenná `GOOGLE_CLOUD_QUOTA_PROJECT` pre GA4 |
| Rola **Service Usage Consumer** v Cloud projekte | bez nej Google odmietne volania GA4 |
| Tvoj kľúč service accountu pre Merchant Center (JSON) | čítanie feedu, zamietnutí a cien |

Vlastný Cloud projekt kvôli nástroju nezakladaj a developer token nikde nenastavuj. Prístup ku Google Ads API patrí Cloud projektu,
cez ktorý sa prihlasuješ. Keď má projekt správcu úroveň Basic, máš ju aj ty, vrátane Keyword Plannera. Denný limit volaní
projektu je spoločný pre celý tím. Developer token Google 9. 9. 2026 ukončil.

## Keď už máš vlastný prístup ku Google Ads API

Ak si si prístup zriadil sám (vlastný Cloud projekt s OAuth klientom), JSON OAuth klienta od správcu nepotrebuješ.
Samotné stiahnutie nástroja však nestačí: kroky 1 až 3, 5, 7 a 8 platia bez zmeny a v krokoch 4 a 6 použiješ svoje
údaje namiesto údajov od správcu. Od správcu potrebuješ už len prístup k repozitáru.

Tvoj prístup musí spĺňať toto:

| Podmienka | Detail |
|---|---|
| OAuth klient typu **Desktop app** a refresh token | Nástroj číta `GOOGLE_ADS_CLIENT_ID`, `GOOGLE_ADS_CLIENT_SECRET`, `GOOGLE_ADS_REFRESH_TOKEN` a `GOOGLE_ADS_CUSTOMER_ID`. Prístup v inej podobe (MCP server, súbor `google-ads.yaml`) prepíš do týchto premenných. Refresh token vygeneruje krok 4.3 aj s tvojím klientom. Prihlásenie service accountom nástroj nepodporuje. |
| Cloud projekt s prístupom ku Google Ads API | V projekte je zapnuté Google Ads API. Úroveň prístupu patrí projektu: na úrovni Explorer nejde Keyword Planner a denný limit je 2 880 operácií, Basic má 15 000 (`navod-instalacia.md`, krok 4). |
| Google účet s prístupom k tvojmu MCC | Rovnako ako pri prihlásení cez správcu. |

Čo sa oproti postupu nižšie mení:

- **Krok 4:** do `~/.zshrc` daj Client ID a Client Secret svojho klienta a do `GOOGLE_CLOUD_QUOTA_PROJECT` číslo
  **svojho** Cloud projektu. Platný refresh token toho istého klienta môžeš použiť, nový netreba.
- **GA4 (krok 6):** vo svojom projekte zapni Google Analytics Data API a gcloud prihlás s JSON súborom svojho klienta.
  Rolu Service Usage Consumer v projekte správcu nepotrebuješ.
- **Merchant Center (krok 6):** buď vlastný service account vo svojom projekte a jeho jednorazová registrácia
  k Merchant API (`navod-instalacia.md`, krok 6), alebo kľúč od správcu, ktorého projekt už zaregistrovaný je.
- **Limit volaní** je tvojho projektu, so zvyškom tímu ho nezdieľaš.

Skúška je rovnaká: krok 5 a potom `/pripojenie` (krok 7).

## Čo potrebuješ sám

- **Predplatné Claude** s prístupom ku Claude Code (Pro, Max, Team alebo Enterprise).
- **VS Code** 1.94 alebo novší.
- **Účet na GitHube.**
- **Google účet s prístupom k tvojim klientom:** tvoje MCC v Google Ads, vlastnosti GA4 klientov (rola aspoň
  Čitateľ). Nástroj vidí len to, k čomu má prístup tvoj Google účet; prístup správcu sa nepoužíva. Na zmeny cez
  nástroj potrebuješ v Google Ads rolu aspoň Štandardný, s rolou Len na čítanie pôjdu len analýzy.

## 1. Claude Code

Vo VS Code otvor Rozšírenia, vyhľadaj „Claude Code“ od Anthropic, nainštaluj ho, v paneli klikni **Sign in**
a dokonči prihlásenie v prehliadači. Na Macu vo VS Code ešte otvor paletu príkazov (Cmd+Shift+P) a spusti
**Shell Command: Install 'code' command in PATH**; príkaz `code` treba v kroku 5.

## 2. Python, Git, GitHub CLI

Predinštalovaný `python3` na Macu býva 3.9, s ktorým inštalácia balíkov zlyhá. Nástroj potrebuje Python 3.10 až 3.14
a testuje sa na 3.13. Na Macu cez [Homebrew](https://brew.sh):

```bash
brew install python@3.13 git gh
gh auth login
git config --global user.name "Meno Priezvisko"
git config --global user.email "tvoj@email"
```

Pri `gh auth login` zvoľ GitHub.com, HTTPS a **Authenticate Git with your GitHub credentials**. Bez toho GitHub
odmietne stiahnutie súkromného repozitára aj odoslanie zmien.

Windows: Python 3.13 z python.org (zaškrtni **Add python.exe to PATH**), Git for Windows a `winget install GitHub.cli`,
potom tie isté `gh auth login` a `git config`. Claude Code na Windows beží v Git Bash.

## 3. Vlastná kópia nástroja

Hlavný repozitár správcu nemeníš. Pracuješ vo vlastnom súkromnom repozitári, ktorý má hlavný repozitár ako zdroj
aktualizácií (`upstream`). Tvoji klienti sa tak zálohujú k tebe a správca ich nevidí.

0. Prijmi pozvánku k hlavnému repozitáru (príde e-mailom z GitHubu); adresu repozitára ti pošle správca.
1. Na GitHube založ **nový súkromný repozitár** (New repository, Private, bez README a .gitignore), napríklad
   `ppc-skills-hub`.
2. Stiahni nástroj a nastav oba zdroje:

   ```bash
   git clone <adresa hlavného repozitára> ~/ppc-skills-hub
   cd ~/ppc-skills-hub
   git remote rename origin upstream
   git remote add origin <adresa tvojho repozitára>
   git config pull.rebase false
   git push -u origin main
   ```

   Riadok `git config pull.rebase false` nevynechaj: bez neho neskoršie sťahovanie aktualizácií skončí chybou
   „Need to specify how to reconcile divergent branches“.

   **Nepoužívaj tlačidlo Fork na GitHube.** Súkromný fork zanikne, keď stratíš prístup k hlavnému repozitáru,
   a s ním by zmizli aj tvoji klienti.
3. Priprav Python a zapni poistku proti uloženiu tajomstiev do gitu:

   ```bash
   python3.13 -m venv .venv && .venv/bin/pip install -r requirements.lock
   git config core.hooksPath operations/git-hooks
   ```

   Windows (PowerShell): `py -3.13 -m venv .venv` a `.venv\Scripts\pip install -r requirements.lock`.

## 4. Prihlásenie do Google Ads

1. JSON od správcu ulož ako `~/.claude/credentials/google-oauth-client.json` (na Macu `chmod 600`). Priečinok
   si najprv založ: `mkdir -p ~/.claude/credentials` (Windows PowerShell:
   `mkdir $HOME\.claude\credentials`).
2. Do `~/.zshrc` doplň hodnoty `client_id` a `client_secret` z toho súboru, ID svojho MCC a číslo Cloud projektu:

   ```bash
   export GOOGLE_ADS_CLIENT_ID="client_id-zo-súboru"
   export GOOGLE_ADS_CLIENT_SECRET="client_secret-zo-súboru"
   export GOOGLE_ADS_CUSTOMER_ID="ID tvojho MCC, len čísla"
   export GOOGLE_CLOUD_QUOTA_PROJECT="číslo Cloud projektu od správcu"
   ```

   Potom `source ~/.zshrc`. Bez MCC daj do `GOOGLE_ADS_CUSTOMER_ID` ID samotného účtu.
   Windows: nastav ich ako používateľské premenné prostredia a pridaj aj `PYTHONUTF8` s hodnotou `1` (inak skripty
   s diakritikou padajú), napr. `[Environment]::SetEnvironmentVariable("PYTHONUTF8", "1", "User")`.
3. Vygeneruj refresh token:

   ```bash
   .venv/bin/python scripts/get_google_refresh_token.py
   ```

   (Windows: `.venv\Scripts\python scripts\get_google_refresh_token.py`.) Prihlás sa Google účtom s prístupom
   k tvojmu MCC. Upozornenie „Google hasn't verified this app“ je očakávané: **Advanced > Go to …** Vypísaný token
   pridaj do `~/.zshrc` ako `export GOOGLE_ADS_REFRESH_TOKEN="…"` a znova `source ~/.zshrc`. Windows: skript
   vypíše pokyn pre `~/.zshrc`, ty token ulož ako používateľskú premennú `GOOGLE_ADS_REFRESH_TOKEN` a VS Code
   reštartuj.

## 5. Otvorenie a skúška

Otvor priečinok vo VS Code z terminálu, aby Claude Code videl premenné z `~/.zshrc` (VS Code spustený z Docku ich
vidieť nemusí; na Windows stačí VS Code po nastavení premenných reštartovať):

```bash
cd ~/ppc-skills-hub && code .
```

V Claude Code napíš *„Vypíš účty pod mojím správcovským účtom.“* Keď vidíš svojich klientov, Google Ads funguje.

## 6. GA4, Merchant Center a Google Sheets

Nie sú podmienkou: keď napojenie chýba, príslušná časť analýzy sa preskočí a výstup to povie.

**GA4.** Nainštaluj gcloud (Mac: `brew install --cask google-cloud-sdk`, Windows: inštalátor Google Cloud SDK)
a prihlás sa **s JSON súborom od správcu**. Predvolený klient gcloud má GA4 zablokovaný („Access blocked“), preto
`--client-id-file` nevynechaj:

```bash
gcloud auth application-default login \
  --client-id-file=$HOME/.claude/credentials/google-oauth-client.json \
  --scopes=https://www.googleapis.com/auth/analytics.readonly,https://www.googleapis.com/auth/cloud-platform
```

Windows (PowerShell): príkaz napíš na jeden riadok bez spätných lomiek a namiesto `$HOME/.claude/…` daj
`$HOME\.claude\credentials\google-oauth-client.json`.

Upozornenie gcloud, že projekt nemôže nastaviť ako quota project, nevadí: skripty ho posielajú samy podľa
`GOOGLE_CLOUD_QUOTA_PROJECT`. Chyba s „serviceusage“ alebo „permission to use project“ znamená, že ti správca ešte
nepridal rolu Service Usage Consumer.

**Merchant Center.** Kľúč od správcu ulož ako `~/.claude/credentials/merchant-service-account.json` (na Macu
`chmod 600`; Windows `%USERPROFILE%\.claude\credentials\`). V Merchant Center každého svojho klienta (Nastavenia >
Ľudia a prístup) pridaj e-mail service accountu (pole `client_email` v kľúči) s rolami „Prístup len na čítanie“
a „Výkonnosť a štatistiky“. Registráciu projektu k Merchant API už urobil správca, ďalšia netreba.

**Google Sheets.** Na prácu s tabuľkami v rozhovore (doplnkový feed, test titulkov, založenie Sheetu zmien) pridaj
v aplikácii Claude v Settings > Plugins konektory **Google Sheets** a **Google Drive** a prihlás sa svojím
pracovným Google účtom. Sheet zmien klienta plní archív zmien cez kľúč service accountu (automatika, alebo
`/denna-kontrola`, keď automatiku nemáš): tabuľku zdieľaj ako editor s jeho e-mailom (`client_email` v kľúči)
a jej ID zapíš do `operations/change-archive/_sheety.json` (súbor založí Claude, stačí povedať *„založ klientovi
Sheet zmien“*).
Google Sheets API v projekte zapol správca. Detail: `navod-instalacia.md`, krok 6.

## 7. Tvoji klienti

Vzorový klient `svetloshop` a účty vo vzorových konfiguráciách sú vymyslené.

1. **Brief:** napíš Claudovi *„Nový klient, <názov>, web <adresa>. Priprav brief.“*
2. **Sledovanie:** povedz *„Pridaj klienta do sledovania.“* Claude ho zapíše do `operations/daily-check-config.json`.
   Pri každom účte je `login_customer_id` **tvoje** MCC. Vymyslené vzorové účty z `daily-check-config.json`
   a `operations/keyword-monitor-config.json` **zmaž** (povedz Claudovi *„odstráň vzorové účty“*), inak ich denná
   kontrola aj `/pripojenie` hlásia ako zlyhané.
3. **Osobné nastavenie:** `cp operations/daily-check-local.example.json operations/daily-check-local.json` a doplň
   svoj e-mail do `email.to` aj do `our_emails`, inak denná kontrola tvoje zápisy cez nástroj hlási ako cudzie
   zmeny.
4. **Skúška napojení:** príkaz `/pripojenie` ukáže Google Ads, GA4, Merchant Center a Sheet zmien po tvojich klientoch a povie,
   čo chýba.

Ďalej pokračuj podľa `navod-instalacia.md`, časti 8 (prvá práca) a 9 (automatická denná kontrola).

**Bannery.** Keď klient nemá grafika, obrázky pre Performance Max, Demand Gen a obsahovú sieť zloží z jeho fotiek príkaz
`/bannery`. Pozri si vopred, ako môžu vyzerať: otvor v prehliadači `operations/bannery/sablony.html` (na Macu
`open operations/bannery/sablony.html`). Šablóny sú očíslované, Claudovi stačí napísať číslo.

**Denná kontrola a archívy.** V tvojej kópii nebeží nič samo, kým si automatiku nezapneš. Máš dve možnosti:

- **Mac, automatika** (`navod-instalacia.md`, krok 9): do `automation_host` v `operations/daily-check-config.json`
  zapíš názov svojho počítača (`scutil --get LocalHostName`) a zapni spúšťač. Kontrola, archív zmien, história cien
  a monitor slov potom bežia denne o 9:00.
- **Bez automatiky** (Windows, alebo keď ju nechceš): ráno napíš `/denna-kontrola`. Spustí kontrolu a po nej aj
  archívy. Deň, keď ju nespustíš, sa v histórii cien stratí; zmeny kampaní sa dajú dobehnúť 30 dní dozadu.

## 8. Aktualizácie nástroja

Keď správca vydá novú verziu, napíš Claudovi *„Stiahni aktualizácie nástroja.“* alebo sám:

```bash
git pull --no-rebase upstream main
.venv/bin/pip install -r requirements.lock     # len keď sa zmenil requirements.lock
git push
```

Pri konflikte v súboroch, ktoré si upravil pre svojich klientov (`clients/`, `operations/*-config.json`,
`operations/custom-monitors.json`), si nechaj **svoju** verziu a z novej prevezmi len nové polia či nastavenia.
Claude to pri sťahovaní aktualizácií urobí s tebou. Pravidlá, playbooky, skilly a skripty si neupravuj, aby sa
aktualizácie dali stiahnuť bez konfliktu; návrh na zmenu pošli správcovi.

## Keď niečo nejde

| Chyba | Čo skontrolovať |
|---|---|
| Repository not found, Authentication failed | `gh auth login` (krok 2), prijatá pozvánka k hlavnému repozitáru |
| Requires-Python, No matching distribution | `.venv` je zo starého Pythonu: zmaž ho a zopakuj krok 3 s `python3.13` |
| Premenná sa nenašla | VS Code úplne zavri a otvor z terminálu príkazom `code .` |
| Permission denied v Google Ads | tvoj Google účet nemá k účtu klienta prístup, alebo `login_customer_id` nie je tvoje MCC |
| Customer not found | `GOOGLE_ADS_CUSTOMER_ID` a `login_customer_id` majú byť ID bez pomlčiek |
| Token expired, invalid_grant | zopakuj krok 4.3 a token v `~/.zshrc` nahraď |
| Access blocked pri GA4 | gcloud sa prihlasoval bez `--client-id-file` |
| GA4: serviceusage, permission to use project | správca ti ešte nepridal rolu Service Usage Consumer |
| GA4: 403, Čitateľ | tvoj Google účet nemá prístup k vlastnosti GA4 alebo ID vlastnosti nesedí |
| Merchant Center: 403 | service account nie je v Merchant Center klienta pridaný |
| Sheet zmien: ✗ v `/pripojenie` | tabuľka nie je zdieľaná so service accountom ako editor, alebo ID v `_sheety.json` nesedí |
| Need to specify how to reconcile divergent branches | `git config pull.rebase false` (krok 3) a aktualizáciu zopakuj |
| Commit zastaví hook s chybou Pythonu (Windows) | `.venv` nie je vytvorené (krok 3), hook ho potrebuje |
| Konflikt pri `git pull --no-rebase upstream main` | krok 8: svoje súbory si nechaj, nové polia prevezmi |
