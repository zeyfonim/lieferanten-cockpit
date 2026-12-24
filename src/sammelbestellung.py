"""Sammelbestellung: mehrere Artikel zusammen bestellen und Fixkosten nur einmal je Lieferant zahlen.

Nur reine Funktionen, gerechnet wird mit der Bezugskalkulation aus kalkulation.py.
"""

import itertools
import math
from dataclasses import dataclass, replace

from src import kalkulation as kalk

# Mehr Verteilungen rechnen wir nicht durch. Dann gibt es kein Ergebnis statt einer Näherung.
MAX_VARIANTEN = 200_000


@dataclass(frozen=True)
class Position:
    """Ein Artikel der Sammelbestellung mit seinem ursprünglichen Angebot.

    kalkulation enthält nur den Anteil an der fixen Importfracht und keine Lieferung & Abwicklung:
    Die gehört zur ganzen Lieferung."""
    artikel_id: str
    angebot: kalk.Angebot
    kalkulation: kalk.Kalkulation

    @property
    def ware(self) -> float:
        return self.kalkulation.warenwert - self.kalkulation.skonto_abzug


@dataclass(frozen=True)
class Lieferung:
    """Alle Artikel, die zusammen von einem Lieferanten kommen."""
    lieferant_id: str
    lieferant: str
    positionen: tuple[Position, ...]
    abwicklung: float

    @property
    def ware(self) -> float:
        return sum(p.ware for p in self.positionen)

    @property
    def importfracht(self) -> float:
        return sum(p.kalkulation.importfracht for p in self.positionen)

    @property
    def zoll(self) -> float:
        return sum(p.kalkulation.zoll for p in self.positionen)

    @property
    def gesamtkosten(self) -> float:
        return self.ware + self.importfracht + self.zoll + self.abwicklung


@dataclass(frozen=True)
class Verteilung:
    """Welcher Artikel kommt von welchem Lieferanten? gleich_gute: weitere Verteilungen mit denselben Kosten."""
    lieferungen: tuple[Lieferung, ...]
    gleich_gute: int = 0

    @property
    def gesamtkosten(self) -> float:
        return sum(lieferung.gesamtkosten for lieferung in self.lieferungen)


@dataclass(frozen=True)
class AllesBeiEinem:
    """Alle Artikel bei einem Lieferanten. Ist das nicht möglich, ist verteilung None und es fehlt etwas:

    ohne_angebot: diese Artikel bietet er nicht an. unter_mindestmenge: (artikel_id, Mindestmenge).
    """
    lieferant_id: str
    lieferant: str
    verteilung: Verteilung | None
    ohne_angebot: tuple[str, ...] = ()
    unter_mindestmenge: tuple[tuple[str, int], ...] = ()


def _lieferung(angebote: dict[str, kalk.Angebot], mengen: dict[str, int], kurs: float, frachtfaktor: float) -> Lieferung:
    """Rechnet eine Lieferung aus. angebote: {artikel_id: Angebot}, alle vom selben Lieferanten."""
    ware = {}
    for i, a in angebote.items():
        k = kalk.kalkuliere(a, mengen[i], kurs, frachtfaktor)
        ware[i] = k.warenwert - k.skonto_abzug
    erstes = next(iter(angebote.values()))
    positionen = tuple(
        Position(i, a, kalk.kalkuliere(
            replace(a, importfracht_fix=a.importfracht_fix * ware[i] / sum(ware.values()), lieferung_abwicklung_fix=0),
            mengen[i], kurs, frachtfaktor))
        for i, a in angebote.items()
    )
    return Lieferung(erstes.lieferant_id, erstes.lieferant, positionen, erstes.lieferung_abwicklung_fix)


def verteilen(auswahl: dict[str, kalk.Angebot], mengen: dict[str, int], kurs: float, frachtfaktor: float) -> Verteilung:
    """Rechnet eine bestimmte Verteilung aus. auswahl: {artikel_id: gewähltes Angebot}"""
    je_lieferant: dict[str, dict[str, kalk.Angebot]] = {}
    for i, a in auswahl.items():
        je_lieferant.setdefault(a.lieferant_id, {})[i] = a
    return Verteilung(tuple(_lieferung(a, mengen, kurs, frachtfaktor) for a in je_lieferant.values()))


def lieferbare(angebote: dict[str, list[kalk.Angebot]], mengen: dict[str, int]) -> dict[str, list[kalk.Angebot]]:
    """Je Artikel nur die Angebote, deren Mindestmenge erreicht ist."""
    return {i: [a for a in angebote[i] if menge >= a.mindestmenge] for i, menge in mengen.items()}


def anzahl_varianten(angebote: dict[str, list[kalk.Angebot]], mengen: dict[str, int]) -> int:
    """Wie viele Verteilungen sind möglich? 0, wenn ein Artikel von niemandem kommt."""
    return math.prod(len(a) for a in lieferbare(angebote, mengen).values())


def beste_verteilung(
    angebote: dict[str, list[kalk.Angebot]], mengen: dict[str, int], kurs: float, frachtfaktor: float
) -> Verteilung | None:
    """Prüft jede mögliche Verteilung. None, wenn ein Artikel von niemandem kommt.

    Bei gleichen Kosten gewinnt die Verteilung mit weniger Lieferanten.
    """
    anzahl = anzahl_varianten(angebote, mengen)
    if not mengen or anzahl == 0:
        return None
    if anzahl > MAX_VARIANTEN:
        raise ValueError(f"{anzahl} Verteilungen sind zu viele, höchstens {MAX_VARIANTEN} werden geprüft.")

    # Je Angebot einmal rechnen: Kosten ohne Fixes, Ware und Ware × Zollsatz. Die fixe Fracht wird nach
    # Warenwert verteilt, also zählt für ihren Zoll der nach Warenwert gewichtete Zollsatz.
    moeglich, fixe = [], {}
    for i, liste in lieferbare(angebote, mengen).items():
        zeilen = []
        for a in liste:
            k = kalk.kalkuliere(replace(a, importfracht_fix=0, lieferung_abwicklung_fix=0), mengen[i], kurs, frachtfaktor)
            ware = k.warenwert - k.skonto_abzug
            zeilen.append((a.lieferant_id, k.gesamtkosten, ware, 0 if a.ist_eu else ware * a.zollsatz, a))
            fixe[a.lieferant_id] = (0 if a.ist_eu else a.importfracht_fix * frachtfaktor, a.lieferung_abwicklung_fix)
        moeglich.append(zeilen)

    beste, tiefste, lieferanten, gleiche = None, math.inf, 0, 0
    for variante in itertools.product(*moeglich):
        summen: dict[str, list[float]] = {}
        kosten = 0.0
        for lieferant_id, ohne_fixe, ware, ware_mal_zoll, _ in variante:
            kosten += ohne_fixe
            summe = summen.get(lieferant_id)
            if summe is None:
                summen[lieferant_id] = [ware, ware_mal_zoll]
            else:
                summe[0] += ware
                summe[1] += ware_mal_zoll
        for lieferant_id, (ware, ware_mal_zoll) in summen.items():
            fracht, abwicklung = fixe[lieferant_id]
            kosten += fracht * (1 + ware_mal_zoll / ware) + abwicklung
        if kosten < tiefste - 1e-6:
            beste, tiefste, lieferanten, gleiche = variante, kosten, len(summen), 0
        elif kosten <= tiefste + 1e-6:
            gleiche += 1
            if len(summen) < lieferanten:
                beste, lieferanten = variante, len(summen)

    auswahl = {i: zeile[-1] for i, zeile in zip(mengen, beste)}
    return replace(verteilen(auswahl, mengen, kurs, frachtfaktor), gleich_gute=gleiche)


def einzeln(
    angebote: dict[str, list[kalk.Angebot]], mengen: dict[str, int], kurs: float, frachtfaktor: float
) -> dict[str, kalk.Kalkulation] | None:
    """Jeder Artikel für sich beim günstigsten Lieferanten, mit eigenen Fixkosten je Bestellung.

    None, wenn ein Artikel von niemandem kommt."""
    beste = {i: kalk.guenstigste([kalk.kalkuliere(a, menge, kurs, frachtfaktor) for a in angebote[i]])
             for i, menge in mengen.items()}
    return {i: k[0] for i, k in beste.items()} if all(beste.values()) else None


def alles_bei_einem(
    angebote: dict[str, list[kalk.Angebot]], mengen: dict[str, int], kurs: float, frachtfaktor: float
) -> list[AllesBeiEinem]:
    """Je Lieferant: alle Artikel bei ihm. Der günstigste zuerst, unmögliche am Ende."""
    je_lieferant: dict[str, dict[str, kalk.Angebot]] = {}
    for i in mengen:
        for a in angebote[i]:
            je_lieferant.setdefault(a.lieferant_id, {})[i] = a
    ergebnisse = []
    for lieferant_id, eigene in sorted(je_lieferant.items()):
        ohne = tuple(i for i in mengen if i not in eigene)
        unter = tuple((i, a.mindestmenge) for i, a in eigene.items() if mengen[i] < a.mindestmenge)
        verteilung = None if ohne or unter else verteilen(eigene, mengen, kurs, frachtfaktor)
        ergebnisse.append(AllesBeiEinem(lieferant_id, next(iter(eigene.values())).lieferant, verteilung, ohne, unter))
    return sorted(ergebnisse, key=lambda e: e.verteilung.gesamtkosten if e.verteilung else math.inf)
