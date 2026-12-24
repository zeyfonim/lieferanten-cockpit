-- Frage: Welche Datensätze hängen an diesem Angebot und würden mit gelöscht?
SELECT
    (SELECT COUNT(*) FROM staffelpreise WHERE angebot_id = :id) AS staffelpreise;
