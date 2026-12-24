-- Frage: Wer bietet diesen Artikel an und welche Konditionen brauchen wir für den Einstandspreis?
SELECT
    l.lieferant_id,
    l.name AS lieferant,
    l.ist_eu,
    a.preis,
    a.waehrung,
    a.mindestmenge,
    l.skonto,
    l.importfracht_fix,
    ar.importfracht_je_stueck,
    ar.zollsatz,
    l.lieferung_abwicklung_fix,
    l.lieferzeit_tage,
    l.punkte_lieferzeit,
    l.punkte_qualitaet,
    l.punkte_risiko
FROM angebote AS a
JOIN lieferanten AS l ON l.lieferant_id = a.lieferant_id
JOIN artikel AS ar ON ar.artikel_id = a.artikel_id
WHERE a.artikel_id = :artikel_id
ORDER BY l.lieferant_id;
