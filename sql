create view dm_view.dq_sd0008 on cluster '{cluster}' AS
  	with last_check_dttm AS (
  		select
  			error_code,
  			model_name,
  			argMax(start_dttm, start_dttm) AS check_dttm
  		from dm_view.check_result
  		where error_code = 'dq_sd0008'
  		group by error_code, model_name
  	)
  	select
  		d.error_code as error_code, -- ID проверки
  		dqe.error_short_name as error_short_name, -- Краткое наименование
  		dqe.error_full_name,
  		business_area_code,
  		error_type_code,
  		severity_type_code,
  		error_description_text,
  		error_algorithm_text,
  		table_source_code,
  		table_log_code,
  		nullif(JSONExtractString(d.check_result, 'invoice_document_code'), 'None') as invoice_document_code,
  		parseDateTimeBestEffortOrNull(nullif(JSONExtractString(d.check_result, 'dt_realization_invoice'),'')) as dt_realization_invoice,
  		nullif(JSONExtractString(d.check_result, 'dt_realization_invoice_yyyy'), 'None') as dt_realization_invoice_yyyy,
  		nullif(JSONExtractString(d.check_result, 'unit_balance_code'), 'None') as unit_balance_code,
  		nullif(JSONExtractString(d.check_result, 'financial_document_fiscal_year'), 'None') as financial_document_fiscal_year,
  		nullif(JSONExtractString(d.check_result, 'dt_shipment_yyyy'), 'None') as dt_shipment_yyyy,
  		nullif(JSONExtractString(d.check_result, 'plant_producer_code'), 'None') as plant_producer_code,
  		nullif(JSONExtractString(d.check_result, 'material_code'), 'None') as material_code,
  		nullif(JSONExtractString(d.check_result, 'producer_name'), 'None') as producer_name,
  		nullif(JSONExtractString(d.check_result, 'market_in_shipment_name'), 'None') as market_in_shipment_name,
  		nullif(JSONExtractFloat(d.check_result, 'invoice_position_weight_net_with_wirerod'), 0) as invoice_position_weight_net_with_wirerod,
  		nullif(JSONExtractString(d.check_result, 'invoice_material_form_name'), 'None') as invoice_material_form_name,
  		nullif(JSONExtractString(d.check_result, 'relation_type_code'), 'None') as relation_type_code,
  		nullif(JSONExtractString(d.check_result, 'country_of_consignee_name'), 'None') as country_of_consignee_name,
  		nullif(JSONExtractString(d.check_result, 'region_of_consignee_name'), 'None') as region_of_consignee_name,
  		nullif(JSONExtractString(d.check_result, 'buyer_name'), 'None') as buyer_name,
  		JSONExtractBool(d.check_result, 'is_tolling_code') as is_tolling_code,
		JSONExtractBool(d.check_result, 'is_invoice_return_code') as is_invoice_return_code,
		nullif(JSONExtractFloat(d.check_result, 'revenue_amount'), 0) as revenue_amount,
  		nullif(JSONExtractFloat(d.check_result, 'invoice_position_gross_weight'), 0) as invoice_position_gross_weight,
  		nullif(JSONExtractFloat(d.check_result, 'cost_price'), 0) as cost_price,
  		nullif(JSONExtractFloat(d.check_result, 'margin_percentage'), 0) as margin_percentage,
  		d.check_dttm as dttm_inserted,
  		d.check_dttm as dttm_updated,
  		'dbt_dq' as job_name,
  		false as deleted_flag
	from dm_view.check_result_detail as d
  	inner join last_check_dttm as ls
  		on ls.error_code = d.error_code
  		and ls.check_dttm = d.check_dttm
  		and ls.model_name = d.model_name
  	left join dm_view.dq_error as dqe
  		on dqe.error_code = d.error_code
  	where d.error_code = 'dq_sd0008';
