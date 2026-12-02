drop table if exists tmp_mo_result;
create temp table tmp_mo_result as
select "AUFNR", "VORNR", "PSNFH", "POINT", flow_id, source_system, record_id, uuid, dt_insert
from (
    select
        aufnr as "AUFNR",
        vornr as "VORNR",
        (xpath('PSNFH/text()', xml_opmp))[1]::varchar as "PSNFH",
        (xpath('POINT/text()', xml_opmp))[1]::varchar as "POINT",
        flow_id, source_system, record_id, uuid, dt_insert
    from (
        select aufnr, vornr,
               unnest(xpath('ORDER_OPMP', xml_opr)) as xml_opmp,
               flow_id, source_system, record_id, uuid, dt_insert
        from tmp_mo_opr
    ) s
    union all
    select
        aufnr, vornr, null::varchar, null::varchar,
        flow_id, source_system, record_id, uuid, dt_insert
    from tmp_mo_opr
    where not xpath_exists('ORDER_OPMP', xml_opr)
) u
distributed randomly;

Этот вариант я не запускал. Если xpath_exists в вашей сборке не заработает, напишите, заменю на другой способ.

Проверка, что ничего не потеряно

Подсчёт прямо по сырому XML должен дать те же числа (331 232 / 3 592 215 / 351 810):

sql
select count(*) as docs,
       sum(coalesce(array_length(xpath('//Item', document_xml), 1), 0)) as items,
       sum(coalesce(array_length(xpath('//ORDER_OPR', document_xml), 1), 0)) as oprs,
       sum(coalesce(array_length(xpath('//ORDER_OPMP', document_xml), 1), 0)) as opmps
from landing."INPUT_DATA_FROM_SAPXI_IN"
where flow_id = 'SI_MaintenaceOrder_AI'
  and dt_insert >= current_date - 5;

Если числа сошлись, потерь на шагах нет. Если //ORDER_OPR и //ORDER_OPMP дадут больше, чем у вас в таблицах, значит, эти теги встречаются и вне Item или вложены, и тогда пришлите структуру.

Для регулярного запуска

Каждый прогон заново парсит около 2 ГБ XML. Если запрос будет идти по расписанию, лучше грузить инкрементально: брать только документы за последний день, класть результат в постоянную таблицу и делать delete + insert по окну (например, по record_id или dt_insert). Парсить 400 МБ в сутки гораздо дешевле, чем 2 ГБ за пять дней. Скажите, как будет использоваться результат, и подберу схему.

Claude Code входит в состав этого приложения
