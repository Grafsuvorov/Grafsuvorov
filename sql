SHOW GRANTS FOR viz_superset_click_dev;

Или со всех нод одним запросом (подставьте имя кластера):

sql
SELECT hostName() AS node, access_type, database, table, column
FROM clusterAllReplicas('CLUSTER_NAME', system.grants)
WHERE user_name = 'viz_superset_click_dev'
  AND table = 'transportation_alumina_shipment_from_port_comments_input'
ORDER BY node, column;

На одной ноде должны быть строки с INSERT по пяти колонкам, на другой их нет. Если права выданы через роль, проверьте также гранты этой роли на обеих нодах.

Как исправить

Выдайте права на всех нодах сразу:

sql
GRANT ON CLUSTER CLUSTER_NAME
    INSERT(port_code, russian_port_terminal_code, dt_shipment, comment_text, created_by)
ON dm.transportation_alumina_shipment_from_port_comments_input
TO viz_superset_click_dev;

Если ON CLUSTER у вас не настроен (нужны Keeper или ZooKeeper для распределённых DDL), выполните тот же GRANT без ON CLUSTER на каждой ноде. Повторная выдача уже существующих прав ничего не ломает. Выдавать права должен пользователь с GRANT OPTION (обычно администратор). Заодно сравните полный набор прав этого пользователя на обеих нодах (SHOW GRANTS): если расходится это место, то могут расходиться и другие.

После выдачи проверьте в Superset несколько сохранений подряд. Каждый раз, когда ошибка раньше плавала, теперь должно получаться.

Чтобы не повторялось

Любой GRANT, CREATE USER и CREATE ROLE, выполненные без ON CLUSTER, снова приведут к расхождению. Вариант получше: перевести хранение доступа на реплицируемое (replicated через Keeper), тогда пользователи и права будут общими для всех нод. Это делает администратор кластера, перенос существующих пользователей описан в документации ClickHouse. До этого просто всегда добавляйте ON CLUSTER.
