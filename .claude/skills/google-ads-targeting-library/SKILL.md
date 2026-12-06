---
name: google-ads-targeting-library
description: Vyhľadávanie a odporúčanie konkrétnych Google Ads targeting segmentov s ich Category ID — Affinity audiences, In-market audiences, Life Events, Detailed Demographics, Topics (verticals) a Products & Services kategórie. Obsahuje kompletnú oficiálnu taxonomiu Google Ads v CSV súboroch. Použi vždy, keď iný PPC skill (GDN, Video, Demand Gen, Search Custom Segments, PMax audience signals) potrebuje konkrétne targeting segmenty s ID, alebo keď používateľ žiada "konkrétne publiká", "affinity segmenty", "in-market kategórie", "topics pre cielenie", "targeting ID", "aké publikum cieliť", "category ID pre [vertikála]". Tento skill prehľadáva oficiálnu Google taxonomiu a vracia presné Category ID použiteľné v Google Ads UI aj API.
---

# Google Ads — Targeting Library (Taxonómia cielenia)

Helper skill, ktorý prehľadáva **oficiálnu Google Ads taxonomiu** a vracia konkrétne targeting segmenty s ich Category ID. Slúži ako zdroj presných ID pre všetky ostatné PPC skilly (GDN, Video, Demand Gen, Search, PMax).

## Ako tento skill používať

Tento skill sa volá, keď iný skill alebo používateľ potrebuje **konkrétne targeting segmenty s ID** (nie len všeobecné odporúčanie typu "použi Affinity").

**Postup:**

1. **Identifikuj typ cielenia** — Affinity, In-market, Life Events, Demographics, Topics, alebo Products & Services? (viď tabuľka nižšie)
2. **Identifikuj vertikálu / tému** — beauty, auto, zdravotníctvo, financie...?
3. **Prehľadaj príslušný CSV** cez grep podľa anglického kľúčového slova.
4. **Vráť výsledky** — Category ID + plnú cestu, zoskupené podľa relevantnosti.

**Dôležité:** kategórie v CSV sú **v angličtine** (oficiálna Google taxonomia). Pri hľadaní pre slovenského klienta prelož tému do angličtiny (kozmetika → beauty, autá → autos/vehicles, zdravie → health).

---

## Pred výberom segmentov

- **Policy brána pred návrhom publík.** Pozri v briefe pole „Citlivá vertikála“. V citlivých kategóriách (zdravie, financie a ďalšie podľa zásad Googlu o personalizovanej reklame) Google zakazuje zoznamy vytvorené inzerentom: remarketing, Customer Match a vlastné podobné publiká. Vtedy navrhuj len segmenty Googlu, vlastné segmenty podľa hľadania a demografiu (`operations/playbooks/audience-review-skill.md`, „Policy pred výkonom“).
- **Príjmovú úroveň** Google na Slovensku, v Česku a Maďarsku neurčuje; pre tieto trhy ju nenavrhuj.

## Mapovanie typu cielenia na súbor

| Typ cielenia | Súbor | Použitie v skilloch |
|---|---|---|
| **Affinity audiences** | `references/targeting/affinity-categories.csv` | GDN, Video, Demand Gen — TOFU záujmové skupiny |
| **In-market audiences** | `references/targeting/in-market-categories.csv` | GDN, Video, Demand Gen, PMax — MOFU/BOFU nákupný zámer |
| **Life Events** | `references/targeting/life-events.csv` | GDN, Video — životné udalosti (svadba, sťahovanie, nové dieťa) |
| **Detailed Demographics** | `references/targeting/extended-demographics.csv` | Všetky — vzdelanie, rodinný stav, vlastníctvo nehnuteľnosti |
| **Topics (Verticals)** | `references/targeting/topics-verticals.csv` | GDN, Video — kontextové cielenie na témy stránok |
| **Products & Services** | `references/targeting/products-services.csv` | Custom Segments, kategorizácia produktov |

---

## Štruktúra súborov

Všetky súbory majú **prvý stĺpec = Category ID** (to je hodnota, ktorú potrebuješ pre Google Ads) a **posledný stĺpec = Category path** (hierarchická cesta).

| Súbor | Stĺpce |
|---|---|
| affinity-categories.csv | `Category ID, Parent category ID, Category path` |
| in-market-categories.csv | `Category ID, Parent category ID, Category path` |
| life-events.csv | `Category ID, Parent category ID, Category path` |
| extended-demographics.csv | `Category ID, Category Name, Category Path` |
| topics-verticals.csv | `Criterion ID, Parent ID, Category` |
| products-services.csv | `Criterion ID, Category` |

---

## Ako prehľadávať (metóda)

CSV súbory sú veľké (až 3 000+ riadkov) — **nikdy nenačítavaj celý súbor do kontextu**. Vždy použi grep podľa kľúčového slova.

**Základný grep:**
```bash
grep -i "beauty" references/targeting/affinity-categories.csv
```

**Výsledok:**
```
93040,0,/Beauty & Wellness
92505,93040,/Beauty & Wellness/Beauty Mavens
93009,93040,/Beauty & Wellness/Frequently Visits Salons
```

→ Category ID `92505` = "Beauty Mavens" affinity segment.

**Hľadanie viacerých tém naraz:**
```bash
grep -iE "beauty|cosmetic|skincare|salon" references/targeting/in-market-categories.csv
```

**Hľadanie hlbšej podkategórie (cesta obsahuje viac úrovní):**
```bash
grep -i "running" references/targeting/in-market-categories.csv
```

**Tip:** ak grep vráti príliš veľa výsledkov, zúž kľúčové slovo alebo pridaj kontext z cesty (napr. `grep -i "insurance" | grep -i "auto"`).

---

## Výstup pre používateľa / volajúci skill

Keď vrátiš targeting segmenty, formátuj ich takto:

```
Affinity (TOFU):
- 92505 — Beauty Mavens (/Beauty & Wellness/Beauty Mavens)
- 93009 — Frequently Visits Salons (/Beauty & Wellness/Frequently Visits Salons)

In-market (MOFU/BOFU):
- 80535 — Skin Care (/Beauty Products & Services/Skin Care)
- 80536 — Hair Care (/Beauty Products & Services/Hair Care)
```

Vždy uveď **Category ID** (na začiatku), **názov** a **plnú cestu** v zátvorke. ID je to, čo používateľ zadá do Google Ads.

---

## Mapovanie slovenských vertikál na anglické kľúčové slová

Pre rýchlejšie hľadanie — typické vertikály a ich anglické search termy:

| SK vertikála | Anglické kľúčové slová na grep |
|---|---|
| **Kozmetika / Beauty** | `beauty`, `cosmetic`, `skincare`, `hair care`, `salon`, `makeup` |
| **Zdravotníctvo** | `health`, `medical`, `pharmacy`, `wellness`, `vision`, `dental` |
| **Auto** | `auto`, `vehicle`, `car`, `motor`, `tires`, `auto parts` |
| **Nehnuteľnosti** | `real estate`, `property`, `home`, `mortgage`, `moving`, `rent` |
| **Financie** | `banking`, `finance`, `investment`, `insurance`, `loan`, `credit` |
| **Gastro / Food** | `food`, `cooking`, `restaurant`, `grocery`, `dining`, `recipe` |
| **B2B / Tech** | `business`, `software`, `technology`, `enterprise`, `marketing`, `SaaS` |
| **Móda / Oblečenie** | `apparel`, `fashion`, `clothing`, `accessories`, `footwear`, `shoes` |
| **Cestovanie** | `travel`, `hotel`, `flight`, `vacation`, `tourism`, `trip` |
| **Vzdelávanie** | `education`, `school`, `university`, `course`, `learning`, `student` |
| **Šport / Fitness** | `fitness`, `sports`, `gym`, `exercise`, `athletic`, `outdoor` |
| **Domácnosť** | `home`, `furniture`, `decor`, `garden`, `appliances`, `DIY` |

Ak vertikála nie je v tabuľke, odvoď anglické kľúčové slová z kontextu a prehľadaj všetky relevantné súbory.

---

## Poznámky

- **ID sú stabilné** — Google ich nemení často, ale taxonomia sa občas aktualizuje. Ak ID v Google Ads nefunguje, over aktuálnosť na `developers.google.com/google-ads/api/data/codes-formats`.
- **Custom Segments nepoužívajú tieto ID** — Custom Segments sa stavajú zadaním kľúčových slov a URL priamo (nie cez Category ID). Pre Custom Segments použi `products-services.csv` a `topics-verticals.csv` len ako inšpiráciu pre kategórie.
- **Affinity vs. In-market:** Affinity = dlhodobé záujmy (TOFU), In-market = aktívny nákupný zámer práve teraz (MOFU/BOFU). Pri pochybnosti pre konverzné kampane uprednostni In-market.
- **Nepreťažuj cielenie** — z výsledkov vyber 3–7 najrelevantnejších segmentov, nie všetky. Príliš veľa segmentov riedi výkon (a na SK trhu znižuje zásah).
