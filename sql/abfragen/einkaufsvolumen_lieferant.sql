-- Frage: Bei welchem Lieferanten geben wir wie viel Geld aus?
SELECT
    l.lieferant_id,
    l.name AS lieferant,
    COUNT(*) AS bestellungen,
    SUM(b.menge * b.stueckpreis_eur) AS volumen_eur
FROM bestellungen AS b
JOIN lieferanten AS l ON l.lieferant_id = b.lieferant_id
GROUP BY l.lieferant_id, l.name
ORDER BY volumen_eur DESC;
