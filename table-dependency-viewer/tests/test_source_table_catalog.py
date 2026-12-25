import unittest
from unittest.mock import MagicMock
import test_prototype_review
from api.services.stg_source_loader import list_target_tables


class SourceTableCatalogTests(unittest.TestCase):
    def test_catalog_preserves_case_and_key_order_and_omits_technical_fields(self):
        rows = [{"table_name": "s1c_Mixed", "column_name": name, "ordinal_position": pos,
                 "primary_key_positions": [2, 1]} for pos, name in enumerate(["ID", "/BIC/KEY", "RN", "DTTM_UPDATED", "dttm_inserted", "Job_Name", "DELETED_FLAG", "IS_ACTUAL"], 1)]
        rows.append({"table_name": "TechOnly", "column_name": "DTTM_UPDATED", "ordinal_position": 1, "primary_key_positions": None})
        engine = MagicMock()
        conn = engine.connect.return_value.__enter__.return_value
        conn.execute.return_value.mappings.return_value.all.return_value = rows
        result = list_target_tables(engine, "stg")
        self.assertEqual(result[0], {"table_name": "s1c_Mixed", "fields": "ID,/BIC/KEY", "primary_key": '"/BIC/KEY" || "ID"'})
        self.assertEqual(result[1]["table_name"], "TechOnly")
        self.assertEqual(result[1]["fields"], "")
        statement, params = conn.execute.call_args.args
        self.assertIn("pg_catalog.pg_attribute", str(statement))
        self.assertNotIn("pg_total_relation_size", str(statement))
        self.assertEqual(params, {"schema_name": "stg", "table_name": None})

    def test_single_target_lookup_is_bound_and_does_not_read_whole_schema(self):
        engine = MagicMock()
        conn = engine.connect.return_value.__enter__.return_value
        conn.execute.return_value.mappings.return_value.all.return_value = []
        self.assertEqual(list_target_tables(engine, "STG", '"BIP_/BIC/NAME"'), [])
        self.assertEqual(conn.execute.call_args.args[1], {"schema_name": "stg", "table_name": "BIP_/BIC/NAME"})

    def test_invalid_schema_does_not_query_database(self):
        engine = MagicMock()
        with self.assertRaises(ValueError):
            list_target_tables(engine, "public")
        engine.connect.assert_not_called()

class SourceProjectionTests(unittest.TestCase):
    def test_yaml_projection_wins_over_saved_sql(self):
        from api.services.stg_source_loader import source_loader_metadata
        for key, value in [('fields', 'ID,SOURCE'), ('fields_list', ['ID', 'SOURCE'])]:
            metadata, origin = source_loader_metadata({key: value, 'primary_key': 'ID'},
                "SELECT loader(v_fields_list := 'ID,DEV_ONLY', v_pk := 'WRONG');")
            self.assertEqual(metadata['fields'], 'ID,SOURCE')
            self.assertEqual(metadata['primary_key'], 'ID')
            self.assertEqual(origin, 'yaml')

    def test_legacy_sql_and_missing_projection_are_explicit(self):
        from api.services.stg_source_loader import source_loader_metadata
        self.assertEqual(source_loader_metadata({}, "SELECT loader(v_fields_list := 'ID,SOURCE');"),
                         ({'fields': 'ID,SOURCE'}, 'sql'))
        self.assertEqual(source_loader_metadata({}), ({'fields': 'ALL'}, 'unspecified'))


class SourceTableDetailsTests(unittest.TestCase):
    def fixture(self, *, moved=True, entity='DAILY', tables=None, schema='stg'):
        import ast
        import json
        from contextlib import contextmanager
        from pathlib import Path
        from types import SimpleNamespace
        from unittest.mock import Mock
        node = next(n for n in ast.parse(Path('api/main.py').read_text()).body
                    if isinstance(n, ast.FunctionDef) and n.name == 'get_admin_prototype_source_table_details')
        prod, dev = MagicMock(), MagicMock()
        prod.connect.return_value.__enter__.return_value.execute.return_value.mappings.return_value.all.return_value = (
            [{'entity_id': 6, 'entity_name': entity}] if entity else [])
        dev.connect.return_value.__enter__.return_value.execute.return_value.mappings.return_value.all.return_value = [
            {'server_id': 29, 'server_name': 'dbt_oracle'}]
        @contextmanager
        def source_engine(mode):
            yield dev
        namespace = {'__package__': 'api', 'Request': object,
            '_require_authenticated': lambda _: SimpleNamespace(email='user@example.com'),
            '_prototype_source_engine': source_engine, 'engine': prod, '_gitlab_json_request': Mock(return_value=[]),
            'list_target_tables': Mock(return_value=tables if tables is not None else [
                {'table_name': 'Existing', 'fields': 'Id,/BIC/KEY,Value', 'primary_key': 'DEV_ONLY'}]),
            'DbtEntityLookup': Mock(return_value=lambda name: moved),
            'source_load_entity_names': lambda value: str(value).split(','),
            'text': lambda sql: sql, 'DBT_GITLAB_TOKEN': 'khd-dbt-token',
            'DBT_GITLAB_PROJECT': 'khd/dbt', 'DBT_GITLAB_TARGET_BRANCH': 'release',
            'TABLE_TABLES_META': 'tables_meta', 'TABLE_ENTITIES_META': 'entities_meta',
            '_parse_gitlab_project': lambda value: value,
            'read_meta_workspace_branch_gp_bundle': Mock(return_value={
                'yaml_content': json.dumps({'fields_list': ['OLD_FIELD'], 'key_attributes': ['ETL_KEY'],
                    'source_schema_name': 'OLD_SCHEMA', 'source_table_name': 'OLD_SOURCE', 'source_id': 99}),
                'recreate_sql': "SELECT loader(v_fields_list := 'OLD_FIELD');"}),
            'yaml': SimpleNamespace(safe_load=lambda value: json.loads(value or '{}')),
            'ohd_settings': lambda: {'project': 'ohd/dbt', 'token': 'ohd-token', 'api_url': 'https://ohd.example/api/v4', 'ssl_verify': False},
            'HTTPException': test_prototype_review.SourceLoadWithoutYamlTests.HttpError,
            'MetaWorkspaceObjectNotFoundError': KeyError,
            '_prototype_gitlab_file_content': Mock(return_value=json.dumps({'relation': {
                'schema_name': schema, 'table_name': 'Existing', 'entity': ['DAILY'],
                'unique_key': ['Id', '/BIC/KEY'], 'fields': 'YAML_OLD_FIELD', 'distributed_by': '\"RN\"',
                'source': {'source_type': 'jdbc', 'source_server_alias': 'dbt_oracle',
                    'source_schema_name': 'SAPSR3', 'source_table_name': '/RUSAL/SOURCE',
                    'source_unique_key': ['MANDT', 'Id'], 'source_columns': ['Id', 'SOURCE_ONLY'],
                    'source_filter': '\"MANDT\" = \'700\''}}})),
        }
        namespace.update({key: 'fixture' for key in ['ENTITY_META_GIT_REPO','ENTITY_META_GIT_META_ROOT','META_WORKSPACE_ROOT','PROTOTYPE_ETL_BASE_BRANCH']})
        exec(compile(ast.Module(body=[node], type_ignores=[]), 'api/main.py', 'exec'), namespace)
        return namespace, namespace[node.name], prod, dev

    def test_migrated_khd_uses_dbt_source_settings_in_both_schemas(self):
        for schema in ('stg', 'dict_stg'):
            with self.subTest(schema=schema):
                ns, lookup, prod, dev = self.fixture(schema=schema)
                result = lookup(schema, 'existing', None)
                self.assertEqual(result['metadata_source'], 'dbt')
                self.assertEqual(result['fields_source'], 'yaml')
                self.assertEqual(result['fields'], 'Id,SOURCE_ONLY')
                self.assertEqual(result['metadata']['fields'], result['fields'])
                self.assertEqual(result['metadata']['source_schema_name'], 'SAPSR3')
                self.assertEqual(result['metadata']['source_table_name'], '/RUSAL/SOURCE')
                self.assertEqual(result['metadata']['source_filter'], '\"MANDT\" = \'700\'')
                self.assertEqual(result['metadata']['source_id'], 29)
                self.assertEqual(result['metadata']['unique_key'], ['Id', '/BIC/KEY'])
                self.assertEqual(result['metadata']['distribution_field'], 'RN')
                ns['read_meta_workspace_branch_gp_bundle'].assert_not_called()
                ns['_prototype_gitlab_file_content'].assert_called_once_with(project='khd/dbt', token='khd-dbt-token',
                    ref='release', file_path=f'dbt_greenplum_elt/models_metadata/{schema}/{schema}.existing.yml')

    def test_legacy_entity_uses_etl_settings_but_fields_from_dev(self):
        ns, lookup, _, _ = self.fixture(moved=False)
        result = lookup('stg', 'existing', None)
        self.assertEqual(result['metadata_source'], 'etl')
        self.assertEqual(result['fields'], 'Id,/BIC/KEY,Value')
        self.assertEqual(result['metadata']['key_attributes'], ['ETL_KEY'])
        self.assertEqual(result['metadata']['source_schema_name'], 'OLD_SCHEMA')
        self.assertEqual(result['metadata']['source_id'], 99)
        ns['_prototype_gitlab_file_content'].assert_not_called()
        ns['read_meta_workspace_branch_gp_bundle'].assert_called_once()

    def test_ohd_never_reads_khd_metadata_and_uses_ohd_dbt_project(self):
        for schema in ('stg', 'dict_stg'):
            ns, lookup, prod, _ = self.fixture(schema=schema)
            result = lookup(schema, 'existing', None, mode='ohd')
            self.assertEqual(result['fields_source'], 'yaml')
            self.assertEqual(result['metadata_source'], 'dbt')
            self.assertEqual(result['entity_name'], 'DAILY')
            self.assertEqual(result['fields'], 'Id,SOURCE_ONLY')
            self.assertEqual(result['metadata']['source_id'], 29)
            prod.connect.assert_not_called()
            ns['DbtEntityLookup'].assert_not_called()
            ns['read_meta_workspace_branch_gp_bundle'].assert_not_called()
            ns['_prototype_gitlab_file_content'].assert_called_once_with(project='ohd/dbt', token='ohd-token', ref='main',
                file_path=f'dbt_greenplum_elt/models_metadata/{schema}/{schema}.existing.yml',
                api_url='https://ohd.example/api/v4', ssl_verify=False)

    def test_registry_entity_can_identify_migrated_table_missing_from_etl_meta(self):
        ns, lookup, _, _ = self.fixture(entity=None)
        result = lookup('stg', 'existing', None)
        self.assertTrue(result['found'])
        self.assertEqual(result['entity_name'], 'DAILY')

    def test_autofill_reads_entity_directory_and_reference_in_both_contours(self):
        for mode in ('khd','ohd'):
            ns,lookup,prod,_=self.fixture()
            path='dbt_greenplum_elt/models_metadata/stg/DAILY/stg.existing.yml'
            content=ns['_prototype_gitlab_file_content'].return_value
            ns['_prototype_gitlab_file_content'].side_effect=lambda *,file_path,**kw: content if file_path==path else None
            ns['_gitlab_json_request'].return_value=[{'type':'blob','path':path}]
            result=lookup('stg','Existing',None,mode=mode)
            self.assertEqual(result['entity_name'],'DAILY')
            self.assertEqual(result['metadata_source'],'dbt')
            self.assertEqual(result['fields'],'Id,SOURCE_ONLY')
            if mode=='ohd':prod.connect.assert_not_called()
        self.assertEqual(result['metadata_source'], 'dbt')
        ns['read_meta_workspace_branch_gp_bundle'].assert_not_called()

    def test_legacy_schedule_cannot_hide_a_migrated_entity_for_the_same_table(self):
        ns, lookup, prod, _ = self.fixture()
        prod.connect.return_value.__enter__.return_value.execute.return_value.mappings.return_value.all.return_value = [
            {'entity_id': 9, 'entity_name': 'LEGACY'}, {'entity_id': 6, 'entity_name': 'DAILY'}]
        ns['DbtEntityLookup'].return_value = lambda name: name == 'DAILY'
        result = lookup('stg', 'existing', None)
        self.assertEqual(result['metadata_source'], 'dbt')
        self.assertEqual(result['entity_id'], 6)
        ns['read_meta_workspace_branch_gp_bundle'].assert_not_called()

    def test_new_ohd_target_without_registry_stays_available_for_manual_configuration(self):
        ns, lookup, _, _ = self.fixture(tables=[])
        ns['_prototype_gitlab_file_content'].return_value = None
        result = lookup('stg', 'NewTable', None, mode='ohd')
        self.assertFalse(result['found'])
        self.assertEqual(result['fields'], 'ALL')
        self.assertEqual(result['metadata_source'], 'none')

    def test_missing_dev_table_restores_saved_dbt_source_projection(self):
        ns, lookup, _, _ = self.fixture(tables=[])
        result = lookup('stg', 'Existing', None)
        self.assertTrue(result['found'])
        self.assertEqual(result['fields'], 'Id,SOURCE_ONLY')
        self.assertEqual(result['fields_source'], 'yaml')
        self.assertEqual(result['metadata']['unique_key'], ['Id', '/BIC/KEY'])

    def test_dbt_all_fields_and_both_keys_do_not_depend_on_physical_dev_columns(self):
        import json
        for mode in ('khd', 'ohd'):
            for projection in ([], None, 'missing'):
                ns, lookup, _, _ = self.fixture(tables=[{'table_name': 'Existing', 'fields': ''}])
                registry = json.loads(ns['_prototype_gitlab_file_content'].return_value)
                relation = registry['relation']
                relation.pop('fields')
                if projection == 'missing':
                    relation['source'].pop('source_columns')
                else:
                    relation['source']['source_columns'] = projection
                ns['_prototype_gitlab_file_content'].return_value = json.dumps(registry)
                result = lookup('stg', 'Existing', None, mode=mode)
                self.assertEqual(result['fields'], 'ALL')
                self.assertEqual(result['metadata']['primary_key'], '"MANDT" || "Id"')
                self.assertEqual(result['metadata']['target_unique_key'], '"Id" || "/BIC/KEY"')
                ns['read_meta_workspace_branch_gp_bundle'].assert_not_called()

    def test_migrated_missing_registry_or_token_never_falls_back_to_etl(self):
        for missing in ('registry', 'token', 'wrong_object', 'git_error'):
            ns, lookup, _, _ = self.fixture()
            if missing == 'token': ns['DBT_GITLAB_TOKEN'] = ''
            if missing == 'registry': ns['_prototype_gitlab_file_content'].return_value = None
            if missing == 'wrong_object': ns['_prototype_gitlab_file_content'].return_value = '{"relation":{"schema_name":"stg","table_name":"Other"}}'
            if missing == 'git_error': ns['_prototype_gitlab_file_content'].side_effect = ValueError('GitLab недоступен')
            with self.subTest(missing=missing), self.assertRaises(test_prototype_review.SourceLoadWithoutYamlTests.HttpError) as error:
                lookup('stg', 'existing', None)
            self.assertEqual(error.exception.status_code, 400)
            ns['read_meta_workspace_branch_gp_bundle'].assert_not_called()

    def test_exact_physical_spelling_wins_and_system_only_table_is_not_all(self):
        ns, lookup, _, _ = self.fixture(moved=False, tables=[
            {'table_name': 'EXISTING', 'fields': 'Wrong'}, {'table_name': 'Existing', 'fields': 'Right'}])
        self.assertEqual(lookup('stg', 'Existing', None)['fields'], 'Right')
        ns['list_target_tables'].return_value = [{'table_name':'Existing','fields':''}]
        with self.assertRaisesRegex(test_prototype_review.SourceLoadWithoutYamlTests.HttpError, 'нет несистемных полей'):
            lookup('stg', 'Existing', None)
