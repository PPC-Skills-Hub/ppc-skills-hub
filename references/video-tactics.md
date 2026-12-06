# Destilát taktík — video

> Destilát pokročilých taktík pre kampane typu `video`. Skill `google-ads-video-campaigns` ho načíta, keď treba
> ísť nad rámec základného skillu. Je zámerne krátky: väčšinu práce s bežiacim videom (umiestnenia, miera
> zhliadnutia, formáty, únava kreatívy) pokrýva playbook `operations/playbooks/display-video-review-skill.md`
> a príkaz `/display-video-review`, hygienu účtu [operations-tactics.md](operations-tactics.md).
>
> **Poznámka o povahe taktík:** to, čo je nižšie, sú **odporúčania a jedna z možností, nie striktné ani jediné
> správne postupy** — často názory/skúsenosti z väčších trhov než SK/CZ. Ber ich ako vstup do rozhodnutia a vždy
> zváž kontext klienta (viď *Povaha taktík* v `CLAUDE.md`).

## Taktiky

### Revízia YouTube umiestnení a hodnotenie brandových kampaní

- **Mesačná revízia YouTube umiestnení.** `detail_placement_view` (YOUTUBE_VIDEO / YOUTUBE_CHANNEL) za 90 dní;
  kanály bez konverzií, nekvalitné alebo mimo témy idú do vylúčení podľa `youtube_channel` / `youtube_video` ID.
  Platia prahy z `operations/playbooks/display-video-review-skill.md` (náklady od 3× ceny za konverziu bez
  konverzie, umiestnenie s konverziou nikdy, YouTube kanály jednotlivo pre vysoké CTR nevylučovať); pri rozpore má
  prednosť playbook.
- **Brandové a dosahové kampane nehodnoť cez ROAS.** Posudzuj ich cez zásah, frekvenciu a asistované konverzie
  (`all_conversions`, view-through). Ich úlohou je držať brand v povedomí, nie priniesť okamžitý predaj — hodnotenie
  cez návratnosť ich vždy „utopí".
- **Engaged-view konverzie** (zhliadnutie bez kliku) oddeľuj od zvyšku. Nad ~10 % podiel už výrazne skresľuje
  vykázanú návratnosť videa aj kampaní, do ktorých sa video započítava.
- **Brand safety na úrovni účtu:** vylúčenia obsahu cez `customer_negative_criterion` (`SEXUALLY_SUGGESTIVE`,
  `TRAGEDY`, `PROFANITY`, `SOCIAL_ISSUES`, video ratingy `VIDEO_RATING_DV_G/PG/T/MA`; celý zoznam hodnôt je
  v [operations-tactics.md](operations-tactics.md)). Pri videu a display je zásah široký a kontrola nad
  umiestneniami nízka. Brand suitability videa sa od v24 nastavuje na účte
  (`customer.video_brand_safety_suitability`), nie na kampani.
