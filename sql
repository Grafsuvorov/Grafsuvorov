SELECT * FROM dm_view.dq_sd0522 LIMIT 10 SETTINGS join_use_nulls = 0;
SELECT * FROM dm_view.dq_sd0522 LIMIT 10 SETTINGS join_use_nulls = 1;

Тот вариант, который сработает, совпадает с настройкой при создании вью. Если работают оба, причина в другом (пункт 2).

Типы колонок-ключей в исходных таблицах:
sql
SELECT table, name, type
FROM system.columns
WHERE database = 'dm_view'
  AND table IN ('check_result', 'check_result_detail')
  AND name IN ('error_code', 'model_name', 'start_dttm', 'check_dttm');

Если, например, start_dttm в check_result имеет тип Nullable(DateTime), а check_dttm в check_result_detail просто DateTime, то это и есть причина. В CTE argMax(start_dttm, start_dttm) тогда тоже вернёт Nullable.

Как исправить

Исправлять нужно в самой модели dbt, а не вручную в базе: при следующем запуске dbt пересоздаст вью и затрёт правку.

Укажите настройку явно в конце запроса модели, после WHERE:
sql
WHERE d.error_code = 'dq_sd0522'
SETTINGS join_use_nulls = 1

и пересоздайте вью. Значение подберите по тесту выше (то, что сработало) или поставьте 1, чтобы поведение не зависело от сессии.

Если причина в типах ключей (пункт 2), сделайте их одинаковыми, например argMax(assumeNotNull(start_dttm), start_dttm) в CTE, и пересоздайте вью.
