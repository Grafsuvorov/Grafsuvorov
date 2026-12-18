import io
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch
from urllib.error import HTTPError
from api.services import prototype_review as review
from api.services import object_access_recovery as recovery
from api.services.youtrack_issue_errors import IssueCreationRejected
import test_object_grants as fixtures

OP='e766f098-1a1f-4b1f-a2f0-a6e04032f3a0'

class RecoveryWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.fixture=fixtures.GrantsTests();self.fixture.setUp()
        self.service=self.fixture.service;self.user=self.fixture.user
        self.operation=self.fixture.preview()['operation_id']
    def tearDown(self):self.fixture.tearDown()
    def ambiguous(self):
        self.service.create_issue=Mock(side_effect=TimeoutError('response lost'))
        self.service.apply(self.user,self.operation)
    def test_definitive_rejection_exposes_cause_and_can_retry_same_operation(self):
        self.service.create_issue=Mock(side_effect=IssueCreationRejected('YouTrack 400: missing field',400))
        rejected=self.service.apply(self.user,self.operation)
        self.assertEqual(rejected['state'],'issue_rejected')
        self.assertIn('missing field',rejected['error'])
        self.assertEqual(rejected['issue_attempt']['http_status'],400)
        self.service.create_issue.side_effect=None
        self.service.create_issue.return_value={'issue_id':'DWH-100'}
        with patch('api.services.object_grants.publish',return_value=dict(project='etl',mr_url='https://git/mr/1')):
            result=self.service.apply(self.user,self.operation)
        self.assertEqual(result['issue']['issue_id'],'DWH-100')
    def test_existing_task_is_attached_without_second_creation(self):
        self.ambiguous()
        self.service.find_issue=Mock(return_value=dict(issue_id='DWH-777',link='https://yt/issue/DWH-777'))
        restored=self.service.reconcile(self.user,self.operation)
        self.assertEqual(restored['state'],'partial')
        with patch('api.services.object_grants.publish',return_value=dict(project='etl',mr_url='https://git/mr/1')) as publish:
            result=self.service.apply(self.user,self.operation)
        self.service.create_issue.assert_called_once()
        self.assertEqual(publish.call_args.kwargs['issue']['issue_id'],'DWH-777')
        self.assertEqual(result['issue']['issue_id'],'DWH-777')
    def test_empty_search_does_not_automatically_allow_post(self):
        self.ambiguous();self.service.find_issue=Mock(return_value=None)
        result=self.service.reconcile(self.user,self.operation)
        self.assertEqual(result['state'],'uncertain')
        self.assertEqual(result['result']['reconciliation']['outcome'],'not_found')
        with self.assertRaises(ValueError):self.service.apply(self.user,self.operation)
        self.service.create_issue.assert_called_once()
    def test_owner_confirmation_is_audited_and_rechecks_search_first(self):
        self.ambiguous();self.service.find_issue=Mock(return_value=None)
        self.service.reconcile(self.user,self.operation)
        result=self.service.reconcile(self.user,self.operation,True)
        self.assertEqual(result['state'],'issue_rejected')
        self.assertEqual(result['result']['reconciliation']['checked_by'],self.user.email)
        self.assertEqual(self.service.find_issue.call_count,2)
        with self.assertRaises(ValueError):self.service.reconcile(SimpleNamespace(email='other'),self.operation,True)
    def test_task_found_at_confirmation_is_reused(self):
        self.ambiguous();self.service.find_issue=Mock(return_value=dict(issue_id='DWH-777'))
        result=self.service.reconcile(self.user,self.operation,True)
        self.assertEqual(result['state'],'partial')
        self.assertEqual(result['result']['issue']['issue_id'],'DWH-777')
    def test_search_failure_keeps_uncertain_state(self):
        self.ambiguous();self.service.find_issue=Mock(side_effect=ValueError('not available'))
        with self.assertRaises(ValueError):self.service.reconcile(self.user,self.operation,True)
        self.assertEqual(self.service.status(self.user,self.operation)['state'],'uncertain')

class SearchTests(unittest.TestCase):
    def search(self,rows):
        with patch.object(recovery,'_urlopen_without_proxy',return_value=io.BytesIO(json.dumps(rows).encode())) as request:
            result=recovery.find_issue_by_operation(base_url='https://yt',token='secret',ssl_verify=True,project_id='0-30',operation_id=OP)
        self.assertEqual(request.call_args.args[0].get_method(),'GET')
        return result
    def test_matches_exact_operation_marker_in_configured_project_only(self):
        rows=[dict(idReadable='SDS-1',project={'id':'0-83'},description=f'**Операция:** `{OP}`'),
              dict(idReadable='DWH-2',project={'id':'0-30'},description='partial '+OP[:8]),
              dict(idReadable='DWH-3',project={'id':'0-30'},description=f'**Операция:** `{OP}`')]
        self.assertEqual(self.search(rows),{'issue_id':'DWH-3'})
    def test_empty_and_multiple_results(self):
        self.assertIsNone(self.search([]))
        with self.assertRaisesRegex(ValueError,'несколько'):
            self.search([dict(idReadable=f'DWH-{i}',project={'id':'0-30'},description=f'**Операция:** `{OP}`') for i in (1,2)])

class CreationClassificationTests(unittest.TestCase):
    def create(self):
        return review.create_ytrack_issue(base_url='https://yt',project_id='0-30',project='DWH',token='SECRET',queue='DWH',
            issue_type='task',ssl_verify=True,summary='Task',description='Description')
    def test_http_rejections_are_retryable_but_timeout_and_5xx_are_uncertain(self):
        for code in (400,401,403,404,422,408,500,503):
            with self.subTest(code=code),patch.object(review,'_get_ytrack_project_custom_fields',return_value=[]),patch.object(
                review,'_urlopen_without_proxy',side_effect=HTTPError('https://yt',code,'error',{},io.BytesIO(b'{"error":"SECRET bad request"}'))):
                with self.assertRaises(ValueError) as error:self.create()
                self.assertEqual(isinstance(error.exception,IssueCreationRejected),code in (400,401,403,404,422))
                self.assertNotIn('SECRET',str(error.exception))
    def test_preflight_failure_never_posts_and_is_retryable(self):
        with patch.object(review,'_get_ytrack_project_custom_fields',side_effect=ValueError('Read fields failed')),patch.object(review,'_urlopen_without_proxy') as request:
            with self.assertRaises(IssueCreationRejected):self.create()
        request.assert_not_called()
