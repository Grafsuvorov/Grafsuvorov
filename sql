toDate(JSONExtractString(d.check_result, 'dt_report')) AS dt_report

Если колонка check_result в таблице check_result_detail имеет тип Nullable(String), результат вычисления становится Nullable(Date), а во вью объявлен Date. Это пока гипотеза, проверьте её двумя запросами.

1. Тип колонки check_result и таблицы dq_error:

sql
SELECT table, name, type
FROM system.columns
WHERE database = 'dm_view'
  AND table IN ('check_result_detail', 'dq_error')
ORDER BY table, name;

Нас интересует строка check_result_detail / check_result. Если там Nullable(String), причина найдена.

2. Реальные типы всех колонок запроса. Возьмите из определения вью весь текст после AS (от WITH last_check_dttm AS до WHERE d.error_code = 'dq_sd0522'), поставьте перед ним DESCRIBE TABLE ( и закройте скобкой ). Данные запрос не читает, выполняется мгновенно и покажет типы так, как их видит ClickHouse. Пришлите строки для error_code, dt_report, dttm_inserted, dttm_updated, job_name и deleted_flag (можно вывод целиком).

Любая из этих колонок, у которой тип окажется Nullable(...), и есть виновник. Исправление зависит от результата:

Если дело в check_result, можно привести к не-Nullable в самой модели dbt, например toDate(JSONExtractString(assumeNotNull(d.check_result), 'dt_report')), и пересоздать вью (dbt run -s dq_sd0522).
Если нужно сохранить Nullable, пересоздание вью в dbt само обновит структуру: тип колонки в вью выводится ClickHouse при создании.

Заодно скажите, как вы запускали запрос с SETTINGS join_use_nulls: сразу после LIMIT 10 в самом конце? Если настройку поставили в другом месте, тест мог не сработать.
