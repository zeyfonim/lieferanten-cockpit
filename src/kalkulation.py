"""Bezugskalkulation, Break-even und Nutzwertanalyse.

Nur reine Funktionen: keine Datenbank, keine Oberfläche, keine Rundung.
Gerundet wird erst bei der Anzeige.
"""

import math
from dataclasses import dataclass

EINFUHRUMSATZSTEUER = 0.19
MAX_PUNKTE = 10

# Basisszenario: Startwerte der App und Vergleichsmaßstab auf der Seite „Szenarien“
BASIS_MENGE = 1000
BASIS_KURS = 1.15
BASIS_FRACHTFAKTOR = 1.0

STANDARD_GEWICHTE = {"preis": 0.50, "lieferzeit": 0.20, "qualitaet": 0.20, "risiko": 0.10}


# ---------------------------------------------------------------- Datentypen

@dataclass(frozen=True)
class Angebot:
    """Ein Angebot mit allen Konditionen (Spalten aus angebote_zum_artikel.sql)."""
    lieferant_id: str
    lieferant: str
    ist_eu: bool
    preis: float
    waehrung: str
    mindestmenge: int
    skonto: float
    importfracht_fix: float
    importfracht_je_stueck: float
    zollsatz: float
    lieferung_abwicklung_fix: float
    lieferzeit_tage: int
    punkte_lieferzeit: float
    punkte_qualitaet: float
    punkte_risiko: float


@dataclass(frozen=True)
class Kalkulation:
    """Ergebnis der Bezugskalkulation mit allen Zwischenschritten in Euro."""
    angebot: Angebot
    menge: int
    preis_eur: float
    warenwert: float
    skonto_abzug: float
    importfracht: float
    zollwert: float
    zoll: float
    lieferung_abwicklung: float
    gesamtkosten: float
    einstandspreis: float
    einfuhrumsatzsteuer: float

    @property
    def lieferbar(self) -> bool:
        """Unter der Mindestmenge darf ein Lieferant nicht empfohlen werden."""
        return self.menge >= self.angebot.mindestmenge


@dataclass(frozen=True)
class BreakEven:
    """Ergebnis des Vergleichs. menge ist nur bei 'ab_menge' und 'bis_menge' gesetzt.

    ab_menge:  ab dieser Menge nicht teurer        bis_menge: bis zu dieser Menge günstiger
    immer:     bei jeder Menge günstiger           nie:       bei keiner Menge günstiger
    gleich:    bei jeder Menge gleich teuer
    """
    status: str
    menge: int | None = None


@dataclass(frozen=True)
class Nutzwert:
    kalkulation: Kalkulation
    punkte: dict[str, float]
    gesamt: float


# ---------------------------------------------------------- Bezugskalkulation

def preis_in_euro(angebot: Angebot, kurs: float) -> float:
    """kurs bedeutet: 1 EUR = kurs USD."""
    if kurs <= 0:
        raise ValueError("Der Wechselkurs muss größer als 0 sein.")
    return angebot.preis / kurs if angebot.waehrung == "USD" else angebot.preis


def kalkuliere(angebot: Angebot, menge: int, kurs: float, frachtfaktor: float) -> Kalkulation:
    """Rechnet vom Angebotspreis Schritt für Schritt zum Einstandspreis."""
    if menge <= 0:
        raise ValueError("Die Menge muss größer als 0 sein.")
    if frachtfaktor < 0:
        raise ValueError("Der Frachtfaktor darf nicht negativ sein.")

    preis_eur = preis_in_euro(angebot, kurs)
    warenwert = preis_eur * menge
    skonto_abzug = warenwert * angebot.skonto

    if angebot.ist_eu:
        importfracht = 0.0
    else:
        importfracht = (
            angebot.importfracht_fix + angebot.importfracht_je_stueck * menge
        ) * frachtfaktor

    zollwert = warenwert - skonto_abzug + importfracht
    zoll = 0.0 if angebot.ist_eu else zollwert * angebot.zollsatz
    gesamtkosten = zollwert + zoll + angebot.lieferung_abwicklung_fix

    # Nur zur Information: Vorsteuer, daher nicht Teil des Einstandspreises.
    einfuhrumsatzsteuer = 0.0 if angebot.ist_eu else gesamtkosten * EINFUHRUMSATZSTEUER

    return Kalkulation(
        angebot=angebot,
        menge=menge,
        preis_eur=preis_eur,
        warenwert=warenwert,
        skonto_abzug=skonto_abzug,
        importfracht=importfracht,
        zollwert=zollwert,
        zoll=zoll,
        lieferung_abwicklung=angebot.lieferung_abwicklung_fix,
        gesamtkosten=gesamtkosten,
        einstandspreis=gesamtkosten / menge,
        einfuhrumsatzsteuer=einfuhrumsatzsteuer,
    )


def kostenanteile_je_stueck(k: Kalkulation) -> dict[str, float]:
    """Zerlegt den Einstandspreis in Bausteine; die Summe ergibt den Einstandspreis."""
    return {
        "Ware nach Skonto": (k.warenwert - k.skonto_abzug) / k.menge,
        "Importfracht": k.importfracht / k.menge,
        "Zoll": k.zoll / k.menge,
        "Lieferung & Abwicklung": k.lieferung_abwicklung / k.menge,
    }


# ----------------------------------------------------------------- Empfehlung

def rangfolge(kalkulationen: list[Kalkulation]) -> list[Kalkulation]:
    """Lieferbare Lieferanten, der günstigste zuerst. Leer, wenn keiner liefern kann."""
    return sorted((k for k in kalkulationen if k.lieferbar), key=lambda k: k.einstandspreis)


def abstand_in_prozent(guenstiger: float, teurer: float) -> float:
    """Um welchen Anteil liegt der günstigere Preis unter dem teureren?"""
    return (teurer - guenstiger) / teurer


# ----------------------------------------------------------------- Break-even

def fixe_und_variable_kosten(
    angebot: Angebot, kurs: float, frachtfaktor: float
) -> tuple[float, float]:
    """Zerlegt die Kosten in F und v, sodass gilt: Einstandspreis = v + F / Menge."""
    ware = preis_in_euro(angebot, kurs) * (1 - angebot.skonto)
    if angebot.ist_eu:
        return angebot.lieferung_abwicklung_fix, ware

    mit_zoll = 1 + angebot.zollsatz
    fix = angebot.importfracht_fix * frachtfaktor * mit_zoll + angebot.lieferung_abwicklung_fix
    variabel = (ware + angebot.importfracht_je_stueck * frachtfaktor) * mit_zoll
    return fix, variabel


def break_even(
    angebot: Angebot, vergleich: Angebot, kurs: float, frachtfaktor: float
) -> BreakEven:
    """Bei welchen Mengen ist `angebot` günstiger als `vergleich`?"""
    fix_a, variabel_a = fixe_und_variable_kosten(angebot, kurs, frachtfaktor)
    fix_b, variabel_b = fixe_und_variable_kosten(vergleich, kurs, frachtfaktor)

    # Differenzen: positiv = `angebot` ist bei diesem Kostenteil teurer.
    # Unterschiede unter einem Milliardstel Euro sind nur Gleitkomma-Ungenauigkeit.
    mehr_fix = 0.0 if math.isclose(fix_a, fix_b, abs_tol=1e-9) else fix_a - fix_b
    mehr_variabel = (
        0.0 if math.isclose(variabel_a, variabel_b, abs_tol=1e-9) else variabel_a - variabel_b
    )

    if mehr_fix == 0 and mehr_variabel == 0:
        return BreakEven("gleich")
    if mehr_fix <= 0 and mehr_variabel <= 0:
        return BreakEven("immer")
    if mehr_fix >= 0 and mehr_variabel >= 0:
        return BreakEven("nie")

    # Ein Kostenteil ist höher, der andere niedriger: Die Linien schneiden sich genau einmal.
    # Winziger Abzug: 1000,0000000001 durch Gleitkomma-Ungenauigkeit soll 1000 bleiben.
    schnittmenge = math.ceil(-mehr_fix / mehr_variabel - 1e-9)
    if mehr_fix > 0:
        return BreakEven("ab_menge", schnittmenge)
    # Im Schnittpunkt sind beide gleich teuer, günstiger ist nur die Menge davor.
    letzte_menge = schnittmenge - 1
    return BreakEven("bis_menge", letzte_menge) if letzte_menge >= 1 else BreakEven("nie")


# ------------------------------------------------------------ Nutzwertanalyse

def gewichte_gueltig(gewichte: dict[str, float]) -> bool:
    return math.isclose(sum(gewichte.values()), 1.0, abs_tol=1e-9)


def nutzwertanalyse(
    kalkulationen: list[Kalkulation], gewichte: dict[str, float]
) -> list[Nutzwert]:
    """Bewertet jeden Lieferanten mit 0 bis 10 Punkten, Reihenfolge wie in der Eingabe."""
    if not gewichte_gueltig(gewichte):
        raise ValueError("Die Summe der Gewichte muss 100 % ergeben.")
    if not kalkulationen:
        return []

    bester_preis = min(k.einstandspreis for k in kalkulationen)
    ergebnisse = []
    for k in kalkulationen:
        punkte = {
            "preis": bester_preis / k.einstandspreis * MAX_PUNKTE,
            "lieferzeit": k.angebot.punkte_lieferzeit,
            "qualitaet": k.angebot.punkte_qualitaet,
            "risiko": k.angebot.punkte_risiko,
        }
        gesamt = sum(punkte[kriterium] * gewichte[kriterium] for kriterium in punkte)
        ergebnisse.append(Nutzwert(k, punkte, gesamt))
    return ergebnisse


def bester_nutzwert(nutzwerte: list[Nutzwert]) -> Nutzwert | None:
    """Höchster Nutzwert unter den lieferbaren Lieferanten."""
    lieferbar = [n for n in nutzwerte if n.kalkulation.lieferbar]
    return max(lieferbar, key=lambda n: n.gesamt) if lieferbar else None
