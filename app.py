"""Startpunkt: streamlit run app.py"""

import streamlit as st

st.set_page_config(page_title="Lieferanten-Cockpit", layout="wide")

seite = st.navigation([
    st.Page("pages/vergleich.py", title="Vergleich", default=True),
    st.Page("pages/szenarien.py", title="Szenarien"),
    st.Page("pages/nutzwertanalyse.py", title="Nutzwertanalyse"),
    st.Page("pages/einkaufsanalyse.py", title="Einkaufsanalyse"),
    st.Page("pages/daten.py", title="Daten"),
])
seite.run()
