# Changelog

## 1.0.2 (6. 12. 2026)

- **Inštalácia:** `navod-instalacia.md` má inštaláciu Pythonu 3.13 a GitHub CLI, vlastný repozitár so zdrojom
  aktualizácií, kroky pre Windows a postup registrácie Cloud projektu k Merchant API.
- **Vzorový register:** `operations/clients.example.yaml` (voliteľný, pre klientov s viacerými trhmi a pre GTM).
- **Vzorový klient:** `clients/svetloshop/brief.md` je vyplnená ukážka briefu; šablóna má pole „Cieľový vek“
  a podpriečinky pre kreatívu.
- **Texty:** playbooky, skilly a `references/` sú prejdené: opravené odkazy na sekcie a súbory, zosúladené
  rozpory (piny RSA, UTM pri produktoch, výmena videa v Demand Gen), `references/google-ads-api-updates.md`
  je prehľad stavu API namiesto denníka, príkazy rátajú s Windows.
- **Skripty:** hlavičky sú bez histórie zmien; zmeny nástroja sú v tomto súbore.

## 1.0.1 (6. 12. 2026)

- **Google Sheets:** `/pripojenie` má stĺpec „Sheet“ (číta service account Sheet zmien klienta?). Návody popisujú
  konektory Google Sheets a Google Drive v aplikácii Claude aj service account pre Sheet zmien
  (`navod-instalacia.md`, krok 6).
- **Denná kontrola bez automatiky:** v kópii, kde si automatiku nikto nezapol (vždy na Windows), spustí
  `/denna-kontrola` po kontrole aj archív zmien, históriu cien a monitor slov.
- **Aktualizácie:** `navod-tim.md`, krok 3, nastavuje `git config pull.rebase false`; bez neho sťahovanie
  aktualizácií skončilo chybou. Kto má kópiu zo skoršej verzie, spustí príkaz raz ručne.
- **Windows:** poistka proti tajomstvám pri commite si nájde Python z `.venv`; návod má postup pre token a GA4.
- **Vzorové účty** z konfigurácií treba po inštalácii odstrániť (`navod-tim.md`, krok 7).

## 1.0.0

- Prvá verzia.
