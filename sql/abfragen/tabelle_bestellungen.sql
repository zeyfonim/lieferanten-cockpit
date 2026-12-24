-- Frage: Welche Bestellungen haben wir bisher aufgegeben?
SELECT *
FROM bestellungen
ORDER BY bestelldatum, bestell_id;
