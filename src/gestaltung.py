"""Aussehen der App: Farben, Abstände und eigene Bausteine wie Tabelle und Kennzahlen."""

from dataclasses import dataclass
from html import escape as _escape

import streamlit as st

from src import format_de as f

AKZENT = "#1f4e79"
TEXT = "#1c2430"
TEXT_LEISE = "#5b6573"
LINIE = "#dfe3e8"
FLAECHE = "#f5f6f8"

CSS = f"""
<style>
/* Bedienelemente von Streamlit, die ein Einkäufer nicht braucht */
[data-testid="stMainMenu"], [data-testid="stAppDeployButton"], [data-testid="stDecoration"],
[data-testid="stStatusWidget"], [data-testid="InputInstructions"], footer {{ display: none !important; }}
[data-testid="stHeader"] {{ background: transparent; }}
[data-testid="stMainBlockContainer"] {{ max-width: 1180px; padding: 2.5rem 2.5rem 4rem; }}

/* Name der App über der Navigation */
[data-testid="stSidebarHeader"]::before {{
  content: "Lieferanten-Cockpit"; font-weight: 700; font-size: 1.1rem; color: {AKZENT};
}}
[data-testid="stSidebarNav"] a span {{ font-size: .95rem; }}

/* Upload-Feld auf Deutsch */
[data-testid="stFileUploaderDropzoneInstructions"] {{ display: none; }}
[data-testid="stFileUploaderDropzone"] button p {{ font-size: 0; }}
[data-testid="stFileUploaderDropzone"] button p::after {{ content: "Datei auswählen"; font-size: .95rem; }}

.lc-unterzeile {{ color: {TEXT_LEISE}; margin: -.4rem 0 .4rem; }}
[data-testid="stMain"] h3 {{ margin-top: .8rem; }}
.lc-antwort {{ text-wrap: balance; font-size: 1.35rem; line-height: 1.4; font-weight: 600; color: {AKZENT}; margin: 0; max-width: 60rem; }}
.lc-zusatz {{ margin: .5rem 0 0; max-width: 60rem; line-height: 1.5; }}

.lc-karten {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(145px, 1fr)); gap: 1rem; }}
.lc-karte {{ border: 1px solid {LINIE}; border-radius: 6px; padding: .9rem 1rem; }}
.lc-karte .name {{ color: {TEXT_LEISE}; font-size: .87rem; }}
.lc-karte .wert {{ font-size: 1.5rem; font-weight: 600; line-height: 1.35; font-variant-numeric: tabular-nums; }}
.lc-karte .notiz {{ color: {TEXT_LEISE}; font-size: .87rem; }}

.lc-rahmen {{ overflow-x: auto; }}
.lc-tabelle {{ width: 100%; border-collapse: collapse; font-size: .93rem; line-height: 1.35; }}
.lc-tabelle th {{
  text-align: left; vertical-align: bottom; font-weight: 600; color: {TEXT_LEISE};
  border-bottom: 1px solid #aeb6c0; padding: .4rem .6rem;
}}
.lc-tabelle td {{ border-bottom: 1px solid {LINIE}; padding: .5rem .6rem; vertical-align: top; overflow-wrap: break-word; }}
@media (max-width: 1100px) {{
  [data-testid="stMainBlockContainer"] {{ padding: 2.5rem 1.8rem 4rem; }}
  .lc-tabelle th, .lc-tabelle td {{ padding-left: .4rem; padding-right: .4rem; }}
}}
.lc-tabelle .zahl {{ text-align: right; font-variant-numeric: tabular-nums; }}
.lc-tabelle td.zahl {{ white-space: nowrap; }}
.lc-tabelle th:first-child, .lc-tabelle td:first-child {{ padding-left: 0; }}
.lc-tabelle th:last-child, .lc-tabelle td:last-child {{ padding-right: 0; }}
.lc-tabelle .zahl + :not(.zahl) {{ padding-left: 1.6rem; }}
.lc-tabelle tr.wichtig td {{ font-weight: 600; }}
.lc-tabelle abbr {{ text-decoration: underline dotted; text-underline-offset: 3px; cursor: help; }}
.lc-marke {{ display: flex; gap: .5rem; min-width: 7.5rem; }}
.lc-punkt {{ flex: none; width: 10px; height: 10px; border-radius: 2px; margin-top: .3rem; }}
.lc-leer {{ border: 1px solid {LINIE}; background: {FLAECHE}; border-radius: 6px; padding: 1.2rem 1.3rem; }}
.lc-leer p {{ margin: .3rem 0 0; }}
.lc-liste {{ margin: 0; padding-left: 1.1rem; line-height: 1.55; max-width: 60rem; }}
.lc-liste li {{ margin-bottom: .35rem; }}
</style>
"""

GLOSSAR = {
    "Einstandspreis": "Was ein Stück wirklich kostet, bis es im Lager liegt: Ware minus Skonto, "
                      "plus Fracht, Zoll und Abwicklung.",
    "Risikobereinigter Preis": "Einstandspreis plus Zuschlag für erwartete Reklamationen und für das Geld, das "
                               "während der Lieferzeit gebunden ist.",
    "Skonto": "Preisnachlass für schnelles Bezahlen, zum Beispiel 2 % bei Zahlung innerhalb von 10 Tagen.",
    "Zollwert": "Der Betrag, auf den der Zoll berechnet wird: Warenwert nach Skonto plus Importfracht.",
    "Mindestmenge": "Kleinste Stückzahl, die der Lieferant je Bestellung annimmt.",
    "Staffelpreis": "Anderer Preis ab einer bestimmten Bestellmenge. Er gilt für die ganze Bestellung.",
    "Nutzwert": "Gesamtnote von 0 bis 10 aus Preis, Lieferzeit, Qualität und Risiko, gewichtet nach Wichtigkeit.",
    "Break-even": "Die Menge, ab der ein Lieferant mit hohen Fixkosten nicht mehr teurer ist als ein anderer.",
    "Kipppunkt": "Der Wechselkurs oder Frachtfaktor, bei dem ein anderer Lieferant der günstigste wird.",
    "Frachtfaktor": "Rechnet mit teurerer oder billigerer Importfracht: 1,0 = heute, 2,0 = doppelt so teuer.",
    "Einfuhrumsatzsteuer": "19 % Steuer beim Import. Firmen bekommen sie als Vorsteuer zurück, "
                           "müssen sie aber zuerst bezahlen.",
    "Lieferverzug": "Tage zwischen zugesagtem und tatsächlichem Liefertermin.",
    "Reklamationsquote": "Reklamierte Stücke geteilt durch gelieferte Stücke.",
}


# Lange Wörter im Tabellenkopf: &shy; erlaubt eine Trennung, wenn der Platz nicht reicht.
TRENNEN = {wort.replace("|", ""): wort.replace("|", "&shy;") for wort in (
    "Einstands|preis", "Risiko|bereinigter", "Gesamt|kosten", "Mindest|menge", "Reklamations|quote")}


def escape(text: str) -> str:
    """Macht Text für HTML sicher und hält Zahl und Einheit zusammen."""
    return _escape(f.geschuetzt(text))


@dataclass(frozen=True)
class Spalte:
    """Tabellenspalte. begriff: Eintrag im Glossar, der als Hinweis erscheint."""
    titel: str
    ist_zahl: bool = False
    begriff: str | None = None


@dataclass(frozen=True)
class Zelle:
    """Tabellenzelle mit einem Hinweis, der beim Zeigen erscheint."""
    text: str
    hinweis: str

    def __str__(self) -> str:
        return self.text


def einrichten() -> None:
    st.html(CSS)


def kopf(titel: str, unterzeile: str | None = None) -> None:
    st.title(titel, anchor=False)
    if unterzeile:
        st.html(f'<p class="lc-unterzeile">{escape(unterzeile)}</p>')


def abschnitt(titel: str) -> None:
    st.subheader(titel, anchor=False)


def antwort(satz: str, *zusaetze: str | None) -> None:
    """Die Antwort der Seite in einem Satz, darunter höchstens kurze Ergänzungen."""
    absaetze = "".join(f'<p class="lc-zusatz">{escape(z)}</p>' for z in zusaetze if z)
    st.html(f'<p class="lc-antwort">{escape(satz)}</p>{absaetze}')


def kennzahlen(karten: list[tuple[str, str, str]]) -> None:
    """karten: (Bezeichnung, Wert, Notiz)"""
    inhalt = "".join(
        f'<div class="lc-karte"><div class="name">{escape(name)}</div>'
        f'<div class="wert">{escape(wert)}</div><div class="notiz">{escape(notiz)}</div></div>'
        for name, wert, notiz in karten
    )
    st.html(f'<div class="lc-karten">{inhalt}</div>')


def tabelle(
    spalten: list[Spalte], zeilen: list[list[str]],
    farben: list[str] | None = None, farbspalte: int = 0, wichtig: int | None = None,
) -> None:
    """Tabelle über die volle Breite. farben: Farbmarke je Zeile in farbspalte, wichtig: fette Zeile."""
    kopfzellen = []
    for s in spalten:
        text = escape(s.titel)
        for wort, getrennt in TRENNEN.items():
            text = text.replace(wort, getrennt)
        if s.begriff:
            text = f'<abbr title="{escape(GLOSSAR[s.begriff])}">{text}</abbr>'
        kopfzellen.append(f'<th class="{"zahl" if s.ist_zahl else ""}">{text}</th>')

    koerper = []
    for nummer, zeile in enumerate(zeilen):
        zellen = []
        for i, (s, wert) in enumerate(zip(spalten, zeile, strict=True)):
            inhalt = escape(str(wert))
            if isinstance(wert, Zelle):
                inhalt = f'<abbr title="{escape(wert.hinweis)}">{inhalt}</abbr>'
            if farben and i == farbspalte:
                punkt = f'<span class="lc-punkt" style="background:{farben[nummer]}"></span>'
                inhalt = f'<div class="lc-marke">{punkt}<span>{inhalt}</span></div>'
            zellen.append(f'<td class="{"zahl" if s.ist_zahl else ""}">{inhalt}</td>')
        koerper.append(f'<tr class="{"wichtig" if nummer == wichtig else ""}">{"".join(zellen)}</tr>')
    st.html(
        f'<div class="lc-rahmen"><table class="lc-tabelle"><thead><tr>{"".join(kopfzellen)}</tr></thead>'
        f'<tbody>{"".join(koerper)}</tbody></table></div>'
    )


def liste(saetze: list[str]) -> None:
    st.html('<ul class="lc-liste">' + "".join(f"<li>{escape(s)}</li>" for s in saetze) + "</ul>")


def leer(titel: str, hinweis: str) -> None:
    """Leerer Zustand: was fehlt und was man jetzt tun kann."""
    st.html(f'<div class="lc-leer"><strong>{escape(titel)}</strong><p>{escape(hinweis)}</p></div>')


def begriffe(*namen: str) -> None:
    """Aufklappbare Erklärung der Fachbegriffe, die auf der Seite vorkommen."""
    with st.expander("Begriffe erklärt"):
        tabelle([Spalte("Begriff"), Spalte("Bedeutung")], [[name, GLOSSAR[name]] for name in namen])
