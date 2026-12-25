"""Deutsche Schreibweise für Zahlen, Währung und Datum: anzeigen und einlesen."""

import re
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

MONATE = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]
MONATE_LANG = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September",
               "Oktober", "November", "Dezember"]


def zahl(wert: float, stellen: int = 0) -> str:
    """1234.5 -> '1.234,50' (bei stellen=2)"""
    text = f"{wert:,.{stellen}f}"
    if float(text.replace(",", "")) == 0:
        text = text.lstrip("-")  # kein '-0,00'
    return text.replace(",", "_").replace(".", ",").replace("_", ".")


def euro(wert: float, stellen: int = 2) -> str:
    return f"{zahl(wert, stellen)} €"


def stellen(*gruppen) -> int:
    """Wie viele Nachkommastellen brauchen Preise? So wenige wie möglich, mindestens 2, höchstens 4.

    Zwei verschiedene Preise derselben Gruppe dürfen nicht gleich aussehen.
    """
    for anzahl_stellen in (2, 3):
        if all(len({zahl(w, anzahl_stellen) for w in g}) == len({round(w, 9) for w in g})
               for g in map(list, gruppen)):
            return anzahl_stellen
    return 4


def kipppunkt(wert: float, jetzt: float) -> str:
    """Zwei Nachkommastellen. Mehr nur, wenn der Wert sonst wie der heutige aussieht."""
    return zahl(wert, stellen([wert, jetzt]))


def kurs(wert: float) -> str:
    """Mindestens zwei, höchstens vier Nachkommastellen: 1.15 -> '1,15', 1.3252 -> '1,3252'"""
    ganze, stellen = zahl(wert, 4).split(",")
    return f"{ganze},{stellen.rstrip('0').ljust(2, '0')}"


def geschuetzt(text: str) -> str:
    """Geschützte Leerzeichen, damit '6,7 %' oder '2,47 €' nicht am Zeilenende getrennt wird."""
    return re.sub(r"(?<=[\d…]) (?=[%€])", "\u00a0", text)


def prozent(anteil: float, stellen: int = 1) -> str:
    """0.067 -> '6,7 %'"""
    return f"{zahl(anteil * 100, stellen)} %"


def anzahl(wert: int, einzahl: str, mehrzahl: str) -> str:
    """1 -> '1 Bestellung', 1200 -> '1.200 Bestellungen'"""
    return f"{zahl(wert)} {einzahl if wert == 1 else mehrzahl}"


def mit_vorzeichen(wert: float, formatierung, *argumente) -> str:
    """Stellt positiven Werten ein Plus voran: '+0,25 €'"""
    text = formatierung(wert, *argumente)
    ist_null = not re.search(r"[1-9]", text)
    return text if wert < 0 or ist_null else f"+{text}"


def heute(jetzt: datetime | None = None) -> date:
    """Das Datum in Deutschland. Der Server der Online-Demo rechnet in UTC und wäre nachts noch beim Vortag."""
    return (jetzt or datetime.now(UTC)).astimezone(ZoneInfo("Europe/Berlin")).date()


def datum(iso_text: str) -> str:
    """'2026-12-24' -> '24.12.2026'"""
    return date.fromisoformat(iso_text).strftime("%d.%m.%Y")


def monat(iso_monat: str, lang: bool = False) -> str:
    """'2026-03' -> 'Mär 2026' oder 'März 2026'"""
    jahr, nummer = iso_monat.split("-")
    return f"{(MONATE_LANG if lang else MONATE)[int(nummer) - 1]} {jahr}"


def ganzzahl_lesen(text: str) -> int:
    """Liest eine Stückzahl. Hier ist '1.000' eindeutig, weil es keine halben Stücke gibt."""
    text = text.strip()
    if re.fullmatch(r"\d+|\d{1,3}(\.\d{3})+", text):
        return int(text.replace(".", ""))
    raise ValueError(f"„{text}“ ist keine ganze Zahl" if text else "Bitte eine Zahl eingeben")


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
