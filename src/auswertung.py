"""Aussagen in Sätzen: Empfehlung, Risiken und Auffälligkeiten. Alles aus den Daten berechnet."""

from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass

import pandas as pd

from src import bestellmenge
from src import format_de as f
from src import kalkulation as kalk
from src import sammelbestellung as sammel
from src.bestellmenge import Jahresplan


def _und(liste: list[str]) -> str:
    """'A', 'A und B' oder 'A, B und C'"""
    return " und ".join([", ".join(liste[:-1]), liste[-1]] if len(liste) > 1 else liste)


def namen(angebote) -> str:
    return _und([a.lieferant for a in angebote])


def angebotspreis(k: kalk.Kalkulation) -> str:
    """Preis laut Angebot in seiner Währung, zum Beispiel '2,10 USD'"""
    return f"{f.zahl(kalk.angebotspreis(k.angebot, k.menge), 2)} {k.angebot.waehrung}"


# ----------------------------------------------------------------- Empfehlung

def empfehlung(kalkulationen: list[kalk.Kalkulation]) -> str | None:
    """Die Empfehlung in einem Satz mit Begründung. None, wenn niemand liefern kann."""
    reihe = kalk.rangfolge(kalkulationen)
    if not reihe:
        return None
    beste = kalk.guenstigste(kalkulationen)
    preis = f.euro(beste[0].einstandspreis)
    if len(beste) > 1:
        return f"{namen(k.angebot for k in beste)} sind mit {preis} je Stück gleich günstig."
    sieger = beste[0].angebot.lieferant
    if len(reihe) == 1:
        return f"{sieger} kann als einziger diese Menge liefern, für {preis} je Stück."
    abstand = kalk.abstand_in_prozent(reihe[0].einstandspreis, reihe[1].einstandspreis)
    return (f"{sieger} ist mit {preis} je Stück am günstigsten, "
            f"{f.prozent(abstand)} unter {reihe[1].angebot.lieferant}.")


KRITERIEN = {"preis": "Preis", "risiko": "Risiko", "nutzwert": "Nutzwert"}
REGEL = [
    "Verglichen werden nur Lieferanten, die diese Menge liefern können, nach drei Kriterien: niedrigster "
    "Einstandspreis, niedrigster risikobereinigter Preis und höchster Nutzwert.",
    "Klare Empfehlung: Derselbe Lieferant liegt in allen Kriterien vorn.",
    "Abwägung nötig: Die Kriterien nennen verschiedene Lieferanten. Dann steht dabei, wer wo vorn liegt und "
    "was der zuverlässigere Lieferant bei dieser Bestellung mehr kostet.",
    "Wer noch nie geliefert hat, kann beim Risiko nicht vorn liegen. Gibt es von keinem eine Bestellhistorie, "
    "entfällt dieses Kriterium.",
]


def entscheidung_text(e: kalk.Entscheidung) -> str:
    """Die eine Antwort: klare Empfehlung oder Abwägung."""
    if len(e.kriterien) == 1:  # weder Bestellhistorie noch gültige Gewichte
        return f"Nur nach Preis bewertet: {namen(k.angebot for k in e.kriterien['preis'])}."
    if e.favoriten:
        gleichauf = ", beide liegen gleichauf" if len(e.favoriten) == 2 else ", alle liegen gleichauf"
        return (f"Klare Empfehlung: {namen(k.angebot for k in e.favoriten)}"
                f"{gleichauf if len(e.favoriten) > 1 else ''}.")
    je_sieger: dict[str, list[str]] = {}
    for kriterium, beste in e.kriterien.items():
        je_sieger.setdefault(namen(k.angebot for k in beste), []).append(KRITERIEN[kriterium])
    teile = [
        f"für {name} {'sprechen ' + _und(kriterien) if len(kriterien) > 1 else 'spricht ' + _mit_artikel(kriterien[0])}"
        for name, kriterien in je_sieger.items()
    ]
    return f"Abwägung nötig: {', '.join(teile)}."


def _mit_artikel(kriterium: str) -> str:
    return f"{'das' if kriterium == 'Risiko' else 'der'} {kriterium}"


def entscheidung_gruende(e: kalk.Entscheidung, risiko: dict[str, float]) -> list[str]:
    """Kurze Sätze unter der Antwort. risiko: risikobereinigter Preis je lieferant_id."""
    saetze = []
    if e.favoriten and len(e.kriterien) > 1:
        saetze.append(f"{_und([KRITERIEN[x] for x in e.kriterien])} führen zum selben Lieferanten.")
    guenstigster = e.kriterien["preis"][0]
    if not e.favoriten:
        # Wer ist zuverlässiger? Zuerst der Beste nach Risiko, dann der Beste nach Nutzwert.
        andere = {
            k.angebot.lieferant: e.mehrkosten(k)
            for kriterium in ("risiko", "nutzwert") for k in e.kriterien.get(kriterium, ())
            if not kalk.gleich(k.gesamtkosten, guenstigster.gesamtkosten)
        }
        saetze += [
            f"{name} statt {guenstigster.angebot.lieferant} kostet bei dieser Bestellung {f.euro(betrag)} mehr."
            for name, betrag in andere.items()
        ]
    if "risiko" in e.kriterien and guenstigster.angebot.lieferant_id not in risiko:
        saetze.append(f"Mit {guenstigster.angebot.lieferant} gibt es noch keine Erfahrung aus Bestellungen.")
    if "risiko" not in e.kriterien:
        saetze.append("Das Risiko ist nicht bewertet, weil es noch keine Bestellungen gibt.")
    return saetze


def mindestmenge_hinweise(kalkulationen: list[kalk.Kalkulation]) -> list[str]:
    """Lieferanten, die günstiger wären, aber diese Menge nicht liefern."""
    reihe = kalk.rangfolge(kalkulationen)
    if not reihe:
        return []
    return [
        f"{k.angebot.lieferant} wäre rechnerisch günstiger "
        f"({f.euro(k.einstandspreis, f.stellen([k.einstandspreis, reihe[0].einstandspreis]))}), "
        f"liefert aber erst ab {f.zahl(k.angebot.mindestmenge)} Stück."
        for k in kalkulationen
        if not k.lieferbar and k.einstandspreis < reihe[0].einstandspreis
    ]


def spanne(von: int, bis: int | None) -> str:
    """'ab 500', '500' oder '10 bis 405'"""
    if bis is None:
        return f"ab {f.zahl(von)}"
    return f.zahl(von) if von == bis else f"{f.zahl(von)} bis {f.zahl(bis)}"


def mehr_bestellen_text(angebote, menge: int, kurs: float, frachtfaktor: float) -> str | None:
    """Hinweis, wenn eine größere Bestellung insgesamt weniger kostet."""
    mehr = kalk.mehr_bestellen(angebote, menge, kurs, frachtfaktor)
    if mehr is None:
        return None
    groesser, geplant = mehr.groesser, mehr.geplant
    return (f"Mehr bestellen lohnt sich: {f.zahl(groesser.menge)} Stück bei {groesser.angebot.lieferant} kosten "
            f"{f.euro(groesser.gesamtkosten)}, das sind {f.euro(mehr.ersparnis)} weniger als "
            f"{f.zahl(geplant.menge)} Stück bei {geplant.angebot.lieferant}.")


def kipppunkt_text(groesse: str, jetzt: float, darunter, darueber) -> str:
    """groesse: 'kurs' oder 'fracht'."""
    def wert(punkt):
        zahl = f.kipppunkt(punkt.wert, jetzt)
        return f"rund {zahl} USD je EUR" if groesse == "kurs" else f"rund × {zahl}"

    teile = []
    if darunter:
        teile.append(f"unter {wert(darunter)} ist {darunter.neuer_sieger.lieferant} günstiger")
    if darueber:
        teile.append(f"über {wert(darueber)} ist {darueber.neuer_sieger.lieferant} günstiger")
    if not teile:
        return "kein Wechsel im sinnvollen Bereich"
    return ", ".join(teile)


def stabilitaet(kalkulationen, kurs: float, frachtfaktor: float) -> str | None:
    """Wie weit dürfen Kurs und Fracht sich bewegen, bevor die Empfehlung kippt?"""
    beste = kalk.guenstigste(kalkulationen)
    if len(beste) != 1:
        return None
    alle, menge = [k.angebot for k in kalkulationen], beste[0].menge
    bedingungen = []
    for name, jetzt, (darunter, darueber) in [
        ("der Wechselkurs", kurs, kalk.kipppunkte_kurs(alle, menge, kurs, frachtfaktor)),
        ("der Frachtfaktor", frachtfaktor, kalk.kipppunkte_fracht(alle, menge, kurs, frachtfaktor)),
    ]:
        unten, oben = (p and f.kipppunkt(p.wert, jetzt) for p in (darunter, darueber))
        if unten and oben:
            bedingungen.append(f"{name} zwischen rund {unten} und {oben}")
        elif unten or oben:
            bedingungen.append(f"{name} über rund {unten}" if unten else f"{name} unter rund {oben}")
    sieger = beste[0].angebot.lieferant
    if not bedingungen:
        return f"{sieger} bleibt bei jedem sinnvollen Wechselkurs und jeder Frachthöhe am günstigsten."
    return f"{sieger} bleibt am günstigsten, solange {' und '.join(bedingungen)} liegt."


def bereiche_titel(bereiche: list[kalk.Mengenbereich]) -> str:
    """Überschrift für das Mengendiagramm: Was gilt bei großen Mengen?"""
    letzter, mit_sieger = bereiche[-1], [b.sieger for b in bereiche if b.sieger]
    if not letzter.sieger:
        return "Für diesen Artikel gibt es keinen lieferbaren Anbieter"
    if len(letzter.sieger) > 1:
        return f"Ab {f.zahl(letzter.von)} Stück sind {namen(letzter.sieger)} gleich günstig"
    if len(mit_sieger) > len(set(mit_sieger)):  # Durch Staffelpreise kommt ein Lieferant mehrmals vorn an.
        return (f"Der günstigste Lieferant wechselt {len(mit_sieger) - 1}-mal, "
                f"ab {f.zahl(letzter.von)} Stück ist es {letzter.sieger[0].lieferant}")
    return f"Ab {f.zahl(letzter.von)} Stück ist {letzter.sieger[0].lieferant} am günstigsten"


def kostenaufbau_titel(kalkulationen: list[kalk.Kalkulation]) -> str:
    """Bei wem kommt am meisten zum reinen Warenpreis dazu?"""
    def nebenkosten(k):
        return 1 - kalk.kostenanteile_je_stueck(k)["Ware nach Skonto"] / k.einstandspreis

    hoechster = max(kalkulationen, key=nebenkosten)
    if nebenkosten(hoechster) < 0.0005:
        return "Der Einstandspreis besteht nur aus dem Warenpreis"
    return (f"Bei {hoechster.angebot.lieferant} sind {f.prozent(nebenkosten(hoechster), 0)} "
            f"des Einstandspreises Nebenkosten")


def artikel_ueberblick(sieger: list[list[kalk.Kalkulation]]) -> str:
    """Kurze Überschrift: Gibt es einen Lieferanten, der überall vorn liegt? Je Artikel eine Liste."""
    if not any(sieger):
        return "Bei dieser Menge kann kein Lieferant liefern."
    zaehler = Counter(beste[0].angebot.lieferant for beste in sieger if len(beste) == 1)
    if len(sieger) == 1 and zaehler:
        return f"{next(iter(zaehler))} ist am günstigsten."
    vorn = zaehler.most_common(2)
    if vorn and vorn[0][1] == len(sieger):
        return f"{vorn[0][0]} ist bei allen {len(sieger)} Artikeln am günstigsten."
    if len(vorn) == 1 or (vorn and vorn[0][1] > vorn[1][1]):
        return f"{vorn[0][0]} ist bei {vorn[0][1]} von {len(sieger)} Artikeln am günstigsten."
    return "Kein Lieferant ist bei allen Artikeln am günstigsten."


def risiken(
    kalkulationen: list[kalk.Kalkulation], verzug: pd.DataFrame, reklamation: pd.DataFrame,
    volumen: pd.DataFrame, kurs: float, frachtfaktor: float,
) -> list[str]:
    """Worauf man bei der Empfehlung achten sollte. Die Auswertungen gelten nur für diesen Artikel."""
    reihe = kalk.rangfolge(kalkulationen)
    if not reihe:
        return []
    sieger, angebot = reihe[0], reihe[0].angebot
    alle, menge = [k.angebot for k in kalkulationen], sieger.menge
    liste = []

    if len(reihe) > 1:
        abstand = kalk.abstand_in_prozent(sieger.einstandspreis, reihe[1].einstandspreis)
        if abstand < 0.02:
            liste.append(f"Knapper Vorsprung: nur {f.prozent(abstand)} vor {reihe[1].angebot.lieferant}.")
    for name, groesse, jetzt, punkte in [
        ("Wechselkurs", "kurs", kurs, kalk.kipppunkte_kurs(alle, menge, kurs, frachtfaktor)),
        ("Fracht", "fracht", frachtfaktor, kalk.kipppunkte_fracht(alle, menge, kurs, frachtfaktor)),
    ]:
        if any(punkte):
            heute = f.kurs(kurs) if groesse == "kurs" else f"× {f.zahl(frachtfaktor, 1)}"
            liste.append(f"{name} (jetzt {heute}): {kipppunkt_text(groesse, jetzt, *punkte)}.")

    mehr = mehr_bestellen_text(alle, menge, kurs, frachtfaktor)
    if mehr:
        liste.append(mehr)
    liste.append(f"Lieferzeit: {f.zahl(angebot.lieferzeit_tage)} Tage.")
    bestellungen = volumen.set_index("lieferant_id")["bestellungen"].get(angebot.lieferant_id, 0)
    if bestellungen == 0:
        liste.append(f"Bei {angebot.lieferant} wurde dieser Artikel noch nie bestellt.")
    else:
        tage = verzug.set_index("lieferant_id")["verzug_durchschnitt"][angebot.lieferant_id]
        quote = reklamation.set_index("lieferant_id")["reklamationsquote"][angebot.lieferant_id]
        liste.append(
            f"Erfahrung mit diesem Artikel ({f.anzahl(bestellungen, 'Bestellung', 'Bestellungen')}): im Schnitt "
            f"{f.zahl(tage, 1)} Tage Verzug, {f.prozent(quote)} der Stücke reklamiert."
        )
    if sieger.einfuhrumsatzsteuer > 0:
        liste.append(f"Liquidität: {f.euro(sieger.einfuhrumsatzsteuer)} Einfuhrumsatzsteuer sind "
                     f"bis zum Vorsteuerabzug gebunden.")
    return liste


# ------------------------------------------------------------ Bestellhistorie

def konzentration(volumen: pd.DataFrame, gefiltert: bool = False) -> str | None:
    """Vergleicht den Anteil am Volumen mit dem Anteil an den Bestellungen.

    gefiltert: Die Anteile gelten nur innerhalb der Auswahl, das muss im Satz stehen.
    """
    if len(volumen) < 2:
        return None
    erster = volumen.sort_values("volumen_eur", ascending=False).iloc[0]
    verbindung = "aber nur für" if erster["anteil_bestellungen"] < erster["anteil_volumen"] - 0.1 else "und für"
    anfang = "In dieser Auswahl steht " + erster["lieferant"] if gefiltert else erster["lieferant"] + " steht"
    return (f"{anfang} für {f.prozent(erster['anteil_volumen'], 0)} des Einkaufsvolumens, "
            f"{verbindung} {f.prozent(erster['anteil_bestellungen'], 0)} der Bestellungen.")


def zuverlaessigkeit(verzug: pd.DataFrame, reklamation: pd.DataFrame) -> str | None:
    """Wer liefert am unpünktlichsten, wer wird am häufigsten reklamiert?"""
    if len(verzug) < 2:
        return None
    spaet = verzug.sort_values("verzug_durchschnitt", ascending=False).iloc[0]
    mangel = reklamation.sort_values("reklamationsquote", ascending=False).iloc[0]
    tage, quote = f.zahl(spaet["verzug_durchschnitt"], 1), f.prozent(mangel["reklamationsquote"])
    if spaet["verzug_durchschnitt"] == 0 and mangel["reklamationsquote"] == 0:
        return "Alle Lieferungen waren pünktlich und ohne Reklamation."
    if spaet["lieferant_id"] == mangel["lieferant_id"]:
        return (f"{spaet['lieferant']} liefert am unpünktlichsten (im Schnitt {tage} Tage Verzug) "
                f"und hat mit {quote} auch die höchste Reklamationsquote.")
    return (f"Am unpünktlichsten liefert {spaet['lieferant']} (im Schnitt {tage} Tage Verzug), "
            f"die höchste Reklamationsquote hat {mangel['lieferant']} ({quote}).")


def spitzenreiter(daten: pd.DataFrame, spalte: str, aussage: str, sonst: str) -> str:
    """'X liefert am unpünktlichsten'. sonst: Text, wenn alle Werte 0 sind."""
    if daten[spalte].max() == 0:
        return sonst
    if len(daten) == 1:
        return "Zuverlässigkeit" if spalte == "verzug_durchschnitt" else "Qualität"
    return f"{daten.loc[daten[spalte].idxmax(), 'lieferant']} {aussage}"


def staerkster_monat(monatlich: pd.DataFrame) -> str | None:
    summen = monatlich.groupby("monat")["volumen_eur"].sum()
    if len(summen) < 2:
        return None
    return (f"Der stärkste Monat war {f.monat(summen.idxmax(), lang=True)} mit {f.euro(summen.max(), 0)}, "
            f"das sind {f.prozent(summen.max() / summen.sum(), 0)} des Volumens.")


@dataclass(frozen=True)
class Einsparung:
    """Vergleich der Bestellhistorie mit dem jeweils günstigsten heutigen Angebot."""
    geprueft: int       # Bestellungen, für die es heute ein Angebot des Lieferanten gibt
    teurer: int         # davon: ein anderer wäre günstiger gewesen
    betrag: float       # Summe der Differenzen in Euro


def einsparpotenzial(
    bestellungen: pd.DataFrame, angebote: dict[str, list[kalk.Angebot]],
    kurs: float, frachtfaktor: float,
) -> Einsparung:
    """Was hätte dieselbe Bestellung beim günstigsten Lieferanten gekostet?

    Beide Seiten werden mit den heutigen Angeboten gerechnet, damit der Vergleich fair ist.
    """
    geprueft, teurer, betrag = 0, 0, 0.0
    # Wer bei welcher Menge der Günstigste ist, steht einmal je Artikel fest. Das spart bei vielen
    # Bestellungen und Lieferanten die meiste Rechenzeit.
    bereiche = {i: kalk.mengenbereiche(liste, kurs, frachtfaktor) for i, liste in angebote.items()}
    je_paar = {(i, a.lieferant_id): a for i, liste in angebote.items() for a in liste}
    for b in bestellungen.itertuples():
        menge, eigenes = int(b.menge), je_paar.get((b.artikel_id, b.lieferant_id))
        if eigenes is None:
            continue
        stelle = bisect_right(bereiche[b.artikel_id], menge, key=lambda bereich: bereich.von) - 1
        sieger = bereiche[b.artikel_id][stelle].sieger
        if not sieger:
            continue
        geprueft += 1
        eigene, beste = (kalk.kalkuliere(a, menge, kurs, frachtfaktor) for a in (eigenes, sieger[0]))
        differenz = eigene.gesamtkosten - beste.gesamtkosten
        if differenz > 0.005:
            teurer += 1
            betrag += differenz
    return Einsparung(geprueft, teurer, betrag)


def einsparung_titel(e: Einsparung) -> str | None:
    """Überschrift der Übersicht. None, wenn es nichts zu sparen gibt."""
    if round(e.betrag) < 1:
        return None
    return f"Mögliche Einsparung nach heutigen Angeboten: {f.euro(e.betrag, 0)}."


def einsparung_text(e: Einsparung) -> str | None:
    if e.geprueft == 0:
        return None
    if e.teurer == 0:
        return "Alle Bestellungen gingen an den Lieferanten, der nach heutigen Angeboten der günstigste ist."
    return (f"Bei {f.zahl(e.teurer)} von {f.anzahl(e.geprueft, 'Bestellung', 'Bestellungen')} wäre nach heutigen "
            f"Angeboten ein anderer Lieferant günstiger gewesen, zusammen um {f.euro(e.betrag, 0)}.")


# ---------------------------------------------------------------- Einführung

def preisfalle_text(artikel: str, reihe: list[kalk.Kalkulation], billigste: kalk.Kalkulation) -> str:
    """Das Beispiel der Einführung: niedrigster Angebotspreis, aber nicht der günstigste Einkauf."""
    vergleich = ("mehr als bei jedem anderen Lieferanten" if billigste is reihe[-1]
                 else f"mehr als bei {reihe[0].angebot.lieferant}")
    return (
        f"{artikel}: {billigste.angebot.lieferant} hat mit {angebotspreis(billigste)} den niedrigsten Angebotspreis. "
        f"Mit Fracht, Zoll und Abwicklung kostet ein Stück im Lager aber {f.euro(billigste.einstandspreis)}, {vergleich}. "
        f"Am günstigsten ist {reihe[0].angebot.lieferant} mit {f.euro(reihe[0].einstandspreis)}."
    )


# ------------------------------------------------------ Optimale Bestellmenge

def bestellmenge_titel(plaene: list[Jahresplan]) -> str:
    """plaene: das Optimum je Lieferant, der günstigste zuerst."""
    bester = plaene[0]
    satz = (f"Am günstigsten im Jahr: je Bestellung {f.zahl(bester.menge)} Stück bei "
            f"{bester.kalkulation.angebot.lieferant}, zusammen {f.euro(bester.jahreskosten)}")
    if len(plaene) == 1:
        return f"{satz}."
    abstand = plaene[1].jahreskosten - bester.jahreskosten
    zweiter = plaene[1].kalkulation.angebot.lieferant
    vergleich = f"{f.euro(abstand)} weniger als" if abstand >= 0.005 else "genauso viel wie"
    return f"{satz}, {vergleich} bei {zweiter}."


def vorrat_hinweis(plaene: list[Jahresplan]) -> str | None:
    """Ruhiger Hinweis, wenn eine optimale Bestellung sehr lange reicht."""
    lange = [p for p in plaene if p.reichweite > bestellmenge.LANGE_REICHWEITE]
    if not lange:
        return None
    wer = _und([f"{p.kalkulation.angebot.lieferant} ({f.zahl(p.reichweite, 1)} Monate)" for p in lange[:3]])
    weitere = f" und {f.anzahl(len(lange) - 3, 'weiterem Lieferanten', 'weiteren Lieferanten')}" if len(lange) > 3 else ""
    return (f"Mehr als {bestellmenge.LANGE_REICHWEITE} Monate Vorrat bei {wer}{weitere}. Das braucht Lagerplatz, und "
            "die Ware kann veralten oder liegen bleiben, wenn die Nachfrage sinkt. Diese Risiken stecken nicht in den Kosten.")


def vorrat_ausschluss(angebote: list[kalk.Angebot], grenze: int, monate: float | None) -> str:
    """Warum diese Lieferanten bei der optimalen Bestellmenge fehlen."""
    erlaubt = (f"der Jahresbedarf ist nur {f.zahl(grenze)} Stück" if monate is None else
               f"für {f.zahl(monate, 1).removesuffix(',0')} Monate Vorrat sind höchstens {f.zahl(grenze)} Stück erlaubt")
    return (f"Nicht möglich, denn {erlaubt}: "
            + ", ".join(f"{a.lieferant} (Mindestmenge {f.zahl(a.mindestmenge)})" for a in angebote) + ".")


BESTELLMENGE_REGEL = [
    "Kosten im Jahr = Jahresbedarf / Menge × (Gesamtkosten einer Bestellung + interne Bestellkosten) "
    "+ Menge / 2 × Einstandspreis × Lagerkostensatz.",
    "Im Lager liegt im Durchschnitt die halbe Bestellung, denn der Bestand sinkt gleichmäßig von der vollen Menge auf null.",
    "Die Andler-Formel liefert den Tiefpunkt der Kurve. Weil Staffelpreise Sprünge erzeugen, werden zusätzlich die "
    "ganzen Zahlen daneben und die Grenzen jeder Preisstufe geprüft.",
    "Erlaubt ist jede Menge von der Mindestmenge bis zum Jahresbedarf. Mit „Höchstens Vorrat für … Monate“ endet sie "
    "bei Jahresbedarf × Monate / 12, abgerundet.",
    "Reichweite in Monaten = Menge / Jahresbedarf × 12.",
]


# ----------------------------------------------------------- Sammelbestellung

def sammel_titel(beste: sammel.Verteilung, einzeln: float, artikel: dict[str, str]) -> str:
    """Die beste Verteilung in einem Satz, mit dem Unterschied zu einzelnen Bestellungen."""
    lieferungen = beste.lieferungen
    if len(lieferungen) == 1:
        wer = f"Alles bei {lieferungen[0].lieferant} bestellen"
    elif sum(len(lf.positionen) for lf in lieferungen) <= 4:
        wer = _und([f"{_und([artikel[p.artikel_id] for p in lf.positionen])} bei {lf.lieferant}"
                    for lf in lieferungen]) + " bestellen"
    else:
        wer = f"Auf {len(lieferungen)} Lieferanten verteilen: {_und([lf.lieferant for lf in lieferungen])}"
    ersparnis = einzeln - beste.gesamtkosten
    vergleich = (f"{f.euro(ersparnis)} weniger als jeder Artikel einzeln" if ersparnis >= 0.005
                 else "genauso viel wie jeder Artikel einzeln")
    return f"{wer}: {f.euro(beste.gesamtkosten)}, {vergleich}."


def sammel_vergleich(
    beste: sammel.Verteilung, summe_einzeln: float, alternativen: list[sammel.AllesBeiEinem]
) -> list[tuple[str, str, str, str]]:
    """Zeilen (Variante, Gesamtkosten, Mehrkosten zur besten Verteilung, lieferant_id oder '')."""
    def mehr(kosten: float) -> str:
        return f.mit_vorzeichen(kosten - beste.gesamtkosten, f.euro)

    zeilen = [("Beste Verteilung", f.euro(beste.gesamtkosten), "–", ""),
              ("Jeder Artikel einzeln", f.euro(summe_einzeln), mehr(summe_einzeln), "")]
    for e in alternativen:
        kosten = e.verteilung and e.verteilung.gesamtkosten
        zeilen.append((f"Alles bei {e.lieferant}", f.euro(kosten) if kosten else "nicht möglich",
                       mehr(kosten) if kosten else "–", e.lieferant_id))
    return zeilen


def sammel_unmoeglich(ergebnis: sammel.AllesBeiEinem, artikel: dict[str, str]) -> str:
    """Warum kann dieser Lieferant nicht alles liefern?"""
    teile = []
    if ergebnis.ohne_angebot:
        teile.append(f"kein Angebot für {_und([artikel[i] for i in ergebnis.ohne_angebot])}")
    if ergebnis.unter_mindestmenge:
        teile.append("Mindestmenge " + _und([f"{f.zahl(m)} bei {artikel[i]}" for i, m in ergebnis.unter_mindestmenge]))
    return "; ".join(teile)


def sammel_zuverlaessigkeit(
    beste: sammel.Verteilung, verzug: pd.DataFrame, reklamation: pd.DataFrame
) -> list[list[str]]:
    """Zeilen (Lieferant, Lieferzeit, Verzug, Reklamationsquote) für jeden Lieferanten der besten Verteilung."""
    tage = verzug.set_index("lieferant_id")["verzug_durchschnitt"]
    quoten = reklamation.set_index("lieferant_id")["reklamationsquote"]
    return [
        [lf.lieferant, f"{f.zahl(lf.positionen[0].angebot.lieferzeit_tage)} Tage",
         *((f"{f.zahl(tage[lf.lieferant_id], 1)} Tage", f.prozent(quoten[lf.lieferant_id]))
           if lf.lieferant_id in tage else ("keine Historie", "keine Historie"))]
        for lf in beste.lieferungen
    ]


SAMMEL_ZUVERLAESSIGKEIT = (
    "Verzug und Reklamationen sind Durchschnitte aus allen bisherigen Bestellungen beim Lieferanten. "
    "Sie ändern die Verteilung nicht, denn verglichen werden nur die Kosten."
)
SAMMEL_REGEL = [
    "Fixe Importfracht sowie Lieferung & Abwicklung zahlen Sie je Lieferant nur einmal, egal wie viele Artikel er liefert.",
    "Die fixe Importfracht wird nach dem Warenwert nach Skonto auf die Artikel verteilt, weil jeder Artikel einen "
    "eigenen Zollsatz hat.",
    "Mindestmenge und Staffelpreis gelten je Artikel, nicht für die Summe.",
    "Geprüft wird jede mögliche Verteilung der Artikel auf die Lieferanten, die die Menge liefern können.",
    "„Jeder Artikel einzeln“ heißt: eine eigene Bestellung je Artikel beim günstigsten Lieferanten, jede mit eigenen Fixkosten.",
]
