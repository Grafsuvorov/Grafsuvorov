import contextlib
import io
import json
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'review_db_activity.sh'
CODE = SCRIPT.read_text().split("<<'PY'\n", 1)[1].rsplit('\nPY', 1)[0]


class ReviewDbActivityTests(unittest.TestCase):
    def diagnose(self, target, matches=None, all_rows=None):
        engine = MagicMock()
        conn = engine.connect.return_value.__enter__.return_value
        def execute(statement, parameters=None):
            result = MagicMock()
            sql = str(statement)
            if 'current_database()' in sql:
                result.mappings.return_value.one.return_value = {'database': 'dwh', 'db_user': 'service', 'server': 'dev', 'version': 'Greenplum'}
            elif 'current_setting' in sql:
                result.mappings.return_value.one.return_value = {'track_activities': 'on', 'track_activity_query_size': '1kB'}
            else:
                result.mappings.return_value.all.return_value = matches if 'ILIKE' in sql else all_rows
            return result
        conn.execute.side_effect = execute
        sqlalchemy = types.ModuleType('sqlalchemy')
        sqlalchemy.create_engine = MagicMock(return_value=engine)
        sqlalchemy.text = lambda value: value
        config = types.ModuleType('api.config')
        config.DEV_DATABASE_URL = 'postgresql://service:TEST_DB_SECRET@dev/dwh'
        output = io.StringIO()
        with patch.dict(sys.modules, {'sqlalchemy': sqlalchemy, 'api.config': config}), patch.object(sys, 'argv', ['debug', target]), contextlib.redirect_stdout(output):
            exec(compile(CODE, str(SCRIPT), 'exec'), {'__name__': '__main__'})
        self.assertNotIn('TEST_DB_SECRET', output.getvalue())
        self.assertIn('default_transaction_read_only=on', sqlalchemy.create_engine.call_args.kwargs['connect_args']['options'])
        engine.dispose.assert_called_once()
        return json.loads(output.getvalue()), conn

    def test_empty_object_search_falls_back_and_finds_commit(self):
        data, _ = self.diagnose('sales_stock_balance_with_forecast', matches=[], all_rows=[{'pid': 77, 'state': 'active', 'query': 'COMMIT', 'waiting_reason': 'none'}])
        self.assertEqual(data['sessions'][0]['query'], 'COMMIT')
        self.assertEqual(data['mode'], 'all_active_and_service_sessions')
        self.assertIn('note', data)

    def test_all_mode_never_filters_by_object_name(self):
        data, conn = self.diagnose('--all', all_rows=[{'pid': 77, 'state': 'idle in transaction', 'query': 'SELECT 1'}])
        self.assertEqual(data['sessions'][0]['state'], 'idle in transaction')
        self.assertFalse(any('ILIKE' in str(call.args[0]) for call in conn.execute.call_args_list))

    def test_matching_query_keeps_its_native_wait_fields(self):
        data, _ = self.diagnose('target', matches=[{'pid': 77, 'wait_event_type': 'IO', 'query': 'INSERT INTO target'}])
        self.assertEqual(data['mode'], 'object_matches')
        self.assertEqual(data['sessions'][0]['wait_event_type'], 'IO')

    def test_hidden_query_text_has_an_explicit_visibility_note(self):
        data, _ = self.diagnose('--all', all_rows=[{'pid': 78, 'query': '<insufficient privilege>'}])
        self.assertIn('visibility_note', data)
