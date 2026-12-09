"""Exercise the catalogue lookup SQL against colliding identifier spellings."""
import sqlite3
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import test_prototype_review as fixtures
from api.services import prototype_review


class ReviewTableCaseTests(unittest.TestCase):
    def run_checks(self, requested, relations):
        catalog = sqlite3.connect(':memory:')
        catalog.row_factory = sqlite3.Row
        catalog.execute("ATTACH DATABASE ':memory:' AS pg_catalog")
        catalog.execute('CREATE TABLE pg_catalog.pg_namespace (oid INTEGER, nspname TEXT)')
        catalog.execute('CREATE TABLE pg_catalog.pg_class (oid INTEGER, relnamespace INTEGER, relname TEXT, relkind TEXT)')
        for index, (schema, table) in enumerate(relations, 1):
            catalog.execute('INSERT INTO pg_catalog.pg_namespace VALUES (?, ?)', (index, schema))
            catalog.execute('INSERT INTO pg_catalog.pg_class VALUES (?, ?, ?, ?)', (index, index, table, 'r'))
        queries, resolved = [], []
        class Connection:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def execute(self, query, params=None):
                sql = str(query)
                queries.append(sql)
                if 'pg_get_table_distributedby' in sql:
                    resolved.append(params)
                    return SimpleNamespace(scalar=lambda: 'DISTRIBUTED BY (id)')
                if 'pg_catalog.pg_class' in sql:
                    row = catalog.execute(sql, params).fetchone()
                    return SimpleNamespace(mappings=lambda: SimpleNamespace(first=lambda: dict(row) if row else None))
                return SimpleNamespace(scalar=lambda: 1 if 'GROUP BY' in sql else 5)
        engine = SimpleNamespace(connect=lambda: Connection(), dispose=lambda: catalog.close())
        with patch.object(prototype_review, 'create_engine', return_value=engine):
            result = prototype_review.query_dev_table_checks(
                dev_database_url='dev-fixture', target_fqn=requested, key_attributes=['id'])
        return result, queries, resolved

    def assert_target(self, requested, relations, expected_schema, expected_table):
        result, queries, resolved = self.run_checks(requested, relations)
        expected = f'"{expected_schema}"."{expected_table}"'
        self.assertIn(f'FROM {expected}', queries[-1])
        self.assertIn(f'FROM {expected}', queries[-2])
        self.assertEqual(resolved, [{'schema_name': expected_schema, 'table_name': expected_table}])
        self.assertEqual(result, {'row_count': 5, 'duplicate_groups': 1, 'distributed_by': 'id'})

    def test_lowercase_table_wins_over_uppercase_catalogue_neighbour(self):
        self.assert_target('dict_ods.hfm_code', [('dict_ods', 'HFM_CODE'), ('dict_ods', 'hfm_code')],
                           'dict_ods', 'hfm_code')

    def test_exact_schema_wins_over_different_case_schema(self):
        self.assert_target('dict_ods.hfm_code', [('DICT_ODS', 'hfm_code'), ('dict_ods', 'hfm_code')],
                           'dict_ods', 'hfm_code')

    def test_explicit_mixed_case_table_is_preserved(self):
        self.assert_target('dict_ods."Mixed_Table"', [('dict_ods', 'MIXED_TABLE'), ('dict_ods', 'Mixed_Table'),
                           ('dict_ods', 'mixed_table')], 'dict_ods', 'Mixed_Table')

    def test_case_insensitive_fallback_uses_real_catalogue_name(self):
        self.assert_target('dict_ods.tr2_/rusal/hfm_code', [('dict_ods', 'TR2_/RUSAL/HFM_CODE')],
                           'dict_ods', 'TR2_/RUSAL/HFM_CODE')

    def test_missing_table_still_reports_missing_object(self):
        with self.assertRaisesRegex(ValueError, 'не найден в DEV'):
            self.run_checks('dict_ods.missing', [('dict_ods', 'other')])
