-- Stammdaten (lieferanten, artikel), Angebote mit Staffelpreisen, Bestellhistorie und gespeicherte Szenarien.
-- STRICT sorgt dafür, dass SQLite die Datentypen wirklich prüft.

CREATE TABLE IF NOT EXISTS lieferanten (
    lieferant_id             TEXT PRIMARY KEY NOT NULL CHECK (lieferant_id <> ''),
    name                     TEXT NOT NULL CHECK (name <> ''),
    land                     TEXT NOT NULL CHECK (land <> ''),
    ist_eu                   INTEGER NOT NULL CHECK (ist_eu IN (0, 1)),
    skonto                   REAL NOT NULL CHECK (skonto >= 0 AND skonto < 1),
    importfracht_fix         REAL NOT NULL CHECK (importfracht_fix >= 0),
    lieferung_abwicklung_fix REAL NOT NULL CHECK (lieferung_abwicklung_fix >= 0),
    lieferzeit_tage          INTEGER NOT NULL CHECK (lieferzeit_tage >= 0),
    punkte_lieferzeit        REAL NOT NULL CHECK (punkte_lieferzeit BETWEEN 0 AND 10),
    punkte_qualitaet         REAL NOT NULL CHECK (punkte_qualitaet BETWEEN 0 AND 10),
    punkte_risiko            REAL NOT NULL CHECK (punkte_risiko BETWEEN 0 AND 10)
) STRICT;

CREATE TABLE IF NOT EXISTS artikel (
    artikel_id             TEXT PRIMARY KEY NOT NULL CHECK (artikel_id <> ''),
    name                   TEXT NOT NULL CHECK (name <> ''),
    zollsatz               REAL NOT NULL CHECK (zollsatz >= 0 AND zollsatz < 1),
    importfracht_je_stueck REAL NOT NULL CHECK (importfracht_je_stueck >= 0)
) STRICT;

CREATE TABLE IF NOT EXISTS angebote (
    angebot_id   TEXT PRIMARY KEY NOT NULL CHECK (angebot_id <> ''),
    lieferant_id TEXT NOT NULL REFERENCES lieferanten (lieferant_id),
    artikel_id   TEXT NOT NULL REFERENCES artikel (artikel_id),
    preis        REAL NOT NULL CHECK (preis > 0),
    waehrung     TEXT NOT NULL CHECK (waehrung IN ('EUR', 'USD')),
    mindestmenge INTEGER NOT NULL CHECK (mindestmenge >= 1),
    UNIQUE (lieferant_id, artikel_id)
) STRICT;

-- Seit Version 3. Der Preis einer Stufe gilt für die ganze Bestellung, in der Währung des Angebots.
CREATE TABLE IF NOT EXISTS staffelpreise (
    angebot_id TEXT NOT NULL REFERENCES angebote (angebot_id),
    ab_menge   INTEGER NOT NULL CHECK (ab_menge >= 2),
    preis      REAL NOT NULL CHECK (preis > 0),
    PRIMARY KEY (angebot_id, ab_menge)
) STRICT;

CREATE TABLE IF NOT EXISTS bestellungen (
    bestell_id         TEXT PRIMARY KEY NOT NULL CHECK (bestell_id <> ''),
    bestelldatum       TEXT NOT NULL CHECK (bestelldatum IS date(bestelldatum)),
    lieferant_id       TEXT NOT NULL REFERENCES lieferanten (lieferant_id),
    artikel_id         TEXT NOT NULL REFERENCES artikel (artikel_id),
    menge              INTEGER NOT NULL CHECK (menge >= 1),
    stueckpreis_eur    REAL NOT NULL CHECK (stueckpreis_eur > 0),
    verzug_tage        INTEGER NOT NULL CHECK (verzug_tage >= 0),
    reklamation_stueck INTEGER NOT NULL CHECK (reklamation_stueck BETWEEN 0 AND menge)
) STRICT;

-- Gespeicherte Szenarien: nur die Eingaben. Gerechnet wird immer mit den aktuellen Angeboten.
CREATE TABLE IF NOT EXISTS szenarien (
    szenario_id  INTEGER PRIMARY KEY,
    name         TEXT NOT NULL UNIQUE CHECK (name <> ''),
    artikel_id   TEXT NOT NULL REFERENCES artikel (artikel_id),
    menge        INTEGER NOT NULL CHECK (menge >= 1),
    kurs         REAL NOT NULL CHECK (kurs > 0),
    frachtfaktor REAL NOT NULL CHECK (frachtfaktor >= 0)
) STRICT;

-- Feste Farbnummer je Lieferant. So bleibt die Farbe gleich, wenn ein anderer gelöscht wird.
CREATE TABLE IF NOT EXISTS lieferant_farben (
    lieferant_id TEXT PRIMARY KEY,
    nummer       INTEGER NOT NULL
) STRICT;
