"""Aussagen werden aus den Daten berechnet. Kontrollwerte: 26 % der Bestellungen, 69 % des Volumens."""

import io
from dataclasses import replace
from datetime import date

import pytest
from pypdf import PdfReader

from src import auswertung, datenbank, entscheidungsvorlage
from src import kalkulation as kalk
from tests.test_kalkulation import angebote_laden, kalkulieren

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


# -------------------------------------------------------- Risiko und Empfehlung

def quoten(conn):
    return datenbank.abfrage(conn, "reklamationsquote_lieferant", FILTER()).set_index(
        "lieferant_id")["reklamationsquote"].to_dict()


@pytest.mark.parametrize("artikel,menge,erwartet", [
    ("A1", 1000, (2.8050, 2.4988, 2.6648)), ("A3", 2500, (9.0537, 9.0522, 8.8826))])
def test_kontrollwerte_risikobereinigter_preis(conn, artikel, menge, erwartet):
    """Vom Auftraggeber vorgegeben: nicht ändern."""
    risiko = kalk.risikopreise(kalkulieren(conn, artikel, menge), quoten(conn), 0.06)
    assert tuple(round(risiko[i], 4) for i in ("L1", "L2", "L3")) == erwartet


def test_kontrollwerte_qualitaetspunkte(conn):
    assert [round(kalk.qualitaetspunkte(quoten(conn)[i]), 2) for i in ("L1", "L2", "L3")] == [5.31, 7.90, 8.65]
    assert kalk.qualitaetspunkte(0.2) == 0


def entscheiden(conn, artikel="A1", menge=1000, bekannte=("L1", "L2", "L3"), mit_nutzwert=True):
    k = kalkulieren(conn, artikel, menge)
    risiko = kalk.risikopreise(k, {i: q for i, q in quoten(conn).items() if i in bekannte}, 0.06)
    e = kalk.entscheidung(k, risiko, kalk.nutzwertanalyse(k, kalk.STANDARD_GEWICHTE) if mit_nutzwert else [])
    if e is None:
        return None, None, None
    return e, auswertung.entscheidung_text(e), " ".join(auswertung.entscheidung_gruende(e, risiko))


def test_risiko_dreht_die_reihenfolge(conn):
    e, text, gruende = entscheiden(conn, "A3", 2500)
    assert text == "Abwägung nötig: für Shenzhen Connect spricht der Preis, für Nordkabel GmbH sprechen Risiko und Nutzwert."
    l1, _, l3 = kalkulieren(conn, "A3", 2500)
    assert e.mehrkosten(l3) == pytest.approx(l3.gesamtkosten - l1.gesamtkosten)
    assert gruende.startswith("Nordkabel GmbH statt Shenzhen Connect kostet bei dieser Bestellung 92,75 € mehr.")


def test_klare_empfehlung(conn):
    e, text, gruende = entscheiden(conn, "A1", 100)
    assert [k.angebot.lieferant_id for k in e.favoriten] == ["L3"]
    assert text == "Klare Empfehlung: Nordkabel GmbH."
    assert gruende == "Preis, Risiko und Nutzwert führen zum selben Lieferanten."


def test_empfehlung_ohne_historie(conn):
    _, text, gruende = entscheiden(conn, bekannte=())
    assert text == "Abwägung nötig: für KabelPol spricht der Preis, für Nordkabel GmbH spricht der Nutzwert."
    assert "176,00 € mehr" in gruende and "Das Risiko ist nicht bewertet" in gruende
    e, text, gruende = entscheiden(conn, bekannte=("L1", "L3"))
    assert e.kriterien["risiko"][0].angebot.lieferant_id == "L3"
    assert "Mit KabelPol gibt es noch keine Erfahrung" in gruende
    assert entscheiden(conn, bekannte=(), mit_nutzwert=False)[1] == "Nur nach Preis bewertet: KabelPol."


def test_keine_entscheidung_ohne_lieferbare(conn):
    assert entscheiden(conn, menge=5)[0] is None


# ----------------------------------------------------------------------- PDF

PDF_DATEIEN = []


def pdf(conn, angebote, menge=1000, mit_historie=True):
    k = [kalk.kalkuliere(a, menge, 1.15, 1) for a in angebote]
    n = kalk.nutzwertanalyse(k, kalk.STANDARD_GEWICHTE)
    alles = FILTER(artikel=["A1"])
    risiko = kalk.risikopreise(k, quoten(conn) if mit_historie else {}, 0.06)
    risiken = auswertung.risiken(
        k, datenbank.abfrage(conn, "lieferverzug_lieferant", alles),
        datenbank.abfrage(conn, "reklamationsquote_lieferant", alles),
        datenbank.abfrage(conn, "einkaufsvolumen_lieferant", alles), 1.15, 1)
    inhalt = entscheidungsvorlage.erstellen(
        "USB-C-Kabel für Büro, größte Länge", menge, 1.15, 1, k, n, kalk.STANDARD_GEWICHTE,
        risiko, 0.06, risiken, date(2026, 12, 24))
    PDF_DATEIEN.append(inhalt)
    leser = PdfReader(io.BytesIO(inhalt))
    return leser, " ".join(leser.pages[0].extract_text().split())


def test_pdf_inhalt(conn):
    leser, text = pdf(conn, angebote_laden(conn, "A1"))
    assert len(leser.pages) == 1
    for erwartet in ("KabelPol ist mit 2,47 € je Stück am günstigsten", "176,00 €", "größte Länge", "Stück",
                     "Abwägung nötig: für KabelPol sprechen Preis und Risiko, für Nordkabel GmbH spricht der Nutzwert.",
                     auswertung.REGEL[1], "Einstandspreis Mit Risiko Gesamtkosten Nutzwert Lieferzeit Mindestmenge",
                     "Risiken", "Annahmen", "rund 1,33", "2,72 €", "24.12.2026"):
        assert erwartet in text, erwartet


def test_pdf_bleibt_bei_vielen_lieferanten_eine_seite(conn):
    vorlage = angebote_laden(conn, "A1")[0]
    viele = [replace(vorlage, lieferant_id=f"X{i}", lieferant=f"Sehr lange Bezeichnung GmbH & Co. KG {i} " * 3,
                     preis=2 + i / 100) for i in range(12)]
    leser, text = pdf(conn, viele)
    assert len(leser.pages) == 1
    assert "6 weitere Lieferanten" in text


def test_pdf_mit_chinesischem_namen(conn):
    """Unbekannte Zeichen fielen früher ohne Hinweis weg."""
    l1, *andere = angebote_laden(conn, "A1")
    for name, erwartet in [("深圳连接", "深圳连接"), ("ทอง 深圳", "☐☐☐ 深圳"), ("u\u0308ber\u200b", "über")]:
        angebote = [replace(l1, lieferant=name), *andere]
        leser, text = pdf(conn, angebote)
        assert len(leser.pages) == 1
        assert f"{erwartet} 2,10 USD" in text  # in der Tabelle
        assert text.count(erwartet) >= 3  # auch im Diagramm und bei den Risiken
    assert len(PDF_DATEIEN[-3]) < 60_000  # nur die benutzten Zeichen kommen in die Datei


def test_pdf_ohne_bestellhistorie(conn):
    assert pdf(conn, angebote_laden(conn, "A1"), mit_historie=False)[1].count("keine Erfahrung") == 3


def test_pdf_ohne_empfehlung(conn):
    with pytest.raises(ValueError):
        pdf(conn, angebote_laden(conn, "A1"), menge=5)


def test_pdf_ist_reproduzierbar(conn):
    """Sonst ändert sich der Download-Link bei jedem Neuladen der Seite."""
    pdf(conn, angebote_laden(conn, "A1"))
    pdf(conn, angebote_laden(conn, "A1"))
    assert PDF_DATEIEN[-1] == PDF_DATEIEN[-2]


def test_einsparung_als_ueberschrift(conn):
    alle = datenbank.abfrage(conn, "tabelle_bestellungen")
    angebote = {i: datenbank.angebote_laden(conn, i) for i in ("A1", "A2", "A3")}
    e = auswertung.einsparpotenzial(alle, angebote, 1.15, 1)
    assert auswertung.einsparung_titel(e) == "Mögliche Einsparung nach heutigen Angeboten: 10.474 €."
    keine = auswertung.einsparpotenzial(alle.head(0), angebote, 1.15, 1)
    assert keine.geprueft == 0 and auswertung.einsparung_titel(keine) is None
    assert auswertung.einsparung_titel(auswertung.Einsparung(5, 1, 0.3)) is None
