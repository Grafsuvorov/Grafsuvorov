import json
import unittest
from unittest.mock import Mock,patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
import yaml
from api.routers.object_grants import build_grants_router
from api.services.object_grants import issue_description,issue_summary
import test_object_grants as fixtures


class BatchGrantTests(unittest.TestCase):
    def setUp(self):
        self.fixture=fixtures.GrantsTests();self.fixture.setUp()
        self.service=self.fixture.service;self.db=self.fixture.db;self.user=self.fixture.user
        with self.db.engine.begin() as conn:conn.exec_driver_sql("INSERT INTO pg_catalog.pg_roles VALUES('other_person')")
        self.fixture.context.side_effect=lambda schema,table:dict(repositories={'etl':self.fixture.repo},files=[dict(repository='etl',kind='etl',path=table+'.yml',before=fixtures.ETL.replace('table_name: orders','table_name: '+table))])
    def tearDown(self):self.fixture.tearDown()
    def change(self,table='orders',grantee='person',action='grant'):
        return dict(schema_name='dm',table_name=table,grantee=grantee,action=action)
    def preview(self,changes):
        result=self.service.preview(self.user,reason='Заявка на доступ',direction='Финансы',changes=changes)
        with self.db.connect() as conn:
            plan=json.loads(conn.execute('SELECT plan FROM tech_etl.app_grant_change_request WHERE id=:id',{'id':result['operation_id']}).scalar())
        return result,plan
    def grants(self,file):return {entry['grantee']:entry['privileges'] for entry in yaml.safe_load(file['after'])['grants']}
    def test_different_objects_keep_their_own_recipients(self):
        preview,plan=self.preview([self.change(),self.change('shipments','other_person')])
        files={file['path']:file for file in plan['files']}
        self.assertIn('person',self.grants(files['orders.yml']))
        self.assertNotIn('other_person',self.grants(files['orders.yml']))
        self.assertIn('other_person',self.grants(files['shipments.yml']))
        self.assertNotIn('person',self.grants(files['shipments.yml']))
        self.assertEqual(len(preview['files']),2)
    def test_two_roles_for_one_object_are_accumulated_into_one_yaml(self):
        preview,plan=self.preview([self.change(),self.change(grantee='other_person')])
        self.assertEqual(len(plan['files']),1)
        roles=self.grants(plan['files'][0])
        self.assertEqual(roles['person'],['SELECT']);self.assertEqual(roles['other_person'],['SELECT'])
        self.assertEqual(len(plan['files'][0]['changes']),2)
    def test_multiple_roles_accumulate_in_both_etl_and_dbt_yaml(self):
        self.fixture.context.side_effect=lambda schema,table:dict(repositories={
            'etl':self.fixture.repo,'dbt':{**self.fixture.repo,'project':'dbt'}},files=[
            dict(repository='etl',kind='etl',path='meta.yml',before=fixtures.ETL),
            dict(repository='dbt',kind='dbt',path='registry.yml',before=fixtures.DBT)])
        preview,plan=self.preview([self.change(),self.change(grantee='other_person')])
        self.assertEqual(len(plan['files']),2)
        dbt=next(file for file in plan['files'] if file['kind']=='dbt')
        relation=yaml.safe_load(dbt['after'])['relation']
        roles={entry['grantee']:entry['privs'] for entry in relation['grants']}
        self.assertEqual(roles['person'],'select');self.assertEqual(roles['other_person'],'select')
        self.assertEqual(relation['source']['source_filter'],'"MANDT" = \'700\'')

    def test_each_row_can_grant_or_revoke_without_touching_other_privileges(self):
        preview,plan=self.preview([self.change(grantee='bi',action='revoke'),self.change()])
        roles=self.grants(plan['files'][0])
        self.assertEqual(roles['bi'],['INSERT']);self.assertEqual(roles['person'],['SELECT'])
        self.assertEqual(roles['other'],['UPDATE'])
    def test_conflicting_actions_for_same_object_recipient_are_rejected(self):
        with self.assertRaisesRegex(ValueError,'одновременно'):
            self.preview([self.change(),self.change(action='revoke')])
    def test_batch_api_cannot_mix_global_and_per_row_recipients(self):
        app=FastAPI();app.include_router(build_grants_router(fixtures.fixtures.user,lambda:self.service))
        body=dict(changes=[self.change(),self.change('shipments','other_person')],reason='Заявка на доступ',direction='Финансы')
        with TestClient(app) as client:
            response=client.post('/api/object-grants/preview',headers={'x-test-role':'support'},json=body)
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(len(response.json()['files']),2)
            self.assertEqual(client.post('/api/object-grants/preview',headers={'x-test-role':'support'},json={**body,'grantee':'person'}).status_code,422)
            body['changes'][1].pop('grantee')
            self.assertEqual(client.post('/api/object-grants/preview',headers={'x-test-role':'support'},json=body).status_code,422)
    def test_one_task_and_mr_describe_both_object_role_pairs(self):
        preview,plan=self.preview([self.change(),self.change('shipments','other_person')])
        self.service.create_issue=Mock(return_value=dict(issue_id='DWH-123'))
        with patch('api.services.object_grants.publish',return_value=dict(project='etl',mr_url='https://git/mr/1')) as publish:
            result=self.service.apply(self.user,preview['operation_id'])
        self.service.create_issue.assert_called_once();publish.assert_called_once()
        self.assertEqual(len(publish.call_args.args[2]),2)
        text=issue_description(self.user,plan,result)
        self.assertIn('`dm.orders` — предоставить доступ на чтение для `person`',text)
        self.assertIn('`dm.shipments` — предоставить доступ на чтение для `other_person`',text)
        self.assertEqual(issue_summary(plan),'Изменить доступ на чтение к выбранным объектам')
    def test_all_recipients_are_checked_again_before_task_creation(self):
        preview,plan=self.preview([self.change(),self.change('shipments','other_person')])
        with self.db.engine.begin() as conn:conn.exec_driver_sql("DELETE FROM pg_catalog.pg_roles WHERE rolname='other_person'")
        self.service.create_issue=Mock()
        result=self.service.apply(self.user,preview['operation_id'])
        self.assertEqual(result['state'],'invalid');self.service.create_issue.assert_not_called()
