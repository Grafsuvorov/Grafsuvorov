Где хранится пользователь и как называется кластер:

sql
SELECT name, storage FROM system.users WHERE name = 'viz_superset_click_dev';
SELECT DISTINCT cluster FROM system.clusters;

Если storage равен local_directory или users_xml, права локальные для каждой ноды. Если replicated, права синхронизируются через Keeper, и гипотеза слабее.

2. Права на каждой ноде (подставьте имя кластера):

sql
SELECT hostName() AS node, access_type, database, table, column
FROM clusterAllReplicas('CLUSTER_NAME', system.grants)
WHERE user_name = 'viz_superset_click_dev'
ORDER BY node, table, column;

На одной ноде должна быть строка с INSERT на эти колонки, на другой её нет. Если права выданы через роль, посмотрите ещё system.role_grants для этого пользователя и гранты самой роли.

3. Какая нода ответила на запрос. В SQL Lab Superset на DEV несколько раз выполните SELECT hostName(). Если имена чередуются, подключение действительно идёт на обе ноды.

Как исправить

Выдать права на всех нодах. Если распределённые DDL (ON CLUSTER) у вас настроены:

sql
GRANT ON CLUSTER CLUSTER_NAME
    INSERT(port_code, russian_port_terminal_code, dt_shipment, comment_text, created_by)
ON dm.transportation_alumina_shipment_from_port_comments_input
TO viz_superset_click_dev;

Если нет, выполните обычный GRANT на каждой ноде отдельно. Выдавать права должен пользователь с правом GRANT OPTION (обычно администратор). Если пользователь описан в users.xml, правку нужно внести в конфиг на обеих нодах.

На будущее

Чтобы права не расходились между нодами, их держат в реплицируемом хранилище доступа (ClickHouse Keeper) или всегда выдают через ON CLUSTER. Это решение администратора кластера.

Если ни одна проверка не покажет разницы между нодами, пришлите вывод пунктов 1 и 2, разберём дальше.

Claude Code входит в состав этого приложения
