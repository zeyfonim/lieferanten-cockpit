"""Aussagen werden aus den Daten berechnet. Kontrollwerte: 26 % der Bestellungen, 69 % des Volumens."""

import io
from dataclasses import replace
from datetime import date

import pytest
from pypdf import PdfReader

from src import auswertung, datenbank, entscheidungsvorlage
from src import kalkulation as kalk
from tests.test_kalkulation import angebote_laden

FILTER = datenbank.bestellfilter


def test_kontrollwerte_anteile(conn):
    zeile = datenbank.abfrage(conn, "einkaufsvolumen_lieferant", FILTER()).set_index("lieferant_id").loc["L1"]
    assert round(zeile["anteil_bestellungen"] * 100) == 26
    assert round(zeile["anteil_volumen"] * 100) == 69


def test_filter_stimmen_mit_pandas_ueberein(conn):
    alle = datenbank.abfrage(conn, "tabelle_bestellungen")
    maske = (alle["bestelldatum"].between("2026-03-01", "2026-08-31") & alle["lieferant_id"].isin(["L1", "L2"])
             & (alle["artikel_id"] == "A1"))
    erwartet = alle[maske]
    parameter = FILTER("2026-03-01", "2026-08-31", ["L1", "L2"], ["A1"])
    kennzahlen = datenbank.abfrage(conn, "kennzahlen", parameter).iloc[0]
    assert 0 < len(erwartet) == kennzahlen["bestellungen"]
    assert kennzahlen["volumen_eur"] == pytest.approx((erwartet["menge"] * erwartet["stueckpreis_eur"]).sum())
    volumen = datenbank.abfrage(conn, "einkaufsvolumen_lieferant", parameter)
    assert volumen["anteil_volumen"].sum() == pytest.approx(1)


def test_konzentration_folgt_den_daten(conn):
    volumen = datenbank.abfrage(conn, "einkaufsvolumen_lieferant", FILTER())
    assert auswertung.konzentration(volumen) == (
        "Shenzhen Connect steht für 69 % des Einkaufsvolumens, aber nur für 26 % der Bestellungen.")
    conn.execute("DELETE FROM bestellungen WHERE lieferant_id = 'L1'")
    volumen = datenbank.abfrage(conn, "einkaufsvolumen_lieferant", FILTER())
    assert auswertung.konzentration(volumen).startswith("KabelPol")


def test_einsparpotenzial_von_hand(conn):
    angebote = {"A1": angebote_laden(conn, "A1")}
    alle = datenbank.abfrage(conn, "tabelle_bestellungen").head(1)
    eine = alle.assign(menge=1000, lieferant_id="L1", artikel_id="A1")
    ergebnis = auswertung.einsparpotenzial(eine, angebote, 1.15, 1)
    assert (ergebnis.geprueft, ergebnis.teurer) == (1, 1)
    assert round(ergebnis.betrag, 2) == 251.13  # 2.721,13 - 2.470,00
    beim_besten = eine.assign(lieferant_id="L2")
    assert auswertung.einsparpotenzial(beim_besten, angebote, 1.15, 1) == auswertung.Einsparung(1, 0, 0.0)
    assert auswertung.einsparpotenzial(eine, {}, 1.15, 1).geprueft == 0


# ----------------------------------------------------------------------- PDF

PDF_DATEIEN = []


def pdf(conn, angebote, menge=1000):
    k = [kalk.kalkuliere(a, menge, 1.15, 1) for a in angebote]
    n = kalk.nutzwertanalyse(k, kalk.STANDARD_GEWICHTE)
    alles = FILTER(artikel=["A1"])
    risiken = auswertung.risiken(
        k, n, datenbank.abfrage(conn, "lieferverzug_lieferant", alles),
        datenbank.abfrage(conn, "reklamationsquote_lieferant", alles),
        datenbank.abfrage(conn, "einkaufsvolumen_lieferant", alles), 1.15, 1)
    inhalt = entscheidungsvorlage.erstellen(
        "USB-C-Kabel für Büro, größte Länge", menge, 1.15, 1, k, n, kalk.STANDARD_GEWICHTE, risiken, date(2026, 12, 24))
    PDF_DATEIEN.append(inhalt)
    leser = PdfReader(io.BytesIO(inhalt))
    return leser, " ".join(leser.pages[0].extract_text().split())


def test_pdf_inhalt(conn):
    leser, text = pdf(conn, angebote_laden(conn, "A1"))
    assert len(leser.pages) == 1
    for erwartet in ("KabelPol ist mit 2,47 € je Stück am günstigsten", "176,00 €", "größte Länge", "Stück",
                     "Risiken", "Annahmen", "rund 1,33", "2,72 €", "24.12.2026"):
        assert erwartet in text, erwartet


def test_pdf_bleibt_bei_vielen_lieferanten_eine_seite(conn):
    vorlage = angebote_laden(conn, "A1")[0]
    viele = [replace(vorlage, lieferant_id=f"X{i}", lieferant=f"Sehr lange Bezeichnung GmbH & Co. KG {i} " * 3,
                     preis=2 + i / 100) for i in range(12)]
    leser, text = pdf(conn, viele)
    assert len(leser.pages) == 1
    assert "6 weitere Lieferanten" in text


def test_pdf_ohne_empfehlung(conn):
    with pytest.raises(ValueError):
        pdf(conn, angebote_laden(conn, "A1"), menge=5)


def test_pdf_ist_reproduzierbar(conn):
    """Sonst ändert sich der Download-Link bei jedem Neuladen der Seite."""
    pdf(conn, angebote_laden(conn, "A1"))
    pdf(conn, angebote_laden(conn, "A1"))
    assert PDF_DATEIEN[-1] == PDF_DATEIEN[-2]
