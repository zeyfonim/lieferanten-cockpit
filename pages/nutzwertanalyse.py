"""Seite Nutzwertanalyse: Wer ist der beste Lieferant, wenn nicht nur der Preis zählt?"""

import pandas as pd
import streamlit as st

from src import datenbank, diagramme
from src import format_de as f
from src import kalkulation as kalk
from src import oberflaeche

with datenbank.verbindung() as conn:
    szenario = oberflaeche.seitenleiste(conn)

st.title("Nutzwertanalyse")
st.caption(f"{szenario.artikel}, {f.zahl(szenario.menge)} Stück")

# ------------------------------------------------------------------ Gewichte
st.subheader("Gewichte")
spalten = st.columns(len(kalk.STANDARD_GEWICHTE))
prozente = {}
for spalte, (kriterium, standard) in zip(spalten, kalk.STANDARD_GEWICHTE.items()):
    prozente[kriterium] = spalte.number_input(
        f"{oberflaeche.KRITERIEN[kriterium]} (%)", min_value=0, max_value=100, step=5,
        key=oberflaeche.merken(f"gewicht_{kriterium}", round(standard * 100)),
    )

gewichte = {kriterium: wert / 100 for kriterium, wert in prozente.items()}
if not kalk.gewichte_gueltig(gewichte):
    st.error(f"Die Summe der Gewichte beträgt {sum(prozente.values())} %. Sie muss genau 100 % ergeben.")
    st.stop()

# ------------------------------------------------------------------ Ergebnis
nutzwerte = kalk.nutzwertanalyse(szenario.kalkulationen(), gewichte)
bester = kalk.bester_nutzwert(nutzwerte)

if bester is None:
    st.warning("Keine Empfehlung möglich: Die Menge liegt unter der Mindestmenge aller Lieferanten.")
else:
    st.info(
        f"**{bester.kalkulation.angebot.lieferant} hat mit {f.zahl(bester.gesamt, 2)} von "
        f"10 Punkten den höchsten Nutzwert.**"
    )

st.subheader("Nutzwert je Lieferant")
st.plotly_chart(
    diagramme.balken_je_lieferant(
        ids=[n.kalkulation.angebot.lieferant_id for n in nutzwerte],
        namen=[n.kalkulation.angebot.lieferant for n in nutzwerte],
        werte=[n.gesamt for n in nutzwerte],
        farben=szenario.farben,
        beschriftung=lambda wert: f.zahl(wert, 2),
        obergrenze=kalk.MAX_PUNKTE * 1.1,
    ),
    width="stretch",
)

st.subheader("Punkte je Kriterium")
st.dataframe(
    pd.DataFrame([
        {"Lieferant": n.kalkulation.angebot.lieferant}
        | {
            f"{oberflaeche.KRITERIEN[kriterium]} ({prozente[kriterium]} %)": f.zahl(punkte, 2)
            for kriterium, punkte in n.punkte.items()
        }
        | {"Nutzwert": f.zahl(n.gesamt, 2), "Hinweis": oberflaeche.mindestmenge_hinweis(n.kalkulation)}
        for n in nutzwerte
    ]),
    hide_index=True, width="stretch",
)
st.caption(
    "Punkte von 0 bis 10. Preis: niedrigster Einstandspreis / Einstandspreis des Lieferanten × 10. "
    "Lieferzeit, Qualität und Risiko stammen aus der Lieferantentabelle (Risiko: mehr Punkte = "
    "weniger Risiko). Nutzwert = Summe aus Punkte × Gewicht."
)
