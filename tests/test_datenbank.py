import sqlite3

import pytest

from src import datenbank, demodaten


def test_demodaten_vollstaendig(conn):
    anzahl = {t: len(datenbank.abfrage(conn, f"tabelle_{t}")) for t in datenbank.EINFUEGEN}
    assert anzahl == {"lieferanten": 3, "artikel": 3, "angebote": 9, "bestellungen": 120}


def test_bestellungen_sind_reproduzierbar_und_aus_2026():
    assert demodaten.bestellungen() == demodaten.bestellungen()
    assert all(b["bestelldatum"].startswith("2026-") for b in demodaten.bestellungen())


def test_bestellungen_halten_mindestmenge_ein():
    for b in demodaten.bestellungen():
        assert b["menge"] >= demodaten.MINDESTMENGE[b["lieferant_id"]]


@pytest.mark.parametrize("befehl", [
    "INSERT INTO angebote VALUES ('P99', 'L9', 'A1', 1.0, 'EUR', 1)",    # Lieferant fehlt
    "INSERT INTO angebote VALUES ('P99', 'L1', 'A1', 1.0, 'EUR', 1)",    # Paar doppelt
    "UPDATE angebote SET preis = 0",
    "UPDATE angebote SET waehrung = 'GBP'",
    "UPDATE lieferanten SET ist_eu = 2",
    "UPDATE bestellungen SET bestelldatum = '24.12.2026'",
    "UPDATE bestellungen SET reklamation_stueck = menge + 1",
    "DELETE FROM lieferanten WHERE lieferant_id = 'L1'",
])
def test_datenbank_lehnt_ungueltige_werte_ab(conn, befehl):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(befehl)


def test_ersetzen_ist_eine_transaktion(conn):
    kaputt = [dict(a, preis=-1) if a["angebot_id"] == "P9" else a for a in demodaten.angebote()]
    kaputt[0] = dict(kaputt[0], preis=99.0)
    with pytest.raises(sqlite3.IntegrityError):
        datenbank.tabellen_ersetzen(conn, {"angebote": kaputt})
    preise = datenbank.abfrage(conn, "tabelle_angebote")["preis"]
    assert len(preise) == 9
    assert 99.0 not in list(preise)


def test_verwaiste_verweise_werden_zurueckgerollt(conn):
    with pytest.raises(sqlite3.IntegrityError):
        datenbank.tabellen_ersetzen(conn, {"lieferanten": demodaten.LIEFERANTEN[:1]})
    assert len(datenbank.abfrage(conn, "tabelle_lieferanten")) == 3


def test_datei_bleibt_erhalten(tmp_path):
    pfad = tmp_path / "test.db"
    with datenbank.verbindung(pfad) as conn:
        datenbank.tabellen_ersetzen(conn, {"bestellungen": []})
    with datenbank.verbindung(pfad) as conn:
        assert datenbank.abfrage(conn, "tabelle_bestellungen").empty


def test_jede_abfrage_nennt_ihre_geschaeftsfrage():
    for datei in (datenbank.SQL_ORDNER / "abfragen").glob("*.sql"):
        assert datei.read_text(encoding="utf-8").startswith("-- Frage:"), datei.name
