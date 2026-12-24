"""Optimale Bestellmenge: Wie groß sollte eine Bestellung sein, damit das Jahr am wenigsten kostet?

Wenige große Bestellungen sparen Fixkosten, binden aber Geld im Lager. Nur reine Funktionen.
"""

import math
from dataclasses import dataclass

from src import kalkulation as kalk

STANDARD_LAGERSATZ = 0.10
STANDARD_BESTELLKOSTEN = 25.0
LANGE_REICHWEITE = 6  # Monate; darüber weist die Seite auf Lager und Risiko hin


@dataclass(frozen=True)
class Jahresplan:
    """Was der Einkauf eines Jahres kostet, wenn jede Bestellung `menge` Stück hat."""
    kalkulation: kalk.Kalkulation
    jahresbedarf: int
    einkauf: float
    bestellkosten: float
    lagerkosten: float

    @property
    def menge(self) -> int:
        return self.kalkulation.menge

    @property
    def bestellungen(self) -> float:
        """Im Durchschnitt pro Jahr, daher auch 1,3 möglich."""
        return self.jahresbedarf / self.menge

    @property
    def reichweite(self) -> float:
        """Für so viele Monate reicht eine Bestellung bei gleichmäßigem Verbrauch."""
        return 12 * self.menge / self.jahresbedarf

    @property
    def jahreskosten(self) -> float:
        return self.einkauf + self.bestellkosten + self.lagerkosten


def jahresplan(
    angebot: kalk.Angebot, menge: int, jahresbedarf: int, kurs: float, frachtfaktor: float,
    lagersatz: float, bestellkosten: float,
) -> Jahresplan:
    """Im Lager liegt im Durchschnitt die halbe Bestellung, bewertet mit dem Einstandspreis."""
    k = kalk.kalkuliere(angebot, menge, kurs, frachtfaktor)
    anzahl = jahresbedarf / menge
    return Jahresplan(k, jahresbedarf, anzahl * k.gesamtkosten, anzahl * bestellkosten,
                      menge / 2 * k.einstandspreis * lagersatz)


def hoechstmenge(jahresbedarf: int, monate: float | None) -> int:
    """Größte erlaubte Bestellung: der Bedarf dieser Monate, abgerundet. None: der ganze Jahresbedarf."""
    if monate is None:
        return jahresbedarf
    # Erst runden, sonst wird aus 4.100 wegen der Kommazahl 4.099,999... und damit 4.099.
    return min(jahresbedarf, math.floor(round(jahresbedarf * monate / 12, 6)))


def optimale_bestellmenge(
    angebot: kalk.Angebot, jahresbedarf: int, kurs: float, frachtfaktor: float,
    lagersatz: float = STANDARD_LAGERSATZ, bestellkosten: float = STANDARD_BESTELLKOSTEN,
    hoechstens_monate: float | None = None,
) -> Jahresplan | None:
    """Beste ganze Menge von der Mindestmenge bis zur Höchstmenge. None: Die Mindestmenge ist höher.

    Innerhalb einer Preisstufe sind die Jahreskosten eine Kurve mit genau einem Tiefpunkt. Ihn liefert die
    Andler-Formel √(2 × Jahresbedarf × Fixkosten / (Stückkosten × Lagersatz)). Das Optimum liegt also direkt
    neben diesem Wert oder am Rand der Stufe, mehr Mengen müssen wir nicht prüfen.
    """
    grenze = hoechstmenge(jahresbedarf, hoechstens_monate)
    if grenze < angebot.mindestmenge:
        return None
    stufen = [ab for ab, _ in angebot.staffeln if angebot.mindestmenge < ab <= grenze]
    kandidaten = set()
    for von, bis in zip([angebot.mindestmenge, *stufen], [*(ab - 1 for ab in stufen), grenze]):
        kandidaten |= {von, bis}
        fix, variabel = kalk.fixe_und_variable_kosten(angebot, von, kurs, frachtfaktor)
        if variabel * lagersatz > 0:
            andler = math.sqrt(2 * jahresbedarf * (fix + bestellkosten) / (variabel * lagersatz))
            kandidaten |= {m for m in (math.floor(andler), math.ceil(andler)) if von <= m <= bis}
    plaene = [jahresplan(angebot, m, jahresbedarf, kurs, frachtfaktor, lagersatz, bestellkosten)
              for m in sorted(kandidaten)]
    return min(plaene, key=lambda p: p.jahreskosten)
