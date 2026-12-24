"""Gemeinsame Bausteine der Seiten: Eingaben links, Zustand, Laden der Angebote."""

import logging
from dataclasses import dataclass

import streamlit as st

from src import auswertung, datenbank, diagramme, ezb, gestaltung
from src import format_de as f
from src import kalkulation as kalk

DEMO_HINWEIS = "Demodaten: Lieferanten, Preise, Zollsätze und Bestellungen sind erfunden."
KRITERIEN = {
    "preis": "Preis", "lieferzeit": "Lieferzeit", "qualitaet": "Qualität", "risiko": "Risiko",
}
MAX_MENGE = 100_000_000
KEINER_LIEFERT = "Bei dieser Menge kann kein Lieferant liefern"


@dataclass
class Eingaben:
    """Menge, Kurs und Fracht aus der Seitenleiste. menge ist None, wenn die Seite selbst danach fragt."""
    menge: int | None
    kurs: float
    frachtfaktor: float

    def text(self) -> str:
        menge = "" if self.menge is None else f"{f.zahl(self.menge)} Stück, "
        return f"{menge}1 EUR = {f.kurs(self.kurs)} USD, Frachtfaktor {f.zahl(self.frachtfaktor, 1)}"


@dataclass
class Szenario(Eingaben):
    """Die Eingaben mit dem gewählten Artikel und seinen Angeboten."""
    artikel_id: str
    artikel: str
    angebote: list[kalk.Angebot]
    farben: dict[str, str]
    zinssatz: float = kalk.STANDARD_ZINSSATZ

    def kalkulationen(self) -> list[kalk.Kalkulation]:
        return kalkulieren(self.angebote, self)


def kalkulieren(angebote: list[kalk.Angebot], eingaben: Eingaben) -> list[kalk.Kalkulation]:
    return [kalk.kalkuliere(a, eingaben.menge, eingaben.kurs, eingaben.frachtfaktor) for a in angebote]


# -------------------------------------------------------------------- Zustand

def merken(name: str, startwert, erlaubt=None):
    """Hält eine Eingabe beim Seitenwechsel fest. Rückgabe: Schlüssel fürs Widget.

    Streamlit vergisst Widgets, die auf der nächsten Seite nicht vorkommen. Deshalb
    liegt jeder Wert zusätzlich unter 'wert_<name>'. erlaubt: gültige Optionen; was es
    nach dem Löschen nicht mehr gibt, wird aus der Auswahl entfernt.
    """
    schluessel = f"eingabe_{name}"
    wert = st.session_state.get(schluessel, st.session_state.get(f"wert_{name}", startwert))
    if erlaubt is not None:
        if isinstance(wert, list):
            wert = [w for w in wert if w in erlaubt]
        elif wert not in erlaubt:
            wert = startwert
    st.session_state[schluessel] = st.session_state[f"wert_{name}"] = wert
    return schluessel


def zustand_setzen(name: str, wert) -> None:
    """Setzt eine mit merken() gehaltene Eingabe. Nur in on_click, sonst verbietet es Streamlit."""
    st.session_state[f"eingabe_{name}"] = st.session_state[f"wert_{name}"] = wert


def szenario_uebernehmen(artikel_id: str, menge: int, kurs: float, frachtfaktor: float) -> None:
    """Setzt die Eingaben links. Nur als on_click aufrufen, sonst verbietet es Streamlit."""
    kurs_text = f.zahl(kurs, 6).rstrip("0")
    werte = {"artikel": artikel_id, "menge": str(menge), "kurs": kurs_text + "0" * kurs_text.endswith(","),
             "fracht": frachtfaktor}
    for name, wert in werte.items():
        zustand_setzen(name, wert)


def aktuelle_gewichte() -> dict[str, float]:
    """Gewichte aus der Seite Nutzwertanalyse, sonst die Standardgewichte."""
    return {
        kriterium: st.session_state.get(f"wert_gewicht_{kriterium}", round(standard * 100)) / 100
        for kriterium, standard in kalk.STANDARD_GEWICHTE.items()
    }


# ---------------------------------------------------------------------- Laden

def lieferanten_farben(conn) -> dict[str, str]:
    return diagramme.farben_je_lieferant(datenbank.farbnummern(conn))


def reklamationsquoten(conn) -> dict[str, float]:
    """Quote je Lieferant über alle Artikel. Wer noch nie geliefert hat, fehlt."""
    daten = datenbank.abfrage(conn, "reklamationsquote_lieferant", datenbank.bestellfilter())
    return daten.set_index("lieferant_id")["reklamationsquote"].to_dict()


def artikelnamen(conn) -> dict[str, str]:
    return datenbank.abfrage(conn, "tabelle_artikel").set_index("artikel_id")["name"].to_dict()


# --------------------------------------------------------------- Seitenleiste

def lesen(leser, text: str, grenzen: tuple[float, float], name: str, stellen: int):
    """Liest eine Zahl aus einem Textfeld. Bei einem Fehler: Meldung zeigen und None."""
    try:
        wert = leser(text)
        if not grenzen[0] <= wert <= grenzen[1]:
            unten, oben = (f.zahl(g, stellen) for g in grenzen)
            raise ValueError(f"{name} muss zwischen {unten} und {oben} liegen")
        return wert
    except ValueError as fehler:
        st.error(f"{fehler}.")
        return None


@st.cache_data(ttl="4h", show_spinner=False)
def _ezb_kurs() -> ezb.Tageskurs:
    """Ein Abruf gilt vier Stunden für alle Besucher. Fehler werden nicht gemerkt."""
    return ezb.laden()


def _ezb_uebernehmen() -> None:
    """on_click des Knopfs: setzt den Kurs links. Bei einem Fehler bleibt der eingegebene Kurs."""
    try:
        tageskurs = _ezb_kurs()
    except ezb.KursFehler:
        logging.warning("EZB-Kurs nicht geladen", exc_info=True)
        st.session_state["ezb_fehler"] = True
        return
    st.session_state["ezb_tageskurs"] = tageskurs
    zustand_setzen("kurs", f.kurs(tageskurs.kurs))


def _ezb_knopf(kurs: float | None) -> None:
    """Knopf unter dem Kursfeld. Das Datum steht nur dabei, solange der EZB-Kurs auch gilt."""
    st.button("EZB-Kurs übernehmen", on_click=_ezb_uebernehmen, width="stretch",
              help="Offizieller Tageskurs der Europäischen Zentralbank. Sie veröffentlicht ihn an Bankarbeitstagen.")
    tageskurs = st.session_state.get("ezb_tageskurs")
    if st.session_state.pop("ezb_fehler", False):
        st.warning("Der EZB-Kurs ist gerade nicht erreichbar. Der eingegebene Kurs bleibt. "
                   "Prüfen Sie die Internetverbindung oder versuchen Sie es später noch einmal.")
    elif tageskurs and kurs == round(tageskurs.kurs, 4):
        st.caption(f"EZB-Kurs vom {f.datum(tageskurs.datum.isoformat())}")


def _eingaben_anzeigen(titel: str, mit_zins: bool = False, mit_menge: bool = True) -> tuple[Eingaben, float]:
    with st.sidebar:
        menge = None
        if mit_menge:
            menge_text = st.text_input(
                "Menge (Stück)", key=merken("menge", str(kalk.BASIS_MENGE)),
                help="Stückzahl einer Bestellung, zum Beispiel 1000.",
            )
            menge = lesen(f.ganzzahl_lesen, menge_text, (1, MAX_MENGE), "Die Menge", 0)
        kurs_text = st.text_input(
            "Wechselkurs (1 EUR = … USD)", key=merken("kurs", f.zahl(kalk.BASIS_KURS, 2)),
            help="Zum Beispiel 1,15. Ein kleinerer Wert bedeutet: Einkauf in Dollar wird teurer.",
        )
        kurs = lesen(f.zahl_lesen, kurs_text, kalk.KURS_GRENZEN, "Der Wechselkurs", 2)
        _ezb_knopf(kurs)
        frachtfaktor = st.select_slider(
            "Frachtfaktor", [i / 10 for i in range(0, 51)],
            format_func=lambda x: f"× {f.zahl(x, 1)}", key=merken("fracht", kalk.BASIS_FRACHTFAKTOR),
            help=gestaltung.GLOSSAR["Frachtfaktor"] + " Wirkt nur auf Lieferanten außerhalb der EU.",
        )
        zinssatz = kalk.STANDARD_ZINSSATZ * 100
        if mit_zins:
            zins_text = st.text_input(
                "Zinssatz (% pro Jahr)", key=merken("zinssatz", f.zahl(zinssatz)),
                help="Für den risikobereinigten Preis: Was kostet es, wenn Geld während der Lieferzeit gebunden ist?",
            )
            zinssatz = lesen(f.zahl_lesen, zins_text, (0, 100), "Der Zinssatz", 0)
        st.caption(DEMO_HINWEIS)
    if (mit_menge and menge is None) or kurs is None or zinssatz is None:
        gestaltung.kopf(titel)
        gestaltung.leer("Eingabe prüfen", "Bitte korrigieren Sie links das rot markierte Feld.")
        st.stop()
    return Eingaben(menge, kurs, frachtfaktor), zinssatz / 100


def eingaben(titel: str, mit_menge: bool = True) -> Eingaben:
    """Seitenleiste ohne Artikelwahl, für Seiten über mehrere Artikel."""
    with st.sidebar:
        st.subheader("Annahmen", anchor=False)
    return _eingaben_anzeigen(titel, mit_menge=mit_menge)[0]


def szenario_waehlen(conn, titel: str, mit_zins: bool = False) -> Szenario:
    """Seitenleiste mit Artikelwahl. Zeigt den Seitentitel und bricht ab, wenn Daten fehlen."""
    artikel = artikelnamen(conn)
    if not artikel:
        gestaltung.kopf(titel)
        gestaltung.leer("Noch keine Artikel", "Legen Sie auf der Seite „Daten“ Lieferanten, Artikel und "
                                              "Angebote an oder laden Sie dort die Demodaten.")
        st.stop()
    with st.sidebar:
        st.subheader("Szenario", anchor=False)
        artikel_id = st.selectbox(
            "Artikel", list(artikel), format_func=artikel.get,
            key=merken("artikel", next(iter(artikel)), erlaubt=artikel),
        )
    werte, zinssatz = _eingaben_anzeigen(titel, mit_zins)
    gestaltung.kopf(titel, f"{artikel[artikel_id]}, {werte.text()}")
    angebote = datenbank.angebote_laden(conn, artikel_id)
    if not angebote:
        gestaltung.leer(f"Für {artikel[artikel_id]} liegt kein Angebot vor",
                        "Legen Sie auf der Seite „Daten“ ein Angebot an oder wählen Sie links einen anderen Artikel.")
        st.stop()
    return Szenario(
        werte.menge, werte.kurs, werte.frachtfaktor, artikel_id, artikel[artikel_id], angebote,
        lieferanten_farben(conn), zinssatz,
    )


# ---------------------------------------------------------------------- Texte

def keiner_liefert(angebote: list[kalk.Angebot]) -> None:
    kleinste = min(angebote, key=lambda a: a.mindestmenge)
    gestaltung.antwort(
        f"{KEINER_LIEFERT}.",
        f"Die kleinste Mindestmenge hat {kleinste.lieferant} mit {f.zahl(kleinste.mindestmenge)} Stück.",
    )


def break_even_text(ergebnis: kalk.BreakEven, mindestmenge: int) -> str:
    """Break-even als Text. Die Mindestmenge ist die des betrachteten Lieferanten."""
    if ergebnis.status == "ab_menge":
        text = f"nicht teurer ab {f.zahl(ergebnis.menge)} Stück"
        if ergebnis.menge < mindestmenge:
            text += f" (bestellbar erst ab {f.zahl(mindestmenge)} Stück)"
        return text
    if ergebnis.status == "bis_menge":
        text = f"günstiger bis {f.zahl(ergebnis.menge)} Stück"
        if ergebnis.menge < mindestmenge:
            text += f" (nicht bestellbar, Mindestmenge {f.zahl(mindestmenge)} Stück)"
        return text
    if ergebnis.status == "bereiche":
        teile = [auswertung.spanne(von, bis) for von, bis in ergebnis.bereiche]
        text = f"günstiger bei {', '.join(teile[:-1])} und {teile[-1]} Stück" if len(teile) > 1 \
            else f"nur bei {teile[0]} Stück günstiger"
        if ergebnis.bereiche[0][0] < mindestmenge:
            text += f" (bestellbar erst ab {f.zahl(mindestmenge)} Stück)"
        return text
    return {
        "immer": "bei jeder Menge günstiger",
        "nie": "nie günstiger",
        "gleich": "bei jeder Menge gleich teuer",
    }[ergebnis.status]


def staffel_text(angebote: list[kalk.Angebot]) -> str | None:
    """Alle Staffelpreise in einem Satz. None, wenn es keine gibt."""
    teile = [
        f"{a.lieferant} " + ", ".join(
            f"ab {f.zahl(ab_menge)} Stück {f.zahl(preis, f.stellen([a.preis, preis]))} {a.waehrung}"
            for ab_menge, preis in a.staffeln)
        for a in angebote if a.staffeln
    ]
    return f"Staffelpreise: {'; '.join(teile)}. Der Preis gilt jeweils für die ganze Bestellung." if teile else None


def lieferbar_text(k: kalk.Kalkulation) -> str:
    return "ja" if k.lieferbar else f"nein, erst ab {f.zahl(k.angebot.mindestmenge)} Stück"


def auswahl_hinweis(anzahl: int, welche: str) -> None:
    """Unter einem Diagramm, das nicht alle Lieferanten zeigt."""
    if anzahl > diagramme.HOECHSTENS:
        st.caption(f"Das Diagramm zeigt die {diagramme.HOECHSTENS} {welche} von {f.zahl(anzahl)} Lieferanten.")
