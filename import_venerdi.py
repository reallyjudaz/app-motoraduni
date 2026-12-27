#!/usr/bin/env python3
"""Import eventi del venerdi' per Iron and Rubber (GitHub Actions).

Stessa logica del tasto ADMIN "CERCA EVENTI NUOVI" in streamlit_app.py:
automatico intelligente. Gli eventi completi, futuri e non doppioni
vanno online da soli; possibili doppioni e incompleti restano nel
foglio "da verificare" per le schede ADMIN (admin_verifica.py).

Credenziale Google (service account, la stessa di Streamlit Secrets
[gcp_service_account]) letta dalla variabile d'ambiente
GCP_SERVICE_ACCOUNT_JSON, mai da file nel repo e mai stampata nei log.
"""
import json
import os
import sys

import gspread
from google.oauth2 import service_account

from automazione import raccogli_eventi_nuovi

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


def _righe_dati(scheda):
    return [
        riga for riga in scheda.get_all_values()[1:]
        if any(str(cella).strip() for cella in riga)
    ]


def esegui_import(foglio, raccogli=raccogli_eventi_nuovi):
    """Pubblica i buoni e mette i dubbi in "da verificare".

    Ritorna (righe_pubblicate, righe_in_attesa, riepilogo).
    L'append online avviene prima di quello in attesa: se il secondo
    fallisce, al giro dopo l'anti-doppione evita copie online.
    """
    scheda_pubblicati = foglio.get_worksheet(0)
    scheda_da_verificare = _scheda_da_verificare(foglio)
    contesto = {
        "pubblicati": _righe_dati(scheda_pubblicati),
        "da_verificare": _righe_dati(scheda_da_verificare),
    }

    da_pubblicare, da_verificare, riepilogo = raccogli(
        contesto, max_eventi=30
    )
    if da_pubblicare:
        scheda_pubblicati.append_rows(da_pubblicare)
    if da_verificare:
        scheda_da_verificare.append_rows(da_verificare)
    return da_pubblicare, da_verificare, riepilogo


def main():
    gc = gspread.authorize(credenziali_da_ambiente())
    foglio = gc.open(NOME_DEL_FOGLIO)
    pubblicate, in_attesa, riepilogo = esegui_import(foglio)
    print(f"Riepilogo import: {riepilogo}")
    print(
        f"Pubblicati online: {len(pubblicate)}; "
        f"messi in 'da verificare': {len(in_attesa)}; "
        f"saltati doppioni esatti: {riepilogo.get('saltati_doppioni', 0)}; "
        f"possibili doppioni in attesa: "
        f"{riepilogo.get('possibili_doppioni', 0)}; "
        f"bloccati/incompleti in attesa: "
        f"{riepilogo.get('bloccati_incompleti', 0)}."
    )
    for r in pubblicate:
        print(f"ONLINE - {r[1]} — {r[0]} ({r[2]})")
    for r in in_attesa:
        print(f"DA VERIFICARE - {r[1]} — {r[0]} ({r[2]})")
    if not pubblicate and not in_attesa:
        print("Nessun evento nuovo: sono gia' tutti in app o in attesa.")


if __name__ == "__main__":
    main()
