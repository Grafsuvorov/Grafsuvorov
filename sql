SELECT event_time, user, substring(query, 1, 300) AS query
FROM system.query_log
WHERE type = 'QueryFinish'
  AND event_date >= today() - 7
  AND query ILIKE '%check_result_detail%'
  AND (query ILIKE 'ALTER%' OR query ILIKE 'CREATE%' OR query ILIKE 'RENAME%'
       OR query ILIKE 'EXCHANGE%' OR query ILIKE 'DROP%')
ORDER BY event_time DESC
LIMIT 20;
