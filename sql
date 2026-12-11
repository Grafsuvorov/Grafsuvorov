SHOW GRANTS FOR viz_superset_click_dev;
SQL Error [497] [07000]: Code: 497. DB::Exception: clicketl: Not enough privileges. To execute this query, it's necessary to have the grant SHOW USERS ON *.*. (ACCESS_DENIED) (version 24.3.3.102 (official build))
, server ClickHouseNode(addr=http:rgm-t-dwhclk01.hq.root.ad/<unresolved>:8443, db=dwh)@1356189977



sql
SELECT hostName() AS node, access_type, database, table, column
FROM clusterAllReplicas('CLUSTER_NAME', system.grants)
WHERE user_name = 'viz_superset_click_dev'
  AND table = 'transportation_alumina_shipment_from_port_comments_input'
ORDER BY node, column;
  SQL Error [701] [07000]: Code: 701. DB::Exception: Requested cluster 'CLUSTER_NAME' not found. (CLUSTER_DOESNT_EXIST) (version 24.3.3.102 (official build))
, server ClickHouseNode(addr=http:rgm-t-dwhclk01.hq.root.ad/<unresolved>:8443, db=dwh)@1356189977

