-- Выполнять в PROD Greenplum, который задан в DATABASE_URL. Рабочие данные не копируются из DEV.
-- Создаёт журналы и пустые таблицы бэкапов; рабочие таблицы rls и их данные не меняются.
BEGIN;
CREATE SCHEMA IF NOT EXISTS tech_etl;
CREATE TABLE IF NOT EXISTS tech_etl.app_support_change (
    operation_id text PRIMARY KEY, created_at timestamptz NOT NULL DEFAULT now(),
    actor_email text NOT NULL, actor_role text NOT NULL, table_name text NOT NULL,
    action text NOT NULL, reason text NOT NULL, request_hash text NOT NULL,
    before_value text, after_value text NOT NULL
) DISTRIBUTED BY (operation_id);

-- Перенос бэкапа предыдущей версии, если новая таблица ещё не создана.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_catalog.pg_tables WHERE schemaname='tech_etl' AND tablename='app_support_bi_users_backup')
       AND NOT EXISTS (SELECT 1 FROM pg_catalog.pg_tables WHERE schemaname='rls' AND tablename='app_support_bi_users_backup') THEN
        ALTER TABLE tech_etl.app_support_bi_users_backup SET SCHEMA rls;
    END IF;
END $$;
CREATE TABLE IF NOT EXISTS rls.app_support_bi_users_backup (
    ad_user varchar(500), "role" varchar(500), role_descr varchar(500),
    "timestamp" date, is_deleted boolean,
    backup_operation_id text NOT NULL, backup_actor_email text NOT NULL,
    backup_created_at timestamptz NOT NULL DEFAULT now()
) DISTRIBUTED BY (ad_user);
CREATE TABLE IF NOT EXISTS rls.app_support_bi_users_backup_state (
    id integer PRIMARY KEY, operation_id text NOT NULL, actor_email text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
) DISTRIBUTED BY (id);

-- Независимые бэкапы дополнительных таблиц поддержки.
CREATE TABLE IF NOT EXISTS rls.app_support_bi_pbe_users_backup (
    ad_user varchar(500), "role" varchar(500), role_descr varchar(500), "timestamp" date, is_deleted boolean,
    backup_operation_id text NOT NULL, backup_actor_email text NOT NULL,
    backup_created_at timestamptz NOT NULL DEFAULT now()
) DISTRIBUTED BY (ad_user);
CREATE TABLE IF NOT EXISTS rls.app_support_bi_pbe_users_backup_state (
    id integer PRIMARY KEY, operation_id text NOT NULL, actor_email text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
) DISTRIBUTED BY (id);
CREATE TABLE IF NOT EXISTS rls.app_support_bi_roles_backup (
    "role" varchar, unit_id varchar, rls_type varchar, dt_created date, source_system varchar,
    backup_operation_id text NOT NULL, backup_actor_email text NOT NULL,
    backup_created_at timestamptz NOT NULL DEFAULT now()
) DISTRIBUTED BY ("role");
CREATE TABLE IF NOT EXISTS rls.app_support_bi_roles_backup_state (
    id integer PRIMARY KEY, operation_id text NOT NULL, actor_email text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
) DISTRIBUTED BY (id);
CREATE TABLE IF NOT EXISTS rls.app_support_bi_pbe_roles_backup (
    "role" varchar, unit_id varchar, rls_type varchar, dt_created date, source_system varchar,
    backup_operation_id text NOT NULL, backup_actor_email text NOT NULL,
    backup_created_at timestamptz NOT NULL DEFAULT now()
) DISTRIBUTED BY ("role");
CREATE TABLE IF NOT EXISTS rls.app_support_bi_pbe_roles_backup_state (
    id integer PRIMARY KEY, operation_id text NOT NULL, actor_email text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
) DISTRIBUTED BY (id);
CREATE TABLE IF NOT EXISTS tech_etl.app_grant_change_request (
 id text PRIMARY KEY, created_at timestamptz NOT NULL DEFAULT now(), actor text NOT NULL,
 state text NOT NULL, plan text NOT NULL, result text
) DISTRIBUTED BY (id);
COMMIT;
