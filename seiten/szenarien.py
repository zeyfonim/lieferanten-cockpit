"""Seite Szenarien: Was ändert sich mit Menge, Wechselkurs und Fracht?"""

import streamlit as st

from src import auswertung, bestellmenge, datenbank, diagramme, gestaltung, oberflaeche, pflege
from src import format_de as f
from src import kalkulation as kalk
from src.gestaltung import Spalte, Zelle

with datenbank.verbindung() as conn:
    szenario = oberflaeche.szenario_waehlen(conn, "Szenarien")
    gespeicherte = datenbank.abfrage(conn, "tabelle_szenarien").to_dict("records")
    artikel = oberflaeche.artikelnamen(conn)
    angebote_je_artikel = {i: datenbank.angebote_laden(conn, i) for i in artikel}

kalkulationen = szenario.kalkulationen()
kurs, fracht = szenario.kurs, szenario.frachtfaktor

# ------------------------------------------------------------------- Antwort
if kalk.rangfolge(kalkulationen):
    gestaltung.antwort(
        auswertung.empfehlung(kalkulationen), auswertung.stabilitaet(kalkulationen, kurs, fracht),
        auswertung.mehr_bestellen_text(szenario.angebote, szenario.menge, kurs, fracht),
    )
else:
    oberflaeche.keiner_liefert(szenario.angebote)

# ------------------------------------------------------------------- Mengen
bereiche = kalk.mengenbereiche(szenario.angebote, kurs, fracht)
gestaltung.abschnitt(auswertung.bereiche_titel(bereiche))
gestaltung.tabelle(
    [Spalte("Bestellmenge (Stück)"), Spalte("Günstigster Lieferant")],
    [
        [auswertung.spanne(b.von, b.bis),
         auswertung.namen(b.sieger) if b.sieger else "kein Lieferant, Menge unter jeder Mindestmenge"]
        for b in bereiche
    ],
    farben=[szenario.farben[b.sieger[0].lieferant_id] if b.sieger else "transparent" for b in bereiche],
    wichtig=next(i for i, b in enumerate(bereiche) if b.von <= szenario.menge <= (b.bis or szenario.menge)),
)
st.plotly_chart(
    diagramme.preis_nach_menge(
        szenario.angebote, szenario.menge, kurs, fracht, bereiche, szenario.farben,
    ),
    width="stretch", config=diagramme.EINSTELLUNGEN,
)
oberflaeche.auswahl_hinweis(len(szenario.angebote), "wichtigsten")
st.caption(
    "Fett: Bereich der aktuellen Menge. Schwarze Punkte: Hier wechselt der günstigste Lieferant. "
    "Gepunktete Linie: unter der Mindestmenge, nicht bestellbar."
    + (" Sprung in einer Linie: Dort beginnt ein Staffelpreis." if any(a.staffeln for a in szenario.angebote) else "")
)

# --------------------------------------------------------------- Kipppunkte
gestaltung.abschnitt("Ab wann kippt die Empfehlung?")
kipppunkte = [
    ("Wechselkurs (USD je EUR)", kurs, f.kurs(kurs), kalk.kipppunkte_kurs(szenario.angebote, szenario.menge, kurs, fracht)),
    ("Frachtfaktor", fracht, f.zahl(fracht, 1), kalk.kipppunkte_fracht(szenario.angebote, szenario.menge, kurs, fracht)),
]


def kipppunkt(punkt: kalk.Kipppunkt | None, richtung: str, jetzt: float) -> str | Zelle:
    if punkt is None:
        return "kein Wechsel"
    return Zelle(f"{richtung} {f.kipppunkt(punkt.wert, jetzt)}: {punkt.neuer_sieger.lieferant}",
                 f"Genauer Wert: {f.zahl(punkt.wert, 4)}")


gestaltung.tabelle(
    [Spalte("Größe"), Spalte("Jetzt", ist_zahl=True, neben=True), Spalte("Wenn sie sinkt"), Spalte("Wenn sie steigt")],
    [
        [name, heute, kipppunkt(darunter, "unter", jetzt), kipppunkt(darueber, "über", jetzt)]
        for name, jetzt, heute, (darunter, darueber) in kipppunkte
    ],
)
st.caption(
    f"Gilt für {f.zahl(szenario.menge)} Stück, wenn sich nur eine Größe ändert. Geprüft wird der Kurs von "
    f"{f.zahl(kalk.KURS_GRENZEN[0], 1)} bis {f.zahl(kalk.KURS_GRENZEN[1])} und der Frachtfaktor von "
    f"{f.zahl(kalk.FRACHT_GRENZEN[0])} bis {f.zahl(kalk.FRACHT_GRENZEN[1])}."
)

# ---------------------------------------------------- Optimale Bestellmenge
gestaltung.abschnitt("Optimale Bestellmenge")
feld_bedarf, feld_vorrat = st.columns(2)
feld_lager, feld_bestellung = st.columns(2)
with feld_bedarf:
    bedarf = oberflaeche.lesen(f.ganzzahl_lesen, st.text_input(
        "Jahresbedarf (Stück)", key=oberflaeche.merken(f"jahresbedarf_{szenario.artikel_id}", "12000"),
        help="So viele Stück dieses Artikels brauchen Sie in einem Jahr.",
    ), (1, oberflaeche.MAX_MENGE), "Der Jahresbedarf", 0)
with feld_vorrat:
    vorrat_text = st.text_input(
        "Höchstens Vorrat für … Monate", key=oberflaeche.merken("vorrat_monate", ""), placeholder="ohne Grenze",
        help="Freiwillig. Begrenzt eine Bestellung auf den Bedarf dieser Monate, höchstens 12.",
    )
    vorrat = oberflaeche.lesen(f.zahl_lesen, vorrat_text, (0.1, 12), "Die Zahl der Monate", 1) if vorrat_text.strip() else None
with feld_lager:
    lagersatz = oberflaeche.lesen(f.zahl_lesen, st.text_input(
        "Lagerkostensatz (% pro Jahr)", key=oberflaeche.merken("lagersatz", f.zahl(bestellmenge.STANDARD_LAGERSATZ * 100)),
        help=gestaltung.GLOSSAR["Lagerkostensatz"],
    ), (0, 100), "Der Lagerkostensatz", 0)
with feld_bestellung:
    bestellkosten = oberflaeche.lesen(f.zahl_lesen, st.text_input(
        "Bestellkosten intern (€)", key=oberflaeche.merken("bestellkosten", f.zahl(bestellmenge.STANDARD_BESTELLKOSTEN)),
        help=gestaltung.GLOSSAR["Interne Bestellkosten"],
    ), (0, 100_000), "Der Betrag", 0)

if None in (bedarf, lagersatz, bestellkosten) or (vorrat is None and vorrat_text.strip()):
    gestaltung.leer("Eingabe prüfen", "Bitte korrigieren Sie das rot markierte Feld.")
else:
    annahmen = (bedarf, kurs, fracht, lagersatz / 100, bestellkosten)
    plaene = {a.lieferant_id: bestellmenge.optimale_bestellmenge(a, *annahmen, vorrat) for a in szenario.angebote}
    moegliche = sorted((p for p in plaene.values() if p), key=lambda p: p.jahreskosten)
    zu_gross = [a for a in szenario.angebote if plaene[a.lieferant_id] is None]
    grenze = bestellmenge.hoechstmenge(bedarf, vorrat)
    if moegliche:
        gestaltung.antwort(auswertung.bestellmenge_titel(moegliche), auswertung.vorrat_hinweis(moegliche))
        gestaltung.tabelle(
            [Spalte("Lieferant"), Spalte("Optimale Menge", True, "Optimale Bestellmenge"),
             Spalte("Reichweite (Monate)", True), Spalte("Bestellungen im Jahr", True, neben=True),
             Spalte("Bestellkosten intern", True, neben=True),
             Spalte("Lagerkosten", True, neben=True), Spalte("Kosten im Jahr", True)],
            [
                [p.kalkulation.angebot.lieferant, f.zahl(p.menge), f.zahl(p.reichweite, 1),
                 f.zahl(p.bestellungen, 1), f.euro(p.bestellkosten),
                 f.euro(p.lagerkosten), f.euro(p.jahreskosten)]
                for p in moegliche
            ],
            farben=[szenario.farben[p.kalkulation.angebot.lieferant_id] for p in moegliche], wichtig=0, sortierbar=True,
        )
        st.plotly_chart(
            diagramme.jahreskosten_nach_menge(
                moegliche[:diagramme.HOECHSTENS],
                lambda a, m: bestellmenge.jahresplan(a, m, *annahmen).jahreskosten, szenario.farben,
                grenze if vorrat else None,
            ),
            width="stretch", config=diagramme.EINSTELLUNGEN,
        )
        oberflaeche.auswahl_hinweis(len(moegliche), "günstigsten")
        st.caption(
            "Punkt: optimale Menge. Bestellungen im Jahr sind ein Durchschnitt, 1,3 heißt vier Bestellungen in rund "
            "drei Jahren. Gerechnet mit gleichmäßigem Verbrauch, ohne Lieferzeit, Lagerplatz und Haltbarkeit."
        )
    else:
        gestaltung.leer(
            "Der erlaubte Vorrat liegt unter jeder Mindestmenge" if vorrat else "Der Jahresbedarf liegt unter jeder Mindestmenge",
            auswertung.vorrat_ausschluss(zu_gross, grenze, vorrat),
        )
    if moegliche and zu_gross:
        st.caption(auswertung.vorrat_ausschluss(zu_gross, grenze, vorrat))
    with st.expander("So wird die optimale Bestellmenge berechnet"):
        gestaltung.liste(auswertung.BESTELLMENGE_REGEL)

# ---------------------------------------------------- Szenarien vergleichen
gestaltung.abschnitt("Gespeicherte Szenarien vergleichen")
if "szenario_meldung" in st.session_state:
    st.success(st.session_state.pop("szenario_meldung"))

with st.form("szenario_speichern", clear_on_submit=True, border=False):
    links, rechts = st.columns([3, 1], vertical_alignment="bottom")
    name = links.text_input("Aktuelles Szenario speichern unter", max_chars=40,
                            placeholder="zum Beispiel: Dollar schwach")
    if rechts.form_submit_button("Speichern", width="stretch"):
        with datenbank.verbindung() as conn:
            problem = pflege.szenario_speichern(conn, {
                "name": name, "artikel_id": szenario.artikel_id, "menge": szenario.menge,
                "kurs": kurs, "frachtfaktor": fracht,
            })
        if problem:
            st.error(problem)
        else:
            auswahl = st.session_state.get("wert_vergleich", [s["name"] for s in gespeicherte][:3])
            st.session_state["wert_vergleich"] = [*auswahl, name.strip()][-3:]
            st.session_state.pop("eingabe_vergleich", None)
            st.session_state["szenario_meldung"] = f"Szenario „{name.strip()}“ gespeichert."
            st.rerun()

if not gespeicherte:
    gestaltung.leer("Noch kein Szenario gespeichert",
                    "Stellen Sie links Menge, Kurs und Fracht ein und speichern Sie das Ergebnis unter einem Namen.")
else:
    je_name = {s["name"]: s for s in gespeicherte}
    auswahl = st.multiselect(
        "Bis zu drei Szenarien nebeneinander", list(je_name), max_selections=3, placeholder="Szenario wählen", wrap=True,
        key=oberflaeche.merken("vergleich", list(je_name)[:3], erlaubt=je_name),
    )
    if auswahl:
        spalten = [je_name[n] for n in auswahl]
        ergebnisse = [
            [kalk.kalkuliere(a, s["menge"], s["kurs"], s["frachtfaktor"]) for a in angebote_je_artikel[s["artikel_id"]]]
            for s in spalten
        ]
        beste = [kalk.guenstigste(e) for e in ergebnisse]
        lieferanten = {k.angebot.lieferant_id: k.angebot.lieferant for e in ergebnisse for k in e}

        stellen = f.stellen(*([k.einstandspreis for k in e] for e in ergebnisse))

        def preis(ergebnis: list[kalk.Kalkulation], lieferant_id: str) -> str:
            for k in ergebnis:
                if k.angebot.lieferant_id == lieferant_id:
                    return f.euro(k.einstandspreis, stellen) if k.lieferbar else "nicht lieferbar"
            return "kein Angebot"

        gestaltung.tabelle(
            [Spalte("")] + [Spalte(n, ist_zahl=True) for n in auswahl],
            [
                ["Artikel"] + [artikel[s["artikel_id"]] for s in spalten],
                ["Menge (Stück)"] + [f.zahl(s["menge"]) for s in spalten],
                ["Wechselkurs (USD je EUR)"] + [f.kurs(s["kurs"]) for s in spalten],
                ["Frachtfaktor"] + [f.zahl(s["frachtfaktor"], 1) for s in spalten],
                ["Günstigster Lieferant"]
                + [auswertung.namen(k.angebot for k in b) if b else "keiner lieferbar" for b in beste],
                ["Gesamtkosten beim Günstigsten"] + [f.euro(b[0].gesamtkosten) if b else "–" for b in beste],
            ] + [
                [f"Einstandspreis {lieferanten[i]}"] + [preis(e, i) for e in ergebnisse]
                for i in sorted(lieferanten)
            ],
            wichtig=4,
        )
        st.caption("Gerechnet wird immer mit den heutigen Angeboten.")

    with st.expander("Gespeichertes Szenario laden oder löschen"):
        gewaehlt = je_name[st.selectbox("Szenario", list(je_name))]
        links, rechts, _ = st.columns([1, 1, 2])
        links.button(
            "Links einstellen", width="stretch", on_click=oberflaeche.szenario_uebernehmen,
            args=(gewaehlt["artikel_id"], gewaehlt["menge"], gewaehlt["kurs"], gewaehlt["frachtfaktor"]),
        )
        with rechts.popover("Löschen", width="stretch"):
            st.write(f"„{gewaehlt['name']}“ wird endgültig gelöscht.")
            geloescht = st.button("Ja, löschen")
        if geloescht:
            with datenbank.verbindung() as conn:
                datenbank.loeschen(conn, "szenarien", gewaehlt["szenario_id"])
            st.session_state["szenario_meldung"] = f"Szenario „{gewaehlt['name']}“ gelöscht."
            st.rerun()

# ------------------------------------------------------------------- Details
with st.expander("Break-even: zwei Lieferanten direkt vergleichen"):
    je_id = {a.lieferant_id: a for a in szenario.angebote}
    if len(je_id) < 2:
        st.write("Dafür braucht der Artikel mindestens zwei Angebote.")
    else:
        links, rechts = st.columns(2)
        ids = list(je_id)
        erster = links.selectbox("Lieferant", ids, format_func=lambda i: je_id[i].lieferant,
                                 key=oberflaeche.merken("paar_a", ids[0], erlaubt=ids))
        uebrige = [i for i in ids if i != erster]
        zweiter = rechts.selectbox("Vergleich mit", uebrige, format_func=lambda i: je_id[i].lieferant,
                                   key=oberflaeche.merken("paar_b", uebrige[0], erlaubt=uebrige))
        ergebnis = kalk.break_even(je_id[erster], je_id[zweiter], kurs, fracht)
        gestaltung.antwort(f"{je_id[erster].lieferant} ist "
                           f"{oberflaeche.break_even_text(ergebnis, je_id[erster].mindestmenge)}.",
                           f"Verglichen mit {je_id[zweiter].lieferant}. Die Mindestmenge ist im Break-even selbst "
                           f"nicht berücksichtigt.")

with st.expander("Vergleich mit dem Basisszenario"):
    basis = [
        kalk.kalkuliere(a, kalk.BASIS_MENGE, kalk.BASIS_KURS, kalk.BASIS_FRACHTFAKTOR) for a in szenario.angebote
    ]
    vorher, nachher = kalk.guenstigste(basis), kalk.guenstigste(kalkulationen)
    if vorher and nachher:
        alt, neu = (auswertung.namen(k.angebot for k in x) for x in (vorher, nachher))
        st.write(f"Der günstigste Lieferant bleibt {neu}." if alt == neu
                 else f"Der günstigste Lieferant wechselt von {alt} zu {neu}.")
    stellen = f.stellen(*([alt.einstandspreis, neu.einstandspreis] for alt, neu in zip(basis, kalkulationen)))
    gestaltung.tabelle(
        [Spalte("Lieferant"), Spalte("Preis Basis", True, "Einstandspreis"),
         Spalte("Preis jetzt", True, "Einstandspreis"), Spalte("Änderung", True, neben=True),
         Spalte("Änderung in %", True, neben=True), Spalte("Lieferbar", neben=True)],
        [
            [neu.angebot.lieferant, f.euro(alt.einstandspreis, stellen), f.euro(neu.einstandspreis, stellen),
             f.mit_vorzeichen(neu.einstandspreis - alt.einstandspreis, f.euro, stellen),
             f.mit_vorzeichen(neu.einstandspreis / alt.einstandspreis - 1, f.prozent),
             oberflaeche.lieferbar_text(neu)]
            for alt, neu in zip(basis, kalkulationen)
        ],
        farben=[szenario.farben[k.angebot.lieferant_id] for k in kalkulationen], sortierbar=True,
    )
    st.caption(f"Basis: {f.zahl(kalk.BASIS_MENGE)} Stück, Kurs {f.zahl(kalk.BASIS_KURS, 2)}, "
               f"Frachtfaktor {f.zahl(kalk.BASIS_FRACHTFAKTOR, 1)}.")

gestaltung.begriffe("Einstandspreis", "Mindestmenge", "Staffelpreis", "Break-even", "Kipppunkt", "Frachtfaktor",
                    "Optimale Bestellmenge", "Lagerkostensatz", "Interne Bestellkosten")
