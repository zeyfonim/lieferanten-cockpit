"""Liest Excel- und CSV-Dateien ein und prüft jede Zeile, bevor etwas gespeichert wird.

Ablauf: Datei -> Rohdaten (Zeilennummer + Text) -> pruefen() -> saubere Daten oder Fehlerliste.
Gespeichert wird danach mit datenbank.tabellen_ersetzen() in einer einzigen Transaktion.
"""

import csv
import io
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime

import openpyxl

from src import datenbank
from src import format_de as f


@dataclass(frozen=True)
class Spalte:
    """art: text, zahl, ganzzahl, ja_nein, waehrung oder datum. Grenzen gelten für Zahlen."""
    art: str
    minimum: float = 0
    maximum: float = 1_000_000_000
    minimum_erlaubt: bool = True  # False: der Wert muss größer als das Minimum sein


ANTEIL = Spalte("zahl", maximum=0.99)
PUNKTE = Spalte("zahl", maximum=10)
PREIS = Spalte("zahl", minimum_erlaubt=False)
KOSTEN = Spalte("zahl")

TABELLEN = {
    "lieferanten": {
        "lieferant_id": Spalte("text"), "name": Spalte("text"), "land": Spalte("text"),
        "ist_eu": Spalte("ja_nein"), "skonto": ANTEIL, "importfracht_fix": KOSTEN,
        "lieferung_abwicklung_fix": KOSTEN, "lieferzeit_tage": Spalte("ganzzahl"),
        "punkte_lieferzeit": PUNKTE, "punkte_qualitaet": PUNKTE, "punkte_risiko": PUNKTE,
    },
    "artikel": {
        "artikel_id": Spalte("text"), "name": Spalte("text"), "zollsatz": ANTEIL,
        "importfracht_je_stueck": KOSTEN,
    },
    "angebote": {
        "angebot_id": Spalte("text"), "lieferant_id": Spalte("text"), "artikel_id": Spalte("text"),
        "preis": PREIS, "waehrung": Spalte("waehrung"), "mindestmenge": Spalte("ganzzahl", minimum=1),
    },
    "staffelpreise": {
        "angebot_id": Spalte("text"), "ab_menge": Spalte("ganzzahl", minimum=2), "preis": PREIS,
    },
    "bestellungen": {
        "bestell_id": Spalte("text"), "bestelldatum": Spalte("datum"),
        "lieferant_id": Spalte("text"), "artikel_id": Spalte("text"),
        "menge": Spalte("ganzzahl", minimum=1), "stueckpreis_eur": PREIS,
        "verzug_tage": Spalte("ganzzahl"), "reklamation_stueck": Spalte("ganzzahl"),
    },
}

DARF_LEER_SEIN = ("staffelpreise", "bestellungen")

# Was darf in einer Tabelle nicht doppelt vorkommen? An erster Stelle steht der Schlüssel.
EINDEUTIG = {
    "lieferanten": [("lieferant_id",), ("name",)],
    "artikel": [("artikel_id",), ("name",)],
    "angebote": [("angebot_id",), ("lieferant_id", "artikel_id")],
    "staffelpreise": [("angebot_id", "ab_menge")],
    "bestellungen": [("bestell_id",)],
}
# Fremdschlüssel: Spalte -> (Tabelle, in der die ID existieren muss, Tabellen, die sie verwenden)
VERWEISE = {
    "lieferant_id": ("lieferanten", ("angebote", "bestellungen")),
    "artikel_id": ("artikel", ("angebote", "bestellungen", "szenarien")),
    "angebot_id": ("angebote", ("staffelpreise",)),
}


@dataclass(frozen=True)
class Fehler:
    tabelle: str
    zeile: int | None  # Zeilennummer wie in Excel, None = ganze Tabelle oder Formular
    meldung: str


@dataclass
class Rohtabelle:
    spalten: list[str]
    zeilen: list[tuple[int | None, dict]]  # (Zeilennummer, {Spalte: Rohwert})


class DateiFehler(Exception):
    """Die Datei lässt sich gar nicht erst lesen."""


# --------------------------------------------------------------------- Lesen

def _ist_leer(wert) -> bool:
    return wert is None or str(wert).strip() == ""


def _rohtabelle(nummerierte_zeilen: list[tuple[int, list]]) -> Rohtabelle:
    """Erste Zeile = Spaltennamen. Ganz leere Zeilen werden übersprungen."""
    if not nummerierte_zeilen:
        return Rohtabelle([], [])
    kopf = [str(wert or "").strip().lower() for wert in nummerierte_zeilen[0][1]]
    zeilen = [
        (nummer, dict(zip(kopf, werte)))
        for nummer, werte in nummerierte_zeilen[1:]
        if not all(_ist_leer(wert) for wert in werte)
    ]
    return Rohtabelle([k for k in kopf if k], zeilen)


def lese_excel(inhalt: bytes) -> dict[str, Rohtabelle]:
    """Liest alle Blätter, die wie eine unserer Tabellen heißen."""
    try:
        mappe = openpyxl.load_workbook(io.BytesIO(inhalt), data_only=True)
    except Exception as fehler:
        raise DateiFehler("Die Datei ist keine lesbare Excel-Datei (.xlsx).") from fehler

    tabellen = {}
    for blatt in mappe.worksheets:
        name = blatt.title.strip().lower()
        if name in TABELLEN:
            zeilen = [(nr, list(z)) for nr, z in enumerate(blatt.iter_rows(values_only=True), start=1)]
            tabellen[name] = _rohtabelle(zeilen)
    if not tabellen:
        raise DateiFehler("Kein passendes Blatt gefunden. Erwartet: " + ", ".join(TABELLEN) + ".")
    return tabellen


def lese_csv(inhalt: bytes, tabelle: str) -> dict[str, Rohtabelle]:
    """Liest eine CSV-Datei für genau eine Tabelle. Trennzeichen: Semikolon oder Komma."""
    try:
        text = inhalt.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = inhalt.decode("cp1252", errors="replace")  # ältere deutsche Excel-Exporte
    kopfzeile = text.split("\n", 1)[0]
    trennzeichen = ";" if ";" in kopfzeile else ","
    leser = csv.reader(io.StringIO(text), delimiter=trennzeichen)
    try:
        return {tabelle: _rohtabelle([(leser.line_num, zeile) for zeile in leser])}
    except csv.Error as fehler:
        raise DateiFehler("Die Datei ist keine lesbare CSV-Datei.") from fehler


def passende_tabelle(roh: Rohtabelle) -> str:
    """Zu welcher Tabelle passen die Spaltennamen am besten?"""
    def treffer(tabelle: str) -> float:
        erwartet = set(TABELLEN[tabelle])
        return len(erwartet & set(roh.spalten)) / len(erwartet)

    return max(TABELLEN, key=treffer)


# -------------------------------------------------------------- Werte prüfen

def _als_text(wert) -> str:
    if isinstance(wert, float) and wert.is_integer():
        wert = int(wert)  # Excel speichert die ID 1 als 1.0
    return str(wert).strip()


def _als_zahl(wert, spalte: Spalte) -> float:
    if isinstance(wert, (bool, date)):
        raise ValueError("ist keine Zahl")
    zahl = float(wert) if isinstance(wert, (int, float)) else f.zahl_lesen(str(wert))
    if zahl < 0:
        raise ValueError("darf nicht negativ sein")
    if zahl == 0 and not spalte.minimum_erlaubt:
        raise ValueError("muss größer als 0 sein")
    if not spalte.minimum <= zahl <= spalte.maximum:
        stellen = 2 if spalte.maximum < 1 else 0
        text = f"muss zwischen {f.zahl(spalte.minimum)} und {f.zahl(spalte.maximum, stellen)} liegen"
        raise ValueError(text + (" (2 % = 0,02)" if spalte.maximum < 1 else ""))
    return zahl


def _als_datum(wert) -> str:
    if isinstance(wert, datetime):
        return wert.date().isoformat()
    if isinstance(wert, date):
        return wert.isoformat()
    for muster in ("%d.%m.%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(str(wert).strip(), muster).date().isoformat()
        except ValueError:
            continue
    raise ValueError("ist kein gültiges Datum (TT.MM.JJJJ)")


def _umwandeln(wert, spalte: Spalte):
    """Wandelt einen Rohwert in den Datenbanktyp um oder wirft ValueError."""
    if spalte.art == "text":
        return _als_text(wert)
    if spalte.art == "datum":
        return _als_datum(wert)
    if spalte.art == "waehrung":
        waehrung = _als_text(wert).upper()
        if waehrung not in ("EUR", "USD"):
            raise ValueError(f"„{waehrung}“ ist unbekannt, erlaubt sind EUR und USD")
        return waehrung
    if spalte.art == "ja_nein":
        antworten = {"ja": 1, "nein": 0, "1": 1, "0": 0, "true": 1, "false": 0}
        antwort = _als_text(wert).lower()
        if antwort not in antworten:
            raise ValueError("muss „ja“ oder „nein“ sein")
        return antworten[antwort]
    zahl = _als_zahl(wert, spalte)
    if spalte.art == "ganzzahl":
        if not zahl.is_integer():
            raise ValueError("muss eine ganze Zahl sein")
        return int(zahl)
    return zahl


# ----------------------------------------------------------- Tabellen prüfen

def _pruefe_werte(tabelle: str, roh: Rohtabelle) -> tuple[list[tuple[int, dict]], list[Fehler]]:
    """Prüft Spalten und Einzelwerte. Fehlerhafte Werte fehlen im Ergebnis."""
    spalten = TABELLEN[tabelle]
    fehlend = [name for name in spalten if name not in roh.spalten]
    if fehlend:
        return [], [Fehler(tabelle, 1, f"Pflichtspalte fehlt: {', '.join(fehlend)}")]
    doppelt = [name for name in spalten if roh.spalten.count(name) > 1]
    if doppelt:
        return [], [Fehler(tabelle, 1, f"Spalte kommt mehrfach vor: {', '.join(doppelt)}")]
    if not roh.zeilen and tabelle not in DARF_LEER_SEIN:
        return [], [Fehler(tabelle, None, "Die Tabelle enthält keine Daten")]

    zeilen, fehler = [], []
    for nummer, rohzeile in roh.zeilen:
        zeile = {}
        for name, spalte in spalten.items():
            wert = rohzeile.get(name)
            if _ist_leer(wert):
                fehler.append(Fehler(tabelle, nummer, f"{name}: Wert fehlt"))
                continue
            try:
                zeile[name] = _umwandeln(wert, spalte)
            except ValueError as problem:
                fehler.append(Fehler(tabelle, nummer, f"{name}: {problem}"))
        if zeile.get("reklamation_stueck", 0) > zeile.get("menge", float("inf")):
            fehler.append(Fehler(tabelle, nummer, "reklamation_stueck: darf nicht größer als menge sein"))
        zeilen.append((nummer, zeile))
    return zeilen, fehler


def _pruefe_duplikate(tabelle: str, zeilen: list[tuple[int, dict]]) -> list[Fehler]:
    fehler = []
    for schluessel in EINDEUTIG[tabelle]:
        gesehen = {}
        for nummer, zeile in zeilen:
            if not all(name in zeile for name in schluessel):
                continue  # Wert fehlt oder ist ungültig, das ist schon gemeldet
            wert = tuple(zeile[name] for name in schluessel)
            if wert in gesehen:
                ort = f"steht schon in Zeile {gesehen[wert]}" if gesehen[wert] else "gibt es schon"
                fehler.append(Fehler(
                    tabelle, nummer, f"Duplikat: {' + '.join(schluessel)} „{' + '.join(map(str, wert))}“ {ort}",
                ))
            else:
                gesehen[wert] = nummer
    return fehler


def _pruefe_verweise(
    conn: sqlite3.Connection, geprueft: dict[str, list[tuple[int, dict]]]
) -> list[Fehler]:
    """Prüft IDs gegen den Stand NACH dem Import: Datei, sonst Datenbank."""
    def ids(tabelle, spalte):
        if tabelle in geprueft:
            return {zeile[spalte] for _, zeile in geprueft[tabelle] if spalte in zeile}
        return set(datenbank.abfrage(conn, f"tabelle_{tabelle}")[spalte])

    fehler = []
    for spalte, (eltern, verwendet_in) in VERWEISE.items():
        bekannt = ids(eltern, spalte)
        for tabelle in verwendet_in:
            if tabelle in geprueft:
                fehler += [
                    Fehler(tabelle, nummer, f"{spalte}: „{zeile[spalte]}“ gibt es nicht in {eltern}")
                    for nummer, zeile in geprueft[tabelle]
                    if spalte in zeile and zeile[spalte] not in bekannt
                ]
            elif eltern in geprueft:
                for wert in sorted(ids(tabelle, spalte) - bekannt):
                    fehler.append(Fehler(
                        eltern, None,
                        f"{spalte} „{wert}“ fehlt, wird aber in den gespeicherten {tabelle} noch verwendet",
                    ))
    return fehler


def _staffeln_mitnehmen(conn: sqlite3.Connection, geprueft: dict[str, list[tuple[int, dict]]]) -> None:
    """Staffelpreise gehören zum Angebot. Verschwindet ein Angebot, entfallen auch seine Stufen."""
    if "angebote" not in geprueft or "staffelpreise" in geprueft:
        return
    angebote = {zeile.get("angebot_id") for _, zeile in geprueft["angebote"]}
    bisher = datenbank.abfrage(conn, "tabelle_staffelpreise").to_dict("records")
    bleiben = [(None, zeile) for zeile in bisher if zeile["angebot_id"] in angebote]
    if len(bleiben) < len(bisher):
        geprueft["staffelpreise"] = bleiben


def pruefen(
    conn: sqlite3.Connection, rohdaten: dict[str, Rohtabelle]
) -> tuple[dict[str, list[dict]], list[Fehler]]:
    """Prüft alle Tabellen. Nur wenn die Fehlerliste leer ist, darf gespeichert werden."""
    geprueft, fehler = {}, []
    for tabelle, roh in rohdaten.items():
        zeilen, neue_fehler = _pruefe_werte(tabelle, roh)
        geprueft[tabelle] = zeilen
        fehler += neue_fehler + _pruefe_duplikate(tabelle, zeilen)

    # Fehlt eine ganze Spalte, wären Folgefehler bei den Verweisen nur verwirrend.
    lesbar = all(zeilen or not rohdaten[tabelle].zeilen for tabelle, zeilen in geprueft.items())
    if lesbar:
        _staffeln_mitnehmen(conn, geprueft)
        fehler += _pruefe_verweise(conn, geprueft)

    fehler.sort(key=lambda x: (list(TABELLEN).index(x.tabelle), x.zeile or 0))
    return {tabelle: [zeile for _, zeile in zeilen] for tabelle, zeilen in geprueft.items()}, fehler
