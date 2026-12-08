query string argument of EXECUTE is null CONTEXT: PL/pgSQL function tech_etl.generate_greenplum_target_statement_ddl(text,text,text,text,text,text,text) line 55 at EXECUTE statement SQL statement "select tech_etl.generate_greenplum_target_statement_ddl( v_source_schema_name := v_source_schema_name, v_source_table_name := v_source_table_name, v_fields_list := v_fields_list, v_target_schema_name := v_target_schema_name, v_target_table_name := v_target_table_name, v_source_server_name := v_source_server_name, v_distribution_field := v_distribution_field )" PL/pgSQL function tech_etl.etl_source_to_greenplum_new(text,text,text,text,text,integer,text,text,text) line 87 at SQL statement

Сообщения функции
NOTICE:  Status: Starting loading

NOTICE:  v_source_schema_name: SAPSR3

NOTICE:  v_source_table_name: TR2_/RUSAL/HFM_CODE

NOTICE:  v_fields_list: ALL

NOTICE:  v_target_schema_name: DICT_STG

NOTICE:  v_target_table_name: TR2_/RUSAL/HFM_CODE

NOTICE:  v_source_server_name: oracle_perptr2db

NOTICE:  l_script_name: TR2__RUSAL_HFM_CODE

NOTICE:  Query to get columns: select tech_etl.get_source_table_fields_oracle
 (v_source_schema_name := 'SAPSR3', 
 v_source_table_name := 'TR2_/RUSAL/HFM_CODE', 
 v_source_server_name := 'oracle_perptr2db', 
 v_cols_table := 'tech_etl.v_all_tab_cols_oracle_perptr2db' 
)

NOTICE:  QUERY FOR ALL COLUMNS: select string_agg(column_name,',')    from tech_etl.v_all_tab_cols_oracle_perptr2db WHERE true  AND table_name =  'TR2_/RUSAL/HFM_CODE'  AND owner = 'SAPSR3'

NOTICE:  ALL COLUMNS: <NULL>

NOTICE:  ALL COLUMNS: <NULL>

NOTICE:  ALL FIELDS <NULL>

NOTICE:  Garbage: t

NOTICE:  Query to get ddl: <NULL>
