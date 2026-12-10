SQL Error [80] [07000]: Code: 80. DB::Exception: Query from view dm_view.dq_sd0522 returned Nullable column having not Nullable type in structure. If query from view has JOIN, it may be cause by different values of 'join_use_nulls' setting. You may explicitly specify 'join_use_nulls' in 'CREATE VIEW' query to avoid this error. (INCORRECT_QUERY) (version 24.3.3.102 (official build))
, server ClickHouseNode(addr=http:10.66.229.219/<unresolved>:443, db=dm)@-1995466266

  SQL Error [80] [07000]: Code: 80. DB::Exception: Query from view dm_view.dq_sd0522 returned Nullable column having not Nullable type in structure. If query from view has JOIN, it may be cause by different values of 'join_use_nulls' setting. You may explicitly specify 'join_use_nulls' in 'CREATE VIEW' query to avoid this error. (INCORRECT_QUERY) (version 24.3.3.102 (official build))
, server ClickHouseNode(addr=http:10.66.229.219/<unresolved>:443, db=dm)@-1995466266

check_result	start_dttm	DateTime
check_result	model_name	String
check_result	error_code	Nullable(String)
check_result_detail	check_dttm	DateTime
check_result_detail	start_dttm	Nullable(DateTime)
check_result_detail	model_name	String
check_result_detail	error_code	String
