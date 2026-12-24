-- Frage: Welche Datensätze hängen an diesem Lieferanten und würden mit gelöscht?
SELECT
    (SELECT COUNT(*) FROM angebote WHERE lieferant_id = :id) AS angebote,
    (
        SELECT COUNT(*)
        FROM staffelpreise AS s
        JOIN angebote AS a ON a.angebot_id = s.angebot_id
        WHERE a.lieferant_id = :id
    ) AS staffelpreise,
    (SELECT COUNT(*) FROM bestellungen WHERE lieferant_id = :id) AS bestellungen;
