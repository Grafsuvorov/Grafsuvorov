SELECT
    schemaname,
    pg_size_pretty(
        SUM(pg_total_relation_size(
            quote_ident(schemaname) || '.' || quote_ident(tablename)
        ))::bigint
    ) AS total_size
FROM pg_tables
WHERE schemaname = 'dm_proct'
GROUP BY schemaname;
