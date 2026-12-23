import copy
import io
import json
import unittest
from urllib.error import HTTPError
from unittest.mock import Mock,patch

from api.services.object_grants_youtrack import GrantIssueProgress,completion_comment


class GrantTaskProgressTests(unittest.TestCase):
    def setUp(self):
        self.plan=dict(files=[dict(repository='etl',target='dm.orders'),dict(repository='dbt',target='ods.dbt_only')],changes=[
            dict(schema_name='dm',table_name='orders',grantee='bi',action='grant'),
            dict(schema_name='ods',table_name='dbt_only',grantee='analyst',action='grant')])
        self.result=dict(issue={'issue_id':'DWH-100'},merge_requests=[dict(project='etl'),dict(project='dbt',auto_merge=False)],
            delivery=dict(dag_state='running',dag_id='release_to_grants_on_tables',dag_run_id='grants__test',
                dag_url='https://prod/dags/release_to_grants_on_tables/grid?dag_run_id=grants__test',pipeline_url='https://git/etl/pipelines/1'))
        self.progress=GrantIssueProgress(base_url='https://yt',token='SECRET',ssl_verify=True)
        self.state='Открыта';self.comments=[];self.events=[];self.field_type='StateIssueCustomField';self.extra_fields=[];self.blocked=False
        self.progress.request=Mock(side_effect=self.request)
    def request(self,path,*,query=None,payload=None):
        self.events.append(dict(path=path,query=query,payload=copy.deepcopy(payload)))
        if path=='issues/DWH-100':return dict(customFields=[dict(id='state-id',name='Состояние',**{'$type':self.field_type},value={'name':self.state})]+self.extra_fields)
        if path.endswith('/customFields/state-id'):
            transitions={'Открыта':('start','В работе'),'В работе':('test','Проверка / Тест'),'Проверка / Тест':('finish','Завершена')}
            available=[] if self.blocked or self.state not in transitions else [dict(id=transitions[self.state][0],presentation=transitions[self.state][1])]
            if payload is None:return dict(value={'name':self.state},possibleEvents=available)
            if self.field_type=='StateMachineIssueCustomField':
                self.assertNotIn('value',payload);self.assertEqual(payload['event']['id'],available[0]['id'])
                self.state=available[0]['presentation']
            else:self.state=payload['value']['name']
            return {}
        if path.endswith('/comments'):
            if payload is not None:self.comments.append(payload);return {'id':'comment-id'}
            start=query['$skip'];return copy.deepcopy(self.comments[start:start+query['$top']])
        raise AssertionError(path)
    def test_running_then_success_updates_states_and_comments_once(self):
        self.progress(self.plan,self.result);self.assertEqual(self.state,'В работе');self.assertEqual(self.comments,[])
        self.progress(self.plan,self.result)
        self.result['delivery']['dag_state']='success';self.progress(self.plan,self.result);self.progress(self.plan,self.result)
        self.assertEqual(self.state,'Завершена');self.assertEqual(len(self.comments),1)
        self.assertEqual(sum(e['payload'] is not None and '/customFields/' in e['path'] for e in self.events),3)
        self.assertIn('Права на чтение выданы.',self.comments[0]['text'])
        self.assertIn('`dm.orders`',self.comments[0]['text']);self.assertNotIn('`ods.dbt_only`',self.comments[0]['text'])
        self.assertIn('dbt ещё не применены',self.comments[0]['text'])
    def test_queued_or_failed_dag_never_updates_task(self):
        for state in ('queued','failed',None):
            self.result['delivery']['dag_state']=state;self.progress(self.plan,self.result)
        self.progress.request.assert_not_called()
    def test_fast_dag_completes_without_observing_running(self):
        self.result['delivery']['dag_state']='success';self.progress(self.plan,self.result)
        self.assertEqual(self.state,'Завершена');self.assertEqual(len(self.comments),1)
        self.assertEqual(sum(e['payload'] is not None and '/customFields/' in e['path'] for e in self.events),3)
    def test_lost_comment_response_does_not_post_twice(self):
        self.result['delivery']['dag_state']='success';original=self.request
        def timeout(path,**kwargs):
            value=original(path,**kwargs)
            if path.endswith('/comments') and kwargs.get('payload'):raise TimeoutError('response lost')
            return value
        self.progress.request.side_effect=timeout
        with self.assertRaises(TimeoutError):self.progress(self.plan,self.result)
        self.assertTrue(self.result['delivery']['issue_completed_updated'])
        self.assertNotIn('issue_comment_added',self.result['delivery'])
        self.progress.request.side_effect=original;self.progress(self.plan,self.result)
        self.assertEqual(len(self.comments),1);self.assertTrue(self.result['delivery']['issue_comment_added'])
    def test_comment_pagination_and_restart_without_checkpoints(self):
        self.result['delivery']['dag_state']='success'
        self.comments=[{'text':'old comment'} for _ in range(100)]+[{'text':completion_comment(self.plan,self.result)}]
        self.state='Завершена';self.progress(self.plan,self.result)
        self.assertEqual(len(self.comments),101)
        self.assertEqual([e['query']['$skip'] for e in self.events if e['query'] and '$skip' in e['query']],[0,100])
        self.assertFalse(any(e['payload'] for e in self.events))
    def test_revocation_and_mixed_comment_describe_real_actions(self):
        self.plan['changes'][0]['action']='revoke'
        self.assertTrue(completion_comment(self.plan,self.result).startswith('Права на чтение отозваны.'))
        self.plan['changes'].append(dict(schema_name='dm',table_name='orders',grantee='person',action='grant'))
        comment=completion_comment(self.plan,self.result)
        self.assertTrue(comment.startswith('Изменение прав выполнено.'));self.assertIn('отозван доступ',comment);self.assertIn('предоставлен доступ',comment)
    def test_custom_state_names_and_missing_state_field(self):
        self.progress.running_state='In Progress';self.progress(self.plan,self.result);self.assertEqual(self.state,'In Progress')
        self.result['delivery']['dag_state']='success';self.progress.request.side_effect=lambda *args,**kw:dict(customFields=[])
        with self.assertRaisesRegex(ValueError,'поле состояния'):self.progress(self.plan,self.result)
        self.assertEqual(self.comments,[])
    def test_missing_issue_does_not_make_requests(self):
        self.result.pop('issue');self.progress(self.plan,self.result);self.progress.request.assert_not_called()
    def test_machine_uses_allowed_events_through_testing_to_completed(self):
        self.field_type='StateMachineIssueCustomField';self.result['delivery']['dag_state']='success'
        self.progress(self.plan,self.result)
        writes=[e['payload'] for e in self.events if e['payload'] and '/customFields/' in e['path']]
        self.assertEqual([value['event']['id'] for value in writes],['start','test','finish'])
        self.assertTrue(all(value['$type']=='StateMachineIssueCustomField' and 'value' not in value for value in writes))
        self.assertEqual(self.state,'Завершена');self.assertEqual(len(self.comments),1)
    def test_state_name_selects_right_field_when_multiple_state_fields_exist(self):
        self.field_type='StateMachineIssueCustomField'
        self.extra_fields=[dict(id='other-state',name='Состояние интеграции',**{'$type':'StateIssueCustomField'})]
        self.progress(self.plan,self.result);self.assertEqual(self.state,'В работе')
    def test_resume_from_review_does_not_reopen_task(self):
        self.field_type='StateMachineIssueCustomField';self.state='Проверка / Тест'
        self.progress(self.plan,self.result)
        self.assertFalse(any(e['payload'] for e in self.events));self.assertEqual(self.state,'Проверка / Тест')
        self.result['delivery']['dag_state']='success';self.progress(self.plan,self.result)
        self.assertEqual([e['payload']['event']['id'] for e in self.events if e['payload'] and '/customFields/' in e['path']],['finish'])
    def test_blocked_transition_is_reported_without_closing_or_comment(self):
        self.field_type='StateMachineIssueCustomField';self.blocked=True
        self.result['delivery']['dag_state']='success'
        with self.assertRaisesRegex(ValueError,'Доступные переходы: нет доступных переходов'):self.progress(self.plan,self.result)
        self.assertEqual(self.comments,[]);self.assertEqual(self.state,'Открыта')
        self.assertFalse(any(e['payload'] for e in self.events))
        self.blocked=False;self.progress(self.plan,self.result)
        self.assertEqual(self.state,'Завершена');self.assertEqual(len(self.comments),1)
    def test_partial_transition_failure_resumes_without_repeating_running(self):
        self.field_type='StateMachineIssueCustomField';self.result['delivery']['dag_state']='success';original=self.request
        def block_review(path,**kwargs):
            if self.state=='В работе' and kwargs.get('payload') is None and path.endswith('/customFields/state-id'):
                return dict(value={'name':self.state},possibleEvents=[])
            return original(path,**kwargs)
        self.progress.request.side_effect=block_review
        with self.assertRaises(ValueError):self.progress(self.plan,self.result)
        self.assertEqual(self.state,'В работе');self.assertEqual(self.comments,[])
        self.progress.request.side_effect=original;self.progress(self.plan,self.result)
        self.assertEqual([e['payload']['event']['id'] for e in self.events if e['payload'] and '/customFields/' in e['path']],['start','test','finish'])
    def test_server_must_confirm_new_state(self):
        original=self.request
        def ignore_write(path,**kwargs):
            if kwargs.get('payload') is not None and '/customFields/' in path:return {}
            return original(path,**kwargs)
        self.progress.request.side_effect=ignore_write
        with self.assertRaisesRegex(ValueError,'не подтвердил переход'):self.progress(self.plan,self.result)
        self.assertNotIn('issue_running_updated',self.result['delivery'])


class GrantTaskTransportTests(unittest.TestCase):
    def test_state_read_and_write_use_authenticated_api_and_ssl_settings(self):
        progress=GrantIssueProgress(base_url='https://yt',token='SECRET',ssl_verify='false')
        with patch('api.services.object_grants_youtrack._urlopen_without_proxy',side_effect=[
            io.BytesIO(json.dumps(dict(customFields=[dict(id='s-1',**{'$type':'StateIssueCustomField'},value={'name':'Open'})])).encode()),
            io.BytesIO(b'{}'),
            io.BytesIO(json.dumps(dict(customFields=[dict(id='s-1',name='Состояние',**{'$type':'StateIssueCustomField'},value={'name':'В работе'})])).encode())]) as opener:
            progress.set_state('issues/DWH-100','В работе')
        req=opener.call_args_list[1].args[0]
        self.assertEqual(req.full_url,'https://yt/api/issues/DWH-100/customFields/s-1')
        self.assertEqual(req.get_method(),'POST');self.assertEqual(req.get_header('Authorization'),'Bearer SECRET')
        self.assertEqual(json.loads(req.data)['value'],{'name':'В работе'})
        self.assertFalse(opener.call_args.kwargs['ssl_verify'])
    def test_errors_redact_token(self):
        progress=GrantIssueProgress(base_url='https://yt',token='SECRET',ssl_verify=True)
        with patch('api.services.object_grants_youtrack._urlopen_without_proxy',side_effect=HTTPError(
            'https://yt',403,'Forbidden',{},io.BytesIO(b'bad token SECRET'))):
            with self.assertRaises(ValueError) as error:progress.request('issues/DWH-100')
        self.assertNotIn('SECRET',str(error.exception));self.assertIn('403',str(error.exception))
