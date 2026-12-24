"""Öffnet die Seiten ohne Browser und prüft, dass sie fehlerfrei laufen."""

import pytest
from streamlit.testing.v1 import AppTest

from src import datenbank


@pytest.fixture(autouse=True)
def test_datenbank(tmp_path, monkeypatch):
    monkeypatch.setattr(datenbank, "DB_PFAD", tmp_path / "test.db")


def seite(name, **zustand):
    test = AppTest.from_file(f"../pages/{name}.py", default_timeout=20)
    for schluessel, wert in zustand.items():
        test.session_state[schluessel] = wert
    test.run()
    assert not test.exception
    return test


def texte(test):
    return " ".join(e.value for e in [*test.info, *test.warning, *test.markdown, *test.error])


def test_navigation_startet():
    test = AppTest.from_file("../app.py", default_timeout=20).run()
    assert not test.exception
    assert test.title[0].value == "Lieferantenvergleich"


def test_vergleich_empfehlung():
    text = texte(seite("vergleich"))
    assert "KabelPol ist mit 2,47 € je Stück am günstigsten, 6,7 % unter Nordkabel GmbH." in text
    assert "den höchsten Nutzwert hat Nordkabel GmbH" in text
    assert "517,01 €" in text


def test_vergleich_unter_mindestmenge():
    text = texte(seite("vergleich", wert_artikel="A2", wert_menge=400))
    assert "KabelPol ist mit" in text
    assert "Shenzhen Connect wäre rechnerisch günstiger" in text


def test_vergleich_niemand_lieferbar():
    assert "Keine Empfehlung möglich" in texte(seite("vergleich", wert_menge=5))


def test_vergleich_falscher_kurs():
    assert "gültigen Wechselkurs" in texte(seite("vergleich", wert_kurs="abc"))


def test_vergleich_ungueltige_gewichte():
    assert "nicht 100 %" in texte(seite("vergleich", wert_gewicht_preis=60))


def test_szenarien_sieger_wechselt():
    text = texte(seite("szenarien", wert_menge=5000))
    assert "von KabelPol zu Shenzhen Connect" in text


@pytest.mark.parametrize("menge", [1, 499, 1_000_000])
@pytest.mark.parametrize("kurs", ["0,80", "1,60"])
def test_szenarien_extremwerte(menge, kurs):
    seite("szenarien", wert_menge=menge, wert_kurs=kurs, wert_fracht=5.0)
