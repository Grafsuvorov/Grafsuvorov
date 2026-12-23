import copy
import json
import os
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.services.object_grants_delivery import GrantsDelivery
from api.services import object_grants_delivery as module
from api.routers.object_grants import build_grants_router
import test_object_grants as fixtures


class ProductionAirflowSettingsTests(unittest.TestCase):
    def test_prod_connection_used_without_development_fallback(self):
        with patch.dict(os.environ,dict(AIRFLOW_PROD_BASE_URL='https://airflow-prod',AIRFLOW_PROD_USERNAME='prod-user',
            AIRFLOW_PROD_PASSWORD='prod-password',AIRFLOW_DEV_BASE_URL='https://airflow-dev',
            AIRFLOW_DEV_USERNAME='dev-user',AIRFLOW_DEV_PASSWORD='dev-password'),clear=True):
            delivery=module.delivery_settings({},airflow_url='https://airflow-prod',username='prod-user',password='prod-password')
        self.assertEqual((delivery.airflow_url,delivery.username,delivery.password),
            ('https://airflow-prod','prod-user','prod-password'))
    def test_missing_production_settings_never_uses_dev(self):
        with patch.dict(os.environ,dict(AIRFLOW_DEV_BASE_URL='https://airflow-dev',
            AIRFLOW_DEV_USERNAME='dev-user',AIRFLOW_DEV_PASSWORD='dev-password'),clear=True):
            delivery=module.delivery_settings({},airflow_url='',username='',password='')
        self.assertEqual((delivery.airflow_url,delivery.username,delivery.password),('','',''))
    def test_grants_specific_connection_override_preserved(self):
        with patch.dict(os.environ,dict(AIRFLOW_PROD_BASE_URL='https://airflow-prod',AIRFLOW_PROD_USERNAME='prod-user',
            AIRFLOW_PROD_PASSWORD='prod-password',OBJECT_GRANTS_AIRFLOW_URL='https://grants-prod',
            OBJECT_GRANTS_AIRFLOW_USERNAME='grants-user',OBJECT_GRANTS_AIRFLOW_PASSWORD='grants-password'),clear=True):
            delivery=module.delivery_settings({},airflow_url='https://airflow-prod',username='prod-user',password='prod-password')
        self.assertEqual((delivery.airflow_url,delivery.username,delivery.password),
            ('https://grants-prod','grants-user','grants-password'))


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.repos={key:dict(project=key,api_url='https://git/api/v4',token='SECRET',ssl_verify=True,target_branch='main') for key in ('etl','dbt')}
        self.plan=dict(repositories={key:{k:v for k,v in value.items() if k!='token'} for key,value in self.repos.items()},
            files=[dict(repository=key,path='meta.yml') for key in self.repos])
        self.result=dict(operation_id='uuid',merge_requests=[dict(project=key,mr_url='https://git/'+key+'/merge_requests/1',mr_iid=1,sha=key+'source',branch='grante/dwh-1',target_branch='main') for key in ('etl','dbt')])
        self.mrs={key:dict(iid=1,sha=key+'source',source_branch='grante/dwh-1',target_branch='main',state='opened',detailed_merge_status='mergeable') for key in ('etl','dbt')}
        self.pipeline=dict(id=10,sha='etlmerge',ref='main',status='manual',web_url='https://git/etl/pipelines/10')
        self.jobs=[dict(id=20,name='deploy',status='manual')]
        self.run=None;self.events=[]
        self.delivery=GrantsDelivery(self.repos,airflow_url='https://airflow',username='user',password='PASSWORD')
        self.git_patch=patch.object(module,'_gitlab_json_request',side_effect=self.git);self.git_patch.start();self.addCleanup(self.git_patch.stop)
        self.air_patch=patch.object(module,'_airflow_json_request',side_effect=self.airflow);self.air_patch.start();self.addCleanup(self.air_patch.stop)
    def git(self,**kw):
        key,path,method=kw['project'],kw['path'],kw.get('method','GET')
        self.events.append((key,method,path))
        if path=='merge_requests/1':return copy.deepcopy(self.mrs[key])
        if path=='merge_requests/1/changes':return dict(changes=[dict(old_path='meta.yml',new_path='meta.yml')])
        if path=='merge_requests/1/merge':
            self.assertEqual(kw['payload']['sha'],key+'source')
            self.mrs[key].update(state='merged',merge_commit_sha=key+'merge');return self.mrs[key]
        if key!='etl':raise AssertionError('Only ETL may deploy')
        if path=='repository/branches/main':return dict(commit={'id':'etlmerge'})
        if path=='pipelines':return [copy.deepcopy(self.pipeline)]
        if path=='pipelines/10':return copy.deepcopy(self.pipeline)
        if path=='pipelines/10/jobs':return copy.deepcopy(self.jobs)
        if path=='jobs/20/play':self.jobs[0]['status']='running';self.pipeline['status']='running';return self.jobs[0]
        raise AssertionError((key,path))
    def airflow(self,**kw):
        path=kw['url'].split('/api/v1/')[1];method=kw.get('method','GET')
        self.events.append(('airflow',method,path))
        if path=='dags/release_to_grants_on_tables':return dict(is_paused=False)
        if method=='POST':
            self.assertEqual(kw['payload'],dict(dag_run_id='grants__uuid',conf={}))
            if self.run:raise AssertionError('Duplicate DAG run')
            self.run=dict(state='running');return self.run
        if not self.run:raise ValueError('Airflow вернул 404: not found')
        return copy.deepcopy(self.run)
    def step(self):self.delivery(self.plan,self.result)
    def merged(self):
        self.mrs['etl'].update(state='merged',merge_commit_sha='etlmerge')
    def deployed(self):
        self.merged();self.step();self.pipeline['status']='success';self.jobs[0]['status']='success'
    def test_only_etl_mr_merges_then_deploy_then_dag(self):
        self.step();self.assertEqual(self.mrs['etl']['state'],'merged')
        self.step();self.step();self.step()
        self.assertEqual(sum(e[2]=='jobs/20/play' for e in self.events),1)
        self.assertFalse(any(e[0]=='airflow' for e in self.events))
        self.step();self.assertFalse(any(e[0]=='airflow' for e in self.events))
        self.pipeline['status']='success';self.jobs[0]['status']='success';self.step()
        self.assertEqual(self.result['delivery']['stage'],'dag')
        self.step();self.assertEqual(sum(e[0]=='airflow' and e[1]=='POST' for e in self.events),1)
        self.run['state']='success';self.step();self.assertEqual(self.result['delivery']['stage'],'done')
        self.assertEqual(sum(e[1]=='PUT' for e in self.events),1)
        self.assertEqual(self.mrs['dbt']['state'],'opened')
        self.assertFalse(any(e[0]=='dbt' for e in self.events))
        self.assertIn('MR dbt оставлен',self.result['delivery']['message'])
    def test_failed_dbt_checks_do_not_block_etl_or_resume(self):
        self.mrs['dbt'].update(head_pipeline={'status':'failed'},has_conflicts=True)
        self.result['delivery']=dict(stage='failed',message='Проверки MR не прошли: dbt')
        for _ in range(3):self.step()
        self.assertEqual(self.mrs['etl']['state'],'merged')
        self.assertEqual(sum(e[2]=='jobs/20/play' for e in self.events),1)
        self.assertFalse(any(e[0]=='dbt' for e in self.events))
    def test_dbt_settings_changes_do_not_block_etl_delivery(self):
        self.delivery.repositories={**self.repos,'dbt':{**self.repos['dbt'],'project':'another-dbt'}}
        self.deployed();self.step()
        self.assertEqual(self.result['delivery']['stage'],'dag')
        self.assertFalse(any(e[0]=='dbt' for e in self.events))
    def test_changed_etl_project_still_blocks_delivery(self):
        self.delivery.repositories={**self.repos,'etl':{**self.repos['etl'],'project':'another-etl'}}
        with self.assertRaisesRegex(ValueError,'Настройки проекта изменились'):self.step()
        self.assertEqual(self.events,[])
    def test_pipeline_success_without_deploy_success_never_runs_dag(self):
        self.merged();self.step();self.pipeline['status']='success';self.jobs[0]['status']='running';self.step()
        self.assertFalse(any(e[0]=='airflow' for e in self.events))
    def test_wrong_pipeline_commit_never_deploys_or_runs_dag(self):
        self.merged();self.step();self.result['delivery']['pipeline_id']=10;self.pipeline['sha']='unrelated'
        with self.assertRaisesRegex(ValueError,'не соответствует'):self.step()
        self.assertFalse(any(e[1]=='POST' for e in self.events))
    def test_conflicts_and_changed_source_sha_stop_merge(self):
        for update in (dict(has_conflicts=True),dict(sha='different')):
            with self.subTest(update=update):
                saved=copy.deepcopy(self.mrs['etl']);self.mrs['etl'].update(update)
                with self.assertRaises(ValueError):self.step()
                self.assertFalse(any(e[1]=='PUT' for e in self.events));self.mrs['etl']=saved
    def test_missing_config_prevents_any_merge(self):
        self.delivery.airflow_url=''
        with self.assertRaisesRegex(ValueError,'Настройте'):self.step()
        self.assertEqual(self.events,[])
    def test_waits_for_gitlab_mergeability(self):
        self.mrs['etl']['detailed_merge_status']='checking';self.step()
        self.assertEqual(self.result['delivery']['stage'],'merge');self.assertFalse(any(e[1]=='PUT' for e in self.events))
    def test_unreviewed_extra_file_prevents_merge(self):
        original=self.git
        def extra(**kw):
            if kw['path'].endswith('/changes'):return dict(changes=[dict(old_path='arbitrary.sql',new_path='arbitrary.sql')])
            return original(**kw)
        with patch.object(module,'_gitlab_json_request',side_effect=extra):
            with self.assertRaisesRegex(ValueError,'Состав файлов'):self.step()
        self.assertFalse(any(e[1]=='PUT' for e in self.events))
    def test_failed_deploy_and_missing_job_block_dag(self):
        for status in ('failed','canceled','skipped','absent'):
            with self.subTest(status=status):
                self.merged();self.result.pop('delivery',None);self.step()
                self.jobs=[] if status=='absent' else [dict(id=20,name='deploy',status=status)]
                with self.assertRaises(ValueError):self.step()
        self.assertFalse(any(e[0]=='airflow' for e in self.events))
    def test_deploy_stage_resolves_actual_airflow_sync_job(self):
        name='AIRFLOW_HOME sync with main branch on rgm-s-khair02n{1,2,3}.hq.root.ad'
        self.jobs=[dict(id=20,name=name,stage='deploy',status='manual')]
        self.merged();self.step();self.step()
        self.assertIn(('etl','POST','jobs/20/play'),self.events)
        self.assertEqual(self.result['delivery']['deploy_job_names'],[name])
        self.assertFalse(any(e[0]=='airflow' for e in self.events))
        self.pipeline['status']='success';self.jobs[0]['status']='success';self.step()
        self.assertEqual(self.result['delivery']['stage'],'dag')
    def test_ambiguous_deploy_stage_requires_exact_job_name(self):
        self.jobs=[dict(id=20,name='sync airflow',stage='deploy',status='manual'),
            dict(id=21,name='deploy another service',stage='deploy',status='manual')]
        self.merged();self.step()
        with self.assertRaisesRegex(ValueError,'несколько заданий'):self.step()
        self.assertFalse(any(e[1]=='POST' for e in self.events))
        self.delivery.deploy_job='sync airflow';self.step()
        self.assertIn(('etl','POST','jobs/20/play'),self.events)
        self.assertNotIn(('etl','POST','jobs/21/play'),self.events)
    def test_wrong_explicit_job_does_not_select_unrelated_deploy_stage(self):
        self.jobs=[dict(id=20,name='sync airflow',stage='deploy',status='manual')]
        self.delivery.deploy_job='misspelled sync'
        self.merged();self.step()
        with self.assertRaisesRegex(ValueError,'Доступные задания: sync airflow'):self.step()
        self.assertFalse(any(e[1]=='POST' for e in self.events))
    def test_graphql_fallback_for_proxy(self):
        original=self.git
        def blocked(**kw):
            if kw['path'].endswith('/merge'):raise ValueError('GitLab вернул 405: proxy')
            return original(**kw)
        with patch.object(module,'_gitlab_json_request',side_effect=blocked),patch.object(module,'_gitlab_graphql_request',return_value={'mergeRequestAccept':{'errors':[]}}) as graphql:
            self.step()
        self.assertEqual(graphql.call_args.kwargs['variables']['input']['sha'],'etlsource')
    def test_resume_after_dag_post_timeout_reuses_stable_run_id(self):
        self.deployed();original=self.airflow
        def timeout(**kw):
            result=original(**kw)
            if kw.get('method')=='POST':raise TimeoutError('Lost response')
            return result
        with patch.object(module,'_airflow_json_request',side_effect=timeout):
            with self.assertRaises(TimeoutError):self.step()
        self.step();self.assertEqual(sum(e[0]=='airflow' and e[1]=='POST' for e in self.events),1)
    def test_task_progress_only_after_dag_is_running_or_successful(self):
        progress=Mock();self.delivery.issue_progress=progress
        self.deployed();self.run={'state':'queued'};self.step();progress.assert_not_called()
        self.run['state']='running';self.step();progress.assert_called_once()
        self.run['state']='success';self.step();self.assertEqual(progress.call_count,2)
    def test_youtrack_failure_does_not_restart_dag_and_can_resume(self):
        progress=Mock(side_effect=ValueError('YouTrack unavailable'));self.delivery.issue_progress=progress
        self.deployed();self.step()
        self.assertEqual(self.result['delivery']['stage'],'dag');self.assertIn('issue_sync_error',self.result['delivery'])
        self.run['state']='success'
        with self.assertRaisesRegex(ValueError,'DAG выполнен успешно'):self.step()
        progress.side_effect=None;self.step()
        self.assertEqual(self.result['delivery']['stage'],'done');self.assertNotIn('issue_sync_error',self.result['delivery'])
        self.assertEqual(sum(e[0]=='airflow' and e[1]=='POST' for e in self.events),1)
    def test_dbt_only_change_keeps_mr_without_deploy_or_dag(self):
        self.result['merge_requests']=self.result['merge_requests'][1:]
        self.delivery.airflow_url=''
        self.step()
        self.assertEqual(self.result['delivery']['stage'],'done')
        self.assertFalse(self.result['merge_requests'][0]['auto_merge'])
        self.assertEqual(self.events,[])
        self.assertEqual(self.mrs['dbt']['state'],'opened')


class CurrentAndJournalTests(unittest.TestCase):
    def setUp(self):
        self.fixture=fixtures.GrantsTests();self.fixture.setUp();self.addCleanup(self.fixture.tearDown)
        self.service=self.fixture.service
    def test_current_permissions_union_and_authenticated_endpoint(self):
        self.fixture.context.return_value['files'].append(dict(repository='dbt',kind='dbt',path='dbt.yml',before=fixtures.DBT))
        data=self.service.current_grants('dm','orders');self.assertEqual(data['source'],'yaml')
        self.assertEqual(data['items'][0],dict(grantee='bi',privileges=['INSERT','SELECT'],repositories=['dbt','etl']))
        app=FastAPI();app.include_router(build_grants_router(fixtures.fixtures.user,lambda:self.service))
        with TestClient(app) as client:
            self.assertEqual(client.get('/api/object-grants/current',params={'schema_name':'dm','table_name':'orders'}).status_code,401)
            self.assertEqual(client.get('/api/object-grants/current',params={'schema_name':'dm','table_name':'orders'},headers={'x-test-role':'support'}).json()['items'],data['items'])
    def test_delivery_checkpoint_resume_owner_and_done_idempotency(self):
        user=self.fixture.user;operation=self.fixture.preview()['operation_id']
        self.service.delivery=Mock(side_effect=lambda plan,result:result['delivery'].update(stage='done',message='Права применены'))
        with patch('api.services.object_grants.publish',return_value=dict(project='etl',mr_url='https://git/mr/1')):
            result=self.service.apply(user,operation)
        self.assertEqual(result['delivery']['stage'],'queued')
        with self.assertRaises(ValueError):self.service.deliver_step(SimpleNamespace(email='other'),operation)
        self.service.deliver_step(user,operation);self.service.deliver_step(user,operation)
        self.service.delivery.assert_called_once()
        self.assertEqual(self.service.status(user,operation)['result']['delivery']['stage'],'done')
    def test_delivery_failure_keeps_task_and_mrs_for_resume(self):
        user=self.fixture.user;operation=self.fixture.preview()['operation_id'];self.service.delivery=Mock(side_effect=RuntimeError('Deploy failed'))
        with patch('api.services.object_grants.publish',return_value=dict(project='etl',mr_url='https://git/mr/1')):
            self.service.apply(user,operation)
        result=self.service.deliver_step(user,operation)
        self.assertEqual(result['delivery']['stage'],'failed');self.assertEqual(len(result['merge_requests']),1)
        self.service.delivery.side_effect=lambda plan,result:result['delivery'].update(stage='done')
        self.assertEqual(self.service.deliver_step(user,operation)['delivery']['stage'],'done')
    def test_api_starts_background_delivery_without_waiting_for_pipeline(self):
        self.service.delivery=Mock();self.service.deliver=Mock()
        app=FastAPI();app.include_router(build_grants_router(fixtures.fixtures.user,lambda:self.service))
        with TestClient(app) as client,patch('api.services.object_grants.publish',return_value=dict(project='etl',mr_url='https://git/mr/1')):
            preview=client.post('/api/object-grants/preview',headers={'x-test-role':'support'},json=dict(
                changes=[dict(schema_name='dm',table_name='orders',grantee='person',action='grant')],reason='Заявка на доступ',direction='Финансы')).json()
            response=client.post('/api/object-grants/apply',headers={'x-test-role':'support'},json={'operation_id':preview['operation_id']})
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(response.json()['delivery']['stage'],'queued');self.service.deliver.assert_called_once()
            response=client.post('/api/object-grants/deliver',headers={'x-test-role':'support'},json={'operation_id':preview['operation_id']})
            self.assertEqual(response.status_code,200);self.assertEqual(self.service.deliver.call_count,2)
    def test_delivery_cannot_start_before_all_mrs_exist(self):
        operation=self.fixture.preview()['operation_id'];self.service.delivery=Mock()
        with self.assertRaisesRegex(ValueError,'Сначала завершите'):self.service.deliver_step(self.fixture.user,operation)
        self.service.delivery.assert_not_called()
