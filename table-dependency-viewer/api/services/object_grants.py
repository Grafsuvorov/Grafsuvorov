"""SELECT-only metadata requests. The API publishes reviewed diffs, never SQL grants."""
import base64
import copy
import difflib
import hashlib
import logging
import re
from .youtrack_issue_errors import IssueCreationRejected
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


def access_action(action):
    return 'Предоставить доступ на чтение' if action=='grant' else 'Отозвать доступ на чтение'


def change_target(change):
    return change.get('target') or change['schema_name']+'.'+change['table_name']


def plan_changes(plan):
    if plan.get('changes'):return plan['changes']
    targets=sorted({item['target'] for item in plan['files']})
    return [dict(target=target,grantee=plan['grantee'],action=plan['action']) for target in targets]


def issue_summary(plan):
    changes=plan_changes(plan)
    recipients={row['grantee'] for row in changes};actions={row['action'] for row in changes}
    if len(recipients)==len(actions)==1:
        action=next(iter(actions))
        return f"{access_action(action)} {'для' if action=='grant' else 'у'} {next(iter(recipients))}"
    return 'Изменить доступ на чтение к выбранным объектам'


def access_notification_message(plan, result, event):
    delivery=result.get('delivery') or {}
    title={'started':'Началось применение прав.',
        'completed':'Изменение прав выполнено.' if delivery.get('dag_state')=='success' else delivery.get('message','MR созданы.'),
        'failed':'Не удалось завершить изменение прав.'}[event]
    lines=['Доступ к данным — '+title]
    issue=result.get('issue') or {}
    if issue.get('issue_id'):lines.append('Задача: '+issue['issue_id'])
    if issue.get('link'):lines.append(issue['link'])
    changes=plan_changes(plan)
    for row in changes[:8]:
        lines.append((change_target(row)+' · '+access_action(row['action'])+' · '+row['grantee'])[:240])
    if len(changes)>8:lines.append('Ещё назначений: '+str(len(changes)-8)+'. Полный список в задаче.')
    if event=='failed':lines.append(str(delivery.get('message') or '')[:500])
    if delivery.get('dag_url'):lines.append('Airflow: '+delivery['dag_url'])
    if delivery.get('pipeline_url'):lines.append('Pipeline ETL: '+delivery['pipeline_url'])
    if event=='completed' and delivery.get('dag_state')=='success' and any(item.get('auto_merge') is False for item in result.get('merge_requests',[])):
        lines.append('MR dbt ожидает ручного мерджа; изменения dbt ещё не применены.')
    return '\n'.join(lines)


def file_change_lines(files):
    lines=[]
    for item in files:
        for row in item.get('changes') or [item]:
            line=change_target(row)+' · '+access_action(row['action']).lower()+' · '+row['grantee']
            if line not in lines:lines.append(line)
    return '\n'.join(lines)


def publish(repo, operation, files, author, reason, issue=None):
    options={k:repo[k] for k in ('project','token','api_url','ssl_verify')}
    issue_id=str((issue or {}).get('issue_id') or '').upper()
    if issue is not None and not re.fullmatch(r'[A-Z][A-Z0-9_]*-\d+',issue_id):
        raise ValueError('YouTrack не вернул корректный номер задачи для ветки')
    branch='grante/'+issue_id.lower() if issue_id else 'access/select-'+operation
    exists=resource_exists(path='repository/branches/'+quote(branch,safe=''),**options)
    target=repo['target_branch']
    ref=branch if exists else target
    actions=[];commit_sha=None
    for item in files:
        current=file_content(file_path=item['path'],ref=ref,**options)
        if current==item['after']:continue
        if current!=item['before']:raise ValueError('Файл изменился после предпросмотра: '+item['path'])
        meta=_gitlab_json_request(path='repository/files/'+quote(item['path'],safe=''),query={'ref':ref},**options)
        body=base64.b64decode(meta.get('content') or '').decode('utf-8')
        if not meta.get('last_commit_id') or body!=current:raise ValueError('Ревизия файла изменилась: '+item['path'])
        actions.append(dict(action='update',file_path=item['path'],content=item['after'],last_commit_id=meta['last_commit_id']))
    if actions:
        payload=dict(branch=branch,commit_message=(issue_id+': ' if issue_id else '')+'Доступ на чтение: '+reason,actions=actions)
        if not exists:payload['start_branch']=target
        commit=_gitlab_json_request(path='repository/commits',method='POST',payload=payload,**options)
        commit_sha=commit.get('id')
    if not actions and not exists:
        return dict(project=repo['project'],mr_url=None,branch=None,target_branch=target,status='unchanged')
    opened=_gitlab_json_request(path='merge_requests',query={'state':'opened','source_branch':branch,'target_branch':target},**options)
    mr=opened[0] if opened else _gitlab_json_request(path='merge_requests',method='POST',payload=dict(
        source_branch=branch,target_branch=target,title=((issue_id+': ' if issue_id else '')+'Доступ на чтение: '+reason)[:250],
        description=((f"Задача: [{issue_id}]({issue['link']})\n\n" if issue.get('link') else f'Задача: {issue_id}\n\n') if issue else '')+'Автор: '+author+'\n\n'+reason+'\n\n'+file_change_lines(files),remove_source_branch=True),**options)
    if not mr.get('web_url'):raise ValueError('GitLab не подтвердил создание MR; повторите с тем же номером операции')
    return dict(project=repo['project'],mr_url=mr.get('web_url'),mr_iid=mr.get('iid'),
        sha=commit_sha or mr.get('sha') or (mr.get('diff_refs') or {}).get('head_sha'),branch=branch,target_branch=target)


def issue_description(user, plan, result):
    changes=plan_changes(plan)
    lines=['## Изменение доступа к объектам',f'**Автор:** {user.email}','','## Объекты и права']
    lines.extend(f"- `{change_target(row)}` — {access_action(row['action']).lower()} для `{row['grantee']}`." for row in changes)
    lines.extend(['','## Причина',plan['reason']])
    if result['merge_requests']:lines.extend(['','## Merge requests'])
    for mr in result['merge_requests']:
        target=mr.get('target_branch') or 'основная ветка'
        lines.append(f"- [{mr['project']}]({mr['mr_url']}) → {target}" if mr.get('mr_url') else f"- {mr['project']}: изменения уже в {target}.")
    return '\n'.join(lines)


def update_issue_description(*, base_url, token, ssl_verify, issue_id, description):
    """Append MR links while retaining manual edits to the task description."""
    from urllib.request import Request
    from .entity_dev_meta import _urlopen_without_proxy
    from .prototype_review import _normalize_bool
    marker='## Merge requests'
    if marker not in description:return
    desired=description.split(marker,1)[1].strip().splitlines()
    endpoint=base_url.rstrip('/')+'/api/issues/'+quote(issue_id,safe='')
    headers={'Authorization':'Bearer '+token,'Content-Type':'application/json','Accept':'application/json'}
    with _urlopen_without_proxy(Request(endpoint+'?fields=description',headers=headers),timeout=15,
                                ssl_verify=_normalize_bool(ssl_verify)) as response:
        current=json.loads(response.read().decode('utf-8')).get('description') or ''
    additions=[]
    for line in desired:
        urls=re.findall(r'\]\(([^)]+)\)',line)
        if line not in current and not any(url in current for url in urls):additions.append(line)
    if not additions:return
    heading=re.search(r'(?m)^## Merge requests\s*$',current)
    if heading:
        following=re.search(r'(?m)^## ',current[heading.end():])
        position=heading.end()+following.start() if following else len(current)
        updated=current[:position].rstrip()+'\n'+'\n'.join(additions)+'\n\n'+current[position:]
    else:updated=current.rstrip()+'\n\n'+marker+'\n'+'\n'.join(additions)+'\n'
    request=Request(endpoint,data=json.dumps({'description':updated}).encode('utf-8'),headers=headers,method='POST')
    with _urlopen_without_proxy(request,timeout=15,ssl_verify=_normalize_bool(ssl_verify)):
        pass


class GrantChanges:
    def __init__(self, engine, context, create_issue=None, update_issue=None, delivery=None, notify=None):
        self.engine,self.context,self.create_issue,self.update_issue=engine,context,create_issue,update_issue
        self.delivery=delivery
        self.notify=notify
    def current_grants(self, schema_name, table_name):
        context=self.context(schema_name,table_name)
        entries={}
        for item in context['files']:
            data=yaml.safe_load(item['before']) or {}
            target=data.get('relation') if item['kind']=='dbt' else data
            for grant in (target or {}).get('grants') or []:
                name=grant.get('grantee')
                if not name:continue
                raw=grant.get('privs' if item['kind']=='dbt' else 'privileges') or []
                privileges=[value.strip().upper() for value in raw.split(',')] if isinstance(raw,str) else [str(value).upper() for value in raw]
                entry=entries.setdefault(name,dict(grantee=name,privileges=set(),repositories=set()))
                entry['privileges'].update(privileges);entry['repositories'].add(item['repository'])
        return dict(schema_name=schema_name,table_name=table_name,source='yaml',items=[
            dict(grantee=name,privileges=sorted(entry['privileges']),repositories=sorted(entry['repositories']))
            for name,entry in sorted(entries.items())])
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
    def preview(self, user, objects=None, grantee=None, action=None, reason='', direction='', changes=None):
        requested=changes if changes is not None else [{**obj,'grantee':grantee,'action':action} for obj in (objects or [])]
        if not requested or len(requested)>60:raise ValueError('Добавьте от 1 до 60 строк прав')
        normalized={}
        for row in requested:
            value={key:str(row.get(key) or '').strip() for key in ('schema_name','table_name','grantee','action')}
            if not all(value.values()) or value['action'] not in {'grant','revoke'}:raise ValueError('Укажите объект, получателя и действие для каждой строки')
            key=(value['schema_name'],value['table_name'],value['grantee'])
            if key in normalized and normalized[key]['action']!=value['action']:
                raise ValueError('Один получатель для одного объекта одновременно указан на предоставление и отзыв')
            normalized[key]=value
        requested=list(normalized.values())
        for name in sorted({row['grantee'] for row in requested}):self.validate_role(name)
        objects=list({(row['schema_name'],row['table_name']):{key:row[key] for key in ('schema_name','table_name')} for row in requested}.values())
        if len(objects)>30:raise ValueError('За один запрос можно выбрать не более 30 объектов')
        files={};repos={};sources={};contexts={}
        for row in requested:
            identity=(row['schema_name'],row['table_name'])
            if identity not in contexts:contexts[identity]=self.context(*identity)
            context=contexts[identity];repos.update(context['repositories'])
            for item in context['files']:
                key=(item['repository'],item['path'])
                fingerprint=hashlib.sha256(item['before'].encode()).hexdigest()
                if key in sources and sources[key]!=fingerprint:raise ValueError('Содержимое YAML изменилось при проверке')
                sources[key]=fingerprint
                current=files.get(key)
                target=change_target(row)
                if current and current['target']!=target:raise ValueError('Разные объекты указывают на один YAML')
                before=current['after'] if current else item['before']
                after=change_grants(before,item['kind'],row['grantee'],row['action'])
                if after==before:continue
                change={**row,'target':target}
                if current:
                    current['after']=after;current['changes'].append(change)
                else:files[key]={**item,'after':after,'target':target,'changes':[change]}
        files={key:value for key,value in files.items() if value['before']!=value['after']}
        if not files:raise ValueError('Изменений нет: выбранные права уже соответствуют запросу')
        operation=str(uuid4())
        plan=dict(files=list(files.values()),repositories={k:{x:y for x,y in v.items() if x!='token'} for k,v in repos.items()},
                  sources=[dict(repository=key[0],path=key[1],fingerprint=value) for key,value in sorted(sources.items())],
                  objects=objects,changes=requested,grantee=grantee,action=action,reason=reason,direction=direction)
        with self.engine.begin() as conn:
            if not conn.execute(text("SELECT 1 FROM pg_catalog.pg_tables WHERE schemaname='tech_etl' AND tablename='app_grant_change_request'")).scalar():
                conn.execute(text(DDL))
            conn.execute(text("INSERT INTO tech_etl.app_grant_change_request(id,actor,state,plan) VALUES(:id,:actor,'previewed',:plan)"),
                         dict(id=operation,actor=user.email,plan=encode(plan)))
        return dict(operation_id=operation,files=[{**{k:v for k,v in f.items() if k not in {'before','after'}},'diff':''.join(difflib.unified_diff(f['before'].splitlines(True),f['after'].splitlines(True),fromfile=f['path'],tofile=f['path']))} for f in files.values()])
    def status(self, user, operation):
        with self.engine.connect() as conn:
            row=conn.execute(text('SELECT actor,state,result FROM tech_etl.app_grant_change_request WHERE id=:id'),dict(id=operation)).mappings().first()
        if not row or row['actor']!=user.email:raise ValueError('Запрос не найден для вашего пользователя')
        result=json.loads(row['result']) if row['result'] else None
        return dict(operation_id=operation,state=row['state'],result=result,
                    task_pending=bool(self.create_issue and row['state']=='done' and not (result or {}).get('issue')),
                    links_pending=bool(self.update_issue and row['state']=='done' and (result or {}).get('issue_update_error')))
    def apply(self, user, operation):
        with self.engine.begin() as conn:
            conn.execute(text("SET LOCAL lock_timeout='3s'"))
            conn.execute(text('LOCK TABLE tech_etl.app_grant_change_request IN EXCLUSIVE MODE'))
            row=conn.execute(text("SELECT *,created_at < now()-interval '20 minutes' AS expired FROM tech_etl.app_grant_change_request WHERE id=:id"),dict(id=operation)).mappings().first()
            if not row or row['actor']!=user.email:raise ValueError('Запрос не найден для вашего пользователя')
            previous=json.loads(row['result']) if row['result'] else {}
            resume_only=bool(row['state']=='done' and ((self.create_issue and not previous.get('issue'))
                or (self.update_issue and previous.get('issue_update_error'))))
            if row['state']=='done' and not resume_only:return previous
            if not resume_only and row['state'] not in {'previewed','partial','issue_rejected'}:
                raise ValueError('Запрос уже выполняется; проверьте задачу в YouTrack')
            if row['state']=='previewed' and row['expired']:raise ValueError('Предпросмотр устарел; выполните его заново')
            plan=json.loads(row['plan']);result=previous or dict(operation_id=operation,merge_requests=[])
            conn.execute(text("UPDATE tech_etl.app_grant_change_request SET state='processing' WHERE id=:id"),dict(id=operation))
        phase='validation'
        state='done'
        try:
            if not resume_only:
                for name in sorted({row['grantee'] for row in plan_changes(plan)}):self.validate_role(name)
                contexts=[self.context(obj['schema_name'],obj['table_name']) for obj in plan['objects']]
                repos={k:v for ctx in contexts for k,v in ctx['repositories'].items()}
                if {k:{x:y for x,y in v.items() if x!='token'} for k,v in repos.items()}!=plan['repositories']:
                    raise ValueError('Проект или признак on_dbt изменились; требуется новый предпросмотр')
                expected={(f['repository'],f['path']):f['before'] for ctx in contexts for f in ctx['files']}
                fingerprints={(repo,path):hashlib.sha256(value.encode()).hexdigest() for (repo,path),value in expected.items()}
                saved={(item['repository'],item['path']):item['fingerprint'] for item in plan['sources']}
                if fingerprints!=saved:raise ValueError('YAML изменился после предпросмотра; требуется новая проверка')
            phase='issue'
            if self.create_issue and not result.get('issue'):
                self.save(operation,'creating_issue',result)
                try:
                    issue=self.create_issue(user,plan,result)
                    if issue.get('status')=='not_configured':
                        raise IssueCreationRejected('YouTrack не настроен; задача не отправлена')
                    if not re.fullmatch(r'[A-Z][A-Z0-9_]*-\d+',str(issue.get('issue_id') or '').upper()):
                        raise ValueError('YouTrack не подтвердил создание задачи')
                except IssueCreationRejected as exc:
                    result['state']='issue_rejected'
                    result['error']=str(exc)
                    result['issue_attempt']={'outcome':'rejected','http_status':exc.http_status}
                    self.save(operation,'issue_rejected',result)
                    return result
                except Exception:
                    logging.getLogger('uvicorn.error').exception('[GRANTS] task creation uncertain operation=%s',operation)
                    result['state']='uncertain'
                    result['error']='YouTrack не подтвердил создание задачи. Проверьте список задач перед повторным созданием'
                    self.save(operation,'uncertain',result)
                    return result
                result['issue']=issue
                self.save(operation,'processing',result)
            phase='publishing'
            if not resume_only:
                done={mr['project'] for mr in result['merge_requests']}
                for key in sorted({f['repository'] for f in plan['files']}):
                    if repos[key]['project'] in done:continue
                    args=[repos[key],operation,[f for f in plan['files'] if f['repository']==key],user.email,plan['reason']]
                    result['merge_requests'].append(publish(*args,issue=result['issue']) if result.get('issue') else publish(*args))
                    self.save(operation,'processing',result)
            result.pop('error',None)
            result.pop('state',None)
        except Exception:
            logging.getLogger('uvicorn.error').exception('[GRANTS] publish failed operation=%s',operation)
            if phase=='validation':
                result['error']='Роль, metadata или настройки изменились либо недоступны. Выполните новый предпросмотр; созданная задача и MR сохранены'
                result['state']='invalid';state='invalid'
            else:
                result['error']='Не все MR опубликованы. Нажмите «Повторить публикацию MR»; созданная задача сохранена'
                state='partial'
        if result.get('issue') and self.update_issue:
            try:
                self.update_issue(user,plan,result)
                result.pop('issue_update_error',None)
            except Exception:
                logging.getLogger('uvicorn.error').exception('[GRANTS] issue links update failed operation=%s',operation)
                result['issue_update_error']='Задача и MR сохранены; не удалось обновить ссылки в задаче'
        if state=='done' and self.delivery and not result.get('delivery'):
            result['delivery']=dict(stage='queued',message='MR созданы. Готовим мердж и deploy ETL')
        self.save(operation,state,result)
        if state=='done' and result.get('issue_update_error'):result={**result,'state':'links_pending'}
        return result
    def deliver_step(self, user, operation):
        """Serialize and persist one delivery step, including retries after a worker restart."""
        if not self.delivery:raise ValueError('Автоматическое применение прав не настроено')
        notification=None
        with self.engine.begin() as conn:
            conn.execute(text("SET LOCAL lock_timeout='3s'"))
            conn.execute(text('LOCK TABLE tech_etl.app_grant_change_request IN EXCLUSIVE MODE'))
            row=conn.execute(text('SELECT actor,state,plan,result FROM tech_etl.app_grant_change_request WHERE id=:id'),dict(id=operation)).mappings().first()
            if not row or row['actor']!=user.email:raise ValueError('Запрос не найден для вашего пользователя')
            if row['state']!='done':raise ValueError('Сначала завершите создание задачи и всех MR')
            plan=json.loads(row['plan']);result=json.loads(row['result'])
            if (result.get('delivery') or {}).get('stage')=='done':return result
            try:self.delivery(plan,result)
            except Exception as exc:
                logging.getLogger('uvicorn.error').exception('[GRANTS] delivery failed operation=%s',operation)
                result.setdefault('delivery',{}).update(stage='failed',message=str(exc))
            delivery=result.get('delivery') or {}
            event='failed' if delivery.get('stage')=='failed' else 'completed' if delivery.get('stage')=='done' else 'started' if delivery.get('dag_state')=='running' else None
            if self.notify and event:
                notices=delivery.setdefault('pulse_notifications',{})
                if event not in notices:
                    notices[event]='attempted'
                    notification=event
            conn.execute(text('UPDATE tech_etl.app_grant_change_request SET result=:result WHERE id=:id'),dict(id=operation,result=encode(result)))
        # Commit the attempt before sending, and release the journal lock during BotX calls.
        if notification:
            try:status=self.notify(user,plan,result,notification) or 'sent'
            except Exception:
                logging.getLogger('uvicorn.error').exception('[GRANTS] Pulse notification skipped operation=%s',operation)
                status='error'
            try:
                with self.engine.begin() as conn:
                    conn.execute(text("SET LOCAL lock_timeout='3s'"))
                    conn.execute(text('LOCK TABLE tech_etl.app_grant_change_request IN EXCLUSIVE MODE'))
                    row=conn.execute(text('SELECT result FROM tech_etl.app_grant_change_request WHERE id=:id'),dict(id=operation)).mappings().first()
                    result=json.loads(row['result'])
                    result['delivery'].setdefault('pulse_notifications',{})[notification]=status
                    conn.execute(text('UPDATE tech_etl.app_grant_change_request SET result=:result WHERE id=:id'),dict(id=operation,result=encode(result)))
            except Exception:
                logging.getLogger('uvicorn.error').exception('[GRANTS] Pulse result not saved operation=%s',operation)
        return result
    def deliver(self, user, operation, timeout=3600, interval=5):
        import time
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            try:result=self.deliver_step(user,operation)
            except Exception:
                logging.getLogger('uvicorn.error').exception('[GRANTS] delivery step will retry operation=%s',operation)
                time.sleep(interval)
                continue
            if result.get('delivery',{}).get('stage') in {'done','failed'}:return
            time.sleep(interval)
        # Keep the durable checkpoint; the UI can resume without a new issue or MR.
        with self.engine.begin() as conn:
            conn.execute(text('LOCK TABLE tech_etl.app_grant_change_request IN EXCLUSIVE MODE'))
            row=conn.execute(text('SELECT result FROM tech_etl.app_grant_change_request WHERE id=:id'),dict(id=operation)).mappings().first()
            result=json.loads(row['result'])
            if result.get('delivery',{}).get('stage') not in {'done','failed'}:
                result['delivery'].update(stage='paused',message='Ожидание заняло больше часа. Можно продолжить с сохранённого этапа')
                conn.execute(text('UPDATE tech_etl.app_grant_change_request SET result=:result WHERE id=:id'),dict(id=operation,result=encode(result)))
    def save(self, operation, state, result):
        with self.engine.begin() as conn:
            conn.execute(text('UPDATE tech_etl.app_grant_change_request SET state=:state,result=:result WHERE id=:id'),dict(id=operation,state=state,result=encode(result)))
