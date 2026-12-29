table_name: transportation_alumina_in_transit
table_schema: dm
table_id: 7921
source_id: 15
source_type: GREENPLUM
flag_has_views: false
table_load_mode: TRUNCATE_INIT
job_id: 9
job_name: ODS_VIEW_ZSD324K
table_loading_index: 1
entity_id: 9
entity_name: SALES_MARGIN
object_type: TABLE
table_load_interval:
  days: 1
  hours: 0
  minutes: 0
  seconds: 0
flag_waiting_dag_finished: false
start_date: '2024-12-22 04:00:00'
sql_query_recreate_init: meta_info/database/greenplum/schema_name/tech_etl/etl_loads_entity/SALES_MARGIN/dm/transportation_alumina_in_transit/sql_query_recreate_init.sql
sql_query_insert_init: meta_info/database/greenplum/schema_name/tech_etl/etl_loads_entity/SALES_MARGIN/dm/transportation_alumina_in_transit/sql_query_insert_init.sql
sql_query_truncate: meta_info/database/greenplum/schema_name/tech_etl/etl_loads_entity/SALES_MARGIN/dm/transportation_alumina_in_transit/sql_query_truncate.sql
depends_on:
  dict_dds:
    - plant_and_subsidiary
  dm:
    - transportation_alumina_transit_russia_detailed
verification:
  - business:
      - dq_sd0007
      - dq_sd0008
key_attributes:
  - dt_report
  - plant_code


drop table if exists dm.transportation_alumina_in_transit cascade;

create table if not exists dm.transportation_alumina_in_transit
(
	dt_report date null,
	plant_code varchar null,
	plant_name varchar null,
	net_weight numeric (14, 3) null,
	dttm_inserted timestamp not null default now(),
	dttm_updated timestamp not null default now(),
	job_name varchar(60) not null default 'airflow'::character varying,
	deleted_flag bool not null default false
)
with (
	appendonly = true,
	orientation = column,
	compresstype = zstd,
	compresslevel = 3
)
distributed by (dt_report, plant_code);


comment on table dm.transportation_alumina_in_transit is 'Витрина - Глинозем в пути по России (исторический объем)';
comment on column dm.transportation_alumina_in_transit.dt_report is 'Дата отчета | Дата отчета | dm.transportation_alumina_transit_russia_detailed.dt_report LE.SG000039';
comment on column dm.transportation_alumina_in_transit.plant_code is 'Завод (код) | Завод (код) | dm.transportation_alumina_transit_russia_detailed.plant_of_destination_code LE.SG000040';
comment on column dm.transportation_alumina_in_transit.plant_name is 'Завод (Наименование) | Завод (Наименование) | dict_dds.plant_and_subsidiary.plant_short_name LE.SG000041';
comment on column dm.transportation_alumina_in_transit.net_weight is 'Исторический объем,т | Исторический объем,т | dm.transportation_alumina_transit_russia_detailed.actual_net_weight LE.SG000042';



truncate table dm.transportation_alumina_in_transit;

insert into dm.transportation_alumina_in_transit (
	dt_report,
	plant_code,
	plant_name,
	net_weight
)

select
	base.dt_report as dt_report, -- LE.SG000039
	base.plant_of_destination_code as plant_code, -- LE.SG000040
	min(pas.plant_short_name) as plant_name, -- LE.SG000041
	sum(base.actual_net_weight) as net_weight -- LE.SG000042
from
	dm.transportation_alumina_transit_russia_detailed as base
left join dict_dds.plant_and_subsidiary as pas on
	pas.plant_code = base.plant_of_destination_code
where
	base.dt_report between (current_date - interval '30 days') and current_date
group by
	base.dt_report,
	base.plant_of_destination_code;
