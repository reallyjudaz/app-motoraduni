"""Schede ADMIN per telefono: bulk intelligente + eventi da verificare.

Da chiamare nella pagina ADMIN di streamlit_app.py, dopo il controllo
password esistente, sotto il tasto "CERCA EVENTI NUOVI":

    from admin_verifica import mostra_eventi_da_verificare
    mostra_eventi_da_verificare(foglio_di_calcolo)

Grafica coerente con l'app (arancione #ff9100, font Special Elite).
Colonne del foglio (7):
Nome Evento / Raduno | Data | Luogo | Regione | Dettagli / Note |
Locandina | Partecipanti

Automatico intelligente:
- "PUBBLICA TUTTI I BUONI" richiede una conferma in due passaggi;
- pubblica in blocco solo eventi completi, futuri e non doppioni;
- possibili doppioni e incompleti restano in "da verificare";
- le copie pending di doppioni esatti vengono rimosse;
- prima appende il batch online, poi cancella le righe pending in
  ordine decrescente riverificandole una a una.
"""
import html
from datetime import date

import streamlit as st

from automazione import (
    _chiavi_data_luogo,
    _indici_contesto,
    chiave_evento,
    motivi_incompletezza,
    normalizza,
)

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


def _righe_pending(scheda_da_verificare):
    valori = scheda_da_verificare.get_all_values()
    return [
        (indice + 2, _riga_completa(riga))
        for indice, riga in enumerate(valori[1:])
        if any(str(cella).strip() for cella in riga)
    ]


def _riga_corrente(scheda_da_verificare, numero_riga, riga_attesa):
    """Rilegge la riga dal foglio; None se non e' piu' quella mostrata."""
    corrente = _riga_completa(scheda_da_verificare.row_values(numero_riga))
    if not _stessa_riga(corrente, riga_attesa):
        return None
    return corrente


def pubblica_evento(scheda_pubblicati, scheda_da_verificare, numero_riga, riga_attesa):
    """Sposta manualmente una riga da "da verificare" al pubblicato.

    Il ✅ manuale resta una scelta di Dante anche per le schede dubbie.
    Ritorna (esito, messaggio).
    """
    riga = _riga_corrente(scheda_da_verificare, numero_riga, riga_attesa)
    if riga is None:
        return "cambiata", "La lista è cambiata nel frattempo: ricarico le schede."
    nome, data_evento = riga[0].strip(), riga[1].strip()
    if not nome or not data_evento:
        return "incompleta", "Evento senza nome o senza data: non lo pubblico."

    chiave = chiave_evento(nome, data_evento)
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


def decisioni_bulk(righe_pubblicate, righe_pending, oggi=None):
    """Decide ogni pending senza scrivere: buono/doppione/dubbio."""
    oggi = oggi or date.today()
    righe_pubblicate = [_riga_completa(r) for r in righe_pubblicate or []]
    righe_pending = [
        (numero, _riga_completa(riga)) for numero, riga in righe_pending or []
    ]
    esatte_online, luogo_contesto = _indici_contesto(righe_pubblicate)

    # Per ogni gruppo di doppioni esatti pending scegli una sola riga da
    # tenere/pubblicare: la prima completa, altrimenti la prima in lista.
    gruppi = {}
    for numero, riga in righe_pending:
        if normalizza(riga[0]) and riga[1].strip():
            gruppi.setdefault(chiave_evento(riga[0], riga[1]), []).append((numero, riga))
    numeri_scelti = set()
    for chiave, gruppo in gruppi.items():
        if chiave in esatte_online:
            continue
        complete = [
            numero for numero, riga in gruppo
            if not motivi_incompletezza(riga, oggi=oggi)
        ]
        numeri_scelti.add(complete[0] if complete else gruppo[0][0])

    decisioni = []
    for numero, riga in righe_pending:
        chiave = (
            chiave_evento(riga[0], riga[1])
            if normalizza(riga[0]) and riga[1].strip() else None
        )
        motivi = motivi_incompletezza(riga, oggi=oggi)
        if chiave and chiave in esatte_online:
            esito, motivi_decisione = "doppione_esatto", ["gia online"]
        elif chiave and numero not in numeri_scelti:
            esito = "doppione_esatto"
            motivi_decisione = ["copia esatta di un'altra scheda in attesa"]
        elif motivi:
            esito, motivi_decisione = "incompleto", motivi
        elif _chiavi_data_luogo(riga) & luogo_contesto:
            esito = "possibile_doppione"
            motivi_decisione = ["stesso giorno e luogo di un altro evento"]
        else:
            esito, motivi_decisione = "buono", []

        decisioni.append({
            "numero_riga": numero,
            "riga": riga,
            "esito": esito,
            "motivi": motivi_decisione,
        })
        # Solo le righe che restano o vanno online fanno contesto per i
        # possibili doppioni successivi; le copie rimosse no.
        if esito != "doppione_esatto":
            luogo_contesto.update(_chiavi_data_luogo(riga))
    return decisioni


def _conteggi_decisioni(decisioni):
    return {
        "buoni": sum(d["esito"] == "buono" for d in decisioni),
        "doppioni_esatti": sum(d["esito"] == "doppione_esatto" for d in decisioni),
        "possibili_doppioni": sum(
            d["esito"] == "possibile_doppione" for d in decisioni
        ),
        "incompleti": sum(d["esito"] == "incompleto" for d in decisioni),
    }


def pubblica_tutti_i_buoni(
    scheda_pubblicati,
    scheda_da_verificare,
    righe_attese=None,
    oggi=None,
):
    """Bulk sicuro dei pending buoni. Ritorna un report con conteggi."""
    righe_pubblicate = [
        _riga_completa(r) for r in scheda_pubblicati.get_all_values()[1:]
        if any(str(cella).strip() for cella in r)
    ]
    pending = _righe_pending(scheda_da_verificare)
    report = {
        "pubblicati": 0,
        "doppioni_rimossi": 0,
        "rimossi_da_attesa": 0,
        "in_attesa": len(pending),
        "possibili_doppioni": 0,
        "incompleti": 0,
        "cambiate": 0,
        "errori_cancellazione": 0,
        "errore_append": "",
        "lista_cambiata": False,
    }

    if righe_attese is not None:
        attese = [
            (numero, _riga_completa(riga)) for numero, riga in righe_attese
        ]
        if len(attese) != len(pending) or any(
            numero_a != numero_b or not _stessa_riga(riga_a, riga_b)
            for (numero_a, riga_a), (numero_b, riga_b) in zip(attese, pending)
        ):
            report["lista_cambiata"] = True
            report["cambiate"] = 1
            return report

    decisioni = decisioni_bulk(righe_pubblicate, pending, oggi=oggi)
    conteggi = _conteggi_decisioni(decisioni)
    report["possibili_doppioni"] = conteggi["possibili_doppioni"]
    report["incompleti"] = conteggi["incompleti"]

    da_pubblicare = [d["riga"] for d in decisioni if d["esito"] == "buono"]
    if da_pubblicare:
        try:
            scheda_pubblicati.append_rows(da_pubblicare)
        except Exception as errore:
            # Nessuna cancellazione se l'append batch non e' riuscito.
            report["errore_append"] = str(errore)
            return report
    report["pubblicati"] = len(da_pubblicare)

    da_rimuovere = [
        d for d in decisioni if d["esito"] in ("buono", "doppione_esatto")
    ]
    for decisione in sorted(
        da_rimuovere, key=lambda d: d["numero_riga"], reverse=True
    ):
        numero = decisione["numero_riga"]
        try:
            corrente = _riga_corrente(
                scheda_da_verificare, numero, decisione["riga"]
            )
            if corrente is None:
                report["cambiate"] += 1
                continue
            scheda_da_verificare.delete_rows(numero)
        except Exception:
            report["errori_cancellazione"] += 1
            continue
        report["rimossi_da_attesa"] += 1
        if decisione["esito"] == "doppione_esatto":
            report["doppioni_rimossi"] += 1

    report["in_attesa"] = len(pending) - report["rimossi_da_attesa"]
    return report


def _stato_get(chiave, default=None):
    try:
        return st.session_state.get(chiave, default)
    except Exception:
        return default


def _stato_set(chiave, valore):
    try:
        st.session_state[chiave] = valore
    except Exception:
        pass


def _stato_pop(chiave, default=None):
    try:
        return st.session_state.pop(chiave, default)
    except Exception:
        return default


def _mostra_report_bulk(report):
    if not report:
        return
    if report.get("errore_append"):
        st.error(
            "Pubblicazione in blocco non riuscita: nessun evento è stato "
            f"tolto dall'attesa. Errore: {report['errore_append']}"
        )
        return
    if report.get("lista_cambiata"):
        st.warning(
            "La lista è cambiata nel frattempo: non ho toccato niente. "
            "Controlla le schede aggiornate e riprova."
        )
        return
    st.success(
        "🔥 Pubblicazione in blocco fatta: "
        f"{report['pubblicati']} pubblicati, "
        f"{report['doppioni_rimossi']} doppioni esatti rimossi, "
        f"{report['in_attesa']} ancora in attesa "
        f"({report['possibili_doppioni']} possibili doppioni, "
        f"{report['incompleti']} incompleti)."
    )
    if report.get("cambiate") or report.get("errori_cancellazione"):
        st.warning(
            "Alcune righe in attesa non sono state rimosse perché cambiate "
            "o per un errore di cancellazione: ricontrolla le schede rimaste."
        )


def mostra_eventi_da_verificare(foglio_di_calcolo):
    st.markdown("---")
    st.markdown(
        "<h4 style='color: #ff9100; font-family: \"Special Elite\", cursive; "
        "text-align: center;'>📋 EVENTI DA VERIFICARE</h4>",
        unsafe_allow_html=True,
    )
    _mostra_report_bulk(_stato_pop("report_bulk_buoni"))

    scheda_pubblicati = foglio_di_calcolo.get_worksheet(0)
    scheda_da_verificare = _scheda_da_verificare(foglio_di_calcolo)
    righe = _righe_pending(scheda_da_verificare)
    if not righe:
        _stato_set("conferma_bulk_buoni", False)
        st.info("Nessun evento in attesa. 🎉")
        return

    righe_pubblicate = [
        _riga_completa(r) for r in scheda_pubblicati.get_all_values()[1:]
        if any(str(cella).strip() for cella in r)
    ]
    decisioni = decisioni_bulk(righe_pubblicate, righe)
    conteggi = _conteggi_decisioni(decisioni)
    decisioni_per_riga = {d["numero_riga"]: d for d in decisioni}

    st.markdown(
        f"<p style='color: white; text-align: center;'>{len(righe)} eventi in attesa. "
        f"I buoni sono {conteggi['buoni']}; restano da controllare "
        f"{conteggi['possibili_doppioni']} possibili doppioni e "
        f"{conteggi['incompleti']} incompleti.</p>",
        unsafe_allow_html=True,
    )

    if not _stato_get("conferma_bulk_buoni", False):
        if st.button(
            "🚀 PUBBLICA TUTTI I BUONI",
            key="bulk_buoni_primo_passo",
            use_container_width=True,
            type="primary",
        ):
            _stato_set("conferma_bulk_buoni", True)
            _stato_set("snapshot_bulk_buoni", righe)
            st.rerun()
    else:
        st.warning(
            "Confermi? Pubblico in blocco "
            f"{conteggi['buoni']} eventi buoni e rimuovo "
            f"{conteggi['doppioni_esatti']} doppioni esatti. "
            "Possibili doppioni e incompleti restano in attesa."
        )
        col_conferma, col_annulla = st.columns(2)
        with col_conferma:
            if st.button(
                "✅ CONFERMA PUBBLICAZIONE",
                key="bulk_buoni_conferma",
                use_container_width=True,
                type="primary",
            ):
                report = pubblica_tutti_i_buoni(
                    scheda_pubblicati,
                    scheda_da_verificare,
                    righe_attese=_stato_get("snapshot_bulk_buoni", righe),
                )
                _stato_set("report_bulk_buoni", report)
                _stato_set("conferma_bulk_buoni", False)
                _stato_pop("snapshot_bulk_buoni")
                st.rerun()
        with col_annulla:
            if st.button(
                "ANNULLA",
                key="bulk_buoni_annulla",
                use_container_width=True,
            ):
                _stato_set("conferma_bulk_buoni", False)
                _stato_pop("snapshot_bulk_buoni")
                st.rerun()

    # Dal basso verso l'alto: cancellare una riga non sposta gli indici
    # di quelle ancora da mostrare in questo giro.
    for numero_riga, riga in reversed(righe):
        nome, data_evento, luogo, regione, dettagli, locandina, _partecipanti = riga
        nome_mostrato = nome.strip() or "(senza nome)"
        decisione = decisioni_per_riga.get(numero_riga, {})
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
            st.markdown(
                f"📅 **{html.escape(data_evento.strip() or 'Data mancante')}**"
            )
            st.markdown(
                f"📍 {html.escape(luogo.strip())} ({html.escape(regione.strip())})"
            )
            if decisione.get("esito") in ("possibile_doppione", "incompleto"):
                st.warning(
                    "⚠️ Da controllare: " + ", ".join(decisione.get("motivi", []))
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
