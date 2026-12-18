"""Resolve the ETL delivery repository and distinguish GitLab 404 causes."""
import os
from pathlib import Path
import subprocess
from urllib.parse import quote,urlsplit
from .entity_dev_meta import _parse_gitlab_project,_gitlab_json_request
from .gitlab_delivery import file_content


def etl_repository(*, fallback_project, token, api_url, ssl_verify):
    explicit=os.getenv('OBJECT_GRANTS_ETL_PROJECT','').strip()
    project=_parse_gitlab_project(explicit)
    checkout=os.getenv('ENTITY_META_GIT_REPO','').strip()
    if not project and checkout:
        try:
            result=subprocess.run(['git','-C',str(Path(checkout).expanduser()),'config','--get','remote.origin.url'],
                                  capture_output=True,text=True,timeout=5,check=False)
        except (OSError,subprocess.TimeoutExpired):
            raise ValueError('Не удалось прочитать origin ETL-репозитория; задайте OBJECT_GRANTS_ETL_PROJECT') from None
        if result.returncode or not result.stdout.strip():
            raise ValueError('У ENTITY_META_GIT_REPO не найден origin; задайте OBJECT_GRANTS_ETL_PROJECT')
        origin=result.stdout.strip()
        if '://' in origin and urlsplit(origin).hostname!=urlsplit(api_url).hostname:
            raise ValueError('Сервер origin ETL не совпадает с GITLAB_API_URL; проверьте настройки проекта и сервера')
        project=_parse_gitlab_project(origin)
    project=project or _parse_gitlab_project(fallback_project)
    return dict(project=project,token=os.getenv('OBJECT_GRANTS_ETL_TOKEN','').strip() or token,
                api_url=api_url,ssl_verify=ssl_verify,target_branch=os.getenv('OBJECT_GRANTS_ETL_BRANCH','').strip() or 'main')


def load_etl_yaml(repo, path, *, read_file=None, request=None):
    read_file=read_file or file_content
    request=request or _gitlab_json_request
    options={key:repo[key] for key in ('project','token','api_url','ssl_verify')}
    target=repo['target_branch']
    content=read_file(file_path=path,ref=target,**options)
    if content is not None:return content
    context=f"GitLab: {urlsplit(repo['api_url']).hostname}; проект: {repo['project']}; ветка: {target}"
    try:
        request(path='',method='GET',**options)
    except ValueError as error:
        if 'GitLab вернул 404' not in str(error):raise
        raise ValueError('GitLab не подтвердил доступ к ETL-проекту. '+context+
                         '. Проверьте выбранный проект и доступ токена; путь YAML ещё не проверен.') from None
    try:
        request(path='repository/branches/'+quote(target,safe=''),method='GET',**options)
    except ValueError as error:
        if 'GitLab вернул 404' not in str(error):raise
        raise ValueError('Ветка '+target+' ETL-проекта не найдена или недоступна. '+context) from None
    raise ValueError('ETL-проект и ветка '+target+' доступны, но GitLab не вернул YAML: '+path+'. '+context+
                     '. Проверьте наличие файла именно в этой ветке и регистр пути.')
