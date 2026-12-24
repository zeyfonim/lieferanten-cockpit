-- Frage: Welche Datensätze hängen an diesem Artikel und würden mit gelöscht?
SELECT
    (SELECT COUNT(*) FROM angebote WHERE artikel_id = :id) AS angebote,
    (
        SELECT COUNT(*)
        FROM staffelpreise AS s
        JOIN angebote AS a ON a.angebot_id = s.angebot_id
        WHERE a.artikel_id = :id
    ) AS staffelpreise,
    (SELECT COUNT(*) FROM bestellungen WHERE artikel_id = :id) AS bestellungen,
    (SELECT COUNT(*) FROM szenarien WHERE artikel_id = :id) AS szenarien;
