import ast
from pathlib import Path
import unittest
from unittest.mock import Mock


class CopyRecoveryTests(unittest.TestCase):
    def helper(self, replies):
        tree = ast.parse(Path('api/services/dev_meta.py').read_text())
        node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_trigger_airflow_with_run_id')
        request = Mock(side_effect=replies)
        context = {'_airflow_json_request': request}
        exec(compile(ast.Module(body=[node], type_ignores=[]), 'dev_meta.py', 'exec'), context)
        return lambda: context[node.name](airflow_base_url='https://airflow.example', dag_id='copy', username='u', password='p', conf={'author':'u'}, dag_run_id='copy-id'), request

    def test_confirmed_submission(self):
        run = {'dag_run_id':'copy-id', 'conf':{'author':'u'}}
        call, request = self.helper([{'is_paused':False}, ValueError('Airflow вернул 404: missing'), run])
        self.assertFalse(call()['reused'])
        self.assertEqual(request.call_args.kwargs['payload']['dag_run_id'], 'copy-id')

    def test_existing_run_reused_without_post(self):
        call, request = self.helper([{'is_paused':False}, {'dag_run_id':'copy-id', 'conf':{'author':'u'}}])
        self.assertTrue(call()['reused'])
        self.assertEqual(request.call_count, 2)

    def test_different_author_rejected(self):
        call, request = self.helper([{}, {'dag_run_id':'copy-id', 'conf':{'author':'other'}}])
        with self.assertRaisesRegex(ValueError, 'другим пользователем'): call()
        self.assertEqual(request.call_count, 2)

    def test_lost_post_response_recovers_known_run(self):
        run = {'dag_run_id':'copy-id', 'conf':{'author':'u'}}
        call, request = self.helper([{}, ValueError('Airflow вернул 404: missing'), ValueError('timeout'), run])
        self.assertEqual(call()['response'], run)
        self.assertEqual(sum(c.kwargs.get('method') == 'POST' for c in request.call_args_list), 1)

    def test_failed_launch_restores_paused_dag(self):
        missing = ValueError('Airflow вернул 404: missing')
        call, request = self.helper([{'is_paused':True}, missing, {}, ValueError('unavailable'), missing, {}])
        with self.assertRaisesRegex(ValueError, 'unavailable'): call()
        self.assertEqual(request.call_args.kwargs['payload'], {'is_paused':True})

    def test_lookup_failure_does_not_submit(self):
        call, request = self.helper([{}, ValueError('Airflow вернул 403: forbidden')])
        with self.assertRaises(ValueError): call()
        self.assertEqual(request.call_count, 2)
