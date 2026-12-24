"""Kontrollwerte der optimalen Bestellmenge: vorgegeben, nicht ändern."""

import random

import pytest

from src import bestellmenge
from src import kalkulation as kalk
from tests.test_kalkulation import angebote_laden

KONTROLLWERTE = [
    ("A1", 12000, [(9435, 25963.43), (4023, 26670.99), (1506, 32150.45)]),
    ("A2", 6000, [(2644, 78948.43), (1107, 86777.88), (449, 90044.49)]),
    ("A3", 12000, [(4567, 105886.52), (1977, 108565.89), (825, 106567.46)]),
]


def durchprobieren(a, bedarf, kurs, fracht, satz, kosten, bis=None):
    """Jede Menge einzeln, mit der ausgeschriebenen Formel aus der Aufgabe."""
    def jahr(q):
        k = kalk.kalkuliere(a, q, kurs, fracht)
        return bedarf / q * (k.gesamtkosten + kosten) + q / 2 * k.einstandspreis * satz
    return min(map(jahr, range(a.mindestmenge, (bedarf if bis is None else bis) + 1)), default=None)


@pytest.mark.parametrize("artikel,bedarf,erwartet", KONTROLLWERTE)
def test_kontrollwerte(conn, artikel, bedarf, erwartet):
    for a, (menge, kosten) in zip(angebote_laden(conn, artikel), erwartet, strict=True):
        plan = bestellmenge.optimale_bestellmenge(a, bedarf, 1.15, 1)
        assert (plan.menge, round(plan.jahreskosten, 2)) == (menge, kosten)
        assert plan.jahreskosten == pytest.approx(durchprobieren(a, bedarf, 1.15, 1, 0.1, 25), abs=1e-6)
        assert plan.bestellungen == bedarf / menge


def test_gegen_vollstaendiges_durchprobieren():
    zufall = random.Random(7)
    for _ in range(150):
        preis = zufall.uniform(0.5, 20)
        stufen = sorted(zufall.sample(range(2, 2500), zufall.randint(0, 3)))
        a = kalk.Angebot("L", "L", zufall.random() < 0.5, preis, "USD", zufall.choice([1, 90, 700]), 0.02,
                         zufall.choice([0, 450]), 0.2, 0.05, zufall.choice([0, 120]), 5, 5, 5, 5,
                         tuple((ab, preis * zufall.uniform(0.7, 1.1)) for ab in stufen))
        werte = (zufall.choice([1, 500, 2500]), 1.15, zufall.choice([0, 1, 3]),
                 zufall.choice([0, 0.01, 0.1, 1]), zufall.choice([0, 25, 300]))
        monate = zufall.choice([None, None, 1, 2.5, 6, 11.9])
        grenze = bestellmenge.hoechstmenge(werte[0], monate)
        plan = bestellmenge.optimale_bestellmenge(a, *werte, monate)
        bestes = durchprobieren(a, *werte, bis=grenze)
        if bestes is None:
            assert plan is None
        else:
            assert plan.jahreskosten == pytest.approx(bestes, abs=1e-6)
            assert a.mindestmenge <= plan.menge <= grenze


def test_mindestmenge_ueber_jahresbedarf(conn):
    l1, l2, _ = angebote_laden(conn, "A1")
    assert bestellmenge.optimale_bestellmenge(l1, 499, 1.15, 1) is None
    assert bestellmenge.optimale_bestellmenge(l1, 500, 1.15, 1).menge == 500
    assert bestellmenge.optimale_bestellmenge(l2, 499, 1.15, 1) is not None


def test_hoechstens_sechs_monate_vorrat(conn):
    """Kontrollwerte: vorgegeben, nicht ändern."""
    erwartet = [(6000, 26160.40, 6.0), (4023, 26670.99, 4.0), (1506, 32150.45, 1.5)]
    for a, soll in zip(angebote_laden(conn, "A1"), erwartet, strict=True):
        plan = bestellmenge.optimale_bestellmenge(a, 12000, 1.15, 1, hoechstens_monate=6)
        assert (plan.menge, round(plan.jahreskosten, 2), round(plan.reichweite, 1)) == soll
        assert plan.jahreskosten == pytest.approx(durchprobieren(a, 12000, 1.15, 1, 0.1, 25, bis=6000), abs=1e-6)
    l1 = angebote_laden(conn, "A1")[0]
    assert round(bestellmenge.optimale_bestellmenge(l1, 12000, 1.15, 1).reichweite, 1) == 9.4


def test_vorratsgrenze_wird_abgerundet(conn):
    assert [bestellmenge.hoechstmenge(b, m) for b, m in
            ((12000, None), (12000, 4.1), (1000, 5), (100, 0.1), (12000, 12), (12000, 24))] == [12000, 4100, 416, 0, 12000, 12000]
    l1 = angebote_laden(conn, "A1")[0]  # Mindestmenge 500
    assert bestellmenge.optimale_bestellmenge(l1, 12000, 1.15, 1, hoechstens_monate=0.5).menge == 500
    assert bestellmenge.optimale_bestellmenge(l1, 11999, 1.15, 1, hoechstens_monate=0.5) is None
