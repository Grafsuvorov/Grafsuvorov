"""Allowlisted DEV edits. Data and mandatory audit commit in the same transaction."""
import hashlib
import json
from sqlalchemy import text

TABLE_KEY = 'bi-users'
TABLE_NAME = 'rls.rls_bi_users'
BACKUP_TABLE = 'tech_etl.app_support_bi_users_backup'
BACKUP_DDL = '''CREATE TABLE IF NOT EXISTS tech_etl.app_support_bi_users_backup (
    ad_user varchar(500), "role" varchar(500), role_descr varchar(500),
    "timestamp" date, is_deleted boolean,
    backup_operation_id text NOT NULL, backup_actor_email text NOT NULL,
    backup_created_at timestamptz NOT NULL DEFAULT now()
) DISTRIBUTED BY (ad_user)'''
COLUMNS = ('ad_user', 'role', 'role_descr', 'timestamp', 'is_deleted')
SELECT_COLUMNS = 'ad_user, "role", role_descr, "timestamp", is_deleted'
AUDIT_DDL = '''CREATE TABLE IF NOT EXISTS tech_etl.app_support_change (
    operation_id text PRIMARY KEY, created_at timestamptz NOT NULL DEFAULT now(),
    actor_email text NOT NULL, actor_role text NOT NULL, table_name text NOT NULL,
    action text NOT NULL, reason text NOT NULL, request_hash text NOT NULL,
    before_value text, after_value text NOT NULL
) DISTRIBUTED BY (operation_id)'''


class EditConflict(ValueError):
    pass


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)


def clean_row(value):
    return {key: value.get(key) for key in COLUMNS}


def list_rows(engine, search='', offset=0):
    with engine.begin() as conn:
        conn.execute(text("SET LOCAL statement_timeout = '10s'"))
        rows = conn.execute(text('SELECT ' + SELECT_COLUMNS + ''' FROM rls.rls_bi_users
            WHERE (:search = '' OR ad_user ILIKE :pattern OR "role" ILIKE :pattern OR role_descr ILIKE :pattern)
            ORDER BY ad_user NULLS LAST, "role" NULLS LAST, "timestamp" DESC NULLS LAST
            LIMIT 101 OFFSET :offset'''), {'search': search, 'pattern': '%' + search + '%', 'offset': offset}).mappings().all()
    return {'items': [dict(row) for row in rows[:100]], 'has_more': len(rows) > 100, 'offset': offset}


def _matching(conn, row):
    return [dict(r) for r in conn.execute(text('SELECT ' + SELECT_COLUMNS + ''' FROM rls.rls_bi_users
        WHERE ad_user IS NOT DISTINCT FROM :ad_user AND "role" IS NOT DISTINCT FROM :role'''), row).mappings().all()]


def _preview(conn, action, before, after):
    if action not in {'insert', 'update'}:
        raise ValueError('Разрешены только добавление и изменение')
    if action == 'update':
        if before is None:
            raise ValueError('Выберите исходную запись')
        if before['ad_user'] != after['ad_user']:
            raise ValueError('Логин существующей записи не меняется. Для другого логина добавьте новую запись')
        current = _matching(conn, before)
        if len(current) != 1:
            raise EditConflict('Запись удалена или пара пользователь/роль не уникальна. Обновите список')
        if encoded(clean_row(current[0])) != encoded(clean_row(before)):
            raise EditConflict('Запись уже изменена другим пользователем. Обновите список')
        if encoded(clean_row(before)) == encoded(clean_row(after)):
            raise ValueError('Нет изменений для сохранения')
    elif before is not None:
        raise ValueError('При добавлении исходная запись должна быть пустой')
    same_key = before and all(before.get(k) == after.get(k) for k in ('ad_user', 'role'))
    if not same_key and _matching(conn, after):
        raise EditConflict('Такая пара пользователь/роль уже существует. Измените существующую запись')
    return {'action': action, 'before': before, 'after': after, 'table': TABLE_NAME, 'environment': 'DEV'}


def preview(engine, action, before, after):
    with engine.begin() as conn:
        conn.execute(text("SET LOCAL statement_timeout = '10s'"))
        return _preview(conn, action, before, after)


def apply(engine, *, operation_id, user, action, before, after, reason, confirmation):
    if confirmation != after['ad_user']:
        raise ValueError('Для подтверждения введите логин пользователя из новой записи')
    digest = hashlib.sha256(encoded({'table': TABLE_NAME, 'action': action, 'before': before, 'after': after, 'reason': reason}).encode()).hexdigest()
    with engine.begin() as conn:
        conn.execute(text("SET LOCAL lock_timeout = '3s'"))
        conn.execute(text("SET LOCAL statement_timeout = '15s'"))
        exists = conn.execute(text("SELECT 1 FROM pg_catalog.pg_tables WHERE schemaname='tech_etl' AND tablename='app_support_change'")).scalar()
        if not exists:
            conn.execute(text(AUDIT_DDL))
        # Serializes edits, including duplicate checks; SELECT remains available.
        conn.execute(text('LOCK TABLE rls.rls_bi_users IN EXCLUSIVE MODE'))
        previous = conn.execute(text('SELECT actor_email, request_hash FROM tech_etl.app_support_change WHERE operation_id = :id'), {'id': operation_id}).mappings().first()
        if previous:
            if previous['actor_email'] != user.email or previous['request_hash'] != digest:
                raise EditConflict('Идентификатор операции уже использован для другого изменения')
            return {'status': 'saved', 'operation_id': operation_id, 'replayed': True}
        _preview(conn, action, before, after)
        exists = conn.execute(text("SELECT 1 FROM pg_catalog.pg_tables WHERE schemaname='tech_etl' AND tablename='app_support_bi_users_backup'")).scalar()
        if not exists:
            conn.execute(text(BACKUP_DDL))
        # Replace the last full snapshot only for a new, validated operation.
        # DELETE and INSERT are transactional: any later failure restores both
        # the previous backup and the live data. The live-table lock above also
        # prevents concurrent writers while taking this snapshot.
        conn.execute(text('DELETE FROM tech_etl.app_support_bi_users_backup'))
        conn.execute(text('''INSERT INTO tech_etl.app_support_bi_users_backup
            (ad_user, "role", role_descr, "timestamp", is_deleted, backup_operation_id, backup_actor_email)
            SELECT ad_user, "role", role_descr, "timestamp", is_deleted, :id, :email
            FROM rls.rls_bi_users'''), {'id': operation_id, 'email': user.email})
        if action == 'insert':
            result = conn.execute(text('''INSERT INTO rls.rls_bi_users
                (ad_user, "role", role_descr, "timestamp", is_deleted)
                VALUES (:ad_user, :role, :role_descr, :timestamp, :is_deleted)'''), after)
        else:
            params = {**after, 'old_user': before['ad_user'], 'old_role': before['role']}
            result = conn.execute(text('''UPDATE rls.rls_bi_users SET "role"=:role,
                role_descr=:role_descr, "timestamp"=:timestamp, is_deleted=:is_deleted
                WHERE ad_user IS NOT DISTINCT FROM :old_user AND "role" IS NOT DISTINCT FROM :old_role'''), params)
        if result.rowcount != 1:
            raise EditConflict('Операция должна изменить ровно одну запись; изменения отменены')
        # Failure here rolls back the edit too. No optional/best-effort logging.
        conn.execute(text('''INSERT INTO tech_etl.app_support_change
            (operation_id, actor_email, actor_role, table_name, action, reason, request_hash, before_value, after_value)
            VALUES (:id,:email,:role,:table,:action,:reason,:hash,:before,:after)'''),
            {'id': operation_id, 'email': user.email, 'role': user.role, 'table': TABLE_NAME,
             'action': action, 'reason': reason, 'hash': digest, 'before': encoded(before) if before else None,
             'after': encoded(after)})
    return {'status': 'saved', 'operation_id': operation_id, 'replayed': False}


def history(engine):
    with engine.connect() as conn:
        exists = conn.execute(text("SELECT 1 FROM pg_catalog.pg_tables WHERE schemaname='tech_etl' AND tablename='app_support_change'")).scalar()
        if not exists:
            return []
        rows = conn.execute(text('''SELECT operation_id, created_at, actor_email, actor_role, action,
            reason, before_value, after_value FROM tech_etl.app_support_change
            WHERE table_name = :table ORDER BY created_at DESC LIMIT 100'''), {'table': TABLE_NAME}).mappings().all()
    return [{**dict(row), 'before': json.loads(row['before_value']) if row['before_value'] else None,
             'after': json.loads(row['after_value'])} for row in rows]
