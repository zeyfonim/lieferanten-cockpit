"""Aussagen in Sätzen: Empfehlung, Risiken und Auffälligkeiten. Alles aus den Daten berechnet."""

from dataclasses import dataclass

import pandas as pd

from src import format_de as f
from src import kalkulation as kalk


def _und(liste: list[str]) -> str:
    """'A', 'A und B' oder 'A, B und C'"""
    return " und ".join([", ".join(liste[:-1]), liste[-1]] if len(liste) > 1 else liste)


def namen(angebote) -> str:
    return _und([a.lieferant for a in angebote])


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


def nutzwert_hinweis(kalkulationen, nutzwerte) -> str | None:
    """Sagt, ob Preis und Nutzwert denselben Lieferanten nennen."""
    bester = kalk.bester_nutzwert(nutzwerte)
    if bester is None:
        return None
    name, punkte = bester.kalkulation.angebot.lieferant, f.zahl(bester.gesamt, 2)
    beste_ids = {k.angebot.lieferant_id for k in kalk.guenstigste(kalkulationen)}
    if bester.kalkulation.angebot.lieferant_id in beste_ids:
        return f"{name} hat auch den höchsten Nutzwert: {punkte} von 10 Punkten."
    return (f"Preis und Nutzwert führen zu verschiedenen Ergebnissen. Den höchsten Nutzwert hat {name} "
            f"mit {punkte} von 10 Punkten, weil dort auch Lieferzeit, Qualität und Risiko zählen.")


def mindestmenge_hinweise(kalkulationen: list[kalk.Kalkulation]) -> list[str]:
    """Lieferanten, die günstiger wären, aber diese Menge nicht liefern."""
    reihe = kalk.rangfolge(kalkulationen)
    if not reihe:
        return []
    return [
        f"{k.angebot.lieferant} wäre rechnerisch günstiger ({f.euro(k.einstandspreis)}), "
        f"liefert aber erst ab {f.zahl(k.angebot.mindestmenge)} Stück."
        for k in kalkulationen
        if not k.lieferbar and k.einstandspreis < reihe[0].einstandspreis
    ]


def bereich_text(bereich: kalk.Mengenbereich) -> str:
    if bereich.bis is None:
        return f"ab {f.zahl(bereich.von)}"
    if bereich.von == bereich.bis:
        return f.zahl(bereich.von)
    return f"{f.zahl(bereich.von)} bis {f.zahl(bereich.bis)}"


def kipppunkt_text(groesse: str, darunter, darueber) -> str:
    """groesse: 'kurs' oder 'fracht'."""
    def wert(punkt):
        return f"{f.zahl(punkt.wert, 4)} USD je EUR" if groesse == "kurs" else f"× {f.zahl(punkt.wert, 4)}"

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
    for name, (darunter, darueber) in [
        ("der Wechselkurs", kalk.kipppunkte_kurs(alle, menge, kurs, frachtfaktor)),
        ("der Frachtfaktor", kalk.kipppunkte_fracht(alle, menge, kurs, frachtfaktor)),
    ]:
        if darunter and darueber:
            bedingungen.append(f"{name} zwischen {f.zahl(darunter.wert, 4)} und {f.zahl(darueber.wert, 4)}")
        elif darunter or darueber:
            punkt = darunter or darueber
            bedingungen.append(f"{name} {'über' if darunter else 'unter'} {f.zahl(punkt.wert, 4)}")
    sieger = beste[0].angebot.lieferant
    if not bedingungen:
        return f"{sieger} bleibt bei jedem sinnvollen Wechselkurs und jeder Frachthöhe am günstigsten."
    return f"{sieger} bleibt am günstigsten, solange {' und '.join(bedingungen)} liegt."


def bereiche_titel(bereiche: list[kalk.Mengenbereich]) -> str:
    """Überschrift für das Mengendiagramm: Was gilt bei großen Mengen?"""
    letzter = bereiche[-1]
    if not letzter.sieger:
        return "Für diesen Artikel gibt es keinen lieferbaren Anbieter"
    if len(letzter.sieger) > 1:
        return f"Ab {f.zahl(letzter.von)} Stück sind {namen(letzter.sieger)} gleich günstig"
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


def artikel_ueberblick(menge: int, sieger: dict[str, list[kalk.Kalkulation]]) -> str:
    """Wer liegt bei wie vielen Artikeln vorn? sieger: Artikelname -> günstigste Kalkulationen."""
    mengentext = f"Bei {f.zahl(menge)} Stück"
    fuehrend: dict[str, list[str]] = {}
    for artikel, beste in sieger.items():
        if len(beste) == 1:
            fuehrend.setdefault(beste[0].angebot.lieferant, []).append(artikel)
    if not fuehrend:
        if any(sieger.values()):
            return f"{mengentext} hat kein Artikel einen eindeutig günstigsten Lieferanten."
        return f"{mengentext} kann kein Lieferant liefern."
    if len(fuehrend) == 1 and len(sieger) > 1 and len(next(iter(fuehrend.values()))) == len(sieger):
        return f"{mengentext} ist {next(iter(fuehrend))} bei allen {len(sieger)} Artikeln am günstigsten."
    reihe = sorted(fuehrend.items(), key=lambda x: -len(x[1]))
    if len(sieger) <= 4:
        teile = [f"{lieferant} bei {_und(artikel)}" for lieferant, artikel in reihe]
    else:
        teile = [f"{lieferant} bei {f.anzahl(len(a), 'Artikel', 'Artikeln')}" for lieferant, a in reihe[:3]]
    return f"{mengentext} ist am günstigsten: {_und(teile)}."


def risiken(
    kalkulationen: list[kalk.Kalkulation], nutzwerte: list[kalk.Nutzwert],
    verzug: pd.DataFrame, reklamation: pd.DataFrame, volumen: pd.DataFrame,
    kurs: float, frachtfaktor: float,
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
    for name, groesse, punkte in [
        ("Wechselkurs", "kurs", kalk.kipppunkte_kurs(alle, menge, kurs, frachtfaktor)),
        ("Fracht", "fracht", kalk.kipppunkte_fracht(alle, menge, kurs, frachtfaktor)),
    ]:
        if any(punkte):
            heute = f.kurs(kurs) if groesse == "kurs" else f"× {f.zahl(frachtfaktor, 1)}"
            liste.append(f"{name} (jetzt {heute}): {kipppunkt_text(groesse, *punkte)}.")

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
    bester = kalk.bester_nutzwert(nutzwerte) if nutzwerte else None
    if bester and bester.kalkulation.angebot.lieferant_id != angebot.lieferant_id:
        liste.append(f"Nach Nutzwert liegt {bester.kalkulation.angebot.lieferant} vorn "
                     f"({f.zahl(bester.gesamt, 2)} von 10 Punkten).")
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
    for b in bestellungen.itertuples():
        kalkulationen = [
            kalk.kalkuliere(a, int(b.menge), kurs, frachtfaktor) for a in angebote.get(b.artikel_id, [])
        ]
        eigene = [k for k in kalkulationen if k.angebot.lieferant_id == b.lieferant_id]
        reihe = kalk.rangfolge(kalkulationen)
        if not eigene or not reihe:
            continue
        geprueft += 1
        differenz = eigene[0].gesamtkosten - reihe[0].gesamtkosten
        if differenz > 0.005:
            teurer += 1
            betrag += differenz
    return Einsparung(geprueft, teurer, betrag)


def einsparung_text(e: Einsparung) -> str | None:
    if e.geprueft == 0:
        return None
    if e.teurer == 0:
        return "Alle Bestellungen gingen an den Lieferanten, der nach heutigen Angeboten der günstigste ist."
    return (f"Bei {f.zahl(e.teurer)} von {f.anzahl(e.geprueft, 'Bestellung', 'Bestellungen')} wäre nach heutigen "
            f"Angeboten ein anderer Lieferant günstiger gewesen, zusammen um {f.euro(e.betrag, 0)}.")
