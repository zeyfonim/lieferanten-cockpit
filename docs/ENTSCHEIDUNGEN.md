# Entscheidungen

Kleine Unklarheiten in der Spezifikation und die gewählte, möglichst einfache Lösung.

## Daten

- Die Demodaten kommen aus `data/demodaten.xlsx`, Blätter Lieferanten, Artikel, Angebote, Staffelpreise und Bestellungen. Die Datei wird nur gelesen. Die Spaltennamen sind in `SPALTEN` in `src/demodaten.py` zugeordnet.
- In der erfundenen Historie hat Shenzhen Connect mehr Verzug und Reklamationen. Das ist eine Annahme der Demodaten, keine Erkenntnis.
- IDs sind Text (`L1`, `A1`, `AN01`, `B001`). Skonto und Zollsatz sind Anteile (0,02 = 2 %).
- Die Tabellen sind `STRICT`, damit SQLite Datentypen wirklich prüft.
- `verzug_tage` ist mindestens 0. Zu frühe Lieferungen zählen als pünktlich.

## Rechnung

- **Break-even „bis N Stück“:** Abweichend von der ursprünglichen Spezifikation heißt es bei niedrigeren Fixkosten und höheren variablen Kosten nicht „nie“, sondern „günstiger bis N Stück“. Bei genau gleichem Preis gilt eine Menge nicht als günstiger. Sind Fixkosten und variable Kosten gleich, steht „bei jeder Menge gleich teuer“.
- **Break-even und Mindestmenge:** Der Break-even ist rein rechnerisch. Liegt er unter der Mindestmenge, steht die bestellbare Menge dabei.
- **Gleitkomma:** Vor dem Aufrunden wird 0,000000001 abgezogen, damit aus genau 1.000 Stück nicht 1.001 werden.
- **Nutzwert und Mindestmenge:** Seit Version 3 zählen nur Lieferanten, die diese Menge liefern können. Die anderen bekommen keine Punkte und keinen Rang.
- **Basisszenario:** 1.000 Stück, Kurs 1,15, Frachtfaktor 1,0. Die Werte stehen als Konstanten in `src/kalkulation.py`.

## Oberfläche

- Zusätzliche Dateien neben der vorgegebenen Struktur in `src/` halten die Seiten kurz.
- Artikel, Menge, Kurs und Fracht gelten gemeinsam für Vergleich, Szenarien und Nutzwertanalyse. Auch die Gewichte wirken auf die Seite Vergleich.
- Menge, Kurs und die Formularfelder sind Textfelder, weil das Zahlenfeld von Streamlit nur einen Dezimalpunkt kennt. So sind `1,15` und `5.000` möglich.
- Die Kostenbausteine haben Töne der Akzentfarbe, damit sie nicht mit den Lieferantenfarben verwechselt werden.
- Nur helles Design.
- Tabellen sind eigenes HTML statt `st.dataframe`. Nur so passen sie bei 1024 px in die Breite und stehen Zahlen rechtsbündig. Sortiert wird mit einem kleinen eigenen Skript (`assets/tabellen.js`).
- Auf dem Telefon zeigen Tabellen zuerst die wichtigsten Spalten. „Alle Angaben zeigen“ öffnet den Rest als Karten. Passt eine Tabelle trotzdem nicht, weisen ein Hinweis und ein Schatten am Rand auf das seitliche Verschieben hin.
- Jeder Lieferant bekommt beim Anlegen eine Farbnummer in `lieferant_farben`. Die Farbe bleibt gleich, auch wenn Filter oder Rangfolge sich ändern. Reichen die Farben nicht, sind weitere Lieferanten grau. Der Name steht immer dabei.
- Bei gesetztem Filter heißt es „In dieser Auswahl steht …“, weil sich die Anteile nur auf die Auswahl beziehen.

## Import und Export

- Der Import **ersetzt** jede Tabelle, die in der Datei steht. Nur so lassen sich Demodaten durch eigene ersetzen und Preise ändern. Die Vorlage enthält deshalb die aktuellen Daten.
- IDs werden gegen den Stand nach dem Import geprüft.
- Eine CSV-Datei gehört zu genau einer Tabelle. Die App schlägt sie anhand der Spaltennamen vor.
- `1.234` in einer Textzelle oder CSV-Datei ist mehrdeutig (1234 oder 1,234) und wird abgelehnt.
- `bestellungen` und `staffelpreise` dürfen leer sein, die anderen Tabellen nicht.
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

## Version 3

- **Staffelpreise:** Der Preis der Stufe gilt für die ganze Bestellung. Dadurch kann eine größere Menge insgesamt weniger kosten, und zwei Preislinien können sich mehrmals kreuzen. Der Break-even nennt dann alle Bereiche.
- **Import:** Ersetzt eine Datei die Angebote, verschwinden Stufen, deren Angebot es nicht mehr gibt. Die Vorschau zeigt das vorher an.
- **Nachkommastellen:** Stückpreise haben 2 Stellen. Nur wenn zwei verschiedene Preise sonst gleich aussähen, bekommt die ganze Tabelle mehr, höchstens 4.
- **Risikobereinigter Preis:** Die Reklamationsquote zählt über alle Artikel des Lieferanten, weil es je Artikel oft zu wenige Bestellungen gibt. Ohne Historie steht „keine Erfahrung“, nicht 0 %.
- **Empfehlung:** Bei Gleichstand reicht es, wenn ein Lieferant überall mit vorn liegt. „Mehrkosten“ vergleicht immer mit dem niedrigsten Einstandspreis.
- **Qualitätspunkte aus der Historie** sind ein Vorschlag. Übernommen wird nur per Knopf, und er lässt sich rückgängig machen.
- **Sortieren:** Kurze Tabellen sortiert der Browser. Bestellungen sortiert Python, weil der Browser nur eine Seite mit 25 Zeilen kennt.
- **Suche:** Wörter dürfen überall stehen, Zahlen müssen vorn passen. Sonst fände „7“ auch 4.987.
- **Bearbeiten:** Zur Wahl stehen nur die Zeilen, die in der Tabelle gerade sichtbar sind. Eine Liste mit 5.000 Einträgen wäre langsam und unübersichtlich.
- **Viele Lieferanten:** Ein Diagramm zeigt höchstens acht. Lieferanten ohne eigene Farbe sind im Monatsdiagramm zusammengefasst.
- **Sicherung:** Eine JSON-Datei statt der SQLite-Datei. Man kann sie lesen und vor dem Ersetzen vollständig prüfen. Eine fremde Datenbankdatei würde die App dagegen ungeprüft öffnen.
- **Demo-Modus:** Die Datenbank hängt an der Sitzung, nicht an einem Cookie. Neuladen beginnt deshalb von vorn, dafür braucht es keine Einwilligung und keine Anmeldung.

## Version 4

- **Fixe Fracht verteilen:** Der Anteil jedes Artikels richtet sich nach seinem Warenwert nach Skonto. Das ist nötig, weil der Zoll je Artikel verschieden ist und auch auf die Fracht anfällt. Lieferung & Abwicklung ist nicht zollpflichtig und steht deshalb nur je Lieferant.
- **Alle Verteilungen prüfen:** Gezählt werden nur Lieferanten, deren Mindestmenge erreicht ist. Über 200.000 Möglichkeiten gibt es kein Ergebnis, sondern die Bitte, die Liste zu kürzen. Bei gleichen Kosten gewinnt die Verteilung mit weniger Lieferanten.
- **„Jeder Artikel einzeln“** heißt: eine eigene Bestellung je Artikel. Kommen zwei Artikel zufällig vom selben Lieferanten, fallen dessen Fixkosten trotzdem zweimal an.
- **Excel zur Sammelbestellung:** Kurs und Frachtfaktor rechnen mit. Die Verteilung selbst und die Preisstufen wählt nur die App, das steht oben im Blatt.
- **Optimale Bestellmenge:** Innerhalb einer Preisstufe hat die Kurve genau einen Tiefpunkt. Deshalb reichen die ganzen Zahlen neben dem Andler-Wert und die Grenzen der Stufen. Tests vergleichen das mit jeder einzelnen Menge.
- **Bestellungen im Jahr** dürfen krumm sein, zum Beispiel 1,3. Es ist ein Durchschnitt über mehrere Jahre.
- **Jahresbedarf** wird je Artikel gemerkt, Startwert 12.000 Stück. Lagerkostensatz und Bestellkosten gelten für alle Artikel.
- **EZB-Kurs:** Abruf nur auf Klick, danach vier Stunden Zwischenspeicher für alle Besucher. Fehler werden nicht gespeichert, der nächste Klick versucht es neu. Das Datum verschwindet, sobald jemand einen anderen Kurs eintippt.
- **Einführung:** Das Beispiel wird in den Daten gesucht, nicht fest in den Text geschrieben. Mit eigenen Daten erscheint so ein eigenes Beispiel oder eine allgemeine Erklärung. Die Knöpfe stellen 1.000 Stück, Kurs 1,15 und Frachtfaktor 1,0 ein, damit Text und Seite zusammenpassen.

## Version 4.1

- **Zweite Schrift im PDF:** Droid Sans Fallback hat mit 3,4 MB alle üblichen chinesischen, japanischen und koreanischen Zeichen, Noto Sans CJK wäre um ein Mehrfaches größer. Sie wird nur geladen, wenn ein Zeichen fehlt, und das PDF enthält nur die benutzten Zeichen. Einen fetten Schnitt gibt es nicht.
- **Ersatzzeichen:** Fehlt ein Zeichen auch dort, steht ☐. Unsichtbare Steuerzeichen fallen weiter weg.
- **Fehler in fpdf2 2.9.0:** Beginnt eine Zelle in der zweiten Schrift, druckt die Bibliothek daneben falsche Ziffern. `_schrift_eintragen()` umgeht das, ein Test prüft es auch nach einem Seitenumbruch.
- **Höchstens Vorrat:** Erlaubt sind 0,1 bis 12 Monate, weil eine Bestellung nie größer ist als der Jahresbedarf. Das Diagramm zeigt die Kurve trotzdem ganz, mit einer Linie an der Grenze.
- **Hinweis ab 6 Monaten Reichweite:** Er ändert die Empfehlung nicht. Lagerplatz und Veralten lassen sich nicht seriös in Euro schätzen.
- **Verzug und Reklamationen in der Sammelbestellung** zählen über alle Bestellungen beim Lieferanten, wie beim risikobereinigten Preis. Sie stehen nur zur Information da.
- **ruff:** Drei Regeln sind aus, die Gründe stehen in `ruff.toml`.
- **pip-audit am 25.12.2026:** ein Fund, Pillow 13.0.0 (CVE-2026-137940), noch ohne korrigierte Version. Betroffen ist nur die Funktion `ImageMath`. Weder die App noch Streamlit oder fpdf2 benutzen sie.

## Version 4.2

- **Ordner `seiten/` statt `pages/`:** Einen Ordner `pages/` neben `app.py` hält Streamlit für sein altes automatisches Menü. War nach dem Serverstart die erste geöffnete Adresse nicht die Startseite, lief die Seite ohne `app.py`, also ohne Gestaltung, Navigation und Hinweis auf die Demodaten. Die Adressen sind gleich geblieben. Ein Test verhindert, dass der Ordner zurückkommt.
- **Projektseite in `web/`:** Eine HTML-Datei ohne Generator, Skripte und fremde Schriften. Die Content-Security-Policy erlaubt nur eigene Bilder. Die Zahlen stehen fest im Text, `tests/test_web.py` rechnet sie nach und schlägt fehl, wenn sie nicht mehr zur App passen.
- **Bilder der Projektseite** gibt es in zwei Fassungen, breit und fürs Telefon. Ein verkleinertes Bild vom Rechner wäre auf dem Telefon nicht lesbar. Wie die App sind sie nur hell, im dunklen Design etwas gedämpft.

## Betrieb

- `start.command` merkt sich die installierte `requirements.txt` in `.venv` und installiert nur bei Änderungen neu.
- Die App hat keine Anmeldung. `start.command` und die Befehle in der README starten sie deshalb mit `--server.address=localhost`, dann ist sie nur auf dem eigenen Rechner erreichbar. In `config.toml` steht die Adresse nicht, sonst wäre die Online-Demo nicht erreichbar.
- `DEMO_MODUS` kommt aus der Umgebungsvariable, sonst aus `st.secrets`. Fehlt beides, läuft die App lokal mit einer Datenbank.
