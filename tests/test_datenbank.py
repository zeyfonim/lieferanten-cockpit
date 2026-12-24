import sqlite3

import pytest

from src import datenbank, demodaten


def test_demodaten_vollstaendig(conn):
    anzahl = {t: len(datenbank.abfrage(conn, f"tabelle_{t}")) for t in datenbank.EINFUEGEN}
    assert anzahl == {"lieferanten": 3, "artikel": 3, "angebote": 9, "staffelpreise": 1, "bestellungen": 120, "szenarien": 0,
                      "lieferant_farben": 0}


def test_demodaten_lesen_veraendert_die_datei_nicht():
    vorher = demodaten.DATEI.read_bytes()
    demodaten.alle_tabellen()
    assert demodaten.DATEI.read_bytes() == vorher


def test_demodaten_werte_aus_excel():
    daten = demodaten.alle_tabellen()
    assert [z["ist_eu"] for z in daten["lieferanten"]] == [0, 1, 1]
    assert [z["importfracht_je_stueck"] for z in daten["artikel"]] == [0.10, 0.35, 0.25]
    assert daten["bestellungen"][0] == {
        "bestell_id": "B001", "bestelldatum": "2026-01-16", "lieferant_id": "L1",
        "artikel_id": "A1", "menge": 2000, "stueckpreis_eur": 1.78, "verzug_tage": 6,
        "reklamation_stueck": 25,
    }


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
    angebote = demodaten.alle_tabellen()["angebote"]
    kaputt = [dict(a, preis=-1) if a["angebot_id"] == "AN09" else a for a in angebote]
    kaputt[0] = dict(kaputt[0], preis=99.0)
    with pytest.raises(sqlite3.IntegrityError):
        datenbank.tabellen_ersetzen(conn, {"angebote": kaputt})
    preise = datenbank.abfrage(conn, "tabelle_angebote")["preis"]
    assert len(preise) == 9
    assert 99.0 not in list(preise)


def test_verwaiste_verweise_werden_zurueckgerollt(conn):
    nur_einer = demodaten.alle_tabellen()["lieferanten"][:1]
    with pytest.raises(sqlite3.IntegrityError):
        datenbank.tabellen_ersetzen(conn, {"lieferanten": nur_einer})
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


def test_leere_datenbank_bleibt_leer(tmp_path):
    pfad = tmp_path / "leer.db"
    with datenbank.verbindung(pfad) as conn:
        datenbank.tabellen_ersetzen(conn, {t: [] for t in datenbank.EINFUEGEN})
    with datenbank.verbindung(pfad) as conn:
        assert datenbank.abfrage(conn, "tabelle_lieferanten").empty
