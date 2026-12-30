"""Öffnet die Seiten ohne Browser und prüft, dass sie fehlerfrei laufen."""

import re
from datetime import date
from html import unescape

import pytest
from streamlit.testing.v1 import AppTest

from src import datenbank, ezb, gestaltung, oberflaeche, pflege, sicherung
from src import kalkulation as kalk


@pytest.fixture(autouse=True)
def test_datenbank(tmp_path, monkeypatch):
    monkeypatch.setattr(datenbank, "DB_PFAD", tmp_path / "test.db")


def seite(name, **zustand):
    test = AppTest.from_file(f"../seiten/{name}.py", default_timeout=20)
    for schluessel, wert in zustand.items():
        test.session_state[schluessel] = wert
    test.run()
    assert not test.exception
    return test


def texte(test):
    """Alles, was der Nutzer lesen kann, ohne HTML-Auszeichnung."""
    html = " ".join(e.proto.body for e in test.get("html"))
    sichtbar = unescape(re.sub(r"<[^>]+>", " ", html))
    meldungen = [e.value for e in [*test.info, *test.warning, *test.error, *test.success, *test.markdown]]
    return re.sub(r"\s+", " ", " ".join([sichtbar, *meldungen]))


def knopf(test, beschriftung):
    return next(b for b in test.button if b.label == beschriftung)


def feld(test, beschriftung):
    return next(e for e in [*test.text_input, *test.selectbox] if e.label == beschriftung)


def leeren():
    with datenbank.verbindung() as conn:
        datenbank.tabellen_ersetzen(conn, {t: [] for t in datenbank.EINFUEGEN})


# ------------------------------------------------------------------ Übersicht

def test_navigation_startet():
    test = AppTest.from_file("../app.py", default_timeout=20).run()
    assert not test.exception
    assert test.title[0].value == "Übersicht"


def test_uebersicht():
    text = texte(seite("uebersicht"))
    assert "Mögliche Einsparung nach heutigen Angeboten: 10.474 €." in text
    assert "USB-C-Kabel 2 m KabelPol 2,47 €" in text
    assert "426.746 €" in text and "120" in text
    assert "69 % des Einkaufsvolumens, aber nur für 26 % der Bestellungen" in text


def test_uebersicht_artikel_ohne_angebot():
    with datenbank.verbindung() as conn:
        conn.execute("DELETE FROM angebote WHERE artikel_id = 'A2'")
        conn.commit()
    assert "kein Angebot" in texte(seite("uebersicht"))


# ------------------------------------------------------------------ Vergleich

def test_vergleich_empfehlung():
    test = seite("vergleich")
    text = texte(test)
    assert "KabelPol ist mit 2,47 € je Stück am günstigsten, 6,7 % unter Nordkabel GmbH." in text
    assert "Abwägung nötig: für KabelPol sprechen Preis und Risiko, für Nordkabel GmbH spricht der Nutzwert." in text
    assert "Nordkabel GmbH statt KabelPol kostet bei dieser Bestellung 176,00 € mehr." in text
    assert "Klare Empfehlung: Derselbe Lieferant liegt in allen Kriterien vorn." in text  # die Regel
    assert all(x in text for x in ("2,8050 €", "2,4988 €", "2,6648 €"))  # mit Risiko
    assert "517,01 €" in text
    assert len(test.get("download_button")) == 2


def test_vergleich_klare_empfehlung():
    assert "Klare Empfehlung: Nordkabel GmbH." in texte(seite("vergleich", wert_menge="100"))


def test_vergleich_zinssatz():
    assert "8,86 €" not in texte(seite("vergleich", wert_artikel="A3", wert_menge="2500"))
    text = texte(seite("vergleich", wert_artikel="A3", wert_menge="2500", wert_zinssatz="0"))
    assert "+ 0,0 % Zinsen" in text
    for falsch in ("-1", "abc", "101", ""):
        assert "Eingabe prüfen" in texte(seite("vergleich", wert_zinssatz=falsch))


def test_vergleich_ohne_bestellhistorie():
    with datenbank.verbindung() as conn:
        datenbank.tabellen_ersetzen(conn, {"bestellungen": []})
    text = texte(seite("vergleich"))
    assert "keine Erfahrung" in text and "Das Risiko ist nicht bewertet" in text
    assert "keine Erfahrung" in texte(seite("nutzwertanalyse"))


def test_vergleich_unter_mindestmenge():
    text = texte(seite("vergleich", wert_artikel="A2", wert_menge="400"))
    assert "KabelPol ist mit" in text
    assert "Shenzhen Connect wäre rechnerisch günstiger" in text


def test_vergleich_niemand_lieferbar():
    test = seite("vergleich", wert_menge="5")
    assert "kann kein Lieferant liefern" in texte(test)
    assert not test.get("download_button")


@pytest.mark.parametrize("menge,meldung", [
    ("0", "Die Menge muss zwischen 1 und 100.000.000 liegen"), ("-5", "keine ganze Zahl"),
    ("", "Bitte eine Zahl eingeben"), ("1,5", "keine ganze Zahl"), ("999999999999", "Die Menge muss zwischen"),
])
@pytest.mark.parametrize("name", ["uebersicht", "vergleich", "szenarien", "nutzwertanalyse"])
def test_ungueltige_menge(name, menge, meldung):
    text = texte(seite(name, wert_menge=menge))
    assert meldung in text and "Eingabe prüfen" in text


@pytest.mark.parametrize("menge", ["1", "1.000", "100000000"])
@pytest.mark.parametrize("name", ["uebersicht", "vergleich", "szenarien", "nutzwertanalyse"])
def test_grenzwerte_menge(name, menge):
    assert "Eingabe prüfen" not in texte(seite(name, wert_menge=menge))


@pytest.mark.parametrize("kurs", ["abc", "0", "", "11"])
def test_vergleich_falscher_kurs(kurs):
    assert "Eingabe prüfen" in texte(seite("vergleich", wert_kurs=kurs))


def test_vergleich_ungueltige_gewichte():
    assert "nicht 100 %" in texte(seite("vergleich", wert_gewicht_preis=60))


def test_gleiche_preise_sind_gleichstand():
    with datenbank.verbindung() as conn:
        conn.execute("UPDATE lieferanten SET lieferung_abwicklung_fix = 0, skonto = 0 WHERE ist_eu = 1")
        conn.execute("UPDATE angebote SET preis = 2 WHERE artikel_id = 'A1' AND lieferant_id IN ('L2', 'L3')")
        conn.commit()
    satz = "KabelPol und Nordkabel GmbH sind mit 2,00 € je Stück gleich günstig."
    assert satz in texte(seite("vergleich"))
    seite("szenarien")
    assert "gleich günstig" in texte(seite("uebersicht"))


def test_ein_lieferant():
    with datenbank.verbindung() as conn:
        datenbank.loeschen(conn, "lieferanten", "L1")
        datenbank.loeschen(conn, "lieferanten", "L3")
    assert "kann als einziger diese Menge liefern" in texte(seite("vergleich"))
    assert "mindestens zwei Angebote" in texte(seite("szenarien"))
    assert "gingen an KabelPol" in texte(seite("einkaufsanalyse"))
    for name in ("uebersicht", "nutzwertanalyse", "daten"):
        seite(name)


@pytest.mark.parametrize("name", ["vergleich", "szenarien", "nutzwertanalyse"])
def test_artikel_ohne_angebote(name):
    with datenbank.verbindung() as conn:
        datenbank.loeschen(conn, "angebote", "AN01")
        datenbank.loeschen(conn, "angebote", "AN04")
        datenbank.loeschen(conn, "angebote", "AN07")
    assert "liegt kein Angebot vor" in texte(seite(name))


@pytest.mark.parametrize("name", [
    "uebersicht", "vergleich", "sammelbestellung", "szenarien", "nutzwertanalyse", "einkaufsanalyse", "daten"])
def test_leere_datenbank(name):
    leeren()
    assert "Noch keine" in texte(seite(name))


def test_viele_lieferanten_und_sonderzeichen():
    with datenbank.verbindung() as conn:
        vorlage = datenbank.abfrage(conn, "tabelle_lieferanten").to_dict("records")[0]
        for i in range(10, 22):
            datenbank.einfuegen(conn, "lieferanten", vorlage | {
                "lieferant_id": str(i), "name": f"<b>Müller & Söhne</b> Gesellschaft mit sehr langem Namen {i}"})
            datenbank.einfuegen(conn, "angebote", {
                "angebot_id": f"X{i}", "lieferant_id": str(i), "artikel_id": "A1", "preis": 2 + i / 100,
                "waehrung": "EUR", "mindestmenge": 1})
    assert "<b>Müller & Söhne</b>" in texte(seite("vergleich"))
    seite("szenarien")
    seite("nutzwertanalyse")


# ------------------------------------------------------------------ Szenarien

def test_szenarien_antwort():
    test = seite("szenarien")
    text = texte(test)
    assert "Wechselkurs unter rund 1,33 und der Frachtfaktor über rund 0,56" in text
    html = " ".join(e.proto.body for e in test.get("html"))
    assert "Genauer Wert: 1,3252" in html and "Genauer Wert: 0,5610" in html
    assert "10 bis 405 Nordkabel GmbH 406 bis 1.723 KabelPol 1.724 bis 1.999 Shenzhen Connect "\
           "2.000 bis 4.071 KabelPol ab 4.072 Shenzhen Connect" in text
    assert "Der günstigste Lieferant wechselt 4-mal, ab 4.072 Stück ist es Shenzhen Connect" in " ".join(
        x.value for x in test.subheader)


def test_szenarien_sieger_wechselt():
    assert "wechselt von KabelPol zu Shenzhen Connect" in texte(seite("szenarien", wert_menge="5000"))


@pytest.mark.parametrize("menge", ["1", "499", "1000000"])
@pytest.mark.parametrize("kurs", ["0,80", "1,60"])
def test_szenarien_extremwerte(menge, kurs):
    seite("szenarien", wert_menge=menge, wert_kurs=kurs, wert_fracht=5.0)


def test_szenario_speichern_vergleichen_laden_loeschen():
    test = seite("szenarien", wert_menge="5000")
    for name in ("Groß", "Zweites"):
        feld(test, "Aktuelles Szenario speichern unter").input(name)
        knopf(test, "Speichern").click().run()
        assert not test.exception
    assert test.multiselect[0].value == ["Groß", "Zweites"]
    assert "Gesamtkosten beim Günstigsten" in texte(test)

    feld(test, "Aktuelles Szenario speichern unter").input("Groß")
    knopf(test, "Speichern").click().run()
    assert "gibt es schon" in texte(test)

    neu = seite("szenarien")  # neue Sitzung: Szenarien sind noch da
    feld(neu, "Szenario").select("Groß").run()
    knopf(neu, "Links einstellen").click().run()
    assert feld(neu, "Menge (Stück)").value == "5000"
    knopf(neu, "Ja, löschen").click().run()
    assert not neu.exception
    with datenbank.verbindung() as conn:
        assert list(datenbank.abfrage(conn, "tabelle_szenarien")["name"]) == ["Zweites"]


@pytest.mark.parametrize("ergebnis,text", [
    (kalk.BreakEven("ab_menge", 1724), "nicht teurer ab 1.724 Stück"),
    (kalk.BreakEven("ab_menge", 368), "nicht teurer ab 368 Stück (bestellbar erst ab 500 Stück)"),
    (kalk.BreakEven("bis_menge", 1200), "günstiger bis 1.200 Stück"),
    (kalk.BreakEven("immer"), "bei jeder Menge günstiger"),
    (kalk.BreakEven("nie"), "nie günstiger"),
    (kalk.BreakEven("gleich"), "bei jeder Menge gleich teuer"),
    (kalk.BreakEven("bereiche", bereiche=((1724, 1999), (4072, None))), "günstiger bei 1.724 bis 1.999 und ab 4.072 Stück"),
    (kalk.BreakEven("bereiche", bereiche=((600, 900),)), "nur bei 600 bis 900 Stück günstiger"),
])
def test_break_even_text(ergebnis, text):
    assert oberflaeche.break_even_text(ergebnis, 500) == text


# ----------------------------------------------------------- Nutzwertanalyse

def test_nutzwertanalyse():
    assert "Nordkabel GmbH hat mit 9,37 von 10 Punkten" in texte(seite("nutzwertanalyse"))


def test_qualitaetsvorschlag_nur_per_knopf():
    def qualitaet():
        with datenbank.verbindung() as conn:
            return list(datenbank.abfrage(conn, "tabelle_lieferanten")["punkte_qualitaet"])

    test = seite("nutzwertanalyse")
    assert "2,34 % 6,00 5,31" in texte(test) and "8,65" in texte(test)
    assert qualitaet() == [6, 8, 9]
    knopf(test, "Vorschlag übernehmen").click().run()
    assert qualitaet() == [5.31, 7.9, 8.65]
    assert "sind übernommen" in texte(test) and "Vorschlag übernehmen" not in [b.label for b in test.button]
    knopf(test, "Rückgängig machen").click().run()
    assert qualitaet() == [6, 8, 9]


def test_nutzwertanalyse_ohne_punkte_unter_mindestmenge():
    text = texte(seite("nutzwertanalyse", wert_artikel="A2", wert_menge="400"))
    assert "Shenzhen Connect – – – – nicht lieferbar" in text and "9,57" in text
    assert "kann kein Lieferant liefern" in texte(seite("nutzwertanalyse", wert_menge="5"))


def test_nutzwertanalyse_zeigt_fehler_statt_ergebnis():
    test = seite("nutzwertanalyse", wert_gewicht_preis=60)
    assert "110 %" in test.error[0].value
    assert "höchsten Nutzwert" not in texte(test)


# ----------------------------------------------------------- Einkaufsanalyse

def test_einkaufsanalyse():
    test = seite("einkaufsanalyse")
    assert "Shenzhen Connect 31 26 % 296.400,00 € 69 %" in texte(test)
    assert all("SELECT" in c.value for c in test.code) and len(test.code) == 4


def test_einkaufsanalyse_filter():
    text = texte(seite("einkaufsanalyse", wert_filter_lieferanten=["L2"], wert_filter_artikel=["A1"]))
    assert "gingen an KabelPol" in text and "Shenzhen Connect" not in text


def test_einkaufsanalyse_zeitraum():
    falsch = seite("einkaufsanalyse", wert_von=date(2026, 6, 1), wert_bis=date(2026, 5, 1))
    assert "Bitte korrigieren Sie den Zeitraum" in texte(falsch)
    leer = seite("einkaufsanalyse", wert_von=date(2020, 1, 1), wert_bis=date(2020, 2, 1))
    assert "Keine Bestellungen für diese Auswahl" in texte(leer)


# --------------------------------------------------------------------- Daten

def test_lieferant_anlegen_aendern_loeschen():
    test = seite("daten")
    for titel, wert in {"Name": "Müller & Söhne", "Land": "Österreich", "Skonto (%)": "2,5",
                        "Lieferung & Abwicklung (€)": "1.234,56", "Lieferzeit (Tage)": "5",
                        "Punkte Lieferzeit": "8", "Punkte Qualität": "7,5"}.items():
        feld(test, titel).input(wert)
    knopf(test, "Anlegen").click().run()
    assert "Punkte Risiko: Wert fehlt" in texte(test)
    assert feld(test, "Name").value == "Müller & Söhne"  # Eingaben bleiben stehen
    feld(test, "Punkte Risiko").input("9")
    knopf(test, "Anlegen").click().run()
    assert "Lieferant angelegt." in texte(test)

    test.selectbox[0].select("L4").run()
    assert feld(test, "Skonto (%)").value == "2,5"
    feld(test, "Land").input("Schweiz")
    knopf(test, "Änderungen speichern").click().run()
    with datenbank.verbindung() as conn:
        zeile = datenbank.abfrage(conn, "tabelle_lieferanten").set_index("lieferant_id").loc["L4"]
    assert (zeile["land"], zeile["skonto"], zeile["lieferung_abwicklung_fix"]) == ("Schweiz", 0.025, 1234.56)


def test_bereich_laesst_sich_nicht_abwaehlen():
    """Sonst springt die Seite beim Klick auf den offenen Bereich zurück zu den Lieferanten."""
    bereich = seite("daten", wert_ansicht="import").get("button_group")[0]
    assert bereich.proto.required
    assert bereich.value == "import"


def test_loeschen_warnt_vor_abhaengigen_daten():
    test = seite("daten")
    test.selectbox[0].select("L1").run()
    assert "3 Angebote, 31 Bestellungen" in texte(test)
    assert knopf(test, "Löschen").disabled
    test.checkbox[0].check().run()
    knopf(test, "Löschen").click().run()
    assert "gelöscht" in texte(test)
    with datenbank.verbindung() as conn:
        assert "L1" not in set(datenbank.abfrage(conn, "tabelle_bestellungen")["lieferant_id"])


def test_staffelpreis_anlegen_aendern_loeschen():
    test = seite("daten", wert_ansicht="staffelpreise")
    assert "KabelPol, USB-C-Kabel 2 m 2.000 2,15" in texte(test)
    for menge, erwartet in (("2000", "gibt es schon einen Preis ab dieser Menge"), ("5.000", "Staffelpreis angelegt")):
        feld(test, "Angebot").select("AN04")
        feld(test, "Ab Menge (Stück)").input(menge)
        feld(test, "Preis").input("2,05")
        knopf(test, "Anlegen").click().run()
        assert erwartet in texte(test)

    test.selectbox[0].select("AN04 ab 5000").run()
    feld(test, "Preis").input("2,01")
    knopf(test, "Änderungen speichern").click().run()
    with datenbank.verbindung() as conn:
        assert datenbank.angebote_laden(conn, "A1")[1].staffeln == ((2000, 2.15), (5000, 2.01))

    test.selectbox[0].select("AN04 ab 5000").run()
    test.checkbox[0].check().run()
    knopf(test, "Löschen").click().run()
    with datenbank.verbindung() as conn:
        assert datenbank.angebote_laden(conn, "A1")[1].staffeln == ((2000, 2.15),)


def test_mehr_bestellen_hinweis():
    assert "Mehr bestellen lohnt sich" not in texte(seite("vergleich"))
    for name in ("vergleich", "szenarien"):
        assert "Mehr bestellen lohnt sich: 2.000 Stück bei KabelPol" in texte(seite(name, wert_menge="1950"))


def test_angebot_doppelt():
    test = seite("daten", wert_ansicht="angebote")
    feld(test, "Lieferant").select("L1")
    feld(test, "Artikel").select("A1")
    feld(test, "Preis").input("2")
    knopf(test, "Anlegen").click().run()
    assert "gibt es schon ein Angebot" in texte(test)


def bestellung(bestell_id):
    with datenbank.verbindung() as conn:
        alle = datenbank.abfrage(conn, "tabelle_bestellungen").set_index("bestell_id")
    return alle.loc[bestell_id].to_dict() if bestell_id in alle.index else None


def test_bestellung_anlegen_aendern_loeschen():
    test = seite("daten", wert_ansicht="bestellungen")
    assert "120 Bestellungen" in " ".join(c.value for c in test.caption)
    assert feld(test, "Bestell-ID").value == "B121"
    lieferant, artikel = ([e for e in test.selectbox if e.label == n][0] for n in ("Lieferant", "Artikel"))
    lieferant.select("L2")
    artikel.select("A1")
    feld(test, "Menge").input("1.000")
    feld(test, "Reklamiert (Stück)").input("1001")
    feld(test, "Stückpreis (€)").input("2,35")
    next(d for d in test.date_input if d.label == "Datum").set_value(date(2026, 12, 20))
    knopf(test, "Anlegen").click().run()
    assert "darf nicht größer als" in texte(test) and bestellung("B121") is None
    feld(test, "Reklamiert (Stück)").input("4")
    knopf(test, "Anlegen").click().run()
    assert "Bestellung angelegt." in texte(test)
    assert bestellung("B121") == {
        "bestelldatum": "2026-12-20", "lieferant_id": "L2", "artikel_id": "A1", "menge": 1000,
        "stueckpreis_eur": 2.35, "verzug_tage": 0, "reklamation_stueck": 4}

    feld(test, "Suche").input("B121").run()
    test.selectbox[0].select("B121").run()
    feld(test, "Verzug (Tage)").input("3")
    knopf(test, "Änderungen speichern").click().run()
    assert bestellung("B121")["verzug_tage"] == 3 and bestellung("B120")
    test.selectbox[0].select("B121").run()
    test.checkbox[0].check().run()
    knopf(test, "Löschen").click().run()
    assert bestellung("B121") is None and bestellung("B120")


def test_daten_suche_und_filter():
    test = seite("daten", wert_suche_lieferanten="polen")
    assert "KabelPol" in texte(test) and "Shenzhen" not in texte(test)
    assert "Nichts gefunden" in texte(seite("daten", wert_suche_lieferanten="gibt es nicht"))
    test = seite("daten", wert_ansicht="bestellungen", wert_daten_bestellungen_lieferant_id=["L1"],
                 wert_daten_Von=date(2026, 6, 1))
    with datenbank.verbindung() as conn:
        alle = datenbank.abfrage(conn, "tabelle_bestellungen")
    erwartet = ((alle["lieferant_id"] == "L1") & (alle["bestelldatum"] >= "2026-06-01")).sum()
    assert f"{erwartet} Bestellungen gefunden" in " ".join(c.value for c in test.caption)
    falsch = seite("daten", wert_ansicht="bestellungen", wert_daten_Von=date(2026, 6, 1), wert_daten_Bis=date(2026, 5, 1))
    assert "Bitte korrigieren Sie den Zeitraum" in texte(falsch)


def test_bestellungen_sortieren_und_blaettern():
    test = seite("daten", wert_ansicht="bestellungen", wert_sortierung=("menge", True))
    with datenbank.verbindung() as conn:
        mengen = sorted(datenbank.abfrage(conn, "tabelle_bestellungen")["menge"], reverse=True)
    assert f"{mengen[0]:,} Stück".replace(",", ".") in test.selectbox[0].options[1]
    test.number_input[0].set_value(2).run()
    assert f"{mengen[25]:,} Stück".replace(",", ".") in test.selectbox[0].options[1]


def test_sicherung_und_wiederherstellen():
    with datenbank.verbindung() as conn:
        pflege.szenario_speichern(conn, {"name": "S", "artikel_id": "A1", "menge": 5, "kurs": 1.1, "frachtfaktor": 1})
        inhalt = sicherung.erstellen(conn)
        vorher = {t: datenbank.abfrage(conn, f"tabelle_{t}") for t in datenbank.EINFUEGEN}
    leeren()
    test = seite("daten", wert_ansicht="import")
    test.file_uploader[1].upload("sicherung.json", inhalt, "application/json").run()
    assert "Bestellungen 0 120" in texte(test)
    knopf(test, "Alle Daten durch die Sicherung ersetzen").click().run()
    assert "Die Sicherung ist wiederhergestellt" in texte(test)
    with datenbank.verbindung() as conn:
        assert all(datenbank.abfrage(conn, f"tabelle_{t}").equals(vorher[t]) for t in vorher)

    test.file_uploader[1].upload("falsch.json", b'{"a": 1}', "application/json").run()
    assert "keine Sicherung aus dem Lieferanten-Cockpit" in texte(test)


def test_daten_import_und_zuruecksetzen():
    test = seite("daten", wert_ansicht="import")
    inhalt = (
        b"angebot_id;lieferant_id;artikel_id;preis;waehrung;mindestmenge\nP1;L2;A1;1.234,56;EUR;1\n"
    )
    for _ in range(2):  # derselbe Import zweimal ergibt denselben Stand
        test.file_uploader[0].upload("angebote.csv", inhalt, "text/csv").run()
        assert test.selectbox[0].value == "angebote"  # an den Spaltennamen erkannt
        knopf(test, "Jetzt importieren").click().run()
        assert not test.exception
        assert "Import abgeschlossen" in test.success[0].value
        with datenbank.verbindung() as conn:
            assert list(datenbank.abfrage(conn, "tabelle_angebote")["preis"]) == [1234.56]

    knopf(test, "Ja, Demodaten laden").click().run()
    assert "wiederhergestellt" in test.success[0].value
    with datenbank.verbindung() as conn:
        assert len(datenbank.abfrage(conn, "tabelle_angebote")) == 9


@pytest.mark.parametrize("name,inhalt", [
    ("kaputt.xlsx", b"kein Excel"), ("leer.xlsx", b""), ("kaputt.csv", b"\x00\xff\xfe"), ("leer.csv", b"")])
def test_daten_kaputte_datei(name, inhalt):
    test = seite("daten", wert_ansicht="import")
    test.file_uploader[0].upload(name, inhalt, "application/octet-stream").run()
    assert not test.exception
    assert test.error


def test_unerwarteter_fehler_ohne_traceback(monkeypatch):
    def kaputt(*_):
        raise RuntimeError("geheimes Detail")

    monkeypatch.setattr(oberflaeche, "artikelnamen", kaputt)
    test = AppTest.from_file("../app.py", default_timeout=20).run()
    assert not test.exception
    assert "konnte nicht angezeigt werden" in texte(test) and "geheimes" not in texte(test)


def test_anteile_mit_filter_nennen_die_auswahl():
    text = texte(seite("einkaufsanalyse", wert_filter_lieferanten=["L2", "L3"]))
    assert "In dieser Auswahl steht KabelPol für 76 % des Einkaufsvolumens" in text


def test_css_klassen_nur_einmal_festgelegt():
    """Ein zweites Mal derselbe Name verändert unbemerkt andere Stellen."""
    namen = re.findall(r"^(\.lc-[\w-]+) \{", gestaltung.CSS, flags=re.M)
    assert len(namen) > 5 and len(namen) == len(set(namen))


def test_uebersicht_titel_nennt_einsparung_oder_ueberblick():
    assert "Mögliche Einsparung nach heutigen Angeboten: 10.474 €." in texte(seite("uebersicht"))
    with datenbank.verbindung() as conn:
        conn.execute("DELETE FROM bestellungen")
        conn.commit()
    ohne = texte(seite("uebersicht"))
    assert "Mögliche Einsparung" not in ohne and "Kein Lieferant ist bei allen Artikeln am günstigsten." in ohne


def test_formularfelder_stehen_auf_dem_telefon_in_der_richtigen_reihenfolge():
    # Schmal stapelt Streamlit die Spalten. Die Reihenfolge im Seitenaufbau muss deshalb stimmen.
    beschriftungen = [e.label for e in seite("daten").main if e.type in ("text_input", "selectbox")]
    anfang = beschriftungen.index("Lieferanten-ID")
    assert beschriftungen[anfang:anfang + 4] == ["Lieferanten-ID", "Name", "Land", "In der EU"]


# ----------------------------------------------------------- Sammelbestellung

def sammelseite(a1="1000", a2="1000", a3="1000", **zustand):
    return seite("sammelbestellung", wert_sammel_menge_A1=a1, wert_sammel_menge_A2=a2, wert_sammel_menge_A3=a3, **zustand)


def test_sammelbestellung_alles_bei_einem():
    test = sammelseite()
    text = texte(test)
    assert "Alles bei Shenzhen Connect bestellen: 23.809,03 €, 786,97 € weniger als jeder Artikel einzeln." in text
    assert all(x in text for x in ("24.596,00 €", "25.570,00 €", "26.362,00 €", "+1.760,97 €"))
    assert "Geprüft: 27 mögliche Verteilungen." in text
    assert len(test.get("download_button")) == 2


def test_sammelbestellung_aufgeteilt():
    test = sammelseite("300", "200", "300")
    text = texte(test) + " ".join(c.value for c in test.caption)
    assert "bei KabelPol und Ladegerät 65 W bei Nordkabel GmbH bestellen: 6.311,00 €, 88,80 € weniger" in text
    assert "Alles bei Shenzhen Connect nicht möglich" in text and "Mindestmenge 500 bei USB-C-Kabel 2 m" in text


def test_sammelbestellung_ein_artikel_spart_nichts():
    text = texte(seite("sammelbestellung", wert_sammel_artikel=["A1"]))
    assert "Alles bei KabelPol bestellen: 2.470,00 €, genauso viel wie jeder Artikel einzeln." in text


@pytest.mark.parametrize("zustand,meldung", [
    ({"wert_sammel_artikel": []}, "Noch kein Artikel gewählt"),
    ({"wert_sammel_menge_A1": "abc"}, "Eingabe prüfen"),
    ({"wert_sammel_menge_A1": "0"}, "Eingabe prüfen"),
    ({"wert_sammel_menge_A1": "1"}, "Diese Bestellung kann niemand vollständig liefern"),
    ({"wert_kurs": "0"}, "Eingabe prüfen"),
])
def test_sammelbestellung_eingaben(zustand, meldung):
    test = seite("sammelbestellung", **zustand)
    assert meldung in texte(test)
    assert not test.get("download_button")


def test_sammelbestellung_ohne_bestellhistorie():
    test = seite("sammelbestellung")
    assert "Sie ändern die Verteilung nicht" in " ".join(c.value for c in test.caption)
    assert "keine Historie" not in texte(test)
    with datenbank.verbindung() as conn:
        datenbank.tabellen_ersetzen(conn, {"bestellungen": []})
    assert "keine Historie" in texte(seite("sammelbestellung"))


def test_sammelbestellung_zu_viele_varianten():
    with datenbank.verbindung() as conn:
        for n in range(4, 15):
            datenbank.einfuegen(conn, "artikel", {"artikel_id": f"A{n}", "name": f"Artikel {n}", "zollsatz": 0,
                                                  "importfracht_je_stueck": 0})
            for lieferant in ("L1", "L2", "L3"):
                datenbank.einfuegen(conn, "angebote", {"angebot_id": f"N{n}{lieferant}", "lieferant_id": lieferant,
                                                       "artikel_id": f"A{n}", "preis": 2, "waehrung": "EUR", "mindestmenge": 1})
        alle = list(oberflaeche.artikelnamen(conn))
    text = texte(seite("sammelbestellung", wert_sammel_artikel=alle))
    assert "Zu viele Möglichkeiten für ein genaues Ergebnis" in text and "4.782.969 Verteilungen" in text
    assert "weniger als jeder Artikel" not in text
    assert "177.147 mögliche Verteilungen" in texte(seite("sammelbestellung", wert_sammel_artikel=alle[:11]))


# ------------------------------------------------------ Optimale Bestellmenge

def test_bestellmenge():
    text = texte(seite("szenarien"))
    assert "je Bestellung 9.435 Stück bei Shenzhen Connect, zusammen 25.963,43 €, 707,55 € weniger als bei KabelPol." in text
    assert all(x in text for x in ("4.023", "26.670,99 €", "1.506", "32.150,45 €"))


def test_bestellmenge_vorratsgrenze():
    text = texte(seite("szenarien"))
    assert "Reichweite (Monate)" in text and "9,4" in text
    assert "Mehr als 6 Monate Vorrat bei Shenzhen Connect (9,4 Monate)." in text
    text = texte(seite("szenarien", wert_vorrat_monate="6"))
    assert all(x in text for x in ("je Bestellung 6.000 Stück bei Shenzhen Connect", "26.160,40 €", "26.670,99 €", "32.150,45 €"))
    assert "Monate Vorrat bei" not in text
    test = seite("szenarien", wert_vorrat_monate="0,4")
    assert ("für 0,4 Monate Vorrat sind höchstens 400 Stück erlaubt: Shenzhen Connect (Mindestmenge 500)."
            in " ".join(c.value for c in test.caption))
    test = seite("szenarien", wert_vorrat_monate="0,1", wert_jahresbedarf_A1="60")
    assert "Der erlaubte Vorrat liegt unter jeder Mindestmenge" in texte(test)
    for falsch in ("0", "13", "abc"):
        text = texte(seite("szenarien", wert_vorrat_monate=falsch))
        assert "Eingabe prüfen" in text and "Am günstigsten im Jahr" not in text


def test_bestellmenge_randfaelle():
    test = seite("szenarien", wert_jahresbedarf_A1="400")
    assert ("der Jahresbedarf ist nur 400 Stück: Shenzhen Connect (Mindestmenge 500)."
            in " ".join(c.value for c in test.caption))
    assert "Der Jahresbedarf liegt unter jeder Mindestmenge" in texte(seite("szenarien", wert_jahresbedarf_A1="1"))
    for zustand in ({"wert_lagersatz": "0", "wert_bestellkosten": "0"}, {"wert_jahresbedarf_A1": "100000000"},
                    {"wert_jahresbedarf_A1": "10"}):
        assert "Am günstigsten im Jahr" in texte(seite("szenarien", **zustand))
    for zustand in ({"wert_lagersatz": "101"}, {"wert_bestellkosten": "-1"}, {"wert_jahresbedarf_A1": "abc"}):
        text = texte(seite("szenarien", **zustand))
        assert "Eingabe prüfen" in text and "Am günstigsten im Jahr" not in text
        assert "Szenarien vergleichen" in " ".join(s.value for s in seite("szenarien", **zustand).subheader)


# ------------------------------------------------------------------ EZB-Kurs

def ezb_antwort(monkeypatch, *ergebnisse):
    """Legt fest, was die EZB der Reihe nach liefert. Rückgabe: Liste der Abrufe."""
    abrufe, folge = [], iter(ergebnisse)

    def laden():
        abrufe.append(1)
        ergebnis = next(folge)
        if isinstance(ergebnis, Exception):
            raise ergebnis
        return ergebnis
    monkeypatch.setattr(ezb, "laden", laden)
    return abrufe


def hinweise(test):
    return " ".join(e.value for e in [*test.sidebar.caption, *test.sidebar.warning])


@pytest.mark.parametrize("name", ["uebersicht", "vergleich", "sammelbestellung", "szenarien", "nutzwertanalyse"])
def test_ezb_kurs_nur_auf_knopfdruck(monkeypatch, name):
    abrufe = ezb_antwort(monkeypatch, ezb.Tageskurs(1.0695, date(2026, 12, 23)))
    test = seite(name)
    assert not abrufe and feld(test, "Wechselkurs (1 EUR = … USD)").value == "1,15"
    knopf(test, "EZB-Kurs übernehmen").click().run()
    assert feld(test, "Wechselkurs (1 EUR = … USD)").value == "1,0695"
    assert "EZB-Kurs vom 23.12.2026" in hinweise(test) and "1 EUR = 1,0695 USD" in texte(test)
    # Eigener Kurs: Das Datum verschwindet. Zweiter Klick: aus dem Zwischenspeicher.
    feld(test, "Wechselkurs (1 EUR = … USD)").set_value("1,2").run()
    assert "EZB-Kurs vom" not in hinweise(test)
    knopf(test, "EZB-Kurs übernehmen").click().run()
    assert "EZB-Kurs vom 23.12.2026" in hinweise(test) and len(abrufe) == 1


def test_ezb_fehler_laesst_den_kurs_stehen(monkeypatch):
    ezb_antwort(monkeypatch, ezb.KursFehler("weg"), ezb.Tageskurs(1.07, date(2026, 12, 23)))
    test = seite("vergleich", wert_kurs="1,20")
    knopf(test, "EZB-Kurs übernehmen").click().run()
    assert not test.exception and "gerade nicht erreichbar. Der eingegebene Kurs bleibt." in hinweise(test)
    assert feld(test, "Wechselkurs (1 EUR = … USD)").value == "1,20"
    # Ein Fehler wird nicht gemerkt, der nächste Klick versucht es neu.
    knopf(test, "EZB-Kurs übernehmen").click().run()
    assert feld(test, "Wechselkurs (1 EUR = … USD)").value == "1,07"


def test_ezb_kurs_ersetzt_auch_eine_falsche_eingabe(monkeypatch):
    ezb_antwort(monkeypatch, ezb.Tageskurs(1.07, date(2026, 12, 23)))
    test = seite("vergleich", wert_kurs="abc")
    knopf(test, "EZB-Kurs übernehmen").click().run()
    assert not test.error and "1 EUR = 1,07 USD" in texte(test)


# ---------------------------------------------------------------- Einführung

BEISPIEL = ("USB-C-Kabel 2 m: Shenzhen Connect hat mit 2,10 USD den niedrigsten Angebotspreis. Mit Fracht, Zoll und "
            "Abwicklung kostet ein Stück im Lager aber 2,72 €, mehr als bei jedem anderen Lieferanten. "
            "Am günstigsten ist KabelPol mit 2,47 €.")


def einfuehrung(test):
    return next(e for e in test.expander if e.label.startswith("Kurze Einführung"))


@pytest.mark.parametrize("demo,offen", [("1", True), ("0", False)])
def test_einfuehrung_ist_nur_in_der_demo_zuerst_offen(monkeypatch, tmp_path, demo, offen):
    monkeypatch.setenv("DEMO_MODUS", demo)
    test = seite("uebersicht")
    assert einfuehrung(test).proto.expanded is offen
    assert BEISPIEL in texte(test)


@pytest.mark.parametrize("beschriftung,titel,erwartet", [
    ("Im Vergleich ansehen", "Lieferantenvergleich", "USB-C-Kabel 2 m, 1.000 Stück, 1 EUR = 1,15 USD"),
    ("Szenarien ansehen", "Szenarien", "USB-C-Kabel 2 m, 1.000 Stück, 1 EUR = 1,15 USD"),
    ("Sammelbestellung ansehen", "Sammelbestellung", "Alles bei Shenzhen Connect bestellen: 23.809,03 €"),
])
def test_einfuehrung_oeffnet_seite_mit_beispiel(beschriftung, titel, erwartet):
    test = AppTest.from_file("../app.py", default_timeout=20)
    for name, wert in {"artikel": "A2", "menge": "7", "kurs": "1,3", "fracht": 3.0, "sammel_menge_A1": "5"}.items():
        test.session_state[f"wert_{name}"] = wert
    test.run()
    knopf(test, beschriftung).click().run()
    assert not test.exception and test.title[0].value == titel
    assert erwartet in texte(test)


def test_einfuehrung_ohne_passendes_beispiel():
    with datenbank.verbindung() as conn:
        conn.execute("DELETE FROM angebote WHERE lieferant_id <> 'L2'")
        conn.commit()
    text = texte(seite("uebersicht"))
    assert "welcher Lieferant wirklich am günstigsten ist" in text and "niedrigsten Angebotspreis" not in text
    with datenbank.verbindung() as conn:
        conn.execute("DELETE FROM staffelpreise")
        conn.execute("DELETE FROM angebote")
        conn.commit()
    seite("uebersicht")
