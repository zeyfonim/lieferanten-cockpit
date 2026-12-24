"""Seite Vergleich: Bei wem sollen wir diesen Artikel in dieser Menge kaufen?"""

import pandas as pd
import streamlit as st

from src import datenbank, diagramme, export_excel
from src import format_de as f
from src import kalkulation as kalk
from src import oberflaeche

with datenbank.verbindung() as conn:
    szenario = oberflaeche.seitenleiste(conn)

kalkulationen = szenario.kalkulationen()
rangfolge = kalk.rangfolge(kalkulationen)
gewichte = oberflaeche.aktuelle_gewichte()
nutzwerte = kalk.nutzwertanalyse(kalkulationen, gewichte) if kalk.gewichte_gueltig(gewichte) else None

st.title("Lieferantenvergleich")
st.caption(f"{szenario.artikel}, {f.zahl(szenario.menge)} Stück")

# ---------------------------------------------------------------- Empfehlung
if not rangfolge:
    st.warning("Keine Empfehlung möglich: Die Menge liegt unter der Mindestmenge aller Lieferanten.")
else:
    sieger = rangfolge[0]
    satz = (
        f"**{sieger.angebot.lieferant} ist mit {f.euro(sieger.einstandspreis)} je Stück am günstigsten"
    )
    if len(rangfolge) > 1:
        zweiter = rangfolge[1]
        abstand = kalk.abstand_in_prozent(sieger.einstandspreis, zweiter.einstandspreis)
        satz += f", {f.prozent(abstand)} unter {zweiter.angebot.lieferant}.**"
    else:
        satz += " und kann als einziger diese Menge liefern.**"
    st.info(satz)

    for k in kalkulationen:
        if not k.lieferbar and k.einstandspreis < sieger.einstandspreis:
            st.write(
                f"{k.angebot.lieferant} wäre rechnerisch günstiger ({f.euro(k.einstandspreis)}), "
                f"liefert aber erst ab {f.zahl(k.angebot.mindestmenge)} Stück."
            )

    if nutzwerte is None:
        st.warning("Kein Nutzwert: Die Gewichte auf der Seite Nutzwertanalyse ergeben nicht 100 %.")
    else:
        bester = kalk.bester_nutzwert(nutzwerte)
        if bester.kalkulation.angebot.lieferant_id != sieger.angebot.lieferant_id:
            st.warning(
                f"Preis und Nutzwert führen zu verschiedenen Ergebnissen: Am günstigsten ist "
                f"{sieger.angebot.lieferant}, den höchsten Nutzwert hat "
                f"{bester.kalkulation.angebot.lieferant} ({f.zahl(bester.gesamt, 2)} von 10 Punkten), "
                f"weil dort auch Lieferzeit, Qualität und Risiko zählen."
            )
        else:
            st.write(
                f"{sieger.angebot.lieferant} hat auch den höchsten Nutzwert "
                f"({f.zahl(bester.gesamt, 2)} von 10 Punkten)."
            )

# ------------------------------------------------------------------- Tabelle
st.subheader("Lieferanten im Überblick")
punkte = {n.kalkulation.angebot.lieferant_id: n.gesamt for n in nutzwerte or []}
st.dataframe(
    pd.DataFrame([
        {
            "Lieferant": k.angebot.lieferant,
            "Angebotspreis": f"{f.zahl(k.angebot.preis, 2)} {k.angebot.waehrung}",
            "Einstandspreis": f.euro(k.einstandspreis, 4),
            "Gesamtkosten": f.euro(k.gesamtkosten),
            "Nutzwert": f.zahl(punkte[k.angebot.lieferant_id], 2) if punkte else "–",
            "Lieferzeit": f"{f.zahl(k.angebot.lieferzeit_tage)} Tage",
            "Mindestmenge": f.zahl(k.angebot.mindestmenge),
            "Hinweis": oberflaeche.mindestmenge_hinweis(k),
        }
        for k in kalkulationen
    ]),
    hide_index=True, width="stretch",
)

# ------------------------------------------------------------------ Diagramm
st.subheader("Woraus besteht der Einstandspreis?")
st.plotly_chart(diagramme.kostenaufbau(kalkulationen), width="stretch")

for k in kalkulationen:
    if k.einfuhrumsatzsteuer > 0:
        st.write(
            f"**Vorübergehend gebundenes Geld bei {k.angebot.lieferant}: "
            f"{f.euro(k.einfuhrumsatzsteuer)} Einfuhrumsatzsteuer.** Nicht im Einstandspreis "
            f"enthalten, weil sie bei Vorsteuerabzug zurückkommt."
        )

# --------------------------------------------------------------- Rechenweg
with st.expander("Rechenweg Schritt für Schritt"):
    st.caption(
        f"Menge {f.zahl(szenario.menge)}, Kurs 1 EUR = {f.zahl(szenario.kurs, 4)} USD, "
        f"Frachtfaktor {f.zahl(szenario.frachtfaktor, 1)}. "
        f"Gerechnet wird ohne Rundung, gerundet wird nur die Anzeige."
    )
    schritte = [
        ("1. Preis in EUR", "Preis / Kurs (nur bei USD)", "preis_eur", 4),
        ("2. Warenwert", "Preis in EUR × Menge", "warenwert", 2),
        ("3. Skonto-Abzug", "Warenwert × Skonto", "skonto_abzug", 2),
        ("4. Importfracht", "(fix + je Stück × Menge) × Frachtfaktor, nur außerhalb der EU", "importfracht", 2),
        ("5. Zollwert", "Warenwert − Skonto-Abzug + Importfracht", "zollwert", 2),
        ("6. Zoll", "Zollwert × Zollsatz, nur außerhalb der EU", "zoll", 2),
        ("   + Lieferung & Abwicklung", "fixer Betrag je Bestellung", "lieferung_abwicklung", 2),
        ("7. Gesamtkosten", "Zollwert + Zoll + Lieferung & Abwicklung", "gesamtkosten", 2),
        ("8. Einstandspreis", "Gesamtkosten / Menge", "einstandspreis", 4),
        ("Info: Einfuhrumsatzsteuer", "19 % × Gesamtkosten, nicht im Einstandspreis", "einfuhrumsatzsteuer", 2),
    ]
    st.dataframe(
        pd.DataFrame([
            {"Schritt": schritt, "Formel": formel}
            | {k.angebot.lieferant: f.euro(getattr(k, feld), stellen) for k in kalkulationen}
            for schritt, formel, feld, stellen in schritte
        ]),
        hide_index=True, width="stretch",
    )

# ------------------------------------------------------------------- Export
if nutzwerte is not None:
    st.download_button(
        "Bericht als Excel-Datei herunterladen",
        export_excel.bericht(
            szenario.artikel, szenario.menge, szenario.kurs, szenario.frachtfaktor,
            szenario.angebote, gewichte,
        ),
        file_name=f"Lieferantenvergleich_{szenario.artikel_id}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        help="Mit Formeln: Wenn Sie in Excel die Menge ändern, rechnet die Datei neu.",
    )
