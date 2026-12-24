"""Verify copy launch, monitoring and window cancellation use the new Airflow."""
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock


class DevCopyAirflowTests(unittest.TestCase):
    def handlers(self, current_url='https://click-airflow.example'):
        tree = ast.parse(Path('api/main.py').read_text())
        names = {
            'DEV_COPY_DAG_ID', 'DEV_COPY_AIRFLOW_BASE_URL', 'DEV_COPY_AIRFLOW_USERNAME', 'DEV_COPY_AIRFLOW_PASSWORD',
            'DEV_COPY_SCHEMA_SYNC_AIRFLOW_BASE_URL', 'DEV_COPY_SCHEMA_SYNC_AIRFLOW_USERNAME', 'DEV_COPY_SCHEMA_SYNC_AIRFLOW_PASSWORD',
        }
        functions = {'run_admin_dev_copy_dag', 'get_admin_dev_copy_dag_status', 'get_admin_dev_copy_status',
                     'run_admin_dev_copy_schema_sync_dag', 'get_admin_dev_copy_schema_sync_dag_status'}
        nodes = []
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in names for t in node.targets):
                nodes.append(node)
            if isinstance(node, ast.FunctionDef) and node.name in functions:
                node.decorator_list = []
                nodes.append(node)
        context = dict(AIRFLOW_DEV_BASE_URL=current_url, AIRFLOW_DEV_USERNAME='current-user', AIRFLOW_DEV_PASSWORD='current-password',
            AIRFLOW_DEV_OLD_BASE_URL='https://old-airflow.example', AIRFLOW_DEV_OLD_USERNAME='old-user', AIRFLOW_DEV_OLD_PASSWORD='old-password',
            DEV_COPY_SCHEMA_SYNC_DAG_ID='information_schema_sync',
            Request=object, DevCopyDagPayload=object, DevCopyDagStatusPayload=object,
            DevCopySchemaSyncPayload=object, DevCopySchemaSyncDagStatusPayload=object,
            _require_authenticated=lambda _: SimpleNamespace(email='analyst@example.com'),
            _assert_dev_copy_window=lambda: None, _assert_dev_copy_target_schema_allowed=lambda _: None,
            _get_dev_copy_window_status=lambda: {'allowed': True}, _dev_copy_author=lambda user: user.email,
            trigger_airflow_parametrized_dag=Mock(return_value={'response': {'dag_run_id': 'run-1'}}),
            get_airflow_dev_dag_status=Mock(return_value={'dag_run_state': 'running'}),
            stop_airflow_dag_run=Mock(), _watch_airflow_completion=Mock(), HTTPException=RuntimeError)
        exec(compile(ast.Module(body=nodes, type_ignores=[]), 'api/main.py', 'exec'), context)
        return context

    def assert_current(self, kwargs):
        self.assertEqual(kwargs['airflow_base_url'], 'https://click-airflow.example')
        self.assertEqual(kwargs['username'], 'current-user')
        self.assertEqual(kwargs['password'], 'current-password')
        self.assertEqual(kwargs['dag_id'], 'load_from_prod_to_dev')

    def test_existing_copy_dag_launch_and_completion_watcher_use_clickhouse_airflow(self):
        h = self.handlers()
        payload = SimpleNamespace(source_table_schema='dm', source_table_name='source',
                                  target_table_schema='dm', target_table_name='target', where='id > 0')
        h['run_admin_dev_copy_dag'](payload, None)
        kwargs = h['trigger_airflow_parametrized_dag'].call_args.kwargs
        self.assert_current(kwargs)
        self.assertEqual(kwargs['conf']['author'], 'analyst@example.com')
        self.assertEqual(kwargs['conf']['target_table_name'], 'target')
        watch = h['_watch_airflow_completion'].call_args.kwargs
        self.assertEqual(watch['airflow_base_url'], kwargs['airflow_base_url'])
        self.assertEqual(watch['airflow_username'], kwargs['username'])
        self.assertEqual(watch['airflow_password'], kwargs['password'])

    def test_stable_request_id_reuses_run_without_duplicate_notification_watcher(self):
        h = self.handlers()
        h['trigger_airflow_parametrized_dag'].return_value = {
            'response': {'dag_run_id': 'stable-run'}, 'reused': True,
        }
        payload = SimpleNamespace(source_table_schema='dm', source_table_name='a',
                                  target_table_schema='dm', target_table_name='a', where='',
                                  request_id='ad9637e8-31f0-42f0-b688-d08f80c3014b')
        h['run_admin_dev_copy_dag'](payload, None)
        self.assertEqual(h['trigger_airflow_parametrized_dag'].call_args.kwargs['dag_run_id'],
                         'dev_copy__' + payload.request_id)
        h['_watch_airflow_completion'].assert_not_called()

    def test_copy_status_and_out_of_window_stop_use_same_current_airflow(self):
        h = self.handlers()
        h['_get_dev_copy_window_status'] = lambda: {'allowed': False, 'allowed_from': '08:00', 'allowed_to': '21:00'}
        h['get_admin_dev_copy_dag_status'](SimpleNamespace(dag_run_id='run-1', auto_unpaused=False), None)
        self.assertEqual(h['get_airflow_dev_dag_status'].call_count, 2)
        for call in h['get_airflow_dev_dag_status'].call_args_list:
            self.assert_current(call.kwargs)
        self.assert_current(h['stop_airflow_dag_run'].call_args.kwargs)

    def test_copy_status_reports_new_host_and_keeps_separate_sync_host(self):
        result = self.handlers()['get_admin_dev_copy_status'](None)
        self.assertEqual(result['airflow']['base_url'], 'https://click-airflow.example')
        self.assertEqual(result['schema_sync']['base_url'], 'https://old-airflow.example')

    def test_missing_current_airflow_does_not_fall_back_to_old_copy_server(self):
        h = self.handlers(current_url='')
        self.assertFalse(h['get_admin_dev_copy_status'](None)['airflow']['configured'])

    def test_schema_sync_launch_and_poll_keep_their_existing_connection(self):
        h = self.handlers()
        h['run_admin_dev_copy_schema_sync_dag'](SimpleNamespace(run_mode='all'), None)
        h['get_admin_dev_copy_schema_sync_dag_status'](SimpleNamespace(dag_run_id='run-1', auto_unpaused=False), None)
        for mock in (h['trigger_airflow_parametrized_dag'], h['get_airflow_dev_dag_status']):
            kwargs = mock.call_args.kwargs
            self.assertEqual(kwargs['airflow_base_url'], 'https://old-airflow.example')
            self.assertEqual(kwargs['username'], 'old-user')
            self.assertEqual(kwargs['password'], 'old-password')
            self.assertEqual(kwargs['dag_id'], 'information_schema_sync')
