"""Startpunkt: streamlit run app.py"""

import logging

import streamlit as st

st.set_page_config(page_title="Lieferanten-Cockpit", layout="wide")

seite = st.navigation([
    st.Page("pages/vergleich.py", title="Vergleich", default=True),
    st.Page("pages/szenarien.py", title="Szenarien"),
    st.Page("pages/nutzwertanalyse.py", title="Nutzwertanalyse"),
    st.Page("pages/einkaufsanalyse.py", title="Einkaufsanalyse"),
    st.Page("pages/daten.py", title="Daten"),
])
try:
    seite.run()
except Exception:
    # Details für die Fehlersuche ins Terminal, dem Nutzer nur eine verständliche Meldung.
    logging.exception("Unerwarteter Fehler")
    st.error(
        "Diese Seite konnte nicht angezeigt werden. Ihre gespeicherten Daten wurden dabei nicht "
        "geändert. Bitte laden Sie die Seite neu. Bleibt der Fehler, starten Sie die App neu."
    )
