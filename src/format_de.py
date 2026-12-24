"""Deutsche Schreibweise für Zahlen, Währung und Datum: anzeigen und einlesen."""

import re
from datetime import date

MONATE = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]


def zahl(wert: float, stellen: int = 0) -> str:
    """1234.5 -> '1.234,50' (bei stellen=2)"""
    text = f"{wert:,.{stellen}f}"
    if float(text.replace(",", "")) == 0:
        text = text.lstrip("-")  # kein '-0,00'
    return text.replace(",", "_").replace(".", ",").replace("_", ".")


def euro(wert: float, stellen: int = 2) -> str:
    return f"{zahl(wert, stellen)} €"


def prozent(anteil: float, stellen: int = 1) -> str:
    """0.067 -> '6,7 %'"""
    return f"{zahl(anteil * 100, stellen)} %"


def mit_vorzeichen(wert: float, formatierung, *argumente) -> str:
    """Stellt positiven Werten ein Plus voran: '+0,25 €'"""
    text = formatierung(wert, *argumente)
    ist_null = not re.search(r"[1-9]", text)
    return text if wert < 0 or ist_null else f"+{text}"


def datum(iso_text: str) -> str:
    """'2026-12-24' -> '24.12.2026'"""
    return date.fromisoformat(iso_text).strftime("%d.%m.%Y")


def monat(iso_monat: str) -> str:
    """'2026-03' -> 'Mär 2026'"""
    jahr, nummer = iso_monat.split("-")
    return f"{MONATE[int(nummer) - 1]} {jahr}"


def zahl_lesen(text: str) -> float:
    """Liest '1.234,56', '1234,56' und '1234.56'. Mehrdeutiges wie '1.234' wird abgelehnt."""
    text = text.strip()
    if re.fullmatch(r"-?\d+", text):
        return float(text)
    if re.fullmatch(r"-?(\d+|\d{1,3}(\.\d{3})+),\d+", text):
        return float(text.replace(".", "").replace(",", "."))
    if re.fullmatch(r"-?[1-9]\d{0,2}(\.\d{3})+", text):
        raise ValueError(f"„{text}“ ist mehrdeutig, bitte ohne Tausenderpunkt schreiben")
    if re.fullmatch(r"-?\d+\.\d+", text):
        return float(text)
    raise ValueError(f"„{text}“ ist keine Zahl")
