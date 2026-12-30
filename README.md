# Lieferanten-Cockpit

**Projekt in 30 Sekunden:** [zeyfonim.github.io/lieferanten-cockpit](https://zeyfonim.github.io/lieferanten-cockpit/)
<br>**Online-Demo:** [lieferantenvergleich.streamlit.app](https://lieferantenvergleich.streamlit.app/)
<br>Nach einer Pause bitte auf „Yes, get this app back up!“ klicken, der Start dauert etwa eine halbe Minute.

Vergleicht Angebote nach dem, was ein Stück im Lager wirklich kostet: mit Fracht, Zoll, Skonto und Abwicklung.
<br>Empfiehlt einen Lieferanten nach Preis, Risiko und Nutzwert und zeigt, ab wann die Empfehlung kippt.
<br>Verteilt mehrere Artikel auf die günstigsten Lieferanten und berechnet die optimale Bestellmenge.
<br>Wertet bisherige Bestellungen aus: mögliche Einsparung, Lieferverzug und Reklamationen.

> **Demodaten:** Alle Lieferanten, Preise, Zollsätze und Bestellungen in diesem Projekt sind erfunden.

![Seite Übersicht](docs/bilder/uebersicht_1440.jpg)

## Problem

Eine kleine Firma verkauft Elektronikzubehör und vergleicht Angebote von Hand in Excel. Der Angebotspreis führt dabei leicht in die Irre: Ein Kabel für 2,10 USD aus China ist mit Fracht, Zoll und Abwicklung bei 1.000 Stück teurer als ein Kabel für 2,35 EUR aus Polen.

## Lösung

Die App beantwortet fünf Fragen:

1. Bei wem sollte ich diesen Artikel in dieser Menge kaufen?
2. Woraus setzt sich der Einstandspreis zusammen?
3. Was ändert sich, wenn Dollarkurs, Fracht oder Menge steigen?
4. Wer liefert was, wenn ich mehrere Artikel zusammen bestelle?
5. Wie viel sollte ich auf einmal bestellen, damit das Jahr am wenigsten kostet?

| Seite | Inhalt |
|---|---|
| Übersicht | Kurze Einführung mit Beispiel, mögliche Einsparung, Kennzahlen des Einkaufs, bester Lieferant je Artikel, Auffälligkeiten in den Bestellungen |
| Vergleich | Eine Antwort: „Klare Empfehlung“ oder „Abwägung nötig“ nach Preis, Risiko und Nutzwert. Kostenaufbau, Rechenweg, Entscheidungsvorlage als PDF, Bericht als Excel |
| Sammelbestellung | Beste Verteilung mehrerer Artikel auf die Lieferanten, verglichen mit „alles bei einem“ und „jeder Artikel einzeln“, dazu Lieferzeit, Verzug und Reklamationen der empfohlenen Lieferanten. Bericht als PDF und Excel |
| Szenarien | Günstigster Lieferant je Mengenbereich mit Staffelpreisen, Hinweis „Mehr bestellen lohnt sich“, Kipppunkte für Kurs und Fracht, Break-even für jedes Paar, optimale Bestellmenge mit Lager- und Bestellkosten, Reichweite und Grenze für den Vorrat, Szenarien speichern und bis zu drei vergleichen |
| Nutzwertanalyse | Preis, Lieferzeit, Qualität und Risiko mit eigenen Gewichten, Vorschlag für die Qualitätspunkte aus der Bestellhistorie |
| Einkaufsanalyse | Volumen, Anteile, Lieferverzug und Reklamationen mit Filtern nach Zeitraum, Lieferant und Artikel, jeweils mit SQL |
| Daten | Lieferanten, Artikel, Angebote, Staffelpreise und Bestellungen suchen, anlegen, ändern und löschen, Excel oder CSV importieren, alles sichern und wiederherstellen |

![Seite Vergleich](docs/bilder/vergleich_1440.jpg)

![Seite Szenarien](docs/bilder/szenarien_1440.jpg)

Auf allen Seiten mit Preisen übernimmt ein Knopf den offiziellen Dollarkurs der Europäischen Zentralbank.

![Seite Sammelbestellung](docs/bilder/sammelbestellung_1440.jpg)

![Optimale Bestellmenge](docs/bilder/bestellmenge_1440.jpg)

Bilder aller Seiten in zwei Breiten liegen in [docs/bilder](docs/bilder).

## Starten

Voraussetzung: Python 3.12 oder neuer.

**Mac:** `start.command` doppelt anklicken. Beim ersten Start werden die Pakete installiert, dafür ist Internet nötig. Blockiert macOS die heruntergeladene Datei, einmal doppelt anklicken, die Meldung schließen und dann unter Systemeinstellungen > Datenschutz & Sicherheit ganz unten „Dennoch öffnen“ wählen.

**Terminal:** Die Befehle werden im Projektordner ausgeführt.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/streamlit run app.py --server.address=localhost
```

Die App öffnet sich unter <http://localhost:8501>. Mit `--server.address=localhost` ist sie im Netzwerk nicht sichtbar, denn sie hat keine Anmeldung. Die Datenbank `daten/cockpit.db` entsteht beim ersten Start mit den Demodaten. Zugangsschlüssel sind nicht nötig. Ins Internet geht die App nur, wenn jemand „EZB-Kurs übernehmen“ anklickt. Sonst läuft sie ohne Verbindung.

Tests und Codeprüfung brauchen ein paar Pakete mehr:

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/pytest
.venv/bin/ruff check .
```

Zwei Tests rechnen die Excel-Berichte mit LibreOffice nach. Ohne LibreOffice werden sie übersprungen. Kein Test braucht Internet. `.github/workflows/tests.yml` führt beides bei jedem Push auf GitHub aus, mit Python 3.12 und 3.13. `.github/workflows/pages.yml` veröffentlicht die Projektseite, wenn sich `web/` auf `main` ändert.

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
Excel/CSV ─> import_excel.py ─> SQLite ─> sql/abfragen/*.sql ─> kalkulation.py ─> auswertung.py ─> seiten/
Formular ──> pflege.py ─────┘  (schema.sql)                       (Formeln)          (Aussagen)       ├> export_excel.py
              (prüfen)                                                                                └> entscheidungsvorlage.py
```

| Datei | Aufgabe |
|---|---|
| `app.py` | Start und Navigation |
| `seiten/` | Seiten, ohne Geschäftslogik |
| `src/kalkulation.py` | alle Formeln als reine Funktionen |
| `src/sammelbestellung.py` | beste Verteilung mehrerer Artikel |
| `src/bestellmenge.py` | optimale Bestellmenge je Lieferant |
| `src/ezb.py` | Dollarkurs der EZB laden |
| `src/auswertung.py` | Aussagen in Textform, aus den Daten berechnet |
| `src/datenbank.py` | Verbindung, Abfragen, Transaktion |
| `src/pflege.py` | Formulare prüfen und speichern, mit den Regeln des Imports |
| `src/sicherung.py` | alle Daten sichern und wiederherstellen |
| `src/demo.py` | eigene Datenbank je Besucher in der Online-Demo |
| `src/entscheidungsvorlage.py` | PDF auf einer Seite |
| `src/sammelbericht.py` | PDF zur Sammelbestellung |
| `src/gestaltung.py` | Tabellen, Karten, Glossar, CSS |
| `src/import_excel.py`, `src/export_excel.py` | Import mit Prüfung, Berichte mit Formeln |
| `data/demodaten.xlsx` | Quelle der Demodaten (Blätter Lieferanten, Artikel, Angebote, Staffelpreise, Bestellungen) |
| `src/demodaten.py` | liest diese Blätter und ordnet die Spalten der Datenbank zu |
| `src/oberflaeche.py`, `src/diagramme.py`, `src/format_de.py` | gemeinsame Eingaben, Diagramme, deutsches Format |
| `sql/schema.sql`, `sql/abfragen/` | Tabellen und Abfragen, eine Geschäftsfrage pro Datei |
| `web/` | Projektseite für GitHub Pages, eine HTML-Datei mit Bildern |
| `tests/` | Kontrollwerte, SQL, Import, Export, Seiten, Zahlen der Projektseite |

Python, Streamlit, Plotly, pandas, openpyxl, fpdf2, requests, SQLite ohne ORM, pytest, ruff. Schriften im PDF: Source Sans unter der SIL Open Font License (`assets/schriften/LICENSE.txt`), für chinesische, japanische und koreanische Zeichen Droid Sans Fallback unter der Apache License 2.0 (`assets/schriften/LICENSE-DroidSansFallback.txt`).

## Einschränkungen

- Die Zollsätze sind erfunden. Echte Sätze hängen von der Zolltarifnummer und dem Ursprungsland ab.
- Skonto ist vereinfacht: Es wird immer gezogen und mindert auch den Zollwert.
- Der EZB-Kurs ist ein Referenzkurs. Die Bank rechnet beim Bezahlen mit einem etwas anderen Kurs.
- Sammelbestellung: Es werden höchstens 200.000 Verteilungen geprüft. Bei mehr bittet die App um eine kürzere Liste, statt eine Näherung zu zeigen. Ein Artikel kommt immer komplett von einem Lieferanten, Lieferzeit und Zuverlässigkeit werden gezeigt, zählen bei der Verteilung aber nicht.
- Optimale Bestellmenge: gerechnet mit gleichmäßigem Verbrauch und gleichen Preisen im ganzen Jahr, ohne Lagerplatz, Haltbarkeit und Mengenvorteile durch Sammelbestellungen.
- Angebote gibt es nur in EUR und USD. Ein Staffelpreis gilt immer für die ganze Bestellung, nicht nur für die Stücke ab der Stufe.
- Kipppunkte gelten, wenn sich nur eine Größe ändert. Geprüft wird der Kurs von 0,1 bis 10 und der Frachtfaktor von 0 bis 5.
- Die mögliche Einsparung rechnet alte Bestellungen mit heutigen Angeboten. Sie ist ein Hinweis, keine Abrechnung.
- Der risikobereinigte Preis ist ein Richtwert: Eine Reklamation zählt wie der volle Verlust des Stücks, Verzug fließt nicht ein.
- Schriften wie Arabisch oder Thai und Emojis kann das PDF nicht darstellen. Dort steht für jedes Zeichen ☐.
- Das PDF zeigt höchstens sechs Lieferanten, ein Diagramm höchstens acht. Die Tabellen zeigen alle.
- Die Einfuhrumsatzsteuer ist vereinfacht als 19 % der Gesamtkosten berechnet und setzt Vorsteuerabzug voraus.
- Lagerkosten zählen nur bei der optimalen Bestellmenge. Reklamationen und Zinsen während der Lieferzeit stehen nur im risikobereinigten Preis, nicht im Einstandspreis.
- Die App ist für eine Person auf einem Rechner gedacht und hat keine Anmeldung. Der Demo-Modus trennt Besucher, ist aber kein Schutz für echte Firmendaten.
- Die App ersetzt keine Steuer- oder Zollberatung.

## Entstehung

Portfolio-Projekt eines Studierenden im Studiengang Digital Business. Idee, Thema und Produktentscheidungen stammen von mir. Spezifikation, Formeln, Kontrollwerte und Code sind mit Hilfe von Claude (KI-Assistent von Anthropic) entstanden.

Wie Unklarheiten gelöst wurden, steht in [docs/ENTSCHEIDUNGEN.md](docs/ENTSCHEIDUNGEN.md).
