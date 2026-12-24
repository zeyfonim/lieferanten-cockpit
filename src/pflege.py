"""Einzelne Datensätze anlegen und ändern, mit denselben Prüfungen wie beim Import."""

import re
import sqlite3

from src import datenbank
from src import format_de as f
from src.import_excel import EINDEUTIG, TABELLEN, Rohtabelle, pruefen

# Bezeichnungen für Formulare und Tabellen
BEZEICHNUNG = {
    "lieferant_id": "Lieferant", "artikel_id": "Artikel", "angebot_id": "Angebot",
    "bestell_id": "Bestell-ID", "name": "Name", "land": "Land", "ist_eu": "In der EU",
    "skonto": "Skonto (%)", "importfracht_fix": "Importfracht fix (€)",
    "lieferung_abwicklung_fix": "Lieferung & Abwicklung (€)", "lieferzeit_tage": "Lieferzeit (Tage)",
    "punkte_lieferzeit": "Punkte Lieferzeit", "punkte_qualitaet": "Punkte Qualität",
    "punkte_risiko": "Punkte Risiko", "zollsatz": "Zollsatz (%)",
    "importfracht_je_stueck": "Importfracht je Stück (€)", "preis": "Preis", "waehrung": "Währung",
    "mindestmenge": "Mindestmenge", "ab_menge": "Ab Menge (Stück)", "bestelldatum": "Datum", "menge": "Menge",
    "stueckpreis_eur": "Stückpreis (€)", "verzug_tage": "Verzug (Tage)",
    "reklamation_stueck": "Reklamiert (Stück)",
}
ID_BEZEICHNUNG = {"lieferanten": "Lieferanten-ID", "artikel": "Artikel-ID", "angebote": "Angebot-ID",
                  "bestellungen": "Bestell-ID"}
ANZAHLWORTE = {  # Einzahl und Mehrzahl für Löschhinweise
    "angebote": ("Angebot", "Angebote"), "staffelpreise": ("Staffelpreis", "Staffelpreise"),
    "bestellungen": ("Bestellung", "Bestellungen"),
    "szenarien": ("gespeichertes Szenario", "gespeicherte Szenarien"),
}
PROZENT_SPALTEN = ("skonto", "zollsatz")
# Kürzel und Ziffern für neue IDs: L4, A4, AN10, B121
KUERZEL = {"lieferanten": ("L", 1), "artikel": ("A", 1), "angebote": ("AN", 2), "bestellungen": ("B", 3)}


def schluessel(tabelle: str) -> tuple[str, ...]:
    """Spalten, die einen Datensatz eindeutig machen. Bei Staffelpreisen sind es zwei."""
    return EINDEUTIG[tabelle][0]


def kennung(tabelle: str, zeile: dict) -> str:
    """Schlüssel als ein Text, zum Beispiel 'L1' oder 'AN02 ab 2000'."""
    return " ab ".join(str(zeile[s]) for s in schluessel(tabelle))


def naechste_id(tabelle: str, vorhandene: list[str]) -> str:
    """Schlägt die nächste freie ID vor: nach L3 kommt L4, nach AN09 kommt AN10."""
    kuerzel, breite = KUERZEL[tabelle]
    nummern = [int(n) for i in vorhandene for n in re.findall(rf"^{kuerzel}(\d+)$", i)]
    return f"{kuerzel}{max(nummern, default=0) + 1:0{breite}d}"


def _enthaelt(text: str, worte: list[str]) -> bool:
    """Wörter dürfen überall stehen. Zahlen müssen vorn passen, sonst fände „7“ auch 4.987.

    „1000“ findet auch 1.000.
    """
    text = text.lower()
    text += " " + re.sub(r"(?<=\d)\.(?=\d{3})", "", text)
    return all(
        re.search(rf"(?<![\d.,]){re.escape(wort)}", text) if wort[0].isdigit() else wort in text for wort in worte
    )


def filtern(
    zeilen: list[dict], suche: str = "", als_text=None,
    lieferanten: list[str] | None = None, artikel: list[str] | None = None,
    von: str | None = None, bis: str | None = None,
) -> list[dict]:
    """Zeilen, auf die alles zutrifft. Leere Filter gelten nicht.

    suche: Jedes Wort muss in der Zeile vorkommen, so wie sie angezeigt wird (als_text).
    """
    worte = suche.lower().split()
    return [
        z for z in zeilen
        if (not lieferanten or z["lieferant_id"] in lieferanten)
        and (not artikel or z["artikel_id"] in artikel)
        and (not von or z["bestelldatum"] >= von)
        and (not bis or z["bestelldatum"] <= bis)
        and (not worte or _enthaelt(als_text(z), worte))
    ]


def prozent_als_anteil(text: str):
    """'2,5' -> 0.025. Unlesbares bleibt Text, damit die Prüfung den Fehler meldet."""
    try:
        return f.zahl_lesen(text) / 100
    except ValueError:
        return text


def ganzzahl(text: str):
    """'1.000' -> 1000. Unlesbares bleibt Text, damit die Prüfung den Fehler meldet."""
    try:
        return f.ganzzahl_lesen(text)
    except ValueError:
        return text


def eingabetext(name: str, wert) -> str:
    """Datenbankwert als Text fürs Formular, ohne Stellen zu verlieren: 0.065 -> '6,5'"""
    if isinstance(wert, str):
        return wert
    if name in PROZENT_SPALTEN:
        wert = wert * 100
    return f"{wert:.10f}".rstrip("0").rstrip(".").replace(".", ",")


def aus_formular(tabelle: str, eingaben: dict) -> dict:
    """Wandelt die Texte aus dem Formular in Werte für die Prüfung um."""
    werte = {}
    for name, wert in eingaben.items():
        if name in PROZENT_SPALTEN:
            wert = prozent_als_anteil(wert)
        elif TABELLEN[tabelle][name].art == "ganzzahl":
            wert = ganzzahl(wert)
        werte[name] = wert
    return werte


def _lesbar(meldung: str, tabelle: str) -> str:
    """Ersetzt Spaltennamen durch die Bezeichnungen aus dem Formular."""
    meldung = meldung.replace("muss zwischen 0 und 0,99 liegen (2 % = 0,02)", "muss zwischen 0 und 99 liegen")
    if meldung.startswith("Duplikat: lieferant_id + artikel_id"):
        return "Für diesen Lieferanten und Artikel gibt es schon ein Angebot. Bitte das vorhandene bearbeiten."
    if meldung.startswith("Duplikat: angebot_id + ab_menge"):
        return "Für dieses Angebot gibt es schon einen Preis ab dieser Menge. Bitte den vorhandenen bearbeiten."
    namen = BEZEICHNUNG | ({schluessel(tabelle)[0]: ID_BEZEICHNUNG[tabelle]} if tabelle in ID_BEZEICHNUNG else {})
    return re.sub(r"\b[a-z_]+\b", lambda treffer: namen.get(treffer[0], treffer[0]), meldung)


def speichern(conn: sqlite3.Connection, tabelle: str, werte: dict, neu: bool) -> list[str]:
    """Prüft und speichert einen Datensatz. Rückgabe: Fehlermeldungen, leer = gespeichert.

    Geprüft wird die ganze Tabelle mit dem neuen Datensatz als letzter Zeile. So gelten
    automatisch alle Importregeln, auch die für Duplikate und fehlende Verweise.
    """
    vorhandene = datenbank.abfrage(conn, f"tabelle_{tabelle}").to_dict("records")
    andere = [z for z in vorhandene if neu or kennung(tabelle, z) != kennung(tabelle, werte)]
    roh = Rohtabelle(list(TABELLEN[tabelle]), [(None, zeile) for zeile in [*andere, werte]])
    daten, fehler = pruefen(conn, {tabelle: roh})
    if fehler:
        return [_lesbar(x.meldung, tabelle) for x in fehler]

    zeile = daten[tabelle][-1]
    if neu:
        datenbank.einfuegen(conn, tabelle, zeile)
    elif not datenbank.aendern(conn, tabelle, zeile):
        return ["Der Datensatz wurde inzwischen gelöscht."]
    return []


def abhaengige(conn: sqlite3.Connection, tabelle: str, id_wert: str) -> dict[str, int]:
    """Was würde mit gelöscht? Zum Beispiel {'angebote': 3, 'bestellungen': 31}."""
    abfragen = {"lieferanten": "verwendung_lieferant", "artikel": "verwendung_artikel",
                "angebote": "verwendung_angebot"}
    if tabelle not in abfragen:
        return {}
    zeile = datenbank.abfrage(conn, abfragen[tabelle], {"id": id_wert}).iloc[0]
    return {name: int(anzahl) for name, anzahl in zeile.items() if anzahl > 0}


def szenario_speichern(conn: sqlite3.Connection, szenario: dict) -> str | None:
    """Speichert ein Szenario. Rückgabe: Fehlermeldung oder None."""
    name = szenario["name"].strip()
    if not name:
        return "Bitte einen Namen für das Szenario eingeben."
    if name in set(datenbank.abfrage(conn, "tabelle_szenarien")["name"]):
        return f"Ein Szenario mit dem Namen „{name}“ gibt es schon."
    datenbank.einfuegen(conn, "szenarien", szenario | {"name": name})
    return None
