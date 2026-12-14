-- Выполнять только в DEV Greenplum, который задан в DEV_DATABASE_URL.
-- Создаёт только служебные журналы; rls.rls_bi_users и её данные не меняются.
BEGIN;
CREATE SCHEMA IF NOT EXISTS tech_etl;
CREATE TABLE IF NOT EXISTS tech_etl.app_support_change (
    operation_id text PRIMARY KEY, created_at timestamptz NOT NULL DEFAULT now(),
    actor_email text NOT NULL, actor_role text NOT NULL, table_name text NOT NULL,
    action text NOT NULL, reason text NOT NULL, request_hash text NOT NULL,
    before_value text, after_value text NOT NULL
) DISTRIBUTED BY (operation_id);

CREATE TABLE IF NOT EXISTS tech_etl.app_key_change_request (
 id text PRIMARY KEY, created_at timestamptz NOT NULL DEFAULT now(), actor text NOT NULL,
 state text NOT NULL, plan text NOT NULL, issue text, result text
) DISTRIBUTED BY (id);
COMMIT;
