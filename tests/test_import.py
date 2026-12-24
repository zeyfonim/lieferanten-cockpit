import io
from datetime import date

import openpyxl
import pytest

from src import datenbank, demodaten, export_excel
from src import import_excel as imp


def excel(aendern) -> bytes:
    """Nimmt die Vorlage mit Demodaten, wendet eine Änderung an und speichert."""
    with datenbank.verbindung(":memory:") as conn:
        mappe = openpyxl.load_workbook(io.BytesIO(export_excel.vorlage(conn)))
    aendern(mappe)
    puffer = io.BytesIO()
    mappe.save(puffer)
    return puffer.getvalue()


def fehler_nach(conn, aendern) -> list[tuple]:
    _, fehler = imp.pruefen(conn, imp.lese_excel(excel(aendern)))
    return [(x.tabelle, x.zeile, x.meldung) for x in fehler]


def setze(blatt, zelle, wert):
    return lambda mappe: mappe[blatt].__setitem__(zelle, wert)


def test_vorlage_hin_und_zurueck(conn):
    daten, fehler = imp.pruefen(conn, imp.lese_excel(excel(lambda m: None)))
    assert fehler == []
    for tabelle, zeilen in demodaten.alle_tabellen().items():
        schluessel = list(zeilen[0])[0]
        assert sorted(daten[tabelle], key=lambda z: z[schluessel]) == sorted(
            zeilen, key=lambda z: z[schluessel])
    datenbank.tabellen_ersetzen(conn, daten)
    assert len(datenbank.abfrage(conn, "tabelle_bestellungen")) == 120


# Blatt angebote: A=angebot_id B=lieferant_id C=artikel_id D=preis E=waehrung F=mindestmenge
@pytest.mark.parametrize("zelle,wert,teil", [
    ("D3", None, "preis: Wert fehlt"),
    ("D3", -1, "preis: darf nicht negativ sein"),
    ("D3", 0, "preis: muss größer als 0 sein"),
    ("D3", "abc", "ist keine Zahl"),
    ("D3", "1.234", "mehrdeutig"),
    ("D3", True, "ist keine Zahl"),
    ("D3", date(2026, 1, 2), "ist keine Zahl"),
    ("E3", "GBP", "„GBP“ ist unbekannt"),
    ("F3", 1.5, "ganze Zahl"),
    ("F3", 0, "muss zwischen 1"),
    ("B3", "L9", "„L9“ gibt es nicht in lieferanten"),
    ("C3", "A9", "„A9“ gibt es nicht in artikel"),
    ("A3", "AN01", "Duplikat: angebot_id „AN01“ steht schon in Zeile 2"),
    ("B3", "L1", "Duplikat: lieferant_id + artikel_id"),
])
def test_fehler_mit_zeilennummer(conn, zelle, wert, teil):
    fehler = [x for x in fehler_nach(conn, setze("angebote", zelle, wert)) if x[0] == "angebote"]
    assert len(fehler) == 1
    assert fehler[0][:2] == ("angebote", 3)
    assert teil in fehler[0][2]


@pytest.mark.parametrize("blatt,zelle,wert,teil", [
    ("bestellungen", "B2", "31.02.2026", "kein gültiges Datum"),
    ("bestellungen", "H2", 999999, "nicht größer als menge"),
    ("lieferanten", "D2", "vielleicht", "„ja“ oder „nein“"),
    ("lieferanten", "E2", 2, "2 % = 0,02"),
    ("lieferanten", "I2", 11, "zwischen 0 und 10"),
])
def test_weitere_fehler(conn, blatt, zelle, wert, teil):
    fehler = fehler_nach(conn, setze(blatt, zelle, wert))
    assert [(x[0], x[1]) for x in fehler] == [(blatt, 2)]
    assert teil in fehler[0][2]


def test_fehlende_pflichtspalte(conn):
    fehler = fehler_nach(conn, lambda m: m["angebote"].delete_cols(4))
    assert fehler == [("angebote", 1, "Pflichtspalte fehlt: preis")]


def test_leere_zeilen_verschieben_die_zeilennummer_nicht(conn):
    def aendern(mappe):
        mappe["angebote"].insert_rows(3)
        mappe["angebote"]["D4"] = -5
    assert fehler_nach(conn, aendern) == [("angebote", 4, "preis: darf nicht negativ sein")]


def test_mehrere_fehler_werden_alle_gemeldet(conn):
    def aendern(mappe):
        mappe["angebote"]["D2"] = -5
        mappe["angebote"]["E5"] = "CHF"
        mappe["artikel"]["B2"] = None
    assert [x[:2] for x in fehler_nach(conn, aendern)] == [
        ("artikel", 2), ("angebote", 2), ("angebote", 5)]


def test_noch_verwendeter_lieferant_darf_nicht_verschwinden(conn):
    def aendern(mappe):
        mappe["lieferanten"].delete_rows(2)
        del mappe["angebote"], mappe["bestellungen"]
    fehler = fehler_nach(conn, aendern)
    assert len(fehler) == 2
    assert all(x[1] is None and "„L1“ fehlt" in x[2] for x in fehler)


def test_staffelpreise(conn):
    def pruefen(zeilen):
        return imp.pruefen(conn, imp.lese_csv(("angebot_id;ab_menge;preis\n" + zeilen).encode(), "staffelpreise"))

    assert pruefen("AN04;5000;2,05\n")[0] == {"staffelpreise": [{"angebot_id": "AN04", "ab_menge": 5000, "preis": 2.05}]}
    for zeilen, meldung in [("AN04;1;2\n", "muss zwischen 2"), ("AN99;50;2\n", "„AN99“ gibt es nicht in angebote"),
                            ("AN04;50;2\nAN04;50;3\n", "Duplikat: angebot_id + ab_menge „AN04 + 50“")]:
        assert meldung in pruefen(zeilen)[1][-1].meldung


def test_stufen_entfallen_mit_ihrem_angebot(conn):
    daten, fehler = imp.pruefen(conn, imp.lese_csv((CSV_KOPF + "P1;L1;A1;2;EUR;1\n").encode(), "angebote"))
    assert fehler == [] and daten["staffelpreise"] == []
    datenbank.tabellen_ersetzen(conn, daten)
    assert datenbank.abfrage(conn, "tabelle_staffelpreise").empty


def test_leere_tabelle(conn):
    fehler = fehler_nach(conn, lambda m: m["artikel"].delete_rows(2, 10))
    assert ("artikel", None, "Die Tabelle enthält keine Daten") in fehler
    assert fehler_nach(conn, lambda m: m["bestellungen"].delete_rows(2, 500)) == []


CSV_KOPF = "angebot_id;lieferant_id;artikel_id;preis;waehrung;mindestmenge\n"


@pytest.mark.parametrize("kodierung", ["utf-8", "utf-8-sig", "cp1252"])
def test_csv_mit_deutschen_zahlen(conn, kodierung):
    inhalt = (CSV_KOPF + "Pä;L1;A1;1.234,56;usd;500\n").encode(kodierung)
    daten, fehler = imp.pruefen(conn, imp.lese_csv(inhalt, "angebote"))
    assert fehler == []
    assert daten["angebote"] == [{"angebot_id": "Pä", "lieferant_id": "L1", "artikel_id": "A1",
                                  "preis": 1234.56, "waehrung": "USD", "mindestmenge": 500}]


def test_csv_mit_komma_und_fehler(conn):
    inhalt = (CSV_KOPF.replace(";", ",") + "P1,L1,A1,2.10,USD,500\n\nP2,L2,A1,-1,EUR,1\n").encode()
    _, fehler = imp.pruefen(conn, imp.lese_csv(inhalt, "angebote"))
    assert [(x.zeile, x.meldung) for x in fehler] == [(4, "preis: darf nicht negativ sein")]


def test_unlesbare_dateien():
    with pytest.raises(imp.DateiFehler, match="keine lesbare Excel-Datei"):
        imp.lese_excel(b"kein Excel")
    puffer = io.BytesIO()
    openpyxl.Workbook().save(puffer)
    with pytest.raises(imp.DateiFehler, match="Kein passendes Blatt"):
        imp.lese_excel(puffer.getvalue())
