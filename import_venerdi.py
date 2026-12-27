#!/usr/bin/env python3
"""Import eventi del venerdi' per Iron and Rubber (GitHub Actions).

Stessa logica del tasto ADMIN "CERCA EVENTI NUOVI" in streamlit_app.py:
raccoglie eventi nuovi con automazione.raccogli_eventi_nuovi e li scrive
SOLO nel foglio "da verificare". Niente viene pubblicato: approva Dante
dal telefono con le schede ADMIN (admin_verifica.py).

Credenziale Google (service account, la stessa di Streamlit Secrets
[gcp_service_account]) letta dalla variabile d'ambiente
GCP_SERVICE_ACCOUNT_JSON, mai da file nel repo e mai stampata nei log.
"""
import json
import os
import sys

import gspread
from google.oauth2 import service_account

from automazione import chiave_evento, raccogli_eventi_nuovi

NOME_DEL_FOGLIO = "app motoraduni"  # stesso nome usato in streamlit_app.py
INTESTAZIONE = [
    "Nome Evento / Raduno", "Data", "Luogo", "Regione",
    "Dettagli / Note", "Locandina", "Partecipanti",
]
SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]


def credenziali_da_ambiente():
    grezzo_json = os.environ.get("GCP_SERVICE_ACCOUNT_JSON", "").strip()
    if not grezzo_json:
        sys.exit(
            "Manca la credenziale: imposta il secret GitHub "
            "GCP_SERVICE_ACCOUNT_JSON."
        )
    info = dict(json.loads(grezzo_json))
    if "private_key" in info:
        info["private_key"] = info["private_key"].replace("\\n", "\n")
    return service_account.Credentials.from_service_account_info(info, scopes=SCOPES)


def _scheda_da_verificare(foglio):
    try:
        return foglio.worksheet("da verificare")
    except Exception:
        scheda = foglio.add_worksheet(title="da verificare", rows=100, cols=20)
        scheda.append_row(INTESTAZIONE)
        return scheda


def esegui_import(foglio, raccogli=raccogli_eventi_nuovi):
    """Scrive gli eventi nuovi SOLO in "da verificare".

    Il foglio pubblicato viene solo letto, per l'anti-doppione.
    Ritorna (righe_nuove, riepilogo).
    """
    scheda_pubblicati = foglio.get_worksheet(0)
    scheda_da_verificare = _scheda_da_verificare(foglio)

    chiavi = set()
    for ws in (scheda_pubblicati, scheda_da_verificare):
        for riga in ws.get_all_values()[1:]:
            if len(riga) >= 2 and riga[0].strip():
                chiavi.add(chiave_evento(riga[0], riga[1]))

    righe_nuove, riepilogo = raccogli(chiavi, max_eventi=30)
    if righe_nuove:
        scheda_da_verificare.append_rows(righe_nuove)
    return righe_nuove, riepilogo


def main():
    gc = gspread.authorize(credenziali_da_ambiente())
    foglio = gc.open(NOME_DEL_FOGLIO)
    righe_nuove, riepilogo = esegui_import(foglio)
    print(f"Riepilogo import: {riepilogo}")
    if righe_nuove:
        print(f"{len(righe_nuove)} eventi nuovi messi in 'da verificare'.")
        for r in righe_nuove:
            print(f"- {r[1]} — {r[0]} ({r[2]})")
    else:
        print("Nessun evento nuovo: sono gia' tutti in app o in attesa.")


if __name__ == "__main__":
    main()
