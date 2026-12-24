"""Rechnet die Auswertungen in Python nach und vergleicht sie mit dem SQL-Ergebnis."""

import pytest

from src import datenbank, demodaten


# Kontrollwerte zur Übungsdatei, vom Auftraggeber vorgegeben: nicht ändern.
def test_kontrollwerte_bestellhistorie(conn):
    volumen_sql = datenbank.abfrage(conn, "einkaufsvolumen_lieferant", datenbank.bestellfilter()).set_index("lieferant_id")
    verzug_sql = datenbank.abfrage(conn, "lieferverzug_lieferant", datenbank.bestellfilter()).set_index("lieferant_id")
    ids = ["L1", "L2", "L3"]
    assert list(volumen_sql.loc[ids, "bestellungen"]) == [31, 49, 40]
    assert [round(v, 2) for v in volumen_sql.loc[ids, "volumen_eur"]] == [296400.00, 98853.00, 31492.70]
    assert [round(v, 2) for v in verzug_sql.loc[ids, "verzug_durchschnitt"]] == [5.77, 1.39, 0.35]


def je_lieferant(funktion):
    ergebnis = {}
    for lieferant_id in ("L1", "L2", "L3"):
        zeilen = [b for b in demodaten.alle_tabellen()["bestellungen"] if b["lieferant_id"] == lieferant_id]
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
    daten = datenbank.abfrage(conn, abfrage, datenbank.bestellfilter()).set_index("lieferant_id")[spalte].to_dict()
    assert daten == je_lieferant(funktion)


def test_monatssumme_entspricht_gesamtvolumen(conn):
    monate = datenbank.abfrage(conn, "einkaufsvolumen_monat", datenbank.bestellfilter())
    assert monate["volumen_eur"].sum() == pytest.approx(volumen(demodaten.alle_tabellen()["bestellungen"]))
    assert monate["monat"].between("2026-01", "2026-12").all()
