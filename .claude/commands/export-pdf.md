---
description: Export markdown reportu (audit, weekly check, analýza) do PDF s diakritikou a tabuľkami
---

Skonvertuj markdown report do PDF.

Súbor na konverziu: $ARGUMENTS (relatívna cesta od rootu workspace, prípona `.md` je voliteľná, napr. `clients/svetloshop/reports/2026-09-21_svetloshop_ppc-audit`).

Ak $ARGUMENTS je prázdne, vypíš zoznam markdown reportov (`clients/*/reports/*.md`, najnovšie hore) a opýtaj sa, ktorý chcem exportovať.

Konverziu sprav skriptom (písmo Arial s diakritikou, tabuľky, zoznamy, citácie, bloky kódu):

```bash
.venv/bin/python scripts/export_pdf.py "<cesta k reportu>"
```

PDF sa uloží vedľa markdownu (rovnaký názov, prípona `.pdf`); iné miesto cez `--out <cesta.pdf>`.

Pred exportom reportu určeného klientovi skontroluj, či v ňom nie sú zmienky o Claude, API ani MCP (viď pravidlá pre klientské reporty). Po úspešnej konverzii potvrď cestu k PDF súboru.
