"""Seite Nutzwertanalyse: Wer ist der beste Lieferant, wenn nicht nur der Preis zählt?"""

import streamlit as st

from src import datenbank, diagramme, gestaltung, oberflaeche
from src import format_de as f
from src import kalkulation as kalk
from src.gestaltung import Spalte

with datenbank.verbindung() as conn:
    szenario = oberflaeche.szenario_waehlen(conn, "Nutzwertanalyse")

ergebnis = st.container()  # Die Antwort steht oben, braucht aber die Gewichte von weiter unten.

# ------------------------------------------------------------------ Gewichte
gestaltung.abschnitt("Wie wichtig ist Ihnen was?")
prozente = {}
for spalte, (kriterium, standard) in zip(st.columns(len(kalk.STANDARD_GEWICHTE)), kalk.STANDARD_GEWICHTE.items()):
    prozente[kriterium] = spalte.number_input(
        f"{oberflaeche.KRITERIEN[kriterium]} (%)", min_value=0, max_value=100, step=5,
        key=oberflaeche.merken(f"gewicht_{kriterium}", round(standard * 100)),
    )

gewichte = {kriterium: wert / 100 for kriterium, wert in prozente.items()}
if not kalk.gewichte_gueltig(gewichte):
    summe = sum(prozente.values())
    hinweis = f"{summe - 100} Punkte zu viel" if summe > 100 else f"es fehlen {100 - summe} Punkte"
    ergebnis.error(f"Die Gewichte ergeben zusammen {summe} % ({hinweis}). Sie müssen genau 100 % ergeben.")
    st.stop()

# ------------------------------------------------------------------ Ergebnis
kalkulationen = szenario.kalkulationen()
nutzwerte = sorted(kalk.nutzwertanalyse(kalkulationen, gewichte), key=lambda n: (not n.kalkulation.lieferbar, -n.gesamt))
bester = kalk.bester_nutzwert(nutzwerte)

with ergebnis:
    if bester is None:
        oberflaeche.keiner_liefert(szenario.angebote)
    else:
        gleichauf = [n for n in nutzwerte if n.kalkulation.lieferbar and kalk.gleich(n.gesamt, bester.gesamt)]
        name = " und ".join(n.kalkulation.angebot.lieferant for n in gleichauf)
        punkte = f.zahl(bester.gesamt, 2)
        guenstigster = kalk.guenstigste(kalkulationen)[0].angebot
        if len(gleichauf) > 1:
            gestaltung.antwort(f"{name} liegen mit {punkte} von 10 Punkten gleichauf.")
        else:
            gestaltung.antwort(
                f"{name} hat mit {punkte} von 10 Punkten den höchsten Nutzwert.",
                "Dieser Lieferant ist auch der günstigste." if guenstigster == bester.kalkulation.angebot
                else f"Nur nach Preis wäre {guenstigster.lieferant} die erste Wahl.",
            )

gestaltung.abschnitt("Punkte je Kriterium")
gestaltung.tabelle(
    [Spalte("Lieferant")]
    + [Spalte(f"{oberflaeche.KRITERIEN[k]} ({prozente[k]} %)", True) for k in kalk.STANDARD_GEWICHTE]
    + [Spalte("Nutzwert", True, "Nutzwert"), Spalte("Lieferbar")],
    [
        [n.kalkulation.angebot.lieferant] + [f.zahl(n.punkte[k], 2) for k in kalk.STANDARD_GEWICHTE]
        + [f.zahl(n.gesamt, 2), oberflaeche.lieferbar_text(n.kalkulation)]
        for n in nutzwerte
    ],
    farben=[szenario.farben[n.kalkulation.angebot.lieferant_id] for n in nutzwerte],
    wichtig=0 if bester else None,
)
st.plotly_chart(
    diagramme.balken_je_lieferant(
        ids=[n.kalkulation.angebot.lieferant_id for n in nutzwerte],
        namen=[n.kalkulation.angebot.lieferant for n in nutzwerte],
        werte=[n.gesamt for n in nutzwerte],
        farben=szenario.farben,
        beschriftung=lambda wert: f"{f.zahl(wert, 2)} Punkte",
        obergrenze=kalk.MAX_PUNKTE * 1.15,
    ),
    width="stretch", config=diagramme.EINSTELLUNGEN,
)
with st.expander("So entstehen die Punkte"):
    gestaltung.liste([
        "Jedes Kriterium bekommt 0 bis 10 Punkte.",
        "Preis: niedrigster Einstandspreis geteilt durch den Einstandspreis des Lieferanten, mal 10.",
        "Lieferzeit, Qualität und Risiko stehen in den Stammdaten des Lieferanten. "
        "Mehr Punkte beim Risiko bedeuten weniger Risiko.",
        "Nutzwert: Summe aus Punkte mal Gewicht.",
    ])
gestaltung.begriffe("Nutzwert", "Einstandspreis", "Mindestmenge")
