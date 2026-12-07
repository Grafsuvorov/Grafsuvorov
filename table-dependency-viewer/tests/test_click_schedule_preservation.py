import ast
import json
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

import test_prototype_review as fixtures
from api.services.dev_meta import preserve_click_schedule


class ClickSchedulePreservationTests(unittest.TestCase):
    def test_existing_cron_wins_over_null_or_recomputed_schedule(self):
        saved = {'dag_schedule_interval': {'PROD': '0 22 * * *', 'DEV': None}}
        for computed in (None, '20 9 * * *'):
            generated = {'dag_schedule_interval': {'PROD': computed, 'DEV': None}, 'attributes': [{'name': 'NEW'}]}
            merged = preserve_click_schedule(generated, saved)
            self.assertEqual(merged['dag_schedule_interval'], saved['dag_schedule_interval'])
            self.assertEqual(merged['attributes'], [{'name': 'NEW'}])
            self.assertEqual(generated['dag_schedule_interval']['PROD'], computed)

    def test_explicit_disabled_schedule_is_preserved_and_new_file_keeps_defaults(self):
        generated = {'dag_schedule_interval': {'PROD': '0 22 * * *', 'DEV': None}}
        self.assertIs(preserve_click_schedule(generated, {}), generated)
        self.assertIsNone(preserve_click_schedule(generated, {'dag_schedule_interval': {'PROD': None}})['dag_schedule_interval']['PROD'])

    def load_handlers(self):
        tree = ast.parse(Path('api/main.py').read_text())
        nodes = [node for node in tree.body if isinstance(node, ast.FunctionDef)
                 and node.name in {'generate_admin_dev_meta', '_existing_click_meta_payload'}]
        for node in nodes:
            node.decorator_list = []
        ns = {'Request': object, 'DevMetaGeneratePayload': object, 'Path': Path, 'datetime': datetime,
              'BASE_DIR': Path('.'), 'CLICK_META_DIR': 'config_files/meta', 'CLICK_META_GIT_ROOT': 'config_files/meta',
              'GITLAB_TOKEN': 'test-token', 'GITLAB_PROJECT': 'etl/project', '_parse_gitlab_project': lambda v: v,
              'DEV_DATABASE_URL': 'dev', 'DATABASE_URL': 'prod',
              '_require_dev_meta_role': lambda _: SimpleNamespace(email='user@example.com', username='user', role='admin'),
              'yaml': SimpleNamespace(safe_load=json.loads, dump=lambda data, **kw: json.dumps(data)),
              'read_dev_meta_file': Mock(side_effect=FileNotFoundError),
              '_prototype_gitlab_file_content': Mock(return_value=json.dumps({'dag_schedule_interval': {'PROD': '0 22 * * *', 'DEV': None}})),
              'preserve_click_schedule': preserve_click_schedule,
              'generate_dev_meta_yaml': Mock(return_value={'file_name': 'dict_stg_table_meta.yaml', 'payload': {
                  'dag_schedule_interval': {'PROD': None, 'DEV': None}, 'attributes': [{'column': 'ID'}]}}),
              'HTTPException': fixtures.SourceLoadWithoutYamlTests.HttpError}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), 'api/main.py', 'exec'), ns)
        return ns

    def test_generate_handler_keeps_git_cron_in_response_and_serialized_content(self):
        ns = self.load_handlers()
        result = ns['generate_admin_dev_meta'](SimpleNamespace(schema_name_gp='dict_stg', object_name='table',
            schema_name_click='dm', greenplum_table_name=None, order_by=['ID'], dag_tags=['DAILY']), None)
        self.assertEqual(result['payload']['dag_schedule_interval']['PROD'], '0 22 * * *')
        self.assertEqual(json.loads(result['content'])['dag_schedule_interval']['PROD'], '0 22 * * *')
        self.assertEqual(ns['_prototype_gitlab_file_content'].call_args.kwargs['ref'], 'develop')
        self.assertEqual(ns['_prototype_gitlab_file_content'].call_args.kwargs['file_path'], 'config_files/meta/dm/dict_stg_table_meta.yaml')
        ns['read_dev_meta_file'].assert_not_called()

    def test_missing_git_file_falls_back_to_prod_file_and_missing_both_is_new(self):
        ns = self.load_handlers()
        ns['_prototype_gitlab_file_content'].return_value = None
        ns['read_dev_meta_file'].side_effect = None
        ns['read_dev_meta_file'].return_value = {'content': json.dumps({'dag_schedule_interval': {'PROD': '@daily'}})}
        self.assertEqual(ns['_existing_click_meta_payload']('dm', 'x.yaml')['dag_schedule_interval']['PROD'], '@daily')
        self.assertEqual(ns['read_dev_meta_file'].call_args.kwargs['root_value'], 'config_files/meta')
        ns['read_dev_meta_file'].side_effect = FileNotFoundError
        self.assertEqual(ns['_existing_click_meta_payload']('dm', 'x.yaml'), {})
