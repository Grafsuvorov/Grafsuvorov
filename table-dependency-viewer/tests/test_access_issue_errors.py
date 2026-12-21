import io
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch
from urllib.error import HTTPError
from api.services import prototype_review as review
from api.services.youtrack_issue_errors import IssueCreationRejected
import test_object_grants as fixtures

OP='e766f098-1a1f-4b1f-a2f0-a6e04032f3a0'

class IssueRejectionTests(unittest.TestCase):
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
