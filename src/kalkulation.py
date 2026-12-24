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

# Risikobereinigter Preis: Zinssatz pro Jahr für das Geld, das während der Lieferzeit gebunden ist
STANDARD_ZINSSATZ = 0.06
TAGE_IM_JAHR = 365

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
    # Staffelpreise als (ab_menge, preis), aufsteigend. Der Preis gilt für die ganze Bestellung.
    staffeln: tuple[tuple[int, float], ...] = ()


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
    bereiche:  nur in den Mengen aus `bereiche` günstiger, möglich durch Staffelpreise
    """
    status: str
    menge: int | None = None
    bereiche: tuple[tuple[int, int | None], ...] = ()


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
class Mehrmenge:
    """Eine größere Bestellung, die insgesamt weniger kostet als die geplante."""
    groesser: Kalkulation
    geplant: Kalkulation

    @property
    def ersparnis(self) -> float:
        return self.geplant.gesamtkosten - self.groesser.gesamtkosten


@dataclass(frozen=True)
class Nutzwert:
    kalkulation: Kalkulation
    punkte: dict[str, float]
    gesamt: float


@dataclass(frozen=True)
class Entscheidung:
    """Wer ist nach Preis, Risiko und Nutzwert der Beste? Mehrere je Kriterium = Gleichstand.

    kriterien enthält nur, was sich bewerten lässt. favoriten: vorn in allen Kriterien,
    leer = Abwägung nötig.
    """
    kriterien: dict[str, tuple[Kalkulation, ...]]
    favoriten: tuple[Kalkulation, ...]

    def mehrkosten(self, k: Kalkulation) -> float:
        """Was kostet diese Bestellung mehr als beim günstigsten Lieferanten?"""
        return k.gesamtkosten - self.kriterien["preis"][0].gesamtkosten


def gleich(a: float, b: float) -> bool:
    """Unterschiede unter einem Milliardstel Euro sind nur Gleitkomma-Ungenauigkeit."""
    return math.isclose(a, b, abs_tol=1e-9)


# ---------------------------------------------------------- Bezugskalkulation

def gueltige_staffel(angebot: Angebot, menge: int) -> tuple[int, float] | None:
    """Die höchste erreichte Stufe (ab_menge, preis). None = es gilt der Grundpreis."""
    return max((stufe for stufe in angebot.staffeln if stufe[0] <= menge), default=None)


def angebotspreis(angebot: Angebot, menge: int) -> float:
    """Preis je Stück in der Währung des Angebots. Die erreichte Stufe gilt für die ganze Bestellung."""
    stufe = gueltige_staffel(angebot, menge)
    return stufe[1] if stufe else angebot.preis


def preis_in_euro(angebot: Angebot, menge: int, kurs: float) -> float:
    """kurs bedeutet: 1 EUR = kurs USD."""
    if kurs <= 0:
        raise ValueError("Der Wechselkurs muss größer als 0 sein.")
    preis = angebotspreis(angebot, menge)
    return preis / kurs if angebot.waehrung == "USD" else preis


def kalkuliere(angebot: Angebot, menge: int, kurs: float, frachtfaktor: float) -> Kalkulation:
    """Rechnet vom Angebotspreis Schritt für Schritt zum Einstandspreis."""
    if menge <= 0:
        raise ValueError("Die Menge muss größer als 0 sein.")
    if frachtfaktor < 0:
        raise ValueError("Der Frachtfaktor darf nicht negativ sein.")

    preis_eur = preis_in_euro(angebot, menge, kurs)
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


def preisfalle(angebote: dict[str, list[Angebot]], menge: int, kurs: float, frachtfaktor: float
               ) -> tuple[str, list[Kalkulation], Kalkulation] | None:
    """Sucht einen Artikel, bei dem der niedrigste Angebotspreis nicht der günstigste Einkauf ist.

    Rückgabe: (artikel_id, Rangfolge nach Einstandspreis, Kalkulation mit dem niedrigsten Angebotspreis).
    Vorrang hat ein Angebot, das am Ende sogar am teuersten ist, danach der größte Abstand.
    """
    faelle = []
    for artikel_id, liste in angebote.items():
        reihe = rangfolge([kalkuliere(a, menge, kurs, frachtfaktor) for a in liste])
        if not reihe:
            continue
        billigste = min(reihe, key=lambda k: k.preis_eur)
        if not gleich(billigste.einstandspreis, reihe[0].einstandspreis):
            abstand = abstand_in_prozent(reihe[0].einstandspreis, billigste.einstandspreis)
            faelle.append((billigste is reihe[-1], abstand, artikel_id, reihe, billigste))
    return max(faelle, key=lambda x: x[:2])[2:] if faelle else None


def mehr_bestellen(
    angebote: list[Angebot], menge: int, kurs: float, frachtfaktor: float
) -> Mehrmenge | None:
    """Kostet eine größere Bestellung insgesamt weniger als die günstigste bei der geplanten Menge?

    Das kann nur an einer Preisstufe oder an einer Mindestmenge passieren, sonst kostet mehr Ware mehr.
    """
    reihe = rangfolge([kalkuliere(a, menge, kurs, frachtfaktor) for a in angebote])
    if not reihe:
        return None
    groessere = [
        kalkuliere(a, stufe, kurs, frachtfaktor)
        for a in angebote
        for stufe in {a.mindestmenge, *(ab_menge for ab_menge, _ in a.staffeln)}
        if stufe > menge and stufe >= a.mindestmenge
    ]
    beste = min(groessere, key=lambda k: (k.gesamtkosten, k.menge), default=None)
    if beste is None or beste.gesamtkosten > reihe[0].gesamtkosten - 0.005:  # weniger als ein Cent zählt nicht
        return None
    return Mehrmenge(beste, reihe[0])


# ----------------------------------------------------------------- Break-even

def fixe_und_variable_kosten(
    angebot: Angebot, menge: int, kurs: float, frachtfaktor: float
) -> tuple[float, float]:
    """Zerlegt die Kosten in F und v, sodass gilt: Einstandspreis = v + F / Menge.

    menge bestimmt nur die Preisstufe. Innerhalb einer Stufe sind F und v fest.
    """
    ware = preis_in_euro(angebot, menge, kurs) * (1 - angebot.skonto)
    if angebot.ist_eu:
        return angebot.lieferung_abwicklung_fix, ware

    mit_zoll = 1 + angebot.zollsatz
    fix = angebot.importfracht_fix * frachtfaktor * mit_zoll + angebot.lieferung_abwicklung_fix
    variabel = (ware + angebot.importfracht_je_stueck * frachtfaktor) * mit_zoll
    return fix, variabel


def _linien_vergleichen(linie_a: tuple[float, float], linie_b: tuple[float, float]) -> BreakEven:
    """Break-even zweier Preislinien (F, v) ohne Preisstufen."""
    # Differenzen: positiv = a ist bei diesem Kostenteil teurer.
    mehr_fix, mehr_variabel = (0.0 if gleich(a, b) else a - b for a, b in zip(linie_a, linie_b))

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
        return BreakEven("ab_menge", max(schnittmenge, 1))
    # Im Schnittpunkt sind beide gleich teuer, günstiger ist nur die Menge davor.
    letzte_menge = schnittmenge - 1
    return BreakEven("bis_menge", letzte_menge) if letzte_menge >= 1 else BreakEven("nie")


def _abschnitte(a: Angebot, b: Angebot, kurs: float, frachtfaktor: float):
    """Zwischen zwei Preisstufen sind beide Preislinien glatt. Liefert (von, bis, Ergebnis) je Abschnitt."""
    grenzen = sorted({1} | {ab_menge for angebot in (a, b) for ab_menge, _ in angebot.staffeln})
    for von, naechste in zip(grenzen, [*grenzen[1:], None]):
        linien = (fixe_und_variable_kosten(angebot, von, kurs, frachtfaktor) for angebot in (a, b))
        yield von, naechste - 1 if naechste else None, _linien_vergleichen(*linien)


def break_even(
    angebot: Angebot, vergleich: Angebot, kurs: float, frachtfaktor: float
) -> BreakEven:
    """Bei welchen Mengen ist `angebot` günstiger als `vergleich`? Mit Staffelpreisen auch mehrfach."""
    abschnitte = list(_abschnitte(angebot, vergleich, kurs, frachtfaktor))
    if len(abschnitte) == 1:
        return abschnitte[0][2]
    if all(ergebnis.status == "gleich" for _, _, ergebnis in abschnitte):
        return BreakEven("gleich")

    bereiche: list[tuple[int, int | None]] = []
    for von, bis, ergebnis in abschnitte:
        if ergebnis.status in ("nie", "gleich"):
            continue
        if ergebnis.status == "ab_menge":
            von = max(von, ergebnis.menge)
        if ergebnis.status == "bis_menge":
            bis = min(bis or ergebnis.menge, ergebnis.menge)
        if bis is not None and von > bis:
            continue
        if bereiche and bereiche[-1][1] == von - 1:  # schließt direkt an, also ein Bereich
            von = bereiche.pop()[0]
        bereiche.append((von, bis))

    if not bereiche:
        return BreakEven("nie")
    if len(bereiche) == 1:
        von, bis = bereiche[0]
        if bis is None:
            return BreakEven("ab_menge", von) if von > 1 else BreakEven("immer")
        if von == 1:
            return BreakEven("bis_menge", bis)
    return BreakEven("bereiche", bereiche=tuple(bereiche))


def mengenbereiche(
    angebote: list[Angebot], kurs: float, frachtfaktor: float
) -> list[Mengenbereich]:
    """Welcher Lieferant ist bei welcher Menge am günstigsten? Beachtet Mindestmengen und Staffelpreise.

    Der Sieger kann nur an drei Arten von Stellen wechseln: an einer Mindestmenge, an einer
    Preisstufe oder wo sich zwei Preislinien schneiden. Nur dort wird gerechnet.
    """
    startmengen = {1} | {a.mindestmenge for a in angebote}
    startmengen |= {ab_menge for a in angebote for ab_menge, _ in a.staffeln}
    for i, a in enumerate(angebote):
        for b in angebote[i + 1:]:
            for von, bis, ergebnis in _abschnitte(a, b, kurs, frachtfaktor):
                if ergebnis.menge is not None:
                    # Genau im Schnittpunkt sind beide gleich teuer, deshalb auch die Mengen daneben.
                    startmengen |= {m for m in range(ergebnis.menge, ergebnis.menge + 3)
                                    if von <= m <= (bis or m)}

    def sieger_bei(menge: int) -> tuple[Angebot, ...]:
        preise = []
        for a in angebote:
            if menge >= a.mindestmenge:
                fix, var = fixe_und_variable_kosten(a, menge, kurs, frachtfaktor)
                preise.append((fix / menge + var, var, a))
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


# ----------------------------------------------- Risiko und Gesamtempfehlung

def risikobereinigter_preis(k: Kalkulation, reklamationsquote: float, zinssatz: float) -> float:
    """Einstandspreis plus Zuschläge für erwartete Reklamationen und gebundenes Geld."""
    return k.einstandspreis * (
        1 + reklamationsquote + zinssatz * k.angebot.lieferzeit_tage / TAGE_IM_JAHR
    )


def risikopreise(
    kalkulationen: list[Kalkulation], quoten: dict[str, float], zinssatz: float
) -> dict[str, float]:
    """Risikobereinigter Preis je lieferant_id. Lieferanten ohne Bestellhistorie fehlen."""
    return {
        k.angebot.lieferant_id: risikobereinigter_preis(k, quoten[k.angebot.lieferant_id], zinssatz)
        for k in kalkulationen if k.angebot.lieferant_id in quoten
    }


def qualitaetspunkte(reklamationsquote: float) -> float:
    """Vorschlag aus der Historie: 10 Punkte, minus 2 je Prozentpunkt Reklamationen."""
    return max(0.0, MAX_PUNKTE - 2 * reklamationsquote * 100)


def entscheidung(
    kalkulationen: list[Kalkulation], risiko: dict[str, float], nutzwerte: list[Nutzwert]
) -> Entscheidung | None:
    """Führt Preis, Risiko und Nutzwert zu einer Empfehlung zusammen. None: niemand liefert.

    Klar ist sie, wenn derselbe Lieferant in allen bewertbaren Kriterien vorn liegt.
    """
    def beste(werte: list[tuple[float, Kalkulation]]) -> tuple[Kalkulation, ...]:
        """Alle mit dem niedrigsten Wert."""
        tiefster = min(wert for wert, _ in werte)
        return tuple(k for wert, k in werte if gleich(wert, tiefster))

    lieferbare = rangfolge(kalkulationen)
    if not lieferbare:
        return None
    kriterien = {"preis": tuple(guenstigste(kalkulationen))}
    mit_historie = [(risiko[k.angebot.lieferant_id], k) for k in lieferbare if k.angebot.lieferant_id in risiko]
    if mit_historie:
        kriterien["risiko"] = beste(mit_historie)
    if nutzwerte:
        kriterien["nutzwert"] = beste([(-n.gesamt, n.kalkulation) for n in nutzwerte])
    favoriten = tuple(k for k in kriterien["preis"] if all(k in vorn for vorn in kriterien.values()))
    return Entscheidung(kriterien, favoriten)
