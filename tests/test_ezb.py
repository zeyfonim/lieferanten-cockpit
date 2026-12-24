"""Kurs der EZB: alles mit festen Antworten, ohne Internet."""

from datetime import date
from types import SimpleNamespace

import pytest
import requests

from src import ezb

XML = """<?xml version="1.0" encoding="UTF-8"?>
<gesmes:Envelope xmlns:gesmes="http://www.gesmes.org/xml/2002-08-01"
 xmlns="http://www.ecb.int/vocabulary/2002-08-01/eurofxref"><Cube><Cube time='2026-12-23'>
<Cube currency='JPY' rate='173.21'/><Cube currency='USD' rate='{}'/></Cube></Cube></gesmes:Envelope>"""


def test_liest_dollarkurs_und_datum():
    assert ezb.lesen(XML.format("1.0695").encode()) == ezb.Tageskurs(1.0695, date(2026, 12, 23))


@pytest.mark.parametrize("inhalt", [
    b"", b"<html>Wartung</html>", b"kein XML", XML.format("abc").encode(), XML.format("0").encode(),
    XML.format("nan").encode(), XML.format("1.1").replace("2026-12-23", "gestern").encode(),
    XML.format("1.1").replace("USD", "GBP").encode(),
])
def test_unbrauchbare_antwort(inhalt):
    with pytest.raises(ezb.KursFehler):
        ezb.lesen(inhalt)


def test_ohne_internet():
    with pytest.raises(ezb.KursFehler):
        ezb.laden()


def test_laden_prueft_status_und_wartet_nicht_ewig(monkeypatch):
    aufruf = {}

    def antwort(status):
        def get(adresse, timeout):
            aufruf.update(adresse=adresse, timeout=timeout)
            a = requests.Response()
            a.status_code, a._content = status, XML.format("1.0695").encode()
            return a
        return get

    monkeypatch.setattr(ezb, "requests", SimpleNamespace(get=antwort(200), RequestException=requests.RequestException))
    assert ezb.laden().kurs == 1.0695
    assert aufruf["adresse"].startswith("https://www.ecb.europa.eu/") and aufruf["timeout"] <= 10
    ezb.requests.get = antwort(503)
    with pytest.raises(ezb.KursFehler):
        ezb.laden()
