from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from src import format_de as f


def test_anzeige():
    assert f.euro(1234.56) == "1.234,56 €"
    assert f.euro(1234567.891, 2) == "1.234.567,89 €"
    assert f.zahl(-0.001, 2) == "0,00"
    assert f.prozent(0.0665) == "6,7 %"
    assert f.datum("2026-12-24") == "24.12.2026"
    assert f.monat("2026-03") == "Mär 2026"


@pytest.mark.parametrize("utc, erwartet", [
    (datetime(2026, 12, 24, 22, 59, tzinfo=UTC), date(2026, 12, 24)),
    (datetime(2026, 12, 24, 23, 0, tzinfo=UTC), date(2026, 12, 25)),  # Winterzeit: eine Stunde voraus
    (datetime(2026, 6, 30, 21, 59, tzinfo=UTC), date(2026, 6, 30)),
    (datetime(2026, 6, 30, 22, 0, tzinfo=UTC), date(2026, 7, 1)),  # Sommerzeit: zwei Stunden voraus
])
def test_heute_nach_deutscher_zeit(utc, erwartet):
    assert f.heute(utc) == erwartet


def test_niemand_nimmt_das_datum_des_servers():
    ordner = Path(__file__).parent.parent
    for datei in [*ordner.glob("*.py"), *ordner.glob("src/*.py"), *ordner.glob("seiten/*.py")]:
        assert "date.today()" not in datei.read_text(encoding="utf-8"), datei.name


def test_stellen_nur_wenn_noetig():
    assert f.stellen([2.4700, 2.6460, 2.7211]) == 2
    assert f.stellen([9.0537, 9.0522]) == 3
    assert f.stellen([1.00001, 1.00002]) == 4
    assert f.stellen([2.47, 2.47]) == 2  # gleiche Preise dürfen gleich aussehen
    assert f.kipppunkt(1.3252, 1.15) == "1,33"
    assert f.kipppunkt(1.3252, 1.33) == "1,325"


def test_vorzeichen():
    assert f.mit_vorzeichen(0.25, f.euro) == "+0,25 €"
    assert f.mit_vorzeichen(-0.25, f.euro) == "-0,25 €"
    assert f.mit_vorzeichen(0.0, f.euro) == "0,00 €"


@pytest.mark.parametrize("text,wert", [
    ("1,15", 1.15), ("1.15", 1.15), ("1.234,56", 1234.56), ("1234", 1234), ("-3,5", -3.5),
    ("0.125", 0.125),
])
def test_zahl_lesen(text, wert):
    assert f.zahl_lesen(text) == wert


@pytest.mark.parametrize("text", ["", "abc", "1.234", "1,2,3", "nan", "1e5", "2 %"])
def test_zahl_lesen_lehnt_ab(text):
    with pytest.raises(ValueError):
        f.zahl_lesen(text)
