"""
Google Ads OAuth2 Refresh Token Generator
=========================================

ÚČEL
    Spusti raz pri prvom nastavení alebo keď refresh token prestane platiť. Otvorí prehliadač,
    prejde OAuth súhlasom a vypíše nový refresh token, ktorý si uložíš do ~/.zshrc.

POUŽITIE
    python3 scripts/get_google_refresh_token.py

NASTAVENIE
    Skript číta údaje OAuth klienta z premenných prostredia (rovnako ako ostatné skripty):
        GOOGLE_ADS_CLIENT_ID
        GOOGLE_ADS_CLIENT_SECRET
    Ide o „installed app" klienta v vašom Google Cloud projekte (ten istý projekt, na ktorom
    je naviazaná úroveň prístupu Basic). Údaje klienta sa zámerne NEUVÁDZAJÚ v kóde, aby sa nedostali
    do gitu.
"""

import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)
import os
import sys

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/adwords"]


def main() -> int:
    client_id = os.environ.get("GOOGLE_ADS_CLIENT_ID")
    client_secret = os.environ.get("GOOGLE_ADS_CLIENT_SECRET")
    if not client_id or not client_secret:
        print("Chýba GOOGLE_ADS_CLIENT_ID alebo GOOGLE_ADS_CLIENT_SECRET v premenných prostredia.\n"
              "Nastav ich v ~/.zshrc a spusti znova (údaje nájdeš v vašom Google Cloud projekte).")
        return 1

    client_config = {
        "installed": {
            "client_id": client_id,
            "client_secret": client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
        }
    }

    flow = InstalledAppFlow.from_client_config(client_config, SCOPES)
    credentials = flow.run_local_server(port=8080)

    print("\n=== Tvoj Refresh Token ===")
    print(credentials.refresh_token)
    print("\nPridaj toto do svojho shell profilu (~/.zshrc):")
    print(f'export GOOGLE_ADS_REFRESH_TOKEN="{credentials.refresh_token}"')
    return 0


if __name__ == "__main__":
    sys.exit(main())
