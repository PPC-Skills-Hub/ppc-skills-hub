# Google Ads API – novinky a možnosti

Prehľad toho, čo sa cez Google Ads API dá a nedá robiť, a zmien po verziách s dopadom na prácu s nástrojom.
Release notes: https://developers.google.com/google-ads/api/docs/release-notes

**Stav k 9. 12. 2026:** posledná verzia v release notes je **v26.3** (2026-12-09). Nástroj používa knižnicu
`google-ads` **35.2.0** (pripnutá v `requirements.txt`), ktorá volá **v26.3** a obsahuje v23 až v26.
Pred použitím poľa z novšej verzie over, že ho knižnica pozná. Skripty verziu API natvrdo nemajú, berú predvolenú
verziu knižnice. Staršia knižnica než 33.0.0 nepozná migrácie kampaní, lift metriky ani URL nastavenia na
`asset_group`; 35.0.0 treba na prioritu kanálov, 35.1.0 na `OVERLAY_TEXT_ON_VIDEOS`, 35.2.0 na typy v26.3.
**Developer token:** ukončený 9. 9. 2026, prístup patrí Cloud projektu, v ktorom je OAuth klient; poslaný token API
ignoruje a volanie bez neho funguje. Skripty, commandy a príklady ho neposielajú.
Odmietať ho začne budúca major verzia bez oznámeného dátumu (stránka api-policy/developer-token).

**Ukončené funkcie** nie sú v release notes, ale na https://developers.google.com/google-ads/api/docs/deprecations;
pri kontrole release notes prejdi aj túto stránku.
Stav 2026-12-09, čo sa týka práce s nástrojom a inde v tomto súbore nie je:
- **Reklamy len na volanie** (`CallAdInfo`): nové sa nedajú založiť od 1. 1. 2026, existujúce prestanú bežať
  **vo februári 2027** a API ich potom nepozná. Náhrada: RSA s assetom hovoru.
- **Minimálny denný rozpočet Demand Gen** (od 1. 4. 2026): rozpočet pod minimom (asi 5 USD, v mene účtu
  `currency_constant.demand_gen_info.minimum_budget_per_day_micros`, v26+) vráti
  `CampaignBudgetError.BUDGET_BELOW_PER_DAY_MINIMUM`; bežiaca kampaň až pri úprave rozpočtu alebo trvania.
- **Uchovávanie dát** (od 1. 6. 2026): denné, hodinové a týždenné dáta 37 mesiacov, mesačné a ročné 11 rokov.
  Porovnanie po dňoch staršie než 3 roky už API nevráti.
- **Upload offline konverzií a Customer Match cez Google Ads API** je pre tých, čo ho v rozhodnom období nevolali,
  zavretý (`CUSTOMER_NOT_ALLOWLISTED_FOR_THIS_FEATURE`); náhrada je Data Manager API (neoverené volaním).
**Koniec verzií** (stránka sunset-dates, 2026-12-09): v23 február 2027, v24 máj 2027, v25 august 2027, v26 november
2027; v27 je ohlásená na január 2027. Skripty volajú predvolenú verziu knižnice, koniec v23 sa ich netýka.

---

## Čo sa dá cez API

| Oblasť | Vytvoriť / upraviť | Poznámka |
|---|---|---|
| Search, Shopping, PMax, Display (GDN) | ✅ | bežná tvorba aj úpravy. **Display (overené 2026-12-31, v26):** nová kampaň sa ešte dá založiť; rozpočet na obdobie (`CUSTOM_PERIOD`) odmietne (`campaign_budget_error: INVALID_PERIOD`), len denný; nahraný banner (`image_ad`) vyžaduje `ad.display_url`; obrázok v dvojnásobnom rozlíšení (600×500 pre 300×250) prijme, v trojnásobnom (960×150 pre 320×50) odmietne `image_error: UNEXPECTED_SIZE`; limit frekvencie na kampani (`frequency_caps`, týždeň), vylúčenie typov obsahu (`content_label`) a všetkých aplikácií (`mobileAppCategoryConstants/69500`) prijme. Responzívna reklama má predvolene zapnuté `control_spec.enable_autogen_video` a `enable_asset_enhancements`; update cez `ad` (`responsive_display_ad.control_spec.*` = False) ich vypne, `allow_flexible_color` musí ostať True, kým reklama nemá hlavnú a doplnkovú farbu. **Demand Gen obrázková reklama** (`demand_gen_multi_asset_ad.call_to_action_text`): „Zobraziť viac“ prejde, „Ďalšie informácie“ a „Zistiť viac“ vrátia `INVALID_CALL_TO_ACTION_TEXT` |
| **Demand Gen** | ✅ plne | kampane, reklamy (multi-asset, carousel, video, produktové), publiká, lookalike, channel controls vrátane **Maps** (v24.2). **Pasce pri zakladaní (overené 2026-10-29, v25):** (1) nová kampaň má `demand_gen_campaign_settings.upgraded_targeting = true`, lokalita a jazyk sa dávajú na **skupinu** (`ad_group_criterion.location`); kampaňové kritérium lokality v25 odmietne neznámym kódom chyby (`request_error: UNKNOWN`). (2) `call_to_action_text` musí byť text zo zoznamu Googlu v jazyku účtu: „Nakupovať“ (Shop now) a „Zobraziť ponuku“ prejdú, „Nakúpiť“, „Kúpiť teraz“, „Objednať“ vrátia `INVALID_CALL_TO_ACTION_TEXT`; zoznam sa dá overiť `validate_only`. (3) `asset_automation_settings` pre Demand Gen API nenastaví (`OPERATION_NOT_PERMITTED_FOR_CONTEXT` pri všetkých typoch obrázkov aj textu), stav treba skontrolovať v UI. (4) `selected_channels` sa v dotaze vyberá len po poliach (`...selected_channels.discover`), celú správu API odmietne. (5) Publikum je zdroj `audience` (`AudienceService`) s `dimensions` a `exclusion_dimension`, vlastný segment `custom_audience` typu `SEARCH`; skupine sa priraďuje `ad_group_criterion.audience`. (6) Zdieľaný zoznam negatív (`campaign_shared_set`) Demand Gen kampaň prijme. (7) Typ `AssetAutomationSetting` je vnorený v `Campaign`, `client.get_type` ho nenájde. **Feed Merchant Center k bežiacej kampani (overené 2026-11-13, v26):** `shopping_setting.merchant_id` + `feed_label` sa pri Demand Gen dá doplniť aj po vytvorení (pevné je len pri Shoppingu). Filter produktov je strom `ad_group_criterion.listing_group` na **skupine** ako pri Standard Shoppingu (koreň SUBDIVISION, UNIT s `case_value`, „ostatné“ s `negative = true`), bez ponúk; jedna požiadavka s kampaňou aj stromom prejde. Výsledok overíš cez `shopping_product` s filtrom na kampaň (ELIGIBLE len produkty zo stromu). Vypnutie feedu: `shopping_setting.disable_product_feed`. **Výber kanálov skupiny (overené 2026-11-23, v26):** enum `channel_strategy` má len `ALL_CHANNELS` a `ALL_OWNED_AND_OPERATED_CHANNELS`; vlastný výber (napr. bez Shorts) sa zapíše len poliami `demand_gen_ad_group_settings.channel_controls.selected_channels.*` (oneof s `channel_strategy`, ktorá sa potom číta ako `UNSPECIFIED`). **Kampaň s rozpočtom na obdobie, celá jednou požiadavkou (overené 2026-12-29, v26, zápisom):** `GoogleAdsService.Mutate` s dočasnými názvami (`…/-1`) prijme naraz rozpočet (`total_amount_micros` + `period = CUSTOM_PERIOD`, `explicitly_shared = False` treba poslať výslovne, inak `CAMPAIGN_BUDGET_CANNOT_BE_SHARED`), kampaň (`start_date_time` / `end_date_time` v tvare `YYYY-MM-DD HH:MM:SS`, `target_spend` = Max. kliknutia), vylúčenia na kampani (témy, umiestnenia, kanály YouTube, kategória aplikácií 69500), zdieľaný zoznam umiestnení, publikum (`audience` s rozmermi veku, pohlavia a segmentov; skupina potom ukazuje kritériá veku a pohlavia sama), skupinu s kanálmi a kritériá skupiny (publikum, lokalita, jazyk). Rozpočet na obdobie musí vyjsť aspoň na minimum na deň (EUR 5 €). **Limit frekvencie na kampani (`campaign.frequency_caps`, úroveň kampane, zobrazenia za týždeň) API pri Demand Gen odmietne** (`OPERATION_NOT_PERMITTED_FOR_CONTEXT`, na kampani, skupine aj reklame, overené 31. 12. 2026); Google ho v Demand Gen vôbec nepodporuje, ani v rozhraní ([Use frequency capping](https://support.google.com/google-ads/answer/6034106?hl=en)) |
| **Video kampane** (in-stream, bumper, nepreskočiteľné) | ❌ len čítanie | vytvárajú sa v UI (alebo Google Ads Scripts); reporting cez API áno. Overené 2026-10-14 (v25): aj **pozastavenie reklamnej skupiny** vo Video kampani (Target CPV, typ `VIDEO_RESPONSIVE`) vráti `MUTATE_NOT_ALLOWED`, rovnako vytvorenie skupiny. Cez API ide len rozpočet kampane (`campaign_budget`). Overené 2026-11-23 (v26, Video reach Target CPM): `MUTATE_NOT_ALLOWED` vráti aj **premenovanie kampane** (`campaign.name`), takže Video kampaniam premenovanie aj vlastný parameter `_campaign` (`utm_setup.py`) treba nastaviť v UI. |
| Smart kampane | ❌ tvorba ukončená (v24.2) | |
| **Jazykové cielenie Search kampaní** (`CampaignCriterion.language`) | ❌ od 30. 9. 2026 | Ukončené pre Search, AI Max for Search a časť PMax vo vyhľadávaní. Pridanie alebo úprava jazyka Search kampani vráti `ContextError.OPERATION_NOT_PERMITTED_FOR_CONTEXT`; pri PMax chyba nepríde (jazyk platí pre ostatné kanály). Existujúce jazykové kritériá dotazy ďalej vracajú a dajú sa odstrániť. Google páruje podľa jazyka reklamy, vstupnej stránky a nastavení používateľa. Zdroj: stránka ukončených funkcií Google Ads API, overené 2026-10-21 |
| Experimenty | ✅ | nové typy: Adopt AI Max, Adopt Broad Match, PMax vs. Shopping, asset testing (v24.1) |
| Nahranie videa | ❌ | video musí byť na YouTube, v reklame sa odkazuje ID |
| **Dopyty PMax a Shoppingu s nákladmi** (`campaign_search_term_view`) | ✅ len čítanie | jednotlivé dopyty za kampaň s klikmi, nákladmi a konverziami, aj pre PMax (`search_term_view` PMax neobsahuje). Segmenty `search_term_match_type`, `search_term_match_source` (kľúčové slovo / AI Max bez slova / AI Max rozšírenie voľnej zhody / DSA / PMax) a `ad_network_type`; so segmentmi kľúčového slova PMax z výsledku vypadne. `segments.ad_using_product_data` (produktová vs. textová reklama) tento report nepodporuje, ide len `FROM campaign`. Overené 2026-10-13, nástroj `scripts/search_structure.py` |
| **Výkon nadpisov a popisov RSA** (`ad_group_ad_asset_view`) | ✅ len čítanie | zobrazenia, kliky a konverzie po assetoch, aj po dňoch; každé zobrazenie a klik sa ráta pri všetkých textoch, ktoré boli naraz vidieť (súčet nadpisov je asi trojnásobok reklamy). `performance_label` je pri RSA vždy `NOT_APPLICABLE`. Pozíciu nadpisu report nevracia; `ad_group_ad_asset_combination_view` ju má, ale len so zobrazeniami (bez klikov). Kampane experimentov majú reklamu s rovnakým `ad.id` v inej skupine, kľúč je (`ad_group.id`, `ad.id`). Overené 2026-10-13, nástroj `scripts/rsa_review.py` |
| **Umiestnenia PMax a ich vylúčenie** (`performance_max_placement_view`, `CustomerNegativeCriterion`) | čítanie ✅, vylúčenie ✅ len na účte | rozšírenie URL PMax sa v v25 číta a mení len cez `campaign.asset_automation_settings` (`FINAL_URL_EXPANSION_TEXT_ASSET_AUTOMATION`); pole `campaign.url_expansion_opt_out` dotaz odmietne (`UNRECOGNIZED_FIELD`), zoznam nastavení sa pri zápise posiela celý. Report umiestnení PMax vracia len zobrazenia (bez nákladov a klikov) a typ (web, video, aplikácia, Google). Vylúčiť web, aplikáciu či YouTube kanál pre PMax ide len na úrovni účtu (`customer_negative_criterion`), na kampani PMax nie; zoznam platí aj pre Display, Demand Gen a Video. Overené 2026-10-22 (Google Ads Help), nástroj `scripts/pmax_review.py` časť 7 |
| **AI Max for Search** (`campaign.ai_max_setting`, `ad_group.ai_max_ad_group_setting`, `campaign.text_guidelines`, `ai_max_search_term_ad_combination_view`, `expanded_landing_page_view`) | čítanie ✅ (overené 2026-11-04), zápis overený len cez `validate_only` | zapnutie dá len rozširovanie dopytov, texty a URL zvlášť. Segment kľúčového slova vyradí dopyty bez slova (AI Max bez slova, DSA). `campaign.ai_max_setting.enable_ai_max` vo `WHERE` si v `expanded_landing_page_view` pýta pole v `SELECT`. Kombinácie a `search_term_view` sa nesčítavajú. `segments.landing_page_source` (`ADVERTISER`, `AUTOMATIC`) ide len z `landing_page_view` a `expanded_landing_page_view`, z `campaign` ho API odmietne napriek metadátam; zdroj nadpisu v26.2 nemá (overené 2026-11-19). **Zápis (náhľad 2026-12-24):** `asset_automation_settings` sa posiela celé; kritérium stránok (`ad_group_criterion.webpage`, `CUSTOM_LABEL` zo zoznamu stránok) bežná skupina prijme len pri AI Max so zapnutým `FINAL_URL_EXPANSION_TEXT_ASSET_AUTOMATION`, inak `CriterionError.AI_MAX_MUST_BE_ENABLED`, hoci `enable_ai_max` je true; dynamická skupina ho prijme vždy. Zoznam stránok = `asset_set` typu `PAGE_FEED` + `asset.page_feed_asset` + `asset_set_asset` + `campaign_asset_set`, dočasné ID fungujú v jednej požiadavke. Nástroj `scripts/ai_max_review.py`, `/ai-max`, zápis `scripts/ads_ops.py ai-max` a `page-feed` |
| **Vylúčenia dát a sezónne úpravy** (`bidding_data_exclusion`, `bidding_seasonality_adjustment`) | ✅ | čítanie aj vytvorenie s rozsahom `CAMPAIGN` (`campaigns`, `start_date_time`, `end_date_time`, pri úprave `conversion_rate_modifier`); zápis overený 2026-11-04 len cez `validate_only` (v25), nástroj `scripts/bidding_events.py` |
| **Automatizácia podkladov PMax** (`campaign.asset_automation_settings`) | ✅ | pri PMax API prijme 7 typov: `TEXT_ASSET_AUTOMATION`, `FINAL_URL_EXPANSION_TEXT_ASSET_AUTOMATION`, `GENERATE_IMAGE_EXTRACTION`, `GENERATE_IMAGE_ENHANCEMENT`, `GENERATE_DESIGN_VERSIONS_FOR_IMAGES`, `GENERATE_ENHANCED_YOUTUBE_VIDEOS`, `AUTOMATED_VIDEO_CRAWL`; zvyšné typy enumu odmietne `ENUM_VALUE_NOT_PERMITTED`. Čítanie vracia len nastavené typy, chýbajúci neznamená vypnutý (text, URL, vylepšenie obrázkov a videa sú pri PMax predvolene zapnuté). Overené 2026-11-04 cez `validate_only` (v25), nástroj `scripts/pmax_review.py` časť 1. **Od 2026-12-04 je `GENERATE_IMAGE_EXTRACTION` pri každej novej PMax kampani predvolene zapnuté bez ohľadu na účtové Dynamické obrázky** (rozhranie, Editor aj API); kampane založené skôr bez záznamu sa ďalej riadia účtom. Pri zakladaní posielaj `OPTED_OUT` výslovne; update poľa prepisuje celý zoznam. Čo API vráti pri novej kampani bez nastavenia, je neoverené |
| **Odmietnutie odporúčaní** (`RecommendationService.DismissRecommendation`) | ✅ | odmietne podľa `recommendation.resource_name`; `validate_only` nemá (náhľad len výpisom). Bez `partial_failure` požiadavka s viacerými typmi odporúčaní skončí chybou „Operations with multiple recommendation types are not supported…“ a neodmietne nič, preto jedna požiadavka na typ. Overenie: odporúčanie sa po odmietnutí medzi aktívnymi nevráti (`recommendation.dismissed`). Overené 2026-11-24 (v26) |
| **Negatíva a strom produktov v PMax** (`campaign_criterion`, `asset_group_listing_group_filter`) | ✅ | PMax kampaň prijme negatívne kľúčové slová vo frázovej aj presnej zhode (`campaign_criterion`, `negative = true`). Novú zahrnutú vetvu (`UNIT_INCLUDED`, `product_type` L2) pod existujúci `SUBDIVISION` stromu skupiny podkladov API pridá samostatne, bez prestavby stromu, ak pod rodičom je „ostatné“. Overené 2026-11-24 (v26). **Úpravy stromu Shoppingu a PMax (náhľad 2026-12-25, v26):** zahrnutá jednotka Shoppingu (`ad_group_criterion.listing_group`, `UNIT`, nie `negative`) musí mať `cpc_bid_micros` aj v kampani s tROAS, inak `FieldError.REQUIRED`; PMax ponuky nemá. „Ostatné“ je rozmer bez hodnoty (pri type produktu s úrovňou) a pri čítaní si oneof `dimension` drží, aj keď sa vyberajú len podpolia. Rozdelenie jednotky, otočenie a nová vetva prejdú v jednej požiadavke s dočasnými ID (`…~-1`), odstránenie pôvodnej jednotky a vytvorenie novej pod tým istým rodičom tiež. `negative` a typ uzla sa meniť nedajú, uzol sa odstráni a vytvorí. Nástroj `scripts/ads_ops.py strom` (model `scripts/product_tree.py`); naostro cez operáciu ešte nebežalo |
| **Zdieľaný zoznam z iného manažéra** (`shared_set`, `shared_criterion`) | čítanie ✅, zápis ❌ | zoznam, ktorý účtu zdieľa manažér, v klientovi vyzerá ako vlastný (`customers/<klient>/sharedSets/<id>`, položky aj `member_count` sa čítajú), ale pridanie položky vráti `RESOURCE_NOT_FOUND` aj pri jednej operácii a `validate_only`. Prezradí ho rovnaké ID zoznamu vo viacerých účtoch a manažér v `customer_manager_link`, ku ktorému prihlásený používateľ nemá prístup. Náhrada: vylúčenie na účte (`customer_negative_criterion`, `placement.url`) alebo vlastný zoznam. Overené 2026-11-24 (v26) |
| **Zdieľaný zoznam negatív v PMax** (`campaign_shared_set`) | ✅ | priradenie zoznamu typu `NEGATIVE_KEYWORDS` k PMax kampani API prijme rovnako ako pri Search a Shopping. Overené 2026-10-16 (v25) |
| **Keyword Planner** (`KeywordPlanIdeaService`) | ✅ len čítanie | nápady (seed/URL/doména), historické metriky až 48 mes., CPC v mene účtu; volá sa z MCC. Nástroj `scripts/keyword_planner.py` |
| **Odporúčania rozpočtu** (`recommendation`, typ `CAMPAIGN_BUDGET`) | ✅ len čítanie | `campaign_budget_recommendation` treba vybrať celé (podpolia API odmietne). `budget_options[].impact` má `base_metrics` a `potential_metrics` (náklady, kliky, konverzie, hodnota). Overené 2026-10-16 (v25): varianty sú väčšinou lineárne (2× rozpočet = 2× konverzie za rovnakú cenu) a hodnota konverzií často 0, preto ich `budget_advisor.py` ako zdroj ceny ďalšej konverzie nepoužíva. Typy `MARGINAL_ROI_CAMPAIGN_BUDGET` a `FORECASTING_CAMPAIGN_BUDGET` prišli bez variantov |
| **Odporúčania a skóre optimalizácie** (`recommendation`, `customer.optimization_score`, `recommendation_subscription`) | ✅ čítanie; odmietnutie cez `RecommendationService` (riadok „Odmietnutie odporúčaní“ vyššie) | `recommendation.impact` a detaily odporúčaní treba vybrať celé, podpolia API odmietne (`Unrecognized fields`). Dotaz vracia aj odmietnuté, filtruj `recommendation.dismissed`. Nárast skóre vracia `metrics.optimization_score_uplift` so `segments.recommendation_type` (`FROM customer` po typoch, `FROM campaign` aj po kampaniach), po jednotlivých odporúčaniach nie. Overené 2026-11-18 (v26): skóre, nárast po typoch aj odhady sedia s rozhraním, karta „Zapnite AI Max“ v odpovedi nebola. Nástroj `scripts/recommendations_review.py` |
| **Vylúčenie aplikácií a nastavenie konverzií** | ⚠️ čiastočne | Overené 2026-10-17 (v25): **„All Apps“ (`mobileAppCategoryConstants/69500`) API na úrovni účtu (`customer_negative_criterion`) odmietne** („Mobile application category is not valid“), rovnako koreňové 60000 (Google Play) a 60500 (Apple App Store); účet berie len podkategórie (napr. 60001). Na úrovni kampane (`campaign_criterion`, `negative = true`) 69500 prejde. Akcie YouTube (`YOUTUBE_HOSTED`) vrátia pri zmene `primary_for_goal` `MUTATE_NOT_ALLOWED`; z biddingu sa dajú dostať cez `customer_conversion_goal.biddable = false` (kategórie `ENGAGEMENT` a `YOUTUBE_FOLLOW_ON_VIEWS`, pôvod `YOUTUBE_HOSTED`). Akcie importované z GA4 (`GOOGLE_ANALYTICS_4_CUSTOM`) vrátia pri zmene `counting_type` `IMMUTABLE_FIELD` (overené 2026-11-23, v26, aj vo `validate_only`); počítanie „jedna / každá“ sa mení v UI |
| **Konverzačné atribúty Merchant Center** (Merchant API v1 `ProductAttributes`: `questionsAndAnswers`, `documentLinks`, `relatedProducts`, `popularityRank`, `itemGroupTitle`, `variantOptions`; GML 5/2026) | čítanie ✅, zápis cez doplnkový feed | nepovinné atribúty „primarily intended for use in conversational experiences such as AI mode“, použiteľné vo všetkých krajinách, na schválenie ani reklamy nemajú vplyv (pomoc Merchant Center, články 17085211, 17085297, 17084656, 17085213, 17085214, 17085146). Vo feede `question_and_answer`, `document_link`, `related_product`, `popularity_rank`, `item_group_title`, `variant_option`. Polia sú v discovery dokumente Merchant API (revízia 20261028). Či ich AI Mode na SK/CZ/HU trhu číta, Google neuvádza; na google.sk AI Mode 31. 10. 2026 ukázal len zdroje z webu, nie produkty z MC. Pokrytie ukáže `feed_audit.py` sekcia C (od v1.6). Riadky doplnkového feedu pripraví `scripts/feed_conversational.py` (2026-12-24): zápis pre Sheets je `otázka:odpoveď`, `vzťah:typ:identifikátor` (vzťahy `part_of_set`, `required_part`, `often_bought_with`, `substitute`, `different_brand`, `accessory`; typ `id` alebo `gtin`), `os:hodnota`, viac hodnôt čiarkou, čiarka, dvojbodka a spätná lomka vnútri hodnoty so spätnou lomkou; `popularity_rank` 0–100 s jedným desatinným miestom; `document_link` len PDF do 50 MB, najviac 5; `item_group_title` do 150 znakov (pomoc MC, prečítané 2026-12-24). Či atribút ovplyvní schválenie, stránky neuvádzajú. Postup a pravidlá: `operations/playbooks/feed-audit-skill.md`, sekcia C |
| **Automatická migrácia kampane** (`campaign.aca_migration_date_time`, `broad_match_migration_date_time`, v25.1) | ✅ len čítanie | kedy Google kampaň sám prepol na AI Max alebo voľnú zhodu; v `change_event` to nie je. Overené 2026-10-21 na kampani, ktorú Google prepol na voľnú zhodu. Ukladá `change_archive.py` (páky `ai_max_migracia`, `zhoda_migracia`), hlási denná kontrola (`GOOGLE_MIGRATION`) |
| **URL nastavenia skupiny podkladov PMax** (`asset_group.final_url_suffix`, `tracking_url_template`, `url_custom_parameters`, v25.2) | ✅ | prebijú účtový suffix, vlastný parameter `campaign` prebije `{_campaign}`. Kolízie hľadá `utm_setup.py` |
| **Brand Lift a Conversion Lift** (metriky `incremental_*`, `conversion_lift_*`, `absolute_brand_lift`…, v25.1) | ✅ len čítanie | knižnica ich pozná od 33.0.0; nástroj ich zatiaľ nečíta, lift štúdie malé účty väčšinou nemajú (prahy rozpočtu) |
| **Priorita kanálov a strop pre nízku prioritu** (Search, Shopping, PMax, Demand Gen; Google 14. 10. 2026) | ✅ v API od v26.1 (knižnica 35.0.0) | `campaign_budget.budget_network_settings` (priorita `TIER1`/`TIER2` pre `OWNED_AND_OPERATED`, `SEARCH_PARTNER`, `GOOGLE_DISPLAY`, strop `cap_percent_millis`), predvolené nastavenia účtu `customer_budget_network_setting`, spôsobilosť `campaign_budget.budget_network_eligibility`. Čítanie 2026-11-06 a 2026-11-24 (v26): `eligible = false` bez dôvodu a nič nenastavené aj vtedy, keď UI funkciu už ponúka; spôsobilosť z API teda stav v UI neodráža. **Po uložení v UI API vracia `eligible = true` a nastavenie:** `channel_priorities` (`TIER1` = `OWNED_AND_OPERATED`, `TIER2` = `SEARCH_PARTNER` + `GOOGLE_DISPLAY`) a `budget_caps` (`GOOGLE_DISPLAY`, `cap_percent_millis` 5000 = 5 %); `change_event` zmenu nezaznamená. `budget_network_settings` sa nedá vybrať celé, v SELECT treba `campaign_budget.budget_network_settings.settings`. Zápis neoverený. Detail v26.1 nižšie a `references/pmax-tactics.md` |
| **Stav uploadu offline konverzií** (`offline_conversion_upload_conversion_action_summary`, `offline_conversion_upload_client_summary`) | ✅ len čítanie | po akciách (alebo za klienta uploadu: API, rozhranie, Zapier…) hodnotenie `EXCELLENT` / `GOOD` / `NEEDS_ATTENTION` / `NO_RECENT_UPLOAD`, `last_upload_date_time`, `daily_summaries` (posledných 7 uploadov s úspešnými, zlyhanými a čakajúcimi riadkami), `alerts` (kód chyby v oneof `error_code`, napr. `conversion_upload_error: EXPIRED_EVENT`, a `error_percentage`). Akcia sa v súhrne páruje cez `conversion_action_id` (pole `conversion_action_resource_name` dotaz odmietne). Len dnešný stav. Overené 2026-11-23 (v26); používa denná kontrola (`OFFLINE_UPLOAD`) |
| **Stav produktov z Merchant Center** (`shopping_product`) | ✅ len čítanie | produkty prepojených MC so stavom a dôvodmi (`issues`), bez prístupu do MC. Bez filtra na kampaň (rozsah účtu) znamená `ELIGIBLE` „môže bežať aspoň v jednej kampani“ a `NOT_ELIGIBLE` s kódom `not_eligible_in_any_campaign` „nie je v žiadnej bežiacej kampani“, teda aj pozastavený Shopping, nielen chyba feedu. Len aktuálny stav, história nie je. Overené 2026-10-16 (v25); používa denná kontrola (`FEED_DROP`) a `product_bucketing.py` |
| **Remarketingové zoznamy s pravidlom URL a vlastné segmenty** (`user_list.rule_based_user_list`, `custom_audience`) | ✅ | Overené 2026-12-20 (v26, knižnica 35.0.0) zápisom: zoznam s viacerými URL (ktorákoľvek z nich) zapíš ako **jeden operand na URL** s `inclusive_rule_operator = OR`; päť skupín pravidiel v jednom operande Google odmietol (`collection_size_error: TOO_MANY`). Položka pravidla `name = "url__"`, `CONTAINS`; `prepopulation_status = REQUESTED` doplní posledných 30 dní. **Vlastný segment** (`CustomAudienceOperation`) `GoogleAdsService.Mutate` nepodporuje (`MutateOperation` má len `user_list_operation` a `audience_operation`): ide cez `CustomAudienceService.mutate_custom_audiences` s `validate_only`, overenie a log treba v skripte doplniť ručne. **Zoznam v pozorovaní na kampani:** vyhľadávacia kampaň bez `targeting_setting` (prázdne `target_restrictions`) prijme `campaign_criterion` so zoznamom; režim pozorovanie zapíš výslovne (`TargetRestriction` `AUDIENCE`, `bid_only = True`, maska `targeting_setting.target_restrictions` prepíše celý zoznam obmedzení). **Segmenty v pozorovaní vo vyhľadávacej kampani** (overené náhľadom 2026-12-20): záujmy a nákupné úmysly (`campaign_criterion.user_interest`) ✅; **podrobné demografické údaje** sú samostatný zdroj `detailed_demographic` (ID 30007 Homeowners a pod.) a ako `user_interest` ich API odmietne (`INVALID_USER_INTEREST`), cez `ad_group_criterion.audience` len pri kampani s „use audience grouped“ (inak chyba); **vlastný segment** (`custom_audience`) na kampani aj skupine Searchu `OPERATION_NOT_PERMITTED_FOR_CONTEXT`. Tieto dva typy sa do Searchu pridávajú ručne v rozhraní. |

---

### Smart Bidding Exploration a Promotion mode (overené 2026-11-24, v26.2)

- **Tolerancia ROAS (Smart Bidding Exploration)** je v API: `target_roas_tolerance_percent_millis` (10 000 = 10 %) na
  `campaign.maximize_conversion_value`, `campaign.target_roas`, `bidding_strategy.maximize_conversion_value`
  a `bidding_strategy.target_roas`; čitateľné aj filtrovateľné. Podľa popisu poľa sa pri `TargetRoas` dá meniť len
  na portfóliu. Náhľad zápisu (`validate_only`) prešiel na Searchi, PMax aj Shoppingu s cieľom ROAS (kampaň aj
  portfólio); bez cieľa ROAS chyba `REQUIRED` na `target_roas`. Náhľad typ kampane nerozlišuje, čo naozaj beží,
  hovorí pomocník Googlu (Search; Shopping a PMax s feedom postupne). Kampaň s toleranciou nejde do experimentu AI
  Max (`CANNOT_ADD_CAMPAIGN_WITH_TARGET_ROAS_TOLERANCE_PERCENT_MILLIS`). Ostrý zápis neoverený.
- **Promotion mode** v API nie je: žiadne pole (`promotion`, `exploration`), nedá sa čítať ani nastaviť. Aktívny Promotion mode
  `target_roas_tolerance_percent_millis` kampane nemení a v `change_event` nie je (čítané krátko
  po zapnutí v rozhraní: tolerancia 0, cieľ aj rozpočet bez zmeny).
- **Traffic diversity** (report stratégie ponúk) v API nie je.

## Verzie

### v26.3 — 2026-12-09 (minor, bez breaking zmien)
Knižnica: `google-ads` **35.2.0**. Overené len čítaním.
Nič, čo by menilo dnešné skripty.
- **Výsledok lift štúdie ako enum** (`LiftOutcome`: `POSITIVE_LIFT_DETECTED`, `AB_WINNER_WITH_LIFT`,
  `AB_WINNER_PARITY_VS_CONTROL`, `NO_SIGNIFICANT_LIFT`, `NOT_ENOUGH_DATA`, `STUDY_IN_PROGRESS_WITH_LIFT`,
  `STUDY_IN_PROGRESS_NO_LIFT_YET`, `STUDY_IN_PROGRESS_COLLECTING_DATA`) v metrikách `brand_lift_outcome`,
  `conversion_lift_outcome` a `search_lift_outcome`. Lift reporting je len pre účty na zozname povolených.
- **Nový report `partner_match_user_list_view`** (zoznamy Partner Match: `partner_customer_id`, `partner_name`,
  `metrics.partner_match_impressions`, `partner_match_cost_micros`; dáta od 27. 10. 2026, segmenty kampaň, skupina,
  dátum). Súčet cez zoznamy ráta zobrazenie aj náklad viackrát. Nástroj ho nečíta.
- Bez dopadu: spresnené komentáre k `MutateCustomerUserAccessInvitationResult` (`resource_name` len pri zápise bez
  schvaľovania viacerými osobami, inak `multi_party_auth_review`) a ďalšie metriky pre segmenty hotelov a vertikál.

### v26.2 — 2026-11-11 (minor, bez breaking zmien)
Knižnica: `google-ads` **35.1.0**. Overené len čítaním. V nástroji:
zásah za účet v `monthly_report.py` (časť 6), automatika podkladov po reklamách v `display_video_review.py`
(sekcia 5), výhrada k sezónnej úprave Demand Gen v `bidding_events.py season` a `promo_readiness.py`.
**Čo je dôležité pre nástroj:**
- **Sezónna úprava pre Demand Gen (beta).** `BiddingSeasonalityAdjustment` prijme kampane Demand Gen (rozsah
  `CAMPAIGN` v `campaigns`, alebo `CHANNEL` s `AdvertisingChannelType.DEMAND_GEN`). Platí pre YouTube, Display, Gmail
  a Mapy, **na Discover nemá účinok**. `bidding_events.eligible_for_adjustment` Demand Gen s cieľom CPA/ROAS medzi
  spôsobilé rátal už predtým (API by ho pred v26.2 odmietlo); teraz to sedí; výhradu o Discover
  a „beta“ uvádza výstup `bidding_events.py season` a `promo_readiness.py`. Zápis neoverený (ani `validate_only`).
- **Zoznam vylúčení umiestnení cez API (overené 2026-12-31, v26):** `shared_set` typu `NEGATIVE_PLACEMENTS` so
  `shared_criterion` (`placement.url`, `youtube_channel.channel_id`) prejde jednou požiadavkou s dočasným ID.
  Pripojenie na účet (`customer_negative_criterion.placement_list`) s dočasným ID v tej istej požiadavke neprejde
  a vlastný zoznam účtu ho raz neprijal ani so skutočným ID (`request_error: UNKNOWN`, trigger = ID zoznamu;
  zoznam manažéra pri inom účte prešiel). Ku kampaniam (`campaign_shared_set`) prejde pri Display a Demand Gen,
  pri Video kampani nie („Mutates are not allowed“), tú pripája človek v rozhraní. Zoznam manažéra sa dá čítať
  (`shared_criterion`) aj z účtu klienta.
- **Vhodnosť obsahu účtu cez API (overené 2026-12-31, v26):** typ inventára je `customer.video_brand_safety_suitability`
  (`EXPANDED_INVENTORY` = v rozhraní Maximálny, `STANDARD_INVENTORY` = Stredný, `LIMITED_INVENTORY` = Obmedzený;
  `UNSPECIFIED` = nenastavené, Google také účty presúva na Maximálny) a zapíše sa cez `CustomerService.MutateCustomer`
  (`ads_write.py` úroveň účtu nepodporuje, `CustomerOperation` nemá oneof). Riadky „Vylúčené typy a štítky“
  a „Vylúčené témy obsahu“ sú `customer_negative_criterion` s `content_label`: `EMBEDDED_VIDEO`,
  `LIVE_STREAMING_VIDEO`, `VIDEO_RATING_DV_*`, `PARKED_DOMAIN` a témy Googlu `BRAND_SUITABILITY_*` (napr.
  `GAMES_FIGHTING`, `GAMES_MATURE`, `POLITICS`, `HEALTH_SENSITIVE`, `HEALTH_SOURCE_UNDETERMINED`, `NEWS_SENSITIVE`).
  Vlastné témy (`topicConstants`, napr. Hry, Hračky) sa pre Video na účte vylúčiť nedajú.
- **Automatika podkladov na úrovni reklamy Demand Gen sa dá čítať aj vypnúť** (zápis overený 2026-12-31, v26: update
  `ad_group_ad` s celým zoznamom `ad_group_ad_asset_automation_settings` a cestou v maske, všetky typy `OPTED_OUT`;
  schválené reklamy ostali `APPROVED`; video reklama v kampani Video Target Frequency automatiku nemá, zoznam je prázdny
  a zápis vráti `field_error: VALUE_MUST_BE_UNSET`, pri Efficient Reach sa číta zvislá a kratšia verzia): `ad_group_ad.ad_group_ad_asset_automation_settings`
  vracia pri každej reklame typy a stav (`OPTED_IN` / `OPTED_OUT`). Predtým sa to dalo skontrolovať len v UI (plán rozbehu,
  B1; na úrovni kampane API `asset_automation_settings` pri Demand Gen odmieta). Carousel reklamy nastavenie nemajú. Zápis cez API neoverený.
- **Nový typ `AssetAutomationType.OVERLAY_TEXT_ON_VIDEOS`** (text z nadpisov cez video, len video responzívne reklamy
  Demand Gen). **Nová reklama založená cez v26 ho má predvolene `OPTED_IN`** (v starších verziách `OPTED_OUT`): pri
  zakladaní video reklamy Demand Gen cez API ho treba nastaviť výslovne, ak text cez video nechceme. Knižnica
  35.0.0 hodnotu nepozná: vráti číslo 16 bez názvu a varovanie `Unrecognized AssetAutomationType enum value: 16`.
  Na pomenované čítanie a zápis treba 35.1.0.
- **Zásah na úrovni účtu** (`metrics.unique_users`, `unique_users_two_plus` … `ten_plus` a ich `*_info`): dajú sa
  vybrať aj `FROM customer`, teda bez duplicít medzi kampaňami, a deliť podľa `segments.ad_network_type`,
  `ad_sub_network_type`, `ad_format_type`, `ad_sub_format_type`. Súčet zásahu kampaní
  vychádza citeľne vyšší než zásah za účet. Číta ho `monthly_report.py` (časť 6) pri kampaniach na dosah.
- Bez dopadu na nástroj: chyby Multi-Party Authorization (`MutateError.MULTI_PARTY_APPROVAL_UNSUPPORTED_RESOURCE_COMBINATION`,
  `MultiPartyAuthReviewError.STALE_MULTI_PARTY_AUTH_REQUEST`; pri zápise cez `ads_write.py` by znamenali, že zmena
  čaká na schválenie druhou osobou) a segmenty hotelov a vertikál (`geo_target_country`, `cross_device_conversions`).

### v26.1 — 2026-10-28 (minor, bez breaking zmien)
Knižnica: `google-ads` **35.0.0** (PyPI 29. 10. 2026).
**Čo je dôležité pre nástroj:**
- **Priorita kanálov a strop rozpočtu cez API** (UI funkcia zo 14. 10. 2026, `references/pmax-tactics.md`).
  Na rozpočte `campaign_budget.budget_network_settings.settings[]` je najviac jedno nastavenie na
  `advertising_channel_type`. V ňom `channel_priorities` priradí kanálom `OWNED_AND_OPERATED` (služby Googlu),
  `SEARCH_PARTNER` a `GOOGLE_DISPLAY` úroveň `TIER1` alebo `TIER2` a `budget_caps[].cap_percent_millis` určí strop
  pre `TIER2` (1 000 = 1 %, 100 000 = 100 %, 0 = bez stropu/vypnuté). Rozpočet bez nastavenia preberá predvolené
  hodnoty účtu zo zdroja `customer_budget_network_setting` (služba `CustomerBudgetNetworkSettingService`).
  Nárok rozpočtu ukazuje `campaign_budget.budget_network_eligibility` (`eligible`, `ineligible_reasons`), chyby
  hlási `BudgetNetworkSettingError`. Overené len čítaním; zápis najprv cez `validate_only`. Zmena by mala ísť cez `ads_write.py` a poistky (mení, kam ide rozpočet).
- **Vylúčenie príjmu domácnosti v PMax:** negatívne `campaign_criterion` s `income_range`. Doplnok k vylúčeniu
  pohlavia (v24) a veku; `audience_review.py` príjem už číta (`income_range_view`).
- **Odporúčanie `OPTIMIZE_FOR_NEW_CUSTOMERS`** (`recommended_incremental_conversion_value`, pri aplikovaní hodnota
  pre účet alebo kampaň v mene účtu, nie v mikro). Súvisí s cieľom noví zákazníci (`Goal`, v25) a ACQ/RTN v PMax.
- **Promo kódy v podklade akcie** (`PromotionAsset.external_redeem_info`): jednorazové alebo viacnásobné kódy,
  nahraté alebo generované Googlom, s ID akcie v systéme partnera. Nemenné po vytvorení.
- **Local Services:** `LocalServicesEligibilityService.CheckLocalServicesEligibility` (nárok účtu a profilu firmy,
  kategórie, dôvody problémov); `Customer.local_services_settings` sa dá meniť.
- Reporty: zásah s frekvenciou až 10+ (`unique_users_six_plus` … `nine_plus`) a stav metrík (`*_info`, skryté kvôli
  súkromiu). `search_top_impression_share` a `search_click_share` sa delia podľa segmentov hotelov a vertikál (bez
  dopadu na nástroj).
- Demand Gen: `DemandGenCampaignError.CANNOT_ACTIVATE_MIGRATED_CAMPAIGN` (zmigrovaná kampaň sa nezapne, kým beží
  pôvodná).

### v26 — 2026-10-14 (major)
**Breaking:** `enhanced_conversions_for_leads_enabled` zrušené → `ConversionTrackingSetting.enablement_setting`
(jednotné nastavenie Enhanced Conversions); hotelové bid modifiers a `HotelDateSelectionType` premenované na
všeobecné (`DateSelectionType`); Local Services PMax vyžaduje `country_code` a `listing_id`. Skripty nástroja ani
jedno nepoužívajú.
**Čo je dôležité pre nástroj:**
- Odporúčanie **zvýšiť rozpočet pre Search** (nový typ odporúčania); pred prijatím ho porovnaj s verdiktom `budget_advisor.py`.
- Odporúčanie má typ `RAISE_BUDGET_PERFORMANCE_TOO_LOW` a dá sa aplikovať cez API.
- **Search Lift** (len čítanie): o koľko reklama zvýšila počet vyhľadávaní. Výsledky sa čítajú cez zdroj
  `SearchLiftKeywordBundle` (skupiny slov v štúdii), segmenty `segments.search_lift_keyword_bundle`
  a `segments.search_property` (služba Googlu: Vyhľadávanie, YouTube…) a 15 metrík, napr. `relative_search_lift`,
  `normalized_incremental_searches`, `search_lift_cost_micros`, `search_lift_impressions`. Štúdia sa ku kampani
  viaže cez `Campaign.lift_measurement_config` (`LiftMeasurementConfig` ako pri Brand/Conversion Lift z v25.1).
  Súvisí s `/incrementality` (brand oproti organike), pri bežiacej štúdii by bola presnejším zdrojom ako odhad zo
  Search Console.
- **Local Services cez PMax** (tvorba cez API): `local_services_enabled` sa nastaví pri vytvorení a potom sa nedá
  zmeniť. Povinný je `country_code` a `listing_id` (profil firmy v Google Business Profile). Polohy musia sedieť
  s týmto profilom a na jeden profil sa dá vytvoriť najviac jedna PMax kampaň. `LocalServicesLead.campaign` priradí
  dopyt ku kampani, `COUPON` je nový typ dopytu.
- Konverzie: kategória `MESSAGE_LEAD` (správa alebo chat), typ atribúcie `CLICK` (predtým spadal do `UNKNOWN`);
  assety správ cez LINE a SMS.
- Shopping: **final URL expansion views** (kam Google posiela kliky pri rozšírení URL), `Campaign.listing_type`
  funguje aj v Shoppingu.
- Demand Gen: minimálny denný rozpočet podľa meny v `CurrencyConstant.demand_gen_info.minimum_budget_per_day_micros`.
- Politická reklama v EÚ: kampaň, ktorá EÚ výslovne necieli, deklaráciu `contains_eu_political_advertising`
  nepotrebuje. Platí pre nové aj bežiace kampane, Demand Gen s novým cielením sa posudzuje po skupinách. Kampane
  cielené na EÚ deklaráciu potrebujú ďalej.
- Experiment `ADOPT_AI_MAX` na kampani, ktorá už AI Max má, vráti chybu.
- Občas sa uvádza, že od v26 budú verzie vychádzať dvakrát mesačne. V release notes to nie je.

### v25.2 — 2026-09-23
**Čo je dôležité pre nástroj:**
- **URL options na AssetGroup** (tracking template, custom parameters, **final URL suffix**) — suffix na skupine
  podkladov PMax prebije účtový UTM suffix. `scripts/utm_setup.py` kolízie na tejto úrovni hľadá
  (od knižnice 33.0.0).
- **Odporúčania cieľa tCPA a tROAS** (bid recommendations); použiteľné ako vstup pre `/bidding-strategy-selector`.
- Benchmarks s percentilmi; nastavenie automatického crawlu videí pre PMax; `GeneratePMaxDraftCampaign` (prevod
  Smart kampaní).

### v25.1 — 2026-08-19
**Čo je dôležité pre nástroj:**
- **Brand Lift a Conversion Lift reporting** (`LiftMeasurementConfig`, `LiftMeasurementFlight`, rozpady podľa veku/pohlavia/zariadenia/videa, 24 nových metrík) — výsledky lift štúdií pre Video/Demand Gen sa dajú čítať do reportov.
- `original_conversion_value` — hodnota konverzie **pred** úpravou pravidlami hodnôt (value rules). Užitočné pri audite, keď klient používa conversion value rules.
- `aca_migration_date_time`, `broad_match_migration_date_time` na kampani — kedy Google kampaň automaticky zmigroval (AI Max / broad match). Dobré pri audite: „prečo sa zmenil výkon“.
- Text disclaimer asset (`TEXT_DISCLAIMER`).
- Segment `loyalty_membership` a vernostné pravidlá hodnôt konverzií.

### v25 — 2026-07-22 (major)
**Breaking:** staré Lifecycle Goals (`CustomerLifecycleGoal`, `CampaignLifecycleGoal`) zrušené → nový `Goal` s `new_customer_acquisition_goal_settings`. Skript, ktorý nastavuje NCA cez staré služby, treba prepísať.
**Čo je dôležité pre nástroj:**
- Demand Gen: `GENERATE_ANIMATED_IMAGES_FROM_OTHER_ASSETS` — Google z obrázkov vygeneruje animované varianty (dá sa zapnúť/vypnúť cez API).
- Nový cieľ **Loyalty Retention** (`LOYALTY_RETENTION`).
- Video reporting: `youtube_likes`, `youtube_comments`, `youtube_shares`; segment `ad_sub_format_type` (dĺžka nepreskočiteľných reklám).

### v24.2 — 2026-06-24
- **Demand Gen na Google Maps** (`maps` v channel controls).
- Experimenty `COMPARE_CAMPAIGNS`, `PMAX_TEXT_CUSTOMIZATION_FINAL_URL_EXPANSION`.
- `PerformanceMaxPlacementView` segmentovateľný podľa `ad_network_type` → lepší prehľad, kde PMax zobrazuje.
- Shopping: `ignore_brand_exclusion_in_shopping_ads`.
- Local Services PMax. Smart kampane už nejdú vytvoriť.

### v24.1 — 2026-05-13
- **Demand Gen: `classic_display_images`** — do Demand Gen multi-asset reklamy sa dajú pridať aj vlastné nahrané display obrázky (bannery).
- Experimenty: `ADOPT_AI_MAX`, `ADOPT_BROAD_MATCH_KEYWORDS`, `OPTIMIZE_ASSETS`, `PMAX_REPLACEMENT_SHOPPING` + asset testing v PMax.
- Segment `mobile_device_platform` (iOS vs. Android).

### v24 — 2026-04-22 (major)
**Breaking:** video responsive reklamy (aj Demand Gen video) vyžadujú `videos` aj `logo_images`; brand safety pre video sa presunula z kampane na účet.
- `Campaign.view_through_conversion_optimization_enabled` — optimalizácia na view-through konverzie.
- **PMax: vylúčenie pohlavia** (`CampaignCriterion.gender`).
- **GA4 lead gen konverzie:** `GOOGLE_ANALYTICS_4_GENERATE_LEAD`, `_QUALIFY_LEAD`, `_CLOSE_CONVERT_LEAD` — importy lead stupňov z GA4, použiteľné pre lead gen bez OCT.
- Shopping: `CartDataSalesView` (predaje po produktoch z cart data).

### v23.2 — 2026-03-25
- `AdGroupAd.start_date_time` / `end_date_time` — plánovanie jednotlivých reklám (akcie, sezónne texty).
- `CustomerAsset` pre `BUSINESS_LOGO`.
