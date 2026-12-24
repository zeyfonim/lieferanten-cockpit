import pytest
import requests
import streamlit as st

from src import datenbank, ezb


@pytest.fixture(autouse=True)
def ohne_demo_modus(monkeypatch):
    """Die Tests hängen nicht davon ab, was auf dem Rechner eingestellt ist."""
    monkeypatch.setenv("DEMO_MODUS", "0")


@pytest.fixture(autouse=True)
def ohne_internet(monkeypatch):
    """Kein Test darf ins Internet. Wer eine Antwort der EZB braucht, legt sie selbst fest."""
    def gesperrt(*_, **__):
        raise requests.ConnectionError("In Tests gibt es kein Internet.")
    monkeypatch.setattr(ezb.requests, "get", gesperrt)
    st.cache_data.clear()


@pytest.fixture
def conn():
    """Frische Datenbank im Arbeitsspeicher mit Demodaten."""
    with datenbank.verbindung(":memory:") as verbindung:
        yield verbindung
