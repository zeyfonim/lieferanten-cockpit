"""Sicherung aller Daten als eine JSON-Datei und Wiederherstellung daraus."""

import json
import math
import sqlite3
from datetime import date

from src import datenbank
from src import format_de as f

FORMAT = "lieferanten-cockpit-sicherung"


class SicherungsFehler(Exception):
    """Die Datei ist keine brauchbare Sicherung. Die Meldung ist für den Nutzer gedacht."""


def _spalten(conn: sqlite3.Connection, tabelle: str) -> set[str]:
    return {zeile[1] for zeile in conn.execute(f"PRAGMA table_info({tabelle})")}


def erstellen(conn: sqlite3.Connection, heute: date | None = None) -> bytes:
    """Alle Tabellen mit allen Spalten. Gleiche Daten ergeben am selben Tag dieselbe Datei."""
    inhalt = {
        "format": FORMAT,
        "version": datenbank.SCHEMA_VERSION,
        "erstellt": (heute or f.heute()).isoformat(),
        "tabellen": {
            tabelle: datenbank.abfrage(conn, f"tabelle_{tabelle}").to_dict("records")
            for tabelle in datenbank.EINFUEGEN
        },
    }
    return json.dumps(inhalt, ensure_ascii=False, indent=1).encode()


def _pruefe_aufbau(inhalt) -> None:
    if not isinstance(inhalt, dict) or inhalt.get("format") != FORMAT:
        raise SicherungsFehler("Die Datei ist keine Sicherung aus dem Lieferanten-Cockpit.")
    if not isinstance(inhalt.get("version"), int) or not isinstance(inhalt.get("tabellen"), dict):
        raise SicherungsFehler("Die Sicherung ist unvollständig.")
    if inhalt["version"] > datenbank.SCHEMA_VERSION:
        raise SicherungsFehler("Die Sicherung stammt aus einer neueren Version der App. Bitte zuerst die App erneuern.")


def lesen(datei: bytes) -> tuple[str, dict[str, list[dict]]]:
    """Prüft eine Sicherung vollständig. Rückgabe: (Datum, Tabellen für datenbank.tabellen_ersetzen).

    Zur Probe wird sie in eine leere Datenbank im Arbeitsspeicher geschrieben. Dort gelten alle
    Regeln aus schema.sql, zum Beispiel Datentypen, Verweise und doppelte IDs.
    """
    try:
        inhalt = json.loads(datei.decode("utf-8-sig"))
    except (ValueError, RecursionError) as fehler:
        raise SicherungsFehler("Die Datei ist keine lesbare Sicherung (.json).") from fehler
    _pruefe_aufbau(inhalt)

    # Tabellen, die es bei der Sicherung noch nicht gab, bleiben leer.
    tabellen = {tabelle: inhalt["tabellen"].get(tabelle, []) for tabelle in datenbank.EINFUEGEN}
    try:
        with datenbank.verbindung(":memory:") as probe:
            for tabelle, zeilen in tabellen.items():
                spalten = _spalten(probe, tabelle)
                for zeile in zeilen:
                    if set(zeile) != spalten:
                        raise ValueError(f"Spalten in {tabelle}")
                    if any(isinstance(wert, float) and not math.isfinite(wert) for wert in zeile.values()):
                        raise ValueError(f"Zahl in {tabelle}")
            datenbank.tabellen_ersetzen(probe, tabellen)
    except (sqlite3.Error, ValueError, TypeError, OverflowError) as fehler:
        raise SicherungsFehler("Die Sicherung ist beschädigt. Es wurde nichts geändert.") from fehler
    return str(inhalt.get("erstellt", "")), tabellen
