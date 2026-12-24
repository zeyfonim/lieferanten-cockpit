-- Frage: Welcher Anteil der gelieferten Stücke wird je Lieferant reklamiert?
SELECT
    l.lieferant_id,
    l.name AS lieferant,
    SUM(b.reklamation_stueck) AS reklamiert,
    SUM(b.menge) AS geliefert,
    1.0 * SUM(b.reklamation_stueck) / SUM(b.menge) AS reklamationsquote
FROM bestellungen AS b
JOIN lieferanten AS l ON l.lieferant_id = b.lieferant_id
GROUP BY l.lieferant_id, l.name
ORDER BY reklamationsquote DESC;
