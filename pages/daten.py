"""Seite Daten: ansehen, suchen, anlegen, ändern, löschen, importieren, sichern."""

from datetime import date

import streamlit as st

from src import datenbank, export_excel, gestaltung, import_excel, oberflaeche, pflege, sicherung
from src import format_de as f
from src.gestaltung import Spalte
from src.import_excel import TABELLEN

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
TITEL = {"lieferanten": "Lieferanten", "artikel": "Artikel", "angebote": "Angebote",
         "staffelpreise": "Staffelpreise", "bestellungen": "Bestellungen"}
EINZAHL = {"lieferanten": "Lieferant", "artikel": "Artikel", "angebote": "Angebot", "staffelpreise": "Staffelpreis",
           "bestellungen": "Bestellung"}
ZEILEN_JE_SEITE = 25
# Auf dem Telefon zuerst sichtbar, der Rest nach einem Klick unter der Tabelle
HAUPTSPALTEN = {"name", "land", "lieferzeit_tage", "zollsatz", "lieferant_id", "artikel_id", "angebot_id",
                "preis", "waehrung", "ab_menge", "bestelldatum", "menge"}
TABELLEN_ART = {name: spalte.art for spalten in TABELLEN.values() for name, spalte in spalten.items()}
NEU = "__neu__"
STARTWERTE = {"ist_eu": 1, "waehrung": "EUR", "skonto": 0, "zollsatz": 0, "importfracht_fix": 0,
              "importfracht_je_stueck": 0, "lieferung_abwicklung_fix": 0, "mindestmenge": 1,
              "verzug_tage": 0, "reklamation_stueck": 0, "bestelldatum": f.heute().isoformat()}
HINWEISE = {
    "skonto": gestaltung.GLOSSAR["Skonto"] + " Ohne Skonto: 0.",
    "zollsatz": "Wird nur bei Lieferanten außerhalb der EU berechnet. Zum Beispiel 4 für 4 %.",
    "mindestmenge": gestaltung.GLOSSAR["Mindestmenge"],
    "ab_menge": "Ab dieser Bestellmenge gilt der neue Preis, und zwar für die ganze Bestellung.",
    "stueckpreis_eur": "Bezahlter Preis je Stück in Euro, ohne Fracht und Zoll.",
    "verzug_tage": gestaltung.GLOSSAR["Lieferverzug"] + " Pünktlich: 0.",
    "importfracht_fix": "Fester Betrag je Bestellung. Zählt nur bei Lieferanten außerhalb der EU.",
    "importfracht_je_stueck": "Zählt nur bei Lieferanten außerhalb der EU.",
    "lieferung_abwicklung_fix": "Fester Betrag je Bestellung, zum Beispiel Lieferung und Papiere.",
    "punkte_lieferzeit": "0 bis 10, mehr ist besser.", "punkte_qualitaet": "0 bis 10, mehr ist besser.",
    "punkte_risiko": "0 bis 10. Mehr Punkte bedeuten weniger Risiko.",
}


def zelle(wert, name: str, namen: dict[str, dict[str, str]]) -> str:
    """Ein Datenbankwert, wie er in der Tabelle steht. Verweise erscheinen als Name."""
    art = TABELLEN_ART[name]
    if name in namen:
        return namen[name].get(wert, wert)
    if art == "ja_nein":
        return "ja" if wert else "nein"
    if art == "datum":
        return f.datum(wert)
    if art == "ganzzahl":
        return f.zahl(wert)
    if art != "zahl":
        return wert
    if name in pflege.PROZENT_SPALTEN:
        return f.zahl(wert * 100, 1)
    return f.zahl(wert, 1 if name.startswith("punkte_") else 2)


def spalten_der(tabelle: str) -> list[str]:
    # Bei Lieferanten, Artikeln und Angeboten stehen Namen vorn, die ID ist nur im Formular wichtig.
    ohne_id = tabelle in ("lieferanten", "artikel", "angebote")
    return [s for s in TABELLEN[tabelle] if not ohne_id or s not in pflege.schluessel(tabelle)]


def kopfspalte(name: str) -> Spalte:
    return Spalte(pflege.BEZEICHNUNG[name], TABELLEN_ART[name] in ("zahl", "ganzzahl"), neben=name not in HAUPTSPALTEN)


def tabelle_anzeigen(tabelle: str, zeilen: list[dict], namen: dict[str, dict[str, str]]) -> None:
    spalten = spalten_der(tabelle)
    # Die drei Punktzahlen teilen sich eine Spalte, sonst passt die Tabelle nicht in schmale Fenster.
    punkte = [s for s in spalten if s.startswith("punkte_")]
    einzeln = [s for s in spalten if s not in punkte]
    gestaltung.tabelle(
        [kopfspalte(s) for s in einzeln]
        + ([Spalte("Punkte Lieferzeit / Qualität / Risiko", True, neben=True)] if punkte else []),
        [
            [zelle(z[s], s, namen) for s in einzeln]
            + ([" / ".join(zelle(z[s], s, namen) for s in punkte)] if punkte else [])
            for z in zeilen
        ],
        sortierbar=True,
    )


def filter_anzeigen(tabelle: str, zeilen: list[dict], namen: dict[str, dict[str, str]]) -> list[dict]:
    """Suche und Filter über der Tabelle. Rückgabe: die passenden Zeilen."""
    felder = ["suche"] + [s for s in ("lieferant_id", "artikel_id") if s in TABELLEN[tabelle]]
    mit_datum = tabelle == "bestellungen"
    platz = iter(st.columns([5] * len(felder) + [6] * 2 * mit_datum))
    suche = next(platz).text_input("Suche", key=oberflaeche.merken(f"suche_{tabelle}", ""), max_chars=80,
                                   placeholder="Name, ID, Land …" if tabelle == "lieferanten" else "Text oder Zahl")
    auswahl = {}
    for spalte, alle in (("lieferant_id", "Alle Lieferanten"), ("artikel_id", "Alle Artikel")):
        if spalte in felder:
            auswahl[spalte] = next(platz).multiselect(
                pflege.BEZEICHNUNG[spalte], list(namen[spalte]), format_func=namen[spalte].get, placeholder=alle,
                wrap=True, key=oberflaeche.merken(f"daten_{tabelle}_{spalte}", [], erlaubt=namen[spalte]),
            )
    von, bis = (
        next(platz).date_input(titel, format="DD.MM.YYYY", key=oberflaeche.merken(f"daten_{titel}", None),
                               min_value=date(1990, 1, 1), max_value=date(2100, 12, 31))
        if mit_datum else None for titel in ("Von", "Bis")
    )
    if von and bis and von > bis:
        st.error("Das Datum „Von“ liegt nach dem Datum „Bis“. Bitte korrigieren Sie den Zeitraum.")
        return []
    return pflege.filtern(
        zeilen, suche, lambda z: " ".join(str(zelle(z[s], s, namen)) for s in TABELLEN[tabelle]),
        auswahl.get("lieferant_id"), auswahl.get("artikel_id"),
        von.isoformat() if von else None, bis.isoformat() if bis else None,
    )


def bestellungen_anzeigen(zeilen: list[dict], namen: dict[str, dict[str, str]]) -> list[dict]:
    """Bestellungen seitenweise. Ein Klick auf den Kopf sortiert alle, nicht nur diese Seite."""
    spalten = spalten_der("bestellungen")
    nach, absteigend = st.session_state.get("wert_sortierung", ("bestelldatum", True))
    zeilen = sorted(zeilen, key=lambda z: namen[nach][z[nach]].lower() if nach in namen else z[nach], reverse=absteigend)
    seiten = max(1, -(-len(zeilen) // ZEILEN_JE_SEITE))
    # Andere Auswahl oder Sortierung: wieder auf Seite 1
    ort = f"{len(zeilen)}_{nach}_{absteigend}"
    nummer = st.session_state.get(f"seite_{ort}", 1)
    sichtbar = zeilen[(nummer - 1) * ZEILEN_JE_SEITE: nummer * ZEILEN_JE_SEITE]
    klick = gestaltung.tabelle_mit_seiten(
        [kopfspalte(s) for s in spalten],
        [[zelle(z[s], s, namen) for s in spalten] for z in sichtbar],
        (spalten.index(nach), absteigend), key="tabelle_bestellungen",
    )
    if klick is not None:
        # Erster Klick auf eine Spalte: aufsteigend, noch einmal: umgekehrt
        st.session_state["wert_sortierung"] = (spalten[klick], spalten[klick] == nach and not absteigend)
        st.rerun()
    links, rechts = st.columns([1, 3], vertical_alignment="bottom")
    if seiten > 1:
        links.number_input(f"Seite (1 bis {f.zahl(seiten)})", 1, seiten, key=f"seite_{ort}")
    rechts.caption(f"{f.anzahl(len(zeilen), 'Bestellung', 'Bestellungen')} gefunden. Klick auf eine Spalte sortiert alle.")
    return sichtbar


def fertig(meldung: str) -> None:
    """Merkt sich die Meldung, leert Formular und Upload-Feld und lädt die Seite neu."""
    st.session_state["daten_meldung"] = meldung
    st.session_state["daten_runde"] = st.session_state.get("daten_runde", 0) + 1
    st.rerun()


def zeilentitel(tabelle: str, id_wert: str, zeile: dict, namen: dict[str, dict[str, str]]) -> str:
    """So heißt ein Datensatz in der Auswahlliste und beim Löschen."""
    if tabelle == "angebote":
        return f"{namen['lieferant_id'][zeile['lieferant_id']]}, {namen['artikel_id'][zeile['artikel_id']]}"
    if tabelle == "staffelpreise":
        return f"{namen['angebot_id'][zeile['angebot_id']]}, ab {f.zahl(zeile['ab_menge'])} Stück"
    if tabelle == "bestellungen":
        return (f"{id_wert}: {f.datum(zeile['bestelldatum'])}, {namen['lieferant_id'][zeile['lieferant_id']]}, "
                f"{namen['artikel_id'][zeile['artikel_id']]}, {f.zahl(zeile['menge'])} Stück")
    return zeile["name"]


def eingabefeld(platz, tabelle: str, name: str, wert, key: str, namen: dict[str, dict[str, str]]):
    """Das passende Feld zu einer Spalte: Auswahl, Datum oder Text. Rückgabe: die Eingabe."""
    ist_id = tabelle in pflege.ID_BEZEICHNUNG and name in pflege.schluessel(tabelle)
    titel = pflege.ID_BEZEICHNUNG[tabelle] if ist_id else pflege.BEZEICHNUNG[name]
    hilfe = HINWEISE.get(name)
    optionen = {"ja_nein": {1: "ja", 0: "nein"}, "waehrung": {"EUR": "EUR", "USD": "USD"}}.get(
        TABELLEN_ART[name], None if ist_id else namen.get(name))
    if optionen is not None:
        return platz.selectbox(
            titel, list(optionen), format_func=optionen.get, key=key, help=hilfe,
            index=list(optionen).index(wert) if wert in optionen else None, placeholder="Bitte wählen",
        )
    if TABELLEN_ART[name] == "datum":
        return platz.date_input(titel, date.fromisoformat(wert), format="DD.MM.YYYY", key=key,
                                min_value=date(1990, 1, 1), max_value=date(2100, 12, 31))
    text = "" if wert is None else pflege.eingabetext(name, wert)
    return platz.text_input(titel, text, key=key, help=hilfe, max_chars=80)


def loeschen_anbieten(conn, tabelle: str, id_wert: str, zeile: dict, titel: str, runde: int) -> None:
    """Zeigt vor dem Löschen, was alles mit verschwindet."""
    with st.expander(f"{EINZAHL[tabelle]} löschen"):
        abhaengig = pflege.abhaengige(conn, tabelle, id_wert)
        if abhaengig:
            teile = [f.anzahl(n, *pflege.ANZAHLWORTE[t]) for t, n in abhaengig.items()]
            st.warning(f"Mit „{titel}“ werden auch gelöscht: {', '.join(teile)}.")
        else:
            st.write(f"„{titel}“ wird gelöscht. Es hängen keine anderen Datensätze daran.")
        bestaetigt = st.checkbox("Ja, das alles endgültig löschen", key=f"loeschen_{tabelle}_{id_wert}_{runde}")
        if st.button("Löschen", disabled=not bestaetigt, key=f"knopf_{tabelle}_{id_wert}_{runde}"):
            schluessel = pflege.schluessel(tabelle)
            datenbank.loeschen(conn, tabelle, id_wert if len(schluessel) == 1 else {s: zeile[s] for s in schluessel})
            fertig(f"„{titel}“ gelöscht.")


def formular(
    conn, tabelle: str, zeilen: list[dict], sichtbar: list[dict], namen: dict[str, dict[str, str]], runde: int,
) -> None:
    """Zum Bearbeiten stehen die gerade sichtbaren Zeilen zur Wahl, so bleibt die Liste kurz."""
    schluessel = pflege.schluessel(tabelle)
    je_id = {pflege.kennung(tabelle, z): z for z in sichtbar}

    gestaltung.abschnitt("Anlegen und bearbeiten")
    auswahl = st.selectbox(
        "Was möchten Sie tun?", [NEU, *je_id], key=f"auswahl_{tabelle}_{runde}",
        format_func=lambda i: f"Neu: {EINZAHL[tabelle]} anlegen" if i == NEU else zeilentitel(tabelle, i, je_id[i], namen),
        help="Zur Wahl stehen die Zeilen, die oben in der Tabelle zu sehen sind.",
    )
    neu = auswahl == NEU
    if neu:
        start = STARTWERTE | ({schluessel[0]: pflege.naechste_id(tabelle, [z[schluessel[0]] for z in zeilen])}
                              if tabelle in pflege.KUERZEL else {})
    else:
        start = je_id[auswahl]

    with st.form(f"formular_{tabelle}_{auswahl}_{runde}"):
        eingaben = {} if neu else {s: pflege.eingabetext(s, start[s]) for s in schluessel}
        felder = [s for s in TABELLEN[tabelle] if neu or s not in schluessel]
        for i, name in enumerate(felder):
            if i % 3 == 0:  # je Reihe neue Spalten, sonst stimmt auf dem Telefon die Reihenfolge nicht
                spalten = st.columns(3)
            eingaben[name] = eingabefeld(spalten[i % 3], tabelle, name, start.get(name),
                                         f"feld_{tabelle}_{auswahl}_{name}_{runde}", namen)
        gesendet = st.form_submit_button("Anlegen" if neu else "Änderungen speichern", type="primary")

    if gesendet:
        probleme = pflege.speichern(conn, tabelle, pflege.aus_formular(tabelle, eingaben), neu)
        if probleme:
            st.error("Nicht gespeichert. Bitte korrigieren Sie:")
            gestaltung.liste(probleme)
        else:
            fertig(f"{EINZAHL[tabelle]} {'angelegt' if neu else 'gespeichert'}.")
    if not neu:
        loeschen_anbieten(conn, tabelle, auswahl, start, zeilentitel(tabelle, auswahl, start, namen), runde)


def importieren(conn, runde: int) -> None:
    st.write(
        "Vorlage herunterladen, in Excel bearbeiten und wieder hochladen. **Jede Tabelle in der Datei ersetzt die "
        "gespeicherte Tabelle vollständig.** Tabellen, die in der Datei fehlen, bleiben unverändert."
    )
    st.download_button("Vorlage mit aktuellen Daten herunterladen", export_excel.vorlage(conn),
                       file_name="Importvorlage.xlsx", mime=XLSX, on_click="ignore")
    datei = st.file_uploader("Excel-Datei (.xlsx) oder CSV-Datei, höchstens 10 MB", type=["xlsx", "csv"],
                             key=f"upload_{runde}")
    if datei is None:
        return
    try:
        if datei.name.lower().endswith(".csv"):
            vorschlag = import_excel.lese_csv(datei.getvalue(), "artikel")["artikel"]
            ziel = st.selectbox(
                "Zu welcher Tabelle gehört die CSV-Datei?", list(TITEL), format_func=TITEL.get,
                index=list(TITEL).index(import_excel.passende_tabelle(vorschlag)), key=f"ziel_{datei.file_id}",
            )
            rohdaten = import_excel.lese_csv(datei.getvalue(), ziel)
        else:
            rohdaten = import_excel.lese_excel(datei.getvalue())
    except import_excel.DateiFehler as fehler:
        st.error(str(fehler))
        return

    neue_daten, fehlerliste = import_excel.pruefen(conn, rohdaten)
    if fehlerliste:
        st.error(f"{f.zahl(len(fehlerliste))} Fehler gefunden. Es wurde nichts importiert.")
        gestaltung.tabelle(
            [Spalte("Tabelle"), Spalte("Zeile", True), Spalte("Problem")],
            [[TITEL.get(x.tabelle, x.tabelle), str(x.zeile or "–"), x.meldung] for x in fehlerliste[:50]],
        )
        if len(fehlerliste) > 50:
            st.caption("Angezeigt werden die ersten 50 Fehler.")
        return

    st.write("Prüfung bestanden. Das ändert sich:")
    gestaltung.tabelle(
        [Spalte("Tabelle"), Spalte("Zeilen bisher", True), Spalte("Zeilen neu", True)],
        [[TITEL[t], f.zahl(len(datenbank.abfrage(conn, f"tabelle_{t}"))), f.zahl(len(z))]
         for t, z in neue_daten.items()],
    )
    if st.button("Jetzt importieren", type="primary"):
        datenbank.tabellen_ersetzen(conn, neue_daten)
        inhalt = ", ".join(f"{TITEL[t]}: {f.anzahl(len(z), 'Zeile', 'Zeilen')}" for t, z in neue_daten.items())
        fertig(f"Import abgeschlossen. {inhalt}.")


def sichern(conn, runde: int) -> None:
    st.write("Die Sicherung enthält alle Tabellen mit Staffelpreisen, Bestellungen und gespeicherten Szenarien in "
             "einer Datei. Beim Wiederherstellen ersetzt sie **alle** heutigen Daten.")
    st.download_button("Sicherung herunterladen", sicherung.erstellen(conn), mime="application/json",
                       file_name=f"Lieferanten-Cockpit_Sicherung_{f.heute().isoformat()}.json", on_click="ignore")
    datei = st.file_uploader("Aus einer Sicherung wiederherstellen (.json)", type=["json"], key=f"sicherung_{runde}")
    if datei is None:
        return
    try:
        erstellt, tabellen = sicherung.lesen(datei.getvalue())
    except sicherung.SicherungsFehler as fehler:
        st.error(str(fehler))
        return
    st.write(f"Sicherung vom {f.datum(erstellt)}. Das ändert sich:" if erstellt else "Das ändert sich:")
    titel = TITEL | {"szenarien": "Gespeicherte Szenarien"}
    gestaltung.tabelle(
        [Spalte("Tabelle"), Spalte("Zeilen heute", True), Spalte("Zeilen danach", True)],
        [[titel[t], f.zahl(len(datenbank.abfrage(conn, f"tabelle_{t}"))), f.zahl(len(tabellen[t]))] for t in titel],
    )
    if st.button("Alle Daten durch die Sicherung ersetzen", type="primary"):
        datenbank.tabellen_ersetzen(conn, tabellen)
        fertig("Die Sicherung ist wiederhergestellt.")


gestaltung.kopf("Daten", "Lieferanten, Artikel, Angebote und Bestellungen pflegen, importieren und sichern")
st.sidebar.caption(oberflaeche.DEMO_HINWEIS)
if "daten_meldung" in st.session_state:
    st.success(st.session_state.pop("daten_meldung"))
runde = st.session_state.get("daten_runde", 0)

with datenbank.verbindung() as conn:
    ansicht = st.segmented_control(
        "Bereich", [*TITEL, "import"], format_func=lambda x: TITEL.get(x, "Import & Sicherung"), label_visibility="collapsed",
        key=oberflaeche.merken("ansicht", "lieferanten", erlaubt=[*TITEL, "import"]), required=True,
    )
    lieferanten = datenbank.abfrage(conn, "tabelle_lieferanten").set_index("lieferant_id")["name"].to_dict()
    namen = {"lieferant_id": lieferanten, "artikel_id": oberflaeche.artikelnamen(conn)}
    namen["angebot_id"] = {
        z["angebot_id"]: f"{lieferanten[z['lieferant_id']]}, {namen['artikel_id'][z['artikel_id']]}"
        for z in datenbank.abfrage(conn, "tabelle_angebote").to_dict("records")
    }

    if ansicht == "import":
        gestaltung.abschnitt("Daten importieren")
        importieren(conn, runde)
        gestaltung.abschnitt("Alle Daten sichern")
        sichern(conn, runde)
        gestaltung.abschnitt("Auf Demodaten zurücksetzen")
        with st.popover("Zurücksetzen"):
            st.write("Alle Tabellen werden durch die Demodaten ersetzt. Eigene Daten und gespeicherte Szenarien "
                     "gehen verloren.")
            if st.button("Ja, Demodaten laden"):
                datenbank.demodaten_laden(conn)
                fertig("Die Demodaten sind wiederhergestellt.")
    else:
        zeilen = datenbank.abfrage(conn, f"tabelle_{ansicht}").to_dict("records")
        sichtbar = []
        if not zeilen:
            gestaltung.leer(f"Noch keine {TITEL[ansicht]}", "Legen Sie unten den ersten Datensatz an oder importieren "
                                                            "Sie eine Datei im Bereich „Import & Sicherung“.")
        else:
            gefunden = filter_anzeigen(ansicht, zeilen, namen)
            if not gefunden:
                gestaltung.leer("Nichts gefunden", "Ändern Sie die Suche oder entfernen Sie einen Filter.")
            elif ansicht == "bestellungen":
                sichtbar = bestellungen_anzeigen(gefunden, namen)
            else:
                tabelle_anzeigen(ansicht, gefunden, namen)
                if len(gefunden) < len(zeilen):
                    st.caption(f"{f.zahl(len(gefunden))} von {f.zahl(len(zeilen))} Zeilen")
                sichtbar = gefunden

        if ansicht in ("angebote", "bestellungen") and not (lieferanten and namen["artikel_id"]):
            st.write("Dafür brauchen Sie zuerst einen Lieferanten und einen Artikel.")
        elif ansicht == "staffelpreise" and not namen["angebot_id"]:
            st.write("Für einen Staffelpreis brauchen Sie zuerst ein Angebot.")
        else:
            formular(conn, ansicht, zeilen, sichtbar, namen, runde)
gestaltung.begriffe("Einstandspreis", "Skonto", "Mindestmenge", "Staffelpreis", "Lieferverzug")
