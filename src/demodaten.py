"""Demodaten: alle Lieferanten, Preise und Zollsätze sind erfunden."""

import random
from datetime import date, timedelta

SEED = 2026
ANZAHL_BESTELLUNGEN = 120

LIEFERANTEN = [
    {
        "lieferant_id": "L1", "name": "Shenzhen Connect", "land": "China", "ist_eu": 0,
        "skonto": 0.0, "importfracht_fix": 450.0, "lieferung_abwicklung_fix": 250.0,
        "lieferzeit_tage": 45, "punkte_lieferzeit": 3, "punkte_qualitaet": 6, "punkte_risiko": 4,
    },
    {
        "lieferant_id": "L2", "name": "KabelPol", "land": "Polen", "ist_eu": 1,
        "skonto": 0.0, "importfracht_fix": 0.0, "lieferung_abwicklung_fix": 120.0,
        "lieferzeit_tage": 7, "punkte_lieferzeit": 8, "punkte_qualitaet": 8, "punkte_risiko": 8,
    },
    {
        "lieferant_id": "L3", "name": "Nordkabel GmbH", "land": "Deutschland", "ist_eu": 1,
        "skonto": 0.02, "importfracht_fix": 0.0, "lieferung_abwicklung_fix": 0.0,
        "lieferzeit_tage": 2, "punkte_lieferzeit": 10, "punkte_qualitaet": 9, "punkte_risiko": 9,
    },
]

ARTIKEL = [
    {"artikel_id": "A1", "name": "USB-C-Kabel 2 m", "zollsatz": 0.04, "importfracht_je_stueck": 0.10},
    {"artikel_id": "A2", "name": "USB-C-Hub 7-in-1", "zollsatz": 0.02, "importfracht_je_stueck": 0.35},
    {"artikel_id": "A3", "name": "Ladegerät 65 W", "zollsatz": 0.03, "importfracht_je_stueck": 0.25},
]

# Preise je Artikel in der Reihenfolge L1 (USD), L2 (EUR), L3 (EUR)
PREISE = {"A1": (2.10, 2.35, 2.70), "A2": (13.80, 14.20, 15.20), "A3": (9.20, 8.90, 9.00)}
WAEHRUNG = {"L1": "USD", "L2": "EUR", "L3": "EUR"}
MINDESTMENGE = {"L1": 500, "L2": 100, "L3": 10}

# Annahmen für die erfundene Bestellhistorie je Lieferant:
# Auswahl der Mengen, maximaler Verzug in Tagen, maximale Reklamationsquote
HISTORIE = {
    "L1": {"mengen": (500, 800, 1000, 1500), "max_verzug": 14, "max_quote": 0.040},
    "L2": {"mengen": (100, 200, 300, 500), "max_verzug": 4, "max_quote": 0.015},
    "L3": {"mengen": (20, 50, 100, 200), "max_verzug": 1, "max_quote": 0.010},
}


def angebote() -> list[dict]:
    zeilen = []
    for artikel_id, preise in PREISE.items():
        for lieferant_id, preis in zip(WAEHRUNG, preise):
            zeilen.append({
                "angebot_id": f"P{len(zeilen) + 1}",
                "lieferant_id": lieferant_id,
                "artikel_id": artikel_id,
                "preis": preis,
                "waehrung": WAEHRUNG[lieferant_id],
                "mindestmenge": MINDESTMENGE[lieferant_id],
            })
    return zeilen


def bestellungen() -> list[dict]:
    """Erzeugt 120 Bestellungen für 2026. Gleicher Seed = immer gleiche Daten."""
    zufall = random.Random(SEED)
    tage = sorted(zufall.randint(0, 350) for _ in range(ANZAHL_BESTELLUNGEN))
    zeilen = []
    for nummer, tag in enumerate(tage, start=1):
        lieferant_id = zufall.choice(["L1", "L2", "L2", "L3", "L3"])
        angebot = zufall.choice([a for a in angebote() if a["lieferant_id"] == lieferant_id])
        annahme = HISTORIE[lieferant_id]
        menge = zufall.choice(annahme["mengen"])
        # Wechselkurs und Preis schwanken in der Historie leicht
        kurs = zufall.uniform(1.10, 1.20) if angebot["waehrung"] == "USD" else 1.0
        preis = angebot["preis"] / kurs * zufall.uniform(0.98, 1.03)
        zeilen.append({
            "bestell_id": f"B{nummer:03d}",
            "bestelldatum": (date(2026, 1, 1) + timedelta(days=tag)).isoformat(),
            "lieferant_id": lieferant_id,
            "artikel_id": angebot["artikel_id"],
            "menge": menge,
            "stueckpreis_eur": round(preis, 2),
            "verzug_tage": zufall.randint(0, annahme["max_verzug"]),
            "reklamation_stueck": int(menge * zufall.uniform(0, annahme["max_quote"])),
        })
    return zeilen


def alle_tabellen() -> dict[str, list[dict]]:
    return {
        "lieferanten": LIEFERANTEN,
        "artikel": ARTIKEL,
        "angebote": angebote(),
        "bestellungen": bestellungen(),
    }
