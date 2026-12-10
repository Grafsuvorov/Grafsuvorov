	nullif(JSONExtractFloat(d.check_result, 'is_tolling_code'), 0) as is_tolling_code,
		nullif(JSONExtractFloat(d.check_result, 'is_invoice_return_code'), 0) as is_invoice_return_code,
  		JSONExtractBool(d.check_result, 'is_tolling_code') as is_tolling_code,
		JSONExtractBool(d.check_result, 'is_invoice_return_code') as is_invoice_return_code,
