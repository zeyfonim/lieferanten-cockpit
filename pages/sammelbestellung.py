"""Seite Sammelbestellung: Wer liefert was, wenn wir mehrere Artikel zusammen bestellen?"""

import streamlit as st

from src import auswertung, datenbank, export_excel, gestaltung, oberflaeche, sammelbericht
from src import format_de as f
from src import kalkulation as kalk
from src import sammelbestellung as sammel
from src.gestaltung import Spalte

TITEL = "Sammelbestellung"

with datenbank.verbindung() as conn:
    werte = oberflaeche.eingaben(TITEL, mit_menge=False)
    artikel = oberflaeche.artikelnamen(conn)
    alle_angebote = {i: datenbank.angebote_laden(conn, i) for i in artikel}
    farben = oberflaeche.lieferanten_farben(conn)
    verzug, reklamation = (datenbank.abfrage(conn, name, datenbank.bestellfilter())
                           for name in ("lieferverzug_lieferant", "reklamationsquote_lieferant"))

gestaltung.kopf(TITEL, f"Annahmen: {werte.text()}")
if not artikel:
    gestaltung.leer("Noch keine Artikel", "Legen Sie auf der Seite „Daten“ Lieferanten, Artikel und "
                                          "Angebote an oder laden Sie dort die Demodaten.")
    st.stop()

# Die Antwort steht oben, die Eingaben folgen darunter.
antwort = st.container()

# ------------------------------------------------------------------ Eingaben
gestaltung.abschnitt("Was möchten Sie bestellen?")
gewaehlt = st.multiselect(
    "Artikel", list(artikel), format_func=artikel.get, placeholder="Artikel wählen", wrap=True,
    key=oberflaeche.merken("sammel_artikel", list(artikel)[:3], erlaubt=artikel),
)
mengen = {}
for beginn in range(0, len(gewaehlt), 3):
    for spalte, i in zip(st.columns(3), gewaehlt[beginn:beginn + 3]):
        with spalte:
            text = st.text_input(f"Menge {artikel[i]}", key=oberflaeche.merken(f"sammel_menge_{i}", str(kalk.BASIS_MENGE)))
            mengen[i] = oberflaeche.lesen(f.ganzzahl_lesen, text, (1, oberflaeche.MAX_MENGE), "Die Menge", 0)


def abbrechen(titel: str, hinweis: str) -> None:
    with antwort:
        gestaltung.leer(titel, hinweis)
    st.stop()


if not gewaehlt:
    abbrechen("Noch kein Artikel gewählt", "Wählen Sie unten mindestens einen Artikel.")
if None in mengen.values():
    abbrechen("Eingabe prüfen", "Bitte korrigieren Sie unten das rot markierte Feld.")

angebote = {i: alle_angebote[i] for i in gewaehlt}
fehlende = [i for i, a in sammel.lieferbare(angebote, mengen).items() if not a]
if fehlende:
    gruende = [
        f"{artikel[i]}: " + (f"kleinste Mindestmenge {f.zahl(min(a.mindestmenge for a in angebote[i]))} Stück"
                             if angebote[i] else "kein Angebot")
        for i in fehlende
    ]
    abbrechen("Diese Bestellung kann niemand vollständig liefern", f"{'; '.join(gruende)}.")
varianten = sammel.anzahl_varianten(angebote, mengen)
if varianten > sammel.MAX_VARIANTEN:
    abbrechen(
        "Zu viele Möglichkeiten für ein genaues Ergebnis",
        f"Für diese Auswahl gibt es {f.zahl(varianten)} Verteilungen, geprüft werden höchstens "
        f"{f.zahl(sammel.MAX_VARIANTEN)}. Bitte nehmen Sie unten Artikel aus der Liste.",
    )

# ------------------------------------------------------------------- Antwort
beste = sammel.beste_verteilung(angebote, mengen, werte.kurs, werte.frachtfaktor)
einzelne = sammel.einzeln(angebote, mengen, werte.kurs, werte.frachtfaktor)
summe_einzeln = sum(k.gesamtkosten for k in einzelne.values())
alternativen = sammel.alles_bei_einem(angebote, mengen, werte.kurs, werte.frachtfaktor)
zuverlaessigkeit = auswertung.sammel_zuverlaessigkeit(beste, verzug, reklamation)
with antwort:
    gestaltung.antwort(
        auswertung.sammel_titel(beste, summe_einzeln, artikel),
        f"Geprüft: {f.anzahl(varianten, 'mögliche Verteilung', 'mögliche Verteilungen')}."
        + (" Weitere Verteilungen kosten genauso viel." if beste.gleich_gute else ""),
    )
    gestaltung.tabelle(
        [Spalte("Lieferant"), Spalte("Lieferzeit", True), Spalte("Verzug im Schnitt", True, "Lieferverzug"),
         Spalte("Reklama\u00adtionen", True, "Reklamationsquote")],
        zuverlaessigkeit, farben=[farben[lf.lieferant_id] for lf in beste.lieferungen],
    )
    st.caption(auswertung.SAMMEL_ZUVERLAESSIGKEIT)

# ----------------------------------------------------------------- Vergleich
gestaltung.abschnitt("Varianten im Vergleich")
zeilen = auswertung.sammel_vergleich(beste, summe_einzeln, alternativen)
gestaltung.tabelle(
    [Spalte("Variante"), Spalte("Gesamtkosten", True), Spalte("Mehrkosten", True)],
    [list(zeile[:3]) for zeile in zeilen],
    farben=[farben.get(zeile[3], "transparent") for zeile in zeilen], wichtig=0,
)
unmoeglich = [f"{e.lieferant}: {auswertung.sammel_unmoeglich(e, artikel)}." for e in alternativen if not e.verteilung]
if unmoeglich:
    st.caption("Nicht möglich, weil etwas fehlt. " + " ".join(unmoeglich))

# ---------------------------------------------------------------- Verteilung
gestaltung.abschnitt("Beste Verteilung")
positionen = [(lf, p) for lf in beste.lieferungen for p in lf.positionen]
gestaltung.tabelle(
    [Spalte("Artikel"), Spalte("Lieferant"), Spalte("Menge", True), Spalte("Angebot", True, neben=True),
     Spalte("Ware nach Skonto", True, neben=True), Spalte("Importfracht", True, neben=True),
     Spalte("Zoll", True, neben=True)],
    [
        [artikel[p.artikel_id], lf.lieferant, f.zahl(p.kalkulation.menge), auswertung.angebotspreis(p.kalkulation),
         f.euro(p.ware), f.euro(p.kalkulation.importfracht), f.euro(p.kalkulation.zoll)]
        for lf, p in positionen
    ],
    farben=[farben[lf.lieferant_id] for lf, _ in positionen], farbspalte=1,
)
gestaltung.abschnitt("Kosten je Lieferant")
gestaltung.tabelle(
    [Spalte("Lieferant"), Spalte("Ware nach Skonto", True, neben=True), Spalte("Importfracht", True, neben=True),
     Spalte("Zoll", True, neben=True), Spalte("Lieferung & Abwicklung", True, neben=True), Spalte("Gesamtkosten", True)],
    [
        [lf.lieferant, f.euro(lf.ware), f.euro(lf.importfracht), f.euro(lf.zoll), f.euro(lf.abwicklung),
         f.euro(lf.gesamtkosten)]
        for lf in beste.lieferungen
    ],
    farben=[farben[lf.lieferant_id] for lf in beste.lieferungen],
)

# ------------------------------------------------------------------- Export
with st.container(horizontal=True):
    st.download_button(
        "Bericht (PDF)",
        sammelbericht.erstellen(artikel, mengen, werte.kurs, werte.frachtfaktor, beste, summe_einzeln, alternativen,
                                zuverlaessigkeit),
        file_name="Sammelbestellung.pdf", mime="application/pdf", type="primary", on_click="ignore",
    )
    st.download_button(
        "Bericht (Excel)",
        export_excel.sammelbericht(artikel, werte.kurs, werte.frachtfaktor, beste, einzelne, alternativen),
        file_name="Sammelbestellung.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", on_click="ignore",
        help="Mit Formeln: Kurs und Frachtfaktor lassen sich in Excel ändern.",
    )

# ------------------------------------------------------------------- Details
with st.expander("Jeder Artikel einzeln bestellt"):
    gestaltung.tabelle(
        [Spalte("Artikel"), Spalte("Günstigster Lieferant"), Spalte("Gesamtkosten", True)],
        [[artikel[i], k.angebot.lieferant, f.euro(k.gesamtkosten)] for i, k in einzelne.items()]
        + [["Summe", "", f.euro(summe_einzeln)]],
        farben=[farben[k.angebot.lieferant_id] for k in einzelne.values()] + ["transparent"], farbspalte=1,
        wichtig=len(einzelne),
    )
with st.expander("So wird gerechnet"):
    gestaltung.liste(auswertung.SAMMEL_REGEL)
gestaltung.begriffe("Sammelbestellung", "Skonto", "Mindestmenge", "Staffelpreis", "Frachtfaktor",
                    "Lieferverzug", "Reklamationsquote")
