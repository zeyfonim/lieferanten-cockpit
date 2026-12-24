-- Frage: Wie viele Tage kommt eine Bestellung je Lieferant im Durchschnitt zu spät?
SELECT
    l.lieferant_id,
    l.name AS lieferant,
    AVG(b.verzug_tage) AS verzug_durchschnitt
FROM bestellungen AS b
JOIN lieferanten AS l ON l.lieferant_id = b.lieferant_id
GROUP BY l.lieferant_id, l.name
ORDER BY verzug_durchschnitt DESC;
