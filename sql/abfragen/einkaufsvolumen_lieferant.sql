-- Frage: Welchen Anteil hat jeder Lieferant an unseren Bestellungen und am Einkaufsvolumen?
SELECT
    l.lieferant_id,
    l.name AS lieferant,
    COUNT(*) AS bestellungen,
    SUM(b.menge * b.stueckpreis_eur) AS volumen_eur,
    1.0 * COUNT(*) / SUM(COUNT(*)) OVER () AS anteil_bestellungen,
    SUM(b.menge * b.stueckpreis_eur) / SUM(SUM(b.menge * b.stueckpreis_eur)) OVER () AS anteil_volumen
FROM bestellungen AS b
JOIN lieferanten AS l ON l.lieferant_id = b.lieferant_id
WHERE (:von IS NULL OR b.bestelldatum >= :von)
  AND (:bis IS NULL OR b.bestelldatum <= :bis)
  AND (:lieferanten IS NULL OR b.lieferant_id IN (SELECT value FROM json_each(:lieferanten)))
  AND (:artikel IS NULL OR b.artikel_id IN (SELECT value FROM json_each(:artikel)))
GROUP BY l.lieferant_id, l.name
ORDER BY volumen_eur DESC;
