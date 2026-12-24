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

# Erlaubte Eingaben; Kipppunkte außerhalb davon sind ohne praktische Bedeutung
KURS_GRENZEN = (0.1, 10.0)
FRACHT_GRENZEN = (0.0, 5.0)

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
class Mengenbereich:
    """Von `von` bis `bis` Stück ist `sieger` am günstigsten. bis=None: nach oben offen.

    sieger ist leer, wenn niemand liefern kann, und enthält mehrere Angebote bei Gleichstand.
    """
    von: int
    bis: int | None
    sieger: tuple[Angebot, ...]


@dataclass(frozen=True)
class Kipppunkt:
    """Erreicht die Größe diesen Wert, löst `neuer_sieger` den bisherigen Sieger ab."""
    wert: float
    neuer_sieger: Angebot


@dataclass(frozen=True)
class Nutzwert:
    kalkulation: Kalkulation
    punkte: dict[str, float]
    gesamt: float


def gleich(a: float, b: float) -> bool:
    """Unterschiede unter einem Milliardstel Euro sind nur Gleitkomma-Ungenauigkeit."""
    return math.isclose(a, b, abs_tol=1e-9)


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


def guenstigste(kalkulationen: list[Kalkulation]) -> list[Kalkulation]:
    """Alle lieferbaren Lieferanten mit dem niedrigsten Preis. Mehrere = Gleichstand."""
    reihe = rangfolge(kalkulationen)
    return [k for k in reihe if gleich(k.einstandspreis, reihe[0].einstandspreis)]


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
    mehr_fix = 0.0 if gleich(fix_a, fix_b) else fix_a - fix_b
    mehr_variabel = 0.0 if gleich(variabel_a, variabel_b) else variabel_a - variabel_b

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


def mengenbereiche(
    angebote: list[Angebot], kurs: float, frachtfaktor: float
) -> list[Mengenbereich]:
    """Welcher Lieferant ist bei welcher Menge am günstigsten? Beachtet die Mindestmengen.

    Der Sieger kann nur an zwei Arten von Stellen wechseln: wo eine Mindestmenge
    erreicht wird oder wo sich zwei Preislinien schneiden. Nur dort wird gerechnet.
    """
    kosten = [(a, *fixe_und_variable_kosten(a, kurs, frachtfaktor)) for a in angebote]
    startmengen = {1} | {a.mindestmenge for a in angebote}
    for i, a in enumerate(angebote):
        for b in angebote[i + 1:]:
            for ergebnis in (break_even(a, b, kurs, frachtfaktor), break_even(b, a, kurs, frachtfaktor)):
                if ergebnis.menge is not None:
                    startmengen |= {ergebnis.menge, ergebnis.menge + 1}

    def sieger_bei(menge: int) -> tuple[Angebot, ...]:
        preise = [(fix / menge + var, var, a) for a, fix, var in kosten if menge >= a.mindestmenge]
        if not preise:
            return ()
        tiefster = min(preis for preis, _, _ in preise)
        beste = [(var, a) for preis, var, a in preise if gleich(preis, tiefster)]
        # Gleicher Preis genau im Schnittpunkt: Es zählt, wer ab hier günstiger bleibt.
        tiefste_var = min(var for var, _ in beste)
        return tuple(a for var, a in beste if gleich(var, tiefste_var))

    bereiche: list[Mengenbereich] = []
    for menge in sorted(startmengen):
        sieger = sieger_bei(menge)
        if bereiche and bereiche[-1].sieger == sieger:
            continue
        if bereiche:
            bereiche[-1] = Mengenbereich(bereiche[-1].von, menge - 1, bereiche[-1].sieger)
        bereiche.append(Mengenbereich(menge, None, sieger))
    return bereiche


# ----------------------------------------------------------------- Kipppunkte

def _gerade(preis_bei) -> tuple[float, float]:
    """Achsenabschnitt und Steigung einer Geraden aus zwei Punkten (x = 1 und x = 2)."""
    steigung = preis_bei(2) - preis_bei(1)
    return preis_bei(1) - steigung, steigung


def _schnittstelle(gerade_a: tuple[float, float], gerade_b: tuple[float, float]) -> float | None:
    """x-Wert, bei dem beide Geraden gleich hoch sind. None = parallel."""
    if gleich(gerade_a[1], gerade_b[1]):
        return None
    return (gerade_b[0] - gerade_a[0]) / (gerade_a[1] - gerade_b[1])


def gleichstand_kurs(a: Angebot, b: Angebot, menge: int, frachtfaktor: float) -> float | None:
    """Bei welchem Kurs kosten beide gleich viel? Der Preis ist eine Gerade in x = 1 / Kurs."""
    def gerade(angebot):
        return _gerade(lambda x: kalkuliere(angebot, menge, 1 / x, frachtfaktor).einstandspreis)

    x = _schnittstelle(gerade(a), gerade(b))
    return 1 / x if x is not None and x > 0 else None


def gleichstand_fracht(a: Angebot, b: Angebot, menge: int, kurs: float) -> float | None:
    """Bei welchem Frachtfaktor kosten beide gleich viel?"""
    def gerade(angebot):
        return _gerade(lambda x: kalkuliere(angebot, menge, kurs, x).einstandspreis)

    x = _schnittstelle(gerade(a), gerade(b))
    return x if x is not None and x >= 0 else None


def _naechste_kipppunkte(
    angebote: list[Angebot], menge: int, kurs: float, frachtfaktor: float,
    aktueller_wert: float, grenzen: tuple[float, float], gleichstand,
) -> tuple[Kipppunkt | None, Kipppunkt | None]:
    """Nächster Wechsel (darunter, darüber). gleichstand(a, b) liefert den Schnittwert."""
    reihe = rangfolge([kalkuliere(a, menge, kurs, frachtfaktor) for a in angebote])
    if not reihe:
        return None, None
    sieger = reihe[0].angebot
    punkte = []
    for k in reihe[1:]:
        wert = gleichstand(sieger, k.angebot)
        if wert is not None and grenzen[0] <= wert <= grenzen[1]:
            punkte.append(Kipppunkt(wert, k.angebot))
    darunter = [p for p in punkte if p.wert < aktueller_wert and not gleich(p.wert, aktueller_wert)]
    darueber = [p for p in punkte if p.wert > aktueller_wert and not gleich(p.wert, aktueller_wert)]
    return (
        max(darunter, key=lambda p: p.wert, default=None),
        min(darueber, key=lambda p: p.wert, default=None),
    )


def kipppunkte_kurs(angebote, menge, kurs, frachtfaktor):
    """Bei welchem Kurs wechselt der günstigste Lieferant? Rückgabe: (darunter, darüber)."""
    return _naechste_kipppunkte(
        angebote, menge, kurs, frachtfaktor, kurs, KURS_GRENZEN,
        lambda a, b: gleichstand_kurs(a, b, menge, frachtfaktor),
    )


def kipppunkte_fracht(angebote, menge, kurs, frachtfaktor):
    """Bei welchem Frachtfaktor wechselt der günstigste Lieferant? Rückgabe: (darunter, darüber)."""
    return _naechste_kipppunkte(
        angebote, menge, kurs, frachtfaktor, frachtfaktor, FRACHT_GRENZEN,
        lambda a, b: gleichstand_fracht(a, b, menge, kurs),
    )


# ------------------------------------------------------------ Nutzwertanalyse

def gewichte_gueltig(gewichte: dict[str, float]) -> bool:
    return math.isclose(sum(gewichte.values()), 1.0, abs_tol=1e-9)


def nutzwertanalyse(
    kalkulationen: list[Kalkulation], gewichte: dict[str, float]
) -> list[Nutzwert]:
    """Bewertet jeden lieferbaren Lieferanten mit 0 bis 10 Punkten, Reihenfolge wie in der Eingabe.

    Wer die Menge nicht liefern kann, bekommt keine Punkte und ist auch kein Maßstab für den Preis.
    """
    if not gewichte_gueltig(gewichte):
        raise ValueError("Die Summe der Gewichte muss 100 % ergeben.")
    lieferbare = [k for k in kalkulationen if k.lieferbar]
    if not lieferbare:
        return []

    bester_preis = min(k.einstandspreis for k in lieferbare)
    ergebnisse = []
    for k in lieferbare:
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
    """Höchster Nutzwert. None, wenn niemand liefern kann."""
    return max(nutzwerte, key=lambda n: n.gesamt, default=None)
