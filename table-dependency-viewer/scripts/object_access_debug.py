#!/usr/bin/env python3
"""Read-only diagnosis inside API container; never prints credentials or YAML body."""
import argparse
import sys
from api import config
from api.services.object_grants_repository import etl_repository,load_etl_yaml
from api.services.prototype_review_dbt import yaml_repo_path
from api.services.prototype_review import _normalize_bool
import yaml


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--entity',default='BI_SB_WUC')
    parser.add_argument('--schema',default='dm')
    parser.add_argument('--table',default='sb_wuc')
    parser.add_argument('--path',default='')
    args=parser.parse_args()
    try:
        repo=etl_repository(fallback_project=config.GITLAB_PROJECT,token=config.GITLAB_TOKEN,
            api_url=config.GITLAB_API_URL,ssl_verify=_normalize_bool(config.GITLAB_SSL_VERIFY))
        path=args.path or yaml_repo_path(args.entity,args.schema,args.table)
        print('GitLab API:',repo['api_url'])
        print('ETL-проект:',repo['project'])
        print('Ветка:',repo['target_branch'])
        print('Путь:',path)
        print('Токен:', 'задан' if repo['token'] else 'не задан')
        if not repo['project'] or not repo['token']:
            print('Настройте ETL-проект и токен.');return 1
        content=load_etl_yaml(repo,path)
        data=yaml.safe_load(content) or {}
        print('YAML доступен. Объект:',str(data.get('table_schema'))+'.'+str(data.get('table_name')))
        return 0
    except ValueError as error:
        message=str(error)
        for secret in (getattr(config,'GITLAB_TOKEN',''),locals().get('repo',{}).get('token','')):
            if secret:message=message.replace(secret,'***')
        print(message)
        return 1

if __name__=='__main__':sys.exit(main())
