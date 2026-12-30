"""Tabellen und Diagramme müssen auch auf dem Telefon lesbar sein."""

import re
from pathlib import Path

from src import diagramme, gestaltung
from src.gestaltung import Spalte

ORDNER = Path(__file__).parent.parent


def html(spalten):
    return gestaltung._tabelle_html(spalten, [["A", "1", "2"]], None, 0, None, False)


def test_nebenspalten_sind_markiert_und_aufklappbar():
    text = html([Spalte("Name"), Spalte("Preis", True), Spalte("Menge", True, neben=True)])
    assert text.count('class="zahl neben"') == 2  # Kopf und Zelle
    assert "Alle Angaben zeigen" in text


def test_ohne_nebenspalten_kein_knopf():
    assert "lc-mehr" not in html([Spalte("Name"), Spalte("Preis", True), Spalte("Menge", True)])


def test_karten_kennen_die_spaltennamen_und_maskieren_sie():
    # Spaltennamen können vom Nutzer stammen, zum Beispiel Lieferanten oder Szenarien.
    text = html([Spalte("Name"), Spalte('"><script>', True), Spalte("Menge", True, neben=True)])
    assert "<script>" not in text
    assert 'data-titel="Menge"' in text


def test_jede_breite_tabelle_hat_nebenspalten():
    """Mehr als vier feste Spalten passen nicht auf ein Telefon."""
    for seite in (ORDNER / "seiten").glob("*.py"):
        for liste in re.findall(r"gestaltung\.tabelle\(\s*\[(.*?)\],\n", seite.read_text(encoding="utf-8"), flags=re.S):
            anzahl = liste.count("Spalte(")
            assert anzahl - liste.count("neben=") <= 4, f"{seite.name}: {liste[:80]}"


def test_obere_leiste_ist_nicht_durchsichtig():
    regel = re.search(r'\[data-testid="stHeader"\] \{(.*?)\}', gestaltung.CSS)[1]
    assert "background: white" in regel


def test_monatsachse_nennt_das_jahr_nur_beim_wechsel():
    bild = diagramme.volumen_je_monat(["2025-11", "2025-12", "2026-01", "2026-02"], [("L1", "A", [1, 2, 3, 4])],
                                      {"L1": "#000000"})
    assert list(bild.layout.xaxis.ticktext) == ["Nov<br>2025", "Dez", "Jan<br>2026", "Feb"]
