"""Allowlisted PROD edits. Data and mandatory audit commit in the same transaction."""
import hashlib
import json
from sqlalchemy import text

TABLE_KEY = 'bi-users'
TABLE_NAME = 'rls.rls_bi_users'
BACKUP_TABLE = 'rls.app_support_bi_users_backup'
BACKUP_DDL = '''CREATE TABLE IF NOT EXISTS rls.app_support_bi_users_backup (
    ad_user varchar(500), "role" varchar(500), role_descr varchar(500),
    "timestamp" date, is_deleted boolean,
    backup_operation_id text NOT NULL, backup_actor_email text NOT NULL,
    backup_created_at timestamptz NOT NULL DEFAULT now()
) DISTRIBUTED BY (ad_user)'''
BACKUP_STATE_DDL = '''CREATE TABLE IF NOT EXISTS rls.app_support_bi_users_backup_state (
    id integer PRIMARY KEY, operation_id text NOT NULL, actor_email text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
) DISTRIBUTED BY (id)'''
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


def _exists(conn, schema, table):
    return conn.execute(text(f"SELECT 1 FROM pg_catalog.pg_tables WHERE schemaname='{schema}' AND tablename='{table}'")).scalar()


def _take_backup(conn, operation_id, email):
    if not _exists(conn, 'rls', 'app_support_bi_users_backup'):
        conn.execute(text(BACKUP_DDL))
    if not _exists(conn, 'rls', 'app_support_bi_users_backup_state'):
        conn.execute(text(BACKUP_STATE_DDL))
    conn.execute(text('LOCK TABLE rls.app_support_bi_users_backup IN EXCLUSIVE MODE'))
    conn.execute(text('DELETE FROM rls.app_support_bi_users_backup'))
    conn.execute(text('''INSERT INTO rls.app_support_bi_users_backup
        (ad_user, "role", role_descr, "timestamp", is_deleted, backup_operation_id, backup_actor_email)
        SELECT ad_user, "role", role_descr, "timestamp", is_deleted, :id, :email
        FROM rls.rls_bi_users'''), {'id': operation_id, 'email': email})
    # A separate manifest distinguishes a valid empty snapshot from no backup.
    conn.execute(text('DELETE FROM rls.app_support_bi_users_backup_state'))
    conn.execute(text('INSERT INTO rls.app_support_bi_users_backup_state(id,operation_id,actor_email) VALUES (1,:id,:email)'),
                 {'id': operation_id, 'email': email})


def _fingerprint(rows):
    return hashlib.sha256(encoded(sorted(encoded(clean_row(row)) for row in rows)).encode()).hexdigest()


def _backup_snapshot(conn):
    if not _exists(conn, 'rls', 'app_support_bi_users_backup'):
        return {'available': False}, [], []
    conn.execute(text('LOCK TABLE rls.app_support_bi_users_backup IN SHARE MODE'))
    info = None
    if _exists(conn, 'rls', 'app_support_bi_users_backup_state'):
        info = conn.execute(text('SELECT operation_id,actor_email,created_at FROM rls.app_support_bi_users_backup_state WHERE id=1')).mappings().first()
    backup = [dict(row) for row in conn.execute(text('SELECT * FROM rls.app_support_bi_users_backup')).mappings().all()]
    if not info and backup:  # Existing nonempty snapshots from the first version.
        info = {'operation_id': backup[0]['backup_operation_id'], 'actor_email': backup[0]['backup_actor_email'],
                'created_at': backup[0]['backup_created_at']}
    if not info:
        return {'available': False}, [], []
    current = [dict(row) for row in conn.execute(text('SELECT ' + SELECT_COLUMNS + ' FROM rls.rls_bi_users')).mappings().all()]
    return {'available': True, 'table': TABLE_NAME, 'backup_table': BACKUP_TABLE, **dict(info),
            'backup_hash': hashlib.sha256((str(info['operation_id']) + _fingerprint(backup)).encode()).hexdigest(),
            'current_hash': _fingerprint(current), 'backup_count': len(backup), 'current_count': len(current),
            'backup_sample': [clean_row(row) for row in backup[:20]], 'current_sample': current[:20]}, backup, current


def backup_preview(engine):
    with engine.begin() as conn:
        conn.execute(text("SET LOCAL lock_timeout='3s'"))
        conn.execute(text("SET LOCAL statement_timeout='15s'"))
        conn.execute(text('LOCK TABLE rls.rls_bi_users IN SHARE MODE'))
        return _backup_snapshot(conn)[0]


def restore(engine, *, operation_id, user, backup_hash, current_hash, reason, confirmation):
    if confirmation != TABLE_NAME:
        raise ValueError('Для восстановления введите полное имя таблицы ' + TABLE_NAME)
    digest = hashlib.sha256(encoded({'table': TABLE_NAME, 'action': 'restore', 'backup_hash': backup_hash,
                                    'current_hash': current_hash, 'reason': reason}).encode()).hexdigest()
    with engine.begin() as conn:
        conn.execute(text("SET LOCAL lock_timeout='3s'"))
        conn.execute(text("SET LOCAL statement_timeout='15s'"))
        if not _exists(conn, 'tech_etl', 'app_support_change'):
            conn.execute(text(AUDIT_DDL))
        conn.execute(text('LOCK TABLE rls.rls_bi_users IN EXCLUSIVE MODE'))
        previous = conn.execute(text('SELECT actor_email,request_hash FROM tech_etl.app_support_change WHERE operation_id=:id'), {'id':operation_id}).mappings().first()
        if previous:
            if previous['actor_email'] != user.email or previous['request_hash'] != digest:
                raise EditConflict('Идентификатор операции уже использован для другого изменения')
            return {'status': 'restored', 'operation_id': operation_id, 'replayed': True}
        snapshot, backup, current = _backup_snapshot(conn)
        if not snapshot['available']:
            raise EditConflict('Бэкап ещё не создан')
        if snapshot['backup_hash'] != backup_hash or snapshot['current_hash'] != current_hash:
            raise EditConflict('Таблица или бэкап изменились. Обновите предпросмотр восстановления')
        _take_backup(conn, operation_id, user.email)
        conn.execute(text('DELETE FROM rls.rls_bi_users'))
        if backup:
            conn.execute(text('''INSERT INTO rls.rls_bi_users (ad_user,"role",role_descr,"timestamp",is_deleted)
                VALUES (:ad_user,:role,:role_descr,:timestamp,:is_deleted)'''), [clean_row(row) for row in backup])
        conn.execute(text('''INSERT INTO tech_etl.app_support_change
            (operation_id,actor_email,actor_role,table_name,action,reason,request_hash,before_value,after_value)
            VALUES (:id,:email,:role,:table,'restore',:reason,:hash,:before,:after)'''),
            {'id':operation_id, 'email':user.email, 'role':user.role, 'table':TABLE_NAME, 'reason':reason, 'hash':digest,
             'before':encoded({'row_count':len(current),'fingerprint':current_hash}),
             'after':encoded({'row_count':len(backup),'fingerprint':_fingerprint(backup),'restored_backup_operation_id':snapshot['operation_id']})})
    return {'status':'restored','operation_id':operation_id,'replayed':False,'row_count':len(backup)}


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
    return {'action': action, 'before': before, 'after': after, 'table': TABLE_NAME, 'environment': 'PROD'}


def _edit_rows(action, after, additional_roles):
    if additional_roles and action != 'insert':
        raise ValueError('Несколько ролей можно назначить только при добавлении записей')
    roles = [after['role'], *(additional_roles or [])]
    if len(roles) > 20:
        raise ValueError('За один раз можно добавить не более 20 ролей')
    roles = [str(role).strip() for role in roles]
    if any(not role or len(role) > 500 or any(ord(char) < 32 for char in role) for role in roles):
        raise ValueError('Заполните каждую роль без управляющих символов, не более 500 символов')
    if len(set(roles)) != len(roles):
        raise ValueError('Одна роль указана несколько раз')
    return [{**after, 'role': role} for role in roles]


def preview(engine, action, before, after, *, additional_roles=None):
    rows = _edit_rows(action, after, additional_roles)
    with engine.begin() as conn:
        conn.execute(text("SET LOCAL statement_timeout = '10s'"))
        previews = [_preview(conn, action, before, row) for row in rows]
        return {**previews[0], 'rows': rows, 'row_count': len(rows)}


def apply(engine, *, operation_id, user, action, before, after, reason, confirmation, additional_roles=None):
    if confirmation != after['ad_user']:
        raise ValueError('Для подтверждения введите логин пользователя из новой записи')
    rows = _edit_rows(action, after, additional_roles)
    audit_after = after if len(rows) == 1 else {'ad_user': after['ad_user'], 'rows': rows}
    digest = hashlib.sha256(encoded({'table': TABLE_NAME, 'action': action, 'before': before, 'after': audit_after, 'reason': reason}).encode()).hexdigest()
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
        for row in rows:
            _preview(conn, action, before, row)
        _take_backup(conn, operation_id, user.email)
        if action == 'insert':
            for row in rows:
                result = conn.execute(text('''INSERT INTO rls.rls_bi_users
                    (ad_user, "role", role_descr, "timestamp", is_deleted)
                    VALUES (:ad_user, :role, :role_descr, :timestamp, :is_deleted)'''), row)
                if result.rowcount != 1:
                    raise EditConflict('Не удалось добавить все роли; изменения отменены')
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
             'after': encoded(audit_after)})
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
