"""Update the access task from observed Airflow execution, with resumable notifications."""
import json
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request

from .entity_dev_meta import _urlopen_without_proxy
from .prototype_review import _normalize_bool
from .object_grants import plan_changes, change_target


def completion_comment(plan, result):
    etl_targets={file['target'] for file in plan['files'] if file['repository']=='etl'}
    changes=[row for row in plan_changes(plan) if change_target(row) in etl_targets]
    actions={row['action'] for row in changes}
    title='Права на чтение выданы.' if actions=={'grant'} else 'Права на чтение отозваны.' if actions=={'revoke'} else 'Изменение прав выполнено.'
    lines=[title,'']
    for row in changes:
        action='предоставлен доступ на чтение' if row['action']=='grant' else 'отозван доступ на чтение'
        lines.append(f"- `{change_target(row)}` — {action} для `{row['grantee']}`.")
    delivery=result['delivery']
    lines.extend(['',f"DAG [{delivery['dag_id']}]({delivery['dag_url']}) выполнен успешно."])
    if delivery.get('pipeline_url'):lines.append(f"[Deploy ETL]({delivery['pipeline_url']}) выполнен успешно.")
    if any(item.get('auto_merge') is False for item in result['merge_requests']):
        lines.append('MR dbt оставлен для ручного мерджа; изменения dbt ещё не применены.')
    return '\n'.join(lines)


class GrantIssueProgress:
    def __init__(self, *, base_url, token, ssl_verify, running_state='В работе', review_state='Проверка / Тест', completed_state='Завершена'):
        self.base_url,self.token=base_url.rstrip('/'),token
        self.ssl_verify=_normalize_bool(ssl_verify)
        self.running_state,self.completed_state=running_state,completed_state
        self.review_state=review_state

    def request(self, path, *, query=None, payload=None):
        if not self.base_url or not self.token:raise ValueError('Не настроен YouTrack для обновления задачи')
        url=self.base_url+'/api/'+path
        if query:url+='?'+urlencode(query)
        req=Request(url,headers={'Authorization':'Bearer '+self.token,'Content-Type':'application/json','Accept':'application/json'},
            data=json.dumps(payload,ensure_ascii=False).encode('utf-8') if payload is not None else None,
            method='POST' if payload is not None else 'GET')
        try:
            with _urlopen_without_proxy(req,timeout=20,ssl_verify=self.ssl_verify) as response:
                body=response.read().decode('utf-8')
                return json.loads(body) if body else None
        except HTTPError as exc:
            with exc:body=exc.read().decode('utf-8',errors='replace')
            raise ValueError(f'YouTrack вернул {exc.code} при обновлении задачи: '+body.replace(self.token,'***')) from None
        except Exception as exc:
            raise ValueError('Не удалось обновить задачу YouTrack: '+str(exc).replace(self.token,'***')) from None

    @staticmethod
    def normalized(value):return ' '.join(str(value or '').split()).casefold()

    def matches(self, field, state):
        value=field.get('value') or {}
        return self.normalized(state) in {self.normalized(value.get(key)) for key in ('name','localizedName')}

    def state_field(self, issue_path):
        issue=self.request(issue_path,query={'fields':'customFields(id,name,$type,value(name,localizedName))'})
        all_fields=issue.get('customFields') or []
        fields=[item for item in all_fields if item.get('$type') in {'StateIssueCustomField','StateMachineIssueCustomField'}]
        named=[item for item in fields if self.normalized(item.get('name')) in {'состояние','state'}]
        if len(named)==1:fields=named
        if len(fields)!=1 or not fields[0].get('id'):
            available=', '.join(str(item.get('name'))+' ('+str(item.get('$type'))+')' for item in all_fields[:12]) or 'нет доступных полей'
            raise ValueError('В задаче YouTrack не найдено однозначное поле состояния. Доступные поля: '+available)
        return fields[0]

    def set_state(self, issue_path, state):
        field=self.state_field(issue_path)
        if self.matches(field,state):return
        endpoint=issue_path+'/customFields/'+quote(field['id'],safe='')
        kind=field['$type']
        if kind=='StateMachineIssueCustomField':
            detail=self.request(endpoint,query={'fields':'id,name,$type,value(name,localizedName),possibleEvents(id,presentation)'})
            if self.matches(detail,state):return
            events=detail.get('possibleEvents') or []
            matches=[event for event in events if self.normalized(state) in
                {self.normalized(event.get('id')),self.normalized(event.get('presentation'))}]
            if len(matches)!=1 or not matches[0].get('id'):
                available=', '.join(str(event.get('presentation') or event.get('id')) for event in events) or 'нет доступных переходов'
                current=(detail.get('value') or {}).get('localizedName') or (detail.get('value') or {}).get('name') or 'не задано'
                raise ValueError(f'YouTrack: переход из «{current}» в «{state}» не найден. Доступные переходы: {available}')
            payload={'$type':kind,'id':field['id'],'event':{'id':matches[0]['id'],'$type':'Event'}}
        else:payload={'$type':kind,'value':{'name':state}}
        self.request(endpoint,payload=payload)
        if not self.matches(self.state_field(issue_path),state):
            raise ValueError('YouTrack не подтвердил переход в состояние «'+state+'»')

    def reach_state(self, issue_path, target):
        chain=list(dict.fromkeys(state for state in (self.running_state,self.review_state,self.completed_state) if state.strip()))
        field=self.state_field(issue_path)
        current=next((index for index,state in enumerate(chain) if self.matches(field,state)),-1)
        desired=chain.index(target)
        # Resume from the actual state: never reopen a task that reached a later step.
        for state in chain[current+1:desired+1]:self.set_state(issue_path,state)

    def comment_exists(self, issue_path, run_id):
        skip=0
        while True:
            comments=self.request(issue_path+'/comments',query={'fields':'id,text','$top':100,'$skip':skip})
            if not isinstance(comments,list):raise ValueError('YouTrack вернул некорректный список комментариев')
            if any(run_id in (item.get('text') or '') and (item.get('text') or '').startswith(
                ('Права на чтение выданы.','Права на чтение отозваны.','Изменение прав выполнено.')) for item in comments):return True
            if len(comments)<100:return False
            skip+=len(comments)

    def __call__(self, plan, result):
        delivery=result['delivery'];state=delivery.get('dag_state')
        if state not in {'running','success'} or not (result.get('issue') or {}).get('issue_id'):return
        issue_path='issues/'+quote(result['issue']['issue_id'],safe='')
        if state=='running' and not delivery.get('issue_running_updated'):
            self.reach_state(issue_path,self.running_state)
            delivery['issue_running_updated']=True
        if state=='success':
            if not delivery.get('issue_completed_updated'):
                self.reach_state(issue_path,self.completed_state)
                delivery['issue_completed_updated']=True
            if not delivery.get('issue_comment_added'):
                if not self.comment_exists(issue_path,delivery['dag_run_id']):
                    self.request(issue_path+'/comments',payload={'text':completion_comment(plan,result)})
                delivery['issue_comment_added']=True
