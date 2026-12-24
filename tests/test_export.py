"""Prüft die Formeln: LibreOffice rechnet die Datei neu, danach vergleichen wir mit Python."""

import io
import shutil
import subprocess
from dataclasses import replace
from pathlib import Path

import openpyxl
import pypdf
import pytest

from src import auswertung, datenbank, export_excel, sammelbericht, sammelbestellung
from src import format_de as f
from src import kalkulation as kalk
from tests.test_kalkulation import KONTROLLWERTE, angebote_laden

LIBREOFFICE = shutil.which("soffice") or "/Applications/LibreOffice.app/Contents/MacOS/soffice"


QUOTEN = {"L1": 0.023448, "L3": 0.006729}  # L2 ohne Bestellhistorie


def bericht(conn, artikel, menge, kurs, fracht, gewichte=kalk.STANDARD_GEWICHTE):
    return export_excel.bericht(artikel, menge, kurs, fracht, angebote_laden(conn, artikel), gewichte, 0.06, QUOTEN)


def neu_berechnen(ordner: Path, dateien: dict[str, bytes]) -> dict:
    """Öffnet alle Dateien in einem LibreOffice-Lauf und gibt die berechneten Mappen zurück."""
    (ordner / "neu").mkdir()
    for name, inhalt in dateien.items():
        (ordner / f"{name}.xlsx").write_bytes(inhalt)
    subprocess.run(
        [LIBREOFFICE, f"-env:UserInstallation=file://{ordner}/profil", "--headless",
         "--convert-to", "xlsx", "--outdir", str(ordner / "neu"),
         *(str(ordner / f"{name}.xlsx") for name in dateien)],
        check=True, capture_output=True, timeout=120,
    )
    return {n: openpyxl.load_workbook(ordner / "neu" / f"{n}.xlsx", data_only=True) for n in dateien}


def zeile(blatt, nummer):
    return [zelle.value for zelle in blatt[nummer][1:4]]


@pytest.mark.skipif(not Path(LIBREOFFICE).exists(), reason="LibreOffice ist nicht installiert")
def test_formeln_rechnen_wie_die_app(conn, tmp_path):
    dateien = {f"kontrolle{i}": bericht(conn, *k[:4]) for i, k in enumerate(KONTROLLWERTE)}

    # Wie ein Nutzer: Menge in der fertigen Datei ändern
    mappe = openpyxl.load_workbook(io.BytesIO(dateien["kontrolle0"]))
    mappe["Parameter"]["B5"] = 400
    puffer = io.BytesIO()
    mappe.save(puffer)
    dateien["geaendert"] = puffer.getvalue()
    mappe["Parameter"]["B5"] = 5
    mappe["Parameter"]["B28"] = 0.9
    puffer = io.BytesIO()
    mappe.save(puffer)
    dateien["ungueltig"] = puffer.getvalue()

    mappe["Parameter"]["B5"] = 2500  # über der Preisstufe von L2
    mappe["Parameter"]["B28"] = 0.5
    puffer = io.BytesIO()
    mappe.save(puffer)
    dateien["staffel"] = puffer.getvalue()

    ergebnis = neu_berechnen(tmp_path, dateien)

    szenarien = {f"kontrolle{i}": k[:4] for i, k in enumerate(KONTROLLWERTE)}
    szenarien |= {"geaendert": ("A1", 400, 1.15, 1), "staffel": ("A1", 2500, 1.15, 1)}
    for name, (artikel, menge, kurs, fracht) in szenarien.items():
        erwartet = [kalk.kalkuliere(a, menge, kurs, fracht) for a in angebote_laden(conn, artikel)]
        nutzwerte = kalk.nutzwertanalyse(erwartet, kalk.STANDARD_GEWICHTE)
        blatt = ergebnis[name]["Kalkulation"]
        for nummer, feld in [(4, "preis_eur"), (5, "warenwert"), (6, "skonto_abzug"),
                             (7, "importfracht"), (8, "zollwert"), (9, "zoll"),
                             (11, "gesamtkosten"), (12, "einstandspreis"),
                             (13, "einfuhrumsatzsteuer")]:
            assert zeile(blatt, nummer) == pytest.approx([getattr(k, feld) for k in erwartet]), feld
        risiko = kalk.risikopreise(erwartet, QUOTEN, 0.06)
        assert zeile(blatt, 16) == [pytest.approx(risiko["L1"]), "keine Erfahrung", pytest.approx(risiko["L3"])]
        lieferbar = {k.angebot.lieferant: risiko[k.angebot.lieferant_id] for k in kalk.rangfolge(erwartet)
                     if k.angebot.lieferant_id in risiko}
        assert blatt["B20"].value == min(lieferbar, key=lieferbar.get)
        assert blatt["B19"].value == kalk.rangfolge(erwartet)[0].angebot.lieferant
        blatt = ergebnis[name]["Nutzwertanalyse"]
        punkte = {n.kalkulation.angebot.lieferant_id: pytest.approx(n.gesamt) for n in nutzwerte}
        assert zeile(blatt, 8) == [punkte.get(k.angebot.lieferant_id, "nicht lieferbar") for k in erwartet]
        assert blatt["B11"].value == kalk.bester_nutzwert(nutzwerte).kalkulation.angebot.lieferant

    assert ergebnis["staffel"]["Kalkulation"]["C4"].value == 2.15
    assert ergebnis["geaendert"]["Kalkulation"]["B14"].value == "nein"
    assert ergebnis["ungueltig"]["Kalkulation"]["B19"].value == "keiner lieferbar"
    assert ergebnis["ungueltig"]["Nutzwertanalyse"]["B8"].value == "Gewichte prüfen"


def sammelbestellung_rechnen(conn, mengen, kurs, fracht):
    angebote = {i: angebote_laden(conn, i) for i in mengen}
    return (sammelbestellung.beste_verteilung(angebote, mengen, kurs, fracht),
            sammelbestellung.einzeln(angebote, mengen, kurs, fracht),
            sammelbestellung.alles_bei_einem(angebote, mengen, kurs, fracht))


def zuverlaessigkeit(conn, beste):
    return auswertung.sammel_zuverlaessigkeit(beste, *(datenbank.abfrage(conn, name, datenbank.bestellfilter())
                                              for name in ("lieferverzug_lieferant", "reklamationsquote_lieferant")))


ARTIKEL = {"A1": "=Kabel", "A2": "Hub", "A3": "Ladegerät"}


@pytest.mark.skipif(not Path(LIBREOFFICE).exists(), reason="LibreOffice ist nicht installiert")
def test_sammelbericht_rechnet_wie_die_app(conn, tmp_path):
    faelle = {"einer": ((1000, 1000, 1000), 23809.03), "zwei": ((300, 200, 300), 6311.00)}
    dateien = {}
    for name, (mengen, _) in faelle.items():
        ergebnis = sammelbestellung_rechnen(conn, dict(zip(ARTIKEL, mengen)), 1.15, 1)
        dateien[name] = export_excel.sammelbericht(ARTIKEL, 1.15, 1, *ergebnis)
    mappe = openpyxl.load_workbook(io.BytesIO(dateien["einer"]))
    mappe["Bestellung"]["B4"], mappe["Bestellung"]["B5"] = 1.3, 2
    puffer = io.BytesIO()
    mappe.save(puffer)
    dateien["geaendert"] = puffer.getvalue()

    neu = neu_berechnen(tmp_path, dateien)
    assert neu["einer"]["Bestellung"]["J9"].value == pytest.approx(23809.03, abs=0.005)
    assert neu["zwei"]["Bestellung"]["J10"].value == pytest.approx(6311.00, abs=0.005)
    alles_l1 = {i: angebote_laden(conn, i)[0] for i in ARTIKEL}
    erwartet = sammelbestellung.verteilen(alles_l1, dict.fromkeys(ARTIKEL, 1000), 1.3, 2).gesamtkosten
    assert neu["geaendert"]["Bestellung"]["J9"].value == pytest.approx(erwartet)
    blatt = neu["zwei"]["Vergleich"]
    assert [blatt["B5"].value, blatt["B6"].value] == pytest.approx([6311.00, 6399.80])
    assert "Mindestmenge 500 bei =Kabel" in blatt["D9"].value


def test_sammelbericht_pdf_mit_chinesischen_namen(conn):
    artikel = ARTIKEL | {"A2": "Hub 集线器", "A3": "ทอง"}
    mengen = dict.fromkeys(artikel, 1000)
    angebote = {i: [replace(a, lieferant="深圳连接") if a.lieferant_id == "L1" else a for a in angebote_laden(conn, i)]
                for i in artikel}
    beste = sammelbestellung.beste_verteilung(angebote, mengen, 1.15, 1)
    alternativen = sammelbestellung.alles_bei_einem(angebote, mengen, 1.15, 1)
    inhalt = sammelbericht.erstellen(artikel, mengen, 1.15, 1, beste, beste.gesamtkosten, alternativen,
                                     zuverlaessigkeit(conn, beste))
    text = " ".join(pypdf.PdfReader(io.BytesIO(inhalt)).pages[0].extract_text().split())
    assert all(x in text for x in ("Alles bei 深圳连接", "Hub 集线器 深圳连接 1.000", "☐☐☐"))


def test_sammelbericht_zuverlaessigkeit(conn):
    """Von Hand aus den Bestellungen gerechnet. Ohne Bestellungen steht das ausdrücklich da."""
    mengen = {"A1": 300, "A2": 200, "A3": 300}
    beste = sammelbestellung_rechnen(conn, mengen, 1.15, 1)[0]
    erwartet = []
    for lf in beste.lieferungen:
        verzug, menge, mangel, anzahl = conn.execute(
            "SELECT SUM(verzug_tage), SUM(menge), SUM(reklamation_stueck), COUNT(*) FROM bestellungen WHERE lieferant_id = ?",
            [lf.lieferant_id]).fetchone()
        erwartet.append([lf.lieferant, f"{lf.positionen[0].angebot.lieferzeit_tage} Tage",
                         f"{f.zahl(verzug / anzahl, 1)} Tage", f.prozent(mangel / menge)])
    assert zuverlaessigkeit(conn, beste) == erwartet
    datenbank.tabellen_ersetzen(conn, {"bestellungen": []})
    assert all(z[2:] == ["keine Historie"] * 2 for z in zuverlaessigkeit(conn, beste))


def test_zahlen_neben_chinesischen_namen(conn):
    """fpdf2 druckte nach einer ganz chinesischen Zelle falsche Ziffern, auch am Anfang einer neuen Seite."""
    artikel = {f"X{n}": "集线器" for n in range(80)}
    mengen = {i: 1000 + n for n, i in enumerate(artikel)}
    angebot = replace(angebote_laden(conn, "A1")[1], lieferant="深圳连接")
    beste = sammelbestellung.verteilen(dict.fromkeys(artikel, angebot), mengen, 1.15, 1)
    inhalt = sammelbericht.erstellen(artikel, mengen, 1.15, 1, beste, beste.gesamtkosten, [],
                                     [["深圳连接", "7 Tage", "1,5 Tage", "2,3 %"]])
    leser = pypdf.PdfReader(io.BytesIO(inhalt))
    text = " ".join(" ".join(s.extract_text() for s in leser.pages).split())
    assert len(leser.pages) > 2
    assert "深圳连接 7 Tage 1,5 Tage 2,3 %" in text
    for p in beste.lieferungen[0].positionen:
        assert f"集线器 深圳连接 {f.zahl(p.kalkulation.menge)} 2,35 EUR {f.euro(p.ware)}" in text
    assert f"深圳连接 {f.euro(beste.lieferungen[0].ware)}" in text


def test_sammelbericht_pdf(conn):
    mengen = {"A1": 300, "A2": 200, "A3": 300}
    beste, einzelne, alternativen = sammelbestellung_rechnen(conn, mengen, 1.15, 1)
    summe = sum(k.gesamtkosten for k in einzelne.values())
    inhalt = sammelbericht.erstellen(ARTIKEL, mengen, 1.15, 1, beste, summe, alternativen, zuverlaessigkeit(conn, beste))
    seiten = pypdf.PdfReader(io.BytesIO(inhalt)).pages
    text = " ".join(seiten[0].extract_text().split())
    assert len(seiten) == 1
    assert all(x in text for x in ("6.311,00", "6.399,80", "88,80", "nicht möglich", "Mindestmenge 500",
                                   "Sie ändern die Verteilung nicht"))
    assert all(" ".join(z) in text for z in zuverlaessigkeit(conn, beste))
    # Viele Artikel: mehrere Seiten, nichts fehlt
    namen = {f"X{n}": f"Artikel {n}" for n in range(80)}
    angebot = angebote_laden(conn, "A1")[1]
    mengen = dict.fromkeys(namen, 1000)
    beste = sammelbestellung.verteilen(dict.fromkeys(namen, angebot), mengen, 1.15, 1)
    inhalt = sammelbericht.erstellen(namen, mengen, 1.15, 1, beste, beste.gesamtkosten, [], zuverlaessigkeit(conn, beste))
    text = " ".join(s.extract_text() for s in pypdf.PdfReader(io.BytesIO(inhalt)).pages)
    assert all(name in text for name in namen.values())


def test_kalkulation_besteht_aus_formeln(conn):
    mappe = openpyxl.load_workbook(io.BytesIO(bericht(conn, "A1", 1000, 1.15, 1)))
    assert mappe.sheetnames == ["Parameter", "Staffelpreise", "Kalkulation", "Nutzwertanalyse"]
    for nummer in range(3, 18):
        assert str(mappe["Kalkulation"].cell(nummer, 2).value).startswith("=")
    for nummer in range(3, 9):
        assert str(mappe["Nutzwertanalyse"].cell(nummer, 2).value).startswith("=")


def test_text_wird_nicht_zur_formel(conn):
    inhalt = export_excel.bericht("=1+1", 1000, 1.15, 1, angebote_laden(conn, "A1"), kalk.STANDARD_GEWICHTE, 0.06, {})
    assert openpyxl.load_workbook(io.BytesIO(inhalt))["Parameter"]["B4"].data_type == "s"
