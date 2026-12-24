-- Frage: Welche Angebote liegen insgesamt vor?
SELECT *
FROM angebote
ORDER BY artikel_id, lieferant_id;
