"""Optional watchers and DEV Copy branch cleanup without corporate services."""
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import sqlalchemy
import yaml
from api.services import prototype_review as review
from api.services import meta_workspace as workspace


class TaskWatcherTests(unittest.TestCase):
    def create(self, email='Author@company.ru'):
        return review.create_ytrack_issue(
            base_url='https://yt.example', project_id='0-1', project='DWH', token='secret',
            queue='DWH', issue_type='task', ssl_verify='true', summary='Review', description='',
            watcher_email=email,
        )

    def exercise(self, users, failure=None):
        calls = []
        def request(req, **kwargs):
            calls.append(req)
            if '/api/issues?' in req.full_url:
                return io.BytesIO(b'{"id":"2-17","idReadable":"DWH-17"}')
            if '/api/users?' in req.full_url:
                if failure == 'lookup':
                    raise RuntimeError('lookup unavailable')
                return io.BytesIO(json.dumps(users).encode())
            if failure == 'subscribe':
                raise RuntimeError('subscription denied')
            return io.BytesIO(b'{}')
        with patch.object(review, '_get_ytrack_project_custom_fields', return_value=[]), patch.object(
            review, '_urlopen_without_proxy', side_effect=request
        ):
            result = self.create()
        self.assertEqual(result['issue_id'], 'DWH-17')
        return calls

    def test_adds_exact_email_case_insensitively_to_existing_issue(self):
        calls = self.exercise([{'id':'1-wrong','email':'another@company.ru'},
                               {'id':'1-right','email':'author@company.ru'}])
        self.assertEqual(len(calls), 3)
        self.assertTrue(calls[-1].full_url.endswith('/2-17/watchers/issueWatchers'))
        self.assertEqual(json.loads(calls[-1].data), {'user':{'id':'1-right'}, 'isStarred':True})

    def test_no_match_or_ambiguous_email_does_not_subscribe(self):
        for users in ([], [{'id':'wrong','email':'other@company.ru'}],
                      [{'id':'a','email':'author@company.ru'}, {'id':'b','email':'author@company.ru'}]):
            with self.subTest(users=users):
                self.assertEqual(len(self.exercise(users)), 2)

    def test_optional_failures_do_not_fail_creation(self):
        for failure in ('lookup', 'subscribe'):
            with self.subTest(failure=failure):
                self.exercise([{'id':'1-right','email':'author@company.ru'}], failure)

    def test_missing_email_skips_lookup(self):
        with patch.object(review, '_get_ytrack_project_custom_fields', return_value=[]), patch.object(
            review, '_urlopen_without_proxy', return_value=io.BytesIO(b'{"id":"2-17"}')
        ) as request:
            self.create(email='')
        request.assert_called_once()


class DevCopyBranchTests(unittest.TestCase):
    def publish(self, graphql=False, fail=False):
        with TemporaryDirectory() as folder:
            root=Path(folder)
            (root/'dev'/'dm').mkdir(parents=True)
            (root/'dev'/'dm'/'orders.yml').write_text('schedule: null\n')
            calls=[]
            def git(repo, args, **kwargs):
                return 'https://git.example/dwh/etl.git' if args[:2] == ['remote','get-url'] else 'ok'
            def api(**kwargs):
                calls.append(kwargs)
                if kwargs['path']=='merge_requests':
                    return {'iid':17,'sha':'head','web_url':'https://git.example/mr/17'}
                if fail:
                    raise ValueError('GitLab вернул 403')
                if graphql:
                    raise ValueError('GitLab вернул 405')
                return {'state':'merged','merge_commit_sha':'merged'}
            with patch.object(workspace,'_run_git',side_effect=git), patch.object(
                workspace,'_ensure_git_identity'
            ), patch.object(workspace,'_gitlab_json_request',side_effect=api), patch.object(
                workspace,'_gitlab_graphql_request',return_value={'mergeRequestAccept':{
                    'errors':[], 'mergeRequest':{'state':'merged','mergeCommitSha':'merged'}}}
            ) as graph:
                options=dict(base_dir=root,dev_root_value='dev',git_repo_value=str(root/'repo'),
                    click_git_root_value='config_files/meta',gitlab_token='secret',gitlab_project='dwh/etl',
                    gitlab_api_url='https://git.example/api/v4',gitlab_ssl_verify='true',
                    schema_name='dm',file_name='orders.yml',author='author@company.ru')
                if fail:
                    with self.assertRaisesRegex(ValueError,'403'):
                        workspace.publish_dev_click_meta_to_branch(**options)
                    graph.assert_not_called()
                else:
                    result=workspace.publish_dev_click_meta_to_branch(**options)
                    self.assertEqual(result['status'],'merged')
                self.assertTrue(calls[0]['payload']['remove_source_branch'])
                self.assertTrue(calls[1]['payload']['should_remove_source_branch'])
                if graphql:
                    self.assertTrue(graph.call_args.kwargs['variables']['input']['shouldRemoveSourceBranch'])

    def test_rest_merge_removes_generated_branch(self): self.publish()
    def test_graphql_merge_removes_generated_branch(self): self.publish(graphql=True)
    def test_failed_merge_does_not_delete_branch_explicitly(self): self.publish(fail=True)
