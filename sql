Gather Motion 8:1  (slice1; segments: 8)  (cost=0.00..2043502.66 rows=362794732 width=385)
  ->  Result  (cost=0.00..2043502.66 rows=45349342 width=385)
        ->  Result  (cost=0.00..147900.19 rows=453494 width=385)
              ->  Seq Scan on "INPUT_DATA_FROM_SAPXI_IN"  (cost=0.00..147900.19 rows=453494 width=385)
                    Filter: (((flow_id)::text = 'SI_MaintenaceOrder_AI'::text) AND ((dt_insert)::date >= '2026-11-27'::date))
Optimizer: Postgres query optimizer


with items as (
    select
        unnest(xpath('//Item', document_xml)) as xml_item,
        flow_id,
        source_system,
        record_id,
        uuid,
        dt_insert
    from
        landing."INPUT_DATA_FROM_SAPXI_IN"
    where
        flow_id = 'SI_MaintenaceOrder_AI'
        and dt_insert::date >= (current_date - interval '5 days')::date
)

select
    (xpath('AUFNR/text()', xml_item))[1]::varchar                         as "AUFNR",
    unnest(xpath('ORDER_OPR/VORNR/text()', xml_item))::varchar            as "VORNR",
    unnest(xpath('ORDER_OPR/ORDER_OPMP/PSNFH/text()', xml_item))::varchar as "PSNFH",
    unnest(xpath('ORDER_OPR/ORDER_OPMP/POINT/text()', xml_item))::varchar as "POINT",
    flow_id,
    source_system,
    record_id,
    uuid,
    dt_insert
from
    items
