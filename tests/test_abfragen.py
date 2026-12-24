"""Rechnet die Auswertungen in Python nach und vergleicht sie mit dem SQL-Ergebnis."""

import pytest

from src import datenbank, demodaten


def je_lieferant(funktion):
    ergebnis = {}
    for lieferant_id in ("L1", "L2", "L3"):
        zeilen = [b for b in demodaten.bestellungen() if b["lieferant_id"] == lieferant_id]
        ergebnis[lieferant_id] = pytest.approx(funktion(zeilen))
    return ergebnis


def volumen(zeilen):
    return sum(z["menge"] * z["stueckpreis_eur"] for z in zeilen)


@pytest.mark.parametrize("abfrage,spalte,funktion", [
    ("einkaufsvolumen_lieferant", "volumen_eur", volumen),
    ("lieferverzug_lieferant", "verzug_durchschnitt",
     lambda z: sum(b["verzug_tage"] for b in z) / len(z)),
    ("reklamationsquote_lieferant", "reklamationsquote",
     lambda z: sum(b["reklamation_stueck"] for b in z) / sum(b["menge"] for b in z)),
])
def test_auswertung_je_lieferant(conn, abfrage, spalte, funktion):
    daten = datenbank.abfrage(conn, abfrage).set_index("lieferant_id")[spalte].to_dict()
    assert daten == je_lieferant(funktion)


def test_monatssumme_entspricht_gesamtvolumen(conn):
    monate = datenbank.abfrage(conn, "einkaufsvolumen_monat")
    assert monate["volumen_eur"].sum() == pytest.approx(volumen(demodaten.bestellungen()))
    assert monate["monat"].between("2026-01", "2026-12").all()
