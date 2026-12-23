import unittest
from unittest.mock import Mock,patch
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.routers.object_grants import build_grants_router
from api.services.object_grants import access_notification_message
import test_object_grants as fixtures


class AccessRoleTests(unittest.TestCase):
    def setUp(self):
        self.service=Mock();self.service.delivery=None
        self.service.apply.return_value={'delivery':None}
        self.service.status.return_value={'state':'done'}
        for name in ('objects','roles','current_grants','preview'):getattr(self.service,name).return_value={}
        self.factory=Mock(return_value=self.service)
        app=FastAPI();app.include_router(build_grants_router(fixtures.fixtures.user,self.factory))
        self.client=TestClient(app);self.addCleanup(self.client.close)
        operation='11111111-1111-4111-8111-111111111111'
        self.requests=[('GET','objects',None),('GET','roles',None),
            ('GET','current?schema_name=dm&table_name=orders',None),
            ('POST','preview',dict(changes=[dict(schema_name='dm',table_name='orders',grantee='bi',action='grant')],reason='Заявка на доступ',direction='Финансы')),
            ('POST','apply',dict(operation_id=operation)),('POST','deliver',dict(operation_id=operation)),
            ('GET','requests/'+operation,None)]
    def test_all_endpoints_reject_anonymous_analyst_engineer_and_unknown_roles(self):
        for role,expected in ((None,401),('analyst',403),('engineer',403),('unknown',403)):
            for method,path,body in self.requests:
                with self.subTest(role=role,path=path):
                    response=self.client.request(method,'/api/object-grants/'+path,
                        headers={'x-test-role':role} if role else {},json=body)
                    self.assertEqual(response.status_code,expected,response.text)
        self.factory.assert_not_called()
    def test_support_and_admin_can_use_all_endpoints(self):
        for role in ('support','admin'):
            for method,path,body in self.requests:
                with self.subTest(role=role,path=path):
                    response=self.client.request(method,'/api/object-grants/'+path,headers={'x-test-role':role},json=body)
                    self.assertEqual(response.status_code,200,response.text)


class AccessNotificationTests(unittest.TestCase):
    def setUp(self):
        self.fixture=fixtures.GrantsTests();self.fixture.setUp();self.addCleanup(self.fixture.tearDown)
        self.service=self.fixture.service;self.user=self.fixture.user
        self.service.notify=Mock(return_value='sent')
        self.operation=self.fixture.preview()['operation_id']
        with patch('api.services.object_grants.publish',return_value=dict(project='etl',mr_url='https://git/mr/1')):
            self.service.apply(self.user,self.operation)
    def deliver(self,stage,dag_state=None):
        def advance(plan,result):result.setdefault('delivery',{}).update(stage=stage,dag_state=dag_state,message='Результат',dag_url='https://airflow/run')
        self.service.delivery=advance
        return self.service.deliver_step(self.user,self.operation)
    def test_start_and_completion_are_sent_once_to_request_initiator(self):
        self.deliver('deploy');self.service.notify.assert_not_called()
        self.deliver('dag','queued');self.service.notify.assert_not_called()
        self.deliver('dag','running');self.deliver('dag','running')
        self.assertEqual(self.service.notify.call_count,1)
        self.assertEqual(self.service.notify.call_args.args[0].email,self.user.email)
        self.assertEqual(self.service.notify.call_args.args[3],'started')
        result=self.deliver('done','success');self.deliver('done','success')
        self.assertEqual(self.service.notify.call_count,2)
        self.assertEqual(self.service.notify.call_args.args[3],'completed')
        self.assertEqual(result['delivery']['pulse_notifications'],dict(started='sent',completed='sent'))
    def test_failure_is_notified_without_repeated_messages_on_retry(self):
        def fail(plan,result):raise ValueError('Deploy failed')
        self.service.delivery=fail
        result=self.service.deliver_step(self.user,self.operation)
        self.assertEqual(result['delivery']['stage'],'failed')
        self.assertEqual(self.service.notify.call_args.args[3],'failed')
        self.service.deliver_step(self.user,self.operation);self.service.notify.assert_called_once()
    def test_notification_failure_does_not_fail_delivery(self):
        self.service.notify.side_effect=RuntimeError('Pulse offline')
        result=self.deliver('done','success')
        self.assertEqual(result['delivery']['stage'],'done')
        self.assertEqual(result['delivery']['pulse_notifications']['completed'],'error')
        self.deliver('done','success');self.service.notify.assert_called_once()
    def test_missing_chat_is_saved_and_not_retried_each_poll(self):
        self.service.notify.return_value='chat_not_found'
        result=self.deliver('dag','running');self.deliver('dag','running')
        self.assertEqual(result['delivery']['pulse_notifications']['started'],'chat_not_found')
        self.service.notify.assert_called_once()
    def test_attempt_is_persisted_before_call_and_is_not_repeated_after_restart(self):
        def notify(user,plan,result,event):
            saved=self.service.status(user,self.operation)['result']
            self.assertEqual(saved['delivery']['pulse_notifications'][event],'attempted')
            return 'sent'
        self.service.notify.side_effect=notify
        self.deliver('dag','running');self.deliver('dag','running');self.service.notify.assert_called_once()
    def test_messages_include_task_action_and_links_and_dbt_pending(self):
        plan=dict(files=[dict(target='dm.orders')],changes=[dict(schema_name='dm',table_name='orders',grantee='bi',action='revoke')])
        result=dict(issue={'issue_id':'DWH-100','link':'https://yt/issue/DWH-100'},
            merge_requests=[dict(auto_merge=False)],delivery=dict(dag_state='success',dag_url='https://airflow/run',pipeline_url='https://git/pipeline'))
        text=access_notification_message(plan,result,'completed')
        for value in ('DWH-100','https://yt/issue/DWH-100','dm.orders','bi','Отозвать','https://airflow/run','https://git/pipeline','dbt ещё не применены'):
            self.assertIn(value,text)
        result['delivery']['message']='MR dbt оставлен для ручного мерджа';result['delivery']['dag_state']=None
        self.assertIn('MR dbt оставлен',access_notification_message(plan,result,'completed'))
        self.assertNotIn('Изменение прав выполнено.',access_notification_message(plan,result,'completed'))
