-- Frage: Wie viele Tage kommt eine Bestellung je Lieferant im Durchschnitt zu spät?
SELECT
    l.lieferant_id,
    l.name AS lieferant,
    AVG(b.verzug_tage) AS verzug_durchschnitt
FROM bestellungen AS b
JOIN lieferanten AS l ON l.lieferant_id = b.lieferant_id
WHERE (:von IS NULL OR b.bestelldatum >= :von)
  AND (:bis IS NULL OR b.bestelldatum <= :bis)
  AND (:lieferanten IS NULL OR b.lieferant_id IN (SELECT value FROM json_each(:lieferanten)))
  AND (:artikel IS NULL OR b.artikel_id IN (SELECT value FROM json_each(:artikel)))
GROUP BY l.lieferant_id, l.name
ORDER BY verzug_durchschnitt DESC;
