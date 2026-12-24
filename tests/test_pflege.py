"""Formulare: gleiche Prüfungen wie beim Import, nichts geht still verloren."""

import pytest

from src import datenbank, pflege

LIEFERANT = {
    "lieferant_id": "L4", "name": "Neu", "land": "Italien", "ist_eu": 1, "skonto": "2", "importfracht_fix": "0",
    "lieferung_abwicklung_fix": "10,50", "lieferzeit_tage": "1.000", "punkte_lieferzeit": "5",
    "punkte_qualitaet": "5", "punkte_risiko": "5",
}


def speichern(conn, tabelle, eingaben, neu=True):
    return pflege.speichern(conn, tabelle, pflege.aus_formular(tabelle, eingaben), neu)


def test_anlegen(conn):
    assert speichern(conn, "lieferanten", LIEFERANT) == []
    zeile = datenbank.abfrage(conn, "tabelle_lieferanten").set_index("lieferant_id").loc["L4"]
    assert (zeile["skonto"], zeile["lieferung_abwicklung_fix"], zeile["lieferzeit_tage"]) == (0.02, 10.5, 1000)


@pytest.mark.parametrize("aenderung,meldung", [
    ({"lieferant_id": "L1"}, "Lieferanten-ID „L1“ gibt es schon"),
    ({"name": "KabelPol"}, "Name „KabelPol“ gibt es schon"),
    ({"name": " "}, "Name: Wert fehlt"),
    ({"skonto": "100"}, "Skonto (%): muss zwischen 0 und 99 liegen"),
    ({"skonto": "abc"}, "Skonto (%): „abc“ ist keine Zahl"),
    ({"punkte_risiko": "11"}, "Punkte Risiko: muss zwischen 0 und 10 liegen"),
    ({"importfracht_fix": "-1"}, "Importfracht fix (€): darf nicht negativ sein"),
    ({"importfracht_fix": "1.234"}, "mehrdeutig"),
    ({"lieferzeit_tage": "1,5"}, "Lieferzeit (Tage): muss eine ganze Zahl sein"),
])
def test_ungueltige_eingaben(conn, aenderung, meldung):
    fehler = speichern(conn, "lieferanten", LIEFERANT | aenderung)
    assert any(meldung in x for x in fehler), fehler
    assert len(datenbank.abfrage(conn, "tabelle_lieferanten")) == 3


def test_aendern_laesst_andere_unveraendert(conn):
    vorher = datenbank.abfrage(conn, "tabelle_angebote")
    zeile = vorher.iloc[0].to_dict()
    eingaben = {k: pflege.eingabetext(k, v) for k, v in zeile.items()} | {"preis": "1.999,99"}
    assert speichern(conn, "angebote", eingaben, neu=False) == []
    nachher = datenbank.abfrage(conn, "tabelle_angebote")
    assert nachher.iloc[0]["preis"] == 1999.99
    assert nachher.iloc[1:].equals(vorher.iloc[1:])


@pytest.mark.parametrize("tabelle", ["lieferanten", "artikel", "angebote", "staffelpreise"])
def test_speichern_ohne_aenderung_veraendert_nichts(conn, tabelle):
    vorher = datenbank.abfrage(conn, f"tabelle_{tabelle}")
    for zeile in vorher.to_dict("records"):
        assert speichern(conn, tabelle, {k: pflege.eingabetext(k, v) for k, v in zeile.items()}, neu=False) == []
    assert datenbank.abfrage(conn, f"tabelle_{tabelle}").equals(vorher)


def test_loeschen_nur_mit_abhaengigen(conn):
    pflege.szenario_speichern(conn, {"name": "S", "artikel_id": "A1", "menge": 1, "kurs": 1.1, "frachtfaktor": 1})
    abhaengig = pflege.abhaengige(conn, "artikel", "A1")
    assert abhaengig["angebote"] == 3 and abhaengig["szenarien"] == 1 and abhaengig["staffelpreise"] == 1
    vorher = len(datenbank.abfrage(conn, "tabelle_bestellungen"))
    datenbank.loeschen(conn, "artikel", "A1")
    assert len(datenbank.abfrage(conn, "tabelle_bestellungen")) == vorher - abhaengig["bestellungen"]
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []


def test_szenario_namen(conn):
    szenario = {"name": " ", "artikel_id": "A1", "menge": 1, "kurs": 1.1, "frachtfaktor": 1}
    assert "Bitte einen Namen" in pflege.szenario_speichern(conn, szenario)
    assert pflege.szenario_speichern(conn, szenario | {"name": "X"}) is None
    assert "gibt es schon" in pflege.szenario_speichern(conn, szenario | {"name": " X "})


def test_naechste_id():
    assert pflege.naechste_id("lieferanten", ["L1", "L3", "Sonder"]) == "L4"
    assert pflege.naechste_id("angebote", ["AN09"]) == "AN10"
    assert pflege.naechste_id("bestellungen", ["B119", "B120"]) == "B121"
    assert pflege.naechste_id("artikel", []) == "A1"


def test_farben_bleiben_beim_loeschen(conn):
    vorher = datenbank.farbnummern(conn)
    datenbank.loeschen(conn, "lieferanten", "L1")
    nachher = datenbank.farbnummern(conn)
    assert nachher == {"L2": vorher["L2"], "L3": vorher["L3"]}
    speichern(conn, "lieferanten", LIEFERANT)
    assert datenbank.farbnummern(conn) == nachher | {"L4": vorher["L1"]}


@pytest.mark.parametrize("suche,treffer", [
    ("", 2), ("kabel", 2), ("POL", 1), ("kabelpol 1000", 1), ("1.000", 1), ("7", 1), ("987", 0), ("24.12", 1),
])
def test_suche(suche, treffer):
    zeilen = [{"t": "B01 24.12.2025 KabelPol 1.000"}, {"t": "B02 01.02.2026 Nordkabel 4.987 7"}]
    assert len(pflege.filtern(zeilen, suche, lambda z: z["t"])) == treffer
