"""Demodaten aus data/demodaten.xlsx: alle Lieferanten, Preise und Zollsätze sind erfunden.

Gelesen werden nur die Blätter aus SPALTEN. Die Datei wird nie verändert.
"""

from datetime import datetime
from pathlib import Path

import openpyxl

DATEI = Path(__file__).resolve().parent.parent / "data" / "demodaten.xlsx"

# Einzige Stelle, an der Excel und Datenbank zugeordnet werden:
# Tabelle -> (Blatt, {Spalte in Excel: Spalte in der Datenbank})
SPALTEN = {
    "lieferanten": ("Lieferanten", {
        "Lieferant_ID": "lieferant_id",
        "Name": "name",
        "Land": "land",
        "EU": "ist_eu",
        "Skonto": "skonto",
        "Importfracht_fix": "importfracht_fix",
        "Lieferung_Abwicklung_fix": "lieferung_abwicklung_fix",
        "Lieferzeit_Tage": "lieferzeit_tage",
        "Punkte_Lieferzeit": "punkte_lieferzeit",
        "Punkte_Qualität": "punkte_qualitaet",
        "Punkte_Risiko": "punkte_risiko",
    }),
    "artikel": ("Artikel", {
        "Artikel_ID": "artikel_id",
        "Name": "name",
        "Zollsatz": "zollsatz",
        "Importfracht_je_Stück": "importfracht_je_stueck",
    }),
    "angebote": ("Angebote", {
        "Angebot_ID": "angebot_id",
        "Lieferant_ID": "lieferant_id",
        "Artikel_ID": "artikel_id",
        "Preis": "preis",
        "Währung": "waehrung",
        "Mindestmenge": "mindestmenge",
    }),
    "staffelpreise": ("Staffelpreise", {
        "Angebot_ID": "angebot_id",
        "Ab_Menge": "ab_menge",
        "Preis": "preis",
    }),
    "bestellungen": ("Bestellungen", {
        "Bestell_ID": "bestell_id",
        "Bestelldatum": "bestelldatum",
        "Lieferant_ID": "lieferant_id",
        "Artikel_ID": "artikel_id",
        "Menge": "menge",
        "Stückpreis_EUR": "stueckpreis_eur",
        "Verzug_Tage": "verzug_tage",
        "Reklamation_Stück": "reklamation_stueck",
    }),
}
JA_NEIN = {"Ja": 1, "Nein": 0}


def _umwandeln(spalte: str, wert):
    """Nur zwei Werte sehen in der Datenbank anders aus als in Excel."""
    if spalte == "ist_eu":
        return JA_NEIN[wert]
    if isinstance(wert, datetime):
        return wert.date().isoformat()
    return wert


def alle_tabellen() -> dict[str, list[dict]]:
    """Liest die Blätter und benennt die Spalten für die Datenbank um."""
    mappe = openpyxl.load_workbook(DATEI, data_only=True)
    tabellen = {}
    for tabelle, (blatt, spalten) in SPALTEN.items():
        kopf, *zeilen = mappe[blatt].iter_rows(values_only=True)
        tabellen[tabelle] = [
            {
                spalten[name]: _umwandeln(spalten[name], wert)
                for name, wert in zip(kopf, zeile)
            }
            for zeile in zeilen
        ]
    return tabellen
