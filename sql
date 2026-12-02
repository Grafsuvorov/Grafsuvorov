select count(*) as docs,
       sum(coalesce(array_length(xpath('//Item', document_xml), 1), 0)) as items,
       sum(coalesce(array_length(xpath('//ORDER_OPR', document_xml), 1), 0)) as oprs,
       sum(coalesce(array_length(xpath('//ORDER_OPMP', document_xml), 1), 0)) as opmps
from landing."INPUT_DATA_FROM_SAPXI_IN"
where flow_id = 'SI_MaintenaceOrder_AI'
  and dt_insert >= current_date - 5; 1059	331232	3592215	351810
