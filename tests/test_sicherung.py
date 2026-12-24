"""Sicherung: alles kommt genau so zurück, und kaputte Dateien ändern nichts."""

import json

import pytest

from src import datenbank, sicherung


def test_hin_und_zurueck(conn):
    datenbank.farbnummern(conn)
    _, tabellen = sicherung.lesen(sicherung.erstellen(conn))
    assert set(tabellen) == set(datenbank.EINFUEGEN)
    for tabelle, zeilen in tabellen.items():
        assert zeilen == datenbank.abfrage(conn, f"tabelle_{tabelle}").to_dict("records")
    assert sicherung.erstellen(conn) == sicherung.erstellen(conn)


def test_sicherung_nennt_jede_tabelle_der_datenbank(conn):
    """Kommt eine Tabelle dazu, darf sie in der Sicherung nicht vergessen werden."""
    namen = {z[0] for z in conn.execute("SELECT name FROM sqlite_schema WHERE type = 'table'")}
    assert namen == set(datenbank.EINFUEGEN)


def test_aeltere_sicherung_ohne_staffelpreise(conn):
    inhalt = json.loads(sicherung.erstellen(conn))
    inhalt["version"] = 1
    del inhalt["tabellen"]["staffelpreise"]
    assert sicherung.lesen(json.dumps(inhalt).encode())[1]["staffelpreise"] == []


def veraendert(conn, aendern) -> bytes:
    inhalt = json.loads(sicherung.erstellen(conn))
    aendern(inhalt)
    return json.dumps(inhalt).encode()


@pytest.mark.parametrize("aendern,meldung", [
    (lambda i: i.update(format="x"), "keine Sicherung aus dem"),
    (lambda i: i.update(version=99), "neueren Version"),
    (lambda i: i.update(tabellen=[]), "unvollständig"),
    (lambda i: i["tabellen"]["angebote"][0].update(preis=-1), "beschädigt"),
    (lambda i: i["tabellen"]["angebote"][0].update(preis="abc"), "beschädigt"),
    (lambda i: i["tabellen"]["angebote"][0].update(preis=float("inf")), "beschädigt"),
    (lambda i: i["tabellen"]["angebote"][0].update(preis=[1]), "beschädigt"),
    (lambda i: i["tabellen"]["angebote"][0].update(lieferant_id="L9"), "beschädigt"),
    (lambda i: i["tabellen"]["angebote"][0].pop("preis"), "beschädigt"),
    (lambda i: i["tabellen"]["bestellungen"].append(5), "beschädigt"),
    (lambda i: i["tabellen"]["bestellungen"][0].update(menge=10**30), "beschädigt"),
    (lambda i: i["tabellen"].update(lieferanten=[]), "beschädigt"),
    (lambda i: i["tabellen"].update(lieferanten=None), "beschädigt"),
])
def test_kaputte_sicherung(conn, aendern, meldung):
    with pytest.raises(sicherung.SicherungsFehler, match=meldung):
        sicherung.lesen(veraendert(conn, aendern))


@pytest.mark.parametrize("datei", [b"", b"abc", b"\xff\xfe", b"[]", b"null", b"[" * 100_000])
def test_keine_json_datei(datei):
    with pytest.raises(sicherung.SicherungsFehler):
        sicherung.lesen(datei)
