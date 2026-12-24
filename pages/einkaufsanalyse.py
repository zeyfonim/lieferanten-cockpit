"""Seite Einkaufsanalyse: Was sagen die bisherigen Bestellungen über die Lieferanten?"""

from datetime import date

import pandas as pd
import streamlit as st

from src import auswertung, datenbank, diagramme, gestaltung, oberflaeche
from src import format_de as f
from src.gestaltung import Spalte

ABFRAGEN = ["einkaufsvolumen_lieferant", "einkaufsvolumen_monat", "lieferverzug_lieferant",
            "reklamationsquote_lieferant"]

gestaltung.kopf("Einkaufsanalyse")
st.sidebar.caption(oberflaeche.DEMO_HINWEIS)

with datenbank.verbindung() as conn:
    farben = oberflaeche.lieferanten_farben(conn)
    gesamt = datenbank.abfrage(conn, "kennzahlen", datenbank.bestellfilter()).iloc[0]
    if gesamt["bestellungen"] == 0:
        gestaltung.leer("Noch keine Bestellungen", "Importieren Sie auf der Seite „Daten“ Ihre Bestellhistorie als "
                                                   "Excel- oder CSV-Datei.")
        st.stop()

    # --------------------------------------------------------------- Filter
    lieferanten = datenbank.abfrage(conn, "tabelle_lieferanten").set_index("lieferant_id")["name"].to_dict()
    artikel = oberflaeche.artikelnamen(conn)
    erster, letzter = (date.fromisoformat(gesamt[x]) for x in ("von", "bis"))
    spalten = st.columns([3, 3, 4, 4])
    von = spalten[0].date_input("Von", format="DD.MM.YYYY", key=oberflaeche.merken("von", erster),
                                min_value=date(1990, 1, 1), max_value=date(2100, 12, 31))
    bis = spalten[1].date_input("Bis", format="DD.MM.YYYY", key=oberflaeche.merken("bis", letzter),
                                min_value=date(1990, 1, 1), max_value=date(2100, 12, 31))
    wahl_lieferanten = spalten[2].multiselect(
        "Lieferant", list(lieferanten), format_func=lieferanten.get, placeholder="Alle Lieferanten", wrap=True,
        key=oberflaeche.merken("filter_lieferanten", [], erlaubt=lieferanten),
    )
    wahl_artikel = spalten[3].multiselect(
        "Artikel", list(artikel), format_func=artikel.get, placeholder="Alle Artikel", wrap=True,
        key=oberflaeche.merken("filter_artikel", [], erlaubt=artikel),
    )
    if von and bis and von > bis:
        st.error("Das Datum „Von“ liegt nach dem Datum „Bis“. Bitte korrigieren Sie den Zeitraum.")
        st.stop()

    # Leere Datumsfelder bedeuten: kein Filter
    parameter = datenbank.bestellfilter(
        von.isoformat() if von else None, bis.isoformat() if bis else None, wahl_lieferanten, wahl_artikel,
    )
    kennzahlen = datenbank.abfrage(conn, "kennzahlen", parameter).iloc[0]
    volumen, monatlich, verzug, reklamation = (datenbank.abfrage(conn, name, parameter) for name in ABFRAGEN)

if volumen.empty:
    gestaltung.leer("Keine Bestellungen für diese Auswahl", "Vergrößern Sie den Zeitraum oder entfernen Sie einen Filter.")
    st.stop()

# ------------------------------------------------------------------- Antwort
aussagen = [satz for satz in (
    auswertung.konzentration(volumen, gefiltert=len(wahl_lieferanten + wahl_artikel) > 0
                             or kennzahlen["bestellungen"] < gesamt["bestellungen"]),
    auswertung.zuverlaessigkeit(verzug, reklamation),
    auswertung.staerkster_monat(monatlich),
) if satz]
if len(volumen) == 1:
    nur = volumen.iloc[0]
    aussagen.insert(0, f"Alle {f.zahl(nur['bestellungen'])} Bestellungen in dieser Auswahl gingen an {nur['lieferant']}."
                    if nur["bestellungen"] > 1 else f"In dieser Auswahl gibt es eine Bestellung, bei {nur['lieferant']}.")
gestaltung.antwort(aussagen[0], *aussagen[1:])

gestaltung.kennzahlen([
    ("Einkaufsvolumen", f.euro(kennzahlen["volumen_eur"], 0),
     f"{f.datum(kennzahlen['von'])} bis {f.datum(kennzahlen['bis'])}"),
    ("Bestellungen", f.zahl(kennzahlen["bestellungen"]), f"bei {f.anzahl(len(volumen), 'Lieferant', 'Lieferanten')}"),
    ("Lieferverzug", f"{f.zahl(kennzahlen['verzug_durchschnitt'], 1)} Tage", "Durchschnitt je Bestellung"),
    ("Reklamationsquote", f.prozent(kennzahlen["reklamationsquote"]), "der gelieferten Stücke"),
])

# ------------------------------------------------------------- Je Lieferant
gestaltung.abschnitt("Lieferanten im Vergleich")
tage = verzug.set_index("lieferant_id")["verzug_durchschnitt"]
quote = reklamation.set_index("lieferant_id")["reklamationsquote"]
gestaltung.tabelle(
    [
        Spalte("Lieferant"), Spalte("Bestellungen", True, neben=True),
        Spalte("Anteil Bestellungen", True, neben=True),
        Spalte("Volumen", True), Spalte("Anteil Volumen", True), 
        Spalte("Lieferverzug (Tage)", True, "Lieferverzug", neben=True),
        Spalte("Reklamationsquote", True, "Reklamationsquote", neben=True),
    ],
    [
        [z.lieferant, f.zahl(z.bestellungen), f.prozent(z.anteil_bestellungen, 0), f.euro(z.volumen_eur),
         f.prozent(z.anteil_volumen, 0), f.zahl(tage[z.lieferant_id], 2), f.prozent(quote[z.lieferant_id], 2)]
        for z in volumen.itertuples()
    ],
    farben=[farben[i] for i in volumen["lieferant_id"]], sortierbar=True,
)

# ----------------------------------------------------------------- Je Monat
summen = monatlich.groupby("monat")["volumen_eur"].sum()
gestaltung.abschnitt(f"Am meisten eingekauft wurde im {f.monat(summen.idxmax(), lang=True)}")
# Zeilen = Monate, Spalten = Lieferanten; Monate ohne Bestellung erscheinen mit 0.
tabelle = monatlich.pivot(index="monat", columns="lieferant_id", values="volumen_eur")
alle_monate = pd.period_range(tabelle.index.min(), tabelle.index.max(), freq="M").astype(str)
tabelle = tabelle.reindex(alle_monate).fillna(0)
st.plotly_chart(
    diagramme.volumen_je_monat(
        list(tabelle.index), [(i, lieferanten[i], list(tabelle[i])) for i in tabelle.columns], farben,
    ),
    width="stretch", config=diagramme.EINSTELLUNGEN,
)


# --------------------------------------------------------- Zuverlässigkeit
def balken(alle: pd.DataFrame, spalte: str, beschriftung) -> None:
    daten = alle.sort_values(spalte, ascending=False, kind="stable").head(diagramme.HOECHSTENS)
    st.plotly_chart(
        diagramme.balken_je_lieferant(
            list(daten["lieferant_id"]), list(daten["lieferant"]), list(daten[spalte]), farben, beschriftung,
        ),
        width="stretch", config=diagramme.EINSTELLUNGEN,
    )
    oberflaeche.auswahl_hinweis(len(alle), "auffälligsten")


links, rechts = st.columns(2, gap="large")
with links:
    gestaltung.abschnitt(auswertung.spitzenreiter(verzug, "verzug_durchschnitt", "liefert am unpünktlichsten",
                                                  "Alle liefern pünktlich"))
    st.caption("Durchschnittlicher Lieferverzug je Bestellung")
    balken(verzug, "verzug_durchschnitt", lambda w: f"{f.zahl(w, 2)} Tage")
with rechts:
    gestaltung.abschnitt(auswertung.spitzenreiter(reklamation, "reklamationsquote", "wird am häufigsten reklamiert",
                                                  "Keine Reklamationen"))
    st.caption("Anteil der reklamierten an allen gelieferten Stücken")
    balken(reklamation, "reklamationsquote", lambda w: f.prozent(w, 2))

with st.expander("SQL-Abfragen hinter dieser Seite"):
    for name in ABFRAGEN:
        st.code(datenbank.sql_text(name), language="sql", wrap_lines=True)
gestaltung.begriffe("Lieferverzug", "Reklamationsquote")
