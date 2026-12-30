"""Startpunkt: streamlit run app.py"""

import logging

import streamlit as st

from src import demo, gestaltung

st.set_page_config(page_title="Lieferanten-Cockpit", layout="wide")
gestaltung.einrichten()

seite = st.navigation([
    st.Page("seiten/uebersicht.py", title="Übersicht", default=True),
    st.Page("seiten/vergleich.py", title="Vergleich"),
    st.Page("seiten/sammelbestellung.py", title="Sammelbestellung"),
    st.Page("seiten/szenarien.py", title="Szenarien"),
    st.Page("seiten/nutzwertanalyse.py", title="Nutzwertanalyse"),
    st.Page("seiten/einkaufsanalyse.py", title="Einkaufsanalyse"),
    st.Page("seiten/daten.py", title="Daten"),
])
if demo.aktiv():
    gestaltung.hinweiszeile("Demodaten", demo.HINWEIS)
try:
    seite.run()
except Exception:
    # Details für die Fehlersuche ins Terminal, dem Nutzer nur eine verständliche Meldung.
    logging.exception("Unerwarteter Fehler")
    st.error(
        "Diese Seite konnte nicht angezeigt werden. Ihre gespeicherten Daten wurden dabei nicht "
        "geändert. Bitte laden Sie die Seite neu. Bleibt der Fehler, starten Sie die App neu."
    )
