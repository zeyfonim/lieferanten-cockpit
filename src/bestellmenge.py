"""Optimale Bestellmenge: Wie groß sollte eine Bestellung sein, damit das Jahr am wenigsten kostet?

Wenige große Bestellungen sparen Fixkosten, binden aber Geld im Lager. Nur reine Funktionen.
"""

import math
from dataclasses import dataclass

from src import kalkulation as kalk

STANDARD_LAGERSATZ = 0.10
STANDARD_BESTELLKOSTEN = 25.0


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


def optimale_bestellmenge(
    angebot: kalk.Angebot, jahresbedarf: int, kurs: float, frachtfaktor: float,
    lagersatz: float = STANDARD_LAGERSATZ, bestellkosten: float = STANDARD_BESTELLKOSTEN,
) -> Jahresplan | None:
    """Beste ganze Menge von der Mindestmenge bis zum Jahresbedarf. None: Die Mindestmenge ist höher.

    Innerhalb einer Preisstufe sind die Jahreskosten eine Kurve mit genau einem Tiefpunkt. Ihn liefert die
    Andler-Formel √(2 × Jahresbedarf × Fixkosten / (Stückkosten × Lagersatz)). Das Optimum liegt also direkt
    neben diesem Wert oder am Rand der Stufe, mehr Mengen müssen wir nicht prüfen.
    """
    if jahresbedarf < angebot.mindestmenge:
        return None
    stufen = [ab for ab, _ in angebot.staffeln if angebot.mindestmenge < ab <= jahresbedarf]
    kandidaten = set()
    for von, bis in zip([angebot.mindestmenge, *stufen], [*(ab - 1 for ab in stufen), jahresbedarf]):
        kandidaten |= {von, bis}
        fix, variabel = kalk.fixe_und_variable_kosten(angebot, von, kurs, frachtfaktor)
        if variabel * lagersatz > 0:
            andler = math.sqrt(2 * jahresbedarf * (fix + bestellkosten) / (variabel * lagersatz))
            kandidaten |= {m for m in (math.floor(andler), math.ceil(andler)) if von <= m <= bis}
    plaene = [jahresplan(angebot, m, jahresbedarf, kurs, frachtfaktor, lagersatz, bestellkosten)
              for m in sorted(kandidaten)]
    return min(plaene, key=lambda p: p.jahreskosten)
