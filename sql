WITH last_check_dttm AS (
    SELECT error_code, model_name, argMax(start_dttm, start_dttm) AS check_dttm
    FROM dm_view.check_result
    WHERE error_code = 'dq_sd0522'
    GROUP BY error_code, model_name
)
SELECT
    toTypeName(d.error_code) AS t_error_code,
    toTypeName(d.check_dttm) AS t_check_dttm
FROM dm_view.check_result_detail AS d
INNER JOIN last_check_dttm AS ls
    ON (ls.error_code = d.error_code) AND (ls.check_dttm = d.check_dttm) AND (ls.model_name = d.model_name)
WHERE d.error_code = 'dq_sd0522'
LIMIT 1;

Если t_error_code окажется Nullable(String), причина найдена.

Исправление

Нужно сделать ключ в CTE не-Nullable. Заменить блок CTE в модели dbt на такой (отфильтровано по error_code = 'dq_sd0522', так что NULL там быть не может, assumeNotNull безопасен):

sql
WITH last_check_dttm AS (
    SELECT
        assumeNotNull(error_code) AS error_code_nn,
        model_name,
        argMax(start_dttm, start_dttm) AS check_dttm
    FROM dm_view.check_result
    WHERE error_code = 'dq_sd0522'
    GROUP BY error_code_nn, model_name
)

И условие соединения:

sql
INNER JOIN last_check_dttm AS ls
    ON (ls.error_code_nn = d.error_code) AND (ls.check_dttm = d.check_dttm) AND (ls.model_name = d.model_name)

Остальное не меняется. Вью пересоздаёт dbt, не меняйте её вручную в базе, а потом выполните dbt run -s dq_sd0522 (имя модели у вас может отличаться). Структуру вью ClickHouse запоминает при создании, поэтому после правки она должна пересоздаться заново.

Другой вариант, если не хотите трогать запрос: перегенерировать вью с явным типом Nullable(String) для error_code. Но тогда изменится тип колонки для потребителей вью, лучше не надо.

Если ошибка останется

Тогда виновата другая колонка. Заранее найти её можно так: возьмите тело вью (всё после AS) и выполните DESCRIBE TABLE (<тело вью>). ClickHouse покажет реальные типы всех колонок, а сравнить их с объявленными в CREATE VIEW можно глазами. Пришлите, какие колонки отличаются, и я подскажу правку.
