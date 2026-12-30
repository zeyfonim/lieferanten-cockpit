"""Projektseite in web/: Die Zahlen müssen aus dem Programm stammen, und sie lädt nichts von außen."""

import re
from html import unescape
from pathlib import Path

from PIL import Image

from src import auswertung, bestellmenge, datenbank
from src import format_de as f
from src import kalkulation as kalk
from src import sammelbestellung as sammel

ORDNER = Path(__file__).parent.parent
WEB = ORDNER / "web"
HTML = (WEB / "index.html").read_text(encoding="utf-8")
BASIS = kalk.BASIS_KURS, kalk.BASIS_FRACHTFAKTOR


def ohne_auszeichnung(html):
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", html)))


TEXT = ohne_auszeichnung(HTML.split("</head>")[1])


def test_beispiel_mit_dem_kabel(conn):
    angebote = {"A1": datenbank.angebote_laden(conn, "A1")}
    _, reihe, billigste = kalk.preisfalle(angebote, kalk.BASIS_MENGE, *BASIS)
    assert reihe[-1] == billigste  # das billigste Angebot ist im Lager das teuerste
    zusatz = {reihe[0]: "am günstigsten", reihe[-1]: "am teuersten"}
    for k in reihe:
        zeile = f"{k.angebot.lieferant} {auswertung.angebotspreis(k)} {f.euro(k.einstandspreis)} {zusatz.get(k, '')}"
        assert zeile.strip() in TEXT
    assert f"{f.zahl(kalk.BASIS_MENGE)} USB-C-Kabel" in TEXT
    assert f"1 EUR = {f.kurs(kalk.BASIS_KURS)} USD" in TEXT


def test_zahlen_unter_den_bildern(conn):
    angebote = {i: datenbank.angebote_laden(conn, i) for i in ("A1", "A2", "A3")}
    kabel = [kalk.kalkuliere(a, kalk.BASIS_MENGE, *BASIS) for a in angebote["A1"]]
    nutzwert = kalk.bester_nutzwert(kalk.nutzwertanalyse(kabel, kalk.STANDARD_GEWICHTE))
    aufpreis = nutzwert.kalkulation.gesamtkosten - kalk.rangfolge(kabel)[0].gesamtkosten
    assert f"nennt den Aufpreis: hier {f.euro(aufpreis)}" in TEXT
    assert f"{f.zahl(nutzwert.gesamt, 2)} von 10 Punkten" in HTML

    letzter = kalk.mengenbereiche(angebote["A1"], *BASIS)[-1]
    assert f"Ab {f.zahl(letzter.von)} Stück ist deshalb {letzter.sieger[0].lieferant} am günstigsten" in TEXT

    mengen = dict.fromkeys(angebote, kalk.BASIS_MENGE)
    beste = sammel.beste_verteilung(angebote, mengen, *BASIS)
    einzeln = sum(k.gesamtkosten for k in sammel.einzeln(angebote, mengen, *BASIS).values())
    assert [lf.lieferant for lf in beste.lieferungen] == ["Shenzhen Connect"]
    assert f"alle bei Shenzhen Connect: {f.euro(einzeln - beste.gesamtkosten)} weniger" in TEXT
    assert f"kostet {f.euro(beste.gesamtkosten)}, jeder Artikel einzeln {f.euro(einzeln)}" in HTML

    plan = min((bestellmenge.optimale_bestellmenge(a, 12000, *BASIS) for a in angebote["A1"]),
               key=lambda p: p.jahreskosten)
    assert f"Bei 12.000 Kabeln im Jahr sind {f.zahl(plan.menge)} Stück je Bestellung am günstigsten" in TEXT
    assert f"reicht für {f.zahl(plan.reichweite, 1)} Monate" in TEXT
    assert f"{plan.kalkulation.angebot.lieferant} und {f.zahl(plan.menge)} Stück" in HTML


def test_laedt_nichts_von_aussen_und_enthaelt_nichts_persoenliches():
    assert not re.search(r"<script|<iframe|@import|@font-face|url\(", HTML)
    assert "default-src 'none'" in HTML
    for ziel in re.findall(r'(?:src|srcset)="(.+?)"', HTML):
        assert (WEB / ziel).is_file()
    assert not re.search(r"mailto:|tel:|[\w.]+@[\w-]+\.\w+", HTML)


def test_bilder_haben_text_und_richtige_masse():
    bilder = re.findall(r"<(?:img|source) [^>]+>", HTML)
    assert len(bilder) == 8
    for bild in bilder:
        datei = re.search(r'(?:src|srcset)="(.+?)"', bild)[1]
        masse = tuple(int(n) for n in re.search(r'width="(\d+)" height="(\d+)"', bild).groups())
        assert Image.open(WEB / datei).size == masse, datei
        assert bild.startswith("<source") or len(re.search(r'alt="(.+?)"', bild)[1]) > 40


def test_satz_zur_entstehung_wie_in_der_readme():
    readme = (ORDNER / "README.md").read_text(encoding="utf-8")
    satz = re.search(r"Idee, Thema und Produktentscheidungen.+?entstanden\.", readme)[0]
    assert satz in TEXT
