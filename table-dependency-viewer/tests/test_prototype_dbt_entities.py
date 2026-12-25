import unittest
from dataclasses import fields
from types import SimpleNamespace
from unittest.mock import Mock

import test_prototype_review as fixtures
from api.services.prototype_dbt_entities import DbtEntityLookup, source_delivery_groups, placeholder_scripts
from api.services.prototype_review_issue_delivery import PrototypeIssueDeliveryDependencies, deliver_prototype_issue
from api.services.prototype_review_issue_workflow import create_prototype_review_issue
from api.services.prototype_source_batch import source_dbt_items, validate_source_loads
from api.services.prototype_review_dbt import build_registry_yaml
from api.services.stg_source_loader import source_loader_metadata


class DbtEntityMigrationTests(unittest.TestCase):
    def test_placeholder_names_reference_actual_dbt_models(self):
        for schema, table, model in (
            ('dict_stg', 'TR2_/RUSAL/HFM_CODE', 'dict_stg_s_tr2_rusalhfm_code'),
            ('stg', r'TR2_\RUSAL/HFM_CODE', 'stg_s_tr2_rusalhfm_code'),
            ('dm', 'Mixed_Table', 'dm_s_mixed_table'),
        ):
            with self.subTest(schema=schema, table=table):
                scripts = placeholder_scripts(schema, table)
                self.assertEqual(len(scripts), 3)
                self.assertTrue(all(sql == f'SELECT \'dbt\' AS dbt; --см. dbt-модель {model}\n'
                                    for sql in scripts.values()))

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
        self.assertTrue(all(v.startswith('SELECT \'dbt\' AS dbt; --см. dbt-модель ') for v in groups[0][2].values()))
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
            entity_on_dbt=lambda name: True, etl_object_exists=lambda **kw: False, yaml_repo_path=lambda e,s,t: f'meta_info/{e}/{s}/target/meta_data_file.yaml')
        item = dict(target_fqn='stg.SAP_Mixed', entity_name='MOVED', yaml_content='table_id: 51\nentity_id: 2\n',
                    paths=['table.sql'], is_new=True, key_attributes=['ID'])
        result = deliver_prototype_issue(issue_result={'issue_id': 'DWH-123', 'raw': {'id': '2-123'}}, review_items=[item], bundle={'files': []},
            user=SimpleNamespace(email='test@example.com'), dependencies=PrototypeIssueDeliveryDependencies(**params))
        self.assertIsNone(result['meta_error'])
        self.assertEqual(len(saved), 4)
        self.assertIn('table_name: "SAP_Mixed"', saved[0]['content'])
        self.assertIn('entity_name: "MOVED"', saved[0]['content'])
        self.assertTrue(all(row['content'].startswith('SELECT \'dbt\' AS dbt; --см. dbt-модель stg_s_sap_mixed') for row in saved[1:]))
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
            entity_on_dbt=lambda name: name == 'MOVED', etl_object_exists=lambda **kw: False,
            prepare_source_load=lambda **kw: {'MOVED': 'table_id: 1', 'LEGACY': 'table_id: 2'},
            yaml_repo_path=lambda e,s,t: f'meta_info/{e}/{s}/target/meta_data_file.yaml')
        result = deliver_prototype_issue(issue_result={'issue_id': 'DWH-123', 'raw': {'id': '2-123'}},
            review_items=[], bundle={'files': []}, user=SimpleNamespace(email='test@example.com'),
            source_load=[load], dependencies=PrototypeIssueDeliveryDependencies(**params))
        self.assertIsNone(result['meta_error'])
        self.assertEqual(len(saved), 2)
        for kind in ('recreate_sql', 'insert_sql', 'truncate_sql'):
            self.assertTrue(saved[0][kind].startswith('SELECT \'dbt\' AS dbt; --см. dbt-модель '))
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

    def test_new_and_existing_dbt_review_tables_get_etl_placeholders_and_real_dbt_sql(self):
        for is_new in (True, False):
            for exists in (True, False):
                with self.subTest(is_new=is_new, exists=exists):
                    save, publish, mr = Mock(return_value={}), Mock(return_value={}), Mock(return_value={})
                    check = Mock(return_value=exists)
                    params = {f.name: None for f in fields(PrototypeIssueDeliveryDependencies)}
                    params.update(save_file=save, publish_dbt=publish, create_meta_mr=mr,
                        entity_on_dbt=lambda name: True, etl_object_exists=check,
                        yaml_repo_path=lambda e,s,t: f'meta/{e}/{s}/{t}/meta_data_file.yaml')
                    item = dict(target_fqn='dm.TABLE', entity_name='MOVED', is_new=is_new,
                        yaml_content='table_id: 1', paths=['table.sql'])
                    files = [{'path': 'table.sql', 'sql': 'INSERT INTO dm.TABLE SELECT 42;'}]
                    result = deliver_prototype_issue(issue_result={'issue_id': 'DWH-123', 'raw': {'id': '2-123'}},
                        review_items=[item], bundle={'files': files}, user=SimpleNamespace(email='tester'),
                        dependencies=PrototypeIssueDeliveryDependencies(**params))
                    self.assertIsNone(result['meta_error'])
                    self.assertEqual(save.call_count, 4)
                    self.assertEqual(mr.call_count, 1)
                    self.assertEqual(result['meta_branch'], 'feature/DWH-123')
                    check.assert_not_called()
                    self.assertTrue(all(call.kwargs['content'].startswith("SELECT 'dbt' AS dbt;")
                                        for call in save.call_args_list[1:]))
                    self.assertEqual(publish.call_args.kwargs['changed_files'], files)
                    self.assertEqual(publish.call_args.kwargs['review_items'], [item])

    def test_source_etl_updates_existing_and_new_dbt_entities_without_changing_legacy_sql(self):
        for entities in (['EXISTING'], ['EXISTING', 'NEW'], ['EXISTING', 'LEGACY']):
            with self.subTest(entities=entities):
                save, publish, mr = Mock(return_value={}), Mock(return_value={}), Mock(return_value={})
                params = {f.name: None for f in fields(PrototypeIssueDeliveryDependencies)}
                save.return_value = {'branch_name': 'feature/DWH-123'}
                params.update(save_gp_bundle=save, publish_dbt=publish, create_meta_mr=mr,
                    entity_on_dbt=lambda name: name != 'LEGACY',
                    etl_object_exists=lambda **kw: kw['entity_name'] == 'EXISTING',
                    prepare_source_load=lambda **kw: {e: f'entity_name: {e}' for e in entities},
                    yaml_repo_path=lambda e,s,t: f'meta/{e}/{s}/{t}/meta_data_file.yaml')
                load = dict(mode='khd', target_schema='dict_stg', target_table='Mixed',
                    source_schema='SAPSR3', source_table='SRC', primary_key='ID', entity_name=', '.join(entities),
                    yaml_content='table_id: 1', recreate_sql="select tech_etl.etl_source_to_greenplum_new(v_target_table_name := 'Mixed');",
                    insert_sql='INSERT INTO actual_target SELECT 42;', truncate_sql='TRUNCATE actual_target;',
                    _source_server={'server_name': 'oracle_test'})
                result = deliver_prototype_issue(issue_result={'issue_id': 'DWH-123', 'raw': {'id': '2-123'}},
                    review_items=[], bundle={'files': []}, source_load=[load], user=SimpleNamespace(email='tester'),
                    dependencies=PrototypeIssueDeliveryDependencies(**params))
                self.assertIsNone(result['meta_error'])
                self.assertEqual(save.call_count, len(entities))
                for call in save.call_args_list:
                    values = call.kwargs
                    for kind in ('recreate_sql', 'insert_sql', 'truncate_sql'):
                        self.assertEqual(values[kind], load[kind] if values['entity_name'] == 'LEGACY'
                            else 'SELECT \'dbt\' AS dbt; --см. dbt-модель dict_stg_s_mixed\n')
                published_item = publish.call_args.kwargs['review_items'][0]
                self.assertEqual(published_item['entity_names'], entities)
                self.assertEqual(published_item['source_load_sql'], load['recreate_sql'])
                self.assertEqual(mr.call_count, 1)

    def test_existing_primary_entity_and_new_replica_both_get_placeholders(self):
        save, publish = Mock(return_value={}), Mock(return_value={})
        params = {f.name: None for f in fields(PrototypeIssueDeliveryDependencies)}
        params.update(save_file=save, publish_dbt=publish, create_meta_mr=lambda **kw: {},
            entity_on_dbt=lambda name: True, etl_object_exists=lambda **kw: kw['entity_name'] == 'EXISTING',
            yaml_repo_path=lambda e,s,t: f'meta/{e}/{s}/{t}/meta_data_file.yaml')
        item = dict(target_fqn='dm.table', entity_name='EXISTING', yaml_content='table_id: 1',
            replica_yaml_contents={'NEW': 'table_id: 2'})
        result = deliver_prototype_issue(issue_result={'issue_id': 'DWH-123', 'raw': {'id': '2-123'}},
            review_items=[item], bundle={'files': []}, user=SimpleNamespace(email='tester'),
            dependencies=PrototypeIssueDeliveryDependencies(**params))
        self.assertIsNone(result['meta_error'])
        self.assertEqual(save.call_count, 8)
        self.assertEqual({call.kwargs['file_path'].split('/')[1] for call in save.call_args_list}, {'EXISTING', 'NEW'})
        self.assertTrue(all(call.kwargs['content'] == "SELECT 'dbt' AS dbt; --см. dbt-модель dm_s_table\n"
                            for call in save.call_args_list if call.kwargs['file_path'].endswith('.sql')))
        self.assertEqual(publish.call_args.kwargs['review_items'], [item])

    def test_placeholder_cleanup_does_not_require_an_existence_lookup(self):
        save = Mock(return_value={})
        params = {f.name: None for f in fields(PrototypeIssueDeliveryDependencies)}
        params.update(save_file=save, publish_dbt=lambda **kw: {}, create_meta_mr=lambda **kw: {},
            entity_on_dbt=lambda name: True, yaml_repo_path=lambda e,s,t: f'meta/{e}/{s}/{t}/meta_data_file.yaml',
            etl_object_exists=Mock(side_effect=RuntimeError('Git unavailable')))
        result = deliver_prototype_issue(issue_result={'issue_id': 'DWH-123', 'raw': {'id': '2-123'}},
            review_items=[dict(target_fqn='dm.table', entity_name='MOVED', yaml_content='table_id: 1')],
            bundle={'files': []}, user=SimpleNamespace(email='tester'),
            dependencies=PrototypeIssueDeliveryDependencies(**params))
        self.assertIsNone(result['meta_error'])
        self.assertEqual(save.call_count, 4)
        params['etl_object_exists'].assert_not_called()

    def test_existing_sql_is_replaced_and_yaml_identity_and_other_objects_survive(self):
        import sqlite3
        from contextlib import closing
        directory = 'meta/MOVED/dm/table'
        yaml = 'table_id: 51\nentity_id: 2\ndepends_on:\n  dict_raw_ext:\n    - TABLE_READ\n'
        stored = {directory + '/meta_data_file.yaml': yaml,
            directory + '/sql_query_recreate_init.sql': 'CREATE TABLE dm.table (id int);',
            directory + '/sql_query_insert_init.sql': 'INSERT INTO dm.table VALUES (1);',
            directory + '/sql_query_truncate.sql': 'TRUNCATE TABLE dm.table;',
            'meta/OTHER/dm/untouched.sql': 'SELECT original_business_logic();'}
        def save(**kwargs):
            path = kwargs['file_path']
            stored[path] = kwargs['content']
            return {'branch_name': kwargs['branch_name'], 'changed_files': [path]}
        publish = Mock(return_value={})
        params = {f.name: None for f in fields(PrototypeIssueDeliveryDependencies)}
        params.update(save_file=save, publish_dbt=publish, create_meta_mr=lambda **kw: {},
            entity_on_dbt=lambda name: True, etl_object_exists=lambda **kw: True,
            yaml_repo_path=lambda e,s,t: f'meta/{e}/{s}/{t}/meta_data_file.yaml')
        item = dict(target_fqn='dm.table', entity_name='MOVED', yaml_content=yaml, is_new=False)
        original_sql = [{'path':'dm/table.sql','sql':'INSERT INTO dm.table SELECT 42;'}]
        result = deliver_prototype_issue(issue_result={'issue_id':'DWH-123','raw':{'id':'2-123'}},
            review_items=[item], bundle={'files':original_sql}, user=SimpleNamespace(email='tester'),
            dependencies=PrototypeIssueDeliveryDependencies(**params))
        self.assertIsNone(result['meta_error'])
        self.assertEqual(len(stored), 5)
        self.assertEqual(stored['meta/OTHER/dm/untouched.sql'], 'SELECT original_business_logic();')
        saved_yaml = stored[directory + '/meta_data_file.yaml']
        self.assertIn('table_id: 51', saved_yaml)
        self.assertIn('entity_id: 2', saved_yaml)
        self.assertIn('dict_raw_ext:\n    - TABLE_READ', saved_yaml)
        with closing(sqlite3.connect(':memory:')) as conn:
            for filename in ('sql_query_recreate_init.sql', 'sql_query_insert_init.sql', 'sql_query_truncate.sql'):
                sql = stored[directory + '/' + filename]
                self.assertEqual(sql, "SELECT 'dbt' AS dbt; --см. dbt-модель dm_s_table\n")
                cursor = conn.execute(sql)
                self.assertEqual(cursor.fetchone(), ('dbt',))
                self.assertEqual(cursor.description[0][0], 'dbt')
        self.assertEqual(publish.call_args.kwargs['changed_files'], original_sql)

    def test_etl_existence_uses_task_branch_and_only_missing_object_means_new(self):
        import ast
        from pathlib import Path
        tree = ast.parse(Path('api/main.py').read_text())
        node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_prototype_etl_object_exists')
        class MissingObject(ValueError):
            pass
        read = Mock(return_value={'yaml_content': 'table_id: 42'})
        context = dict(read_meta_workspace_branch_gp_bundle=read, MetaWorkspaceObjectNotFoundError=MissingObject,
            ENTITY_META_GIT_REPO='/repo', ENTITY_META_GIT_META_ROOT='meta', META_WORKSPACE_ROOT='/work',
            PROTOTYPE_ETL_BASE_BRANCH='develop')
        exec(compile(ast.Module(body=[node], type_ignores=[]), 'api/main.py', 'exec'), context)
        lookup = context['_prototype_etl_object_exists']
        args = dict(entity_name='MOVED', schema_name='dict_stg', table_name='SAP_Mixed',
            branch_name='feature/DWH-123', author='tester')
        self.assertTrue(lookup(**args))
        self.assertEqual(read.call_args.kwargs['branch_name'], args['branch_name'])
        self.assertEqual(read.call_args.kwargs['base_branch'], 'develop')
        self.assertEqual(read.call_args.kwargs['table_name'], 'SAP_Mixed')
        read.side_effect = MissingObject('not found')
        self.assertFalse(lookup(**args))
        read.side_effect = RuntimeError('fetch failed')
        with self.assertRaisesRegex(RuntimeError, 'fetch failed'):
            lookup(**args)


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
            self.assertIn('source_server_alias: oracle_perptr2db', content)
            self.assertIn('source_schema_name: SAPSR3', content)
            self.assertIn('source_table_name: /RUSAL/LFA1_HIST', content)
            self.assertIn('source_filter: |-\n      "MANDT" = \'700\'\n      and "LIFNR" is not null', content)
            self.assertIn('    - "MANDT"\n    - "LIFNR"\n    - "ENDDA"', content)
            expected_tags = "['dict_stg', 'ENTITY_NAME', 'oracle_perptr2db']" if mode == 'ohd' else '["dict_stg", "ENTITY_NAME", "oracle_perptr2db"]'
            self.assertIn('tags: ' + expected_tags, content)
            self.assertIn('  entity:\n    - ENTITY_NAME', content)
            self.assertIn('check_type: "duplicates"', content)

    def test_jdbc_parameters_restore_from_nested_registry_source(self):
        meta, _ = source_loader_metadata({'source': {'source_schema_name': 'SAPSR3', 'source_table_name': '/RUSAL/LFA1_HIST',
            'source_filter': 'ID > 0', 'source_server_alias': 'oracle_perptr2db'}})
        self.assertEqual(meta['source_filter'], 'ID > 0')
        self.assertEqual(meta['source_table_name'], '/RUSAL/LFA1_HIST')

    def test_source_and_target_keys_and_projection_round_trip_in_both_contours(self):
        import yaml
        for mode in ('khd', 'ohd'):
            for schema in ('stg', 'dict_stg'):
                with self.subTest(mode=mode, schema=schema):
                    load = self.load(mode)
                    load.update(target_schema=schema, primary_key='MANDT, EBELN, EBELP',
                                target_unique_key='EBELN, EBELP', fields='EBELN, EBELP, /BIC/ATTR_01')
                    relation = yaml.safe_load(build_registry_yaml(source_dbt_items([load])[0]))['relation']
                    self.assertEqual(relation['unique_key'], ['EBELN', 'EBELP'])
                    self.assertEqual(relation['source']['source_unique_key'], ['MANDT', 'EBELN', 'EBELP'])
                    self.assertEqual(relation['source']['source_columns'], ['EBELN', 'EBELP', '/BIC/ATTR_01'])
                    metadata, origin = source_loader_metadata(relation)
                    self.assertEqual(metadata['primary_key'], '"MANDT" || "EBELN" || "EBELP"')
                    self.assertEqual(metadata['target_unique_key'], '"EBELN" || "EBELP"')
                    self.assertEqual(metadata['fields'], 'EBELN,EBELP,/BIC/ATTR_01')
                    self.assertEqual(origin, 'yaml')

    def test_all_source_fields_publish_empty_list_and_restore_without_sql_override(self):
        import yaml
        for value in ('ALL', 'all', ' ALL ', ''):
            load = {**self.load('khd'), 'fields': value}
            relation = yaml.safe_load(build_registry_yaml(source_dbt_items([load])[0]))['relation']
            self.assertEqual(relation['source']['source_columns'], [])
            metadata, origin = source_loader_metadata(relation, "SELECT loader(v_fields_list := 'OLD_FIELD');")
            self.assertEqual(metadata['fields'], 'ALL')
            self.assertEqual(origin, 'yaml')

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

    def test_source_names_keep_case_and_special_yaml_values_stay_strings(self):
        load = self.load('khd')
        load.update(source_table='mixed_Table', source_schema='sourceSchema')
        content = build_registry_yaml(source_dbt_items([load])[0])
        self.assertIn('source_schema_name: sourceSchema\n', content)
        self.assertIn('source_table_name: mixed_Table\n', content)
        load.update(source_schema='ON', source_table='table: name\ninjected: true')
        content = build_registry_yaml(source_dbt_items([load])[0])
        self.assertIn('source_schema_name: "ON"', content)
        self.assertIn('source_table_name: "table: name\\ninjected: true"', content)
