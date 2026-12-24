"""Mengenbereiche und Kipppunkte. Kontrollwerte vom Auftraggeber: nicht ändern."""

import random
from dataclasses import replace

import pytest

from src import datenbank
from src import kalkulation as kalk
from tests.test_kalkulation import angebote_laden

BEREICHE = {
    "A1": [(1, 9, []), (10, 405, ["L3"]), (406, 1723, ["L2"]), (1724, None, ["L1"])],
    "A2": [(1, 9, []), (10, 172, ["L3"]), (173, 499, ["L2"]), (500, None, ["L1"])],
    "A3": [(1, 9, []), (10, 2212, ["L3"]), (2213, None, ["L1"])],
}


# Mit dem Staffelpreis von L2 (ab 2000 Stück 2,15 EUR), vom Auftraggeber vorgegeben
BEREICHE_MIT_STAFFEL = BEREICHE | {
    "A1": [(1, 9, []), (10, 405, ["L3"]), (406, 1723, ["L2"]), (1724, 1999, ["L1"]),
           (2000, 4071, ["L2"]), (4072, None, ["L1"])],
}


def kurz(bereiche):
    return [(b.von, b.bis, [a.lieferant_id for a in b.sieger]) for b in bereiche]


@pytest.mark.parametrize("artikel", BEREICHE)
def test_kontrollwerte_bereiche(conn, artikel):
    angebote = angebote_laden(conn, artikel, mit_staffeln=False)
    assert kurz(kalk.mengenbereiche(angebote, 1.15, 1)) == BEREICHE[artikel]


@pytest.mark.parametrize("artikel", BEREICHE_MIT_STAFFEL)
def test_kontrollwerte_mit_staffelpreisen(conn, artikel):
    angebote = angebote_laden(conn, artikel)
    bereiche = kalk.mengenbereiche(angebote, 1.15, 1)
    assert kurz(bereiche) == BEREICHE_MIT_STAFFEL[artikel]
    alle_mengen_nachrechnen(angebote, bereiche, 8000)


def alle_mengen_nachrechnen(angebote, bereiche, bis):
    """Jede Menge einzeln kalkulieren und mit den berechneten Bereichen vergleichen."""
    assert bereiche[0].von == 1 and bereiche[-1].bis is None
    for vorher, danach in zip(bereiche, bereiche[1:]):
        assert danach.von == vorher.bis + 1
    for bereich in bereiche:
        for menge in range(bereich.von, min(bereich.bis or bis, bis) + 1):
            beste = kalk.guenstigste([kalk.kalkuliere(a, menge, 1.15, 1) for a in angebote])
            assert {a.lieferant_id for a in bereich.sieger} <= {k.angebot.lieferant_id for k in beste}, menge
            assert bool(bereich.sieger) == bool(beste), menge


def zufaellige_angebote(vorlage, zufall, anzahl, staffeln):
    return [
        replace(
            vorlage, lieferant_id=f"X{i}", ist_eu=zufall.random() < 0.5,
            waehrung=zufall.choice(["EUR", "USD"]), preis=round(zufall.uniform(2, 3), 2),
            mindestmenge=zufall.choice([1, 50, 300]), skonto=zufall.choice([0, 0.03]),
            importfracht_fix=zufall.choice([0, 200]),
            lieferung_abwicklung_fix=zufall.choice([0, 40, 150]),
            staffeln=tuple((m, round(zufall.uniform(1.8, 3), 2))
                           for m in sorted(zufall.sample(range(2, 1500), zufall.randint(0, staffeln)))),
        )
        for i in range(anzahl)
    ]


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


@pytest.mark.parametrize("staffeln", [0, 3])
def test_bereiche_gegen_vollstaendiges_nachrechnen(conn, staffeln):
    """Sechs zufällige Lieferanten innerhalb und außerhalb der EU, jede Menge bis 1500."""
    zufall = random.Random(7)
    vorlage = angebote_laden(conn, "A1")[0]
    for _ in range(12):
        angebote = zufaellige_angebote(vorlage, zufall, 6, staffeln)
        alle_mengen_nachrechnen(angebote, kalk.mengenbereiche(angebote, 1.15, 1), 1500)


# -------------------------------------------------------------- Staffelpreise

def test_staffelpreis_gilt_fuer_die_ganze_bestellung(conn):
    l2 = angebote_laden(conn, "A1")[1]
    assert (l2.lieferant_id, l2.staffeln) == ("L2", ((2000, 2.15),))
    assert [kalk.angebotspreis(l2, m) for m in (1, 1999, 2000, 9999)] == [2.35, 2.35, 2.15, 2.15]
    assert kalk.kalkuliere(l2, 2000, 1.15, 1).warenwert == pytest.approx(4300)


def test_break_even_mit_mehreren_schnittpunkten(conn):
    l1, l2, _ = angebote_laden(conn, "A1")
    assert kalk.break_even(l1, l2, 1.15, 1) == kalk.BreakEven("bereiche", bereiche=((1724, 1999), (4072, None)))


def test_break_even_mit_staffeln_gegen_nachrechnen(conn):
    zufall = random.Random(3)
    vorlage = angebote_laden(conn, "A1")[0]
    gesehen = set()
    for _ in range(40):
        a, b = zufaellige_angebote(vorlage, zufall, 2, 3)
        ergebnis = kalk.break_even(a, b, 1.15, 1)
        gesehen.add(ergebnis.status)
        bereiche = {
            "immer": ((1, None),), "nie": (), "gleich": (), "ab_menge": ((ergebnis.menge, None),),
            "bis_menge": ((1, ergebnis.menge),), "bereiche": ergebnis.bereiche,
        }[ergebnis.status]
        for menge in range(1, 1601):
            preis_a, preis_b = (kalk.kalkuliere(x, menge, 1.15, 1).einstandspreis for x in (a, b))
            if not kalk.gleich(preis_a, preis_b):
                assert (preis_a < preis_b) == any(von <= menge <= (bis or menge) for von, bis in bereiche), menge
    assert "bereiche" in gesehen


def test_kipppunkte_nutzen_den_staffelpreis(conn):
    angebote = angebote_laden(conn, "A1")
    _, darueber = kalk.kipppunkte_kurs(angebote, 3000, 1.15, 1)
    preise = [kalk.kalkuliere(a, 3000, darueber.wert, 1).einstandspreis for a in angebote]
    assert kalk.angebotspreis(angebote[1], 3000) == 2.15
    assert preise[0] == pytest.approx(preise[1])


def test_mehr_bestellen(conn):
    angebote = angebote_laden(conn, "A1")
    mehr = kalk.mehr_bestellen(angebote, 1950, 1.15, 1)
    assert (mehr.groesser.menge, mehr.groesser.angebot.lieferant_id) == (2000, "L2")
    assert mehr.ersparnis == pytest.approx(
        min(kalk.kalkuliere(a, 1950, 1.15, 1).gesamtkosten for a in angebote) - mehr.groesser.gesamtkosten)
    assert kalk.mehr_bestellen(angebote, 1000, 1.15, 1) is None  # 1000 zusätzliche Stück sind teurer
    assert kalk.mehr_bestellen(angebote, 5, 1.15, 1) is None     # keine lieferbare Bestellung zum Vergleich


def test_mehr_bestellen_wegen_mindestmenge(conn):
    """Der Günstigere liefert erst ab 100 Stück, der andere ist viel teurer."""
    l2 = replace(angebote_laden(conn, "A1", mit_staffeln=False)[1], mindestmenge=100)
    teuer = replace(l2, lieferant_id="X", preis=9.0, mindestmenge=1)
    mehr = kalk.mehr_bestellen([l2, teuer], 90, 1.15, 1)
    assert (mehr.groesser.menge, mehr.groesser.angebot.lieferant_id) == (100, "L2")


def test_migration_behaelt_alle_daten(tmp_path):
    """Eine Datenbank aus Version 2 kennt keine Staffelpreise."""
    pfad = tmp_path / "alt.db"
    with datenbank.verbindung(pfad) as conn:
        conn.execute("DROP TABLE staffelpreise")
        conn.execute("UPDATE angebote SET preis = 7.77 WHERE angebot_id = 'AN05'")
        conn.execute("INSERT INTO szenarien VALUES (1, 'Meins', 'A1', 500, 1.2, 1)")
        conn.execute("PRAGMA user_version = 1")
        conn.commit()
        tabellen = [t for t in datenbank.EINFUEGEN if t != "staffelpreise"]
        vorher = {t: datenbank.abfrage(conn, f"tabelle_{t}") for t in tabellen}
    for _ in range(2):
        with datenbank.verbindung(pfad) as conn:
            assert all(datenbank.abfrage(conn, f"tabelle_{t}").equals(vorher[t]) for t in tabellen)
            assert datenbank.abfrage(conn, "tabelle_staffelpreise").empty
            assert conn.execute("PRAGMA user_version").fetchone()[0] == 2
