"""Seite Nutzwertanalyse: Wer ist der beste Lieferant, wenn nicht nur der Preis zählt?"""

import streamlit as st

from src import datenbank, diagramme, gestaltung, oberflaeche
from src import format_de as f
from src import kalkulation as kalk
from src.gestaltung import Spalte

with datenbank.verbindung() as conn:
    szenario = oberflaeche.szenario_waehlen(conn, "Nutzwertanalyse")
    quoten = oberflaeche.reklamationsquoten(conn)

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
nutzwerte = sorted(kalk.nutzwertanalyse(kalkulationen, gewichte), key=lambda n: -n.gesamt)
nicht_lieferbar = [k for k in kalkulationen if not k.lieferbar]
bester = kalk.bester_nutzwert(nutzwerte)

with ergebnis:
    if bester is None:
        oberflaeche.keiner_liefert(szenario.angebote)
    else:
        gleichauf = [n for n in nutzwerte if kalk.gleich(n.gesamt, bester.gesamt)]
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
    + [Spalte(f"{oberflaeche.KRITERIEN[k]} ({prozente[k]} %)", True, neben=k != "preis") for k in kalk.STANDARD_GEWICHTE]
    + [Spalte("Nutzwert", True, "Nutzwert")],
    [
        [n.kalkulation.angebot.lieferant] + [f.zahl(n.punkte[k], 2) for k in kalk.STANDARD_GEWICHTE]
        + [f.zahl(n.gesamt, 2)]
        for n in nutzwerte
    ] + [
        [k.angebot.lieferant] + ["–"] * len(kalk.STANDARD_GEWICHTE) + ["nicht lieferbar"] for k in nicht_lieferbar
    ],
    farben=[szenario.farben[k.angebot.lieferant_id] for k in [n.kalkulation for n in nutzwerte] + nicht_lieferbar],
    wichtig=0 if bester else None, sortierbar=True,
)
if not nutzwerte:
    st.stop()
if nicht_lieferbar:
    st.caption(" ".join(f"{k.angebot.lieferant} liefert erst ab {f.zahl(k.angebot.mindestmenge)} Stück."
                        for k in nicht_lieferbar))
st.plotly_chart(
    diagramme.balken_je_lieferant(
        ids=[n.kalkulation.angebot.lieferant_id for n in nutzwerte],
        namen=[n.kalkulation.angebot.lieferant for n in nutzwerte],
        werte=[n.gesamt for n in nutzwerte],
        farben=szenario.farben,
        beschriftung=lambda wert: f"{f.zahl(wert, 2)} Punkte",
        obergrenze=kalk.MAX_PUNKTE * 1.4,
    ),
    width="stretch", config=diagramme.EINSTELLUNGEN,
)
# ------------------------------------------------- Vorschlag aus der Historie
def qualitaet_speichern(punkte: dict[str, float], meldung: str) -> None:
    with datenbank.verbindung() as conn:
        datenbank.qualitaet_setzen(conn, punkte)
    st.session_state["qualitaet_meldung"] = meldung


gestaltung.abschnitt("Qualität aus der Bestellhistorie")
if "qualitaet_meldung" in st.session_state:
    st.success(st.session_state.pop("qualitaet_meldung"))
heute = {a.lieferant_id: a.punkte_qualitaet for a in szenario.angebote}
vorschlag = {i: round(kalk.qualitaetspunkte(quoten[i]), 2) for i in heute if i in quoten}
gestaltung.tabelle(
    [Spalte("Lieferant"), Spalte("Reklamationsquote", True, "Reklamationsquote", neben=True),
     Spalte("Punkte Qualität heute", True), Spalte("Vorschlag", True)],
    [
        [a.lieferant, f.prozent(quoten[a.lieferant_id], 2) if a.lieferant_id in quoten else "keine Erfahrung",
         f.zahl(a.punkte_qualitaet, 2), f.zahl(vorschlag[a.lieferant_id], 2) if a.lieferant_id in vorschlag else "–"]
        for a in szenario.angebote
    ],
    farben=[szenario.farben[a.lieferant_id] for a in szenario.angebote], sortierbar=True,
)
st.caption("Vorschlag: 10 − 2 × Reklamationsquote in %, mindestens 0. Die Quote zählt alle Artikel eines Lieferanten. "
           "Übernommene Punkte stehen danach in den Stammdaten und gelten für alle Artikel.")
geaendert = {i: punkte for i, punkte in vorschlag.items() if not kalk.gleich(punkte, heute[i])}
with st.container(horizontal=True):
    if geaendert:
        def uebernehmen():
            st.session_state["qualitaet_vorher"] = {i: heute[i] for i in geaendert}
            qualitaet_speichern(geaendert, "Die vorgeschlagenen Punkte sind übernommen.")

        st.button("Vorschlag übernehmen", on_click=uebernehmen)
    if st.session_state.get("qualitaet_vorher"):
        def zurueck():
            qualitaet_speichern(st.session_state.pop("qualitaet_vorher"), "Die früheren Punkte gelten wieder.")

        st.button("Rückgängig machen", on_click=zurueck)

with st.expander("So entstehen die Punkte"):
    gestaltung.liste([
        "Jedes Kriterium bekommt 0 bis 10 Punkte.",
        "Preis: niedrigster Einstandspreis aller lieferbaren Lieferanten "
        "geteilt durch den Einstandspreis des Lieferanten, mal 10.",
        "Lieferzeit, Qualität und Risiko stehen in den Stammdaten des Lieferanten. "
        "Mehr Punkte beim Risiko bedeuten weniger Risiko.",
        "Nutzwert: Summe aus Punkte mal Gewicht.",
        "Wer die Menge nicht liefern kann, bekommt keine Punkte.",
    ])
gestaltung.begriffe("Nutzwert", "Einstandspreis", "Mindestmenge", "Reklamationsquote")
