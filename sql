select "VORNR", "PSNFH", "POINT"
from tmp_cmp_orig
where "AUFNR" = '201404332057'
  and uuid = '00505601-0f27-1fd1-bad6-1b0f84795d3c'
  and "VORNR" = '0090'
order by "PSNFH", "POINT";

Ожидаю 128 строк. А этот запрос подсчитает, сколько из них верные:

sql
select count(*) as rows_in_orig,
       count(n."POINT") as rows_that_are_correct
from tmp_cmp_orig o
left join tmp_mo_result n
       on n."AUFNR" = o."AUFNR"
      and n.uuid = o.uuid
      and n."VORNR" = o."VORNR"
      and n."PSNFH" = o."PSNFH"
      and n."POINT" = o."POINT"
where o."AUFNR" = '201404332057'
  and o.uuid = '00505601-0f27-1fd1-bad6-1b0f84795d3c'
  and o."VORNR" = '0090';
