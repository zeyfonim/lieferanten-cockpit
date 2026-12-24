import pytest

from src import datenbank


@pytest.fixture(autouse=True)
def ohne_demo_modus(monkeypatch):
    """Die Tests hängen nicht davon ab, was auf dem Rechner eingestellt ist."""
    monkeypatch.setenv("DEMO_MODUS", "0")


@pytest.fixture
def conn():
    """Frische Datenbank im Arbeitsspeicher mit Demodaten."""
    with datenbank.verbindung(":memory:") as verbindung:
        yield verbindung
