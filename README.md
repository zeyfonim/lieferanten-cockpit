# Lieferanten-Cockpit

Eine lokale Web-App, die Lieferanten nach dem tatsächlichen Einstandspreis vergleicht.

> **Demodaten:** Alle Lieferanten, Preise, Zollsätze und Bestellungen in diesem Projekt sind erfunden.

![Seite Vergleich](docs/screenshot_vergleich.jpg)

## Problem

Eine kleine Firma verkauft Elektronikzubehör und vergleicht Angebote von Hand in Excel. Der Angebotspreis führt dabei leicht in die Irre: Ein Kabel für 2,10 USD aus China ist mit Fracht, Zoll und Abwicklung bei 1.000 Stück teurer als ein Kabel für 2,35 EUR aus Polen.

## Lösung

Die App beantwortet drei Fragen:

1. Bei wem sollte ich diesen Artikel in dieser Menge kaufen?
2. Woraus setzt sich der Einstandspreis zusammen?
3. Was ändert sich, wenn Dollarkurs, Fracht oder Menge steigen?

| Seite | Inhalt |
|---|---|
| Vergleich | Empfehlung mit Begründung, Kostenaufbau, Rechenweg, Excel-Bericht |
| Szenarien | Einstandspreis nach Menge, Break-even, Vergleich mit dem Basisszenario |
| Nutzwertanalyse | Preis, Lieferzeit, Qualität und Risiko mit eigenen Gewichten |
| Einkaufsanalyse | Volumen, Lieferverzug und Reklamationen aus der Bestellhistorie, jeweils mit SQL |
| Daten | Tabellen ansehen, Vorlage laden, Excel oder CSV importieren, zurücksetzen |

## Starten

Voraussetzung: Python 3.12 oder neuer. Die Befehle werden im Projektordner ausgeführt.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/streamlit run app.py
```

Die App öffnet sich unter <http://localhost:8501>. Die Datenbank `daten/cockpit.db` entsteht beim ersten Start mit den Demodaten. Es gibt keine externen APIs und keine Zugangsschlüssel.

Tests ausführen:

```bash
.venv/bin/pytest
```

Ein Test rechnet den Excel-Bericht mit LibreOffice nach. Ohne LibreOffice wird er übersprungen.

## Architektur

```
Excel/CSV ─> import_excel.py ─> SQLite ─> sql/abfragen/*.sql ─> kalkulation.py ─> pages/ ─> Diagramm
              (prüfen)         (schema.sql)                       (Formeln)     └> export_excel.py ─> Bericht
```

| Datei | Aufgabe |
|---|---|
| `app.py` | Start und Navigation |
| `pages/` | Seiten, ohne Geschäftslogik |
| `src/kalkulation.py` | alle Formeln als reine Funktionen |
| `src/datenbank.py` | Verbindung, Abfragen, Transaktion |
| `src/import_excel.py`, `src/export_excel.py` | Import mit Prüfung, Bericht mit Formeln |
| `Lieferantenvergleich_Uebung.xlsx` | Quelle der Demodaten (Blätter Lieferanten, Artikel, Angebote, Bestellungen) |
| `src/demodaten.py` | liest diese Blätter und ordnet die Spalten der Datenbank zu |
| `src/oberflaeche.py`, `src/diagramme.py`, `src/format_de.py` | gemeinsame Eingaben, Diagramme, deutsches Format |
| `sql/schema.sql`, `sql/abfragen/` | Tabellen und Abfragen, eine Geschäftsfrage pro Datei |
| `tests/` | Kontrollwerte, SQL, Import, Export, Seiten |

Python, Streamlit, Plotly, pandas, openpyxl, SQLite ohne ORM, pytest.

## Einschränkungen

- Die Zollsätze sind erfunden. Echte Sätze hängen von der Zolltarifnummer und dem Ursprungsland ab.
- Skonto ist vereinfacht: Es wird immer gezogen und mindert auch den Zollwert.
- Der Wechselkurs wird von Hand eingegeben.
- Die Einfuhrumsatzsteuer ist vereinfacht als 19 % der Gesamtkosten berechnet und setzt Vorsteuerabzug voraus.
- Nicht enthalten sind Lagerkosten, Kapitalbindung und Kosten durch Reklamationen.
- Die App ist für eine Person auf einem Rechner gedacht und hat keine Anmeldung.
- Die App ersetzt keine Steuer- oder Zollberatung.

## Entstehung

Portfolio-Projekt eines Studierenden im Studiengang Digital Business. Der Code wurde mit Claude Code (KI-Assistent von Anthropic) nach einer selbst vorgegebenen Spezifikation erstellt. Entscheidungen stehen in [docs/ENTSCHEIDUNGEN.md](docs/ENTSCHEIDUNGEN.md), eine Erklärung auf Russisch in [docs/ERKLAERUNG.md](docs/ERKLAERUNG.md).
