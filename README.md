# Lieferanten-Cockpit

Eine lokale Web-App, die Lieferanten nach dem tatsächlichen Einstandspreis vergleicht.

> **Demodaten:** Alle Lieferanten, Preise, Zollsätze und Bestellungen in diesem Projekt sind erfunden.

![Seite Übersicht](docs/bilder/uebersicht_1440.jpg)

## Problem

Eine kleine Firma verkauft Elektronikzubehör und vergleicht Angebote von Hand in Excel. Der Angebotspreis führt dabei leicht in die Irre: Ein Kabel für 2,10 USD aus China ist mit Fracht, Zoll und Abwicklung bei 1.000 Stück teurer als ein Kabel für 2,35 EUR aus Polen.

## Lösung

Die App beantwortet drei Fragen:

1. Bei wem sollte ich diesen Artikel in dieser Menge kaufen?
2. Woraus setzt sich der Einstandspreis zusammen?
3. Was ändert sich, wenn Dollarkurs, Fracht oder Menge steigen?

| Seite | Inhalt |
|---|---|
| Übersicht | Kennzahlen des Einkaufs, bester Lieferant je Artikel, Auffälligkeiten in den Bestellungen |
| Vergleich | Empfehlung mit Begründung, Kostenaufbau, Rechenweg, Entscheidungsvorlage als PDF, Bericht als Excel |
| Szenarien | Günstigster Lieferant je Mengenbereich, Kipppunkte für Kurs und Fracht, Break-even für jedes Paar, Szenarien speichern und bis zu drei vergleichen |
| Nutzwertanalyse | Preis, Lieferzeit, Qualität und Risiko mit eigenen Gewichten |
| Einkaufsanalyse | Volumen, Anteile, Lieferverzug und Reklamationen mit Filtern nach Zeitraum, Lieferant und Artikel, jeweils mit SQL |
| Daten | Lieferanten, Artikel und Angebote anlegen, ändern und löschen, Excel oder CSV importieren, zurücksetzen |

![Seite Vergleich](docs/bilder/vergleich_1440.jpg)

![Seite Szenarien](docs/bilder/szenarien_1440.jpg)

Bilder aller Seiten in zwei Breiten liegen in [docs/bilder](docs/bilder), der Stand von Version 1 in [docs/bilder/vorher](docs/bilder/vorher).

## Starten

Voraussetzung: Python 3.12 oder neuer.

**Mac:** `start.command` doppelt anklicken. Beim ersten Start werden die Pakete installiert, dafür ist Internet nötig. Blockiert macOS eine heruntergeladene Datei, hilft Rechtsklick und „Öffnen“.

**Terminal:** Die Befehle werden im Projektordner ausgeführt.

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
Excel/CSV ─> import_excel.py ─> SQLite ─> sql/abfragen/*.sql ─> kalkulation.py ─> auswertung.py ─> pages/
Formular ──> pflege.py ─────┘  (schema.sql)                       (Formeln)          (Aussagen)       ├> export_excel.py
              (prüfen)                                                                                └> entscheidungsvorlage.py
```

| Datei | Aufgabe |
|---|---|
| `app.py` | Start und Navigation |
| `pages/` | Seiten, ohne Geschäftslogik |
| `src/kalkulation.py` | alle Formeln als reine Funktionen |
| `src/auswertung.py` | Aussagen in Textform, aus den Daten berechnet |
| `src/datenbank.py` | Verbindung, Abfragen, Transaktion |
| `src/pflege.py` | Formulare prüfen und speichern, mit den Regeln des Imports |
| `src/entscheidungsvorlage.py` | PDF auf einer Seite |
| `src/gestaltung.py` | Tabellen, Karten, Glossar, CSS |
| `src/import_excel.py`, `src/export_excel.py` | Import mit Prüfung, Bericht mit Formeln |
| `data/demodaten.xlsx` | Quelle der Demodaten (Blätter Lieferanten, Artikel, Angebote, Bestellungen) |
| `src/demodaten.py` | liest diese Blätter und ordnet die Spalten der Datenbank zu |
| `src/oberflaeche.py`, `src/diagramme.py`, `src/format_de.py` | gemeinsame Eingaben, Diagramme, deutsches Format |
| `sql/schema.sql`, `sql/abfragen/` | Tabellen und Abfragen, eine Geschäftsfrage pro Datei |
| `tests/` | Kontrollwerte, SQL, Import, Export, Seiten |

Python, Streamlit, Plotly, pandas, openpyxl, fpdf2, SQLite ohne ORM, pytest. Die Schrift Source Sans im PDF steht unter der SIL Open Font License (`assets/schriften/LICENSE.txt`).

## Einschränkungen

- Die Zollsätze sind erfunden. Echte Sätze hängen von der Zolltarifnummer und dem Ursprungsland ab.
- Skonto ist vereinfacht: Es wird immer gezogen und mindert auch den Zollwert.
- Der Wechselkurs wird von Hand eingegeben.
- Angebote gibt es nur in EUR und USD und ohne Staffelpreise.
- Kipppunkte gelten, wenn sich nur eine Größe ändert. Geprüft wird der Kurs von 0,1 bis 10 und der Frachtfaktor von 0 bis 5.
- Die mögliche Einsparung rechnet alte Bestellungen mit heutigen Angeboten. Sie ist ein Hinweis, keine Abrechnung.
- Bestellungen kommen nur über den Import, dafür gibt es kein Formular.
- Das PDF zeigt höchstens sechs Lieferanten.
- Die Einfuhrumsatzsteuer ist vereinfacht als 19 % der Gesamtkosten berechnet und setzt Vorsteuerabzug voraus.
- Nicht enthalten sind Lagerkosten, Kapitalbindung und Kosten durch Reklamationen.
- Die App ist für eine Person auf einem Rechner gedacht und hat keine Anmeldung.
- Die App ersetzt keine Steuer- oder Zollberatung.

## Entstehung

Portfolio-Projekt eines Studierenden im Studiengang Digital Business. Der Code wurde mit Claude Code (KI-Assistent von Anthropic) nach einer selbst vorgegebenen Spezifikation erstellt. Entscheidungen stehen in [docs/ENTSCHEIDUNGEN.md](docs/ENTSCHEIDUNGEN.md), eine Erklärung auf Russisch in [docs/ERKLAERUNG.md](docs/ERKLAERUNG.md).
