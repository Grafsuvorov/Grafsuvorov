import unittest
from types import SimpleNamespace

import test_prototype_review as fixtures
from api.services import stg_source_loader as loader
from api.services.prototype_source_batch import validate_source_loads, source_dbt_items


def call(table, fields='MANDT,GJAHR,PORT'):
    return ("select tech_etl.etl_source_to_greenplum_new(\n"
            "    v_source_schema_name := 'SAPSR3',\n"
            f"    v_source_table_name := '{table}',\n"
            f"    v_fields_list := '{fields}',\n"
            "    v_target_schema_name := 'STG',\n"
            f"    v_target_table_name := 'RAL_{table}',\n"
            "    v_server_id := '1',\n"
            "    v_distribution_field := 'RN',\n"
            "    v_pk := '\"MANDT\" || \"GJAHR\" || \"PORT\"'\n"
            ");")


class SourceLoaderOutputTests(unittest.TestCase):
    def test_parser_excludes_next_table_notices_even_in_one_multiline_notice(self):
        notices = ["NOTICE: ALL FIELDS WRONG", "NOTICE: QUERY CREATE WITH FIELDS:\n" + call('ZAL_RESIDUES')
                   + "\nNOTICE: Status: Starting loading\nNOTICE: v_source_table_name: ZAL_LOADING\n"
                   + "NOTICE: QUERY CREATE WITH FIELDS:\n" + call('ZAL_LOADING', 'OTHER')]
        for table, fields in [('ZAL_RESIDUES', 'MANDT,GJAHR,PORT'), ('ZAL_LOADING', 'OTHER')]:
            with self.subTest(table=table):
                result = loader._parse_output(notices, 'stg', f'RAL_{table}')
                self.assertEqual(result['recreate_sql'], call(table, fields))
                self.assertEqual(result['fields'], fields)
                self.assertNotIn('NOTICE:', result['recreate_sql'])
        self.assertEqual(loader.canonical_source_load_sql('\n'.join(notices), 'stg', 'RAL_UNKNOWN'), '')

    def test_loader_call_bounds_allow_parentheses_semicolons_and_escaped_quotes_in_values(self):
        sql = call('ZAL_RESIDUES', "A,B)C;D''E")
        self.assertEqual(loader.canonical_source_load_sql(sql + '\nNOTICE: garbage; select 1;'), sql)
        self.assertEqual(loader.canonical_source_load_sql(sql[:-2]), '')

    def test_notices_from_pooled_connection_are_cleared_before_current_execution(self):
        old = 'NOTICE: QUERY CREATE WITH FIELDS: ' + call('ZAL_LOADING')
        emitted = ['NOTICE: ALL FIELDS MANDT', 'NOTICE: QUERY CREATE WITH FIELDS: ' + call('ZAL_RESIDUES')]
        def execute(query, args):
            self.assertEqual(raw.notices, [])
            raw.notices.extend(emitted)
        cursor = SimpleNamespace(execute=execute, close=lambda: None)
        raw = SimpleNamespace(cursor=lambda: cursor, notices=[old], commit=lambda: None, close=lambda: None)
        class Engine:
            def connect(self): return self
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def execute(self, *args):
                return SimpleNamespace(mappings=lambda: SimpleNamespace(first=lambda: {'server_id': 1},
                    all=lambda: [{'table_name':'RAL_ZAL_RESIDUES','column_name':'MANDT','ordinal_position':1},
                                 {'table_name':'RAL_ZAL_RESIDUES','column_name':'OLD_FIELD','ordinal_position':2}]))
            def raw_connection(self): return raw
        result = loader.run_source_loader(Engine(), dict(source_schema='SAPSR3', source_table='ZAL_RESIDUES',
            target_schema='stg', target_table='RAL_ZAL_RESIDUES', primary_key='MANDT', server_id=1, fields='ALL'))
        self.assertEqual(result['recreate_sql'], call('ZAL_RESIDUES'))
        self.assertEqual(result['notices'], emitted)
        self.assertEqual(result['change_snapshot'], {'existed':True,'fields':['MANDT','OLD_FIELD']})

    def test_clean_yaml_removes_only_form_fields_and_keeps_etl_identity_and_links(self):
        base = 'table_id: 501\nentity_id: 34\nentity_name: DAILY\ntable_name: RAL_ZAL_RESIDUES\nsource_id: 1\nsource_type: ORACLE\nsql_query_recreate_init: meta/DAILY/stg/ral_zal_residues/recreate.sql\n'
        extra = 'source_schema_name: SAPSR3\nsource_table_name: ZAL_RESIDUES\nfields: MANDT,GJAHR,PORT,\n  LONG_WRAPPED_FIELD\nprimary_key: MANDT, GJAHR, PORT\ndistribution_field: RN\n'
        cleaned = loader.clean_source_load_yaml(base + extra + 'depends_on:\n  raw_ext:\n  - RAL_ZAL_RESIDUES_READ\n')
        self.assertEqual(cleaned, base + 'depends_on:\n  raw_ext:\n  - RAL_ZAL_RESIDUES_READ\n')
        self.assertEqual(loader.clean_source_load_yaml(cleaned), cleaned)
        restored, origin = loader.source_loader_metadata({}, call('ZAL_RESIDUES'))
        self.assertEqual(origin, 'sql')
        self.assertEqual(restored['fields'], 'MANDT,GJAHR,PORT')
        self.assertEqual(restored['source_table_name'], 'ZAL_RESIDUES')

    def test_both_modes_clean_old_drafts_before_issue_and_dbt_publication(self):
        for mode in ('khd', 'ohd'):
            value = dict(mode=mode, target_schema='stg', target_table='RAL_ZAL_RESIDUES',
                         primary_key='MANDT', entity_name='DAILY', yaml_content='table_name: RAL_ZAL_RESIDUES',
                         recreate_sql=call('ZAL_RESIDUES') + '\nNOTICE: Status: next\n' + call('ZAL_LOADING'))
            validate_source_loads([value], mode=mode, review_items=[])
            self.assertEqual(value['recreate_sql'], call('ZAL_RESIDUES'))
            self.assertEqual(source_dbt_items([value])[0]['source_load_sql'], call('ZAL_RESIDUES'))
            value['recreate_sql'] = call('ZAL_LOADING')
            with self.assertRaisesRegex(ValueError, 'не найден вызов функции'):
                validate_source_loads([value], mode=mode, review_items=[])
