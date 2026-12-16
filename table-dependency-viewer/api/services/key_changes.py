"""Key-only task workflow. Previewed metadata is stored server-side; retries never recreate issues."""
import base64
import logging
import re
import difflib
import json
from uuid import uuid4
from urllib.parse import quote
from sqlalchemy import text
from .gitlab_delivery import file_content, resource_exists
from .entity_dev_meta import _gitlab_json_request
from .prototype_review_dbt import build_duplicates_model, update_duplicates_model

DDL = '''CREATE TABLE IF NOT EXISTS tech_etl.app_key_change_request (
 id text PRIMARY KEY, created_at timestamptz NOT NULL DEFAULT now(), actor text NOT NULL,
 state text NOT NULL, plan text NOT NULL, issue text, result text
) DISTRIBUTED BY (id)'''


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)


def key_change_description(user, plan):
    target = f"{plan['schema']}.{plan['table']}"
    lines = ['## Изменение ключа таблицы', f'**Объект:** `{target}`',
             f'**Контур:** {plan["mode"].upper()}', f'**Автор:** {user.email}',
             f'**Дашборд / направление:** {plan["direction"]}', '', '## Что меняется', '**Было:**']
    for repository, values in plan['old_keys'].items():
        values = values if isinstance(values, list) else [values]
        lines.append(f'- {repository}: ' + (', '.join(f'`{value}`' for value in values) or 'ключ не задан'))
    lines.extend(['', '**Станет:** ' + ', '.join(f'`{value}`' for value in plan['keys']),
                  '', '## Причина изменения', plan['reason'], '', '## Что сделать при релизе',
                  '- Обновить ключ в YAML объектов по diff MR.',
                  '- Обновить проверку дублей DQ для нового набора полей.',
                  '- После релиза проверить уникальность и отсутствие NULL по новому ключу.',
                  '', '## Проверка в DEV'])
    checks = plan.get('checks') or {}
    if checks:
        lines.extend([f'Строк: {checks.get("row_count", "—")}.',
                      f'Групп дублей: {checks.get("duplicate_groups", "—")}. Строк с NULL: {checks.get("null_rows", "—")}.'])
    else:
        lines.append('Выполнены проверки дублей и NULL по новому ключу.')
    lines.extend(['', '## Файлы MR', *[f'- {file["repository"]}: `{file["path"]}`' for file in plan['files']],
                  '', 'Изменяется логический ключ загрузки/DQ. Пересоздание таблицы и физический ALTER TABLE не выполняются.'])
    return '\n'.join(lines)


def quoted(value):
    return '"' + value.replace('"', '""') + '"'


def replace_key(content, name, keys, indent=0):
    """Change one YAML list without reserializing the remaining document."""
    lines = content.splitlines(keepends=True)
    prefix = ' ' * indent + name + ':'
    for i, line in enumerate(lines):
        if line.startswith(prefix):
            end = i + 1
            while end < len(lines):
                item = lines[end]
                level = len(item) - len(item.lstrip(' '))
                if item.strip() and level <= indent and not (level == indent and item.lstrip().startswith('- ')):
                    break
                end += 1
            new = prefix + '\n' + ''.join(' ' * (indent + 2) + '- ' + json.dumps(k, ensure_ascii=False) + '\n' for k in keys)
            return ''.join(lines[:i]) + new + ''.join(lines[end:])
    if indent:
        raise ValueError(f'В dbt YAML отсутствует {name}')
    return content.rstrip() + '\n' + prefix + '\n' + ''.join('  - ' + json.dumps(k, ensure_ascii=False) + '\n' for k in keys)


def check_keys(engine, schema, table, keys=None):
    def unquote(value):
        value=value.strip()
        return value[1:-1].replace('""','"') if value.startswith('"') and value.endswith('"') else value
    schema,table=unquote(schema),unquote(table)
    with engine.begin() as conn:
        conn.execute(text("SET LOCAL statement_timeout = '45s'"))
        rows = conn.execute(text('''SELECT n.nspname AS schema_name, c.relname AS table_name, a.attname AS name
            FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
            JOIN pg_catalog.pg_attribute a ON a.attrelid=c.oid AND a.attnum>0 AND NOT a.attisdropped
            WHERE lower(n.nspname)=lower(:schema) AND lower(c.relname)=lower(:table)
              AND c.relkind IN ('r','p','f')
            ORDER BY CASE WHEN n.nspname=:schema AND c.relname=:table THEN 0 ELSE 1 END,
                     CASE WHEN n.nspname=:schema THEN 0 ELSE 1 END,
                     CASE WHEN c.relname=:table THEN 0 ELSE 1 END,n.nspname,c.relname,a.attnum'''), {'schema':schema,'table':table}).mappings().all()
        if not rows:
            raise ValueError('Таблица не найдена в DEV')
        actual = rows[0]
        names = [r['name'] for r in rows if (r['schema_name'],r['table_name']) == (actual['schema_name'],actual['table_name'])]
        result = {'schema':actual['schema_name'],'table':actual['table_name'],'columns':names}
        if keys is None:
            return result
        if not keys or len(keys) != len(set(keys)) or any(k not in names for k in keys):
            raise ValueError('Выберите непустой набор разных колонок таблицы с точным регистром')
        target = quoted(actual['schema_name']) + '.' + quoted(actual['table_name'])
        cols = ', '.join(quoted(k) for k in keys)
        nulls = ' OR '.join(quoted(k) + ' IS NULL' for k in keys)
        counts = dict(conn.execute(text(f'SELECT count(*) AS row_count, count(*) FILTER (WHERE {nulls}) AS null_rows FROM {target}')).mappings().first())
        duplicates = conn.execute(text(f'SELECT count(*) FROM (SELECT {cols} FROM {target} GROUP BY {cols} HAVING count(*)>1) d')).scalar()
        return {**result, **counts, 'duplicate_groups':int(duplicates or 0)}


def make_plan(context, mode, schema, table, keys, reason, direction):
    if context['old_keys'] and all(value == keys for value in context['old_keys'].values()):
        raise ValueError('Этот ключ уже установлен; выберите другой набор колонок')
    files = []
    for item in context['files']:
        before = item['before']
        if item['kind'] == 'dbt':
            after = replace_key(item.get('template') or before, 'unique_key', keys, 2)
        elif item['kind'] == 'etl':
            after = replace_key(before, 'key_attributes', keys)
        elif item['kind'] == 'copy':
            after = item['after']
        elif item['kind'] == 'delete':
            after = None
        else:
            after = update_duplicates_model(before, keys) if before else build_duplicates_model({'key_attributes':keys})
        if before != after:
            files.append({**item, 'after':after})
    if not files:
        raise ValueError('Этот ключ уже установлен; изменений для MR нет')
    return {'mode':mode,'schema':schema,'table':table,'keys':keys,'old_keys':context['old_keys'],
        'reason':reason,'direction':direction,'files':files,
        'repositories':{key:{k:v for k,v in repo.items() if k != 'token'} for key,repo in context['repositories'].items()}}


class KeyChanges:
    def __init__(self, journal_engine, source_engine, context, create_issue, comment=None):
        self.engine, self.source_engine, self.context = journal_engine, source_engine, context
        self.create_issue, self.comment = create_issue, comment

    def tables(self, mode, search):
        with self.source_engine(mode) as engine:
            with engine.begin() as conn:
                conn.execute(text("SET LOCAL statement_timeout='10s'"))
                rows=conn.execute(text("""SELECT n.nspname AS schema_name,c.relname AS table_name
                    FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
                    WHERE c.relkind IN ('r','p','f') AND n.nspname NOT IN ('pg_catalog','information_schema')
                      AND n.nspname NOT LIKE 'pg_%' AND (n.nspname || '.' || c.relname) ILIKE :search
                    ORDER BY n.nspname,c.relname LIMIT 60"""), {'search':'%'+search+'%'}).mappings().all()
        return {'items':[dict(row) for row in rows]}

    def inspect(self, mode, schema, table):
        with self.source_engine(mode) as engine:
            columns = check_keys(engine, schema, table)
        context = self.context(mode, columns['schema'], columns['table'])
        return {**columns,'old_keys':context['old_keys']}

    def preview(self, user, mode, schema, table, keys, reason, direction):
        with self.source_engine(mode) as engine:
            counts = check_keys(engine, schema, table, keys)
        if counts['duplicate_groups'] or counts['null_rows']:
            return {'valid':False,'checks':counts,'message':'Новый ключ содержит дубли или NULL; задача не создаётся'}
        context = self.context(mode, counts['schema'], counts['table'])
        plan = make_plan(context, mode, counts['schema'], counts['table'], keys, reason, direction)
        plan['checks'] = {key: counts[key] for key in ('row_count', 'duplicate_groups', 'null_rows')}
        operation = str(uuid4())
        with self.engine.begin() as conn:
            exists=conn.execute(text("SELECT 1 FROM pg_catalog.pg_tables WHERE schemaname='tech_etl' AND tablename='app_key_change_request'")).scalar()
            if not exists:conn.execute(text(DDL))
            conn.execute(text("INSERT INTO tech_etl.app_key_change_request(id,actor,state,plan) VALUES (:id,:actor,'previewed',:plan)"),
                         {'id':operation,'actor':user.email,'plan':encoded(plan)})
        diffs = [{'path':f['path'],'repository':f['repository'], 'diff':''.join(difflib.unified_diff(
            (f['before'] or '').splitlines(True), (f['after'] or '').splitlines(True), fromfile=f['path'],tofile=f['path']))} for f in plan['files']]
        return {'valid':True,'operation_id':operation,'checks':counts,'files':diffs,'old_keys':plan['old_keys'],'new_keys':keys}

    def status(self, user, operation):
        with self.engine.connect() as conn:
            row=conn.execute(text('SELECT actor,state,issue,result FROM tech_etl.app_key_change_request WHERE id=:id'), {'id':operation}).mappings().first()
        if not row or row['actor']!=user.email:
            raise ValueError('Операция не найдена для вашего пользователя')
        return {'state':row['state'],'issue':json.loads(row['issue']) if row['issue'] else None,
                'result':json.loads(row['result']) if row['result'] else None,'operation_id':operation}

    def _save(self, operation, state, issue=None, result=None):
        with self.engine.begin() as conn:
            conn.execute(text('UPDATE tech_etl.app_key_change_request SET state=:state,issue=COALESCE(:issue,issue),result=:result WHERE id=:id'),
                {'id':operation,'state':state,'issue':encoded(issue) if issue else None,'result':encoded(result) if result else None})

    def apply(self, user, operation):
        with self.engine.begin() as conn:
            conn.execute(text("SET LOCAL lock_timeout='3s'"))
            conn.execute(text('LOCK TABLE tech_etl.app_key_change_request IN EXCLUSIVE MODE'))
            row = conn.execute(text("SELECT *, created_at < now()-interval '20 minutes' AS expired FROM tech_etl.app_key_change_request WHERE id=:id"), {'id':operation}).mappings().first()
            if not row or row['actor'] != user.email:
                raise ValueError('Предпросмотр не найден для вашего пользователя')
            if row['state'] == 'done':
                return json.loads(row['result'])
            if row['state'] not in {'previewed','issue_created'}:
                raise ValueError('Операция уже выполняется или требует проверки YouTrack. Повторное создание заблокировано')
            if row['state']=='previewed' and row['expired']:
                raise ValueError('Предпросмотр старше 20 минут; выполните проверку заново')
            conn.execute(text("UPDATE tech_etl.app_key_change_request SET state='processing' WHERE id=:id"), {'id':operation})
            plan = json.loads(row['plan'])
            issue = json.loads(row['issue']) if row['issue'] else None
        try:
            context = self.context(plan['mode'],plan['schema'],plan['table'])
            identities = {key:{k:v for k,v in repo.items() if k!='token'} for key,repo in context['repositories'].items()}
            if identities != plan['repositories']:
                raise ValueError('Настройки репозиториев изменились; требуется новый предпросмотр')
            if issue is None:
                for f in plan['files']:
                    current = next((i['before'] for i in context['files'] if i['repository']==f['repository'] and i['path']==f['path']), None)
                    if current != f['before']:
                        raise ValueError('Metadata изменились после предпросмотра; выполните проверку заново')
                with self.source_engine(plan['mode']) as engine:
                    counts=check_keys(engine,plan['schema'],plan['table'],plan['keys'])
                if counts['duplicate_groups'] or counts['null_rows']:
                    raise ValueError('Данные изменились: новый ключ содержит дубли или NULL')
                plan['checks'] = {key: counts[key] for key in ('row_count', 'duplicate_groups', 'null_rows')}
        except Exception:
            self._save(operation,'issue_created' if issue else 'invalid', issue=issue)
            raise
        if issue is None:
            try:
                issue=self.create_issue(user,plan)
                if not issue.get('issue_id'):
                    raise ValueError('YouTrack не подтвердил создание')
            except Exception:
                self._save(operation,'uncertain')
                raise ValueError('Создание задачи не подтверждено. Проверьте YouTrack вручную; повторный POST заблокирован') from None
            self._save(operation,'processing',issue=issue)
        result={'issue':issue,'operation_id':operation,'merge_requests':[]}
        try:
            for name in sorted({f['repository'] for f in plan['files']}):
                result['merge_requests'].append(publish(context['repositories'][name], issue['issue_id'],
                    [f for f in plan['files'] if f['repository']==name], user.email))
            self._save(operation,'done',issue=issue,result=result)
        except Exception:
            logging.getLogger('uvicorn.error').exception('[KEY CHANGE] MR delivery failed operation=%s',operation)
            result['delivery_error']='Задача уже создана; не создавайте другую. Повторите публикацию с тем же номером операции'
            self._save(operation,'issue_created',issue=issue,result=result)
            return result
        if self.comment:
            try:self.comment(plan,issue,result)
            except Exception:result['comment_error']='MR созданы, комментарий в YouTrack не добавлен'
        return result


def publish(repo, task, files, author):
    if not re.fullmatch(r'[A-Z][A-Z0-9_]*-\d+',task):raise ValueError('Некорректный номер задачи')
    options={k:repo[k] for k in ('project','token','api_url','ssl_verify')}
    target=repo['target_branch']; base=repo.get('base_branch') or target; branch='feature/'+task
    exists=resource_exists(path='repository/branches/'+quote(branch,safe=''),**options)
    ref=branch if exists else base
    actions=[]
    for f in files:
        current=file_content(file_path=f['path'],ref=ref,**options)
        if current == f['after']:continue
        if current != f['before']:raise ValueError('Файл изменился после предпросмотра: '+f['path'])
        action={'action':'delete' if f['after'] is None else 'update' if current is not None else 'create','file_path':f['path']}
        if f['after'] is not None:action['content']=f['after']
        if current is not None:
            meta=_gitlab_json_request(path='repository/files/'+quote(f['path'],safe=''),query={'ref':ref},**options)
            if not meta.get('last_commit_id') or base64.b64decode(meta.get('content') or '').decode('utf-8') != current:
                raise ValueError('Ревизия или содержимое файла изменились при проверке')
            action['last_commit_id']=meta['last_commit_id']
        actions.append(action)
    if actions:
        payload={'branch':branch,'commit_message':task+': change table key','actions':actions}
        if not exists:payload['start_branch']=base
        _gitlab_json_request(path='repository/commits',method='POST',payload=payload,**options)
    if not actions and not exists:
        _gitlab_json_request(path='repository/branches',method='POST',payload={'branch':branch,'ref':base},**options)
    mrs=_gitlab_json_request(path='merge_requests',query={'state':'opened','source_branch':branch,'target_branch':target},**options)
    mr=mrs[0] if mrs else _gitlab_json_request(path='merge_requests',method='POST',payload={'source_branch':branch,
        'target_branch':target,'title':task+': изменение ключа','description':'Author: '+author+'\n\n'+ '\n'.join(f['path'] for f in files)},**options)
    return {'project':repo['project'],'mr_url':mr.get('web_url'),'branch':branch}
