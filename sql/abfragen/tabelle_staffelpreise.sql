-- Frage: Ab welcher Menge gibt es bei welchem Angebot einen anderen Preis?
SELECT s.*
FROM staffelpreise AS s
JOIN angebote AS a ON a.angebot_id = s.angebot_id
ORDER BY a.artikel_id, a.lieferant_id, s.ab_menge;
