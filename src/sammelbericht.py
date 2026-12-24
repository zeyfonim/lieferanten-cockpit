"""Bericht zur Sammelbestellung als PDF. Bei vielen Artikeln geht er über mehrere Seiten."""

from datetime import UTC, date, datetime, time

from src import auswertung
from src import format_de as f
from src import sammelbestellung as sammel
from src.entscheidungsvorlage import LEISE, LINIE, TEXT, Seite, aufzaehlung


def _tabelle(pdf: Seite, spalten: list[tuple[str, int]], zeilen: list[list[str]], links: int = 1,
             fett: int | None = None) -> None:
    """links: So viele Spalten stehen linksbündig. fett: Nummer der hervorgehobenen Zeile."""
    hoehe = 6 * pdf.groesse
    pdf.set_draw_color(*LINIE)
    for nummer, zeile in enumerate([[name for name, _ in spalten], *zeilen]):
        pdf.schrift(9 if nummer else 8, fett=nummer == 0 or nummer - 1 == fett, farbe=TEXT if nummer else LEISE)
        for i, (text, (_, breite)) in enumerate(zip(zeile, spalten)):
            pdf.cell(breite, hoehe, pdf.passend(text, breite - 2), border="B", align="L" if i < links else "R")
        pdf.ln(hoehe)


def erstellen(
    artikel: dict[str, str], mengen: dict[str, int], kurs: float, frachtfaktor: float, beste: sammel.Verteilung,
    summe_einzeln: float, alternativen: list[sammel.AllesBeiEinem],
    zuverlaessigkeit: list[list[str]], datum: date | None = None,
) -> bytes:
    """zuverlaessigkeit: die Zeilen aus auswertung.sammel_zuverlaessigkeit()."""
    angaben = (artikel, mengen, kurs, frachtfaktor, beste, summe_einzeln, alternativen, zuverlaessigkeit,
               datum or date.today())
    # Etwas kleinere Schrift, wenn der Bericht damit auf eine Seite passt. Sonst mehrere Seiten in normaler Größe.
    for groesse in (1.0, 0.92, 0.84):
        pdf = _bericht(groesse, *angaben)
        if pdf.pages_count == 1:
            return bytes(pdf.output())
    return bytes(_bericht(1.0, *angaben).output())


def _bericht(groesse: float, artikel, mengen, kurs, frachtfaktor, beste, summe_einzeln, alternativen,
             zuverlaessigkeit, datum) -> Seite:
    pdf = Seite(groesse)
    pdf.set_auto_page_break(True, 18)
    pdf.set_title("Sammelbestellung")
    # Ohne Uhrzeit ergibt derselbe Inhalt dieselbe Datei, sonst würde der Download-Link ungültig.
    pdf.set_creation_date(datetime.combine(datum, time(), UTC))
    pdf.absatz("Sammelbestellung", 19, fett=True)
    pdf.absatz(f"{f.anzahl(len(mengen), 'Artikel', 'Artikel')}. Stand: {datum.strftime('%d.%m.%Y')}", 10, farbe=LEISE)

    pdf.ueberschrift("Empfehlung")
    pdf.absatz(auswertung.sammel_titel(beste, summe_einzeln, artikel), 13, fett=True)

    pdf.ueberschrift("Lieferzeit und Zuverlässigkeit")
    _tabelle(pdf, [("Lieferant", 60), ("Lieferzeit", 34), ("Verzug im Schnitt", 40), ("Reklamationsquote", 40)],
             zuverlaessigkeit)
    pdf.abstand(1)
    pdf.absatz(auswertung.SAMMEL_ZUVERLAESSIGKEIT, 8, farbe=LEISE)

    pdf.ueberschrift("Beste Verteilung")
    _tabelle(pdf, [("Artikel", 40), ("Lieferant", 32), ("Menge", 16), ("Angebot", 20), ("Ware", 24), ("Fracht", 21),
                   ("Zoll", 21)], [
        [artikel[p.artikel_id], lf.lieferant, f.zahl(p.kalkulation.menge), auswertung.angebotspreis(p.kalkulation),
         f.euro(p.ware), f.euro(p.kalkulation.importfracht), f.euro(p.kalkulation.zoll)]
        for lf in beste.lieferungen for p in lf.positionen
    ], links=2)

    pdf.ueberschrift("Kosten je Lieferant")
    zeilen = [[lf.lieferant, f.euro(lf.ware), f.euro(lf.importfracht), f.euro(lf.zoll), f.euro(lf.abwicklung),
               f.euro(lf.gesamtkosten)] for lf in beste.lieferungen]
    zeilen.append(["Summe", *(f.euro(sum(getattr(lf, feld) for lf in beste.lieferungen))
                              for feld in ("ware", "importfracht", "zoll", "abwicklung", "gesamtkosten"))])
    _tabelle(pdf, [("Lieferant", 50), ("Ware nach Skonto", 27), ("Importfracht", 22), ("Zoll", 20), ("Abwicklung", 25),
                   ("Gesamtkosten", 30)], zeilen, fett=len(zeilen) - 1)

    pdf.ueberschrift("Vergleich")
    _tabelle(pdf, [("Variante", 74), ("Gesamtkosten", 50), ("Mehrkosten", 50)],
             [[name, kosten, mehr] for name, kosten, mehr, _ in auswertung.sammel_vergleich(beste, summe_einzeln, alternativen)],
             fett=0)

    unmoeglich = [f"{e.lieferant}: {auswertung.sammel_unmoeglich(e, artikel)}." for e in alternativen if not e.verteilung]
    if unmoeglich:
        pdf.ueberschrift("Diese Lieferanten können nicht alles liefern")
        aufzaehlung(pdf, unmoeglich)
    pdf.ueberschrift("So wird gerechnet")
    aufzaehlung(pdf, [
        *auswertung.SAMMEL_REGEL,
        f"Wechselkurs 1 EUR = {f.kurs(kurs)} USD, Frachtfaktor {f.zahl(frachtfaktor, 1)}. Ohne Umsatzsteuer.",
    ])
    pdf.abstand(3)
    pdf.absatz("Erstellt mit dem Lieferanten-Cockpit.", 8, farbe=LEISE)
    return pdf
