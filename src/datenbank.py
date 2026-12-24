"""Verbindung zur SQLite-Datenbank und Ausführen der SQL-Dateien."""

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

import pandas as pd

from src import demo, demodaten
from src.kalkulation import Angebot

PROJEKT = Path(__file__).resolve().parent.parent
DB_PFAD = PROJEKT / "daten" / "cockpit.db"
SQL_ORDNER = PROJEKT / "sql"
SCHEMA_VERSION = 2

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
    "staffelpreise": """
        INSERT INTO staffelpreise VALUES (:angebot_id, :ab_menge, :preis)""",
    "bestellungen": """
        INSERT INTO bestellungen VALUES (
            :bestell_id, :bestelldatum, :lieferant_id, :artikel_id, :menge,
            :stueckpreis_eur, :verzug_tage, :reklamation_stueck)""",
    "szenarien": """
        INSERT INTO szenarien (name, artikel_id, menge, kurs, frachtfaktor)
        VALUES (:name, :artikel_id, :menge, :kurs, :frachtfaktor)""",
    "lieferant_farben": """
        INSERT INTO lieferant_farben VALUES (:lieferant_id, :nummer)""",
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
    "staffelpreise": """
        UPDATE staffelpreise SET preis = :preis
        WHERE angebot_id = :angebot_id AND ab_menge = :ab_menge""",
    "bestellungen": """
        UPDATE bestellungen SET
            bestelldatum = :bestelldatum, lieferant_id = :lieferant_id, artikel_id = :artikel_id,
            menge = :menge, stueckpreis_eur = :stueckpreis_eur, verzug_tage = :verzug_tage,
            reklamation_stueck = :reklamation_stueck
        WHERE bestell_id = :bestell_id""",
}
# Abhängige Datensätze zuerst, sonst verbietet der Fremdschlüssel das Löschen.
LOESCHEN = {
    "lieferanten": [
        "DELETE FROM bestellungen WHERE lieferant_id = :id",
        "DELETE FROM staffelpreise WHERE angebot_id IN (SELECT angebot_id FROM angebote WHERE lieferant_id = :id)",
        "DELETE FROM angebote WHERE lieferant_id = :id",
        "DELETE FROM lieferanten WHERE lieferant_id = :id",
    ],
    "artikel": [
        "DELETE FROM bestellungen WHERE artikel_id = :id",
        "DELETE FROM szenarien WHERE artikel_id = :id",
        "DELETE FROM staffelpreise WHERE angebot_id IN (SELECT angebot_id FROM angebote WHERE artikel_id = :id)",
        "DELETE FROM angebote WHERE artikel_id = :id",
        "DELETE FROM artikel WHERE artikel_id = :id",
    ],
    "angebote": [
        "DELETE FROM staffelpreise WHERE angebot_id = :id",
        "DELETE FROM angebote WHERE angebot_id = :id",
    ],
    "staffelpreise": ["DELETE FROM staffelpreise WHERE angebot_id = :angebot_id AND ab_menge = :ab_menge"],
    "bestellungen": ["DELETE FROM bestellungen WHERE bestell_id = :id"],
    "szenarien": ["DELETE FROM szenarien WHERE szenario_id = :id"],
}
LEEREN = {
    "lieferanten": "DELETE FROM lieferanten",
    "artikel": "DELETE FROM artikel",
    "angebote": "DELETE FROM angebote",
    "staffelpreise": "DELETE FROM staffelpreise",
    "bestellungen": "DELETE FROM bestellungen",
    "szenarien": "DELETE FROM szenarien",
    "lieferant_farben": "DELETE FROM lieferant_farben",
}


@contextmanager
def verbindung(pfad: Path | str | None = None):
    """Öffnet die Datenbank, legt sie beim ersten Start an und schließt sie am Ende.

    Ohne pfad: die eigene Datenbank oder in der Online-Demo die des Besuchers.
    """
    pfad = pfad or (demo.pfad() if demo.aktiv() else DB_PFAD)
    if pfad != ":memory:":
        Path(pfad).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(pfad)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript((SQL_ORDNER / "schema.sql").read_text(encoding="utf-8"))
        _version_pruefen(conn)
        yield conn
    finally:
        conn.close()


def _version_pruefen(conn: sqlite3.Connection) -> None:
    """Füllt eine neue Datenbank mit Demodaten und hebt eine alte auf den heutigen Stand.

    user_version ist eine freie Zahl in jeder SQLite-Datei:
    0 = noch nie benutzt, 1 = Version 2 der App, 2 = mit Staffelpreisen.
    Neue Tabellen hat schema.sql schon leer angelegt, vorhandene Daten bleiben, wie sie sind.
    Die Demodaten kommen nur einmal: Wer alles löscht, behält eine leere Datenbank.
    """
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if version == 0 and conn.execute("SELECT COUNT(*) FROM lieferanten").fetchone()[0] == 0:
        demodaten_laden(conn)
    if version < SCHEMA_VERSION:
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def sql_text(name: str) -> str:
    """Liest eine Abfrage aus sql/abfragen/."""
    return (SQL_ORDNER / "abfragen" / f"{name}.sql").read_text(encoding="utf-8")


def abfrage(conn: sqlite3.Connection, name: str, parameter: dict | None = None) -> pd.DataFrame:
    """Führt eine Abfrage aus; Werte kommen nur über Parameter hinein."""
    return pd.read_sql_query(sql_text(name), conn, params=parameter or {})


def angebote_laden(conn: sqlite3.Connection, artikel_id: str) -> list[Angebot]:
    """Alle Angebote zu einem Artikel, mit Konditionen und Staffelpreisen."""
    zeilen = abfrage(conn, "angebote_zum_artikel", {"artikel_id": artikel_id}).to_dict("records")
    return [
        Angebot(**zeile | {"staffeln": tuple(sorted(map(tuple, json.loads(zeile["staffeln"]))))})
        for zeile in zeilen
    ]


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


def qualitaet_setzen(conn: sqlite3.Connection, punkte: dict[str, float]) -> None:
    """Ändert die Qualitätspunkte der genannten Lieferanten: {lieferant_id: Punkte}"""
    with conn:
        conn.executemany("UPDATE lieferanten SET punkte_qualitaet = ? WHERE lieferant_id = ?",
                         [(wert, lieferant_id) for lieferant_id, wert in punkte.items()])


def loeschen(conn: sqlite3.Connection, tabelle: str, id_wert) -> None:
    """Löscht einen Datensatz samt abhängigen Datensätzen in einer Transaktion.

    id_wert ist die ID oder bei zusammengesetzten Schlüsseln ein dict mit allen Teilen.
    """
    with conn:
        for befehl in LOESCHEN[tabelle]:
            conn.execute(befehl, id_wert if isinstance(id_wert, dict) else {"id": id_wert})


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
