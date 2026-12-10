SELECT
    toTypeName(check_result) AS source_type,
    toTypeName(
        JSONExtractFloat(check_result, 'is_tolling_code')
    ) AS float_type,
    toTypeName(
        nullif(JSONExtractFloat(check_result, 'is_tolling_code'), 0)
    ) AS old_type,
    toTypeName(
        JSONExtractBool(check_result, 'is_tolling_code')
    ) AS new_type
FROM dm_view.check_result_detail
WHERE error_code = 'dq_sd0008'
LIMIT 1;
