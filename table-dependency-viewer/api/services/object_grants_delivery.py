"""Resumable access delivery: keep dbt MRs open, merge/deploy ETL, then run grants DAG."""
import os
from urllib.parse import quote

from .entity_dev_meta import _gitlab_json_request, _gitlab_graphql_request
from .dev_meta import _airflow_json_request


def select_deploy_jobs(jobs, selector):
    """Prefer an exact job name; a stage is usable only when it has one job."""
    exact=[job for job in jobs if job.get('name')==selector]
    if exact:return exact
    stage=[job for job in jobs if job.get('stage')==selector]
    if len(stage)==1:return stage
    names=', '.join(str(job.get('name')) for job in (stage or jobs)[:10]) or 'нет заданий'
    if stage:
        raise ValueError('В этапе '+selector+' несколько заданий: '+names+'. Укажите точное имя в OBJECT_GRANTS_ETL_DEPLOY_JOB')
    raise ValueError('В pipeline ETL не найдено deploy-задание или этап '+selector+
        '. Доступные задания: '+names+'. Укажите OBJECT_GRANTS_ETL_DEPLOY_JOB')


class GrantsDelivery:
    def __init__(self, repositories, *, airflow_url, username, password, deploy_job='deploy', issue_progress=None):
        self.repositories=repositories
        self.airflow_url=airflow_url.rstrip('/')
        self.username,self.password=username,password
        self.deploy_job=deploy_job.strip()
        self.issue_progress=issue_progress

    def git(self, repo, path, **kwargs):
        return _gitlab_json_request(**{key:repo[key] for key in ('api_url','project','token','ssl_verify')},path=path,**kwargs)

    def airflow(self, path, **kwargs):
        return _airflow_json_request(url=self.airflow_url+'/api/v1/'+path,
            username=self.username,password=self.password,timeout=20,**kwargs)

    def merge(self, repo, mr):
        payload=dict(sha=mr['sha'],should_remove_source_branch=True,merge_when_pipeline_succeeds=False)
        try:
            return self.git(repo,f"merge_requests/{mr['iid']}/merge",method='PUT',payload=payload)
        except ValueError as exc:
            if 'GitLab вернул 405' not in str(exc):raise
        response=_gitlab_graphql_request(api_url=repo['api_url'],token=repo['token'],ssl_verify=repo['ssl_verify'],
            query='''mutation Accept($input: MergeRequestAcceptInput!) {
              mergeRequestAccept(input: $input) { errors mergeRequest { iid state mergeCommitSha } }
            }''',variables={'input':dict(projectPath=repo['project'],iid=str(mr['iid']),sha=mr['sha'],shouldRemoveSourceBranch=True)})
        errors=(response.get('mergeRequestAccept') or {}).get('errors')
        if errors:raise ValueError('GitLab не принял MR: '+', '.join(map(str,errors)))

    def __call__(self, plan, result):
        delivery=result.setdefault('delivery',{})
        etl=self.repositories.get('etl')
        etl_project=(plan['repositories'].get('etl') or etl or {}).get('project')
        for item in result['merge_requests']:
            if item['project']!=etl_project:item['auto_merge']=False
        if not any(item['project']==etl_project and item.get('mr_url') for item in result['merge_requests']):
            delivery.update(stage='done',message='MR dbt оставлен для ручного мерджа. Изменений для deploy ETL нет')
            return
        # Validate deployment configuration before accepting any MR.
        if not self.airflow_url:
            raise ValueError('Настройте Airflow PROD: укажите AIRFLOW_PROD_BASE_URL или OBJECT_GRANTS_AIRFLOW_URL перед применением прав')
        if not self.deploy_job:
            raise ValueError('Укажите OBJECT_GRANTS_ETL_DEPLOY_JOB перед применением прав')
        if not etl or not etl.get('token'):raise ValueError('Не настроен проект ETL для deploy')
        for key,saved in plan['repositories'].items():
            if key!='etl':continue
            current=self.repositories.get(key)
            if not current or any(current.get(field)!=saved.get(field) for field in ('project','api_url','target_branch')):
                raise ValueError('Настройки проекта изменились после создания MR: '+key)
        # dbt is publication-only: neither its checks nor its state block ETL.
        for item in result['merge_requests']:
            if item['project']!=etl['project']:continue
            if not item.get('mr_url'):continue
            repo=etl
            iid=item.get('mr_iid') or item['mr_url'].rstrip('/').rsplit('/',1)[-1]
            mr=self.git(repo,'merge_requests/'+str(iid))
            if mr.get('target_branch')!=repo['target_branch'] or mr.get('source_branch')!=item['branch']:
                raise ValueError('Ветки MR изменились: '+item['mr_url'])
            if not item.get('sha'):raise ValueError('Не сохранён SHA опубликованного MR; проверьте его вручную: '+item['mr_url'])
            if mr.get('sha')!=item['sha']:
                raise ValueError('В MR появились новые коммиты; автоматический мердж остановлен')
            if mr.get('state')=='merged':
                sha=mr.get('merge_commit_sha') or mr.get('squash_commit_sha')
                if not sha:raise ValueError('GitLab не вернул коммит мерджа '+item['mr_url'])
                item.update(merged=True,merge_sha=sha)
                continue
            if mr.get('state')!='opened':raise ValueError('MR закрыт без мерджа: '+item['mr_url'])
            head=mr.get('head_pipeline') or {}
            if head.get('status') in {'failed','canceled'}:raise ValueError('Проверки MR не прошли: '+item['mr_url'])
            if head.get('status') in {'created','pending','running','preparing','waiting_for_resource','manual'}:
                delivery.update(stage='merge',message='Ожидаем проверки MR: '+item['project']);return
            status=mr.get('detailed_merge_status') or mr.get('merge_status')
            if status in {'checking','unchecked','preparing','approvals_syncing','ci_still_running'}:
                delivery.update(stage='merge',message='GitLab проверяет возможность мерджа: '+item['project']);return
            if mr.get('has_conflicts') or status in {'conflict','cannot_be_merged','not_approved','discussions_not_resolved','ci_must_pass'}:
                raise ValueError('GitLab блокирует мердж: '+item['mr_url']+' ('+str(status)+')')
            if not mr.get('sha'):raise ValueError('GitLab не вернул SHA MR')
            changes=self.git(repo,f'merge_requests/{iid}/changes')
            allowed={file['path'] for file in plan['files'] if self.repositories[file['repository']]['project']==item['project']}
            if changes.get('overflow') or not changes.get('changes') or any(
                change.get('new_path') not in allowed or change.get('old_path')!=change.get('new_path')
                or change.get('deleted_file') or change.get('new_file') for change in changes['changes']):
                raise ValueError('Состав файлов MR отличается от проверенного diff; автоматический мердж остановлен')
            self.merge(repo,mr)
            delivery.update(stage='merge',message='Принимаем MR в '+repo['target_branch']+': '+item['project']);return

        # Only ETL is merged and deployed; dbt MRs remain available for manual review.
        if not delivery.get('etl_sha'):
            etl_mr=next((item for item in result['merge_requests'] if item['project']==etl['project'] and item.get('merged')),None)
            delivery['etl_sha']=(etl_mr or {}).get('merge_sha')
            if not delivery.get('etl_sha'):raise ValueError('Не найден коммит основной ветки ETL для deploy')
            delivery.update(stage='deploy',message='Ищем pipeline ETL для deploy');return
        if not delivery.get('pipeline_id'):
            pipelines=self.git(etl,'pipelines',query={'ref':etl['target_branch'],'sha':delivery['etl_sha'],'per_page':100})
            candidates=[p for p in pipelines if p.get('sha')==delivery['etl_sha'] and p.get('ref')==etl['target_branch']]
            if not candidates:
                delivery.update(stage='deploy',message='Ожидаем pipeline основной ветки ETL');return
            pipeline=max(candidates,key=lambda p:int(p['id']))
            delivery.update(pipeline_id=pipeline['id'],pipeline_url=pipeline.get('web_url'))
        pipeline=self.git(etl,f"pipelines/{delivery['pipeline_id']}")
        if pipeline.get('sha')!=delivery['etl_sha'] or pipeline.get('ref')!=etl['target_branch']:
            raise ValueError('Pipeline не соответствует коммиту ETL')
        jobs=[];page=1
        while True:
            batch=self.git(etl,f"pipelines/{delivery['pipeline_id']}/jobs",query={'include_retried':'false','per_page':100,'page':page})
            jobs.extend(batch)
            if len(batch)<100:break
            page+=1
        deploys=select_deploy_jobs(jobs,self.deploy_job)
        delivery['deploy_job_names']=[job['name'] for job in deploys]
        if pipeline.get('status') in {'failed','canceled','skipped'}:raise ValueError('Pipeline ETL завершился без успеха: '+str(pipeline.get('status')))
        for job in deploys:
            status=job.get('status')
            if status in {'failed','canceled','skipped'}:raise ValueError('Deploy ETL не выполнен: '+str(status))
            if status=='manual':
                self.git(etl,f"jobs/{job['id']}/play",method='POST')
                delivery.update(stage='deploy',message='Запускаем deploy ETL: '+job['name']);return
        if pipeline.get('status')!='success' or any(job.get('status')!='success' for job in deploys):
            delivery.update(stage='deploy',message='Ожидаем успешное завершение deploy ETL');return
        delivery['deploy_success']=True

        dag='release_to_grants_on_tables'
        run_id='grants__'+result['operation_id']
        endpoint='dags/'+dag+'/dagRuns'
        try:run=self.airflow(endpoint+'/'+quote(run_id,safe=''))
        except ValueError as exc:
            if not str(exc).startswith('Airflow вернул 404:'):raise
            info=self.airflow('dags/'+dag)
            if info.get('is_paused'):self.airflow('dags/'+dag,method='PATCH',payload={'is_paused':False})
            # A stable run ID prevents duplicate execution after a timeout/retry.
            run=self.airflow(endpoint,method='POST',payload={'dag_run_id':run_id,'conf':{}})
        delivery.update(dag_id=dag,dag_run_id=run_id,dag_state=run.get('state'),
            dag_url=self.airflow_url+'/dags/'+dag+'/grid?dag_run_id='+quote(run_id,safe=''))
        if run.get('state')=='failed':raise ValueError('DAG применения прав завершился с ошибкой. Проверьте запуск '+run_id+' в Airflow')
        pending_dbt=any(item.get('auto_merge') is False for item in result['merge_requests'])
        completed='Deploy ETL и DAG завершены. MR dbt оставлен для ручного мерджа' if pending_dbt else 'Права применены'
        delivery.update(stage='done' if run.get('state')=='success' else 'dag',
            message=completed if run.get('state')=='success' else 'DAG применения прав запущен; ожидаем завершение')
        if self.issue_progress and run.get('state') in {'running','success'}:
            try:
                self.issue_progress(plan,result)
                delivery.pop('issue_sync_error',None)
            except Exception as exc:
                delivery['issue_sync_error']=str(exc)
                if run.get('state')=='success':
                    raise ValueError('DAG выполнен успешно, но задача YouTrack не обновлена: '+str(exc)) from None
                delivery['message']='DAG выполняется; не удалось обновить статус задачи YouTrack: '+str(exc)


def delivery_settings(repositories, *, airflow_url, username, password, issue_progress=None):
    return GrantsDelivery(repositories,
        airflow_url=os.getenv('OBJECT_GRANTS_AIRFLOW_URL','').strip() or airflow_url.strip(),
        username=os.getenv('OBJECT_GRANTS_AIRFLOW_USERNAME','').strip() or username.strip(),
        password=os.getenv('OBJECT_GRANTS_AIRFLOW_PASSWORD','') or password,
        deploy_job=os.getenv('OBJECT_GRANTS_ETL_DEPLOY_JOB','deploy'),issue_progress=issue_progress)
