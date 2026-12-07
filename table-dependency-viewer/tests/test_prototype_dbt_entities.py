import unittest
from dataclasses import fields
from types import SimpleNamespace
from unittest.mock import Mock

import test_prototype_review as fixtures
from api.services.prototype_dbt_entities import DbtEntityLookup, source_delivery_groups
from api.services.prototype_review_issue_delivery import PrototypeIssueDeliveryDependencies, deliver_prototype_issue
from api.services.prototype_review_issue_workflow import create_prototype_review_issue
from api.services.prototype_source_batch import source_dbt_items, validate_source_loads
from api.services.prototype_review_dbt import build_registry_yaml
from api.services.stg_source_loader import source_loader_metadata


class DbtEntityMigrationTests(unittest.TestCase):
    def test_flag_lookup_supports_names_or_ids_and_is_cached_per_request(self):
        rows = [{'entity_name': 'MOVED', 'on_dbt': True}, {'entity_id': 2, 'on_dbt': 'f'}]
        queries = []
        class Engine:
            def connect(self): return self
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def execute(self, query):
                queries.append(str(query))
                result = rows if 'dbt_entities_meta' in str(query) else [{'entity_id': 2, 'entity_name': 'LEGACY'}]
                return SimpleNamespace(mappings=lambda: SimpleNamespace(all=lambda: result))
        lookup = DbtEntityLookup(Engine())
        self.assertTrue(lookup(' moved '))
        self.assertFalse(lookup('LEGACY'))
        self.assertFalse(lookup('UNKNOWN'))
        self.assertEqual(len(queries), 2)

    def test_source_entities_do_not_share_real_and_placeholder_sql(self):
        load = dict(target_schema='dict_stg', target_table='TR2_/RUSAL/LFA1_HIST',
                    recreate_sql='select actual_loader();', insert_sql='insert into actual_target select 1;',
                    truncate_sql='truncate actual_target;')
        yamls = {name: f'entity_name: {name}\ntable_id: {i}\ntable_schema: dict_stg\ntable_name: TR2_/RUSAL/LFA1_HIST\n' for i, name in enumerate(('MOVED', 'LEGACY'), 10)}
        groups = source_delivery_groups(load, yamls, lambda e,s,t: f'meta/{e}/{s}/target/meta_data_file.yaml', lambda n: n == 'MOVED')
        self.assertEqual(len(groups), 2)
        self.assertTrue(all(v.startswith('SELECT 1; --см. dbt-модель ') for v in groups[0][2].values()))
        self.assertEqual(groups[1][2]['recreate_sql'], 'select actual_loader();')
        self.assertIn('meta/MOVED/dict_stg/target/sql_query_insert_init.sql', groups[0][1])
        self.assertIn('meta/LEGACY/dict_stg/target/sql_query_insert_init.sql', groups[1][1])
        self.assertIn('table_id: 10', groups[0][1])
        self.assertIn('table_id: 11', groups[1][1])
        unchanged = source_delivery_groups(load, yamls, lambda *a: 'unused', lambda n: False)
        self.assertEqual(len(unchanged), 1)
        self.assertEqual(unchanged[0][1], yamls['MOVED'])
        self.assertEqual(unchanged[0][3], {'LEGACY': yamls['LEGACY']})

    def test_dbt_review_entity_gets_yaml_and_three_placeholders(self):
        saved = []
        params = {f.name: '' for f in fields(PrototypeIssueDeliveryDependencies)}
        params.update(save_file=lambda **kw: saved.append(kw) or {'branch_name': kw['branch_name']},
            create_meta_mr=lambda **kw: {}, publish_dbt=lambda **kw: {}, add_comment=lambda **kw: None,
            entity_on_dbt=lambda name: True, yaml_repo_path=lambda e,s,t: f'meta_info/{e}/{s}/target/meta_data_file.yaml')
        item = dict(target_fqn='stg.SAP_Mixed', entity_name='MOVED', yaml_content='table_id: 51\nentity_id: 2\n',
                    paths=['table.sql'], is_new=True, key_attributes=['ID'])
        result = deliver_prototype_issue(issue_result={'issue_id': 'DWH-123', 'raw': {'id': '2-123'}}, review_items=[item], bundle={'files': []},
            user=SimpleNamespace(email='test@example.com'), dependencies=PrototypeIssueDeliveryDependencies(**params))
        self.assertIsNone(result['meta_error'])
        self.assertEqual(len(saved), 4)
        self.assertIn('table_name: "SAP_Mixed"', saved[0]['content'])
        self.assertIn('entity_name: "MOVED"', saved[0]['content'])
        self.assertTrue(all(row['content'].startswith('SELECT 1; --см. dbt-модель stg.sap_mixed') for row in saved[1:]))
        self.assertEqual({row['file_path'].split('/')[-1] for row in saved[1:]},
                         {'sql_query_recreate_init.sql', 'sql_query_insert_init.sql', 'sql_query_truncate.sql'})

    def test_source_etl_placeholders_do_not_replace_real_dbt_sql(self):
        saved, published = [], []
        load = dict(mode='khd', target_schema='stg', target_table='SAP_Mixed',
            source_schema='SAPSR3', source_table='SOURCE', primary_key='ID', entity_name='MOVED, LEGACY',
            yaml_content='table_id: 1', recreate_sql="select tech_etl.etl_source_to_greenplum_new(v_target_table_name := 'SAP_Mixed');",
            insert_sql='INSERT INTO real_table SELECT 1;', truncate_sql='TRUNCATE real_table;',
            _source_server={'server_name': 'oracle_test'})
        params = {f.name: '' for f in fields(PrototypeIssueDeliveryDependencies)}
        params.update(save_gp_bundle=lambda **kw: saved.append(kw) or {'branch_name': kw['branch_name']},
            create_meta_mr=lambda **kw: {}, publish_dbt=lambda **kw: published.append(kw) or {}, add_comment=lambda **kw: None,
            entity_on_dbt=lambda name: name == 'MOVED',
            prepare_source_load=lambda **kw: {'MOVED': 'table_id: 1', 'LEGACY': 'table_id: 2'},
            yaml_repo_path=lambda e,s,t: f'meta_info/{e}/{s}/target/meta_data_file.yaml')
        result = deliver_prototype_issue(issue_result={'issue_id': 'DWH-123', 'raw': {'id': '2-123'}},
            review_items=[], bundle={'files': []}, user=SimpleNamespace(email='test@example.com'),
            source_load=[load], dependencies=PrototypeIssueDeliveryDependencies(**params))
        self.assertIsNone(result['meta_error'])
        self.assertEqual(len(saved), 2)
        for kind in ('recreate_sql', 'insert_sql', 'truncate_sql'):
            self.assertTrue(saved[0][kind].startswith('SELECT 1; --см. dbt-модель '))
            self.assertEqual(saved[1][kind], load[kind])
        self.assertEqual(published[0]['review_items'][0]['source_load_sql'], load['recreate_sql'])
        self.assertIn('source_type: jdbc', build_registry_yaml(published[0]['review_items'][0]))

    def test_flag_lookup_failure_stops_before_creating_youtrack_issue(self):
        check = Mock(side_effect=RuntimeError('dbt flag database unavailable'))
        create = Mock()
        deps = SimpleNamespace(delivery=SimpleNamespace(entity_on_dbt=check, source_server=None), create_issue=create)
        payload = SimpleNamespace(mode='khd', review_items=[{'entity_name': 'MOVED'}], source_loads=[])
        with self.assertRaisesRegex(RuntimeError, 'dbt flag database'):
            create_prototype_review_issue(payload, None, dependencies=deps)
        create.assert_not_called()


class JdbcSourceRegistryTests(unittest.TestCase):
    def load(self, mode):
        return dict(mode=mode, target_schema='dict_stg', target_table='TR2_/RUSAL/LFA1_HIST',
            source_schema='SAPSR3', source_table='/RUSAL/LFA1_HIST', primary_key='MANDT, LIFNR, ENDDA',
            entity_name='ENTITY_NAME', yaml_content='table_name: TR2_/RUSAL/LFA1_HIST',
            recreate_sql="select tech_etl.etl_source_to_greenplum_new(v_target_table_name := 'TR2_/RUSAL/LFA1_HIST');",
            source_filter='"MANDT" = \'700\'\nand "LIFNR" is not null',
            _source_server={'server_name': 'oracle_perptr2db'})

    def test_full_jdbc_yaml_for_both_modes_keeps_keys_case_and_source_filter(self):
        for mode in ('khd', 'ohd'):
            load = self.load(mode)
            item = source_dbt_items([load])[0]
            content = build_registry_yaml(item)
            self.assertIn('table_name: TR2_/RUSAL/LFA1_HIST', content)
            self.assertIn('distributed_by: \'"RN"\'', content)
            self.assertIn('source_type: jdbc', content)
            self.assertIn('source_server_alias: "oracle_perptr2db"', content)
            self.assertIn('source_schema_name: "SAPSR3"', content)
            self.assertIn('source_table_name: "/RUSAL/LFA1_HIST"', content)
            self.assertIn('source_filter: |-\n      "MANDT" = \'700\'\n      and "LIFNR" is not null', content)
            self.assertIn('    - "MANDT"\n    - "LIFNR"\n    - "ENDDA"', content)
            expected_tags = '["dict_stg", "ENTITY_NAME"' + (', "oracle_perptr2db"]' if mode == 'ohd' else ']')
            self.assertIn('tags: ' + expected_tags, content)
            self.assertIn('  entity:\n    - ENTITY_NAME', content)
            self.assertIn('check_type: "duplicates"', content)

    def test_jdbc_parameters_restore_from_nested_registry_source(self):
        meta, _ = source_loader_metadata({'source': {'source_schema_name': 'SAPSR3', 'source_table_name': '/RUSAL/LFA1_HIST',
            'source_filter': 'ID > 0', 'source_server_alias': 'oracle_perptr2db'}})
        self.assertEqual(meta['source_filter'], 'ID > 0')
        self.assertEqual(meta['source_table_name'], '/RUSAL/LFA1_HIST')

    def test_registry_only_source_resolves_server_id_without_a_sql_model(self):
        from api.services.stg_source_loader import restore_source_server_id
        class Engine:
            def connect(self): return self
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def execute(self, query):
                return SimpleNamespace(mappings=lambda: SimpleNamespace(all=lambda: [
                    {'server_id': 3, 'server_name': 'oracle_perptr2db'},
                    {'server_id': 4, 'server_name': 'different'}]))
        metadata, _ = source_loader_metadata({'source': {'source_type': 'jdbc', 'source_server_alias': 'oracle_perptr2db', 'source_table_name': '/RUSAL/LFA1_HIST'}, 'unique_key': ['MANDT']})
        restored = restore_source_server_id(Engine(), metadata)
        self.assertEqual(restored['source_id'], 3)
        self.assertEqual(restored['distribution_field'], 'RN')
        self.assertEqual(restored['unique_key'], ['MANDT'])
        self.assertEqual(restored['source_table_name'], '/RUSAL/LFA1_HIST')

    def test_schema_spelling_and_empty_filter_are_preserved(self):
        load = self.load('khd')
        load.update(target_schema='DICT_STG', source_filter='')
        validate_source_loads([load], mode='khd', review_items=[])
        content = build_registry_yaml(source_dbt_items([load])[0])
        self.assertIn('schema_name: DICT_STG', content)
        self.assertIn('source_filter: ""', content)
