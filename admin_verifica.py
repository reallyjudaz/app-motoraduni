"""Schede ADMIN per telefono: eventi in "da verificare" con ✅ / ❌.

Da chiamare nella pagina ADMIN di streamlit_app.py, dopo il controllo
password esistente, sotto il tasto "CERCA EVENTI NUOVI":

    from admin_verifica import mostra_eventi_da_verificare
    mostra_eventi_da_verificare(foglio_di_calcolo)

Grafica coerente con l'app (arancione #ff9100, font Special Elite),
nessun cambiamento al resto. Colonne del foglio (7):
Nome Evento / Raduno | Data | Luogo | Regione | Dettagli / Note |
Locandina | Partecipanti

Sicurezza operativa:
- prima di pubblicare/scartare, la riga viene riletta dal foglio e
  confrontata con quella mostrata: se nel frattempo il foglio e'
  cambiato e la riga non e' piu' la stessa, non si tocca niente;
- il ✅ controlla che l'evento non sia gia' pubblicato (stesso nome
  normalizzato + stessa data): in quel caso rimuove solo la copia in
  attesa, senza creare un doppione online.
"""
import html

import streamlit as st

from automazione import chiave_evento

INTESTAZIONE = [
    "Nome Evento / Raduno", "Data", "Luogo", "Regione",
    "Dettagli / Note", "Locandina", "Partecipanti",
]


def _riga_completa(riga):
    riga = ["" if cella is None else str(cella) for cella in list(riga or [])]
    return (riga + [""] * 7)[:7]


def _stessa_riga(riga_a, riga_b):
    return [c.strip() for c in _riga_completa(riga_a)] == [
        c.strip() for c in _riga_completa(riga_b)
    ]


def _scheda_da_verificare(foglio_di_calcolo):
    try:
        return foglio_di_calcolo.worksheet("da verificare")
    except Exception:
        scheda = foglio_di_calcolo.add_worksheet(
            title="da verificare", rows=100, cols=20
        )
        scheda.append_row(INTESTAZIONE)
        return scheda


def _riga_corrente(scheda_da_verificare, numero_riga, riga_attesa):
    """Rilegge la riga dal foglio; None se non e' piu' quella mostrata."""
    corrente = _riga_completa(scheda_da_verificare.row_values(numero_riga))
    if not _stessa_riga(corrente, riga_attesa):
        return None
    return corrente


def pubblica_evento(scheda_pubblicati, scheda_da_verificare, numero_riga, riga_attesa):
    """Sposta una riga da "da verificare" al foglio pubblicato.

    Ritorna (esito, messaggio): esito in {"pubblicato", "doppione",
    "cambiata", "incompleta"}. In caso di "cambiata"/"incompleta" non
    viene modificato nessun foglio.
    """
    riga = _riga_corrente(scheda_da_verificare, numero_riga, riga_attesa)
    if riga is None:
        return "cambiata", "La lista è cambiata nel frattempo: ricarico le schede."
    nome, data = riga[0].strip(), riga[1].strip()
    if not nome or not data:
        return "incompleta", "Evento senza nome o senza data: non lo pubblico."

    chiave = chiave_evento(nome, data)
    for esistente in scheda_pubblicati.get_all_values()[1:]:
        esistente = _riga_completa(esistente)
        if esistente[0].strip() and chiave_evento(esistente[0], esistente[1]) == chiave:
            scheda_da_verificare.delete_rows(numero_riga)
            return "doppione", f"«{nome}» era già online: ho tolto la copia in attesa."

    scheda_pubblicati.append_row(riga)
    scheda_da_verificare.delete_rows(numero_riga)
    return "pubblicato", f"🔥 «{nome}» pubblicato!"


def scarta_evento(scheda_da_verificare, numero_riga, riga_attesa):
    """Rimuove una riga da "da verificare" dopo averla riverificata."""
    riga = _riga_corrente(scheda_da_verificare, numero_riga, riga_attesa)
    if riga is None:
        return "cambiata", "La lista è cambiata nel frattempo: ricarico le schede."
    scheda_da_verificare.delete_rows(numero_riga)
    nome = riga[0].strip() or "(senza nome)"
    return "scartato", f"«{nome}» scartato."


def mostra_eventi_da_verificare(foglio_di_calcolo):
    st.markdown("---")
    st.markdown(
        "<h4 style='color: #ff9100; font-family: \"Special Elite\", cursive; "
        "text-align: center;'>📋 EVENTI DA VERIFICARE</h4>",
        unsafe_allow_html=True,
    )
    scheda_pubblicati = foglio_di_calcolo.get_worksheet(0)
    scheda_da_verificare = _scheda_da_verificare(foglio_di_calcolo)
    valori = scheda_da_verificare.get_all_values()
    righe = [
        (indice + 2, _riga_completa(riga))  # +2: intestazione + base 1 di Sheets
        for indice, riga in enumerate(valori[1:])
        if any(str(cella).strip() for cella in riga)
    ]
    if not righe:
        st.info("Nessun evento in attesa. 🎉")
        return
    st.markdown(
        f"<p style='color: white; text-align: center;'>{len(righe)} eventi in attesa "
        "della tua approvazione. Niente va online senza il tuo ✅.</p>",
        unsafe_allow_html=True,
    )

    # Dal basso verso l'alto: cancellare una riga non sposta gli indici
    # di quelle ancora da mostrare in questo giro.
    for numero_riga, riga in reversed(righe):
        nome, data, luogo, regione, dettagli, locandina, _partecipanti = riga
        nome_mostrato = nome.strip() or "(senza nome)"
        with st.container(border=True):
            if locandina.strip().startswith("http"):
                try:
                    st.image(locandina.strip(), use_container_width=True)
                except Exception:
                    pass  # locandina morta: la scheda resta usabile
            st.markdown(
                "<h4 style='color: #ff9100; font-family: \"Special Elite\", cursive;'>"
                f"{html.escape(nome_mostrato)}</h4>",
                unsafe_allow_html=True,
            )
            st.markdown(f"📅 **{html.escape(data.strip() or 'Data mancante')}**")
            st.markdown(
                f"📍 {html.escape(luogo.strip())} ({html.escape(regione.strip())})"
            )
            if dettagli.strip():
                if dettagli.strip().startswith("⚠️"):
                    st.warning(dettagli.strip())
                else:
                    st.markdown(html.escape(dettagli.strip()))
            col_si, col_no = st.columns(2)
            with col_si:
                if st.button(
                    "✅ PUBBLICA",
                    key=f"pubblica_{numero_riga}",
                    use_container_width=True,
                    type="primary",
                ):
                    esito, messaggio = pubblica_evento(
                        scheda_pubblicati, scheda_da_verificare, numero_riga, riga
                    )
                    if esito in ("pubblicato", "doppione"):
                        st.success(messaggio)
                    else:
                        st.warning(messaggio)
                    st.rerun()
            with col_no:
                if st.button(
                    "❌ SCARTA",
                    key=f"scarta_{numero_riga}",
                    use_container_width=True,
                ):
                    esito, messaggio = scarta_evento(
                        scheda_da_verificare, numero_riga, riga
                    )
                    if esito == "scartato":
                        st.info(messaggio)
                    else:
                        st.warning(messaggio)
                    st.rerun()
