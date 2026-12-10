SELECT
    JSONExtractRaw(check_result, 'is_tolling_code') AS raw_value,
    nullif(JSONExtractFloat(check_result, 'is_tolling_code'), 0) AS old_value,
    JSONExtractBool(check_result, 'is_tolling_code') AS new_value,
    JSONExtract(check_result, 'is_tolling_code', 'Nullable(Bool)') AS nullable_value,
    count(*) AS cnt
FROM dm_view.check_result_detail
WHERE error_code = 'dq_sd0008'
GROUP BY 1, 2, 3, 4
