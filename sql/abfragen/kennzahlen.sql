-- Frage: Wie steht unser Einkauf insgesamt da?
SELECT
    COUNT(*) AS bestellungen,
    SUM(b.menge * b.stueckpreis_eur) AS volumen_eur,
    AVG(b.verzug_tage) AS verzug_durchschnitt,
    1.0 * SUM(b.reklamation_stueck) / SUM(b.menge) AS reklamationsquote,
    MIN(b.bestelldatum) AS von,
    MAX(b.bestelldatum) AS bis
FROM bestellungen AS b
WHERE (:von IS NULL OR b.bestelldatum >= :von)
  AND (:bis IS NULL OR b.bestelldatum <= :bis)
  AND (:lieferanten IS NULL OR b.lieferant_id IN (SELECT value FROM json_each(:lieferanten)))
  AND (:artikel IS NULL OR b.artikel_id IN (SELECT value FROM json_each(:artikel)));
