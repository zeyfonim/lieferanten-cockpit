"""Mit 50 Lieferanten und 5000 Bestellungen muss jede Seite in unter 2 Sekunden fertig sein."""

import random
import time
from datetime import date, timedelta

import pytest
from streamlit.testing.v1 import AppTest

from src import datenbank, diagramme
from src import kalkulation as kalk

GRENZE = 2.0
LIEFERANTEN, ARTIKEL, BESTELLUNGEN = 50, 10, 5000


def grosse_daten() -> dict[str, list[dict]]:
    """Zufällige, aber immer gleiche Daten. Jeder Lieferant bietet jeden Artikel an."""
    zufall = random.Random(1)
    lieferanten = [{
        "lieferant_id": f"L{i}", "name": f"Lieferant {i} GmbH", "land": zufall.choice(["China", "Polen", "Italien"]),
        "ist_eu": int(i % 3 > 0), "skonto": zufall.choice([0, 0.02]), "importfracht_fix": zufall.choice([0, 450]),
        "lieferung_abwicklung_fix": zufall.choice([0, 50, 250]), "lieferzeit_tage": zufall.randint(1, 60),
        "punkte_lieferzeit": zufall.randint(1, 10), "punkte_qualitaet": zufall.randint(1, 10),
        "punkte_risiko": zufall.randint(1, 10),
    } for i in range(1, LIEFERANTEN + 1)]
    artikel = [{"artikel_id": f"A{i}", "name": f"Artikel {i}", "zollsatz": 0.04, "importfracht_je_stueck": 0.1}
               for i in range(1, ARTIKEL + 1)]
    angebote = [{
        "angebot_id": f"AN{lf['lieferant_id']}{a['artikel_id']}", "lieferant_id": lf["lieferant_id"],
        "artikel_id": a["artikel_id"], "preis": round(zufall.uniform(2, 3), 2),
        "waehrung": zufall.choice(["EUR", "USD"]), "mindestmenge": zufall.choice([1, 100, 500]),
    } for lf in lieferanten for a in artikel]
    staffeln = [{"angebot_id": a["angebot_id"], "ab_menge": menge, "preis": round(a["preis"] * faktor, 2)}
                for a in angebote[::3] for menge, faktor in ((1000, 0.95), (5000, 0.9))]
    bestellungen = [{
        "bestell_id": f"B{i:05d}", "bestelldatum": (date(2023, 1, 1) + timedelta(zufall.randrange(1400))).isoformat(),
        "lieferant_id": zufall.choice(lieferanten)["lieferant_id"], "artikel_id": zufall.choice(artikel)["artikel_id"],
        "menge": (menge := zufall.randint(1, 5000)), "stueckpreis_eur": round(zufall.uniform(2, 3), 2),
        "verzug_tage": zufall.randint(0, 9), "reklamation_stueck": menge // 40,
    } for i in range(1, BESTELLUNGEN + 1)]
    return {"lieferanten": lieferanten, "artikel": artikel, "angebote": angebote, "staffelpreise": staffeln,
            "bestellungen": bestellungen}


@pytest.fixture(scope="module")
def grosse_datenbank(tmp_path_factory):
    pfad = tmp_path_factory.mktemp("gross") / "gross.db"
    with datenbank.verbindung(pfad) as conn:
        datenbank.tabellen_ersetzen(conn, grosse_daten())
    return pfad


@pytest.mark.parametrize("name,zustand", [
    ("uebersicht", {}), ("vergleich", {}), ("sammelbestellung", {}), ("szenarien", {}), ("nutzwertanalyse", {}),
        ("einkaufsanalyse", {}),
    *(("daten", {"wert_ansicht": a}) for a in ("lieferanten", "angebote", "staffelpreise", "bestellungen", "import")),
    ("daten", {"wert_ansicht": "bestellungen", "wert_suche_bestellungen": "Lieferant 7 artikel 3"}),
])
def test_seite_ist_schnell(grosse_datenbank, monkeypatch, name, zustand):
    monkeypatch.setattr(datenbank, "DB_PFAD", grosse_datenbank)
    test = AppTest.from_file(f"../seiten/{name}.py", default_timeout=30)
    for schluessel, wert in zustand.items():
        test.session_state[schluessel] = wert
    start = time.perf_counter()
    test.run()
    dauer = time.perf_counter() - start
    assert not test.exception and not test.error
    print(f"{name} {zustand}: {dauer:.2f} s")
    assert dauer < GRENZE


def test_diagramme_bleiben_lesbar(grosse_datenbank):
    """Nie mehr als HOECHSTENS Lieferanten in einem Diagramm, die Sieger sind immer dabei."""
    with datenbank.verbindung(grosse_datenbank) as conn:
        angebote = datenbank.angebote_laden(conn, "A1")
        farben = diagramme.farben_je_lieferant(datenbank.farbnummern(conn))
    bereiche = kalk.mengenbereiche(angebote, 1.15, 1)
    bild = diagramme.preis_nach_menge(angebote, 1000, 1.15, 1, bereiche, farben)
    linien = {spur.name for spur in bild.data if spur.mode == "lines"}
    assert len(linien) == diagramme.HOECHSTENS
    assert {b.sieger[0].lieferant for b in bereiche if b.sieger} <= linien

    reihen = [(a.lieferant_id, a.lieferant, [1.0, 2.0]) for a in angebote]
    bild = diagramme.volumen_je_monat(["2026-01", "2026-02"], reihen, farben)
    assert len(bild.data) == 9 and bild.data[-1].name == "42 weitere Lieferanten"
    assert [sum(werte) for werte in zip(*(spur.y for spur in bild.data))] == [50, 100]
