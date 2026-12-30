"""Seite Übersicht: Wie steht der Einkauf da und wo lohnt sich ein genauer Blick?"""

import streamlit as st

from src import auswertung, datenbank, demo, gestaltung, oberflaeche
from src import format_de as f
from src import kalkulation as kalk
from src.gestaltung import Spalte

with datenbank.verbindung() as conn:
    werte = oberflaeche.eingaben("Übersicht")
    artikel = oberflaeche.artikelnamen(conn)
    angebote = {i: datenbank.angebote_laden(conn, i) for i in artikel}
    farben = oberflaeche.lieferanten_farben(conn)
    bestellungen = datenbank.abfrage(conn, "tabelle_bestellungen")
    ohne_filter = datenbank.bestellfilter()
    kennzahlen = datenbank.abfrage(conn, "kennzahlen", ohne_filter).iloc[0]
    volumen = datenbank.abfrage(conn, "einkaufsvolumen_lieferant", ohne_filter)
    verzug = datenbank.abfrage(conn, "lieferverzug_lieferant", ohne_filter)
    reklamation = datenbank.abfrage(conn, "reklamationsquote_lieferant", ohne_filter)

gestaltung.kopf("Übersicht", f"Annahmen: {werte.text()}")
if not artikel:
    gestaltung.leer("Noch keine Daten vorhanden", "Legen Sie auf der Seite „Daten“ Lieferanten, Artikel und "
                                                  "Angebote an oder laden Sie dort die Demodaten.")
    st.stop()

# --------------------------------------------------------------- Einführung

def beispiel_einstellen(artikel_id: str) -> None:
    """on_click der drei Knöpfe: stellt das Basisszenario ein, damit die Zahlen zum Text passen."""
    oberflaeche.szenario_uebernehmen(artikel_id, kalk.BASIS_MENGE, kalk.BASIS_KURS, kalk.BASIS_FRACHTFAKTOR)
    auswahl = list(artikel)[:3]
    oberflaeche.zustand_setzen("sammel_artikel", auswahl)
    for i in auswahl:
        oberflaeche.zustand_setzen(f"sammel_menge_{i}", str(kalk.BASIS_MENGE))


# In der Demo ist die Einführung zuerst offen. Danach bleibt sie, wie der Nutzer sie verlässt.
offen = oberflaeche.merken("einfuehrung", demo.aktiv())
with st.expander("Kurze Einführung in drei Schritten", key=offen, on_change="rerun"):
    falle = kalk.preisfalle(angebote, kalk.BASIS_MENGE, kalk.BASIS_KURS, kalk.BASIS_FRACHTFAKTOR)
    beispiel = falle[0] if falle else next((i for i in artikel if angebote[i]), next(iter(artikel)))
    schritte = [
        ("1. Der Angebotspreis täuscht",
         auswertung.preisfalle_text(artikel[beispiel], falle[1], falle[2]) if falle else
         "Erst mit Fracht, Zoll, Skonto und Abwicklung zeigt sich, welcher Lieferant wirklich am günstigsten ist.",
         "Im Vergleich ansehen", "seiten/vergleich.py"),
        ("2. Ab wann ändert sich das?",
         "Fixkosten verteilen sich bei großen Bestellungen auf mehr Stücke. „Szenarien“ zeigt, bei welcher Menge, "
         "welchem Dollarkurs und welcher Fracht ein anderer Lieferant günstiger wird.",
         "Szenarien ansehen", "seiten/szenarien.py"),
        ("3. Mehrere Artikel zusammen bestellen",
         "Importfracht und Abwicklung fallen je Lieferant nur einmal an. „Sammelbestellung“ findet die günstigste "
         "Verteilung auf die Lieferanten.",
         "Sammelbestellung ansehen", "seiten/sammelbestellung.py"),
    ]
    for spalte, (titel, text, knopf, ziel) in zip(st.columns(3), schritte):
        with spalte:
            gestaltung.schritt(titel, text)
            if st.button(knopf, on_click=beispiel_einstellen, args=(beispiel,), width="stretch"):
                st.switch_page(ziel)
    st.caption(f"Die Knöpfe stellen links das Beispiel ein: {f.zahl(kalk.BASIS_MENGE)} Stück, "
               f"Kurs {f.kurs(kalk.BASIS_KURS)}, Frachtfaktor {f.zahl(kalk.BASIS_FRACHTFAKTOR, 1)}.")

# ------------------------------------------------------------------- Antwort
kalkulationen = {i: oberflaeche.kalkulieren(angebote[i], werte) for i in artikel}
guenstigste = {i: kalk.guenstigste(k) for i, k in kalkulationen.items()}
einsparung = auswertung.einsparpotenzial(bestellungen, angebote, werte.kurs, werte.frachtfaktor)
gestaltung.antwort(auswertung.einsparung_titel(einsparung)
                   or auswertung.artikel_ueberblick(list(guenstigste.values())))

if not bestellungen.empty:
    gestaltung.kennzahlen([
        ("Einkaufsvolumen", f.euro(kennzahlen["volumen_eur"], 0),
         f"{f.datum(kennzahlen['von'])} bis {f.datum(kennzahlen['bis'])}"),
        ("Bestellungen", f.zahl(kennzahlen["bestellungen"]), f"bei {f.anzahl(len(volumen), 'Lieferant', 'Lieferanten')}"),
        ("Lieferverzug", f"{f.zahl(kennzahlen['verzug_durchschnitt'], 1)} Tage", "Durchschnitt je Bestellung"),
        ("Reklamationsquote", f.prozent(kennzahlen["reklamationsquote"]), "der gelieferten Stücke"),
    ])

# --------------------------------------------------------------- Je Artikel
gestaltung.abschnitt("Bester Lieferant je Artikel")
gewichte = oberflaeche.aktuelle_gewichte()
zeilen, marken = [], []
for i, name in artikel.items():
    beste, reihe = guenstigste[i], kalk.rangfolge(kalkulationen[i])
    if not beste:
        zeilen.append([name, "kein Angebot" if not angebote[i] else "keiner lieferbar", "–", "–", "–"])
        marken.append("transparent")
        continue
    if len(beste) > 1:
        vorsprung = "gleich günstig"
    elif len(reihe) == 1:
        vorsprung = "einziger Anbieter"
    else:
        vorsprung = f.prozent(kalk.abstand_in_prozent(reihe[0].einstandspreis, reihe[1].einstandspreis))
    nutzwert = "–"
    if kalk.gewichte_gueltig(gewichte):
        bester = kalk.bester_nutzwert(kalk.nutzwertanalyse(kalkulationen[i], gewichte))
        nutzwert = f"{bester.kalkulation.angebot.lieferant} ({f.zahl(bester.gesamt, 2)})"
    zeilen.append([name, auswertung.namen(k.angebot for k in beste), f.euro(beste[0].einstandspreis),
                   vorsprung, nutzwert])
    marken.append(farben[beste[0].angebot.lieferant_id])

gestaltung.tabelle(
    [Spalte("Artikel"), Spalte("Günstigster Lieferant"), Spalte("Einstandspreis", True, "Einstandspreis"),
     Spalte("Vorsprung zum Zweiten", True, neben=True),
     Spalte("Höchster Nutzwert", begriff="Nutzwert", neben=True)],
    zeilen, farben=marken, farbspalte=1, sortierbar=True,
)

# ------------------------------------------------------------------ Aussagen
gestaltung.abschnitt("Das fällt in den Bestellungen auf")
if bestellungen.empty:
    gestaltung.leer("Noch keine Bestellungen", "Importieren Sie auf der Seite „Daten“ Ihre Bestellhistorie, dann "
                                               "erscheinen hier Kennzahlen und Auffälligkeiten.")
    st.stop()
gestaltung.liste([satz for satz in (
    auswertung.konzentration(volumen),
    auswertung.einsparung_text(einsparung),
    auswertung.zuverlaessigkeit(verzug, reklamation),
) if satz])
with st.expander("So werden die Einsparungen berechnet"):
    st.write(
        "Jede bisherige Bestellung wird mit derselben Menge noch einmal gerechnet: beim tatsächlichen Lieferanten "
        "und beim günstigsten, der die Menge liefern kann. Beide Seiten verwenden die heutigen Angebote und die "
        "Annahmen links. Lieferzeit und Qualität sind nicht berücksichtigt."
    )
gestaltung.begriffe("Einstandspreis", "Nutzwert", "Lieferverzug", "Reklamationsquote")
