dq_ods_s_rusalcloseinv_ral_s_duplicates.sql

{{- config(
    error_code         = 'dq_all0001',
    detail_store_flag  = true,
    detail_store_limit = none,
    check_type         = 'duplicates',
    check_columns      = ['vbeln', 'bukrs', 'belnr', 'gjahr', 'budat', 'closetype'],
    tags               = ['dq', 'technical', 'duplicates'],
    alias              = "/rusal/closeinv_ral"
    ) -}}
