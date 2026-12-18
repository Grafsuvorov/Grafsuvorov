table_name: sb_wuc
table_schema: dm
table_id: 1334
source_id: 15
source_type: GREENPLUM
flag_has_views: false
table_load_mode: TRUNCATE_INIT
job_id: 1
job_name: DM_SB_WUC
table_loading_index: 1
entity_id: 35
entity_name: BI_SB_WUC
object_type: TABLE
table_load_interval:
  days: 1
  hours: 0
  minutes: 0
  seconds: 0
flag_waiting_dag_finished: false
start_date: '2024-12-22 00:30:00'
sql_query_recreate_init: meta_info/database/greenplum/schema_name/tech_etl/etl_loads_entity/BI_SB_WUC/dm/sb_wuc/sql_query_recreate_init.sql
sql_query_insert_init: meta_info/database/greenplum/schema_name/tech_etl/etl_loads_entity/BI_SB_WUC/dm/sb_wuc/sql_query_insert_init.sql
sql_query_truncate: meta_info/database/greenplum/schema_name/tech_etl/etl_loads_entity/BI_SB_WUC/dm/sb_wuc/sql_query_truncate.sql
depends_on:
  dds:
  - delivery_document_header
  - sales_bundle_and_delivery_relationship
  dict_dds:
  - business_location
  - business_location_texts
  - business_location_working_capital_texts
  - counterparty
  - foreign_warehouse_priority_definition
  - map_hfm_manufacturer_to_sap_smelter
  - normative_at_location_and_sales_market_td
  - normative_at_location_td
  - normative_at_plant_td
  - normative_at_sales_market_td
  - normative_at_warehouse_td
  dm:
  - sales_metal_in_supply_chain_for_transportation_reporting
  dm_calc:
  - finish_goods_warehouse_stock_plant_by_date
  - sales_bundle_transport_hub_turnover_sdt0004
  - sales_delivery_actual_business_location_by_date
  - sales_delivery_scenario
  - sales_statistics_days_in_location_by_year
  - sales_stock_balance_scm_last_operator
  - sd_sales_stock_by_date
  - sd_sales_svh_stock_by_date
  - storage_sales_bundles_amount
  - transport_hub_country
  ods:
  - hypdb_v_hfm_pcs013_1_014_1_al
key_attributes:
- delivery_number_sales
- batch
- dt_report
grants:
- grantee: analyst
  privileges:
  - SELECT
- grantee: bi
  privileges:
  - SELECT
- grantee: semenovaay
  privileges:
  - SELECT
- grantee: viz_user
  privileges:
  - SELECT


проект дбт 
relation:
  # наименование схемы
  schema_name: dict_stg
  # наименование таблицы
  table_name: RAL_TTZR
  tags: ["dict_stg", "TORO"]
  # тип scd (scd1, scd2)
  scd_type: scd1
  unique_key: # список полей уникального ключа
    - "CLIENT"
    - "ZONERULE"
  entity:
    - TORO
  distributed_by: '"RN"'
  grants:
    - grantee: 'bi'
      privs: 'select'
    - grantee: 'analyst'
      privs: 'select'
    - grantee: 'viz_superset_gp_prod'
      privs: 'select'
    - grantee: 'viz_superset_gp_dev'
      privs: 'select'
  source:
    source_type: jdbc
    source_server_alias: oracle_sap_erp_prod
    source_filter: |-
      "UTCSIGN" = '100'
    source_schema_name: SAPSR3
    source_table_name: TTZR
dq:
  - check_type: "duplicates"
    detail_store_flag: true
    detail_store_limit: null
