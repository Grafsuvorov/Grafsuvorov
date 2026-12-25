relation:
  # наименование схемы
  schema_name: stg
  # наименование таблицы
  table_name: TR2_EKBE
  tags: ['stg', 'GENERAL', 'oracle_perptr2db']
  # тип scd (scd1, scd2)
  scd_type: scd1
  unique_key: # список полей уникального ключа целевой таблицы (используется для dq, не для  загрузки в стейдж)
    - "EBELN"
    - "EBELP"
    - "ZEKKN"
    - "VGABE"
    - "GJAHR"
    - "BELNR"
    - "BUZEI"
  entity:
    - GENERAL
  distributed_by: '"RN"'
  source:
    source_type: jdbc
    source_server_alias: oracle_perptr2db
    source_filter: |-
      "MANDT" = '700'
    #Добавить сюда source_fields ,
    source_schema_name: SAPSR3
    source_table_name: EKBE
    source_unique_key: # список полей уникального ключа источника (используется для дистрибьюции загрузки)(это поле v_pk из source_to_greenplum_new)
      - "MANDT"
      - "EBELN"
      - "EBELP"
      - "ZEKKN"
      - "VGABE"
      - "GJAHR"
      - "BELNR"
      - "BUZEI"    
    source_columns: # список полей источника для загруки(если пустой или отсутсвует грузим все поля) это аргумент fields_list из source_to_greenplum_new , если ALL то делаем пустым
      - "EBELN"
      - "EBELP"
      - "ZEKKN"
      - "VGABE"
      - "GJAHR"
      - "BELNR"
      - "ATTR_01"       
      - "ATTR_02"       
      - "ATTR_03"       
dq:
  - check_type: "duplicates"
    detail_store_flag: true
    detail_store_limit: null
