"""Erzeugt Excel-Dateien: den Bericht mit lebenden Formeln und die Importvorlage."""

import io
import sqlite3
from datetime import date

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from src import auswertung, datenbank
from src import format_de as f
from src import kalkulation as kalk
from src import sammelbestellung as sammel
from src.import_excel import TABELLEN

EURO = '#,##0.00 "€"'
EURO_GENAU = '#,##0.0000 "€"'
PROZENT = "0.0%"
ZAHL = "#,##0"
DEZIMAL = "0.00"

TITEL = Font(bold=True, size=14, color="1F4E79")
KOPF = Font(bold=True, color="FFFFFF")
KOPF_FUELLUNG = PatternFill("solid", fgColor="1F4E79")
EINGABE = PatternFill("solid", fgColor="FFF8DC")

# Feste Zellen auf dem Blatt „Parameter“, auf die sich alle Formeln beziehen
MENGE, KURS, FRACHT, STEUER, ZINS = (f"Parameter!$B${zeile}" for zeile in (5, 6, 7, 8, 9))
ZEILE = {
    "name": 11, "ist_eu": 12, "preis": 13, "waehrung": 14, "mindestmenge": 15, "skonto": 16,
    "importfracht_fix": 17, "importfracht_je_stueck": 18, "zollsatz": 19, "abwicklung": 20,
    "lieferzeit_tage": 21, "reklamation": 22, "lieferzeit": 23, "qualitaet": 24, "risiko": 25,
}
GEWICHT = {"preis": 28, "lieferzeit": 29, "qualitaet": 30, "risiko": 31}
GEWICHT_SUMME = 32
KEINE_ERFAHRUNG = "keine Erfahrung"


def _schreibe(blatt, zeile: int, spalte: int, wert, zahlenformat: str | None = None, eingabe=False):
    """Schreibt einen Wert. Text wird nie als Formel gedeutet, Formeln: siehe _formel()."""
    zelle = blatt.cell(zeile, spalte, wert)
    if isinstance(wert, str):
        zelle.data_type = "s"
    if zahlenformat:
        zelle.number_format = zahlenformat
    if eingabe:
        zelle.fill = EINGABE
    return zelle


def _formel(blatt, zeile: int, spalte: int, formel: str, zahlenformat: str | None = None):
    zelle = blatt.cell(zeile, spalte, formel)
    if zahlenformat:
        zelle.number_format = zahlenformat
    return zelle


def _kopfzeile(blatt, zeile: int, anzahl_spalten: int):
    for spalte in range(1, anzahl_spalten + 1):
        zelle = blatt.cell(zeile, spalte)
        zelle.font, zelle.fill = KOPF, KOPF_FUELLUNG
        zelle.alignment = Alignment(horizontal="left" if spalte == 1 else "right")


def _breiten(blatt, erste: int, anzahl_spalten: int):
    blatt.column_dimensions["A"].width = erste
    for spalte in range(2, anzahl_spalten + 1):
        blatt.column_dimensions[get_column_letter(spalte)].width = 20


def _blatt_parameter(blatt, artikel, menge, kurs, frachtfaktor, angebote, gewichte, zinssatz, quoten):
    _schreibe(blatt, 1, 1, "Parameter").font = TITEL
    _schreibe(blatt, 2, 1, "Gelbe Zellen können geändert werden, alle anderen Blätter rechnen neu. "
                           "Demodaten: Zollsätze und Preise sind erfunden.")
    eingaben = [
        (4, "Artikel", artikel, None), (5, "Menge (Stück)", menge, ZAHL),
        (6, "Wechselkurs (1 EUR = x USD)", kurs, "0.0000"), (7, "Frachtfaktor", frachtfaktor, DEZIMAL),
        (8, "Einfuhrumsatzsteuer", kalk.EINFUHRUMSATZSTEUER, PROZENT),
        (9, "Zinssatz pro Jahr", zinssatz, PROZENT),
    ]
    for zeile, name, wert, zahlenformat in eingaben:
        _schreibe(blatt, zeile, 1, name)
        _schreibe(blatt, zeile, 2, wert, zahlenformat, eingabe=zeile != 4)

    beschriftung = [
        ("name", "Lieferant", lambda a: a.lieferant, None),
        ("ist_eu", "In der EU (ja/nein)", lambda a: "ja" if a.ist_eu else "nein", None),
        ("preis", "Angebotspreis", lambda a: a.preis, DEZIMAL),
        ("waehrung", "Währung", lambda a: a.waehrung, None),
        ("mindestmenge", "Mindestmenge", lambda a: a.mindestmenge, ZAHL),
        ("skonto", "Skonto", lambda a: a.skonto, PROZENT),
        ("importfracht_fix", "Importfracht fix", lambda a: a.importfracht_fix, EURO),
        ("importfracht_je_stueck", "Importfracht je Stück", lambda a: a.importfracht_je_stueck, EURO),
        ("zollsatz", "Zollsatz", lambda a: a.zollsatz, PROZENT),
        ("abwicklung", "Lieferung & Abwicklung fix", lambda a: a.lieferung_abwicklung_fix, EURO),
        ("lieferzeit_tage", "Lieferzeit (Tage)", lambda a: a.lieferzeit_tage, ZAHL),
        ("reklamation", "Reklamationsquote (alle Artikel)",
         lambda a: quoten.get(a.lieferant_id, KEINE_ERFAHRUNG), "0.00%"),
        ("lieferzeit", "Punkte Lieferzeit", lambda a: a.punkte_lieferzeit, DEZIMAL),
        ("qualitaet", "Punkte Qualität", lambda a: a.punkte_qualitaet, DEZIMAL),
        ("risiko", "Punkte Risiko", lambda a: a.punkte_risiko, DEZIMAL),
    ]
    for schluessel, name, wert_von, zahlenformat in beschriftung:
        _schreibe(blatt, ZEILE[schluessel], 1, name)
        for spalte, angebot in enumerate(angebote, start=2):
            zelle = _schreibe(blatt, ZEILE[schluessel], spalte, wert_von(angebot), zahlenformat,
                              eingabe=schluessel != "name")
            zelle.alignment = Alignment(horizontal="right")
    _kopfzeile(blatt, ZEILE["name"], len(angebote) + 1)

    _schreibe(blatt, 27, 1, "Gewichte der Nutzwertanalyse")
    _kopfzeile(blatt, 27, 2)
    namen = {"preis": "Preis", "lieferzeit": "Lieferzeit", "qualitaet": "Qualität", "risiko": "Risiko"}
    for kriterium, zeile in GEWICHT.items():
        _schreibe(blatt, zeile, 1, namen[kriterium])
        _schreibe(blatt, zeile, 2, gewichte[kriterium], PROZENT, eingabe=True)
    _schreibe(blatt, GEWICHT_SUMME, 1, "Summe (muss 100 % sein)")
    _formel(blatt, GEWICHT_SUMME, 2, f"=SUM(B{GEWICHT['preis']}:B{GEWICHT['risiko']})", PROZENT)
    _breiten(blatt, 32, len(angebote) + 1)


def _blatt_staffelpreise(blatt, angebote: list[kalk.Angebot]) -> None:
    """Oben der Preis bei der geplanten Menge, darunter alle Stufen. Spalten wie auf „Parameter“."""
    _schreibe(blatt, 1, 1, "Staffelpreise").font = TITEL
    _schreibe(blatt, 2, 1, "Stufen nach Menge aufsteigend eintragen, höchstens "
                           f"{_stufen(angebote) - 1}. Der Preis gilt für die ganze Bestellung.")
    stufen = _stufen(angebote)
    erste_menge, erster_preis = 7, 7 + stufen + 1
    _schreibe(blatt, 4, 1, "Preis bei der geplanten Menge").font = Font(bold=True)
    _schreibe(blatt, erste_menge - 1, 1, "Gilt ab Menge (Stück)")
    _schreibe(blatt, erster_preis - 1, 1, "Preis in der Währung des Angebots")
    for nummer in range(stufen):
        for start in (erste_menge, erster_preis):
            _schreibe(blatt, start + nummer, 1, "Grundpreis" if nummer == 0 else f"Stufe {nummer}")

    for spalte, angebot in enumerate(angebote, start=2):
        s = get_column_letter(spalte)
        _formel(blatt, 3, spalte, f"=Parameter!{s}${ZEILE['name']}").alignment = Alignment(horizontal="right")
        mengen = f"{s}${erste_menge}:{s}${erste_menge + stufen - 1}"
        preise = f"{s}${erster_preis}:{s}${erster_preis + stufen - 1}"
        _formel(blatt, 4, spalte, f'=INDEX({preise},COUNTIF({mengen},"<="&{MENGE}))', DEZIMAL)
        _schreibe(blatt, erste_menge, spalte, 1, ZAHL)
        _formel(blatt, erster_preis, spalte, f"=Parameter!{s}${ZEILE['preis']}", DEZIMAL)
        for nummer in range(1, stufen):
            ab_menge, preis = angebot.staffeln[nummer - 1] if nummer <= len(angebot.staffeln) else (None, None)
            _schreibe(blatt, erste_menge + nummer, spalte, ab_menge, ZAHL, eingabe=True)
            _schreibe(blatt, erster_preis + nummer, spalte, preis, DEZIMAL, eingabe=True)
    for zeile in (3, erste_menge - 1, erster_preis - 1):
        _kopfzeile(blatt, zeile, len(angebote) + 1)
    _breiten(blatt, 36, len(angebote) + 1)


def _stufen(angebote: list[kalk.Angebot]) -> int:
    """Zeilen je Block: Grundpreis, alle vorhandenen Stufen und Platz für weitere."""
    return max(6, max((len(a.staffeln) for a in angebote), default=0) + 3)


def _blatt_kalkulation(blatt, anzahl: int):
    _schreibe(blatt, 1, 1, "Bezugskalkulation").font = TITEL
    letzte = get_column_letter(anzahl + 1)
    namen = ["Lieferant", "Preis in EUR", "Warenwert", "Skonto-Abzug", "Importfracht", "Zollwert",
             "Zoll", "Lieferung & Abwicklung", "Gesamtkosten", "Einstandspreis je Stück",
             "Info: Einfuhrumsatzsteuer", "Lieferbar (Mindestmenge erreicht)",
             "Einstandspreis, falls lieferbar", "Risikobereinigter Preis", "Risikobereinigter Preis, falls lieferbar"]
    for zeile, name in enumerate(namen, start=3):
        _schreibe(blatt, zeile, 1, name)

    for spalte in range(2, anzahl + 2):
        s = get_column_letter(spalte)
        p = {name: f"Parameter!{s}${zeile}" for name, zeile in ZEILE.items()}
        formeln = [
            (3, f"={p['name']}", None),
            (4, f'=IF({p["waehrung"]}="USD",Staffelpreise!{s}$4/{KURS},Staffelpreise!{s}$4)', EURO_GENAU),
            (5, f"={s}4*{MENGE}", EURO),
            (6, f"={s}5*{p['skonto']}", EURO),
            (7, f'=IF({p["ist_eu"]}="ja",0,({p["importfracht_fix"]}+{p["importfracht_je_stueck"]}'
                f"*{MENGE})*{FRACHT})", EURO),
            (8, f"={s}5-{s}6+{s}7", EURO),
            (9, f'=IF({p["ist_eu"]}="ja",0,{s}8*{p["zollsatz"]})', EURO),
            (10, f"={p['abwicklung']}", EURO),
            (11, f"={s}8+{s}9+{s}10", EURO),
            (12, f"={s}11/{MENGE}", EURO_GENAU),
            (13, f'=IF({p["ist_eu"]}="ja",0,{s}11*{STEUER})', EURO),
            (14, f'=IF({MENGE}>={p["mindestmenge"]},"ja","nein")', None),
            (15, f'=IF({s}14="ja",{s}12,"")', EURO_GENAU),
            (16, f'=IF(ISNUMBER({p["reklamation"]}),'
                 f'{s}12*(1+{p["reklamation"]}+{ZINS}*{p["lieferzeit_tage"]}/{kalk.TAGE_IM_JAHR}),"{KEINE_ERFAHRUNG}")',
             EURO_GENAU),
            (17, f'=IF(AND({s}14="ja",ISNUMBER({s}16)),{s}16,"")', EURO_GENAU),
        ]
        for zeile, formel, zahlenformat in formeln:
            _formel(blatt, zeile, spalte, formel, zahlenformat).alignment = Alignment(horizontal="right")
    _kopfzeile(blatt, 3, anzahl + 1)
    for spalte in range(1, anzahl + 2):
        blatt.cell(12, spalte).font = Font(bold=True)

    for zeile, name, quelle, leer in [(19, "Günstigster Lieferant", 15, "keiner lieferbar"),
                                      (20, "Günstigster mit Risiko", 17, KEINE_ERFAHRUNG)]:
        _schreibe(blatt, zeile, 1, name).font = Font(bold=True)
        bereich = f"$B${quelle}:${letzte}${quelle}"
        _formel(blatt, zeile, 2, f'=IF(COUNT({bereich})=0,"{leer}",'
                                 f"INDEX($B$3:${letzte}$3,MATCH(MIN({bereich}),{bereich},0)))")
    _breiten(blatt, 36, anzahl + 1)


def _blatt_nutzwert(blatt, anzahl: int):
    _schreibe(blatt, 1, 1, "Nutzwertanalyse").font = TITEL
    letzte = get_column_letter(anzahl + 1)
    namen = ["Lieferant", "Punkte Preis", "Punkte Lieferzeit", "Punkte Qualität", "Punkte Risiko", "Nutzwert"]
    for zeile, name in enumerate(namen, start=3):
        _schreibe(blatt, zeile, 1, name)

    gewicht = {name: f"Parameter!$B${zeile}" for name, zeile in GEWICHT.items()}
    summe = f"Parameter!$B${GEWICHT_SUMME}"
    for spalte in range(2, anzahl + 2):
        s = get_column_letter(spalte)

        def wenn_lieferbar(formel: str, s: str = s) -> str:
            return f'=IF(Kalkulation!{s}14="ja",{formel},"–")'

        formeln = [
            (3, f"=Parameter!{s}${ZEILE['name']}", None),
            # Zeile 15 enthält nur die Preise der lieferbaren Lieferanten.
            (4, wenn_lieferbar(f"MIN(Kalkulation!$B$15:${letzte}$15)/Kalkulation!{s}12*{kalk.MAX_PUNKTE}"), DEZIMAL),
            (5, wenn_lieferbar(f"Parameter!{s}${ZEILE['lieferzeit']}"), DEZIMAL),
            (6, wenn_lieferbar(f"Parameter!{s}${ZEILE['qualitaet']}"), DEZIMAL),
            (7, wenn_lieferbar(f"Parameter!{s}${ZEILE['risiko']}"), DEZIMAL),
            (8, f'=IF(ROUND({summe},6)<>1,"Gewichte prüfen",IF(Kalkulation!{s}14="nein","nicht lieferbar",'
                f'{s}4*{gewicht["preis"]}+{s}5*{gewicht["lieferzeit"]}'
                f'+{s}6*{gewicht["qualitaet"]}+{s}7*{gewicht["risiko"]}))', DEZIMAL),
        ]
        for zeile, formel, zahlenformat in formeln:
            _formel(blatt, zeile, spalte, formel, zahlenformat).alignment = Alignment(horizontal="right")
    _kopfzeile(blatt, 3, anzahl + 1)
    for spalte in range(1, anzahl + 2):
        blatt.cell(8, spalte).font = Font(bold=True)

    _schreibe(blatt, 11, 1, "Höchster Nutzwert").font = Font(bold=True)
    bereich = f"$B$8:${letzte}$8"
    _formel(blatt, 11, 2, f'=IF(COUNT({bereich})=0,"kein Ergebnis",'
                          f"INDEX($B$3:${letzte}$3,MATCH(MAX({bereich}),{bereich},0)))")
    _breiten(blatt, 32, anzahl + 1)


def _als_bytes(mappe: Workbook) -> bytes:
    puffer = io.BytesIO()
    mappe.save(puffer)
    return puffer.getvalue()


def bericht(
    artikel: str, menge: int, kurs: float, frachtfaktor: float,
    angebote: list[kalk.Angebot], gewichte: dict[str, float],
    zinssatz: float, quoten: dict[str, float],
) -> bytes:
    """Bericht zum aktuellen Vergleich. quoten: Reklamationsquote je lieferant_id.

    Excel rechnet selbst, wir schreiben nur Formeln."""
    mappe = Workbook()
    parameter = mappe.active
    parameter.title = "Parameter"
    _blatt_parameter(parameter, artikel, menge, kurs, frachtfaktor, angebote, gewichte, zinssatz, quoten)
    _blatt_staffelpreise(mappe.create_sheet("Staffelpreise"), angebote)
    _blatt_kalkulation(mappe.create_sheet("Kalkulation"), len(angebote))
    _blatt_nutzwert(mappe.create_sheet("Nutzwertanalyse"), len(angebote))
    mappe.calculation.fullCalcOnLoad = True
    return _als_bytes(mappe)


def _tabelle_schreiben(blatt, kopfzeile: int, namen: list[str], zeilen: list[list], formate: list[str | None]):
    """Texte, die mit = beginnen, müssen als _Formel gekennzeichnet sein, sonst bleiben sie Text."""
    for spalte, name in enumerate(namen, start=1):
        _schreibe(blatt, kopfzeile, spalte, name)
    _kopfzeile(blatt, kopfzeile, len(namen))
    for nummer, zeile in enumerate(zeilen, start=kopfzeile + 1):
        for spalte, (wert, zahlenformat) in enumerate(zip(zeile, formate, strict=True), start=1):
            schreiben = _formel if isinstance(wert, _Formel) else _schreibe
            zelle = schreiben(blatt, nummer, spalte, str(wert) if isinstance(wert, _Formel) else wert, zahlenformat)
            if spalte > 1:
                zelle.alignment = Alignment(horizontal="right")


class _Formel(str):
    """Kennzeichnet eigene Formeln, damit Namen aus den Daten nie als Formel gelten."""


def sammelbericht(
    artikel: dict[str, str], kurs: float, frachtfaktor: float, beste: sammel.Verteilung,
    einzelne: dict[str, kalk.Kalkulation], alternativen: list[sammel.AllesBeiEinem],
) -> bytes:
    """Sammelbestellung mit Formeln: Die beste Verteilung rechnet mit neuem Kurs und neuer Fracht mit."""
    mappe = Workbook()
    blatt = mappe.active
    blatt.title = "Bestellung"
    _schreibe(blatt, 1, 1, "Sammelbestellung").font = TITEL
    _schreibe(blatt, 2, 1, "Gelbe Zellen können geändert werden. Die Verteilung selbst wählt Excel nicht neu: "
                           "Bei anderen Mengen, Preisen oder Kursen bitte in der App neu rechnen.")
    for zeile, name, wert, zahlenformat in [(4, "Wechselkurs (1 EUR = x USD)", kurs, "0.0000"),
                                            (5, "Frachtfaktor", frachtfaktor, DEZIMAL)]:
        _schreibe(blatt, zeile, 1, name)
        _schreibe(blatt, zeile, 2, wert, zahlenformat, eingabe=True)

    # Oben die Lieferanten, darunter die Artikel. Die Nummer in Spalte B verbindet beide Tabellen.
    positionen = [(nummer, p) for nummer, lf in enumerate(beste.lieferungen, start=1) for p in lf.positionen]
    erste_lf = 8
    letzte_lf = erste_lf + len(beste.lieferungen) - 1
    erste_pos = letzte_lf + 5
    letzte_pos = erste_pos + len(positionen) - 1

    def summe(spalte: str, zeile: int) -> str:
        return (f"SUMIF($B${erste_pos}:$B${letzte_pos},$B{zeile},"
                f"${spalte}${erste_pos}:${spalte}${letzte_pos})")

    zeilen = []
    for z, lf in enumerate(beste.lieferungen, start=erste_lf):
        a = lf.positionen[0].angebot
        zeilen.append([
            lf.lieferant, z - erste_lf + 1, "ja" if a.ist_eu else "nein", a.skonto, a.importfracht_fix,
            a.lieferung_abwicklung_fix, _Formel(f"={summe('J', z)}"), _Formel(f"={summe('K', z)}"),
            _Formel(f"={summe('L', z)}"), _Formel(f"=F{z}+G{z}+H{z}+I{z}"),
        ])
    _tabelle_schreiben(blatt, erste_lf - 1, [
        "Lieferant", "Nr.", "In der EU", "Skonto", "Importfracht fix", "Lieferung & Abwicklung fix",
        "Ware nach Skonto", "Importfracht", "Zoll", "Gesamtkosten",
    ], zeilen, [None, ZAHL, None, PROZENT, EURO, EURO, EURO, EURO, EURO, EURO])
    _schreibe(blatt, letzte_lf + 1, 1, "Summe").font = Font(bold=True)
    _formel(blatt, letzte_lf + 1, 10, f"=SUM(J{erste_lf}:J{letzte_lf})", EURO).font = Font(bold=True)

    def vom_lieferanten(spalte: str, zeile: int) -> str:
        return f"INDEX(${spalte}${erste_lf}:${spalte}${letzte_lf},$B{zeile})"

    zeilen = []
    for z, (nummer, p) in enumerate(positionen, start=erste_pos):
        a, k = p.angebot, p.kalkulation
        zeilen.append([
            artikel[p.artikel_id], nummer, _Formel(f"={vom_lieferanten('A', z)}"), k.menge,
            kalk.angebotspreis(a, k.menge), a.waehrung, a.zollsatz, a.importfracht_je_stueck,
            _Formel(f'=IF(F{z}="USD",E{z}/$B$4,E{z})'),
            _Formel(f"=I{z}*D{z}*(1-{vom_lieferanten('D', z)})"),
            _Formel(f'=IF({vom_lieferanten("C", z)}="ja",0,({vom_lieferanten("E", z)}*J{z}/{summe("J", z)}+H{z}*D{z})*$B$5)'),
            _Formel(f'=IF({vom_lieferanten("C", z)}="ja",0,(J{z}+K{z})*G{z})'),
        ])
    _tabelle_schreiben(blatt, erste_pos - 1, [
        "Artikel", "Nr. Lieferant", "Lieferant", "Menge (Stück)", "Angebotspreis", "Währung", "Zollsatz",
        "Importfracht je Stück", "Preis in EUR", "Ware nach Skonto", "Importfracht", "Zoll",
    ], zeilen, [None, ZAHL, None, ZAHL, DEZIMAL, None, PROZENT, EURO, EURO_GENAU, EURO, EURO, EURO])
    _breiten(blatt, 32, 12)

    blatt = mappe.create_sheet("Vergleich")
    _schreibe(blatt, 1, 1, "Vergleich der Varianten").font = TITEL
    _schreibe(blatt, 2, 1, f"Feste Werte aus der App für 1 EUR = {f.kurs(kurs)} USD und "
                           f"Frachtfaktor {f.zahl(frachtfaktor, 1)}.")
    summe_einzeln = sum(k.gesamtkosten for k in einzelne.values())
    zeilen = [["Beste Verteilung", beste.gesamtkosten, 0, ""],
              ["Jeder Artikel einzeln", summe_einzeln, summe_einzeln - beste.gesamtkosten, ""]]
    for e in alternativen:
        kosten = e.verteilung.gesamtkosten if e.verteilung else None
        zeilen.append([f"Alles bei {e.lieferant}", kosten, kosten and kosten - beste.gesamtkosten,
                       "" if e.verteilung else f"nicht möglich: {auswertung.sammel_unmoeglich(e, artikel)}"])
    _tabelle_schreiben(blatt, 4, ["Variante", "Gesamtkosten", "Mehrkosten", "Hinweis"], zeilen, [None, EURO, EURO, None])
    start = 4 + len(zeilen) + 3
    _tabelle_schreiben(blatt, start, ["Jeder Artikel einzeln", "Menge (Stück)", "Gesamtkosten", "Günstigster Lieferant"],
                       [[artikel[i], k.menge, k.gesamtkosten, k.angebot.lieferant] for i, k in einzelne.items()],
                       [None, ZAHL, EURO, None])
    _breiten(blatt, 40, 4)
    blatt.column_dimensions["D"].width = 60
    mappe.calculation.fullCalcOnLoad = True
    return _als_bytes(mappe)


def vorlage(conn: sqlite3.Connection) -> bytes:
    """Importvorlage: ein Blatt je Tabelle mit den richtigen Spalten und den aktuellen Daten."""
    mappe = Workbook()
    mappe.remove(mappe.active)
    for tabelle, spalten in TABELLEN.items():
        blatt = mappe.create_sheet(tabelle)
        for nummer, name in enumerate(spalten, start=1):
            _schreibe(blatt, 1, nummer, name)
            blatt.column_dimensions[get_column_letter(nummer)].width = max(14, len(name) + 3)
        _kopfzeile(blatt, 1, len(spalten))
        daten = datenbank.abfrage(conn, f"tabelle_{tabelle}").to_dict("records")
        for zeile, datensatz in enumerate(daten, start=2):
            for nummer, (name, spalte) in enumerate(spalten.items(), start=1):
                wert, zahlenformat = datensatz[name], None
                if spalte.art == "ja_nein":
                    wert = "ja" if wert else "nein"
                elif spalte.art == "datum":
                    wert, zahlenformat = date.fromisoformat(wert), "DD.MM.YYYY"
                _schreibe(blatt, zeile, nummer, wert, zahlenformat)
        blatt.freeze_panes = "A2"
    return _als_bytes(mappe)
