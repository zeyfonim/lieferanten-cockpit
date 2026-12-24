"""Öffnet die Seiten ohne Browser und prüft, dass sie fehlerfrei laufen."""

import pytest
from streamlit.testing.v1 import AppTest

from src import datenbank, oberflaeche
from src import kalkulation as kalk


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


def test_szenarien_import_nur_bis_menge_guenstiger():
    with datenbank.verbindung() as conn:
        conn.execute("UPDATE lieferanten SET importfracht_fix = 0, lieferung_abwicklung_fix = 0 "
                     "WHERE lieferant_id = 'L1'")
        conn.execute("UPDATE angebote SET preis = 3 WHERE angebot_id = 'AN01'")
        conn.commit()
    ergebnis = list(seite("szenarien").dataframe[0].value["Import ist"])
    # v = (3 / 1,15 + 0,10) * 1,04 = 2,8170; 120 / (2,8170 - 2,35) = 256,9
    assert ergebnis == [
        "günstiger bis 256 Stück (nicht bestellbar, Mindestmenge 500 Stück)", "nie günstiger"]


@pytest.mark.parametrize("ergebnis,text", [
    (kalk.BreakEven("ab_menge", 1724), "nicht teurer ab 1.724 Stück"),
    (kalk.BreakEven("ab_menge", 368), "nicht teurer ab 368 Stück (bestellbar erst ab 500 Stück)"),
    (kalk.BreakEven("bis_menge", 1200), "günstiger bis 1.200 Stück"),
    (kalk.BreakEven("immer"), "bei jeder Menge günstiger"),
    (kalk.BreakEven("nie"), "nie günstiger"),
    (kalk.BreakEven("gleich"), "bei jeder Menge gleich teuer"),
])
def test_break_even_text(ergebnis, text):
    assert oberflaeche.break_even_text(ergebnis, 500) == text


def test_nutzwertanalyse():
    assert "Nordkabel GmbH hat mit 9,37 von 10 Punkten" in texte(seite("nutzwertanalyse"))


def test_nutzwertanalyse_zeigt_fehler_statt_ergebnis():
    test = seite("nutzwertanalyse", wert_gewicht_preis=60)
    assert "110 %" in test.error[0].value
    assert not test.info and not test.dataframe


def test_einkaufsanalyse():
    test = seite("einkaufsanalyse")
    assert len(test.code) == 4
    assert all("SELECT" in c.value for c in test.code)


def test_einkaufsanalyse_ohne_bestellungen():
    with datenbank.verbindung() as conn:
        datenbank.tabellen_ersetzen(conn, {"bestellungen": []})
    assert "noch keine Bestellungen" in texte(seite("einkaufsanalyse"))


def test_daten_import_und_zuruecksetzen():
    test = seite("daten")
    assert len(test.dataframe) == 4

    inhalt = (
        "angebot_id;lieferant_id;artikel_id;preis;waehrung;mindestmenge\nP1;L2;A1;9,99;EUR;1\n"
    ).encode()
    test.file_uploader[0].upload("angebote.csv", inhalt, "text/csv").run()
    test.selectbox[0].select("angebote").run()
    assert not test.exception
    knopf = next(b for b in test.button if b.label == "Jetzt importieren")
    knopf.click().run()
    assert not test.exception
    assert "Import abgeschlossen" in test.success[0].value
    with datenbank.verbindung() as conn:
        assert list(datenbank.abfrage(conn, "tabelle_angebote")["preis"]) == [9.99]

    next(b for b in test.button if b.label == "Ja, Demodaten laden").click().run()
    assert "wiederhergestellt" in test.success[0].value
    with datenbank.verbindung() as conn:
        assert len(datenbank.abfrage(conn, "tabelle_angebote")) == 9


def test_daten_zeigt_importfehler():
    test = seite("daten")
    test.file_uploader[0].upload("kaputt.xlsx", b"kein Excel", "application/octet-stream").run()
    assert "keine lesbare Excel-Datei" in test.error[0].value
