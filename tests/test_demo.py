"""Online-Demo: getrennte Datenbanken je Besucher, lokal ändert sich nichts."""

import os
import time

import pytest
from streamlit.testing.v1 import AppTest

from src import datenbank, demo


@pytest.fixture(autouse=True)
def eigene_ordner(tmp_path, monkeypatch):
    monkeypatch.setattr(demo, "ORDNER", tmp_path / "demo")
    monkeypatch.setattr(datenbank, "DB_PFAD", tmp_path / "lokal.db")


def besuch() -> AppTest:
    test = AppTest.from_file("../app.py", default_timeout=30).run()
    assert not test.exception and not test.error
    return test


def text(test: AppTest) -> str:
    return " ".join(h.proto.body for h in test.get("html"))


def test_zwei_besucher_aendern_sich_nichts(monkeypatch):
    monkeypatch.setenv("DEMO_MODUS", "1")
    erster, zweiter = besuch(), besuch()
    assert demo.HINWEIS in text(erster)
    dateien = [demo.ORDNER / t.session_state["demo_datei"] for t in (erster, zweiter)]
    assert dateien[0] != dateien[1]
    with datenbank.verbindung(dateien[0]) as conn:
        datenbank.tabellen_ersetzen(conn, {t: [] for t in datenbank.EINFUEGEN})
    erster.run()
    zweiter.run()
    assert "KabelPol" not in text(erster) and "KabelPol" in text(zweiter)
    assert not datenbank.DB_PFAD.exists()


def test_alte_dateien_verschwinden(monkeypatch):
    monkeypatch.setenv("DEMO_MODUS", "1")
    demo.ORDNER.mkdir()
    alt, neu = demo.ORDNER / "alt.db", demo.ORDNER / "neu.db"
    alt.touch()
    neu.touch()
    frueher = time.time() - demo.AUFBEWAHREN - 60
    os.utime(alt, (frueher, frueher))
    besuch()
    assert not alt.exists() and neu.exists()


@pytest.mark.parametrize("wert", [None, "", "0"])
def test_lokal_bleibt_alles_gleich(monkeypatch, wert):
    monkeypatch.delenv("DEMO_MODUS", raising=False)
    if wert is not None:
        monkeypatch.setenv("DEMO_MODUS", wert)
    test = besuch()
    assert datenbank.DB_PFAD.exists() and not demo.ORDNER.exists()
    assert demo.HINWEIS not in text(test)
