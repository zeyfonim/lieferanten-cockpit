"""Seite Einkaufsanalyse: Was sagen die bisherigen Bestellungen über die Lieferanten?"""

import pandas as pd
import streamlit as st

from src import datenbank, diagramme
from src import format_de as f
from src import oberflaeche

with datenbank.verbindung() as conn:
    farben = oberflaeche.lieferanten_farben(conn)
    bestellungen = datenbank.abfrage(conn, "tabelle_bestellungen")
    volumen = datenbank.abfrage(conn, "einkaufsvolumen_lieferant")
    monatlich = datenbank.abfrage(conn, "einkaufsvolumen_monat")
    verzug = datenbank.abfrage(conn, "lieferverzug_lieferant")
    reklamation = datenbank.abfrage(conn, "reklamationsquote_lieferant")


def sql_anzeigen(name: str) -> None:
    with st.popover("SQL anzeigen"):
        st.code(datenbank.sql_text(name), language="sql")


def balken(daten: pd.DataFrame, spalte: str, beschriftung) -> None:
    st.plotly_chart(
        diagramme.balken_je_lieferant(
            list(daten["lieferant_id"]), list(daten["lieferant"]), list(daten[spalte]),
            farben, beschriftung,
        ),
        width="stretch",
    )


st.title("Einkaufsanalyse")
st.sidebar.caption(oberflaeche.DEMO_HINWEIS)

if bestellungen.empty:
    st.info("Es sind noch keine Bestellungen vorhanden.")
    st.stop()

st.caption(
    f"{f.zahl(len(bestellungen))} Bestellungen vom {f.datum(bestellungen['bestelldatum'].min())} "
    f"bis {f.datum(bestellungen['bestelldatum'].max())}, "
    f"Einkaufsvolumen {f.euro(volumen['volumen_eur'].sum())}"
)

st.subheader("Einkaufsvolumen je Lieferant")
gesamt = volumen["volumen_eur"].sum()
balken(volumen, "volumen_eur", lambda w: f"{f.euro(w, 0)} ({f.prozent(w / gesamt, 0)})")
sql_anzeigen("einkaufsvolumen_lieferant")

st.subheader("Einkaufsvolumen je Monat")
# Zeilen = Monate, Spalten = Lieferanten; Monate ohne Bestellung erscheinen mit 0.
tabelle = monatlich.pivot(index="monat", columns="lieferant_id", values="volumen_eur")
alle_monate = pd.period_range(tabelle.index.min(), tabelle.index.max(), freq="M").astype(str)
tabelle = tabelle.reindex(alle_monate).fillna(0)
namen = monatlich.set_index("lieferant_id")["lieferant"].to_dict()
st.plotly_chart(
    diagramme.volumen_je_monat(
        [f.monat(m) for m in tabelle.index],
        [(i, namen[i], list(tabelle[i])) for i in tabelle.columns],
        farben,
    ),
    width="stretch",
)
sql_anzeigen("einkaufsvolumen_monat")

st.subheader("Durchschnittlicher Lieferverzug")
balken(verzug, "verzug_durchschnitt", lambda w: f"{f.zahl(w, 2)} Tage")
sql_anzeigen("lieferverzug_lieferant")

st.subheader("Reklamationsquote")
balken(reklamation, "reklamationsquote", lambda w: f.prozent(w, 2))
st.caption("Reklamierte Stücke geteilt durch gelieferte Stücke, über alle Bestellungen.")
sql_anzeigen("reklamationsquote_lieferant")
