"""Prüft die Formeln: LibreOffice rechnet die Datei neu, danach vergleichen wir mit Python."""

import io
import shutil
import subprocess
from pathlib import Path

import openpyxl
import pytest

from src import export_excel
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
