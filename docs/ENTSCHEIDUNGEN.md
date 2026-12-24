# Entscheidungen

Kleine Unklarheiten in der Spezifikation und die gewählte, möglichst einfache Lösung.

## Daten

- Die Demodaten kommen aus `data/demodaten.xlsx`, Blätter Lieferanten, Artikel, Angebote und Bestellungen. Die Datei wird nur gelesen. Die Spaltennamen sind in `SPALTEN` in `src/demodaten.py` zugeordnet.
- In der erfundenen Historie hat Shenzhen Connect mehr Verzug und Reklamationen. Das ist eine Annahme der Demodaten, keine Erkenntnis.
- IDs sind Text (`L1`, `A1`, `AN01`, `B001`). Skonto und Zollsatz sind Anteile (0,02 = 2 %).
- Die Tabellen sind `STRICT`, damit SQLite Datentypen wirklich prüft.
- `verzug_tage` ist mindestens 0. Zu frühe Lieferungen zählen als pünktlich.

## Rechnung

- **Break-even „bis N Stück“:** Abweichend von der ursprünglichen Spezifikation heißt es bei niedrigeren Fixkosten und höheren variablen Kosten nicht „nie“, sondern „günstiger bis N Stück“. Bei genau gleichem Preis gilt eine Menge nicht als günstiger. Sind Fixkosten und variable Kosten gleich, steht „bei jeder Menge gleich teuer“.
- **Break-even und Mindestmenge:** Der Break-even ist rein rechnerisch. Liegt er unter der Mindestmenge, steht die bestellbare Menge dabei.
- **Gleitkomma:** Vor dem Aufrunden wird 0,000000001 abgezogen, damit aus genau 1.000 Stück nicht 1.001 werden.
- **Nutzwert und Mindestmenge:** Der niedrigste Einstandspreis wird über alle Lieferanten bestimmt, auch über nicht lieferbare. Empfohlen werden nur lieferbare.
- **Basisszenario:** 1.000 Stück, Kurs 1,15, Frachtfaktor 1,0. Die Werte stehen als Konstanten in `src/kalkulation.py`.

## Oberfläche

- Zusätzliche Dateien neben der vorgegebenen Struktur in `src/` halten die Seiten kurz.
- Artikel, Menge, Kurs und Fracht gelten gemeinsam für Vergleich, Szenarien und Nutzwertanalyse. Auch die Gewichte wirken auf die Seite Vergleich.
- Menge, Kurs und die Formularfelder sind Textfelder, weil das Zahlenfeld von Streamlit nur einen Dezimalpunkt kennt. So sind `1,15` und `5.000` möglich.
- Die Kostenbausteine haben Töne der Akzentfarbe, damit sie nicht mit den Lieferantenfarben verwechselt werden.
- Nur helles Design.
- Tabellen sind eigenes HTML statt `st.dataframe`. Nur so passen sie bei 1024 px in die Breite und stehen Zahlen rechtsbündig. Dafür lassen sie sich nicht per Klick sortieren.
- Jeder Lieferant bekommt beim Anlegen eine Farbnummer in `lieferant_farben`. Die Farbe bleibt gleich, auch wenn Filter oder Rangfolge sich ändern. Reichen die Farben nicht, sind weitere Lieferanten grau. Der Name steht immer dabei.
- Bei gesetztem Filter heißt es „In dieser Auswahl steht …“, weil sich die Anteile nur auf die Auswahl beziehen.

## Import und Export

- Der Import **ersetzt** jede Tabelle, die in der Datei steht. Nur so lassen sich Demodaten durch eigene ersetzen und Preise ändern. Die Vorlage enthält deshalb die aktuellen Daten.
- IDs werden gegen den Stand nach dem Import geprüft.
- Eine CSV-Datei gehört zu genau einer Tabelle. Die App schlägt sie anhand der Spaltennamen vor.
- `1.234` in einer Textzelle oder CSV-Datei ist mehrdeutig (1234 oder 1,234) und wird abgelehnt.
- `bestellungen` darf leer sein, die anderen Tabellen nicht.
- Der Bericht enthält Formeln ohne gespeicherte Ergebnisse. Excel und LibreOffice rechnen beim Öffnen, eine reine Dateivorschau zeigt eventuell leere Zellen.

## Version 2

- **Mengenbereiche:** Bei gleichem Preis genau im Schnittpunkt zählt, wer ab hier günstiger bleibt.
- **Kipppunkte:** Gesucht wird der nächste Wechsel unter und über dem aktuellen Wert, Mindestmengen bleiben unverändert.
- **Einsparung:** Beide Seiten werden mit heutigen Angeboten gerechnet, nicht mit dem historischen Preis. Sonst würde ein alter Preis mit einem neuen verglichen.
- **Szenarien** speichern nur Artikel, Menge, Kurs und Fracht, keine Ergebnisse. Ändert sich ein Angebot, ändert sich auch das Ergebnis.
- **Löschen:** Vorher wird gezählt, was mitgelöscht wird. Ohne Häkchen bleibt der Knopf gesperrt.
- **Demodaten** werden nur beim allerersten Start geladen. Das merkt sich `PRAGMA user_version`. Eine geleerte Datenbank bleibt leer.
- **PDF:** `fpdf2` ist klein und braucht kein weiteres Programm. Die Schrift liegt im Projekt, weil die Standardschriften im PDF kein € kennen. `pypdf` liest das PDF nur in den Tests.
- **Übungsdatei:** `Lieferantenvergleich_Uebung.xlsx` ist nicht Teil des Repositorys und wurde aus der lokalen Historie entfernt.

## Betrieb

- `start.command` merkt sich die installierte `requirements.txt` in `.venv` und installiert nur bei Änderungen neu.

- Die App ist nur auf dem eigenen Rechner erreichbar (`server.address = "localhost"`), weil sie keine Anmeldung hat.
