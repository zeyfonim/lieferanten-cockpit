# Entscheidungen

Kleine Unklarheiten in der Spezifikation und die gewählte, möglichst einfache Lösung.

## Daten

- Die Demodaten kommen aus `Lieferantenvergleich_Uebung.xlsx`, Blätter Lieferanten, Artikel, Angebote und Bestellungen. Die übrigen Blätter werden ignoriert, die Datei wird nur gelesen. Die Spaltennamen sind in `SPALTEN` in `src/demodaten.py` zugeordnet.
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

- Zusätzliche Dateien neben der vorgegebenen Struktur: `demodaten.py`, `oberflaeche.py`, `diagramme.py`, `format_de.py`. So bleiben die Seiten kurz.
- Artikel, Menge, Kurs und Fracht gelten gemeinsam für Vergleich, Szenarien und Nutzwertanalyse. Auch die Gewichte wirken auf die Seite Vergleich.
- Der Kurs ist ein Textfeld, weil das Zahlenfeld von Streamlit nur einen Dezimalpunkt anzeigt.
- Die Kostenbausteine haben Töne der Akzentfarbe, damit sie nicht mit den Lieferantenfarben verwechselt werden.
- Nur helles Design.

## Import und Export

- Der Import **ersetzt** jede Tabelle, die in der Datei steht. Nur so lassen sich Demodaten durch eigene ersetzen und Preise ändern. Die Vorlage enthält deshalb die aktuellen Daten.
- IDs werden gegen den Stand nach dem Import geprüft.
- Eine CSV-Datei gehört zu genau einer Tabelle, die beim Import gewählt wird.
- `1.234` in einer Textzelle oder CSV-Datei ist mehrdeutig (1234 oder 1,234) und wird abgelehnt.
- `bestellungen` darf leer sein, die anderen Tabellen nicht.
- Der Bericht enthält Formeln ohne gespeicherte Ergebnisse. Excel und LibreOffice rechnen beim Öffnen, eine reine Dateivorschau zeigt eventuell leere Zellen.

## Betrieb

- Die App ist nur auf dem eigenen Rechner erreichbar (`server.address = "localhost"`), weil sie keine Anmeldung hat.
