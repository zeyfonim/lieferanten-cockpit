"""Seite Daten: ansehen, anlegen, ändern, löschen, importieren."""

import streamlit as st

from src import datenbank, export_excel, gestaltung, import_excel, oberflaeche, pflege
from src import format_de as f
from src.gestaltung import Spalte
from src.import_excel import TABELLEN

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
TITEL = {"lieferanten": "Lieferanten", "artikel": "Artikel", "angebote": "Angebote",
         "staffelpreise": "Staffelpreise", "bestellungen": "Bestellungen"}
EINZAHL = {"lieferanten": "Lieferant", "artikel": "Artikel", "angebote": "Angebot", "staffelpreise": "Staffelpreis"}
TABELLEN_ART = {name: spalte.art for spalten in TABELLEN.values() for name, spalte in spalten.items()}
NEU = "__neu__"
STARTWERTE = {"ist_eu": 1, "waehrung": "EUR", "skonto": 0, "zollsatz": 0, "importfracht_fix": 0,
              "importfracht_je_stueck": 0, "lieferung_abwicklung_fix": 0, "mindestmenge": 1}
HINWEISE = {
    "skonto": gestaltung.GLOSSAR["Skonto"] + " Ohne Skonto: 0.",
    "zollsatz": "Wird nur bei Lieferanten außerhalb der EU berechnet. Zum Beispiel 4 für 4 %.",
    "mindestmenge": gestaltung.GLOSSAR["Mindestmenge"],
    "ab_menge": "Ab dieser Bestellmenge gilt der neue Preis, und zwar für die ganze Bestellung.",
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


def tabelle_anzeigen(tabelle: str, zeilen: list[dict], namen: dict[str, dict[str, str]]) -> None:
    # Bei Lieferanten, Artikeln und Angeboten stehen Namen vorn, die ID ist nur im Formular wichtig.
    ohne_id = tabelle in ("lieferanten", "artikel", "angebote")
    spalten = [s for s in TABELLEN[tabelle] if not ohne_id or s not in pflege.schluessel(tabelle)]
    # Die drei Punktzahlen teilen sich eine Spalte, sonst passt die Tabelle nicht in schmale Fenster.
    punkte = [s for s in spalten if s.startswith("punkte_")]
    einzeln = [s for s in spalten if s not in punkte]
    gestaltung.tabelle(
        [Spalte(pflege.BEZEICHNUNG[s], TABELLEN_ART[s] in ("zahl", "ganzzahl")) for s in einzeln]
        + ([Spalte("Punkte Lieferzeit / Qualität / Risiko", True)] if punkte else []),
        [
            [zelle(z[s], s, namen) for s in einzeln]
            + ([" / ".join(zelle(z[s], s, namen) for s in punkte)] if punkte else [])
            for z in zeilen
        ],
    )


def fertig(meldung: str) -> None:
    """Merkt sich die Meldung, leert Formular und Upload-Feld und lädt die Seite neu."""
    st.session_state["daten_meldung"] = meldung
    st.session_state["daten_runde"] = st.session_state.get("daten_runde", 0) + 1
    st.rerun()


def formular(conn, tabelle: str, zeilen: list[dict], namen: dict[str, dict[str, str]], runde: int) -> None:
    schluessel = pflege.schluessel(tabelle)
    je_id = {pflege.kennung(tabelle, z): z for z in zeilen}

    def bezeichnung(id_wert: str) -> str:
        if id_wert == NEU:
            return f"Neu: {EINZAHL[tabelle]} anlegen"
        z = je_id[id_wert]
        if tabelle == "angebote":
            return f"{namen['lieferant_id'][z['lieferant_id']]}, {namen['artikel_id'][z['artikel_id']]}"
        if tabelle == "staffelpreise":
            return f"{namen['angebot_id'][z['angebot_id']]}, ab {f.zahl(z['ab_menge'])} Stück"
        return z["name"]

    gestaltung.abschnitt("Anlegen und bearbeiten")
    auswahl = st.selectbox("Was möchten Sie tun?", [NEU, *je_id], format_func=bezeichnung,
                           key=f"auswahl_{tabelle}_{runde}")
    neu = auswahl == NEU
    if neu:
        start = STARTWERTE | ({schluessel[0]: pflege.naechste_id(tabelle, list(je_id))}
                              if tabelle in pflege.KUERZEL else {})
    else:
        start = je_id[auswahl]

    with st.form(f"formular_{tabelle}_{auswahl}_{runde}"):
        eingaben = {} if neu else {s: pflege.eingabetext(s, start[s]) for s in schluessel}
        felder = [s for s in TABELLEN[tabelle] if neu or s not in schluessel]
        spalten = st.columns(3)
        for i, name in enumerate(felder):
            platz, key = spalten[i % 3], f"feld_{tabelle}_{auswahl}_{name}_{runde}"
            ist_id = tabelle in pflege.ID_BEZEICHNUNG and name in schluessel
            titel = pflege.ID_BEZEICHNUNG[tabelle] if ist_id else pflege.BEZEICHNUNG[name]
            wert, hilfe = start.get(name), HINWEISE.get(name)
            optionen = {"ja_nein": {1: "ja", 0: "nein"}, "waehrung": {"EUR": "EUR", "USD": "USD"}}.get(
                TABELLEN_ART[name], None if ist_id else namen.get(name))
            if optionen is not None:
                eingaben[name] = platz.selectbox(
                    titel, list(optionen), format_func=optionen.get, key=key, help=hilfe,
                    index=list(optionen).index(wert) if wert in optionen else None, placeholder="Bitte wählen",
                )
            else:
                text = "" if wert is None else pflege.eingabetext(name, wert)
                eingaben[name] = platz.text_input(titel, text, key=key, help=hilfe, max_chars=80)
        gesendet = st.form_submit_button("Anlegen" if neu else "Änderungen speichern", type="primary")

    if gesendet:
        probleme = pflege.speichern(conn, tabelle, pflege.aus_formular(tabelle, eingaben), neu)
        if probleme:
            st.error("Nicht gespeichert. Bitte korrigieren Sie:")
            gestaltung.liste(probleme)
        else:
            fertig(f"{EINZAHL[tabelle]} {'angelegt' if neu else 'gespeichert'}.")

    if not neu:
        with st.expander(f"{EINZAHL[tabelle]} löschen"):
            abhaengig = pflege.abhaengige(conn, tabelle, auswahl)
            if abhaengig:
                teile = [f.anzahl(n, *pflege.ANZAHLWORTE[t]) for t, n in abhaengig.items()]
                st.warning(f"Mit „{bezeichnung(auswahl)}“ werden auch gelöscht: {', '.join(teile)}.")
            else:
                st.write(f"„{bezeichnung(auswahl)}“ wird gelöscht. Es hängen keine anderen Datensätze daran.")
            bestaetigt = st.checkbox("Ja, das alles endgültig löschen", key=f"loeschen_{tabelle}_{auswahl}_{runde}")
            if st.button("Löschen", disabled=not bestaetigt, key=f"knopf_{tabelle}_{auswahl}_{runde}"):
                name = bezeichnung(auswahl)
                datenbank.loeschen(conn, tabelle, auswahl if len(schluessel) == 1 else {s: start[s] for s in schluessel})
                fertig(f"„{name}“ gelöscht.")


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


gestaltung.kopf("Daten", "Lieferanten, Artikel und Angebote pflegen oder eine Excel-Datei importieren")
st.sidebar.caption(oberflaeche.DEMO_HINWEIS)
if "daten_meldung" in st.session_state:
    st.success(st.session_state.pop("daten_meldung"))
runde = st.session_state.get("daten_runde", 0)

with datenbank.verbindung() as conn:
    ansicht = st.segmented_control(
        "Bereich", [*TITEL, "import"], format_func=lambda x: TITEL.get(x, "Import"), label_visibility="collapsed",
        key=oberflaeche.merken("ansicht", "lieferanten", erlaubt=[*TITEL, "import"]),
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
        gestaltung.abschnitt("Auf Demodaten zurücksetzen")
        with st.popover("Zurücksetzen"):
            st.write("Alle Tabellen werden durch die Demodaten ersetzt. Eigene Daten und gespeicherte Szenarien "
                     "gehen verloren.")
            if st.button("Ja, Demodaten laden"):
                datenbank.demodaten_laden(conn)
                fertig("Die Demodaten sind wiederhergestellt.")
    else:
        zeilen = datenbank.abfrage(conn, f"tabelle_{ansicht}").to_dict("records")
        if not zeilen:
            gestaltung.leer(f"Noch keine {TITEL[ansicht]}", "Importieren Sie eine Datei im Bereich „Import“."
                            if ansicht == "bestellungen" else "Legen Sie unten den ersten Datensatz an oder importieren "
                                                              "Sie eine Datei im Bereich „Import“.")
        elif ansicht == "bestellungen":
            seiten = max(1, -(-len(zeilen) // 25))
            nummer = st.number_input(f"Seite (1 bis {seiten})", 1, seiten, key=f"seite_{runde}") if seiten > 1 else 1
            neueste = sorted(zeilen, key=lambda z: z["bestelldatum"], reverse=True)
            tabelle_anzeigen(ansicht, neueste[(nummer - 1) * 25: nummer * 25], namen)
            st.caption(f"{f.anzahl(len(zeilen), 'Bestellung', 'Bestellungen')}, neueste zuerst. Bestellungen kommen "
                       f"aus der Warenwirtschaft und werden nur importiert.")
        else:
            tabelle_anzeigen(ansicht, zeilen, namen)

        if ansicht == "angebote" and not (lieferanten and namen["artikel_id"]):
            st.write("Für ein Angebot brauchen Sie zuerst einen Lieferanten und einen Artikel.")
        elif ansicht == "staffelpreise" and not namen["angebot_id"]:
            st.write("Für einen Staffelpreis brauchen Sie zuerst ein Angebot.")
        elif ansicht != "bestellungen":
            formular(conn, ansicht, zeilen, namen, runde)
gestaltung.begriffe("Einstandspreis", "Skonto", "Mindestmenge", "Staffelpreis", "Lieferverzug")
