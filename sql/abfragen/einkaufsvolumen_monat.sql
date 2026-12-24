-- Frage: Wie entwickelt sich unser Einkaufsvolumen je Monat und Lieferant?
SELECT
    strftime('%Y-%m', b.bestelldatum) AS monat,
    l.lieferant_id,
    l.name AS lieferant,
    SUM(b.menge * b.stueckpreis_eur) AS volumen_eur
FROM bestellungen AS b
JOIN lieferanten AS l ON l.lieferant_id = b.lieferant_id
GROUP BY monat, l.lieferant_id, l.name
ORDER BY monat, l.lieferant_id;
