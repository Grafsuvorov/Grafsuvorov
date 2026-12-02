-- 1. Выборка документов
drop table if exists tmp_cmp_docs;
create temp table tmp_cmp_docs as
select uuid
from landing."INPUT_DATA_FROM_SAPXI_IN"
where flow_id = 'SI_MaintenaceOrder_AI'
  and dt_insert >= current_date - 5
order by random()
limit 5
distributed randomly;

-- 2. Исходный запрос на этой выборке
drop table if exists tmp_cmp_orig;
create temp table tmp_cmp_orig as
with items as (
    select
        unnest(xpath('//Item', document_xml)) as xml_item,
        flow_id, source_system, record_id, uuid, dt_insert
    from landing."INPUT_DATA_FROM_SAPXI_IN"
    where flow_id = 'SI_MaintenaceOrder_AI'
      and uuid in (select uuid from tmp_cmp_docs)
)
select
    (xpath('AUFNR/text()', xml_item))[1]::varchar                         as "AUFNR",
    unnest(xpath('ORDER_OPR/VORNR/text()', xml_item))::varchar            as "VORNR",
    unnest(xpath('ORDER_OPR/ORDER_OPMP/PSNFH/text()', xml_item))::varchar as "PSNFH",
    unnest(xpath('ORDER_OPR/ORDER_OPMP/POINT/text()', xml_item))::varchar as "POINT",
    flow_id, source_system, record_id, uuid, dt_insert
from items
distributed randomly;

-- 3. Сравнение с новым результатом (tmp_mo_result)
select
    (select count(*) from tmp_cmp_orig) as rows_orig,
    (select count(*) from tmp_mo_result
     where uuid in (select uuid from tmp_cmp_docs)) as rows_new;

select 'only_orig' as src, * from (
    select * from tmp_cmp_orig
    except
    select * from tmp_mo_result where uuid in (select uuid from tmp_cmp_docs)
) a
union all
select 'only_new', * from (
    select * from tmp_mo_result where uuid in (select uuid from tmp_cmp_docs)
    except
    select * from tmp_cmp_orig
) b;

tmp_mo_result существует только в той сессии, где вы запускали три шага. Если сессию закрывали, запустите шаги 1–3 заново, тогда таблица появится.

Как читать результат:

only_orig пусто, число строк одинаковое. На этих документах оба запроса дают одно и то же.
В only_orig есть строки. Это лишние пары исходного запроса. Возьмите один AUFNR оттуда и посмотрите его в XML: увидите, что точка приписана не той операции, которой принадлежит.
В only_new есть строки. Такого быть не должно. Если появятся, пришлите, разберём.

EXCEPT убирает дубли, поэтому по числу строк исходного запроса (rows_orig) тоже видно, насколько он раздувает результат.

Пришлите, что получилось в only_orig и only_new (хотя бы несколько строк) и счётчики rows_orig и rows_new.
