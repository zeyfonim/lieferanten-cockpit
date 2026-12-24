"""Online-Demo: getrennte Datenbanken je Besucher, lokal ändert sich nichts."""

import os
import time

import pytest
import streamlit as st
from streamlit import config
from streamlit.runtime.secrets import Secrets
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


@pytest.fixture
def secrets_datei(tmp_path, monkeypatch):
    """Ein eigener Ort für secrets.toml. Die Datei gibt es zunächst nicht."""
    monkeypatch.delenv("DEMO_MODUS")
    datei = tmp_path / "secrets.toml"
    vorher = config.get_option("secrets.files")
    config.set_option("secrets.files", [str(datei)])
    monkeypatch.setattr(st, "secrets", Secrets())
    yield datei
    config.set_option("secrets.files", vorher)


@pytest.mark.parametrize("inhalt,erwartet", [
    ('DEMO_MODUS = "1"', True), ("DEMO_MODUS = 1", True), ("DEMO_MODUS = true", True),
    ('DEMO_MODUS = "0"', False), ("DEMO_MODUS = false", False), ('ANDERES = "1"', False), ("", False),
])
def test_demo_modus_aus_secrets(secrets_datei, inhalt, erwartet):
    secrets_datei.write_text(inhalt)
    assert demo.aktiv() is erwartet


def test_ohne_secrets_datei_kein_fehler(secrets_datei):
    assert not secrets_datei.exists() and demo.aktiv() is False
    assert demo.HINWEIS not in text(besuch())


@pytest.mark.parametrize("umgebung,erwartet", [("0", False), ("", False), ("1", True)])
def test_umgebungsvariable_hat_vorrang(secrets_datei, monkeypatch, umgebung, erwartet):
    secrets_datei.write_text(f'DEMO_MODUS = "{0 if erwartet else 1}"')
    monkeypatch.setenv("DEMO_MODUS", umgebung)
    assert demo.aktiv() is erwartet


def test_besuch_mit_demo_modus_aus_secrets(secrets_datei):
    secrets_datei.write_text('DEMO_MODUS = "1"')
    assert demo.HINWEIS in text(besuch())
    assert not datenbank.DB_PFAD.exists()


def test_adresse_steht_nur_in_den_startbefehlen():
    """Auf einem Server muss die App erreichbar sein, auf dem eigenen Rechner nur dort."""
    projekt = datenbank.PROJEKT
    assert "address" not in (projekt / ".streamlit" / "config.toml").read_text()
    for datei in ("start.command", "README.md"):
        befehle = [z for z in (projekt / datei).read_text().splitlines() if "streamlit run app.py" in z]
        assert befehle and all("--server.address=localhost" in b for b in befehle), datei


@pytest.mark.parametrize("wert", ["", "0"])
def test_lokal_bleibt_alles_gleich(monkeypatch, wert):
    monkeypatch.setenv("DEMO_MODUS", wert)
    test = besuch()
    assert datenbank.DB_PFAD.exists() and not demo.ORDNER.exists()
    assert demo.HINWEIS not in text(test)
