SQL Error [80] [07000]: Code: 80. DB::Exception: Query from view dm_view.dq_sd0522 returned Nullable column having not Nullable type in structure. If query from view has JOIN, it may be cause by different values of 'join_use_nulls' setting. You may explicitly specify 'join_use_nulls' in 'CREATE VIEW' query to avoid this error. (INCORRECT_QUERY) (version 24.3.3.102 (official build))
, server ClickHouseNode(addr=http:10.66.229.219/<unresolved>:443, db=dm)@-1995466266

-- dm_view.dq_sd0522 исходный текст

CREATE VIEW dm_view.dq_sd0522
(

    `error_code` String,

    `error_short_name` Nullable(String),

    `error_full_name` Nullable(String),

    `business_area_code` Nullable(String),

    `error_type_code` Nullable(String),

    `severity_type_code` Nullable(String),

    `error_description_text` Nullable(String),

    `error_algorithm_text` Nullable(String),

    `table_source_code` Nullable(String),

    `table_log_code` Nullable(String),

    `dt_report` Date,

    `delivery_number_sales` Nullable(String),

    `batch` Nullable(String),

    `bill_of_lading_group_code_in_foreign_port` Nullable(String),

    `is_shipped_via_overseas_second_foreign_warehouse` Nullable(String),

    `dt_arrival_in_second_port_of_discharge` Nullable(DateTime),

    `dt_storage_start_in_second_foreign_warehouse` Nullable(DateTime),

    `bill_of_lading_group_code` Nullable(String),

    `is_shipped_via_overseas_warehouse` Nullable(String),

    `dt_arrival_in_port_of_discharge` Nullable(DateTime),

    `dt_storage_start_in_foreign_port` Nullable(DateTime),

    `delivery_region` Nullable(String),

    `tolling_scheme_name` Nullable(String),

    `bill_of_lading_in_foreign_port` Nullable(String),

    `bill_of_lading_number` Nullable(String),

    `uni` Nullable(String),

    `weight_gross` Nullable(Float64),

    `weight_net` Nullable(Float64),

    `weight_nk` Nullable(Float64),

    `dt_arrival_to_port_of_discharge_for_reporting` Nullable(DateTime),

    `bill_of_lading_for_reporting_number` Nullable(String),

    `aluminium_stay_at_port_actual_days_quantity` Nullable(Float64),

    `dttm_inserted` DateTime,

    `dttm_updated` DateTime,

    `job_name` String,

    `deleted_flag` Bool
)
AS WITH last_check_dttm AS
    (
        SELECT
            error_code,

            model_name,

            argMax(start_dttm,
 start_dttm) AS check_dttm
        FROM dm_view.check_result
        WHERE error_code = 'dq_sd0522'
        GROUP BY
            error_code,

            model_name
    )
SELECT
    d.error_code AS error_code,

    dqe.error_short_name AS error_short_name,

    error_full_name,

    business_area_code,

    error_type_code,

    severity_type_code,

    error_description_text,

    error_algorithm_text,

    table_source_code,

    table_log_code,

    toDate(JSONExtractString(d.check_result,
 'dt_report')) AS dt_report,

    nullIf(JSONExtractString(d.check_result,
 'delivery_number_sales'),
 'None') AS delivery_number_sales,

    nullIf(JSONExtractString(d.check_result,
 'batch'),
 'None') AS batch,

    nullIf(JSONExtractString(d.check_result,
 'bill_of_lading_group_code_in_foreign_port'),
 'None') AS bill_of_lading_group_code_in_foreign_port,

    nullIf(JSONExtractString(d.check_result,
 'is_shipped_via_overseas_second_foreign_warehouse'),
 'None') AS is_shipped_via_overseas_second_foreign_warehouse,

    parseDateTimeBestEffortOrNull(nullIf(JSONExtractString(d.check_result,
 'dt_arrival_in_second_port_of_discharge'),
 '')) AS dt_arrival_in_second_port_of_discharge,

    parseDateTimeBestEffortOrNull(nullIf(JSONExtractString(d.check_result,
 'dt_storage_start_in_second_foreign_warehouse'),
 '')) AS dt_storage_start_in_second_foreign_warehouse,

    nullIf(JSONExtractString(d.check_result,
 'bill_of_lading_group_code'),
 'None') AS bill_of_lading_group_code,

    nullIf(JSONExtractString(d.check_result,
 'is_shipped_via_overseas_warehouse'),
 'None') AS is_shipped_via_overseas_warehouse,

    parseDateTimeBestEffortOrNull(nullIf(JSONExtractString(d.check_result,
 'dt_arrival_in_port_of_discharge'),
 '')) AS dt_arrival_in_port_of_discharge,

    parseDateTimeBestEffortOrNull(nullIf(JSONExtractString(d.check_result,
 'dt_storage_start_in_foreign_port'),
 '')) AS dt_storage_start_in_foreign_port,

    nullIf(JSONExtractString(d.check_result,
 'delivery_region'),
 'None') AS delivery_region,

    nullIf(JSONExtractString(d.check_result,
 'tolling_scheme_name'),
 'None') AS tolling_scheme_name,

    nullIf(JSONExtractString(d.check_result,
 'bill_of_lading_in_foreign_port'),
 'None') AS bill_of_lading_in_foreign_port,

    nullIf(JSONExtractString(d.check_result,
 'bill_of_lading_number'),
 'None') AS bill_of_lading_number,

    nullIf(JSONExtractString(d.check_result,
 'uni'),
 'None') AS uni,

    nullIf(JSONExtractFloat(d.check_result,
 'weight_gross'),
 0) AS weight_gross,

    nullIf(JSONExtractFloat(d.check_result,
 'weight_net'),
 0) AS weight_net,

    nullIf(JSONExtractFloat(d.check_result,
 'weight_nk'),
 0) AS weight_nk,

    parseDateTimeBestEffortOrNull(nullIf(JSONExtractString(d.check_result,
 'dt_arrival_to_port_of_discharge_for_reporting'),
 '')) AS dt_arrival_to_port_of_discharge_for_reporting,

    nullIf(JSONExtractString(d.check_result,
 'bill_of_lading_for_reporting_number'),
 'None') AS bill_of_lading_for_reporting_number,

    nullIf(JSONExtractFloat(d.check_result,
 'aluminium_stay_at_port_actual_days_quantity'),
 0) AS aluminium_stay_at_port_actual_days_quantity,

    d.check_dttm AS dttm_inserted,

    d.check_dttm AS dttm_updated,

    'dbt_dq' AS job_name,

    false AS deleted_flag
FROM dm_view.check_result_detail AS d
INNER JOIN last_check_dttm AS ls ON (ls.error_code = d.error_code) AND (ls.check_dttm = d.check_dttm) AND (ls.model_name = d.model_name)
LEFT JOIN dm_view.dq_error AS dqe ON dqe.error_code = d.error_code
WHERE d.error_code = 'dq_sd0522';


-- dm.dq_sd0522 определение

CREATE TABLE dm.dq_sd0522
(

    `error_code` Nullable(String) COMMENT 'ID проверки | ID проверки | dict_dds.dq_error.error_code' CODEC(ZSTD(9)),

    `error_short_name` Nullable(String) COMMENT 'Краткое наименование | Краткое наименование | dict_dds.dq_error.error_short_name' CODEC(ZSTD(9)),

    `error_full_name` Nullable(String) COMMENT 'Полное наименование (текст ошибки) | Полное наименование (текст ошибки) | dict_dds.dq_error.error_full_name' CODEC(ZSTD(9)),

    `business_area_code` Nullable(String) COMMENT 'Функциональная область | Функциональная область | dict_dds.dq_error.business_area_code' CODEC(ZSTD(9)),

    `error_type_code` Nullable(String) COMMENT 'Тип проверки (1-бизнес/2-технический) | Тип проверки (1-бизнес/2-технический) | dict_dds.dq_error.error_type_code' CODEC(ZSTD(9)),

    `severity_type_code` Nullable(String) COMMENT 'Степень критичности (3-info|2-warning|1-critical) | Степень критичности (3-info|2-warning|1-critical) | dict_dds.dq_error.severity_type_code' CODEC(ZSTD(9)),

    `error_description_text` Nullable(String) COMMENT 'Бизнес-смысл | Бизнес-смысл | dict_dds.dq_error.error_description_text' CODEC(ZSTD(9)),

    `error_algorithm_text` Nullable(String) COMMENT 'Алгоритм | Алгоритм | dict_dds.dq_error.error_algorithm_text' CODEC(ZSTD(9)),

    `table_source_code` Nullable(String) COMMENT 'Проверяемые таблицы | Проверяемые таблицы | dict_dds.dq_error.table_source_code' CODEC(ZSTD(9)),

    `table_log_code` Nullable(String) COMMENT 'Таблица-лог с деталями | Таблица-лог с деталями | dict_dds.dq_error.table_log_code' CODEC(ZSTD(9)),

    `dt_report` Date32 COMMENT 'Дата отчета  | Дата отчета  | dm.sb_wuc.dt_report' CODEC(ZSTD(9)),

    `delivery_number_sales` String COMMENT 'Продажная поставка | Если поставка разделена,
 то деленная поставка,
 если нет,
 то Исходная поставка. Если отгрузка через агента (РТД) - выводится поставка завода производителя | dm.sb_wuc.delivery_number_sales' CODEC(ZSTD(9)),

    `batch` String COMMENT 'Партия | Номер партии метала,
 формируется на заводе производителе,
 либо при закупке на операторе от внешних поставщиков | dm.sb_wuc.batch' CODEC(ZSTD(9)),

    `bill_of_lading_group_code_in_foreign_port` Nullable(String) COMMENT 'Группа коносамента в ин.порту | Системный номер коносамента в иностранном  порту | dm.sb_wuc.bill_of_lading_group_code_in_foreign_port' CODEC(ZSTD(9)),

    `is_shipped_via_overseas_second_foreign_warehouse` Nullable(String) COMMENT 'Наличие Иностранный склад 2 | Отображает метку наличия промежуточного склада 2  в логистике | dm.sb_wuc.is_shipped_via_overseas_second_foreign_warehouse' CODEC(ZSTD(9)),

    `dt_arrival_in_second_port_of_discharge` Nullable(Date32) COMMENT 'Дата прибытия в порт выгрузки 2 | Дата прибытия в порт выгрузки из коносамента в ин. порту | dm.sb_wuc.dt_arrival_in_second_port_of_discharge' CODEC(ZSTD(9)),

    `dt_storage_start_in_second_foreign_warehouse` Nullable(Date32) COMMENT 'Начало хранения склад 2 | Дата начала хранения металла на удаленном складе,
 после поступления груза из одного ин. порт в другой ин. порт | dm.sb_wuc.dt_storage_start_in_second_foreign_warehouse' CODEC(ZSTD(9)),

    `bill_of_lading_group_code` Nullable(String) COMMENT 'Группа коносамента | Системный номер коносамента из РФ | dm.sb_wuc.bill_of_lading_group_code' CODEC(ZSTD(9)),

    `is_shipped_via_overseas_warehouse` Nullable(String) COMMENT 'Наличие Иностранный склад | Отображает метку наличия промежуточного склада 1  в логистике | dm.sb_wuc.is_shipped_via_overseas_warehouse' CODEC(ZSTD(9)),

    `dt_arrival_in_port_of_discharge` Nullable(Date32) COMMENT 'Дата прибытия в порт выгрузки | Дата прибытия в порт выгрузки из коносамента | dm.sb_wuc.dt_arrival_in_port_of_discharge' CODEC(ZSTD(9)),

    `dt_storage_start_in_foreign_port` Nullable(Date32) COMMENT 'Дата начала хранения ин. склад | Дата начала хранения металла на удаленном складе,
 после поступления груза в ин. порт из РФ. | dm.sb_wuc.dt_storage_start_in_foreign_port' CODEC(ZSTD(9)),

    `delivery_region` Nullable(String) COMMENT 'Регион поставки по контракту | Регион поставки по контракту | dm.sb_wuc.delivery_region' CODEC(ZSTD(9)),

    `tolling_scheme_name` Nullable(String) COMMENT 'Толлинг | Толлинг по направлениям согласно контракту | dm.sb_wuc.tolling_scheme_name' CODEC(ZSTD(9)),

    `bill_of_lading_in_foreign_port` Nullable(String) COMMENT 'Коносамент в ин.порту | Номер коносамента в ин. порту,
 номер на бумажном носителе | dm.sb_wuc.bill_of_lading_in_foreign_port' CODEC(ZSTD(9)),

    `bill_of_lading_number` Nullable(String) COMMENT 'Номер коносамента | Номер коносамента из РФ,
 номер на бумажном носителе | dm.sb_wuc.bill_of_lading_number' CODEC(ZSTD(9)),

    `uni` Nullable(String) COMMENT 'UNI | UNI | dm.sb_wuc.uni' CODEC(ZSTD(9)),

    `dt_arrival_to_port_of_discharge_for_reporting` Nullable(Date32) COMMENT 'Дата прибытия в порт (расчетное) | Дата прибытия в порт (расчетное) | dm.sb_wuc.dt_arrival_in_second_port_of_discharge/dt_arrival_in_port_of_discharge' CODEC(ZSTD(9)),

    `bill_of_lading_for_reporting_number` Nullable(String) COMMENT 'Коносамент (расчетное) | Коносамент (расчетное) | dm.sb_wuc.bill_of_lading_in_foreign_port/bill_of_lading_number' CODEC(ZSTD(9)),

    `aluminium_stay_at_port_actual_days_quantity` Nullable(Int32) COMMENT 'Количество дней в порту (расчетное) | Количество дней в порту (расчетное) | dm.sb_wuc.dt_report/dt_arrival_in_second_port_of_discharge/dt_arrival_in_port_of_discharge' CODEC(ZSTD(9)),

    `dttm_inserted` DateTime COMMENT 'Комментария нет' CODEC(ZSTD(9)),

    `dttm_updated` DateTime COMMENT 'Комментария нет' CODEC(ZSTD(9)),

    `job_name` String COMMENT 'Комментария нет' CODEC(ZSTD(9)),

    `deleted_flag` UInt8 COMMENT 'Комментария нет' CODEC(ZSTD(9))
)
ENGINE = ReplicatedMergeTree('/clickhouse/tables/{uuid}/{shard}/',
 '{replica}')
ORDER BY (dt_report,
 delivery_number_sales,
 batch)
SETTINGS index_granularity = 8192
COMMENT 'Проверка для поставок где есть прибытие порт выгрузки,
 но более 14 дней нет "начала храненя на иностранном складе",
 поставок где это хранение планируется в цепочке.';
