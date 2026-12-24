import ast
import json
from pathlib import Path
import unittest
from unittest.mock import Mock
from api.services.airflow_errors import error_excerpt, explain_airflow_failure, sanitize_log


EXAMPLE = '''[2026-12-18] WARNING - InsecureRequestWarning: Unverified HTTPS request
[2026-12-18] INFO - Running statement: create writable external table raw_ext."toro_equipment_downtime_by_plant_write_s3" (
like dm_view."toro_equipment_downtime_by_plant"
) DISTRIBUTED by ("dt_report", "plant_code", "account");
[2026-12-18] ERROR - Task failed with exception
Traceback (most recent call last):
  File "/data/airflow/lib/taskinstance.py", line 771, in _execute_task
    cur.execute(sql_statement)
psycopg2.errors.UndefinedColumn: column "dt_report" named in 'DISTRIBUTED BY' clause does not exist
[2026-12-18] INFO - Marking task as FAILED. dag_id=dm_view_toro_equipment_downtime_by_plant_meta
[2026-12-18] INFO - Post task execution logs'''


class AirflowErrorTests(unittest.TestCase):
    def test_supplied_failure_explains_missing_distribution_field(self):
        result = explain_airflow_failure(EXAMPLE)
        self.assertEqual(result['code'], 'distribution_column_missing')
        self.assertIn('dt_report', result['reason'])
        self.assertIn('dm_view.toro_equipment_downtime_by_plant', result['reason'])
        self.assertIn('YAML', result['action'])
        self.assertNotIn('report_date', result['action'])  # Never guess a replacement.
        self.assertNotIn('HTTPS', result['reason'])
        self.assertIn('UndefinedColumn', error_excerpt(EXAMPLE))

    def test_json_content_and_ansi_logs(self):
        raw = json.dumps({'content':'\x1b[31m' + EXAMPLE + '\x1b[0m', 'continuation_token':None})
        self.assertEqual(explain_airflow_failure(raw)['code'], 'distribution_column_missing')
        self.assertNotIn('\\n', error_excerpt(raw))
        self.assertNotIn('\x1b', error_excerpt(raw))

    def test_other_known_causes(self):
        cases = [
            ('psycopg2.errors.UndefinedColumn: column "some_field" does not exist', 'column_missing'),
            ('psycopg2.errors.UndefinedTable: relation "dm.a" does not exist', 'relation_missing'),
            ('psycopg2.errors.InsufficientPrivilege: permission denied for table a', 'permission_denied'),
            ('OSError: [Errno 28] No space left on device', 'disk_full'),
            ('psycopg2.errors.QueryCanceled: canceling statement due to statement timeout', 'database_timeout'),
            ('ConnectionError: connection refused', 'connection_failed'),
            ('DB::Exception: Not enough privileges', 'permission_denied'),
        ]
        for message, code in cases:
            with self.subTest(code=code):
                self.assertEqual(explain_airflow_failure(message)['code'], code)

    def test_do_not_mistake_warnings_or_echoed_sql_for_root_cause(self):
        raw = '''INFO - SQL: column "dt_report" does not exist
WARNING - InsecureRequestWarning: No space left on device
ValueError: Unexpected data format'''
        self.assertEqual(explain_airflow_failure(raw)['code'], 'unknown')
        self.assertEqual(explain_airflow_failure('WARNING - InsecureRequestWarning')['code'], 'unknown')

    def test_upstream_failure_has_distinct_explanation(self):
        self.assertEqual(explain_airflow_failure('', state='upstream_failed')['code'], 'upstream_failed')
        self.assertEqual(explain_airflow_failure('')['code'], 'log_unavailable')
        self.assertIsNone(error_excerpt(''))

    def test_secret_redaction_and_excerpt_limit(self):
        raw = 'ConnectionError: mysql://user:secret@host/db password=pass access_token=token123 Authorization: Bearer abcdef'
        clean = sanitize_log(raw)
        for secret in ['user:secret', 'pass ', 'token123', 'abcdef']:
            self.assertNotIn(secret, clean)
        self.assertLessEqual(len(error_excerpt('ValueError: ' + 'a'*10000)), 4000)

    def test_dag_status_enriches_failed_tasks_and_keeps_monitoring_without_logs(self):
        tree = ast.parse(Path('api/services/dev_meta.py').read_text())
        node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'get_airflow_dev_dag_status')
        request = Mock(side_effect=[{'state':'failed'}, {'task_instances':[
            {'task_id':'downstream', 'state':'upstream_failed'},
            {'task_id':'insert_to_s3', 'state':'failed', 'try_number':2, 'map_index':3},
        ]}, {'is_paused':False}])
        logs = Mock(return_value=EXAMPLE)
        context = dict(Any=object, _airflow_json_request=request, _airflow_text_request=logs,
                       _extract_airflow_error_excerpt=error_excerpt, explain_airflow_failure=explain_airflow_failure)
        exec(compile(ast.Module(body=[node], type_ignores=[]), 'dev_meta.py', 'exec'), context)
        kwargs = dict(airflow_base_url='https://airflow.example', username='u', password='p', dag_id='example', dag_run_id='manual__date')
        result = context[node.name](**kwargs)
        self.assertEqual(result['dag_run_state'], 'failed')
        tasks = result['failed_tasks']
        self.assertEqual(tasks[0]['error_summary']['code'], 'distribution_column_missing')
        self.assertEqual(tasks[1]['error_summary']['code'], 'upstream_failed')
        logs.assert_called_once()
        self.assertIn('?map_index=3', logs.call_args.kwargs['url'])
        self.assertIn('tab=logs', tasks[0]['log_url'])
        request.side_effect = [{'state':'failed'}, {'task_instances':[{'task_id':'failed', 'state':'failed'}]}, {}]
        logs.return_value = ''
        self.assertEqual(context[node.name](**kwargs)['failed_tasks'][0]['error_summary']['code'], 'log_unavailable')
