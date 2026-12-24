# Lieferanten-Cockpit

**Online-Demo:** [lieferantenvergleich.streamlit.app](https://lieferantenvergleich.streamlit.app/)

Vergleicht Angebote nach dem, was ein Stück im Lager wirklich kostet: mit Fracht, Zoll, Skonto und Abwicklung.
<br>Empfiehlt einen Lieferanten nach Preis, Risiko und Nutzwert und zeigt, ab wann die Empfehlung kippt.
<br>Wertet bisherige Bestellungen aus: mögliche Einsparung, Lieferverzug und Reklamationen.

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
| Übersicht | Mögliche Einsparung, Kennzahlen des Einkaufs, bester Lieferant je Artikel, Auffälligkeiten in den Bestellungen |
| Vergleich | Eine Antwort: „Klare Empfehlung“ oder „Abwägung nötig“ nach Preis, Risiko und Nutzwert. Kostenaufbau, Rechenweg, Entscheidungsvorlage als PDF, Bericht als Excel |
| Szenarien | Günstigster Lieferant je Mengenbereich mit Staffelpreisen, Hinweis „Mehr bestellen lohnt sich“, Kipppunkte für Kurs und Fracht, Break-even für jedes Paar, Szenarien speichern und bis zu drei vergleichen |
| Nutzwertanalyse | Preis, Lieferzeit, Qualität und Risiko mit eigenen Gewichten, Vorschlag für die Qualitätspunkte aus der Bestellhistorie |
| Einkaufsanalyse | Volumen, Anteile, Lieferverzug und Reklamationen mit Filtern nach Zeitraum, Lieferant und Artikel, jeweils mit SQL |
| Daten | Lieferanten, Artikel, Angebote, Staffelpreise und Bestellungen suchen, anlegen, ändern und löschen, Excel oder CSV importieren, alles sichern und wiederherstellen |

![Seite Vergleich](docs/bilder/vergleich_1440.jpg)

![Seite Szenarien](docs/bilder/szenarien_1440.jpg)

Bilder aller Seiten in zwei Breiten liegen in [docs/bilder](docs/bilder).

## Starten

Voraussetzung: Python 3.12 oder neuer.

**Mac:** `start.command` doppelt anklicken. Beim ersten Start werden die Pakete installiert, dafür ist Internet nötig. Blockiert macOS eine heruntergeladene Datei, hilft Rechtsklick und „Öffnen“.

**Terminal:** Die Befehle werden im Projektordner ausgeführt.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/streamlit run app.py --server.address=localhost
```

Die App öffnet sich unter <http://localhost:8501>. Mit `--server.address=localhost` ist sie im Netzwerk nicht sichtbar, denn sie hat keine Anmeldung. Die Datenbank `daten/cockpit.db` entsteht beim ersten Start mit den Demodaten. Es gibt keine externen APIs und keine Zugangsschlüssel.

Tests ausführen:

```bash
.venv/bin/pytest
```

Ein Test rechnet den Excel-Bericht mit LibreOffice nach. Ohne LibreOffice wird er übersprungen. `.github/workflows/tests.yml` führt alle Tests bei jedem Push auf GitHub aus.

## Online-Demo

Mit `DEMO_MODUS=1` bekommt jeder Besucher eine eigene Datenbank mit Demodaten. Niemand sieht die Änderungen eines anderen. Beim Neuladen der Seite beginnt die Demo von vorn, nach 24 Stunden ohne Nutzung wird die Datei beim nächsten Besuch gelöscht.

Lokal ausprobieren:

```bash
DEMO_MODUS=1 .venv/bin/streamlit run app.py --server.address=localhost
```

Auf einem Server wird `DEMO_MODUS` als Umgebungsvariable gesetzt oder in den Secrets von Streamlit eingetragen:

```toml
DEMO_MODUS = "1"
```

Die Umgebungsvariable hat Vorrang. Ohne `DEMO_MODUS` nutzen alle dieselbe Datei `daten/cockpit.db`, deshalb darf die Einstellung online nicht fehlen.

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
| `src/sicherung.py` | alle Daten sichern und wiederherstellen |
| `src/demo.py` | eigene Datenbank je Besucher in der Online-Demo |
| `src/entscheidungsvorlage.py` | PDF auf einer Seite |
| `src/gestaltung.py` | Tabellen, Karten, Glossar, CSS |
| `src/import_excel.py`, `src/export_excel.py` | Import mit Prüfung, Bericht mit Formeln |
| `data/demodaten.xlsx` | Quelle der Demodaten (Blätter Lieferanten, Artikel, Angebote, Staffelpreise, Bestellungen) |
| `src/demodaten.py` | liest diese Blätter und ordnet die Spalten der Datenbank zu |
| `src/oberflaeche.py`, `src/diagramme.py`, `src/format_de.py` | gemeinsame Eingaben, Diagramme, deutsches Format |
| `sql/schema.sql`, `sql/abfragen/` | Tabellen und Abfragen, eine Geschäftsfrage pro Datei |
| `tests/` | Kontrollwerte, SQL, Import, Export, Seiten |

Python, Streamlit, Plotly, pandas, openpyxl, fpdf2, SQLite ohne ORM, pytest. Die Schrift Source Sans im PDF steht unter der SIL Open Font License (`assets/schriften/LICENSE.txt`).

## Einschränkungen

- Die Zollsätze sind erfunden. Echte Sätze hängen von der Zolltarifnummer und dem Ursprungsland ab.
- Skonto ist vereinfacht: Es wird immer gezogen und mindert auch den Zollwert.
- Der Wechselkurs wird von Hand eingegeben.
- Angebote gibt es nur in EUR und USD. Ein Staffelpreis gilt immer für die ganze Bestellung, nicht nur für die Stücke ab der Stufe.
- Kipppunkte gelten, wenn sich nur eine Größe ändert. Geprüft wird der Kurs von 0,1 bis 10 und der Frachtfaktor von 0 bis 5.
- Die mögliche Einsparung rechnet alte Bestellungen mit heutigen Angeboten. Sie ist ein Hinweis, keine Abrechnung.
- Der risikobereinigte Preis ist ein Richtwert: Eine Reklamation zählt wie der volle Verlust des Stücks, Verzug fließt nicht ein.
- Das PDF zeigt höchstens sechs Lieferanten, ein Diagramm höchstens acht. Die Tabellen zeigen alle.
- Die Einfuhrumsatzsteuer ist vereinfacht als 19 % der Gesamtkosten berechnet und setzt Vorsteuerabzug voraus.
- Lagerkosten sind nicht enthalten. Reklamationen und Zinsen während der Lieferzeit stehen nur im risikobereinigten Preis, nicht im Einstandspreis.
- Die App ist für eine Person auf einem Rechner gedacht und hat keine Anmeldung. Der Demo-Modus trennt Besucher, ist aber kein Schutz für echte Firmendaten.
- Die App ersetzt keine Steuer- oder Zollberatung.

## Entstehung

Portfolio-Projekt eines Studierenden im Studiengang Digital Business. Idee, Thema und Produktentscheidungen stammen von mir. Spezifikation, Formeln, Kontrollwerte und Code sind mit Hilfe von Claude (KI-Assistent von Anthropic) entstanden.

Wie Unklarheiten gelöst wurden, steht in [docs/ENTSCHEIDUNGEN.md](docs/ENTSCHEIDUNGEN.md).
