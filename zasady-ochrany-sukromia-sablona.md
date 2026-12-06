# Šablóna zásad ochrany súkromia aplikácie

Príloha k `navod-instalacia.md`, krok 4.

## Ako šablónu použiť

Google pri overení značky (krok 4 inštalačného návodu) kontroluje, že na adrese, ktorú zadáš do poľa
**Application privacy policy link**, naozaj sú zásady ochrany súkromia aplikácie. Bez nich overenie neprejde
a úroveň Basic nezískaš.

1. Vyber si jazykovú verziu. Slovenská je nižšie, anglická pod ňou. Ak má tvoj web obe jazykové verzie, zverejni
   obe; ak si nie si istý, zverejni anglickú, lebo ju vie prečítať aj kontrola Googlu.
2. Vyplň každé pole `<DOPLŇ: …>` (v anglickej verzii `<FILL IN: …>`). V zverejnenom texte nesmie ostať ani jedno.
3. Názov aplikácie musí byť **znak po znaku rovnaký** ako v poli **App name** v Google Cloud Console.
   Najbezpečnejší je samotný názov firmy, tak ako je v doméne.
4. Prejdi **voliteľné odseky** označené `[VOLITEĽNÉ: …]`. Každý buď nechaj (a značku vymaž), alebo ho vymaž celý.
   Nechaj len to, čo o tvojej inštalácii naozaj platí.
5. Prečítaj celý text a oprav každú vetu, ktorá nesedí s tým, ako pracuješ. Zverejňuješ ho pod svojím menom
   a za jeho pravdivosť zodpovedáš ty.
6. Zverejni ho na stálej adrese dostupnej bez prihlásenia (napr. `https://tvojafirma.sk/zasady-aplikacie/`)
   a pridaj naň odkaz do pätičky úvodnej stránky.

> **Šablóna, nie právna rada.** Časti o tom, ako nástroj funguje (kde beží, kam posiela dáta, kde sú prístupové
> údaje), platia pre každú inštaláciu, pokiaľ si vyberieš správne voliteľné odseky. Právny rámec (ktorý zákon
> platí, na akom základe údaje spracúvaš, kto je dozorný orgán, či si prevádzkovateľ alebo sprostredkovateľ)
> závisí od toho, ako máš nastavenú spoluprácu s klientmi. Pred zverejnením ho daj prečítať právnikovi.

### Na čo si dať pozor pred zverejnením

- **Časť 3, „každú zmenu pred vykonaním schvaľuje človek“:** platí, keď zmeny v účtoch robíš tak, ako ich nástroj
  robí po inštalácii (náhľad, zápis až po potvrdení). Ak si postup upravíš, vetu uprav tiež.
- **Časť 6, jazykový model:** čo poskytovateľ s údajmi robí (zmluva o spracúvaní, trénovanie na dátach, región
  spracovania), závisí od plánu, ktorý máš. Prehľad je v `references/ai-data-bezpecnost-tactics.md`; do zásad
  napíš to, čo platí pre tvoj plán.
- **Evidencia dopytov:** voliteľný odsek hovorí len to, že také údaje spracúvaš. Či ich smieš odovzdať
  jazykovému modelu, určuje tvoja zmluva s klientom.
- **Časť 8, záloha v repozitári:** zmazaný súbor ostáva v histórii repozitára. Odstrániť aj staršie verzie znamená
  históriu prepísať. Uveď lehotu, ktorú vieš dodržať, alebo slová „vrátane starších verzií súborov“ vynechaj.
- **Časť 11:** znenie vety pred zverejnením porovnaj s aktuálnym znením, ktoré Google uvádza v zásadách
  Google API Services User Data Policy.
- **Čo šablóna nepokrýva:** Google Tag Manager a prepojenia na ďalšie služby (napr. cez MCP servery), ktoré si
  do nástroja pridáš sám. Ak ich používaš, doplň ich do častí 3 a 7.

### Ktoré voliteľné odseky si nechať

| Odsek | Nechaj, ak… |
|---|---|
| Google Analytics 4 | si v nástroji napojil GA4 (inštalačný návod, krok 6) |
| Google Merchant Center | spravuješ e-shopy a napojil si Merchant Center |
| Google Search Console | používaš časti, ktoré čítajú Search Console |
| Google Sheets | necháš nástroj zapisovať zmeny kampaní do tabuľky pre tím |
| Evidencia dopytov | klienti ti dávajú zoznam dopytov a používaš príkaz na ich vyhodnotenie |
| Záloha v repozitári | priečinok nástroja zálohuješ do súkromného repozitára (napr. GitHub) |
| Platené dátové služby | používaš DataForSEO alebo Firecrawl |
| E-mailové upozornenia | máš zapnuté e-maily dennej kontroly |

---

## Slovenská verzia

# Zásady ochrany súkromia aplikácie <DOPLŇ: názov aplikácie, presne ako v poli App name v Google Cloud Console>

Účinné od: <DOPLŇ: mesiac a rok>

## 1. Úvodné ustanovenia

Prevádzkovateľom je <DOPLŇ: obchodné meno, sídlo a IČO> (ďalej „my“). Vo veciach ochrany osobných údajov nás
môžete kontaktovať na adrese <DOPLŇ: e-mail>. Kde tieto zásady odkazujú na právne predpisy o ochrane osobných
údajov, ide o <DOPLŇ: predpisy, ktoré sa na teba vzťahujú, napr. nariadenie (EÚ) 2016/679 (GDPR) a zákon
č. 18/2018 Z. z.>.

Tieto zásady opisujú **výlučne** aplikáciu <DOPLŇ: názov aplikácie>, ktorú používame na správu účtov Google Ads.
Pravidlá pre web <DOPLŇ: adresa webu>, jeho formuláre a súbory cookie sú v samostatnom dokumente
<DOPLŇ: názov a adresa zásad webu>.

## 2. Čo je táto aplikácia

<DOPLŇ: názov aplikácie> je interný nástroj na správu účtov Google Ads: našich vlastných a účtov klientov,
ku ktorým sme dostali prístup. Beží lokálne na našich počítačoch. Nie je to webová služba, nemá registráciu,
neposkytujeme ju nikomu mimo našej firmy a nemá iných používateľov než nás.

Aplikácia sa pripája k rozhraniam Googlu priamo z nášho počítača, s našimi prihlasovacími údajmi a v rámci nášho
vlastného projektu Google Cloud. Nepoužívame sprostredkovateľa, ktorý by posielal požiadavky Googlu v mene
viacerých subjektov.

## 3. Aké údaje zo služieb Googlu spracúvame

Aplikácia pracuje predovšetkým s údajmi Google Ads na účtoch, ku ktorým máme prístup:

- štruktúra a nastavenia účtu: kampane, reklamné skupiny, reklamy, kľúčové slová, vylúčenia, cielenie, rozpočty
  a stratégie ponúk,
- výkon kampaní: zobrazenia, kliknutia, náklady, konverzie a ich hodnota, vyhľadávacie dopyty v súhrnnej podobe,
- história zmien na úrovni kampaní a rozpočtov,
- odhady hľadanosti a cien za kliknutie z plánovača kľúčových slov.

Aplikácia umožňuje na týchto účtoch robiť aj zmeny, v rozsahu práce, ktorú pre daný účet vykonávame. Každú zmenu
pred vykonaním schvaľuje človek.

Podľa potreby aplikácia používa aj ďalšie služby Googlu:

- [VOLITEĽNÉ: Google Analytics 4] Google Analytics 4: súhrnné údaje o návštevnosti a konverziách prepojených webov.
- [VOLITEĽNÉ: Google Merchant Center] Google Merchant Center: údaje o produktoch vrátane stavu schválenia a cien.
- [VOLITEĽNÉ: Google Search Console] Google Search Console: súhrnné údaje o vyhľadávaní prepojených webov.
- [VOLITEĽNÉ: Google Sheets] Tabuľky Google: zápis prehľadu zmien kampaní do tabuľky, ktorú na to určíme.

Prístup k týmto službám je voliteľný a vyžaduje príslušné oprávnenia. Úplný rozsah oprávnení je uvedený
na obrazovke súhlasu Googlu pri autorizácii aplikácie.

### Čo aplikácia nepreberá

Aplikácia nepreberá osobné údaje koncových zákazníkov inzerenta, obsah e-mailov ani zoznamy publík či
remarketingové údaje, ktoré by umožnili identifikovať konkrétne osoby. Pri zoznamoch publík číta len ich názov,
veľkosť a stav.

[VOLITEĽNÉ: Evidencia dopytov] Výnimkou je evidencia dopytov, ktorú nám klient sám poskytne na vyhodnotenie
kvality dopytov z reklamy. Môže obsahovať kontaktné údaje osôb, ktoré klienta oslovili. Tieto údaje nepochádzajú
zo služieb Googlu, spracúvame ich len na pokyn klienta a v rozsahu potrebnom na vyhodnotenie a nepoužívame ich
na žiadny iný účel.

## 4. Účely a právne základy

Údaje zo služieb Googlu slúžia výlučne na vedenie a optimalizáciu reklamných kampaní na účtoch, ku ktorým máme
prístup: analýzu výsledkov, diagnostiku, prípravu odporúčaní a reportov a vykonávanie zmien v kampaniach.
Na iný účel ich nepoužívame; najmä na ich základe neprofilujeme jednotlivcov a nevytvárame z nich marketingové
databázy.

<DOPLŇ: právne základy, ktoré sa na teba vzťahujú. Podľa GDPR sú to spravidla plnenie zmluvy o vedení reklamných
kampaní (čl. 6 ods. 1 písm. b) a oprávnený záujem na bezpečnosti a na preukazovaní, uplatňovaní alebo obhajovaní
právnych nárokov (čl. 6 ods. 1 písm. f). Ak údaje spracúvaš ako sprostredkovateľ v mene klienta, uveď to
a odkáž na zmluvu o spracúvaní.>

## 5. Prístupové údaje

Autorizácia prebieha cez OAuth 2.0. Identifikátor klienta, tajný kľúč klienta a obnovovací token sú uložené
len v nastavení prostredia na našom počítači, mimo priečinka aplikácie, a neposielajú sa nikam inam než službám
Googlu. Aplikácia nepýta heslo ku Google účtu a nikdy ho nedostane. K počítačom, na ktorých aplikácia beží,
majú prístup len osoby, ktoré sme na to oprávnili.

## 6. Kde sú údaje uložené

Načítané údaje sú uložené na našich počítačoch: v konfiguračných súboroch účtov, v záznamoch o zmenách
a v reportoch a prehľadoch uložených na disku.

Na prípravu analýz a odporúčaní používame asistenta postaveného na jazykovom modeli (<DOPLŇ: poskytovateľ
a služba, napr. Claude od spoločnosti Anthropic>). Odovzdávame mu údaje potrebné na danú analýzu; prístupové
údaje mu neodovzdávame.

[VOLITEĽNÉ: Záloha v repozitári] Priečinok aplikácie vrátane konfigurácie, záznamov o zmenách a reportov
zálohujeme do súkromného repozitára u poskytovateľa <DOPLŇ: poskytovateľ, napr. GitHub>. Repozitár nie je verejný
a prístup k nemu majú len osoby, ktoré sme na to oprávnili. Prístupové údaje sa do repozitára neukladajú.

Na ochranu údajov pred neoprávneným prístupom uplatňujeme primerané organizačné a technické opatrenia vrátane
riadenia prístupu k zariadeniam.

## 7. Príjemcovia údajov

Údaje načítané zo služieb Googlu nepredávame, neprenajímame ani nesprístupňujeme tretím stranám na marketingové
účely. Údaje týkajúce sa účtu klienta sprístupňujeme tomuto klientovi vo forme reportov a prehľadov, pretože
sa týkajú jeho účtu.

Pri práci využívame týchto poskytovateľov, ktorí údaje spracúvajú v našom mene:

- poskytovateľ jazykového modelu uvedený v časti 6,
- [VOLITEĽNÉ: Záloha v repozitári] poskytovateľ zálohy uvedený v časti 6,
- [VOLITEĽNÉ: Platené dátové služby] <DOPLŇ: napr. DataForSEO, Firecrawl>: posielame im kľúčové slová a adresy
  verejných stránok, aby sme získali údaje o vyhľadávaní a obsah stránok; údaje z účtov Google Ads im neposielame,
- [VOLITEĽNÉ: E-mailové upozornenia] poskytovateľ e-mailu <DOPLŇ: napr. Gmail>: upozornenia na nálezy v účtoch
  posielame na naše vlastné adresy.

Údaje môžu byť sprístupnené aj orgánom, ktoré sú na to oprávnené podľa zákona.

## 8. Ako dlho údaje uchovávame

Údaje načítané zo služieb Googlu uchovávame počas trvania spolupráce, ktorá sa daného reklamného účtu týka.
Po jej skončení vymažeme lokálne súbory aplikácie k tomuto účtu. Reporty odovzdané klientovi ostávajú klientovi.

[VOLITEĽNÉ: Záloha v repozitári] Zo zálohy v repozitári odstránime údaje daného účtu do <DOPLŇ: lehota,
napr. 30 dní> od skončenia spolupráce, vrátane starších verzií súborov.

## 9. Odvolanie prístupu

Vlastník Google účtu môže prístup aplikácie kedykoľvek odvolať na adrese
https://myaccount.google.com/permissions. Po odvolaní aplikácia stratí možnosť načítavať údaje aj robiť zmeny
na danom účte.

## 10. Práva dotknutých osôb

V rozsahu, v akom sú spracúvané údaje osobnými údajmi, má dotknutá osoba právo na prístup k nim, na ich opravu,
vymazanie alebo obmedzenie spracúvania, právo namietať, právo na prenosnosť údajov a právo podať sťažnosť
dozornému orgánu. Žiadosti prijímame na adrese <DOPLŇ: e-mail>. Dozorným orgánom je <DOPLŇ: orgán, napr. Úrad
na ochranu osobných údajov Slovenskej republiky>.

## 11. Súlad so zásadami Googlu

Vetu nižšie zverejni v angličtine a presne v tomto znení, aj v slovenskej verzii zásad:

> <DOPLŇ: názov aplikácie>'s use and transfer of information received from Google APIs to any other app will
> adhere to the [Google API Services User Data Policy](https://developers.google.com/terms/api-services-user-data-policy),
> including the Limited Use requirements.

Používanie a prenos informácií získaných z rozhraní Googlu sa riadi zásadami Google API Services User Data Policy
vrátane požiadaviek na obmedzené použitie (Limited Use).

## 12. Zmeny týchto zásad

Zásady môžeme zmeniť, ak to vyžaduje zákon, zmena oprávnení, o ktoré aplikácia žiada, alebo zmena v tom, ako
funguje. Aktuálna verzia je vždy na adrese <DOPLŇ: úplná adresa týchto zásad, rovnaká ako v Google Cloud Console>
a v záhlaví je uvedený dátum účinnosti.

## 13. Kontakt

<DOPLŇ: obchodné meno>, <DOPLŇ: sídlo>, IČO <DOPLŇ: IČO>
E-mail: <DOPLŇ: e-mail>

---

## English version

# Privacy policy for <FILL IN: application name, exactly as in the App name field in the Google Cloud Console>

In force from: <FILL IN: month and year>

## 1. General provisions

The data controller is <FILL IN: full company name, registered office and registration number> ("we"). On
matters of personal data protection you can reach us at <FILL IN: e-mail address>. Where this policy refers
to data protection law, it means <FILL IN: the law that applies to you, for example Regulation (EU) 2016/679
(GDPR) and the national act implementing it>.

This policy describes **only** the application <FILL IN: application name>, which we use to manage Google Ads
accounts. The rules for the website <FILL IN: website address>, its forms and cookies are set out in a separate
document, <FILL IN: name and address of the website privacy policy>.

## 2. What this application is

<FILL IN: application name> is an internal tool for managing Google Ads accounts: our own and the client
accounts we have been given access to. It runs locally on our computers. It is not a web service, it has no
registration, we do not make it available to anyone outside our company, and it has no users other than us.

The application connects to Google's APIs directly from our computer, with our own credentials and within our
own Google Cloud project. We do not use an intermediary that would send requests to Google on behalf of several
parties.

## 3. What data from Google services we process

The application works mainly with Google Ads data on the accounts we have access to:

- account structure and settings: campaigns, ad groups, ads, keywords, exclusions, targeting, budgets and
  bidding strategies,
- campaign performance: impressions, clicks, cost, conversions and their value, and search terms in aggregate
  form,
- the history of changes at campaign and budget level,
- search volume and cost-per-click estimates from the keyword planner.

The application can also make changes on those accounts, within the scope of the work we carry out for each
account. A person approves every change before it is made.

Where needed, the application also uses other Google services:

- [OPTIONAL: Google Analytics 4] Google Analytics 4: aggregate traffic and conversion data for linked websites.
- [OPTIONAL: Google Merchant Center] Google Merchant Center: product data, including approval status and prices.
- [OPTIONAL: Google Search Console] Google Search Console: aggregate search data for linked websites.
- [OPTIONAL: Google Sheets] Google Sheets: writing an overview of campaign changes to a spreadsheet we designate.

Access to these services is optional and requires the relevant permissions. The full scope of permissions is
shown on Google's consent screen when the application is authorised.

### What the application does not take

The application does not take personal data of the advertiser's end customers, the contents of e-mail, or
audience lists and remarketing data that would allow specific individuals to be identified. For audience lists
it reads only their name, size and status.

[OPTIONAL: Lead records] The exception is a record of enquiries that a client gives us to assess the quality
of enquiries from advertising. It may contain contact details of people who approached the client. This data
does not come from Google services; we process it only on the client's instructions, to the extent needed for
the assessment, and for no other purpose.

## 4. Purposes and legal bases

Data from Google services is used only to run and optimise advertising campaigns on the accounts we have
access to: analysing results, diagnosis, preparing recommendations and reports, and making changes to campaigns.
We use it for no other purpose; in particular, we do not profile individuals on the basis of it and we do not
build marketing databases from it.

<FILL IN: the legal bases that apply to you. Under the GDPR these are typically performance of a contract for
running advertising campaigns (Article 6(1)(b)) and our legitimate interest in security and in establishing,
exercising or defending legal claims (Article 6(1)(f)). If you process the data as a processor on a client's
behalf, say so and refer to the data processing agreement.>

## 5. Access credentials

Authorisation happens through OAuth 2.0. The client ID, client secret and refresh token are stored only in the
environment settings on our own computer, outside the application folder, and are not sent anywhere other than
to Google's services. The application does not ask for the password to a Google account and never receives one.
Only people we have authorised have access to the computers the application runs on.

## 6. Where the data is stored

Data that has been fetched is held on our computers: in the accounts' configuration files, in records of
changes, and in reports and summaries saved to disk.

To prepare analyses and recommendations we use an assistant built on a language model (<FILL IN: provider and
service, for example Claude by Anthropic>). We pass it the data needed for the analysis at hand; we do not pass
it access credentials.

[OPTIONAL: Repository backup] We back up the application folder, including configuration, records of changes
and reports, to a private repository hosted by <FILL IN: provider, for example GitHub>. The repository is not
public and only people we have authorised have access to it. Access credentials are not stored in the
repository.

We apply appropriate organisational and technical measures, including access control on the devices, to protect
the data against unauthorised access.

## 7. Recipients of the data

We do not sell, rent or disclose data fetched from Google services to third parties for marketing purposes.
Data concerning a client's account is made available to that client in the form of reports and summaries,
because it concerns their account.

In our work we use the following providers, who process data on our behalf:

- the language model provider named in section 6,
- [OPTIONAL: Repository backup] the backup provider named in section 6,
- [OPTIONAL: Paid data services] <FILL IN: for example DataForSEO, Firecrawl>: we send them keywords and
  addresses of public web pages to obtain search data and page content; we do not send them data from Google
  Ads accounts,
- [OPTIONAL: E-mail alerts] the e-mail provider <FILL IN: for example Gmail>: we send alerts about findings in
  the accounts to our own addresses.

Data may also be disclosed to bodies authorised under the law.

## 8. How long the data is kept

Data fetched from Google services is kept for as long as the engagement covering that advertising account
lasts. When it ends, we delete the application's local files for that account. Reports handed to a client
remain at that client's disposal.

[OPTIONAL: Repository backup] We remove that account's data from the repository backup, including earlier
versions of the files, within <FILL IN: period, for example 30 days> of the end of the engagement.

## 9. Withdrawing access

The owner of a Google account can withdraw the application's access at any time at
https://myaccount.google.com/permissions. Once access is withdrawn, the application loses the ability to fetch
data and to make changes on that account.

## 10. The rights of the people the data concerns

To the extent that the data processed is personal data, the person it concerns has the right to access it, to
have it rectified or erased or its processing restricted, to object, to data portability, and to lodge
a complaint with a supervisory authority. Requests are received at <FILL IN: e-mail address>. The supervisory
authority is <FILL IN: the authority for your jurisdiction>.

## 11. Compliance with Google's policies

Keep the following sentence exactly as it stands:

> <FILL IN: application name>'s use and transfer of information received from Google APIs to any other app will
> adhere to the [Google API Services User Data Policy](https://developers.google.com/terms/api-services-user-data-policy),
> including the Limited Use requirements.

## 12. Changes to this privacy policy

We may change this policy where that is required by law, by a change in the permissions the application asks
for, or by a change in how it works. The current version is always available at <FILL IN: the full URL of this
policy, the same one you give in the Google Cloud Console>, and the header states the date it takes effect.

## 13. Contact

<FILL IN: company name>, <FILL IN: registered office>, registration number <FILL IN: number>
E-mail: <FILL IN: e-mail address>
