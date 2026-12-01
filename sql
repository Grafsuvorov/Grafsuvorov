dm_view.transportation_metal_shipment_plan_vs_actual
dm/dm.transportation_metal_shipment_plan_vs_actual.sql

drop table if exists dm.transportation_metal_shipment_plan_vs_actual cascade;

create table if not exists dm.transportation_metal_shipment_plan_vs_actual (
    dt_report                         date,
    plant_code                        varchar,
    plant_name                        varchar,
    market_in_sales_order_code        varchar,
    market_in_sales_order_name        varchar,
    customer_code                     varchar,
    customer_name                     varchar,
    transport_hub_code                varchar,
    transport_hub_name                varchar,
    metal_group_code                  varchar,
    metal_group_name                  varchar,
    material_shape_code               varchar,
    material_shape_name               varchar,
    transport_type_code               varchar,
    transport_type_name               varchar,
    shipment_type_code                varchar,
    adj0_net_weight                   numeric(15,3),
    adj1_net_weight                   numeric(15,3),
    adj2_net_weight                   numeric(15,3),
    adj4_net_weight                   numeric(15,3),
    adj5_net_weight                   numeric(15,3),
    actual_net_weight                 numeric(15,3),
    container_train_adj5_plan_quantity     numeric,
    container_train_actual_quantity        numeric,
    container_train_adj5_plan_monthly_quantity numeric,
    container_train_adj5_plan_mtd_quantity     numeric,
    container_train_actual_mtd_quantity        numeric,
    container_train_plan_vs_actual_mtd_quantity numeric,
    railcar_actual_quantity           numeric,
    railcar_detached_actual_quantity  numeric,
    dttm_inserted                     timestamp   not null default now(),
    dttm_updated                      timestamp   not null default now(),
    job_name                          varchar(60) not null default 'airflow',
    deleted_flag                      bool        not null default false
)
with (
    appendonly    = true,
    orientation   = column,
    compresstype  = zstd,
    compresslevel = 3
)
distributed by (dt_report);

comment on table dm.transportation_metal_shipment_plan_vs_actual is 'Отгрузка готовой продукции. План и факт';

comment on column dm.transportation_metal_shipment_plan_vs_actual.dt_report is 'Дата отчета | Дата отчета | dds.sales_shipment_schedule.dt_shipment_schedule, dm.sales_shipment_from_plant.dt_shipment';
comment on column dm.transportation_metal_shipment_plan_vs_actual.plant_code is 'Завод (код) | Завод (код) | dds.sales_shipment_schedule.plant_code, dm.sales_shipment_from_plant.plant_producer_code';
comment on column dm.transportation_metal_shipment_plan_vs_actual.plant_name is 'Завод | Завод | dict_dds.plant_and_subsidiary.plant_short_name';
comment on column dm.transportation_metal_shipment_plan_vs_actual.market_in_sales_order_code is 'Рынок сбыта (код) | Рынок сбыта (код | null';
comment on column dm.transportation_metal_shipment_plan_vs_actual.market_in_sales_order_name is 'Рынок сбыта | Рынок сбыта | null';
comment on column dm.transportation_metal_shipment_plan_vs_actual.customer_code is 'Заказчик (код) | Заказчик (код) | null';
comment on column dm.transportation_metal_shipment_plan_vs_actual.customer_name is 'Заказчик | Заказчик | null';
comment on column dm.transportation_metal_shipment_plan_vs_actual.transport_hub_code is 'Транспортный узел (код) | Транспортный узел (код) | null';
comment on column dm.transportation_metal_shipment_plan_vs_actual.transport_hub_name is 'Транспортный узел | Транспортный узел | null';
comment on column dm.transportation_metal_shipment_plan_vs_actual.metal_group_code is 'Группа металла (код) | Группа металла (код) | null';
comment on column dm.transportation_metal_shipment_plan_vs_actual.metal_group_name is 'Группа металла | Группа металла | null';
comment on column dm.transportation_metal_shipment_plan_vs_actual.material_shape_code is 'Форма металла (код) | Форма металла (код) | null';
comment on column dm.transportation_metal_shipment_plan_vs_actual.material_shape_name is 'Форма металла | Форма металла | null';
comment on column dm.transportation_metal_shipment_plan_vs_actual.transport_type_code is 'Вид ТС (код) | Вид ТС (код) | dds.sales_shipment_schedule.transport_type_code, dm.sales_shipment_from_plant.transport_railcar_type_code';
comment on column dm.transportation_metal_shipment_plan_vs_actual.transport_type_name is 'Вид ТС | Вид ТС | dict_dds.transport_transfer_type_texts.transport_transfer_type_name';
comment on column dm.transportation_metal_shipment_plan_vs_actual.shipment_type_code is 'Вид отгрузки (код) | Вид отгрузки (код) | dds.sales_shipment_schedule.shipment_type_code, ods.map_delivery_document_attributes_keys_ral.shipment_type_code';
comment on column dm.transportation_metal_shipment_plan_vs_actual.adj0_net_weight is 'Кор.0, тонн | Кор.0, тонн | Расчетное из dds.sales_shipment_schedule.shipment_schedule_version_code, dds.sales_shipment_schedule.net_weight';
comment on column dm.transportation_metal_shipment_plan_vs_actual.adj1_net_weight is 'Кор.1, тонн | Кор.1, тонн | Расчетное из dds.sales_shipment_schedule.shipment_schedule_version_code, dds.sales_shipment_schedule.net_weight';
comment on column dm.transportation_metal_shipment_plan_vs_actual.adj2_net_weight is 'Кор.2, тонн | Кор.2, тонн | Расчетное из dds.sales_shipment_schedule.shipment_schedule_version_code, dds.sales_shipment_schedule.net_weight';
comment on column dm.transportation_metal_shipment_plan_vs_actual.adj4_net_weight is 'Кор.текущая, тонн | Кор.текущая, тонн | Расчетное из dds.sales_shipment_schedule.shipment_schedule_version_code, dds.sales_shipment_schedule.net_weight';
comment on column dm.transportation_metal_shipment_plan_vs_actual.adj5_net_weight is 'Кор.актуальная, тонн | Кор.актуальная, тонн | Расчетное из dds.sales_shipment_schedule.shipment_schedule_version_code, dds.sales_shipment_schedule.net_weight';
comment on column dm.transportation_metal_shipment_plan_vs_actual.actual_net_weight is 'Факт, тонн | Факт, тонн | dm.sales_shipment_from_plant.weight_net';
comment on column dm.transportation_metal_shipment_plan_vs_actual.container_train_adj5_plan_quantity is 'Количество контейнерных поездов (план) | Плановое количество контейнерных поездов на дату dt_report | dds.sales_shipment_schedule.transport_quantity';
comment on column dm.transportation_metal_shipment_plan_vs_actual.container_train_actual_quantity is
'Количество контейнерных поездов (факт) | Фактическое количество контейнерных поездов на дату dt_report | Расчетное на основе dm.sales_shipment_from_plant.plant_producer_code, dm.sales_shipment_from_plant.dt_shipment, dm.sales_shipment_from_plant.transport_railcar_type_code, ods.map_delivery_document_attributes_keys_ral.transport_departure_hub_code, ods.map_delivery_document_attributes_keys_ral.shipment_type_code';
comment on column dm.transportation_metal_shipment_plan_vs_actual.container_train_adj5_plan_monthly_quantity is 'План контейнерных поездов на месяц | Сумма планового количества контейнерных поездов за весь месяц по dt_report | Расчетное из dm.transportation_metal_shipment_plan_vs_actual.container_train_adj5_plan_quantity';
comment on column dm.transportation_metal_shipment_plan_vs_actual.container_train_adj5_plan_mtd_quantity is 'План контейнерных поездов MTD | Сумма планового количества контейнерных поездов с 1 числа месяца по dt_report | Расчетное из dm.transportation_metal_shipment_plan_vs_actual.container_train_adj5_plan_quantity';
comment on column dm.transportation_metal_shipment_plan_vs_actual.container_train_actual_mtd_quantity is 'Факт контейнерных поездов MTD | Сумма фактического количества контейнерных поездов с 1 числа месяца по dt_report | Расчетное из dm.transportation_metal_shipment_plan_vs_actual.container_train_actual_quantity';
comment on column dm.transportation_metal_shipment_plan_vs_actual.container_train_plan_vs_actual_mtd_quantity is 'Отклонение MTD | Факт MTD - План MTD по контейнерным поездам | Расчетное';
comment on column dm.transportation_metal_shipment_plan_vs_actual.railcar_actual_quantity is 'Количество вагонов (факт) | Общее фактическое количество вагонов на дату dt_report | Расчетное (сумма строк в группировке по релевантным аналитикам)';
comment on column dm.transportation_metal_shipment_plan_vs_actual.railcar_detached_actual_quantity is 'Количество брошенных вагонов (факт) | Количество брошенных вагонов на дату dt_report | Расчетное на основе dm_calc.sd_sales_main_scm.delivery_number_of_producer_plant';

-- полномочия для Clickhouse
grant on cluster '{cluster}' select on dm.transportation_metal_shipment_plan_vs_actual to navigator;

insert into dm.transportation_metal_shipment_plan_vs_actual (
    dt_report,
    plant_code,
    plant_name,
    market_in_sales_order_code,
    market_in_sales_order_name,
    customer_code,
    customer_name,
    transport_hub_code,
    transport_hub_name,
    metal_group_code,
    metal_group_name,
    material_shape_code,
    material_shape_name,
    transport_type_code,
    transport_type_name,
    shipment_type_code,
    adj0_net_weight,
    adj1_net_weight,
    adj2_net_weight,
    adj4_net_weight,
    adj5_net_weight,
    actual_net_weight,
    container_train_adj5_plan_quantity,
    container_train_actual_quantity,
    container_train_adj5_plan_monthly_quantity,
    container_train_adj5_plan_mtd_quantity,
    container_train_actual_mtd_quantity,
    container_train_plan_vs_actual_mtd_quantity,
    railcar_actual_quantity,
    railcar_detached_actual_quantity
)
with delivery_documents as (
	select
		ddh.delivery_code as delivery_code,
		ddh.dt_shipment as dt_shipment,
		ddh.transport_railcar_type_code as transport_railcar_type_code,
		ddp.plant_producer_code as plant_producer_code,
		ddp.weight_net as weight_net,
		ddp.is_shipped_from_plant_code
	from dds.delivery_document_header as ddh
	left join dds.delivery_document_position as ddp
		on ddp.delivery_code = ddh.delivery_code
	where ddp.is_shipped_from_plant_code = 'X'
		and ddp.plant_producer_code is not null
),
plan_fact_detailed as (
	select
		plan."calday" as dt_report,
		ub.plant_code as plant_code,
		plan."/bic/zknoterw" as transport_departure_hub_code,
		coalesce(plan."/bic/sbknotebr", plan."/bic/zknote") as transport_destination_hub_code,
		plan."/bic/ztraty" as transport_type_code,
		(case when plan."/bic/zsndtyp2" = '1' then '01' else plan."/bic/zsndtyp2" end) as shipment_type_code,
		sum(case when plan."/bic/zncorr" = '00001' then "/bic/zweight" else 0 end) as adj0_net_weight,
		sum(case when plan."/bic/zncorr" = '00002' then "/bic/zweight" else 0 end) as adj1_net_weight,
		sum(case when plan."/bic/zncorr" = '00003' then "/bic/zweight" else 0 end) as adj2_net_weight,
		sum(case when plan."/bic/zncorr" = '00004' then "/bic/zweight" else 0 end) as adj4_net_weight,
		sum(case when plan."/bic/zncorr" = '00005' then "/bic/zweight" else 0 end) as adj5_net_weight,
		0 as actual_net_weight,
		0 as railcar_actual_quantity,
		0 as railcar_detached_actual_quantity
	from ods."/bic/asb_do00800" as plan
	left join dict_dds.unit_budget as ub
		on ub.unit_budget_code = plan."/bic/zpbe"
	where "/bic/zversion" = '404'
		and "/bic/zweight" <> 0
	group by plan."calday",
			 ub.plant_code,
			 plan."/bic/zknoterw",
			 coalesce(plan."/bic/sbknotebr", plan."/bic/zknote"),
			 plan."/bic/ztraty",
			 case 
			 	when plan."/bic/zsndtyp2" = '1' then '01'
			 	else plan."/bic/zsndtyp2"
			 end
	union all
	select
		fsal.dt_shipment as dt_report,
		fsal.plant_producer_code as plant_code,
		mddak.transport_departure_hub_code as transport_departure_hub_code,
		mddak.transport_destination_hub_code_rf as transport_destination_hub_code,
		fsal.transport_railcar_type_code as transport_type_code,
		mddak.shipment_type_code as shipment_type_code,
		0 as adj0_net_weight,
		0 as adj1_net_weight,
		0 as adj2_net_weight,
		0 as adj4_net_weight,
		0 as adj5_net_weight,
		sum(fsal.weight_net) as actual_net_weight,
		count(*) filter (where mddak.shipment_type_code != '01') as railcar_actual_quantity,
		count(ssms.delivery_number_of_producer_plant) as railcar_detached_actual_quantity
	from delivery_documents as fsal
	left join ods.map_delivery_document_attributes_keys_ral as mddak
		on mddak.delivery_code = fsal.delivery_code
	left join (select delivery_number_of_producer_plant from dm_calc.sd_sales_main_scm where railway_movement_status_name = 'БРОШ' group by delivery_number_of_producer_plant) as ssms
		on ssms.delivery_number_of_producer_plant = fsal.delivery_code
	where dt_shipment >= '2022-01-01'
	group by fsal.dt_shipment,
			 fsal.plant_producer_code,
			 mddak.transport_departure_hub_code,
			 mddak.transport_destination_hub_code_rf,
			 fsal.transport_railcar_type_code,
			 mddak.shipment_type_code
),
plan_fact_aggregated as (
	select
		pfd.dt_report as dt_report,
		pfd.plant_code as plant_code,
		pfd.transport_departure_hub_code as transport_departure_hub_code,
		pfd.transport_destination_hub_code as transport_destination_hub_code,
		pfd.transport_type_code as transport_type_code,
		pfd.shipment_type_code as shipment_type_code,
		sum(pfd.adj0_net_weight) as adj0_net_weight,
		sum(pfd.adj1_net_weight) as adj1_net_weight,
		sum(pfd.adj2_net_weight) as adj2_net_weight,
		sum(pfd.adj4_net_weight) as adj4_net_weight,
		sum(pfd.adj5_net_weight) as adj5_net_weight,
		sum(pfd.actual_net_weight) as actual_net_weight,
		sum(pfd.railcar_actual_quantity) as railcar_actual_quantity,
		sum(pfd.railcar_detached_actual_quantity) as railcar_detached_actual_quantity
	from plan_fact_detailed as pfd
	group by pfd.dt_report,
			 pfd.plant_code,
			 pfd.transport_departure_hub_code,
			 pfd.transport_destination_hub_code,
			 pfd.transport_type_code,
			 pfd.shipment_type_code
),
plan_fact_aggregated_adv as (
	select
		pfa.dt_report as dt_report,
		pfa.plant_code as plant_code,
		pfa.transport_type_code as transport_type_code,
		pfa.shipment_type_code as shipment_type_code,
		sum(pfa.adj0_net_weight) as adj0_net_weight,
		sum(pfa.adj1_net_weight) as adj1_net_weight,
		sum(pfa.adj2_net_weight) as adj2_net_weight,
		sum(pfa.adj4_net_weight) as adj4_net_weight,
		sum(pfa.adj5_net_weight) as adj5_net_weight,
		sum(pfa.actual_net_weight) as actual_net_weight,
		coalesce(sum(ct.container_train_adj5_plan_quantity), 0) as container_train_adj5_plan_quantity,
		coalesce(sum(ct.container_train_actual_quantity), 0) as container_train_actual_quantity,
		sum(pfa.railcar_actual_quantity) as railcar_actual_quantity,
		sum(pfa.railcar_detached_actual_quantity) as railcar_detached_actual_quantity
	from plan_fact_aggregated as pfa
	left join dds.container_train_aluminium_shipment as ct
		on ct.plant_code = pfa.plant_code
		and ct.dt_shipment = pfa.dt_report
		and ct.transport_departure_hub_code = pfa.transport_departure_hub_code
		and ct.transport_destinatiation_hub_code = pfa.transport_destination_hub_code
		and pfa.shipment_type_code = 'X5'
	group by pfa.dt_report,
			 pfa.plant_code,
			 pfa.transport_type_code,
			 pfa.shipment_type_code
)
select
	agg.dt_report as dt_report,
	agg.plant_code as plant_code,
	pnam.plant_short_name as plant_name,
	null as market_in_sales_order_code,
	null as market_in_sales_order_name,
	null as customer_code,
	null as customer_name,
	null as transport_hub_code,
	null as transport_hub_name,
	null as metal_group_code,
	null as metal_group_name,
	null as material_shape_code,
	null as material_shape_name,
	agg.transport_type_code as transport_type_code,
	trt.transport_transfer_type_name as transport_type_name,
	agg.shipment_type_code as shipment_type_code,
	agg.adj0_net_weight as adj0_net_weight,
	agg.adj1_net_weight as adj1_net_weight,
	agg.adj2_net_weight as adj2_net_weight,
	agg.adj4_net_weight as adj4_net_weight,
	agg.adj5_net_weight as adj5_net_weight,
	agg.actual_net_weight as actual_net_weight,
	agg.container_train_adj5_plan_quantity as container_train_adj5_plan_quantity,
	agg.container_train_actual_quantity as container_train_actual_quantity,
    sum(agg.container_train_adj5_plan_quantity)
        over (partition by date_trunc('month', agg.dt_report))
                                                    as container_train_adj5_plan_monthly_quantity,
    sum(agg.container_train_adj5_plan_quantity)
        over (partition by date_trunc('month', agg.dt_report)
              order by agg.dt_report
              range between unbounded preceding and current row)
                                                    as container_train_adj5_plan_mtd_quantity,
    sum(agg.container_train_actual_quantity)
        over (partition by date_trunc('month', agg.dt_report)
              order by agg.dt_report
              range between unbounded preceding and current row)
                                                    as container_train_actual_mtd_quantity,
    -- Откл. MTD = Факт MTD - План MTD
    sum(agg.container_train_actual_quantity)
        over (partition by date_trunc('month', agg.dt_report)
              order by agg.dt_report
              range between unbounded preceding and current row)
    - sum(agg.container_train_adj5_plan_quantity)
        over (partition by date_trunc('month', agg.dt_report)
              order by agg.dt_report
              range between unbounded preceding and current row)
                                                    as container_train_plan_vs_actual_mtd_quantity,
	agg.railcar_actual_quantity as railcar_actual_quantity,
	agg.railcar_detached_actual_quantity as railcar_detached_actual_quantity
from plan_fact_aggregated_adv as agg
left join dict_dds.plant_and_subsidiary as pnam
	on pnam.plant_code = agg.plant_code
left join dict_dds.transport_transfer_type_texts as trt
	on trt.transport_transfer_type_code = agg.transport_type_code
	and trt.language_code = 'R'
;
