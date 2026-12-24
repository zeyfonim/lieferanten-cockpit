"""Seite Vergleich: Bei wem sollen wir diesen Artikel in dieser Menge kaufen?"""

import streamlit as st

from src import auswertung, datenbank, diagramme, entscheidungsvorlage, export_excel, gestaltung, oberflaeche
from src import format_de as f
from src import kalkulation as kalk
from src.gestaltung import Spalte, Zelle

with datenbank.verbindung() as conn:
    szenario = oberflaeche.szenario_waehlen(conn, "Lieferantenvergleich")
    filter_artikel = datenbank.bestellfilter(artikel=[szenario.artikel_id])
    verzug = datenbank.abfrage(conn, "lieferverzug_lieferant", filter_artikel)
    reklamation = datenbank.abfrage(conn, "reklamationsquote_lieferant", filter_artikel)
    volumen = datenbank.abfrage(conn, "einkaufsvolumen_lieferant", filter_artikel)

kalkulationen = szenario.kalkulationen()
gewichte = oberflaeche.aktuelle_gewichte()
gewichte_ok = kalk.gewichte_gueltig(gewichte)
nutzwerte = kalk.nutzwertanalyse(kalkulationen, gewichte) if gewichte_ok else []
reihe = kalk.rangfolge(kalkulationen)

# ---------------------------------------------------------------- Empfehlung
if reihe:
    gestaltung.antwort(
        auswertung.empfehlung(kalkulationen),
        auswertung.mehr_bestellen_text(szenario.angebote, szenario.menge, szenario.kurs, szenario.frachtfaktor),
        *auswertung.mindestmenge_hinweise(kalkulationen),
        auswertung.nutzwert_hinweis(kalkulationen, nutzwerte),
    )
else:
    oberflaeche.keiner_liefert(szenario.angebote)
if not gewichte_ok:
    st.warning("Kein Nutzwert: Die Gewichte auf der Seite Nutzwertanalyse ergeben nicht 100 %.")

# ------------------------------------------------------------------- Tabelle
punkte = {n.kalkulation.angebot.lieferant_id: f.zahl(n.gesamt, 2) for n in nutzwerte}
# Lieferbare zuerst, vom günstigsten zum teuersten, danach die nicht lieferbaren
sortiert = reihe + sorted((k for k in kalkulationen if not k.lieferbar), key=lambda k: k.einstandspreis)
stellen = f.stellen([k.einstandspreis for k in sortiert])


def angebotspreis(k: kalk.Kalkulation) -> str | Zelle:
    text = f"{f.zahl(kalk.angebotspreis(k.angebot, k.menge), 2)} {k.angebot.waehrung}"
    stufe = kalk.gueltige_staffel(k.angebot, k.menge)
    if stufe is None:
        return text
    return Zelle(text, f"Staffelpreis ab {f.zahl(stufe[0])} Stück. Grundpreis: "
                       f"{f.zahl(k.angebot.preis, 2)} {k.angebot.waehrung}")


gestaltung.tabelle(
    [
        Spalte("Lieferant"), Spalte("Angebot", True), Spalte("Einstandspreis", True, "Einstandspreis"),
        Spalte("Gesamtkosten", True), Spalte("Nutzwert", True, "Nutzwert"), Spalte("Lieferzeit (Tage)", True),
        Spalte("Mindestmenge", True, "Mindestmenge"),
    ],
    [
        [
            k.angebot.lieferant + ("" if k.lieferbar else " (nicht lieferbar)"),
            angebotspreis(k),
            f.euro(k.einstandspreis, stellen), f.euro(k.gesamtkosten), punkte.get(k.angebot.lieferant_id, "–"),
            f.zahl(k.angebot.lieferzeit_tage), f.zahl(k.angebot.mindestmenge),
        ]
        for k in sortiert
    ],
    farben=[szenario.farben[k.angebot.lieferant_id] for k in sortiert],
    wichtig=0 if reihe else None,
)

if oberflaeche.staffel_text(szenario.angebote):
    st.caption(oberflaeche.staffel_text(szenario.angebote))

# ------------------------------------------------------------------- Export
if reihe and nutzwerte:
    with st.container(horizontal=True):
        st.download_button(
            "Entscheidungsvorlage (PDF)",
            entscheidungsvorlage.erstellen(
                szenario.artikel, szenario.menge, szenario.kurs, szenario.frachtfaktor,
                kalkulationen, nutzwerte, gewichte,
                auswertung.risiken(kalkulationen, nutzwerte, verzug, reklamation, volumen,
                                   szenario.kurs, szenario.frachtfaktor),
            ),
            file_name=f"Entscheidungsvorlage_{szenario.artikel_id}.pdf", mime="application/pdf",
            type="primary", on_click="ignore", help="Eine Seite für die Geschäftsführung.",
        )
        st.download_button(
            "Bericht (Excel)",
            export_excel.bericht(
                szenario.artikel, szenario.menge, szenario.kurs, szenario.frachtfaktor,
                szenario.angebote, gewichte,
            ),
            file_name=f"Lieferantenvergleich_{szenario.artikel_id}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", on_click="ignore",
            help="Mit Formeln: Wenn Sie in Excel die Menge ändern, rechnet die Datei neu.",
        )

# ------------------------------------------------------------------ Diagramm
gestaltung.abschnitt(auswertung.kostenaufbau_titel(kalkulationen))
st.plotly_chart(diagramme.kostenaufbau(sortiert), width="stretch", config=diagramme.EINSTELLUNGEN)

# ------------------------------------------------------------------- Details
importe = [k for k in sortiert if k.einfuhrumsatzsteuer > 0]
if importe:
    with st.expander("Gebundenes Geld durch Einfuhrumsatzsteuer"):
        gestaltung.liste([
            f"{k.angebot.lieferant}: {f.euro(k.einfuhrumsatzsteuer)} müssen Sie bei der Einfuhr vorstrecken."
            for k in importe
        ])
        st.caption("Nicht im Einstandspreis enthalten, weil die Steuer bei Vorsteuerabzug zurückkommt.")

with st.expander("Rechenweg Schritt für Schritt"):
    schritte = [
        ("1. Preis in EUR", "Angebotspreis oder Staffelpreis / Kurs (nur bei USD)", "preis_eur", 4),
        ("2. Warenwert", "Preis in EUR × Menge", "warenwert", 2),
        ("3. Skonto-Abzug", "Warenwert × Skonto", "skonto_abzug", 2),
        ("4. Importfracht", "(fix + je Stück × Menge) × Frachtfaktor, nur außerhalb der EU", "importfracht", 2),
        ("5. Zollwert", "Warenwert − Skonto-Abzug + Importfracht", "zollwert", 2),
        ("6. Zoll", "Zollwert × Zollsatz, nur außerhalb der EU", "zoll", 2),
        ("7. Lieferung & Abwicklung", "fixer Betrag je Bestellung", "lieferung_abwicklung", 2),
        ("8. Gesamtkosten", "Zollwert + Zoll + Lieferung & Abwicklung", "gesamtkosten", 2),
        ("9. Einstandspreis", "Gesamtkosten / Menge", "einstandspreis", 4),
        ("Info: Einfuhrumsatzsteuer", "19 % × Gesamtkosten, nicht im Einstandspreis", "einfuhrumsatzsteuer", 2),
    ]
    gestaltung.tabelle(
        [Spalte("Schritt"), Spalte("Formel")] + [Spalte(k.angebot.lieferant, True) for k in kalkulationen],
        [
            [schritt, formel] + [f.euro(getattr(k, feld), genauigkeit) for k in kalkulationen]
            for schritt, formel, feld, genauigkeit in schritte
        ],
        wichtig=8,
    )
    st.caption("Gerechnet wird ohne Rundung, gerundet wird nur die Anzeige.")

gestaltung.begriffe("Einstandspreis", "Skonto", "Zollwert", "Mindestmenge", "Staffelpreis", "Nutzwert", "Einfuhrumsatzsteuer")
