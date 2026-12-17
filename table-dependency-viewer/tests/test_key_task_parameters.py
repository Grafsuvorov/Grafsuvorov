import ast
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from api.routers.key_changes import build_key_change_router
from api.services.key_changes import key_change_description
import test_maintenance_features as maintenance
from test_maintenance_features import user


def main_function(name, namespace):
    tree=ast.parse(Path('api/main.py').read_text())
    node=next(node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name==name)
    exec(compile(ast.Module(body=[node],type_ignores=[]),'api/main.py','exec'),namespace)
    return namespace[name]


class KeyParametersTests(unittest.TestCase):
    def test_task_parameters_are_stored_in_plan_and_passed_to_creation(self):
        fixture=maintenance.KeyTests();fixture.setUp()
        try:
            app=FastAPI();app.include_router(build_key_change_router(user,lambda:fixture.service))
            task=dict(summary='Изменение ключа orders',description='Комментарий аналитика',release_date='2026-12-22',release_slot='DWH-2026',parent_issue='DWH-10',linked_issues=['DWH-11'])
            with TestClient(app) as client:
                result=client.post('/api/key-changes/preview',headers={'x-test-role':'analyst'},json=dict(mode='khd',schema_name='dm',table_name='orders',keys=['NEW_KEY'],reason='Заявка на ключ',direction='Финансы',task_context=task))
            self.assertEqual(result.status_code,200,result.text)
            with patch('api.services.key_changes.publish',return_value={'mr_url':'https://git/mr/1'}):
                fixture.service.apply(fixture.actor,result.json()['operation_id'])
            plan=fixture.issue.call_args.args[1]
            self.assertEqual(plan['task_context'],task)
            text=key_change_description(fixture.actor,{**plan,'checks':dict(row_count=1234567,duplicate_groups=1234,null_rows=0)})
            self.assertIn('1 234 567',text);self.assertIn('1 234',text)
            self.assertIn('Комментарий аналитика',text)
            self.assertNotIn('Пересоздание таблицы',text);self.assertNotIn('ALTER TABLE',text)
        finally:fixture.tearDown()

    def test_task_link_result_survives_status_refresh_without_duplicate_task(self):
        fixture=maintenance.KeyTests();fixture.setUp()
        try:
            operation=fixture.preview()['operation_id']
            def linked(plan,issue,result):result['issue_links']={'linked':['DWH-2026'],'errors':[]}
            fixture.service.comment=Mock(side_effect=linked)
            with patch('api.services.key_changes.publish',return_value={'mr_url':'https://git/mr/1'}):
                result=fixture.service.apply(fixture.actor,operation)
                repeated=fixture.service.apply(fixture.actor,operation)
            self.assertEqual(result,repeated)
            self.assertEqual(fixture.service.status(fixture.actor,operation)['result']['issue_links']['linked'],['DWH-2026'])
            fixture.issue.assert_called_once();fixture.service.comment.assert_called_once()
        finally:fixture.tearDown()

    def test_youtrack_receives_title_date_and_parent_dashboard(self):
        deps=SimpleNamespace(**{k:k for k in ('youtrack_url','youtrack_project_id','youtrack_project','youtrack_token','youtrack_queue','youtrack_issue_type','youtrack_ssl_verify','direction_field_name','business_key_changed_field_name','default_estimate_minutes','estimate_field_name','card_type_field_name','card_type_value','assignee_query','release_date_field_name')})
        create=Mock(return_value={'issue_id':'DWH-123'})
        namespace=dict(__name__='api.main',_prototype_issue_workflow_dependencies=lambda:deps,create_ytrack_issue=create,
            _build_ytrack_link=lambda value:'link/'+value,get_ytrack_issue_context=Mock(return_value={'direction':'Финансы'}))
        function=main_function('_key_change_issue',namespace)
        plan=dict(mode='khd',schema='dm',table='orders',direction='old',old_keys={},keys=['ID'],reason='Заявка',files=[],task_context=dict(summary='Новый ключ',release_date='2026-12-22',parent_issue='DWH-10'))
        function(SimpleNamespace(email='a@example.com'),plan)
        self.assertEqual(create.call_args.kwargs['release_date'],'2026-12-22')
        self.assertEqual(create.call_args.kwargs['summary'],'Новый ключ')
        self.assertEqual(create.call_args.kwargs['direction'],'Финансы')
        self.assertEqual(create.call_args.kwargs['watcher_email'],'a@example.com')
        namespace.update(ohd_settings=lambda:dict(youtrack_project_id='0-83',youtrack_project='SDS',youtrack_token='ohd-token',youtrack_queue='SDS',direction_field='Дашборд КХД/Направление'),
                         OHD_YOUTRACK_FIELDS=[],OHD_VERIFIED_PROJECT_ID='0-83')
        function(SimpleNamespace(email='a@example.com'),{**plan,'mode':'ohd'})
        self.assertEqual(create.call_args.kwargs['token'],'ohd-token')
        self.assertEqual(create.call_args.kwargs['project_id'],'0-83')
        self.assertEqual(namespace['get_ytrack_issue_context'].call_args.kwargs['token'],'ohd-token')


    def test_release_links_and_parent_are_added_and_errors_are_visible(self):
        linked=Mock(return_value={'errors':[]})
        parent=Mock(return_value={'status':'linked'})
        namespace=dict(YOUTRACK_URL='https://yt',YOUTRACK_TOKEN='token',YOUTRACK_SSL_VERIFY='true',
                       link_ytrack_issues=linked,link_ytrack_parent_issue=parent,add_ytrack_issue_comment=Mock())
        function=main_function('_key_change_comment',namespace)
        task=dict(release_slot='DWH-2026',linked_issues=['DWH-2026','DWH-11'],parent_issue='DWH-10')
        result={'merge_requests':[]}
        function(dict(mode='khd',task_context=task),dict(issue_id='DWH-123'),result)
        self.assertEqual(linked.call_args.kwargs['linked_issue_ids'],['DWH-2026','DWH-11'])
        self.assertEqual(parent.call_args.kwargs['parent_issue_id'],'DWH-10')
        linked.return_value={'errors':['denied']}
        function(dict(mode='khd',task_context=task),dict(issue_id='DWH-123'),result)
        self.assertIn('comment_error',result)
