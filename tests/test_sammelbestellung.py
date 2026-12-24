"""Kontrollwerte der Sammelbestellung: vorgegeben, nicht ändern."""

import itertools
import random
import time
from dataclasses import replace

import pytest

from src import datenbank
from src import kalkulation as kalk
from src import sammelbestellung as sammel


@pytest.fixture
def angebote(conn):
    return {i: datenbank.angebote_laden(conn, i) for i in ("A1", "A2", "A3")}


def zuordnung(verteilung):
    return {p.artikel_id: lieferung.lieferant_id for lieferung in verteilung.lieferungen for p in lieferung.positionen}


def summe_einzeln(angebote, mengen, kurs=1.15, fracht=1):
    return sum(k.gesamtkosten for k in sammel.einzeln(angebote, mengen, kurs, fracht).values())


@pytest.mark.parametrize("mengen,einzeln,beste,wer", [
    ((1000, 1000, 1000), 24596.00, 23809.03, ("L1", "L1", "L1")),
    ((500, 500, 500), 12712.50, 12260.22, ("L1", "L1", "L1")),
    ((300, 200, 300), 6399.80, 6311.00, ("L2", "L2", "L3")),
])
def test_kontrollwerte(angebote, mengen, einzeln, beste, wer):
    mengen = dict(zip(angebote, mengen))
    ergebnis = sammel.beste_verteilung(angebote, mengen, 1.15, 1)
    assert round(summe_einzeln(angebote, mengen), 2) == einzeln
    assert round(ergebnis.gesamtkosten, 2) == beste
    assert tuple(zuordnung(ergebnis)[i] for i in angebote) == wer


def test_kontrollwerte_alles_bei_einem(angebote):
    ergebnis = sammel.alles_bei_einem(angebote, dict.fromkeys(angebote, 1000), 1.15, 1)
    assert [(e.lieferant_id, round(e.verteilung.gesamtkosten, 2)) for e in ergebnis] == [
        ("L1", 23809.03), ("L2", 25570.00), ("L3", 26362.00)]


def test_unmoeglich_wegen_mindestmenge_oder_ohne_angebot(angebote):
    mengen = {"A1": 300, "A2": 200, "A3": 300}
    l1 = sammel.alles_bei_einem(angebote, mengen, 1.15, 1)[-1]
    assert l1.lieferant_id == "L1" and l1.verteilung is None
    assert [i for i, _ in l1.unter_mindestmenge] == ["A1", "A2", "A3"]
    ohne = angebote | {"A2": angebote["A2"][1:]}
    l1 = sammel.alles_bei_einem(ohne, dict.fromkeys(angebote, 1000), 1.15, 1)[-1]
    assert l1.ohne_angebot == ("A2",) and l1.verteilung is None


def test_ein_artikel_kostet_wie_die_bezugskalkulation(angebote):
    for a in angebote["A2"]:
        verteilung = sammel.verteilen({"A2": a}, {"A2": 1000}, 1.15, 2)
        assert verteilung.gesamtkosten == pytest.approx(kalk.kalkuliere(a, 1000, 1.15, 2).gesamtkosten)


def test_fixe_fracht_nach_warenwert_und_staffel_je_artikel(angebote):
    l1 = {i: a[0] for i, a in angebote.items()}
    mengen = {"A1": 2000, "A2": 1000, "A3": 500}
    lieferung = sammel.verteilen(l1, mengen, 1.15, 1).lieferungen[0]
    ware = [p.ware for p in lieferung.positionen]
    for p in lieferung.positionen:
        a = l1[p.artikel_id]
        fix = p.kalkulation.importfracht - a.importfracht_je_stueck * mengen[p.artikel_id]
        assert fix == pytest.approx(a.importfracht_fix * p.ware / sum(ware))
        # Die Preisstufe richtet sich nach der Menge dieses Artikels, nicht nach der Summe.
        assert p.kalkulation.preis_eur == kalk.preis_in_euro(a, mengen[p.artikel_id], 1.15)


def zufaellige_angebote(zufall, lieferanten, artikel):
    kopf = [dict(lieferant_id=f"L{n}", lieferant=f"Lieferant {n}", ist_eu=zufall.random() < 0.5,
                 skonto=zufall.choice([0, 0.02, 0.03]), importfracht_fix=zufall.choice([0, 200, 450]),
                 lieferung_abwicklung_fix=zufall.choice([0, 50, 250]), lieferzeit_tage=5, punkte_lieferzeit=5,
                 punkte_qualitaet=5, punkte_risiko=5) for n in range(lieferanten)]
    ergebnis = {}
    for i in range(artikel):
        zoll, fracht = zufall.choice([0, 0.03, 0.12]), zufall.uniform(0, 1)
        ergebnis[f"A{i}"] = [kalk.Angebot(
            **k, preis=(preis := zufall.uniform(2, 3)), waehrung=zufall.choice(["EUR", "USD"]),
            mindestmenge=zufall.choice([1, 100, 500]), importfracht_je_stueck=fracht, zollsatz=zoll,
            staffeln=((400, preis * 0.9),) if zufall.random() < 0.4 else (),
        ) for k in kopf if zufall.random() < 0.9] or [kalk.Angebot(
            **kopf[0], preis=2, waehrung="EUR", mindestmenge=1, importfracht_je_stueck=0, zollsatz=0)]
    return ergebnis


def test_gegen_unabhaengige_rechnung():
    """Rechnet jede Verteilung mit ausgeschriebener Formel nach, für 1 bis 5 Lieferanten."""
    zufall = random.Random(4)

    def kosten(auswahl, mengen, kurs, faktor):
        gesamt = 0
        for lieferant in {a.lieferant_id for a in auswahl.values()}:
            teile = [(a, mengen[i]) for i, a in auswahl.items() if a.lieferant_id == lieferant]
            ware = [max([(1, a.preis), *(s for s in a.staffeln if s[0] <= m)])[1] * m
                    / (kurs if a.waehrung == "USD" else 1) * (1 - a.skonto) for a, m in teile]
            for (a, m), w in zip(teile, ware):
                fracht = 0 if a.ist_eu else (a.importfracht_fix * w / sum(ware) + a.importfracht_je_stueck * m) * faktor
                gesamt += (w + fracht) * (1 if a.ist_eu else 1 + a.zollsatz)
            gesamt += teile[0][0].lieferung_abwicklung_fix
        return gesamt

    for runde in range(60):
        angebote = zufaellige_angebote(zufall, runde % 5 + 1, zufall.randint(1, 4))
        mengen = {i: zufall.choice([50, 300, 700]) for i in angebote}
        kurs, faktor = zufall.uniform(0.9, 1.4), zufall.choice([0, 1, 2.5])
        moeglich = [[a for a in angebote[i] if a.mindestmenge <= mengen[i]] for i in mengen]
        alle = [kosten(dict(zip(mengen, v)), mengen, kurs, faktor) for v in itertools.product(*moeglich)]
        ergebnis = sammel.beste_verteilung(angebote, mengen, kurs, faktor)
        assert sammel.anzahl_varianten(angebote, mengen) == len(alle)
        if not alle:
            assert ergebnis is None and sammel.einzeln(angebote, mengen, kurs, faktor) is None
            continue
        assert ergebnis.gesamtkosten == pytest.approx(min(alle))
        assert ergebnis.gesamtkosten <= summe_einzeln(angebote, mengen, kurs, faktor) + 1e-6


def test_gleichstand_nimmt_weniger_lieferanten():
    a = kalk.Angebot("L1", "A", True, 2, "EUR", 1, 0, 0, 0, 0, 0, 5, 5, 5, 5)
    b = replace(a, lieferant_id="L2", lieferant="B")
    ergebnis = sammel.beste_verteilung({"A1": [a, b], "A2": [b]}, {"A1": 10, "A2": 10}, 1.15, 1)
    assert len(ergebnis.lieferungen) == 1 and ergebnis.gleich_gute == 1


def test_zu_viele_varianten_ergeben_keine_naeherung():
    angebote = zufaellige_angebote(random.Random(1), 1, 1)["A0"]
    zwei = [replace(angebote[0], lieferant_id=f"L{n}", mindestmenge=1) for n in range(2)]
    mengen = {f"A{i}": 10 for i in range(18)}
    with pytest.raises(ValueError, match="262144"):
        sammel.beste_verteilung(dict.fromkeys(mengen, zwei), mengen, 1.15, 1)
    mengen.popitem()  # 131.072 Verteilungen
    start = time.perf_counter()
    assert sammel.beste_verteilung(dict.fromkeys(mengen, zwei), mengen, 1.15, 1)
    dauer = time.perf_counter() - start
    print(f"{dauer:.2f} s")
    assert dauer < 5
