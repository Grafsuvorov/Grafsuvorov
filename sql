SELECT 
      pid, 
      usename, 
      application_name, 
      state, 
      now() - query_start AS query_duration, 
      now() - xact_start AS transaction_duration, 
      left(query, 3000) AS query 
  FROM pg_catalog.pg_stat_activity 
  WHERE pid <> pg_backend_pid() 
    AND state IS DISTINCT FROM 'idle' 
  ORDER BY query_start NULLS LAST; 

SELECT 
      pid, 
      locktype, 
      mode, 
      relation::regclass AS relation, 
      granted 
  FROM pg_catalog.pg_locks 
  WHERE NOT granted; 
 
  Если PID долгого запроса присутствует во втором результате — он ждёт блокировку. 
 
  С учётом недавнего заполнения дисков проверь также: 
 
  df -h / /u01 
  df -i / /u01
