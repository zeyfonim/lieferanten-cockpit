"""Mengenbereiche und Kipppunkte. Kontrollwerte vom Auftraggeber: nicht ändern."""

import random
from dataclasses import replace

import pytest

from src import kalkulation as kalk
from tests.test_kalkulation import angebote_laden

BEREICHE = {
    "A1": [(1, 9, []), (10, 405, ["L3"]), (406, 1723, ["L2"]), (1724, None, ["L1"])],
    "A2": [(1, 9, []), (10, 172, ["L3"]), (173, 499, ["L2"]), (500, None, ["L1"])],
    "A3": [(1, 9, []), (10, 2212, ["L3"]), (2213, None, ["L1"])],
}


def kurz(bereiche):
    return [(b.von, b.bis, [a.lieferant_id for a in b.sieger]) for b in bereiche]


@pytest.mark.parametrize("artikel", BEREICHE)
def test_kontrollwerte_bereiche(conn, artikel):
    assert kurz(kalk.mengenbereiche(angebote_laden(conn, artikel), 1.15, 1)) == BEREICHE[artikel]


def test_kontrollwerte_kipppunkte(conn):
    angebote = angebote_laden(conn, "A1")
    l1, l2, _ = angebote
    assert round(kalk.gleichstand_kurs(l1, l2, 1000, 1), 4) == 1.3252
    assert round(kalk.gleichstand_fracht(l1, l2, 1000, 1.15), 4) == 0.5610

    darunter, darueber = kalk.kipppunkte_kurs(angebote, 1000, 1.15, 1)
    assert darunter is None
    assert (round(darueber.wert, 4), darueber.neuer_sieger.lieferant_id) == (1.3252, "L1")
    darunter, darueber = kalk.kipppunkte_fracht(angebote, 1000, 1.15, 1)
    assert darueber is None
    assert (round(darunter.wert, 4), darunter.neuer_sieger.lieferant_id) == (0.5610, "L1")


def test_sieger_wechselt_wirklich_am_kipppunkt(conn):
    angebote = angebote_laden(conn, "A1")

    def sieger(kurs, fracht):
        k = [kalk.kalkuliere(a, 1000, kurs, fracht) for a in angebote]
        return kalk.rangfolge(k)[0].angebot.lieferant_id

    assert [sieger(1.3251, 1), sieger(1.3253, 1)] == ["L2", "L1"]
    assert [sieger(1.15, 0.5611), sieger(1.15, 0.5609)] == ["L2", "L1"]


def test_kipppunkt_ohne_wechsel(conn):
    _, l2, l3 = angebote_laden(conn, "A1")
    assert kalk.gleichstand_kurs(l2, l3, 1000, 1) is None
    assert kalk.kipppunkte_kurs([l2, l3], 1000, 1.15, 1) == (None, None)
    assert kalk.kipppunkte_kurs([l2, l3], 5, 1.15, 1) == (None, None)
    assert kalk.kipppunkte_kurs([], 5, 1.15, 1) == (None, None)


def test_break_even_fuer_eu_paar(conn):
    _, l2, l3 = angebote_laden(conn, "A1")
    assert kalk.break_even(l2, l3, 1.15, 1) == kalk.BreakEven("ab_menge", 406)
    assert kalk.break_even(l3, l2, 1.15, 1) == kalk.BreakEven("bis_menge", 405)


def test_gleiche_angebote_ergeben_gleichstand(conn):
    l2 = angebote_laden(conn, "A1")[1]
    zwilling = replace(l2, lieferant_id="L9", lieferant="Zwilling")
    assert kurz(kalk.mengenbereiche([l2, zwilling], 1.15, 1)) == [
        (1, 99, []), (100, None, ["L2", "L9"])]
    ergebnis = [kalk.kalkuliere(a, 500, 1.15, 1) for a in (l2, zwilling)]
    assert len(kalk.guenstigste(ergebnis)) == 2


def test_randfaelle_anzahl(conn):
    l1 = angebote_laden(conn, "A1")[0]
    assert kurz(kalk.mengenbereiche([], 1.15, 1)) == [(1, None, [])]
    assert kurz(kalk.mengenbereiche([l1], 1.15, 1)) == [(1, 499, []), (500, None, ["L1"])]


def test_bereiche_gegen_vollstaendiges_nachrechnen(conn):
    """Sechs zufällige Lieferanten innerhalb und außerhalb der EU, jede Menge bis 1500."""
    zufall = random.Random(7)
    vorlage = angebote_laden(conn, "A1")[0]
    for _ in range(15):
        angebote = [
            replace(
                vorlage, lieferant_id=f"X{i}", ist_eu=zufall.random() < 0.5,
                waehrung=zufall.choice(["EUR", "USD"]), preis=round(zufall.uniform(2, 3), 2),
                mindestmenge=zufall.choice([1, 50, 300]), skonto=zufall.choice([0, 0.03]),
                importfracht_fix=zufall.choice([0, 200]),
                lieferung_abwicklung_fix=zufall.choice([0, 40, 150]),
            )
            for i in range(6)
        ]
        bereiche = kalk.mengenbereiche(angebote, 1.15, 1)
        assert bereiche[0].von == 1 and bereiche[-1].bis is None
        for vorher, danach in zip(bereiche, bereiche[1:]):
            assert danach.von == vorher.bis + 1
        for menge in range(1, 1501):
            bereich = next(b for b in bereiche if b.von <= menge <= (b.bis or menge))
            beste = kalk.guenstigste([kalk.kalkuliere(a, menge, 1.15, 1) for a in angebote])
            assert {a.lieferant_id for a in bereich.sieger} <= {k.angebot.lieferant_id for k in beste}
            assert bool(bereich.sieger) == bool(beste)
