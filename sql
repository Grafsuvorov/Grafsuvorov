-- 0. Операции одного заказа (97 строк)
drop table if exists tmp_one_order;
create temp table tmp_one_order as
select unnest(xpath('ORDER_OPR', xml_item)) as xml_opr
from (
    select unnest(xpath('//Item', document_xml)) as xml_item
    from landing."INPUT_DATA_FROM_SAPXI_IN"
    where uuid = '00505601-0f27-1fd1-bad6-1b0f84795d3c'
) i
where (xpath('AUFNR/text()', xml_item))[1]::text = '201404332057'
distributed randomly;

Запрос 1. Операции и сколько у каждой точек:

sql
select
    (xpath('VORNR/text()', xml_opr))[1]::varchar as vornr,
    (xpath('LTXA1/text()', xml_opr))[1]::varchar as operation_text,
    coalesce(array_length(xpath('ORDER_OPMP', xml_opr), 1), 0) as points_count
from tmp_one_order
order by 1;

Ожидаю 97 строк. У большинства операций 1 точка, у 0090 и 0100 по 2, у 0420, 0450, 0470, 0480 и 0490 по 6, а у 0660 и 0970 ноль.

Запрос 2. Сами точки, по одной строке на точку:

sql
select
    vornr,
    operation_text,
    (xpath('PSNFH/text()', xml_opmp))[1]::varchar as psnfh,
    (xpath('POINT/text()', xml_opmp))[1]::varchar as point
from (
    select
        (xpath('VORNR/text()', xml_opr))[1]::varchar as vornr,
        (xpath('LTXA1/text()', xml_opr))[1]::varchar as operation_text,
        unnest(xpath('ORDER_OPMP', xml_opr)) as xml_opmp
    from tmp_one_order
) s
order by vornr, psnfh;

Ожидаю 128 строк. Это ровно то, что даёт новый запрос, без двух пустых строк для операций 0660 и 0970. Например, для 0090 будет так:

vornr	operation_text	psnfh	point
0090	Произвести замер РЛ, РШ ВВ-21	0010	000000327429
0090	Произвести замер РЛ, РШ ВВ-21	0020	000000327437

Запрос 3. Как это выглядит в самом XML (операция 0090):

sql
select xml_opr::text
from tmp_one_order
where (xpath('VORNR/text()', xml_opr))[1]::text = '0090';

В выводе вы увидите одну операцию <ORDER_OPR>, внутри которой два вложенных блока <ORDER_OPMP> (в каждом PSNFH и POINT). Эти вложенные блоки я и называл «точками».

Чтобы увидеть то же самое по другой операции или заказу, замените '0090' или номер заказа в нулевом шаге.
