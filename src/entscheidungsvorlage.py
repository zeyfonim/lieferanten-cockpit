"""Entscheidungsvorlage als PDF: genau eine Seite für die Geschäftsführung."""

import unicodedata
from datetime import UTC, date, datetime, time
from pathlib import Path

from fpdf import FPDF

from src import auswertung
from src import format_de as f
from src import kalkulation as kalk
from src.diagramme import BAUSTEIN_FARBEN

SCHRIFTEN = Path(__file__).parent.parent / "assets" / "schriften"
RAND = 18
BREITE = 210 - 2 * RAND
UNTERKANTE = 297 - 14
MAX_LIEFERANTEN = 6
ERSATZZEICHEN = "☐"  # steht für jedes Zeichen, das in beiden Schriften fehlt
AKZENT, TEXT, LEISE, LINIE = (31, 78, 121), (28, 36, 48), (91, 101, 115), (200, 206, 213)


class Seite(FPDF):
    """Eine A4-Seite. groesse verkleinert Schrift und Abstände, falls der Inhalt zu lang ist."""

    def __init__(self, groesse: float):
        super().__init__(format="A4")
        self.groesse = groesse
        self.add_font("Source", "", SCHRIFTEN / "SourceSansPro-Regular.ttf")
        self.add_font("Source", "B", SCHRIFTEN / "SourceSansPro-Bold.ttf")
        self.set_margins(RAND, 16, RAND)
        self.set_auto_page_break(False)  # die Entscheidungsvorlage soll genau eine Seite haben
        self.add_page()

    def normalize_text(self, text: str) -> str:
        """fpdf2 ruft das vor jeder Ausgabe auf. So verschwindet kein Zeichen unbemerkt.

        Die zweite Schrift für Chinesisch, Japanisch und Koreanisch ist groß und wird nur bei Bedarf geladen.
        """
        text = unicodedata.normalize("NFC", text)
        vorhanden = self.fonts["source"].cmap
        if all(z == "\n" or ord(z) in vorhanden for z in text):
            return text
        if "ersatz" not in self.fonts:
            self.add_font("Ersatz", "", SCHRIFTEN / "DroidSansFallback.ttf")
            self.set_fallback_fonts(["Ersatz"], exact_match=False)  # sie hat keinen fetten Schnitt
        zeichen = []
        for z in text:
            if z == "\n" or ord(z) in vorhanden or ord(z) in self.fonts["ersatz"].cmap:
                zeichen.append(z)
            elif z.isspace():
                zeichen.append(" ")
            elif unicodedata.category(z) != "Cf" and not "\ufe00" <= z <= "\ufe0f":  # diese sind immer unsichtbar
                zeichen.append(ERSATZZEICHEN)
        return "".join(zeichen)

    def schrift(self, punkt: float, fett: bool = False, farbe=TEXT) -> None:
        self.set_font("Source", "B" if fett else "", punkt * self.groesse)
        self.set_text_color(*farbe)
        self._schrift_eintragen()

    def _schrift_eintragen(self) -> None:
        """Umgeht einen Fehler in fpdf2 2.9.0.

        Beginnt der erste Text nach einem Schriftwechsel in der zweiten Schrift, trägt fpdf2 die normale Schrift
        nicht dauerhaft ein. Die nächsten Zellen zeigen dann falsche Ziffern. Ein leerer Text trägt sie vorher ein.
        """
        if self.page and not self.current_font_is_set_on_page:
            self.text(0, 0, "")

    def _perform_page_break(self) -> None:
        super()._perform_page_break()
        self._schrift_eintragen()  # auf einer neuen Seite gilt noch keine Schrift

    def absatz(self, text: str, punkt: float = 10, fett: bool = False, farbe=TEXT) -> None:
        self.schrift(punkt, fett, farbe)
        self.multi_cell(BREITE, punkt * 0.48 * self.groesse, f.geschuetzt(text), align="L", new_x="LMARGIN", new_y="NEXT")

    def abstand(self, mm: float) -> None:
        self.ln(mm * self.groesse)

    def ueberschrift(self, text: str) -> None:
        self.abstand(4.5)
        self.absatz(text, 12, fett=True, farbe=AKZENT)
        self.abstand(1)

    def passend(self, text: str, breite: float) -> str:
        """Kürzt einen Text mit … auf die Spaltenbreite."""
        if self.get_string_width(text) <= breite:
            return text
        while text and self.get_string_width(text + "…") > breite:
            text = text[:-1]
        return text.rstrip() + "…"


def _tabelle(pdf: Seite, kalkulationen: list[kalk.Kalkulation], punkte: dict[str, float],
             risiko: dict[str, float]) -> None:
    spalten = [("Lieferant", 31), ("Angebot", 18), ("Einstandspreis", 22), ("Mit Risiko", 26), ("Gesamtkosten", 25),
               ("Nutzwert", 15), ("Lieferzeit", 16), ("Mindestmenge", 21)]
    stellen = f.stellen([k.einstandspreis for k in kalkulationen], risiko.values())
    zeilen = [
        [k.angebot.lieferant, f"{f.zahl(kalk.angebotspreis(k.angebot, k.menge), 2)} {k.angebot.waehrung}",
         f.euro(k.einstandspreis, stellen),
         f.euro(risiko[k.angebot.lieferant_id], stellen) if k.angebot.lieferant_id in risiko else "keine Erfahrung",
         f.euro(k.gesamtkosten), f.zahl(punkte[k.angebot.lieferant_id], 2) if k.lieferbar else "–",
         f"{f.zahl(k.angebot.lieferzeit_tage)} Tage", f.zahl(k.angebot.mindestmenge) + ("" if k.lieferbar else " *")]
        for k in kalkulationen
    ]
    hoehe = 6 * pdf.groesse
    pdf.set_draw_color(*LINIE)
    for nummer, zeile in enumerate([[name for name, _ in spalten], *zeilen]):
        pdf.schrift(9 if nummer else 8, fett=nummer < 2, farbe=LEISE if nummer == 0 else TEXT)  # Kopf und Empfehlung fett
        for i, (text, (_, breite)) in enumerate(zip(zeile, spalten)):
            pdf.cell(breite, hoehe, pdf.passend(text, breite - 2), border="B", align="L" if i == 0 else "R")
        pdf.ln(hoehe)
    staffeln = [
        f"{k.angebot.lieferant} ab {f.zahl(stufe[0])} Stück" for k in kalkulationen
        if (stufe := kalk.gueltige_staffel(k.angebot, k.menge))
    ]
    if staffeln:
        pdf.abstand(1)
        pdf.absatz(f"Staffelpreis erreicht: {', '.join(staffeln)}.", 8, farbe=LEISE)
    if any(not k.lieferbar for k in kalkulationen):
        pdf.abstand(1)
        pdf.absatz("* Die geplante Menge liegt unter der Mindestmenge, nicht lieferbar.", 8, farbe=LEISE)


def _diagramm(pdf: Seite, kalkulationen: list[kalk.Kalkulation]) -> None:
    """Gestapelte Balken aus Rechtecken: Zusammensetzung des Einstandspreises."""
    beschriftung, wertbreite = 46, 18
    massstab = (BREITE - beschriftung - wertbreite) / max(k.einstandspreis for k in kalkulationen)
    farben = {name: tuple(int(hexwert[i:i + 2], 16) for i in (1, 3, 5)) for name, hexwert in BAUSTEIN_FARBEN.items()}

    pdf.schrift(8.5, farbe=LEISE)
    x, y = RAND + 1, pdf.get_y()
    for name, farbe in farben.items():
        pdf.set_fill_color(*farbe)
        pdf.rect(x, y + 0.8, 2.6, 2.6, style="F")
        pdf.text(x + 3.8, y + 3.1, name)
        x += 3.8 + pdf.get_string_width(name) + 6
    pdf.set_y(y + 5.5)

    stellen = f.stellen([k.einstandspreis for k in kalkulationen])
    for k in kalkulationen:
        y, balken = pdf.get_y(), 4.6 * pdf.groesse
        pdf.schrift(9)
        pdf.cell(beschriftung, balken, pdf.passend(k.angebot.lieferant, beschriftung - 3))
        x = RAND + beschriftung
        for name, wert in kalk.kostenanteile_je_stueck(k).items():
            breite = wert * massstab
            if breite > 0.35:  # schmaler wäre nur eine Linie
                pdf.set_fill_color(*farben[name])
                pdf.rect(x, y, breite - 0.3, balken, style="F")
            x += breite
        pdf.set_xy(x + 1, y)
        pdf.schrift(9, fett=True)
        pdf.cell(wertbreite, balken, f.euro(k.einstandspreis, stellen))
        pdf.set_xy(RAND, y + balken + 1.8 * pdf.groesse)


def aufzaehlung(pdf: Seite, saetze: list[str]) -> None:
    for satz in saetze:
        pdf.schrift(9.5)
        hoehe = 4.6 * pdf.groesse
        pdf.cell(4, hoehe, "•")
        pdf.multi_cell(BREITE - 4, hoehe, f.geschuetzt(satz), align="L", new_x="LMARGIN", new_y="NEXT")
        pdf.abstand(0.6)


def erstellen(
    artikel: str, menge: int, kurs: float, frachtfaktor: float,
    kalkulationen: list[kalk.Kalkulation], nutzwerte: list[kalk.Nutzwert], gewichte: dict[str, float],
    risiko: dict[str, float], zinssatz: float, risiken: list[str], datum: date | None = None,
) -> bytes:
    """Mindestens ein Lieferant muss die Menge liefern können."""
    reihe = kalk.rangfolge(kalkulationen)
    if not reihe:
        raise ValueError("Ohne lieferbaren Lieferanten gibt es keine Empfehlung.")
    alle = reihe + sorted((k for k in kalkulationen if not k.lieferbar), key=lambda k: k.einstandspreis)
    punkte = {n.kalkulation.angebot.lieferant_id: n.gesamt for n in nutzwerte}
    entscheidung = kalk.entscheidung(kalkulationen, risiko, nutzwerte)
    # Wer im Text empfohlen wird, steht immer in der Tabelle, auch wenn er nicht zu den günstigsten zählt.
    genannt = {beste[0].angebot.lieferant_id for beste in entscheidung.kriterien.values()}
    gezeigt = sorted(alle, key=lambda k: k.angebot.lieferant_id not in genannt)[:MAX_LIEFERANTEN]
    gezeigt = [k for k in alle if k in gezeigt]
    datum = datum or date.today()
    bereiche = [b for b in kalk.mengenbereiche([k.angebot for k in kalkulationen], kurs, frachtfaktor) if b.sieger]
    prozent = {name: f.prozent(wert, 0) for name, wert in gewichte.items()}
    annahmen = [
        "Am günstigsten nach Bestellmenge: "
        + ", ".join(f"{auswertung.spanne(b.von, b.bis)} Stück {auswertung.namen(b.sieger)}" for b in bereiche[:6])
        + (" und weitere Wechsel." if len(bereiche) > 6 else "."),
        f"Wechselkurs 1 EUR = {f.kurs(kurs)} USD, Frachtfaktor {f.zahl(frachtfaktor, 1)}, "
        f"Zahlung mit Skonto, wo es angeboten wird.",
        "Einstandspreis ohne Umsatzsteuer, mit Fracht, Zoll und Abwicklung. Einfuhrumsatzsteuer nicht enthalten.",
        f"Mit Risiko: Einstandspreis × (1 + Reklamationsquote aus allen Bestellungen beim Lieferanten + "
        f"{f.prozent(zinssatz)} Zinsen × Lieferzeit / 365).",
        f"Nutzwert von 0 bis 10: Preis {prozent['preis']}, Lieferzeit {prozent['lieferzeit']}, "
        f"Qualität {prozent['qualitaet']}, Risiko {prozent['risiko']}.",
    ]

    # Wird der Inhalt zu lang, wird alles schrittweise kleiner, damit es eine Seite bleibt.
    for groesse in (1.0, 0.92, 0.84, 0.76, 0.68, 0.6):
        pdf = Seite(groesse)
        pdf.set_title(f"Entscheidungsvorlage {artikel}")
        # Ohne Uhrzeit ergibt derselbe Inhalt dieselbe Datei, sonst würde der Download-Link ungültig.
        pdf.set_creation_date(datetime.combine(datum, time(), UTC))
        pdf.absatz(f"Entscheidungsvorlage: {artikel}", 19, fett=True)
        pdf.absatz(f"Geplante Bestellung: {f.zahl(menge)} Stück. Stand: "
                   f"{datum.strftime('%d.%m.%Y')}", 10, farbe=LEISE)

        pdf.ueberschrift("Empfehlung")
        pdf.absatz(auswertung.entscheidung_text(entscheidung), 13, fett=True)
        pdf.abstand(1)
        for satz in [auswertung.empfehlung(kalkulationen), *auswertung.entscheidung_gruende(entscheidung, risiko)]:
            pdf.absatz(satz)

        pdf.ueberschrift("Vergleich der Lieferanten")
        _tabelle(pdf, gezeigt, punkte, risiko)
        if len(alle) > len(gezeigt):
            pdf.abstand(1)
            pdf.absatz(f"{len(alle) - len(gezeigt)} weitere Lieferanten sind hier nicht dargestellt.", 8, farbe=LEISE)

        pdf.ueberschrift("Zusammensetzung des Einstandspreises (Euro je Stück)")
        _diagramm(pdf, gezeigt)
        pdf.ueberschrift("Risiken und offene Punkte")
        aufzaehlung(pdf, risiken)
        pdf.ueberschrift("So entsteht die Empfehlung")
        aufzaehlung(pdf, auswertung.REGEL)
        pdf.ueberschrift("Annahmen")
        aufzaehlung(pdf, annahmen)
        if pdf.get_y() <= UNTERKANTE:
            break

    pdf.set_y(297 - 12)
    pdf.schrift(8, farbe=LEISE)
    pdf.cell(BREITE, 4, "Erstellt mit dem Lieferanten-Cockpit.")
    return bytes(pdf.output())
