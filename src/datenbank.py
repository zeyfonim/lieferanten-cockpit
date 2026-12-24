"""Verbindung zur SQLite-Datenbank und Ausführen der SQL-Dateien."""

import sqlite3
from contextlib import contextmanager
from pathlib import Path

import pandas as pd

from src import demodaten

PROJEKT = Path(__file__).resolve().parent.parent
DB_PFAD = PROJEKT / "daten" / "cockpit.db"
SQL_ORDNER = PROJEKT / "sql"

# Reihenfolge ist wichtig: zuerst Stammdaten, danach Tabellen mit Fremdschlüsseln.
EINFUEGEN = {
    "lieferanten": """
        INSERT INTO lieferanten VALUES (
            :lieferant_id, :name, :land, :ist_eu, :skonto, :importfracht_fix,
            :lieferung_abwicklung_fix, :lieferzeit_tage, :punkte_lieferzeit,
            :punkte_qualitaet, :punkte_risiko)""",
    "artikel": """
        INSERT INTO artikel VALUES (:artikel_id, :name, :zollsatz, :importfracht_je_stueck)""",
    "angebote": """
        INSERT INTO angebote VALUES (
            :angebot_id, :lieferant_id, :artikel_id, :preis, :waehrung, :mindestmenge)""",
    "bestellungen": """
        INSERT INTO bestellungen VALUES (
            :bestell_id, :bestelldatum, :lieferant_id, :artikel_id, :menge,
            :stueckpreis_eur, :verzug_tage, :reklamation_stueck)""",
}
LEEREN = {
    "lieferanten": "DELETE FROM lieferanten",
    "artikel": "DELETE FROM artikel",
    "angebote": "DELETE FROM angebote",
    "bestellungen": "DELETE FROM bestellungen",
}


@contextmanager
def verbindung(pfad: Path | str | None = None):
    """Öffnet die Datenbank, legt sie beim ersten Start an und schließt sie am Ende."""
    pfad = pfad or DB_PFAD
    if pfad != ":memory:":
        Path(pfad).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(pfad)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript((SQL_ORDNER / "schema.sql").read_text(encoding="utf-8"))
        _beim_ersten_start_fuellen(conn)
        yield conn
    finally:
        conn.close()


def _beim_ersten_start_fuellen(conn: sqlite3.Connection) -> None:
    """Lädt die Demodaten nur einmal. Wer alles löscht, behält eine leere Datenbank.

    user_version ist eine freie Zahl in jeder SQLite-Datei: 0 = noch nie benutzt.
    """
    if conn.execute("PRAGMA user_version").fetchone()[0] != 0:
        return
    if conn.execute("SELECT COUNT(*) FROM lieferanten").fetchone()[0] == 0:
        demodaten_laden(conn)
    conn.execute("PRAGMA user_version = 1")


def sql_text(name: str) -> str:
    """Liest eine Abfrage aus sql/abfragen/."""
    return (SQL_ORDNER / "abfragen" / f"{name}.sql").read_text(encoding="utf-8")


def abfrage(conn: sqlite3.Connection, name: str, parameter: dict | None = None) -> pd.DataFrame:
    """Führt eine Abfrage aus; Werte kommen nur über Parameter hinein."""
    return pd.read_sql_query(sql_text(name), conn, params=parameter or {})


def tabellen_ersetzen(conn: sqlite3.Connection, daten: dict[str, list[dict]]) -> None:
    """Ersetzt den Inhalt der übergebenen Tabellen: ganz oder gar nicht (eine Transaktion)."""
    try:
        conn.execute("BEGIN")
        # Fremdschlüssel erst beim COMMIT prüfen, weil wir Eltern-Tabellen kurz leeren.
        conn.execute("PRAGMA defer_foreign_keys = ON")
        for tabelle in daten:
            conn.execute(LEEREN[tabelle])
        for tabelle, befehl in EINFUEGEN.items():
            if tabelle in daten:
                conn.executemany(befehl, daten[tabelle])
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def demodaten_laden(conn: sqlite3.Connection) -> None:
    tabellen_ersetzen(conn, demodaten.alle_tabellen())
