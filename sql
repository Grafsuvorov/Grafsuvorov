select tech_etl.etl_source_to_greenplum_new(
    v_source_schema_name := 'SAPSR3',
    v_source_table_name := 'ZAL_RESIDUES',
    v_fields_list := 'MANDT,GJAHR,PORT,VES01,VES02,VES03,VES04,VES05,VES06,VES07,VES08,VES09,VES10,VES11,VES12,ERDAT,ERZET,ERNAM,ARDAT,ARZET,ARNAM',
    v_target_schema_name := 'STG',
    v_target_table_name := 'RAL_ZAL_RESIDUES',
    v_server_id := '1',
    v_distribution_field := 'RN',
    v_pk := '"MANDT" || "GJAHR" || "PORT"'
);
NOTICE:  Status: Starting loading

NOTICE:  v_source_schema_name: SAPSR3

NOTICE:  v_source_table_name: ZAL_LOADING

NOTICE:  v_fields_list: ALL

NOTICE:  v_target_schema_name: STG

NOTICE:  v_target_table_name: RAL_ZAL_LOADING

NOTICE:  v_source_server_name: oracle_sap_erp_prod

NOTICE:  l_script_name: RAL_ZAL_LOADING

NOTICE:  Query to get columns: select tech_etl.get_source_table_fields_oracle
 (v_source_schema_name := 'SAPSR3', 
 v_source_table_name := 'ZAL_LOADING', 
 v_source_server_name := 'oracle_sap_erp_prod', 
 v_cols_table := 'tech_etl.v_all_tab_cols_ora_sap_erp_prod' 
)

NOTICE:  QUERY FOR ALL COLUMNS: select string_agg(column_name,',')    from tech_etl.v_all_tab_cols_ora_sap_erp_prod WHERE true  AND table_name =  'ZAL_LOADING'  AND owner = 'SAPSR3'

NOTICE:  ALL COLUMNS: MANDT,GJAHR,PORT,VES,ERDAT,ERZET,ERNAM,ARDAT,ARZET,ARNAM

NOTICE:  ALL COLUMNS: MANDT,GJAHR,PORT,VES,ERDAT,ERZET,ERNAM,ARDAT,ARZET,ARNAM

NOTICE:  ALL FIELDS MANDT,GJAHR,PORT,VES,ERDAT,ERZET,ERNAM,ARDAT,ARZET,ARNAM

NOTICE:  Garbage: t

NOTICE:  Query to get ddl: select tech_etl.generate_greenplum_target_statement_ddl_oracle
 (v_source_schema_name := 'SAPSR3', 
 v_source_table_name := 'ZAL_LOADING', 
 v_fields_list := 'MANDT,GJAHR,PORT,VES,ERDAT,ERZET,ERNAM,ARDAT,ARZET,ARNAM', 
 v_target_schema_name := 'STG', 
 v_target_table_name := 'RAL_ZAL_LOADING', 
 v_source_server_name := 'oracle_sap_erp_prod', 
 v_cols_table := 'tech_etl.v_all_tab_cols_ora_sap_erp_prod', 
 v_distribution_field := 'RN' 
)

NOTICE:  Query in tech_etl.generate_greenplum_target_statement_with_fields:  SELECT CONCAT( 'DROP TABLE IF EXISTS ' ,'STG."RAL_ZAL_LOADING"'  ,' CASCADE ;'
 , REPLACE( CONCAT(chr(10), CONCAT( 'create table ','STG."RAL_ZAL_LOADING"', ' (' || chr( 10 ) , string_agg(CONCAT( quote_ident(UPPER( REPLACE( column_name, '"', '' ) ) ), ' ',  CASE  WHEN (
data_type = 'NUMBER'  AND data_precision >=19  AND (
data_scale =0  OR data_scale IS NULL
) )  THEN 'numeric'  WHEN (
data_type = 'NUMBER'  AND data_precision <19  AND (
data_scale =0  OR data_scale IS NULL
) )  THEN 'bigint'  WHEN (
data_type = 'NUMBER'  AND data_precision <10  AND (
data_scale =0  OR data_scale IS NULL
) )  THEN 'integer'  WHEN (
data_type = 'NUMBER'  AND data_precision <5  AND (
data_scale =0  OR data_scale IS NULL
) )  THEN 'smallint'  WHEN data_type = 'INTEGER'  THEN 'decimal(38)'  WHEN data_type = 'SMALLINT'  THEN 'decimal(38)'  WHEN data_type = 'DOUBLE PRECISION'  THEN 'double precision'  WHEN data_type = 'FLOAT'  THEN 'double precision'  WHEN data_type = 'REAL'  THEN 'double precision'  WHEN data_type = 'NUMBER'  AND data_scale >0  THEN 'decimal(' || data_precision || chr( 44 ) || data_scale || ')'  WHEN data_type = 'NUMBER'  AND data_scale >0  THEN 'double precision'  WHEN data_type = 'NUMBER'  OR data_type = 'NUMERIC'  THEN 'numeric'  WHEN data_type = 'CHAR'  THEN 'char(' || data_length || ')'  WHEN data_type = 'CHARACTER'  THEN 'char(' || data_length || ')'  WHEN data_type = 'VARCHAR'  THEN 'varchar(' || data_length || ')'  WHEN data_type = 'VARCHAR2'  THEN 'varchar(' || data_length || ')'  WHEN data_type = 'LONG'  THEN 'text'  WHEN data_type = 'NCLOB'  THEN 'text'  WHEN data_type = 'DATE'  THEN 'date'  WHEN data_type = 'TIMESTAMP'  THEN 'timestamp'  WHEN data_type = 'RAW'  THEN 'text'  ELSE 'text'  END ,  CASE WHEN nullable = 'Y'  THEN ' NULL'  ELSE ' NULL'  END ) , ', '  ORDER BY column_id
), ',' || ' "RN" integer NOT NULL) ' || chr( 10 ) , 'WITH (
	appendonly=true,
	orientation=column,
	compresstype=zstd,
	compresslevel=3
) DISTRIBUTED BY("RN");'
)
), 'NULL,', 'NULL,' || chr( 10 )
)
) AS table_ddl  FROM tech_etl.v_all_tab_cols_ora_sap_erp_prod 
 WHERE true  AND table_name =  'ZAL_LOADING'  AND owner = 'SAPSR3' AND column_name = any( string_to_array( 'MANDT,GJAHR,PORT,VES,ERDAT,ERZET,ERNAM,ARDAT,ARZET,ARNAM' , ',')) 
;

NOTICE:  Query ddl: DROP TABLE IF EXISTS STG."RAL_ZAL_LOADING" CASCADE ;
create table STG."RAL_ZAL_LOADING" (
"MANDT" varchar(9) NULL,
 "GJAHR" varchar(12) NULL,
 "PORT" varchar(30) NULL,
 "VES" bigint NULL,
 "ERDAT" varchar(24) NULL,
 "ERZET" varchar(18) NULL,
 "ERNAM" varchar(36) NULL,
 "ARDAT" varchar(24) NULL,
 "ARZET" varchar(18) NULL,
 "ARNAM" varchar(36) NULL,
 "RN" integer NOT NULL) 
WITH (
	appendonly=true,
	orientation=column,
	compresstype=zstd,
	compresslevel=3
) DISTRIBUTED BY("RN");

NOTICE:  DDL CREATE TABLE: DROP TABLE IF EXISTS STG."RAL_ZAL_LOADING" CASCADE ;
create table STG."RAL_ZAL_LOADING" (
"MANDT" varchar(9) NULL,
 "GJAHR" varchar(12) NULL,
 "PORT" varchar(30) NULL,
 "VES" bigint NULL,
 "ERDAT" varchar(24) NULL,
 "ERZET" varchar(18) NULL,
 "ERNAM" varchar(36) NULL,
 "ARDAT" varchar(24) NULL,
 "ARZET" varchar(18) NULL,
 "ARNAM" varchar(36) NULL,
 "RN" integer NOT NULL) 
WITH (
	appendonly=true,
	orientation=column,
	compresstype=zstd,
	compresslevel=3
) DISTRIBUTED BY("RN");

NOTICE:  table "RAL_ZAL_LOADING" does not exist, skipping

NOTICE:  DDL CREATE TABLE: DROP TABLE IF EXISTS STG."RAL_ZAL_LOADING" CASCADE ;
create table STG."RAL_ZAL_LOADING" (
"MANDT" varchar(9) NULL,
 "GJAHR" varchar(12) NULL,
 "PORT" varchar(30) NULL,
 "VES" bigint NULL,
 "ERDAT" varchar(24) NULL,
 "ERZET" varchar(18) NULL,
 "ERNAM" varchar(36) NULL,
 "ARDAT" varchar(24) NULL,
 "ARZET" varchar(18) NULL,
 "ARNAM" varchar(36) NULL,
 "RN" integer NOT NULL) 
WITH (
	appendonly=true,
	orientation=column,
	compresstype=zstd,
	compresslevel=3
) DISTRIBUTED BY("RN");

NOTICE:  Status: target table created

NOTICE:  Query to get columns: select tech_etl.generate_greenplum_readable_statement_ddl_oracle
 (v_target_schema_name := 'STG', 
 v_target_table_name := 'RAL_ZAL_LOADING', 
 v_source_server_name := 'oracle_sap_erp_prod', 
 v_script_name := 'RAL_ZAL_LOADING' 
)

NOTICE:  ALL COLUMNS: DROP EXTERNAL TABLE IF EXISTS RAW_EXT."RAL_ZAL_LOADING_READ" CASCADE ;
CREATE READABLE EXTERNAL TABLE RAW_EXT."RAL_ZAL_LOADING_READ"(
LIKE STG."RAL_ZAL_LOADING"
)
LOCATION (
'pxf://query:query_RAL_ZAL_LOADING?PROFILE=JDBC&SERVER=oracle_sap_erp_prod&FETCH_SIZE=5000&PARTITION_BY=RN:int&RANGE=1:5&INTERVAL=1'
) ON ALL
FORMAT 'CUSTOM' (FORMATTER='pxfwritable_import')
ENCODING 'UTF8';

NOTICE:  DDL CREATE READABLE: DROP EXTERNAL TABLE IF EXISTS RAW_EXT."RAL_ZAL_LOADING_READ" CASCADE ;
CREATE READABLE EXTERNAL TABLE RAW_EXT."RAL_ZAL_LOADING_READ"(
LIKE STG."RAL_ZAL_LOADING"
)
LOCATION (
'pxf://query:query_RAL_ZAL_LOADING?PROFILE=JDBC&SERVER=oracle_sap_erp_prod&FETCH_SIZE=5000&PARTITION_BY=RN:int&RANGE=1:5&INTERVAL=1'
) ON ALL
FORMAT 'CUSTOM' (FORMATTER='pxfwritable_import')
ENCODING 'UTF8';

NOTICE:  table "RAL_ZAL_LOADING_READ" does not exist, skipping

NOTICE:  Status: readable external table created

NOTICE:  LOG BASH: SAPSR3
ZAL_LOADING
MANDT,GJAHR,PORT,VES,ERDAT,ERZET,ERNAM,ARDAT,ARZET,ARNAM
query_RAL_ZAL_LOADING
oracle_sap_erp_prod
"MANDT" || "GJAHR" || "PORT"
TRUE
oracle
COPY 1
Syncing PXF configuration files from master host to standby master host and 6 segment hosts...
PXF configs synced successfully on 7 out of 7 hosts

NOTICE:  Status: query fox PXF loaded

NOTICE:  DDL ALTERS: ALTER TABLE STG."RAL_ZAL_LOADING" 
 ADD COLUMN  "DTTM_INSERTED" TIMESTAMP NOT NULL DEFAULT now(), 
 ADD COLUMN  "DTTM_UPDATED" TIMESTAMP NOT NULL DEFAULT now(), 
 ADD COLUMN  "JOB_NAME" varchar(60) NOT NULL DEFAULT 'airflow', 
 ADD COLUMN  "DELETED_FLAG" bool NOT NULL DEFAULT false, 
 ADD COLUMN  "IS_ACTUAL" bool NOT NULL DEFAULT true;

NOTICE:  No result comment

NOTICE:  Status:  Technical fields were added to target

NOTICE:  Readable schema: RAW_EXT

NOTICE:  Insert fields: "MANDT",
"GJAHR",
"PORT",
"VES",
"ERDAT",
"ERZET",
"ERNAM",
"ARDAT",
"ARZET",
"ARNAM",
"RN",
"DTTM_INSERTED",
"DTTM_UPDATED",
"JOB_NAME",
"DELETED_FLAG",
"IS_ACTUAL"

NOTICE:  Select fields: "MANDT",
"GJAHR",
"PORT",
"VES",
"ERDAT",
"ERZET",
"ERNAM",
"ARDAT",
"ARZET",
"ARNAM",
"RN",
now(),
now(),
'airflow',
false,
true

NOTICE:  Insert query:  INSERT INTO STG."RAL_ZAL_LOADING"(
"MANDT",
"GJAHR",
"PORT",
"VES",
"ERDAT",
"ERZET",
"ERNAM",
"ARDAT",
"ARZET",
"ARNAM",
"RN",
"DTTM_INSERTED",
"DTTM_UPDATED",
"JOB_NAME",
"DELETED_FLAG",
"IS_ACTUAL")
 SELECT 
"MANDT",
"GJAHR",
"PORT",
"VES",
"ERDAT",
"ERZET",
"ERNAM",
"ARDAT",
"ARZET",
"ARNAM",
"RN",
now(),
now(),
'airflow',
false,
true
 FROM  RAW_EXT."RAL_ZAL_LOADING_READ";

NOTICE:  DML INSERT QUERY:  INSERT INTO STG."RAL_ZAL_LOADING"(
"MANDT",
"GJAHR",
"PORT",
"VES",
"ERDAT",
"ERZET",
"ERNAM",
"ARDAT",
"ARZET",
"ARNAM",
"RN",
"DTTM_INSERTED",
"DTTM_UPDATED",
"JOB_NAME",
"DELETED_FLAG",
"IS_ACTUAL")
 SELECT 
"MANDT",
"GJAHR",
"PORT",
"VES",
"ERDAT",
"ERZET",
"ERNAM",
"ARDAT",
"ARZET",
"ARNAM",
"RN",
now(),
now(),
'airflow',
false,
true
 FROM  RAW_EXT."RAL_ZAL_LOADING_READ";

NOTICE:  Value: 5

NOTICE:  Status: data was inserted to the target table

NOTICE:  QUERY CREATE WITH FIELDS:
select tech_etl.etl_source_to_greenplum_new(
    v_source_schema_name := 'SAPSR3',
    v_source_table_name := 'ZAL_LOADING',
    v_fields_list := 'MANDT,GJAHR,PORT,VES,ERDAT,ERZET,ERNAM,ARDAT,ARZET,ARNAM',
    v_target_schema_name := 'STG',
    v_target_table_name := 'RAL_ZAL_LOADING',
    v_server_id := '1',
    v_distribution_field := 'RN',
    v_pk := '"MANDT" || "GJAHR" || "PORT"'
);


source_schema_name: SAPSR3
source_table_name: ZAL_NORM_ST
fields: MANDT,GJAHR,WERKS,VES01,VES02,VES03,VES04,VES05,VES06,VES07,VES08,VES09,VES10,VES11,VES12,ERDAT,ERZET,ERNAM,ARDAT,ARZET,ARNAM
primary_key: MANDT, GJAHR, WERKS
distribution_field: RN
