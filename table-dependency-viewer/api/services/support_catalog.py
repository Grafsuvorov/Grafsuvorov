"""Fixed support table catalog. SQL identifiers come only from this allowlist."""
import hashlib
from sqlalchemy import text
from . import support_tables as legacy

USER_FIELDS = dict(ad_user='Пользователь AD', role='Роль BI', role_descr='Описание', timestamp='Дата', is_deleted='Удалён')
ROLE_FIELDS = dict(role='Роль BI', unit_id='Подразделение', rls_type='Тип RLS', dt_created='Дата создания', source_system='Система-источник')
CATALOG = {
    'bi-users': dict(name='rls.rls_bi_users', title='Доступ пользователей BI', fields=USER_FIELDS, kind='users'),
    'bi-pbe-users': dict(name='rls.rls_bi_pbe_users', title='Доступ пользователей PBE', fields=USER_FIELDS, kind='users'),
    'bi-roles': dict(name='rls.rls_bi_roles', title='Роли BI по подразделениям', fields=ROLE_FIELDS, kind='roles'),
    'bi-pbe-roles': dict(name='rls.rls_bi_pbe_roles', title='Роли PBE', fields=ROLE_FIELDS, kind='roles'),
}


def get_table(key):
    if key not in CATALOG:
        raise ValueError('Таблица не разрешена для редактирования')
    return legacy if key == 'bi-users' else Table(CATALOG[key])


class Table:
    def __init__(self, config):
        self.name = config['name']
        self.users = config['kind'] == 'users'
        self.fields = tuple(config['fields'])
        self.identity = ('ad_user', 'role') if self.users else ('role', 'unit_id', 'rls_type', 'source_system')
        self.fixed = 'ad_user' if self.users else 'role'
        stem = self.name.split('.')[1].removeprefix('rls_')
        self.backup = 'rls.app_support_' + stem + '_backup'
        self.state = self.backup + '_state'
        self.columns = ', '.join('"'+field+'"' for field in self.fields)
        self.params = ', '.join(':'+field for field in self.fields)
        self.insert = f'INSERT INTO {self.name} ({self.columns}) VALUES ({self.params})'

    def clean(self, row):
        return {field: row.get(field) for field in self.fields}

    def fingerprint(self, rows):
        return hashlib.sha256(legacy.encoded(sorted(legacy.encoded(self.clean(row)) for row in rows)).encode()).hexdigest()

    def matching(self, conn, row):
        where = ' AND '.join(f'"{field}" IS NOT DISTINCT FROM :{field}' for field in self.identity)
        return [dict(r) for r in conn.execute(text(f'SELECT {self.columns} FROM {self.name} WHERE {where}'), row).mappings().all()]

    def validate(self, conn, action, before, after):
        if action not in {'insert', 'update'}:
            raise ValueError('Разрешены только добавление и изменение')
        if action == 'insert' and before is not None:
            raise ValueError('При добавлении исходная запись должна быть пустой')
        if action == 'update':
            if before is None or before[self.fixed] != after[self.fixed]:
                raise ValueError('Ключ распределения существующей записи не меняется; добавьте новую запись')
            current = self.matching(conn, before)
            if len(current) != 1 or legacy.encoded(self.clean(current[0])) != legacy.encoded(before):
                raise legacy.EditConflict('Запись изменена, удалена или не уникальна. Обновите список')
            if legacy.encoded(before) == legacy.encoded(after):
                raise ValueError('Нет изменений для сохранения')
        same = before and all(before[k] == after[k] for k in self.identity)
        if not same and self.matching(conn, after):
            raise legacy.EditConflict('Такое сочетание полей уже существует. Измените существующую запись')

    def edit_rows(self, action, after, additional_roles):
        if self.users:
            return legacy._edit_rows(action, after, additional_roles)
        if additional_roles:
            raise ValueError('Дополнительные роли доступны только в таблицах пользователей')
        return [after]

    def list_rows(self, engine, search='', offset=0):
        where = ' OR '.join(f'"{field}" ILIKE :pattern' for field in self.fields if field not in {'timestamp','dt_created','is_deleted'})
        order = ', '.join(f'"{field}" NULLS LAST' for field in self.identity)
        with engine.begin() as conn:
            conn.execute(text("SET LOCAL statement_timeout='10s'"))
            rows = conn.execute(text(f"SELECT {self.columns} FROM {self.name} WHERE (:search='' OR {where}) ORDER BY {order} LIMIT 101 OFFSET :offset"),
                                dict(search=search, pattern='%'+search+'%', offset=offset)).mappings().all()
        return dict(items=[dict(row) for row in rows[:100]], has_more=len(rows)>100, offset=offset)

    def preview(self, engine, action, before, after, *, additional_roles=None):
        rows = self.edit_rows(action, after, additional_roles)
        with engine.begin() as conn:
            conn.execute(text("SET LOCAL statement_timeout='10s'"))
            for row in rows:
                self.validate(conn, action, before, row)
        return dict(action=action,before=before,after=after,table=self.name,environment='PROD',rows=rows,row_count=len(rows))

    def take_backup(self, conn, operation, email):
        types = dict(ad_user='varchar(500)',role='varchar(500)' if self.users else 'varchar',role_descr='varchar(500)',
                     timestamp='date',is_deleted='boolean',unit_id='varchar',rls_type='varchar',dt_created='date',source_system='varchar')
        if not legacy._exists(conn,'rls',self.backup.split('.')[1]):
            columns = ', '.join(f'"{field}" {types[field]}' for field in self.fields)
            conn.execute(text(f'''CREATE TABLE IF NOT EXISTS {self.backup} ({columns}, backup_operation_id text NOT NULL,
                backup_actor_email text NOT NULL, backup_created_at timestamptz NOT NULL DEFAULT now()) DISTRIBUTED BY ("{self.fixed}")'''))
        if not legacy._exists(conn,'rls',self.state.split('.')[1]):
            conn.execute(text(f'''CREATE TABLE IF NOT EXISTS {self.state} (id integer PRIMARY KEY, operation_id text NOT NULL,
                actor_email text NOT NULL, created_at timestamptz NOT NULL DEFAULT now()) DISTRIBUTED BY (id)'''))
        conn.execute(text(f'LOCK TABLE {self.backup} IN EXCLUSIVE MODE'))
        conn.execute(text(f'DELETE FROM {self.backup}'))
        conn.execute(text(f'''INSERT INTO {self.backup} ({self.columns},backup_operation_id,backup_actor_email)
            SELECT {self.columns},:id,:email FROM {self.name}'''),dict(id=operation,email=email))
        conn.execute(text(f'DELETE FROM {self.state}'))
        conn.execute(text(f'INSERT INTO {self.state}(id,operation_id,actor_email) VALUES(1,:id,:email)'),dict(id=operation,email=email))

    def snapshot(self, conn):
        if not legacy._exists(conn,'rls',self.state.split('.')[1]):
            return dict(available=False),[],[]
        conn.execute(text(f'LOCK TABLE {self.backup} IN SHARE MODE'))
        info = conn.execute(text(f'SELECT operation_id,actor_email,created_at FROM {self.state} WHERE id=1')).mappings().first()
        if not info:
            return dict(available=False),[],[]
        backup = [dict(r) for r in conn.execute(text(f'SELECT * FROM {self.backup}')).mappings().all()]
        current = [dict(r) for r in conn.execute(text(f'SELECT {self.columns} FROM {self.name}')).mappings().all()]
        return dict(available=True,table=self.name,backup_table=self.backup,**dict(info),
            backup_hash=hashlib.sha256((str(info['operation_id'])+self.fingerprint(backup)).encode()).hexdigest(),
            current_hash=self.fingerprint(current),backup_count=len(backup),current_count=len(current),
            backup_sample=[self.clean(r) for r in backup[:20]],current_sample=current[:20]),backup,current

    def backup_preview(self, engine):
        with engine.begin() as conn:
            conn.execute(text("SET LOCAL lock_timeout='3s'"));conn.execute(text("SET LOCAL statement_timeout='15s'"))
            conn.execute(text(f'LOCK TABLE {self.name} IN SHARE MODE'))
            return self.snapshot(conn)[0]

    def start(self, conn, operation, user, digest):
        conn.execute(text("SET LOCAL lock_timeout='3s'"));conn.execute(text("SET LOCAL statement_timeout='15s'"))
        if not legacy._exists(conn,'tech_etl','app_support_change'):
            conn.execute(text(legacy.AUDIT_DDL))
        # Same table serializes duplicate checks and backup replacement.
        conn.execute(text(f'LOCK TABLE {self.name} IN EXCLUSIVE MODE'))
        previous = conn.execute(text('SELECT actor_email,request_hash FROM tech_etl.app_support_change WHERE operation_id=:id'),dict(id=operation)).mappings().first()
        if previous and (previous['actor_email'] != user.email or previous['request_hash'] != digest):
            raise legacy.EditConflict('Идентификатор операции уже использован для другого изменения')
        return bool(previous)

    def audit(self, conn, operation, user, action, reason, digest, before, after):
        conn.execute(text('''INSERT INTO tech_etl.app_support_change
            (operation_id,actor_email,actor_role,table_name,action,reason,request_hash,before_value,after_value)
            VALUES(:id,:email,:role,:table,:action,:reason,:hash,:before,:after)'''),
            dict(id=operation,email=user.email,role=user.role,table=self.name,action=action,reason=reason,hash=digest,
                 before=legacy.encoded(before) if before is not None else None,after=legacy.encoded(after)))

    def apply(self, engine, *, operation_id, user, action, before, after, reason, confirmation, additional_roles=None):
        if confirmation != after[self.fixed]:
            raise ValueError('Для подтверждения введите '+after[self.fixed])
        rows = self.edit_rows(action,after,additional_roles)
        audit_after = after if len(rows)==1 else dict(ad_user=after['ad_user'],rows=rows)
        digest=hashlib.sha256(legacy.encoded(dict(table=self.name,action=action,before=before,after=audit_after,reason=reason)).encode()).hexdigest()
        with engine.begin() as conn:
            if self.start(conn,operation_id,user,digest):
                return dict(status='saved',operation_id=operation_id,replayed=True)
            for row in rows:self.validate(conn,action,before,row)
            self.take_backup(conn,operation_id,user.email)
            if action=='insert':
                for row in rows:
                    if conn.execute(text(self.insert),row).rowcount!=1:
                        raise legacy.EditConflict('Не удалось сохранить все записи; изменения отменены')
            else:
                assignments=', '.join(f'"{field}"=:{field}' for field in self.fields if field!=self.fixed)
                where=' AND '.join(f'"{field}" IS NOT DISTINCT FROM :old_{field}' for field in self.identity)
                params={**after,**{'old_'+field:before[field] for field in self.identity}}
                if conn.execute(text(f'UPDATE {self.name} SET {assignments} WHERE {where}'),params).rowcount!=1:
                    raise legacy.EditConflict('Изменение должно затронуть ровно одну запись')
            self.audit(conn,operation_id,user,action,reason,digest,before,audit_after)
        return dict(status='saved',operation_id=operation_id,replayed=False)

    def restore(self, engine, *, operation_id, user, backup_hash, current_hash, reason, confirmation):
        if confirmation!=self.name:raise ValueError('Для восстановления введите '+self.name)
        digest=hashlib.sha256(legacy.encoded(dict(table=self.name,action='restore',backup_hash=backup_hash,current_hash=current_hash,reason=reason)).encode()).hexdigest()
        with engine.begin() as conn:
            if self.start(conn,operation_id,user,digest):return dict(status='restored',operation_id=operation_id,replayed=True)
            snapshot,backup,current=self.snapshot(conn)
            if not snapshot['available'] or snapshot['backup_hash']!=backup_hash or snapshot['current_hash']!=current_hash:
                raise legacy.EditConflict('Таблица или бэкап изменились. Обновите предпросмотр восстановления')
            self.take_backup(conn,operation_id,user.email)
            conn.execute(text(f'DELETE FROM {self.name}'))
            if backup:conn.execute(text(self.insert),[self.clean(row) for row in backup])
            self.audit(conn,operation_id,user,'restore',reason,digest,dict(row_count=len(current)),
                       dict(row_count=len(backup),restored_backup_operation_id=snapshot['operation_id']))
        return dict(status='restored',operation_id=operation_id,replayed=False,row_count=len(backup))

    def history(self, engine):
        with engine.connect() as conn:
            if not legacy._exists(conn,'tech_etl','app_support_change'):return []
            rows=conn.execute(text('''SELECT operation_id,created_at,actor_email,actor_role,action,reason,before_value,after_value
                FROM tech_etl.app_support_change WHERE table_name=:table ORDER BY created_at DESC LIMIT 100'''),dict(table=self.name)).mappings().all()
        return [{**dict(r),'before':json_value(r['before_value']),'after':json_value(r['after_value'])} for r in rows]


def json_value(value):
    import json
    return json.loads(value) if value else None
