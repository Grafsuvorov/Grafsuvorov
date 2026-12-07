Доработать логику создания ямл и sql файлов в meta_info/..//{ENTITY_NAME} при добавлении новых таблиц в КХД.

В случае, если таблица относится к сущности, уже переведенной на dbt, необходимо создавать файлы для етл фреймворка, по аналогии с остальными, но с фиктивными полями запросов.

Внутри запросов должно быть SELECT 1; --см. dbt-модель {имя модели}

Для определения, переведена ли сущность, нужно смотреть флаг on_dbt в таблице select * from tech_etl.dbt_entities_meta.


relation:
  schema_name: dict_stg #схему пишем как передал аналитик
  table_name: TR2_/RUSAL/LFA1_HIST #имя таблицы аналогично
  tags: ['dict_stg', 'ENTITY_NAME'] #схема,сущноость - КХД, схема, сущность, source_server_alias - OHD [tr2, is2, airtable], алиас берется из tech_etl.source_servers_meta по source_id или name
  scd_type: scd1 #пока что везде scd1
  unique_key: #ключ перечисляем в таком формате, пригодится и для dq, и для v_pk, где в дбт свой аналог под именем unique_key. Передается аналитиком
    - "MANDT"
    - "LIFNR"
    - "ENDDA"
  entity: #сущность передается аналитиком, по идее.
    - ENTITY_NAME
  distributed_by: '"RN"' #для stg и dict_stg jdbc всегда ставим RN
  source:
    source_type: jdbc #тут по идее всегда jdbc, всякие апи вроде веб приложением не создаются, в будущем может расширим.
    source_server_alias: oracle_perptr2db # определяем из tech_etl.source_servers_meta по server_id
    source_filter: |-
      "MANDT" = '700'  #здесь это фильтр, который прокидывается на таблицу в оракл, если таковой есть
    source_schema_name: SAPSR3 #схема в оракл, mssql, postgres или др.
    source_table_name: /RUSAL/LFA1_HIST #имятаблицы в источнике



