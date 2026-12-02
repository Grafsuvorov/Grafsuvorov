
drop table if exists tmp_mo_items;
create temp table tmp_mo_items as
select
    (xpath('AUFNR/text()', xml_item))[1]::varchar as aufnr,
    xml_item,
    flow_id, source_system, record_id, uuid, dt_insert
from (
    select
        unnest(xpath('//Item', document_xml)) as xml_item,
        flow_id, source_system, record_id, uuid, dt_insert
    from landing."INPUT_DATA_FROM_SAPXI_IN"
    where flow_id = 'SI_MaintenaceOrder_AI'
      and dt_insert >= current_date - 5
) s
distributed randomly;

select count(*) from tmp_mo_items;   -- контрольная точка --331232

-- 2. Одна строка на операцию (ORDER_OPR)
drop table if exists tmp_mo_opr;
create temp table tmp_mo_opr as
select
    aufnr,
    (xpath('VORNR/text()', xml_opr))[1]::varchar as vornr,
    xml_opr,
    flow_id, source_system, record_id, uuid, dt_insert
from (
    select
        aufnr,
        unnest(xpath('ORDER_OPR', xml_item)) as xml_opr,
        flow_id, source_system, record_id, uuid, dt_insert
    from tmp_mo_items
) s
distributed randomly;

select count(*) from tmp_mo_opr;     -- контрольная точка 3592215
drop table if exists tmp_mo_items;

-- 3. Одна строка на ORDER_OPMP: итог
drop table if exists tmp_mo_result;
create temp table tmp_mo_result as
select
    aufnr as "AUFNR",
    vornr as "VORNR",
    (xpath('PSNFH/text()', xml_opmp))[1]::varchar as "PSNFH",
    (xpath('POINT/text()', xml_opmp))[1]::varchar as "POINT",
    flow_id, source_system, record_id, uuid, dt_insert
from (
    select
        aufnr, vornr,
        unnest(xpath('ORDER_OPMP', xml_opr)) as xml_opmp,
        flow_id, source_system, record_id, uuid, dt_insert
    from tmp_mo_opr
) s
distributed randomly;

select count(*) from tmp_mo_result;  -- контрольная точка 351810
select * from tmp_mo_result;
090107709892	0040	0000	000000796920	SI_MaintenaceOrder_AI	BSP_RAL	2833924	00505601-0014-1fe1-babc-a5885350fdfb	2026-11-27 01:03:13.281
090107709892	0040	0000	000000796922	SI_MaintenaceOrder_AI	BSP_RAL	2833924	00505601-0014-1fe1-babc-a5885350fdfb	2026-11-27 01:03:13.281
drop table if exists tmp_mo_opr;

Замечания:


-- Размер данных
select count(*) as docs,
       round(sum(octet_length(document_xml::text)) / 1024.0 / 1024.0) as mb,
       max(octet_length(document_xml::text)) as max_doc_bytes
from landing."INPUT_DATA_FROM_SAPXI_IN"
where flow_id = 'SI_MaintenaceOrder_AI'
  and dt_insert >= current_date - 5; 1059	2027	3594184

-- Сколько Item в документе (на выборке, чтобы не упасть)
select max(cnt), round(avg(cnt), 1)
from (
    select array_length(xpath('//Item', document_xml), 1) as cnt
    from landing."INPUT_DATA_FROM_SAPXI_IN"
    where flow_id = 'SI_MaintenaceOrder_AI'
      and dt_insert >= current_date - 5
    limit 1000
) t; --800	312.3
