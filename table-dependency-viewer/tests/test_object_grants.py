import ast
import base64
import copy
import json
import io
import os
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
import yaml
from api.services import object_grants as grants
from api.routers.object_grants import build_grants_router
import test_maintenance_features as fixtures

ETL="""# keep header
table_schema: dm
table_name: orders
key_attributes: [ID]
grants:
- grantee: bi
  privileges: [SELECT, INSERT]
- grantee: other
  privileges: [UPDATE]
start_date: '2024-12-22 00:30:00'
"""
DBT="""relation:
  schema_name: dm
  table_name: orders
  tags: ['dm', 'DAILY']
  grants:
    - grantee: bi
      privs: 'select'
  source:
    source_filter: |-
      \"MANDT\" = '700'
dq: []
"""

class GrantsTests(unittest.TestCase):
    def setUp(self):
        self.db=fixtures.DB()
        with self.db.engine.begin() as conn:
            conn.exec_driver_sql('CREATE TABLE pg_catalog.pg_roles(rolname TEXT)')
            conn.exec_driver_sql("INSERT INTO pg_catalog.pg_roles VALUES('bi'),('person')")
        self.repo=dict(project='etl',token='SECRET',api_url='https://git/api/v4',ssl_verify=True,target_branch='master')
        self.context=Mock(return_value=dict(repositories={'etl':self.repo},files=[dict(repository='etl',kind='etl',path='meta.yml',before=ETL)]))
        self.service=grants.GrantChanges(self.db,self.context)
        self.user=SimpleNamespace(email='author@example.com')
        self.objects=[dict(schema_name='dm',table_name='orders')]
    def tearDown(self):self.db.close()
    def preview(self):return self.service.preview(self.user,self.objects,'person','grant','Заявка на SELECT')

    def test_exact_etl_and_dbt_formats_preserve_unrelated_fields_and_privileges(self):
        for kind,source in [('etl',ETL),('dbt',DBT)]:
            with self.subTest(kind=kind):
                result=grants.change_grants(source,kind,'person','grant')
                parsed=yaml.safe_load(result);target=parsed['relation'] if kind=='dbt' else parsed
                entry=next(e for e in target['grants'] if e['grantee']=='person')
                self.assertEqual(entry,{'grantee':'person',**({'privs':'select'} if kind=='dbt' else {'privileges':['SELECT']})})
                revoked=grants.change_grants(source,kind,'bi','revoke')
                parsed=yaml.safe_load(revoked);target=parsed['relation'] if kind=='dbt' else parsed
                if kind=='etl':self.assertEqual(target['grants'][0]['privileges'],['INSERT'])
                else:self.assertEqual(target['grants'],[])
                self.assertIn("source_filter: |-",result) if kind=='dbt' else self.assertIn("start_date: '2024-12-22 00:30:00'",result)
                self.assertEqual(grants.change_grants(source,kind,'bi','grant'),source)
                self.assertEqual(grants.change_grants(source,kind,'absent','revoke'),source)
    def test_missing_grants_and_inline_list_are_valid_without_touching_source(self):
        for source in ('relation:\n  schema_name: dm\n  table_name: orders\ndq: []\n','relation:\n  schema_name: dm\n  grants: []\n  source: {source_type: jdbc}\ndq: []\n'):
            result=grants.change_grants(source,'dbt','person','grant')
            data=yaml.safe_load(result)
            self.assertEqual(data['relation']['grants'],[dict(grantee='person',privs='select')])
            self.assertEqual(data['dq'],[])
    def test_preview_has_no_tokens_and_apply_is_idempotent(self):
        preview=self.preview();self.assertIn('+',preview['files'][0]['diff'])
        with self.db.connect() as conn:plan=conn.execute('SELECT plan FROM tech_etl.app_grant_change_request').scalar()
        self.assertNotIn('SECRET',plan)
        with patch.object(grants,'publish',return_value=dict(project='etl',mr_url='https://git/mr/1')) as publish:
            result=self.service.apply(self.user,preview['operation_id'])
            self.assertEqual(result,self.service.apply(self.user,preview['operation_id']))
            publish.assert_called_once()
        self.assertFalse(any(q.startswith(('GRANT','REVOKE')) for q in self.db.sql))
    def test_mixed_projects_partial_retry_preserves_first_mr(self):
        context=self.context.return_value
        context['repositories']['dbt']={**self.repo,'project':'dbt'}
        context['files'].append(dict(repository='dbt',kind='dbt',path='registry.yml',before=DBT))
        operation=self.preview()['operation_id']
        def publish(repo,*args):
            if repo['project']=='etl':raise RuntimeError('network')
            return dict(project='dbt',mr_url='https://git/dbt/1')
        with patch.object(grants,'publish',side_effect=publish):
            first=self.service.apply(self.user,operation)
        self.assertEqual(len(first['merge_requests']),1)
        with patch.object(grants,'publish',return_value=dict(project='etl',mr_url='https://git/etl/1')) as publish:
            last=self.service.apply(self.user,operation)
        publish.assert_called_once();self.assertEqual(len(last['merge_requests']),2)
    def test_api_authentication_validation_and_owner_isolation(self):
        app=FastAPI();app.include_router(build_grants_router(fixtures.user,lambda:self.service))
        with TestClient(app) as client:
            self.assertEqual(client.get('/api/object-grants/roles').status_code,401)
            response=client.post('/api/object-grants/preview',headers={'x-test-role':'support'},json=dict(objects=self.objects,grantee='person',action='DELETE',reason='Request'))
            self.assertEqual(response.status_code,422)
        operation=self.preview()['operation_id']
        with self.assertRaises(ValueError):self.service.apply(SimpleNamespace(email='other'),operation)
        with self.assertRaises(ValueError):self.service.preview(self.user,self.objects,'missing','grant','Request')
    def test_stale_metadata_and_new_entity_paths_require_new_preview(self):
        for new_file in (False,True):
            operation=self.preview()['operation_id']
            old=copy.deepcopy(self.context.return_value)
            if new_file:self.context.return_value['files'].append(dict(repository='etl',kind='etl',path='second.yml',before=ETL))
            else:self.context.return_value['files'][0]['before']=ETL+'#changed'
            with patch.object(grants,'publish') as publish:
                result=self.service.apply(self.user,operation)
                self.assertEqual(result['state'],'invalid');publish.assert_not_called()
            self.context.return_value=old

    def test_one_task_contains_objects_select_recipient_and_all_mr_links(self):
        self.service.create_issue=Mock(return_value=dict(issue_id='DWH-100',link='https://yt/issue/DWH-100'))
        self.context.return_value['repositories']['dbt']={**self.repo,'project':'dbt'}
        self.context.return_value['files'].append(dict(repository='dbt',kind='dbt',path='registry.yml',before=DBT))
        operation=self.preview()['operation_id']
        self.service.update_issue=Mock()
        def publish(repo,*args,**kwargs):
            self.assertEqual(kwargs['issue']['issue_id'],'DWH-100')
            return dict(project=repo['project'],mr_url='https://git/'+repo['project']+'/1')
        with patch.object(grants,'publish',side_effect=publish) as publisher:
            result=self.service.apply(self.user,operation)
            self.assertEqual(self.service.apply(self.user,operation),result)
        self.service.create_issue.assert_called_once();self.assertEqual(publisher.call_count,2)
        user,plan,links=self.service.create_issue.call_args.args
        description=grants.issue_description(user,plan,links)
        for value in ('dm.orders','person','SELECT','https://git/dbt/1','https://git/etl/1','Заявка на SELECT'):
            self.assertIn(value,description)
        self.assertNotIn('релиз',description.lower())
        self.assertNotIn('**Операция:**',description)
        self.assertNotIn(operation,description)
        self.assertIn('предоставить доступ на чтение',description)
        self.assertEqual(result['issue']['issue_id'],'DWH-100')
        self.assertEqual(self.service.status(self.user,operation)['result']['issue']['issue_id'],'DWH-100')

    def test_task_is_created_before_mrs_and_partial_retry_reuses_it(self):
        self.service.create_issue=Mock(return_value=dict(issue_id='DWH-100'))
        self.context.return_value['repositories']['dbt']={**self.repo,'project':'dbt'}
        self.context.return_value['files'].append(dict(repository='dbt',kind='dbt',path='registry.yml',before=DBT))
        operation=self.preview()['operation_id']
        with patch.object(grants,'publish',side_effect=[dict(project='dbt',mr_url='dbt-mr'),RuntimeError('network')]):
            self.service.apply(self.user,operation)
        self.service.create_issue.assert_called_once()
        with patch.object(grants,'publish',return_value=dict(project='etl',mr_url='etl-mr')) as publisher:
            result=self.service.apply(self.user,operation)
        publisher.assert_called_once();self.service.create_issue.assert_called_once()
        self.assertEqual(len(result['merge_requests']),2)

    def test_uncertain_youtrack_response_never_reposts_or_starts_mrs(self):
        self.service.create_issue=Mock(side_effect=TimeoutError('response lost'))
        operation=self.preview()['operation_id']
        with patch.object(grants,'publish',return_value=dict(project='etl',mr_url='https://git/1')):
            result=self.service.apply(self.user,operation)
        self.assertEqual(result['state'],'uncertain')
        self.assertEqual(len(result['merge_requests']),0)
        with self.assertRaises(ValueError):self.service.apply(self.user,operation)
        self.service.create_issue.assert_called_once()

    def test_completed_mr_only_operation_can_receive_task_without_republishing(self):
        operation=self.preview()['operation_id']
        with patch.object(grants,'publish',return_value=dict(project='etl',mr_url='https://git/1')):
            self.service.apply(self.user,operation)
        self.service.create_issue=Mock(return_value=dict(issue_id='DWH-100'))
        self.assertTrue(self.service.status(self.user,operation)['task_pending'])
        self.context.side_effect=RuntimeError('Metadata changed after merge')
        with patch.object(grants,'publish') as publisher:
            result=self.service.apply(self.user,operation)
        publisher.assert_not_called();self.service.create_issue.assert_called_once()
        self.assertEqual(result['issue']['issue_id'],'DWH-100')

    def test_creation_order_and_link_retry_never_duplicate_issue_or_mrs(self):
        events=[]
        self.service.create_issue=Mock(side_effect=lambda *args:(events.append('issue') or dict(issue_id='DWH-11111',link='https://yt/issue/DWH-11111')))
        self.service.update_issue=Mock(side_effect=RuntimeError('YouTrack unavailable'))
        operation=self.preview()['operation_id']
        def publish(*args,**kwargs):
            events.append('mr');return dict(project='etl',mr_url='https://git/mr/1')
        with patch.object(grants,'publish',side_effect=publish) as publisher:
            first=self.service.apply(self.user,operation)
            self.assertEqual(events,['issue','mr'])
            self.assertEqual(first['state'],'links_pending')
            self.assertTrue(self.service.status(self.user,operation)['links_pending'])
            self.service.update_issue.side_effect=None
            self.context.side_effect=RuntimeError('metadata changed after MR')
            result=self.service.apply(self.user,operation)
        self.service.create_issue.assert_called_once();publisher.assert_called_once()
        self.assertNotIn('issue_update_error',result)

    def test_simple_preview_accepts_direction_and_creates_only_grants_diffs(self):
        app=FastAPI();app.include_router(build_grants_router(fixtures.user,lambda:self.service))
        with TestClient(app) as client:
            response=client.post('/api/object-grants/preview',headers={'x-test-role':'support'},json=dict(
                objects=self.objects,grantee='person',action='grant',reason='Заявка на доступ',direction='Финансы'))
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual([f['path'] for f in response.json()['files']],['meta.yml'])
            with self.db.connect() as conn:
                plan=json.loads(conn.execute('SELECT plan FROM tech_etl.app_grant_change_request').scalar())
            self.assertEqual(plan['direction'],'Финансы')
            self.assertEqual(yaml.safe_load(plan['files'][0]['after'])['key_attributes'],['ID'])
            self.assertNotIn('sql',plan['files'][0]['path'])
            self.assertEqual(client.post('/api/object-grants/reconcile',headers={'x-test-role':'support'},json={}).status_code,404)

    def test_publish_starts_and_targets_main_with_revision_guards(self):
        calls=[]
        def request(**kw):
            calls.append(kw)
            if kw['path'].startswith('repository/files/'):
                return dict(last_commit_id='c1',content=base64.b64encode(ETL.encode()).decode())
            if kw['path']=='merge_requests' and kw.get('method')!='POST':return []
            if kw['path']=='merge_requests':return dict(web_url='https://git/mr/1')
            return {}
        with patch.object(grants,'resource_exists',return_value=False),patch.object(grants,'file_content',return_value=ETL),patch.object(grants,'_gitlab_json_request',side_effect=request):
            grants.publish({**self.repo,'target_branch':'main'},'uuid',[dict(path='meta.yml',before=ETL,after=ETL+'#changed',target='dm.orders',action='grant',grantee='person')],'author','Request',issue=dict(issue_id='DWH-11111',link='https://yt/issue/DWH-11111'))
        commit=next(c for c in calls if c['path']=='repository/commits')
        self.assertEqual(commit['payload']['start_branch'],'main')
        self.assertEqual(commit['payload']['actions'][0]['last_commit_id'],'c1')
        mr=next(c for c in calls if c['path']=='merge_requests' and c.get('method')=='POST')
        self.assertEqual(mr['payload']['target_branch'],'main')
        self.assertEqual(mr['payload']['source_branch'],'grante/dwh-11111')
        self.assertIn('https://yt/issue/DWH-11111',mr['payload']['description'])
        self.assertIn('DWH-11111',mr['payload']['title'])

class GrantsOwnershipTests(unittest.TestCase):
    def test_on_dbt_routes_mixed_entities_and_uses_configured_branch(self):
        from test_dbt_metadata_layout import Git,registry
        from api.services.prototype_dbt_entities import DbtEntityLookup
        from api.services.prototype_review_dbt import dbt_registry_path
        db=fixtures.DB()
        try:
            with db.engine.begin() as conn:
                conn.exec_driver_sql('CREATE TABLE tech_etl.tables_meta(table_schema TEXT,table_name TEXT,entity_id INT)')
                conn.exec_driver_sql('CREATE TABLE tech_etl.entities_meta(entity_id INT,entity_name TEXT)')
                conn.exec_driver_sql('CREATE TABLE tech_etl.dbt_entities_meta(entity_name TEXT,on_dbt BOOLEAN)')
                conn.exec_driver_sql("INSERT INTO tech_etl.entities_meta VALUES(1,'LEGACY'),(2,'MOVED')")
                conn.exec_driver_sql("INSERT INTO tech_etl.tables_meta VALUES('dm','orders',1),('dm','orders',2)")
                conn.exec_driver_sql("INSERT INTO tech_etl.dbt_entities_meta VALUES('LEGACY',0),('MOVED',1)")
            git=Git({dbt_registry_path('dm','orders'):registry(entities=['MOVED'])})
            git.branches={'main':git.branches['main']}
            namespace=dict(__name__='api.main',os=os,engine=db,text=fixtures.text if hasattr(fixtures,'text') else __import__('sqlalchemy').text,
                TABLE_TABLES_META='tech_etl.tables_meta',TABLE_ENTITIES_META='tech_etl.entities_meta',DbtEntityLookup=DbtEntityLookup,
                _parse_gitlab_project=lambda value:value,DBT_GITLAB_PROJECT='dbt',DBT_GITLAB_TARGET_BRANCH='main',DBT_GITLAB_TOKEN='DBT-TOKEN',
                GITLAB_PROJECT='etl',GITLAB_TOKEN='ETL-TOKEN',GITLAB_API_URL='https://git/api/v4',GITLAB_SSL_VERIFY=True,
                _prototype_review_yaml_repo_path=lambda entity,schema,table:entity+'.yml',
                _prototype_gitlab_file_content=Mock(return_value=ETL),source_load_entity_names=lambda value:value,yaml=yaml)
            helper=fixtures.AccessAndContextTests().load_function('_object_grants_context',namespace)
            with patch('api.services.dbt_metadata_layout.file_content',side_effect=git.content),patch('api.services.dbt_metadata_layout._gitlab_json_request',side_effect=git.request):
                context=helper('dm','orders')
                self.assertEqual(set(context['repositories']),{'etl','dbt'})
                self.assertEqual([f['path'] for f in context['files'] if f['kind']=='etl'],['LEGACY.yml'])
                self.assertTrue(all(repo['target_branch']=='main' for repo in context['repositories'].values()))
                self.assertEqual(namespace['_prototype_gitlab_file_content'].call_args.kwargs['ref'],'main')
            with db.engine.begin() as conn:conn.exec_driver_sql("UPDATE tech_etl.dbt_entities_meta SET on_dbt=0")
            with patch('api.services.dbt_metadata_layout.file_content',side_effect=git.content),patch('api.services.dbt_metadata_layout._gitlab_json_request',side_effect=git.request):
                context=helper('dm','orders')
                self.assertEqual(set(context['repositories']),{'etl','dbt'})
                self.assertEqual(len([f for f in context['files'] if f['kind']=='dbt']),1)
            empty=Git({})
            with patch('api.services.dbt_metadata_layout.file_content',side_effect=empty.content),patch('api.services.dbt_metadata_layout._gitlab_json_request',side_effect=empty.request):
                self.assertEqual(set(helper('dm','orders')['repositories']),{'etl'})
        finally:db.close()

    def test_prototype_review_preserves_existing_relation_grants(self):
        from test_dbt_metadata_layout import Git,item,sql_file
        from api.services.prototype_review_dbt import dbt_registry_path
        path=dbt_registry_path('dm','orders')
        source=DBT.replace("  tags: ['dm', 'DAILY']", "  entity: [DAILY]\n  tags: ['dm', 'DAILY']")
        git=Git({path:source})
        git.publish([item(entities='DAILY')],files=[sql_file()])
        result=git.branches['feature/DWH-42']
        target=dbt_registry_path('dm','orders','DAILY')
        self.assertEqual(yaml.safe_load(result[target])['relation']['grants'],[dict(grantee='bi',privs='select')])

class GrantsTaskIntegrationTests(unittest.TestCase):
    def test_youtrack_request_has_description_but_no_release_fields_or_links(self):
        fields=('youtrack_url','youtrack_project_id','youtrack_project','youtrack_token','youtrack_queue','youtrack_issue_type',
                'youtrack_ssl_verify','default_estimate_minutes','estimate_field_name','card_type_field_name','card_type_value','assignee_field_name','assignee_query','direction_field_name')
        deps=SimpleNamespace(**{field:field for field in fields})
        create=Mock(return_value={'issue_id':'DWH-100'})
        namespace=dict(__name__='api.main',_prototype_issue_workflow_dependencies=lambda:deps,
                       create_ytrack_issue=create,_build_ytrack_link=lambda value:'https://yt/issue/'+value)
        function=fixtures.AccessAndContextTests().load_function('_object_grants_issue',namespace)
        plan=dict(action='revoke',grantee='bi',reason='Заявка',direction='Финансы',files=[dict(target='dm.orders')])
        result=dict(operation_id='uuid',merge_requests=[dict(project='etl',mr_url='https://git/mr/1')])
        issue=function(SimpleNamespace(email='author@example.com'),plan,result)
        self.assertEqual(issue['issue_id'],'DWH-100')
        options=create.call_args.kwargs
        self.assertIn('Отозвать доступ на чтение',options['summary'])
        self.assertIn('dm.orders',options['description'])
        self.assertIn('https://git/mr/1',options['description'])
        self.assertNotIn('release_date',options)
        self.assertNotIn('release_slot',options)
        self.assertEqual(options['watcher_email'],'author@example.com')
        self.assertEqual(options['direction'],'Финансы')

class TaskLinkDescriptionTests(unittest.TestCase):
    def test_links_are_appended_without_replacing_manual_edits_and_without_duplicates(self):
        current='Автор изменил описание вручную.\n\n## Дополнение\nСохранить этот текст.\n'
        desired='Стандартное описание\n\n## Merge requests\n- [etl](https://git/mr/1) → main'
        calls=[]
        def request(req,**kwargs):
            calls.append(req)
            return io.BytesIO(json.dumps({'description':current}).encode()) if req.get_method()=='GET' else io.BytesIO(b'{}')
        with patch('api.services.entity_dev_meta._urlopen_without_proxy',side_effect=request):
            grants.update_issue_description(base_url='https://yt',token='secret',ssl_verify=True,issue_id='DWH-11111',description=desired)
        self.assertEqual([req.get_method() for req in calls],['GET','POST'])
        payload=json.loads(calls[-1].data)
        self.assertEqual(set(payload),{'description'})
        self.assertTrue(payload['description'].startswith(current.rstrip()))
        self.assertIn('https://git/mr/1',payload['description'])
        with patch('api.services.entity_dev_meta._urlopen_without_proxy',return_value=io.BytesIO(json.dumps(payload).encode())) as request:
            grants.update_issue_description(base_url='https://yt',token='secret',ssl_verify=True,issue_id='DWH-11111',description=desired)
        request.assert_called_once()

class ProductionSupportTests(unittest.TestCase):
    def test_support_engine_is_prod_and_key_checks_still_use_dev(self):
        namespace=dict(DATABASE_URL='prod',engine=object(),DEV_DATABASE_URL='dev',dev_engine=object(),HTTPException=fixtures.HTTPException)
        helper=fixtures.AccessAndContextTests()
        self.assertIs(helper.load_function('_support_prod_engine',namespace)(),namespace['engine'])
        self.assertIs(helper.load_function('_support_dev_engine',namespace)(),namespace['dev_engine'])
        namespace['DATABASE_URL']=''
        with self.assertRaises(fixtures.HTTPException):namespace['_support_prod_engine']()
