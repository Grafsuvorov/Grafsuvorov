"""Read-only reconciliation of an ambiguous YouTrack creation by exact operation UUID."""
import json
import re
from urllib.parse import urlencode
from urllib.request import Request
from urllib.error import HTTPError
from .entity_dev_meta import _urlopen_without_proxy
from .prototype_review import _normalize_bool


def find_issue_by_operation(*,base_url,token,ssl_verify,project_id,operation_id):
    if not token or not project_id:raise ValueError('Не настроен доступ к проекту YouTrack')
    if not re.fullmatch(r'[a-f0-9-]{36}',operation_id):raise ValueError('Некорректный номер операции')
    matches={}
    for page in range(5):
        query=urlencode({'query':'description: '+json.dumps(operation_id),
                         'fields':'idReadable,description,project(id)','$top':100,'$skip':page*100})
        request=Request(base_url.rstrip('/')+'/api/issues?'+query,headers={'Authorization':'Bearer '+token,'Accept':'application/json'})
        try:
            with _urlopen_without_proxy(request,timeout=15,ssl_verify=_normalize_bool(ssl_verify)) as response:
                rows=json.loads(response.read().decode('utf-8'))
        except Exception as exc:
            if isinstance(exc,HTTPError):exc.close()
            raise ValueError('Не удалось проверить задачи в YouTrack; повторное создание не разрешено') from None
        if not isinstance(rows,list):raise ValueError('YouTrack вернул некорректный результат поиска')
        for row in rows:
            if str((row.get('project') or {}).get('id'))!=str(project_id):continue
            # The search engine can match individual UUID tokens. Only the complete marker is accepted.
            if f'**Операция:** `{operation_id}`' not in str(row.get('description') or ''):continue
            issue_id=row.get('idReadable') or ''
            if re.fullmatch(r'[A-Z][A-Z0-9_]*-\d+',issue_id):matches[issue_id]=dict(issue_id=issue_id)
        if len(rows)<100:break
    else:raise ValueError('Результатов слишком много; проверьте задачи в YouTrack вручную')
    if len(matches)>1:raise ValueError('Найдены несколько задач с этим номером операции; проверьте их в YouTrack')
    return next(iter(matches.values()),None)
