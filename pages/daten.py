"""Seite Daten: ansehen, Vorlage laden, importieren, zurücksetzen."""

import pandas as pd
import streamlit as st

from src import datenbank, export_excel, import_excel, oberflaeche
from src import format_de as f

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
TITEL = {
    "lieferanten": "Lieferanten", "artikel": "Artikel", "angebote": "Angebote",
    "bestellungen": "Bestellungen",
}


def zelle_formatieren(wert, name: str, spalte: import_excel.Spalte) -> str:
    if spalte.art == "ja_nein":
        return "ja" if wert else "nein"
    if spalte.art == "datum":
        return f.datum(wert)
    if spalte.art == "ganzzahl":
        return f.zahl(wert)
    if name in ("skonto", "zollsatz"):
        return f.prozent(wert)
    if name.startswith("punkte_"):
        return f.zahl(wert, 1)
    if name == "preis":  # die Währung steht in der Nachbarspalte
        return f.zahl(wert, 2)
    return f.euro(wert) if spalte.art == "zahl" else wert


def abschluss(meldung: str) -> None:
    """Merkt sich die Meldung, leert das Upload-Feld und lädt die Seite neu."""
    st.session_state["daten_meldung"] = meldung
    st.session_state["upload_nummer"] = st.session_state.get("upload_nummer", 0) + 1
    st.rerun()


st.title("Daten")
st.sidebar.caption(oberflaeche.DEMO_HINWEIS)
if "daten_meldung" in st.session_state:
    st.success(st.session_state.pop("daten_meldung"))

with datenbank.verbindung() as conn:
    # ------------------------------------------------------------- Ansehen
    for reiter, tabelle in zip(st.tabs(list(TITEL.values())), TITEL):
        daten = datenbank.abfrage(conn, f"tabelle_{tabelle}")
        anzeige = pd.DataFrame({
            name: [zelle_formatieren(wert, name, spalte) for wert in daten[name]]
            for name, spalte in import_excel.TABELLEN[tabelle].items()
        })
        reiter.dataframe(anzeige, hide_index=True, width="stretch")

    # ---------------------------------------------------------- Importieren
    st.subheader("Daten importieren")
    st.write(
        "Vorlage herunterladen, in Excel bearbeiten und wieder hochladen. "
        "**Jede Tabelle in der Datei ersetzt die gespeicherte Tabelle vollständig.** "
        "Tabellen, die in der Datei fehlen, bleiben unverändert."
    )
    st.download_button(
        "Vorlage mit aktuellen Daten herunterladen", export_excel.vorlage(conn),
        file_name="Importvorlage.xlsx", mime=XLSX,
    )
    datei = st.file_uploader(
        "Excel-Datei (.xlsx) oder CSV-Datei", type=["xlsx", "csv"],
        key=f"upload_{st.session_state.get('upload_nummer', 0)}",
    )

    if datei is not None:
        try:
            if datei.name.lower().endswith(".csv"):
                ziel = st.selectbox("Zu welcher Tabelle gehört die CSV-Datei?", list(TITEL),
                                    format_func=TITEL.get)
                rohdaten = import_excel.lese_csv(datei.getvalue(), ziel)
            else:
                rohdaten = import_excel.lese_excel(datei.getvalue())
        except import_excel.DateiFehler as fehler:
            st.error(str(fehler))
            st.stop()

        neue_daten, fehlerliste = import_excel.pruefen(conn, rohdaten)
        if fehlerliste:
            st.error(f"{len(fehlerliste)} Fehler gefunden. Es wurde nichts importiert.")
            st.dataframe(
                pd.DataFrame([
                    {"Tabelle": TITEL[x.tabelle], "Zeile": str(x.zeile or "–"), "Problem": x.meldung}
                    for x in fehlerliste
                ]),
                hide_index=True, width="stretch",
            )
        else:
            inhalt = ", ".join(f"{TITEL[t]}: {f.zahl(len(z))} Zeilen" for t, z in neue_daten.items())
            st.write(f"Prüfung bestanden. {inhalt}.")
            if st.button("Jetzt importieren", type="primary"):
                datenbank.tabellen_ersetzen(conn, neue_daten)
                abschluss(f"Import abgeschlossen. {inhalt}.")

    # --------------------------------------------------------- Zurücksetzen
    st.subheader("Auf Demodaten zurücksetzen")
    with st.popover("Zurücksetzen"):
        st.write("Alle vier Tabellen werden durch die Demodaten ersetzt. Eigene Daten gehen verloren.")
        if st.button("Ja, Demodaten laden"):
            datenbank.demodaten_laden(conn)
            abschluss("Die Demodaten sind wiederhergestellt.")
