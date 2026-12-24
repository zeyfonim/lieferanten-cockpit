"""Seite Szenarien: Was ändert sich mit Menge, Wechselkurs und Fracht?"""

import pandas as pd
import streamlit as st

from src import datenbank, diagramme
from src import format_de as f
from src import kalkulation as kalk
from src import oberflaeche

with datenbank.verbindung() as conn:
    szenario = oberflaeche.seitenleiste(conn)

st.title("Szenarien")
st.caption(f"{szenario.artikel}, {f.zahl(szenario.menge)} Stück")

# ---------------------------------------------------------------- Break-even
st.subheader("Ab welcher Menge lohnt sich der Import?")
importeure = [a for a in szenario.angebote if not a.ist_eu]
zeilen, schnittpunkte = [], []
for a in importeure:
    for vergleich in szenario.angebote:
        if vergleich.lieferant_id == a.lieferant_id:
            continue
        ergebnis = kalk.break_even(a, vergleich, szenario.kurs, szenario.frachtfaktor)
        if ergebnis.status == "ab_menge":
            schnittpunkte.append((a, vergleich, ergebnis.menge))
            text = f"ab {f.zahl(ergebnis.menge)} Stück"
            if ergebnis.menge < a.mindestmenge:
                text += f" (bestellbar erst ab {f.zahl(a.mindestmenge)} Stück)"
        elif ergebnis.status == "immer":
            text = "bei jeder Menge"
        else:
            text = "nie"
        zeilen.append({"Importlieferant": a.lieferant, "Vergleich mit": vergleich.lieferant,
                       "Import ist nicht teurer": text})

st.plotly_chart(
    diagramme.preis_nach_menge(
        szenario.angebote, szenario.menge, szenario.kurs, szenario.frachtfaktor,
        schnittpunkte, szenario.farben,
    ),
    width="stretch",
)
st.caption(
    "Schwarze Punkte: Break-even-Mengen. Gepunktete Linie: unter der Mindestmenge, nicht bestellbar. "
    "Die Mengenachse ist logarithmisch."
)
if zeilen:
    st.dataframe(pd.DataFrame(zeilen), hide_index=True, width="stretch")
else:
    st.write("Für diesen Artikel gibt es keinen Vergleich mit einem Lieferanten außerhalb der EU.")

# ---------------------------------------------------- Vergleich mit der Basis
st.subheader("Aktuelles Szenario und Basisszenario")
basis = [
    kalk.kalkuliere(a, kalk.BASIS_MENGE, kalk.BASIS_KURS, kalk.BASIS_FRACHTFAKTOR)
    for a in szenario.angebote
]
aktuell = szenario.kalkulationen()

aenderungen = []
if szenario.menge != kalk.BASIS_MENGE:
    aenderungen.append(f"Menge {f.zahl(kalk.BASIS_MENGE)} → {f.zahl(szenario.menge)} Stück")
if szenario.kurs != kalk.BASIS_KURS:
    aenderungen.append(f"Kurs {f.zahl(kalk.BASIS_KURS, 2)} → {f.zahl(szenario.kurs, 4)} USD je EUR")
if szenario.frachtfaktor != kalk.BASIS_FRACHTFAKTOR:
    aenderungen.append(
        f"Frachtfaktor {f.zahl(kalk.BASIS_FRACHTFAKTOR, 1)} → {f.zahl(szenario.frachtfaktor, 1)}"
    )

st.caption(
    f"Basis: {f.zahl(kalk.BASIS_MENGE)} Stück, Kurs {f.zahl(kalk.BASIS_KURS, 2)}, "
    f"Frachtfaktor {f.zahl(kalk.BASIS_FRACHTFAKTOR, 1)}"
)

if not aenderungen:
    st.write("Das aktuelle Szenario entspricht der Basis. Ändern Sie links Menge, Kurs oder Fracht.")
else:
    st.write("Geändert: " + "; ".join(aenderungen) + ".")


def sieger_name(kalkulationen: list[kalk.Kalkulation]) -> str | None:
    rangfolge = kalk.rangfolge(kalkulationen)
    return rangfolge[0].angebot.lieferant if rangfolge else None


vorher, nachher = sieger_name(basis), sieger_name(aktuell)
if aenderungen:
    if nachher is None:
        st.warning("Bei dieser Menge kann kein Lieferant liefern (Mindestmenge).")
    elif vorher is None:
        st.info(f"In der Basis konnte niemand liefern, jetzt ist {nachher} am günstigsten.")
    elif vorher != nachher:
        st.info(f"**Der günstigste Lieferant wechselt: von {vorher} zu {nachher}.**")
    else:
        st.info(f"**Der günstigste Lieferant bleibt {nachher}.**")

st.dataframe(
    pd.DataFrame([
        {
            "Lieferant": neu.angebot.lieferant,
            "Einstandspreis Basis": f.euro(alt.einstandspreis, 4),
            "Einstandspreis aktuell": f.euro(neu.einstandspreis, 4),
            "Änderung": f.mit_vorzeichen(neu.einstandspreis - alt.einstandspreis, f.euro, 4),
            "Änderung in %": f.mit_vorzeichen(neu.einstandspreis / alt.einstandspreis - 1, f.prozent),
            "Hinweis": oberflaeche.mindestmenge_hinweis(neu),
        }
        for alt, neu in zip(basis, aktuell)
    ]),
    hide_index=True, width="stretch",
)
