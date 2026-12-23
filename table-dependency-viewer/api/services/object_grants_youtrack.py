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
    def __init__(self, *, base_url, token, ssl_verify, running_state='В работе', completed_state='Завершено'):
        self.base_url,self.token=base_url.rstrip('/'),token
        self.ssl_verify=_normalize_bool(ssl_verify)
        self.running_state,self.completed_state=running_state,completed_state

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

    def set_state(self, issue_path, state):
        issue=self.request(issue_path,query={'fields':'customFields(id,name,$type,value(name,localizedName))'})
        fields=[item for item in issue.get('customFields') or [] if item.get('$type')=='StateIssueCustomField']
        if len(fields)!=1 or not fields[0].get('id'):raise ValueError('В задаче YouTrack не найдено однозначное поле состояния')
        field=fields[0];value=field.get('value') or {}
        if state.casefold() in {str(value.get(key) or '').casefold() for key in ('name','localizedName')}:return
        self.request(issue_path+'/customFields/'+quote(field['id'],safe=''),
            payload={'$type':'StateIssueCustomField','value':{'name':state}})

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
            self.set_state(issue_path,self.running_state)
            delivery['issue_running_updated']=True
        if state=='success':
            if not delivery.get('issue_completed_updated'):
                self.set_state(issue_path,self.completed_state)
                delivery['issue_completed_updated']=True
            if not delivery.get('issue_comment_added'):
                if not self.comment_exists(issue_path,delivery['dag_run_id']):
                    self.request(issue_path+'/comments',payload={'text':completion_comment(plan,result)})
                delivery['issue_comment_added']=True
