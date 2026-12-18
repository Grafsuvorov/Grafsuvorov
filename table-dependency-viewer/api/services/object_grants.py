"""SELECT-only metadata requests. The API publishes reviewed diffs, never SQL grants."""
import base64
import copy
import difflib
import hashlib
import logging
import json
from uuid import uuid4
from urllib.parse import quote
import yaml
from sqlalchemy import text
from .entity_dev_meta import _gitlab_json_request
from .gitlab_delivery import file_content, resource_exists

DDL = '''CREATE TABLE IF NOT EXISTS tech_etl.app_grant_change_request (
 id text PRIMARY KEY, created_at timestamptz NOT NULL DEFAULT now(), actor text NOT NULL,
 state text NOT NULL, plan text NOT NULL, result text
) DISTRIBUTED BY (id)'''


def encode(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,default=str)


def change_grants(content, kind, grantee, action):
    """Replace just the grants block, retaining comments and spelling elsewhere."""
    data=yaml.safe_load(content)
    if not isinstance(data,dict):raise ValueError('Некорректный YAML объекта')
    target=data.get('relation') if kind=='dbt' else data
    if not isinstance(target,dict):raise ValueError('В dbt YAML отсутствует relation')
    entries=target.get('grants')
    if entries is None:entries=[]
    if not isinstance(entries,list):raise ValueError('grants должен быть списком')
    entries=copy.deepcopy(entries);found=False;result=[]
    field='privs' if kind=='dbt' else 'privileges'
    for original in entries:
        entry=copy.deepcopy(original)
        if not isinstance(entry,dict) or not isinstance(entry.get('grantee'),str):
            raise ValueError('Некорректная запись grants')
        if entry['grantee']!=grantee:
            result.append(entry);continue
        found=True
        raw=entry.get(field) or []
        values=[p.strip() for p in raw.split(',') if p.strip()] if isinstance(raw,str) else raw
        if not isinstance(values,list) or any(not isinstance(v,str) for v in values):
            raise ValueError('Некорректный набор прав')
        if action=='grant' and any(v.casefold()=='select' for v in values):
            result.append(entry);continue
        values=[v for v in values if v.casefold()!='select']
        if action=='grant':values.append('select' if kind=='dbt' else 'SELECT')
        if values:
            entry[field]=', '.join(values) if isinstance(raw,str) else values
            result.append(entry)
    if action=='grant' and not found:
        result.append(dict(grantee=grantee,**{field:'select' if kind=='dbt' else ['SELECT']}))
    if action not in {'grant','revoke'}:raise ValueError('Разрешено только выдать или забрать SELECT')
    if entries==result:return content
    return replace_grants_block(content,kind,result)


def replace_grants_block(content, kind, result):
    node=yaml.compose(content)
    if kind=='dbt':
        relations=[v for k,v in node.value if k.value=='relation']
        if len(relations)!=1:raise ValueError('В YAML должна быть одна секция relation')
        node=relations[0]
    if not isinstance(node,yaml.MappingNode) or node.flow_style:
        raise ValueError('Для изменения grants используйте блочный YAML объекта')
    if sum(k.value=='grants' for k,v in node.value)>1:
        raise ValueError('В YAML найдено несколько секций grants')
    indent=2 if kind=='dbt' else 0
    dumped=yaml.safe_dump({'grants':result},allow_unicode=True,sort_keys=False,width=1000)
    block=''.join(' '*indent+line+'\n' for line in dumped.splitlines())
    lines=content.splitlines(keepends=True)
    pair=next(((k,v) for k,v in node.value if k.value=='grants'),None)
    if pair:
        key,value=pair
        start=sum(map(len,lines[:key.start_mark.line]))
        position=next(index for index,(k,v) in enumerate(node.value) if k.value=='grants')
        following=node.value[position+1][0] if position+1<len(node.value) else None
        mark=following.start_mark if following is not None else node.end_mark
        end=sum(map(len,lines[:mark.line])) if following is not None or mark.column==0 else mark.index
        return content[:start]+block+content[end:]
    position=node.end_mark.index
    if node.end_mark.column==0:position=sum(map(len,lines[:node.end_mark.line]))
    prefix=content[:position]
    return prefix+('' if not prefix or prefix.endswith('\n') else '\n')+block+content[position:]


def publish(repo, operation, files, author, reason):
    options={k:repo[k] for k in ('project','token','api_url','ssl_verify')}
    branch='access/select-'+operation
    exists=resource_exists(path='repository/branches/'+quote(branch,safe=''),**options)
    target=repo['target_branch']
    ref=branch if exists else target
    actions=[]
    for item in files:
        current=file_content(file_path=item['path'],ref=ref,**options)
        if current==item['after']:continue
        if current!=item['before']:raise ValueError('Файл изменился после предпросмотра: '+item['path'])
        meta=_gitlab_json_request(path='repository/files/'+quote(item['path'],safe=''),query={'ref':ref},**options)
        body=base64.b64decode(meta.get('content') or '').decode('utf-8')
        if not meta.get('last_commit_id') or body!=current:raise ValueError('Ревизия файла изменилась: '+item['path'])
        actions.append(dict(action='update',file_path=item['path'],content=item['after'],last_commit_id=meta['last_commit_id']))
    if actions:
        payload=dict(branch=branch,commit_message='SELECT: '+reason,actions=actions)
        if not exists:payload['start_branch']=target
        _gitlab_json_request(path='repository/commits',method='POST',payload=payload,**options)
    if not actions and not exists:
        return dict(project=repo['project'],mr_url=None,branch=None,target_branch=target,status='unchanged')
    opened=_gitlab_json_request(path='merge_requests',query={'state':'opened','source_branch':branch,'target_branch':target},**options)
    mr=opened[0] if opened else _gitlab_json_request(path='merge_requests',method='POST',payload=dict(
        source_branch=branch,target_branch=target,title=('SELECT: '+reason)[:250],
        description='Автор: '+author+'\n\n'+reason+'\n\n'+'\n'.join(item['target']+' · '+item['action']+' SELECT · '+item['grantee'] for item in files),remove_source_branch=True),**options)
    if not mr.get('web_url'):raise ValueError('GitLab не подтвердил создание MR; повторите с тем же номером операции')
    return dict(project=repo['project'],mr_url=mr.get('web_url'),branch=branch,target_branch=target)


def issue_description(user, plan, result):
    action='Выдать' if plan['action']=='grant' else 'Отозвать'
    targets=sorted({item['target'] for item in plan['files']})
    lines=['## Изменение доступа к объектам',f"**Получатель:** `{plan['grantee']}`",
           f'**Действие:** {action} SELECT',f'**Автор:** {user.email}',
           f"**Операция:** `{result['operation_id']}`",'', '## Объекты']
    lines.extend(f"- `{target}` — {action.lower()} SELECT для `{plan['grantee']}`." for target in targets)
    lines.extend(['','## Причина',plan['reason'],'','## Merge requests'])
    for mr in result['merge_requests']:
        target=mr.get('target_branch') or 'основная ветка'
        lines.append(f"- [{mr['project']}]({mr['mr_url']}) → {target}" if mr.get('mr_url') else f"- {mr['project']}: изменения уже в {target}.")
    return '\n'.join(lines)


class GrantChanges:
    def __init__(self, engine, context, create_issue=None):
        self.engine,self.context,self.create_issue=engine,context,create_issue
    def objects(self, search):
        with self.engine.begin() as conn:
            conn.execute(text("SET LOCAL statement_timeout='10s'"))
            rows=conn.execute(text('''SELECT n.nspname AS schema_name,c.relname AS table_name FROM pg_catalog.pg_class c
                JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace WHERE c.relkind IN ('r','p','v','m','f')
                AND n.nspname NOT IN ('pg_catalog','information_schema') AND n.nspname NOT LIKE 'pg_%'
                AND (n.nspname || '.' || c.relname) ILIKE :search ORDER BY 1,2 LIMIT 60'''),{'search':'%'+search+'%'}).mappings().all()
        return dict(items=[dict(row) for row in rows])
    def roles(self, search):
        with self.engine.begin() as conn:
            conn.execute(text("SET LOCAL statement_timeout='10s'"))
            rows=conn.execute(text('SELECT rolname FROM pg_catalog.pg_roles WHERE rolname ILIKE :search ORDER BY rolname LIMIT 60'),{'search':'%'+search+'%'}).mappings().all()
        return dict(items=[row['rolname'] for row in rows])
    def validate_role(self, grantee):
        with self.engine.begin() as conn:
            conn.execute(text("SET LOCAL statement_timeout='10s'"))
            if not conn.execute(text('SELECT 1 FROM pg_catalog.pg_roles WHERE rolname=:name'),dict(name=grantee)).scalar():
                raise ValueError('Пользователь или роль не найдены в PROD Greenplum')
    def preview(self, user, objects, grantee, action, reason):
        self.validate_role(grantee)
        files={};repos={};sources={}
        for obj in objects:
            context=self.context(obj['schema_name'],obj['table_name'])
            repos.update(context['repositories'])
            for item in context['files']:
                sources[(item['repository'],item['path'])]=hashlib.sha256(item['before'].encode()).hexdigest()
                after=change_grants(item['before'],item['kind'],grantee,action)
                if after==item['before']:continue
                value={**item,'after':after,'target':obj['schema_name']+'.'+obj['table_name'],'action':action,'grantee':grantee}
                key=(item['repository'],item['path'])
                if key in files and files[key]['after']!=after:raise ValueError('Конфликт объектов в одном YAML')
                files[key]=value
        if not files:raise ValueError('Изменений нет: выбранные права уже соответствуют запросу')
        operation=str(uuid4())
        plan=dict(files=list(files.values()),repositories={k:{x:y for x,y in v.items() if x!='token'} for k,v in repos.items()},
                  sources=[dict(repository=key[0],path=key[1],fingerprint=value) for key,value in sorted(sources.items())],
                  objects=objects,grantee=grantee,action=action,reason=reason)
        with self.engine.begin() as conn:
            if not conn.execute(text("SELECT 1 FROM pg_catalog.pg_tables WHERE schemaname='tech_etl' AND tablename='app_grant_change_request'")).scalar():
                conn.execute(text(DDL))
            conn.execute(text("INSERT INTO tech_etl.app_grant_change_request(id,actor,state,plan) VALUES(:id,:actor,'previewed',:plan)"),
                         dict(id=operation,actor=user.email,plan=encode(plan)))
        return dict(operation_id=operation,files=[{**{k:v for k,v in f.items() if k not in {'before','after'}},'diff':''.join(difflib.unified_diff(f['before'].splitlines(True),f['after'].splitlines(True),fromfile=f['path'],tofile=f['path']))} for f in files.values()])
    def status(self, user, operation):
        with self.engine.connect() as conn:
            row=conn.execute(text('SELECT actor,state,result FROM tech_etl.app_grant_change_request WHERE id=:id'),dict(id=operation)).mappings().first()
        if not row or row['actor']!=user.email:raise ValueError('Операция не найдена для вашего пользователя')
        result=json.loads(row['result']) if row['result'] else None
        return dict(operation_id=operation,state=row['state'],result=result,
                    task_pending=bool(self.create_issue and row['state']=='done' and not (result or {}).get('issue')))
    def apply(self, user, operation):
        with self.engine.begin() as conn:
            conn.execute(text("SET LOCAL lock_timeout='3s'"))
            conn.execute(text('LOCK TABLE tech_etl.app_grant_change_request IN EXCLUSIVE MODE'))
            row=conn.execute(text("SELECT *,created_at < now()-interval '20 minutes' AS expired FROM tech_etl.app_grant_change_request WHERE id=:id"),dict(id=operation)).mappings().first()
            if not row or row['actor']!=user.email:raise ValueError('Операция не найдена для вашего пользователя')
            previous=json.loads(row['result']) if row['result'] else {}
            task_only=bool(row['state']=='done' and self.create_issue and not previous.get('issue'))
            if row['state']=='done' and not task_only:return previous
            if not task_only and row['state'] not in {'previewed','partial'}:raise ValueError('Операция выполняется; проверьте её статус и ветку в GitLab')
            if row['state']=='previewed' and row['expired']:raise ValueError('Предпросмотр устарел; выполните его заново')
            plan=json.loads(row['plan']);result=json.loads(row['result']) if row['result'] else dict(operation_id=operation,merge_requests=[])
            conn.execute(text("UPDATE tech_etl.app_grant_change_request SET state='processing' WHERE id=:id"),dict(id=operation))
        publishing=False
        try:
            if not task_only:
                self.validate_role(plan['grantee'])
                contexts=[self.context(obj['schema_name'],obj['table_name']) for obj in plan['objects']]
                repos={k:v for ctx in contexts for k,v in ctx['repositories'].items()}
                if {k:{x:y for x,y in v.items() if x!='token'} for k,v in repos.items()}!=plan['repositories']:
                    raise ValueError('Проект или признак on_dbt изменились; требуется новый предпросмотр')
                expected={(f['repository'],f['path']):f['before'] for ctx in contexts for f in ctx['files']}
                fingerprints={(repo,path):hashlib.sha256(value.encode()).hexdigest() for (repo,path),value in expected.items()}
                saved={(item['repository'],item['path']):item['fingerprint'] for item in plan['sources']}
                if fingerprints!=saved:
                    raise ValueError('YAML изменился после предпросмотра; требуется новая проверка')
                publishing=True
                done={mr['project'] for mr in result['merge_requests']}
                for key in sorted({f['repository'] for f in plan['files']}):
                    if repos[key]['project'] in done:continue
                    result['merge_requests'].append(publish(repos[key],operation,[f for f in plan['files'] if f['repository']==key],user.email,plan['reason']))
                    self.save(operation,'processing',result)
            if self.create_issue and not result.get('issue'):
                # Persist the attempt before POST. An uncertain response must never trigger another POST.
                self.save(operation,'creating_issue',result)
                try:
                    issue=self.create_issue(user,plan,result)
                    if not issue.get('issue_id'):
                        raise ValueError('YouTrack не подтвердил создание задачи')
                except Exception:
                    logging.getLogger('uvicorn.error').exception('[GRANTS] task creation uncertain operation=%s',operation)
                    result['state']='uncertain'
                    result['error']='MR сохранены. Создание задачи не подтверждено; проверьте YouTrack по номеру операции перед повторным созданием'
                    self.save(operation,'uncertain',result)
                    return result
                result['issue']=issue
                self.save(operation,'processing',result)
            result.pop('error',None);self.save(operation,'done',result)
        except Exception:
            logging.getLogger('uvicorn.error').exception('[GRANTS] publish failed operation=%s',operation)
            if not publishing:
                result['error']='Роль, metadata или настройки изменились либо недоступны. Выполните новый предпросмотр; уже созданные MR сохранены'
                result['state']='invalid'
                self.save(operation,'invalid',result)
                return result
            result['error']='Не все MR опубликованы. Повторите с тем же номером операции; созданные MR будут сохранены'
            self.save(operation,'partial',result)
        return {**result,'operation_id':operation}
    def save(self, operation, state, result):
        with self.engine.begin() as conn:
            conn.execute(text('UPDATE tech_etl.app_grant_change_request SET state=:state,result=:result WHERE id=:id'),dict(id=operation,state=state,result=encode(result)))
