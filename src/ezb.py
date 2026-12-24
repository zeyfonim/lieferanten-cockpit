"""Offizieller Tageskurs des US-Dollars von der Europäischen Zentralbank."""

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import date

import requests

ADRESSE = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
WARTEN_SEKUNDEN = 8


@dataclass(frozen=True)
class Tageskurs:
    """1 EUR = kurs USD, veröffentlicht am `datum`."""
    kurs: float
    datum: date


class KursFehler(Exception):
    """Der Kurs ist gerade nicht zu bekommen: kein Internet, Störung oder unerwartete Antwort."""


def lesen(inhalt: bytes) -> Tageskurs:
    """Liest Datum und Dollarkurs aus der XML-Datei der EZB."""
    try:
        for tag in ET.fromstring(inhalt).iterfind(".//{*}Cube[@time]"):
            for eintrag in tag.iterfind("{*}Cube[@currency='USD']"):
                kurs = float(eintrag.attrib["rate"])
                if 0.1 <= kurs <= 10:  # auch NaN fällt hier heraus
                    return Tageskurs(kurs, date.fromisoformat(tag.attrib["time"]))
    except (ET.ParseError, KeyError, ValueError) as fehler:
        raise KursFehler("Antwort der EZB nicht lesbar") from fehler
    raise KursFehler("Kein Dollarkurs in der Antwort der EZB")


def laden() -> Tageskurs:
    """Holt den aktuellen Kurs. Jeder Fehler wird zu KursFehler."""
    try:
        antwort = requests.get(ADRESSE, timeout=WARTEN_SEKUNDEN)
        antwort.raise_for_status()
    except requests.RequestException as fehler:
        raise KursFehler("EZB nicht erreichbar") from fehler
    return lesen(antwort.content)
