"""Verbindung zur SQLite-Datenbank und Ausführen der SQL-Dateien."""

import json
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
    "szenarien": """
        INSERT INTO szenarien (name, artikel_id, menge, kurs, frachtfaktor)
        VALUES (:name, :artikel_id, :menge, :kurs, :frachtfaktor)""",
}
AENDERN = {
    "lieferanten": """
        UPDATE lieferanten SET
            name = :name, land = :land, ist_eu = :ist_eu, skonto = :skonto,
            importfracht_fix = :importfracht_fix,
            lieferung_abwicklung_fix = :lieferung_abwicklung_fix,
            lieferzeit_tage = :lieferzeit_tage, punkte_lieferzeit = :punkte_lieferzeit,
            punkte_qualitaet = :punkte_qualitaet, punkte_risiko = :punkte_risiko
        WHERE lieferant_id = :lieferant_id""",
    "artikel": """
        UPDATE artikel SET
            name = :name, zollsatz = :zollsatz, importfracht_je_stueck = :importfracht_je_stueck
        WHERE artikel_id = :artikel_id""",
    "angebote": """
        UPDATE angebote SET
            lieferant_id = :lieferant_id, artikel_id = :artikel_id, preis = :preis,
            waehrung = :waehrung, mindestmenge = :mindestmenge
        WHERE angebot_id = :angebot_id""",
}
# Abhängige Datensätze zuerst, sonst verbietet der Fremdschlüssel das Löschen.
LOESCHEN = {
    "lieferanten": [
        "DELETE FROM bestellungen WHERE lieferant_id = :id",
        "DELETE FROM angebote WHERE lieferant_id = :id",
        "DELETE FROM lieferanten WHERE lieferant_id = :id",
    ],
    "artikel": [
        "DELETE FROM bestellungen WHERE artikel_id = :id",
        "DELETE FROM szenarien WHERE artikel_id = :id",
        "DELETE FROM angebote WHERE artikel_id = :id",
        "DELETE FROM artikel WHERE artikel_id = :id",
    ],
    "angebote": ["DELETE FROM angebote WHERE angebot_id = :id"],
    "szenarien": ["DELETE FROM szenarien WHERE szenario_id = :id"],
}
LEEREN = {
    "lieferanten": "DELETE FROM lieferanten",
    "artikel": "DELETE FROM artikel",
    "angebote": "DELETE FROM angebote",
    "bestellungen": "DELETE FROM bestellungen",
    "szenarien": "DELETE FROM szenarien",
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


def bestellfilter(
    von: str | None = None, bis: str | None = None,
    lieferanten: list[str] | None = None, artikel: list[str] | None = None,
) -> dict:
    """Parameter für die Auswertungen. None = nicht filtern. Listen gehen als JSON an SQLite."""
    return {
        "von": von,
        "bis": bis,
        "lieferanten": json.dumps(lieferanten) if lieferanten else None,
        "artikel": json.dumps(artikel) if artikel else None,
    }


def einfuegen(conn: sqlite3.Connection, tabelle: str, zeile: dict) -> None:
    with conn:  # COMMIT bei Erfolg, ROLLBACK bei einem Fehler
        conn.execute(EINFUEGEN[tabelle], zeile)


def aendern(conn: sqlite3.Connection, tabelle: str, zeile: dict) -> bool:
    """False, wenn es den Datensatz nicht mehr gibt."""
    with conn:
        return conn.execute(AENDERN[tabelle], zeile).rowcount == 1


def loeschen(conn: sqlite3.Connection, tabelle: str, id_wert) -> None:
    """Löscht einen Datensatz samt abhängigen Datensätzen in einer Transaktion."""
    with conn:
        for befehl in LOESCHEN[tabelle]:
            conn.execute(befehl, {"id": id_wert})


def farbnummern(conn: sqlite3.Connection) -> dict[str, int]:
    """Feste Farbnummer je Lieferant. Neue Lieferanten bekommen die kleinste freie Nummer."""
    vorhandene = list(abfrage(conn, "tabelle_lieferanten")["lieferant_id"])
    gespeichert = abfrage(conn, "tabelle_lieferant_farben").set_index("lieferant_id")["nummer"].to_dict()
    nummern = {i: int(gespeichert[i]) for i in vorhandene if i in gespeichert}
    for neuer in vorhandene:
        if neuer not in nummern:
            nummern[neuer] = next(n for n in range(len(vorhandene) + 1) if n not in nummern.values())
    if nummern != gespeichert:
        with conn:
            conn.execute("DELETE FROM lieferant_farben")
            conn.executemany("INSERT INTO lieferant_farben VALUES (?, ?)", nummern.items())
    return nummern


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
    """Setzt alles auf Anfang. Gespeicherte Szenarien werden dabei geleert."""
    tabellen_ersetzen(conn, demodaten.alle_tabellen() | {"szenarien": []})
