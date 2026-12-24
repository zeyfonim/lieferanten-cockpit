"""Kontrollwerte aus PROMPT.md: zweifach unabhängig geprüft, nicht ändern."""

from dataclasses import replace

import pytest

from src import datenbank
from src import kalkulation as kalk

# Artikel, Menge, Kurs, Fracht, Einstandspreise, Break-even gegen L2/L3, Nutzwerte
KONTROLLWERTE = [
    ("A1", 1000, 1.15, 1, (2.7211, 2.4700, 2.6460), (1724, 1117), (6.74, 9.00, 9.37)),
    ("A2", 1000, 1.15, 1, (13.3060, 14.3200, 14.8960), (368, 309), (7.20, 8.65, 9.17)),
    ("A3", 2000, 1.15, 1, (8.8543, 8.9600, 8.8200), (1475, 2213), (7.18, 8.92, 9.70)),
    ("A3", 2000, 1.15, 2, (9.3435, 8.9600, 8.8200), (7290, 18108), (6.92, 8.92, 9.70)),
    ("A1", 1000, 1.00, 1, (3.0060, 2.4700, 2.6460), (9646, 2006), (6.31, 9.00, 9.37)),
]


def angebote_laden(conn, artikel_id):
    daten = datenbank.abfrage(conn, "angebote_zum_artikel", {"artikel_id": artikel_id})
    return [kalk.Angebot(**zeile) for zeile in daten.to_dict("records")]


def kalkulieren(conn, artikel_id="A1", menge=1000, kurs=1.15, fracht=1):
    return [kalk.kalkuliere(a, menge, kurs, fracht) for a in angebote_laden(conn, artikel_id)]


@pytest.mark.parametrize("artikel,menge,kurs,fracht,preise,mengen,nutzwerte", KONTROLLWERTE)
def test_kontrollwerte(conn, artikel, menge, kurs, fracht, preise, mengen, nutzwerte):
    ergebnis = kalkulieren(conn, artikel, menge, kurs, fracht)
    assert [round(k.einstandspreis, 4) for k in ergebnis] == list(preise)

    l1, l2, l3 = angebote_laden(conn, artikel)
    assert kalk.break_even(l1, l2, kurs, fracht) == kalk.BreakEven("ab_menge", mengen[0])
    assert kalk.break_even(l1, l3, kurs, fracht) == kalk.BreakEven("ab_menge", mengen[1])

    bewertung = kalk.nutzwertanalyse(ergebnis, kalk.STANDARD_GEWICHTE)
    assert [round(n.gesamt, 2) for n in bewertung] == list(nutzwerte)


def test_kontrollwerte_gesamtkosten_und_steuer(conn):
    ergebnis = kalkulieren(conn)
    assert [round(k.gesamtkosten, 2) for k in ergebnis] == [2721.13, 2470.00, 2646.00]
    assert [round(k.einfuhrumsatzsteuer, 2) for k in ergebnis] == [517.01, 0, 0]


@pytest.mark.parametrize("artikel,menge,kurs,fracht", [k[:4] for k in KONTROLLWERTE])
def test_zerlegungen_ergeben_den_einstandspreis(conn, artikel, menge, kurs, fracht):
    for k in kalkulieren(conn, artikel, menge, kurs, fracht):
        fix, variabel = kalk.fixe_und_variable_kosten(k.angebot, kurs, fracht)
        assert variabel + fix / menge == pytest.approx(k.einstandspreis)
        assert sum(kalk.kostenanteile_je_stueck(k).values()) == pytest.approx(k.einstandspreis)


def test_break_even_ist_die_erste_guenstige_menge(conn):
    l1, l2, _ = angebote_laden(conn, "A1")
    for menge, guenstiger in [(1723, False), (1724, True)]:
        preis_l1 = kalk.kalkuliere(l1, menge, 1.15, 1).einstandspreis
        preis_l2 = kalk.kalkuliere(l2, menge, 1.15, 1).einstandspreis
        assert (preis_l1 <= preis_l2) is guenstiger


def test_break_even_sonderfaelle(conn):
    l1, l2, _ = angebote_laden(conn, "A1")
    assert kalk.break_even(l1, replace(l2, preis=1.0), 1.15, 1).status == "nie"
    assert kalk.break_even(l1, l1, 1.15, 1).status == "nie"
    ohne_fixkosten = replace(l1, importfracht_fix=0, lieferung_abwicklung_fix=0)
    assert kalk.break_even(ohne_fixkosten, l2, 1.15, 1).status == "immer"


def test_break_even_exakte_ganze_zahl(conn):
    _, l2, _ = angebote_laden(conn, "A1")
    a = replace(l2, preis=1.0, lieferung_abwicklung_fix=100)
    b = replace(l2, preis=1.1, lieferung_abwicklung_fix=0)
    assert kalk.break_even(a, b, 1.15, 1).menge == 1000


def test_unter_mindestmenge_keine_empfehlung(conn):
    ergebnis = kalkulieren(conn, "A2", menge=400)
    assert min(ergebnis, key=lambda k: k.einstandspreis).angebot.lieferant_id == "L1"
    assert len(ergebnis) == 3
    assert [k.angebot.lieferant_id for k in kalk.rangfolge(ergebnis)] == ["L2", "L3"]
    nutzwerte = kalk.nutzwertanalyse(
        ergebnis, {"preis": 1, "lieferzeit": 0, "qualitaet": 0, "risiko": 0})
    assert kalk.bester_nutzwert(nutzwerte).kalkulation.angebot.lieferant_id == "L2"


def test_niemand_lieferbar(conn):
    ergebnis = kalkulieren(conn, menge=5)
    assert kalk.rangfolge(ergebnis) == []
    assert kalk.bester_nutzwert(kalk.nutzwertanalyse(ergebnis, kalk.STANDARD_GEWICHTE)) is None


def test_genau_mindestmenge_ist_lieferbar(conn):
    assert all(k.lieferbar for k in kalkulieren(conn, menge=500))


def test_gewichte_muessen_100_prozent_ergeben(conn):
    with pytest.raises(ValueError, match="100 %"):
        kalk.nutzwertanalyse(kalkulieren(conn), dict(kalk.STANDARD_GEWICHTE, preis=0.6))


@pytest.mark.parametrize("menge,kurs,fracht", [(0, 1.15, 1), (100, 0, 1), (100, 1.15, -1)])
def test_ungueltige_eingaben(conn, menge, kurs, fracht):
    with pytest.raises(ValueError):
        kalkulieren(conn, menge=menge, kurs=kurs, fracht=fracht)
