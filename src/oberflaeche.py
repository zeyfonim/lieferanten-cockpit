"""Gemeinsame Bausteine der Seiten: Eingaben links, Zustand, Laden der Angebote."""

from dataclasses import dataclass

import streamlit as st

from src import datenbank, diagramme
from src import format_de as f
from src import kalkulation as kalk

DEMO_HINWEIS = "Demodaten: Lieferanten, Preise, Zollsätze und Bestellungen sind erfunden."
KRITERIEN = {
    "preis": "Preis", "lieferzeit": "Lieferzeit", "qualitaet": "Qualität", "risiko": "Risiko",
}


@dataclass
class Szenario:
    """Die Auswahl in der Seitenleiste und die passenden Angebote."""
    artikel_id: str
    artikel: str
    menge: int
    kurs: float
    frachtfaktor: float
    angebote: list[kalk.Angebot]
    farben: dict[str, str]

    def kalkulationen(self) -> list[kalk.Kalkulation]:
        return [
            kalk.kalkuliere(a, self.menge, self.kurs, self.frachtfaktor) for a in self.angebote
        ]


def merken(name: str, startwert):
    """Hält eine Eingabe beim Seitenwechsel fest.

    Streamlit vergisst Widgets, die auf der nächsten Seite nicht vorkommen. Deshalb
    liegt jeder Wert zusätzlich unter 'wert_<name>'. Rückgabe: Schlüssel fürs Widget.
    """
    schluessel = f"eingabe_{name}"
    if schluessel not in st.session_state:
        st.session_state[schluessel] = st.session_state.get(f"wert_{name}", startwert)
    st.session_state[f"wert_{name}"] = st.session_state[schluessel]
    return schluessel


def lieferanten_farben(conn) -> dict[str, str]:
    ids = datenbank.abfrage(conn, "tabelle_lieferanten")["lieferant_id"]
    return diagramme.farben_je_lieferant(list(ids))


def seitenleiste(conn) -> Szenario:
    """Zeigt die Eingaben und liefert das gewählte Szenario."""
    artikel = datenbank.abfrage(conn, "tabelle_artikel").set_index("artikel_id")["name"].to_dict()
    if st.session_state.get("wert_artikel") not in artikel:  # z. B. nach einem Import
        st.session_state.pop("wert_artikel", None)
        st.session_state.pop("eingabe_artikel", None)

    with st.sidebar:
        st.subheader("Szenario")
        artikel_id = st.selectbox(
            "Artikel", list(artikel), format_func=artikel.get, key=merken("artikel", next(iter(artikel)))
        )
        menge = st.number_input(
            "Menge (Stück)", min_value=1, max_value=1_000_000, step=100,
            key=merken("menge", kalk.BASIS_MENGE),
        )
        kurs_text = st.text_input(
            "Wechselkurs (1 EUR = … USD)", key=merken("kurs", f.zahl(kalk.BASIS_KURS, 2)),
            help="Manuelle Eingabe, zum Beispiel 1,15. Ein kleinerer Wert bedeutet: Der Dollar wird teurer.",
        )
        frachtfaktor = st.select_slider(
            "Frachtfaktor", [i / 10 for i in range(0, 51)],
            format_func=lambda x: f"× {f.zahl(x, 1)}", key=merken("fracht", kalk.BASIS_FRACHTFAKTOR),
            help="1,0 = normale Fracht, 2,0 = doppelte Fracht. Wirkt nur auf Lieferanten außerhalb der EU.",
        )
        try:
            kurs = f.zahl_lesen(kurs_text)
            if not 0.1 <= kurs <= 10:
                raise ValueError("Der Wechselkurs muss zwischen 0,10 und 10,00 liegen")
        except ValueError as fehler:
            st.error(f"{fehler}.")
            kurs = None
        st.caption(DEMO_HINWEIS)

    if kurs is None:
        st.warning("Bitte links einen gültigen Wechselkurs eingeben.")
        st.stop()

    daten = datenbank.abfrage(conn, "angebote_zum_artikel", {"artikel_id": artikel_id})
    angebote = [kalk.Angebot(**zeile) for zeile in daten.to_dict("records")]
    if not angebote:
        st.info(f"Für {artikel[artikel_id]} liegt kein Angebot vor.")
        st.stop()

    return Szenario(
        artikel_id, artikel[artikel_id], int(menge), kurs, frachtfaktor, angebote,
        lieferanten_farben(conn),
    )


def aktuelle_gewichte() -> dict[str, float]:
    """Gewichte aus der Seite Nutzwertanalyse, sonst die Standardgewichte."""
    return {
        kriterium: st.session_state.get(f"wert_gewicht_{kriterium}", round(standard * 100)) / 100
        for kriterium, standard in kalk.STANDARD_GEWICHTE.items()
    }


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
    return {
        "immer": "bei jeder Menge günstiger",
        "nie": "nie günstiger",
        "gleich": "bei jeder Menge gleich teuer",
    }[ergebnis.status]


def mindestmenge_hinweis(k: kalk.Kalkulation) -> str:
    return "" if k.lieferbar else f"Unter Mindestmenge ({f.zahl(k.angebot.mindestmenge)} Stück)"
