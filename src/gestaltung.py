"""Aussehen der App: Farben, Abstände und eigene Bausteine wie Tabelle und Kennzahlen."""

from dataclasses import dataclass
from html import escape as _escape
from pathlib import Path

import streamlit as st

from src import format_de as f

TABELLEN_JS = Path(__file__).parent.parent / "assets" / "tabellen.js"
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
/* Die obere Leiste bleibt beim Scrollen stehen und darf den Inhalt nicht durchscheinen lassen. */
[data-testid="stHeader"] {{ background: white; }}
/* Unten Platz lassen: Auf Streamlit Cloud liegen dort rechts feste Symbole. */
[data-testid="stMainBlockContainer"] {{ max-width: 1180px; padding: 4.2rem 2.5rem 7rem; }}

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
.lc-antwort {{ text-wrap: balance; font-size: 1.35rem; line-height: 1.4; font-weight: 600; color: {AKZENT};
              margin: 0; max-width: 60rem; }}
.lc-zusatz {{ margin: .5rem 0 0; max-width: 60rem; line-height: 1.5; }}

.lc-karten {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(145px, 1fr)); gap: 1rem; }}
.lc-karte {{ border: 1px solid {LINIE}; border-radius: 6px; padding: .9rem 1rem; }}
.lc-karte .name {{ color: {TEXT_LEISE}; font-size: .87rem; }}
.lc-karte .wert {{ font-size: 1.5rem; font-weight: 600; line-height: 1.35; font-variant-numeric: tabular-nums; }}
.lc-karte .notiz {{ color: {TEXT_LEISE}; font-size: .87rem; }}

.lc-rahmen {{ overflow-x: auto; }}
/* Die Klasse lc-breit setzt assets/tabellen.js, wenn die Tabelle nicht in den Rahmen passt. */
.lc-rahmen.lc-breit {{ border-right: 1px solid {LINIE}; box-shadow: inset -14px 0 12px -12px rgba(28, 36, 48, .35); }}
.lc-rahmen.lc-breit::before {{
  content: "Seitlich verschieben für weitere Spalten →"; position: sticky; left: 0; display: block;
  width: max-content; color: {TEXT_LEISE}; font-size: .87rem; padding-bottom: .2rem;
}}
.lc-mehr {{ display: none; }}
.lc-tabelle {{ width: 100%; border-collapse: collapse; font-size: .93rem; line-height: 1.35; }}
.lc-tabelle th {{
  text-align: left; vertical-align: bottom; font-weight: 600; color: {TEXT_LEISE};
  border-bottom: 1px solid #aeb6c0; padding: .4rem .6rem;
}}
.lc-tabelle td {{ border-bottom: 1px solid {LINIE}; padding: .5rem .6rem; vertical-align: top; overflow-wrap: break-word; }}
@media (max-width: 1100px) {{
  [data-testid="stMainBlockContainer"] {{ padding: 4.2rem 1.8rem 7rem; }}
  .lc-tabelle th, .lc-tabelle td {{ padding-left: .4rem; padding-right: .4rem; }}
}}
.lc-tabelle .zahl {{ text-align: right; font-variant-numeric: tabular-nums; }}
.lc-tabelle td.zahl {{ white-space: nowrap; }}
.lc-tabelle th:first-child, .lc-tabelle td:first-child {{ padding-left: 0; }}
.lc-tabelle th:last-child, .lc-tabelle td:last-child {{ padding-right: 0; }}
.lc-tabelle .zahl + :not(.zahl) {{ padding-left: 1.6rem; }}
.lc-tabelle tr.wichtig td {{ font-weight: 600; }}
.lc-tabelle th.sortierbar {{ cursor: pointer; }}
.lc-tabelle th.sortierbar:hover {{ color: {AKZENT}; }}
.lc-tabelle th[aria-sort="ascending"]::after {{ content: " ↑"; color: {AKZENT}; }}
.lc-tabelle th[aria-sort="descending"]::after {{ content: " ↓"; color: {AKZENT}; }}
.lc-tabelle abbr {{ text-decoration: underline dotted; text-underline-offset: 3px; cursor: help; }}
/* Schmale Fenster: erst die wichtigsten Spalten, auf Wunsch alle Angaben als Karten */
@media (max-width: 640px) {{
  [data-testid="stMainBlockContainer"] {{ padding-left: 1.2rem; padding-right: 1.2rem; }}
  .lc-tafel:not(:has(.lc-mehr input:checked)) .neben {{ display: none; }}
  .lc-mehr {{
    display: inline-flex; align-items: center; position: relative; min-height: 2.75rem; cursor: pointer;
    color: {AKZENT}; font-size: .93rem; font-weight: 600;
  }}
  .lc-mehr input {{ position: absolute; opacity: 0; }}
  .lc-mehr:has(input:focus-visible) {{ outline: 2px solid {AKZENT}; outline-offset: 2px; }}
  .lc-mehr input:checked ~ .auf, .lc-mehr input:not(:checked) ~ .zu {{ display: none; }}
  .lc-tafel:has(.lc-mehr input:checked) {{
    .lc-tabelle, tbody, tr, td {{ display: block; }}
    thead {{ display: none; }}
    tr {{ border: 1px solid {LINIE}; border-radius: 6px; padding: .5rem .8rem; margin-bottom: .6rem; }}
    td, td.zahl {{
      display: flex; justify-content: space-between; gap: 1rem; border: 0; padding: .25rem 0;
      text-align: right; white-space: normal;
    }}
    td::before {{ content: attr(data-titel); color: {TEXT_LEISE}; font-weight: 400; text-align: left; }}
    td:first-child {{ font-weight: 600; text-align: left; }}
    td:first-child::before {{ content: none; }}
    .lc-marke {{ min-width: 0; }}
  }}
}}
.lc-marke {{ display: flex; gap: .5rem; min-width: 7.5rem; }}
.lc-punkt {{ flex: none; width: 10px; height: 10px; border-radius: 2px; margin-top: .3rem; }}
.lc-leer {{ border: 1px solid {LINIE}; background: {FLAECHE}; border-radius: 6px; padding: 1.2rem 1.3rem; }}
.lc-hinweis {{ border-left: 3px solid {AKZENT}; background: {FLAECHE}; padding: .5rem .8rem; font-size: .9rem; }}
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
    "Sammelbestellung": "Mehrere Artikel in einer Bestellung. Fixe Importfracht und Abwicklung fallen je Lieferant "
                        "nur einmal an.",
    "Lagerkostensatz": "Was es pro Jahr kostet, Ware zu lagern, in Prozent ihres Werts: Zinsen, Platz, Versicherung.",
    "Interne Bestellkosten": "Eigener Aufwand je Bestellung, zum Beispiel Arbeitszeit für Bestellung, Prüfung und Rechnung.",
    "Optimale Bestellmenge": "Die Menge je Bestellung, bei der Einkauf, Bestellaufwand und Lager zusammen im Jahr am "
                             "wenigsten kosten.",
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
    """Tabellenspalte. begriff: Eintrag im Glossar, der als Hinweis erscheint.

    neben: Auf dem Telefon erst sichtbar, wenn der Nutzer alle Angaben aufklappt.
    """
    titel: str
    ist_zahl: bool = False
    begriff: str | None = None
    neben: bool = False

    @property
    def klasse(self) -> str:
        return " ".join(["zahl"] * self.ist_zahl + ["neben"] * self.neben)


@dataclass(frozen=True)
class Zelle:
    """Tabellenzelle mit einem Hinweis, der beim Zeigen erscheint."""
    text: str
    hinweis: str

    def __str__(self) -> str:
        return self.text


def einrichten() -> None:
    st.html(CSS)
    # Nur eigener, fester Code aus assets/, nie Text aus den Daten.
    st.html(f"<script>{TABELLEN_JS.read_text(encoding='utf-8')}</script>", unsafe_allow_javascript=True)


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


def _tabelle_html(
    spalten: list[Spalte], zeilen: list[list[str]], farben: list[str] | None, farbspalte: int,
    wichtig: int | None, sortierbar: bool, sortiert_nach: tuple[int, bool] | None = None,
) -> str:
    kopfzellen = []
    for nummer, s in enumerate(spalten):
        text = escape(s.titel)
        for wort, getrennt in TRENNEN.items():
            text = text.replace(wort, getrennt)
        if s.begriff:
            text = f'<abbr title="{escape(GLOSSAR[s.begriff])}">{text}</abbr>'
        klasse, sortierung = s.klasse, ""
        if sortierbar:
            richtung = "none"
            if sortiert_nach and sortiert_nach[0] == nummer:
                richtung = "descending" if sortiert_nach[1] else "ascending"
            klasse, sortierung = f"{klasse} sortierbar", f' tabindex="0" aria-sort="{richtung}"'
        kopfzellen.append(f'<th class="{klasse}"{sortierung}>{text}</th>')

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
            zellen.append(f'<td class="{s.klasse}" data-titel="{escape(s.titel)}">{inhalt}</td>')
        koerper.append(f'<tr class="{"wichtig" if nummer == wichtig else ""}">{"".join(zellen)}</tr>')
    mehr = ('<label class="lc-mehr"><input type="checkbox"><span class="auf">Alle Angaben zeigen</span>'
            '<span class="zu">Weniger zeigen</span></label>') if any(s.neben for s in spalten) else ""
    return (
        f'<div class="lc-tafel"><div class="lc-rahmen"><table class="lc-tabelle"><thead><tr>{"".join(kopfzellen)}</tr></thead>'
        f'<tbody>{"".join(koerper)}</tbody></table></div>{mehr}</div>'
    )


def tabelle(
    spalten: list[Spalte], zeilen: list[list[str]],
    farben: list[str] | None = None, farbspalte: int = 0, wichtig: int | None = None,
    sortierbar: bool = False,
) -> None:
    """Tabelle über die volle Breite. farben: Farbmarke je Zeile in farbspalte, wichtig: fette Zeile.

    sortierbar: Klick auf den Spaltenkopf sortiert im Browser (assets/tabellen.js).
    """
    st.html(_tabelle_html(spalten, zeilen, farben, farbspalte, wichtig, sortierbar))


def tabelle_mit_seiten(
    spalten: list[Spalte], zeilen: list[list[str]], sortiert_nach: tuple[int, bool], key: str,
) -> int | None:
    """Wie tabelle(), aber sortiert wird in Python, weil der Browser nur eine Seite der Daten kennt.

    Rückgabe: Nummer der angeklickten Spalte oder None.
    """
    ergebnis = _klickbare_tabelle(
        data=_tabelle_html(spalten, zeilen, None, 0, None, True, sortiert_nach),
        key=key, on_spalte_change=lambda: None,
    )
    return ergebnis.spalte


# Zeigt fertiges HTML aus _tabelle_html() (dort ist jeder Text maskiert) und meldet Klicks auf den Kopf.
_klickbare_tabelle = st.components.v2.component(
    "klickbare_tabelle", html="<div></div>", isolate_styles=False,
    js="""
export default function({ data, parentElement, setTriggerValue }) {
  const ziel = parentElement.querySelector("div");
  if (ziel.innerHTML !== data) ziel.innerHTML = data;
  ziel.querySelectorAll("th").forEach((kopf, nummer) => {
    const melden = () => setTriggerValue("spalte", nummer);
    kopf.onclick = melden;
    kopf.onkeydown = (e) => { if (e.key === "Enter") melden(); };
  });
}
""",
)


def liste(saetze: list[str]) -> None:
    st.html('<ul class="lc-liste">' + "".join(f"<li>{escape(s)}</li>" for s in saetze) + "</ul>")


def hinweiszeile(titel: str, hinweis: str) -> None:
    """Schmale Zeile ganz oben, zum Beispiel für die Online-Demo."""
    st.html(f'<div class="lc-hinweis"><strong>{escape(titel)}</strong> {escape(hinweis)}</div>')


def schritt(titel: str, text: str) -> None:
    """Ein Schritt der Einführung auf der Übersicht."""
    st.html(f'<strong>{escape(titel)}</strong><p class="lc-zusatz">{escape(text)}</p>')


def leer(titel: str, hinweis: str) -> None:
    """Leerer Zustand: was fehlt und was man jetzt tun kann."""
    st.html(f'<div class="lc-leer"><strong>{escape(titel)}</strong><p>{escape(hinweis)}</p></div>')


def begriffe(*namen: str) -> None:
    """Aufklappbare Erklärung der Fachbegriffe, die auf der Seite vorkommen."""
    with st.expander("Begriffe erklärt"):
        tabelle([Spalte("Begriff"), Spalte("Bedeutung")], [[name, GLOSSAR[name]] for name in namen])
