"""Navigation: Jede Adresse muss auch als erste nach dem Serverstart richtig öffnen."""

import re
from pathlib import Path

ORDNER = Path(__file__).parent.parent


def test_kein_ordner_mit_dem_namen_pages():
    """Neben app.py hält Streamlit einen Ordner pages/ für sein altes automatisches Menü.

    Wer nach dem Serverstart zuerst /szenarien öffnet, bekäme die Seite dann ohne app.py:
    ohne Gestaltung, ohne Navigation und ohne den Hinweis auf die Demodaten. Schon ein leerer
    Ordner reicht dafür.
    """
    assert "pages" not in [p.name.lower() for p in ORDNER.iterdir()]


def test_adressen_bleiben_gleich():
    """Streamlit bildet die Adresse aus dem Dateinamen. Gespeicherte Links sollen weiter gehen."""
    dateien = re.findall(r'st\.Page\("(.+?)"', (ORDNER / "app.py").read_text(encoding="utf-8"))
    assert dateien == [f"seiten/{name}.py" for name in (
        "uebersicht", "vergleich", "sammelbestellung", "szenarien",
        "nutzwertanalyse", "einkaufsanalyse", "daten",
    )]
    assert all((ORDNER / datei).is_file() for datei in dateien)
