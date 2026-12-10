SELECT
    toTypeName(nullif(JSONExtractFloat(check_result, 'is_tolling_code'), 0)) AS old_type,
    toTypeName(JSONExtractBool(check_result, 'is_tolling_code')) AS new_type
FROM dm_view.check_result_detail
LIMIT 1;

Ожидаю Nullable(Float64) и Bool. А так видно, какие типы записаны во вью и таблицах:

sql
SELECT database, table, name, type
FROM system.columns
WHERE name IN ('is_tolling_code', 'is_invoice_return_code')
  AND database IN ('dm', 'dm_view')
ORDER BY table, name;

Если у колонки в таблице или вью стоит Nullable(Float64), а запрос теперь возвращает Bool, причина в этом.

Смысл тоже изменился
Раньше значение приводилось так: JSONExtractFloat даёт 0 для отсутствующего ключа, а nullif(..., 0) превращал 0 в NULL. То есть «нет значения» и «ноль» оба становились NULL, а ненулевое число оставалось числом.
Теперь JSONExtractBool даёт false для отсутствующего ключа и true/false для значений. NULL больше не появляется.

Как именно JSONExtractBool читает значения, хранящиеся в JSON как числа 0/1 (а не true/false), зависит от версии, поэтому посмотрите, как они выглядят в данных:

sql
SELECT JSONExtractRaw(check_result, 'is_tolling_code') AS raw, count() AS cnt
FROM dm_view.check_result_detail
GROUP BY raw
ORDER BY cnt DESC
LIMIT 10;

Если там true/false, всё хорошо. Если 1/0 или "1", проверьте на нескольких примерах, что JSONExtractBool возвращает то, что нужно.

Как исправить

Нужно решить, какой тип должна иметь колонка, и привести всё к нему.

Нужен Bool (изменение намеренное). Меняйте тип в списке колонок вью и в таблице-приёмнике (ALTER TABLE ... MODIFY COLUMN is_tolling_code Bool, если колонка есть в таблице), потом пересоздайте вью (dbt run -s ...). Потребителям нужно заранее сообщить: тип колонки поменялся.
Нужны NULL для отсутствующих значений, но с булевым типом:
sql
if(JSONHas(d.check_result, 'is_tolling_code'),
   JSONExtractBool(d.check_result, 'is_tolling_code'),
   NULL) AS is_tolling_code

Тип результата Nullable(Bool). Тогда во вью и таблице нужно объявить Nullable(Bool).
3. Вернуть как было, если изменение случайное: оставьте nullif(JSONExtractFloat(...), 0), тип Nullable(Float64) не изменится.

Скажите, как использовались эти колонки (флаги «толлинг» и «возврат инвойса»): нужна ли разница между «нет значения» и «нет»? От этого зависит выбор варианта.
