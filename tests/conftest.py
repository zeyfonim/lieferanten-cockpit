import pytest

from src import datenbank


@pytest.fixture
def conn():
    """Frische Datenbank im Arbeitsspeicher mit Demodaten."""
    with datenbank.verbindung(":memory:") as verbindung:
        yield verbindung
