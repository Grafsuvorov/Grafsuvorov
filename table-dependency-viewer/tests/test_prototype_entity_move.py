import copy
import ast
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock,patch

import yaml
from api.services.prototype_entity_move import prepare_entity_move
from api.services.prototype_review_issue_workflow import _split_entity_names,create_prototype_review_issue
from api.services.prototype_review_dbt import sorted_entity_names,dbt_registry_path,dbt_model_sql_path
from api.services.stg_source_loader import source_load_entity_names
from api.services import meta_workspace as workspace
import test_prototype_review as fixtures
import test_dbt_metadata_layout as dbt


class EntityMoveRulesTests(unittest.TestCase):
    def prepare(self,**changes):
        item=dict(target_fqn='dm.orders',entity_name='transportation, other',move_from_entity='transportation',move_to_entity='reporting')
        item.update(changes)
        return prepare_entity_move(item,mode='khd',existing_entities=['TRANSPORTATION','OTHER'],
            source_bundle=dict(exists=True,yaml_content='table_id: 12'),target_entity_id=4,on_dbt=lambda name:False)
    def test_move_one_membership_preserves_other_entities_and_normalizes_case(self):
        result=self.prepare()
        self.assertEqual(result['entity_name'],'REPORTING, OTHER')
        self.assertEqual(result['_entity_move']['source'],'TRANSPORTATION')
        self.assertFalse(result['is_new'])
    def test_invalid_source_destination_and_path_are_rejected(self):
        for changes in (dict(move_to_entity='other'),dict(move_to_entity='transportation'),dict(move_from_entity='missing'),
                        dict(move_to_entity='../escape'),dict(move_to_entity='A,B'),dict(move_to_entity='')):
            with self.subTest(changes=changes),self.assertRaises(ValueError):self.prepare(**changes)
    def test_framework_migration_and_missing_target_entity_are_not_implicit(self):
        item=dict(entity_name='OLD',move_from_entity='OLD',move_to_entity='NEW')
        with self.assertRaisesRegex(ValueError,'отдельной миграции'):
            prepare_entity_move(item,mode='khd',existing_entities=['OLD'],source_bundle=dict(exists=True),target_entity_id=4,on_dbt=lambda name:name=='OLD')
        with self.assertRaisesRegex(ValueError,'не найдена в metadata'):
            prepare_entity_move(item,mode='khd',existing_entities=['OLD'])
    def test_ohd_does_not_need_etl_metadata(self):
        result=prepare_entity_move(dict(entity_name='OLD',move_from_entity='old',move_to_entity='new'),mode='ohd',existing_entities=['OLD'])
        self.assertEqual(result['entity_names'],['NEW'])
    def test_all_entity_entry_points_uppercase_and_deduplicate(self):
        for function in (_split_entity_names,source_load_entity_names,sorted_entity_names):
            self.assertEqual(function('transportation, Transportation, reporting'),['TRANSPORTATION','REPORTING'] if function!=sorted_entity_names else ['REPORTING','TRANSPORTATION'])
    def test_move_validation_failure_happens_before_task_creation(self):
        create=Mock();prepare=Mock(side_effect=ValueError('source changed'))
        from types import SimpleNamespace
        payload=SimpleNamespace(mode='khd',direction='Finance',mr_input='1',task_text='',review_items=[dict(
            target_fqn='dm.orders',entity_name='OLD',move_from_entity='OLD',move_to_entity='NEW',paths=['orders.sql'])])
        deps=fixtures.PrototypeIssueWorkflowTests.dependencies(delivery=SimpleNamespace(),
            load_bundle=lambda **kw:dict(files=[dbt.sql_file()],mr={}),parse_task=lambda value:{},create_issue=create,prepare_entity_move=prepare)
        with self.assertRaisesRegex(ValueError,'source changed'):
            create_prototype_review_issue(payload,SimpleNamespace(email='user'),dependencies=deps)
        create.assert_not_called();prepare.assert_called_once()
    def test_moving_identity_preserves_id_and_does_not_reserve_another_id(self):
        source=Path('api/main.py').read_text()
        function=next(node for node in ast.parse(source).body if isinstance(node,ast.FunctionDef) and node.name=='_prototype_review_refresh_yaml_identity')
        from typing import Optional
        allocator=Mock(side_effect=AssertionError('moving must not allocate table_id'))
        namespace=dict(Optional=Optional,Any=object,yaml=yaml,init_entity_dev_meta_bundle=allocator,
            _dump_yaml=lambda value:yaml.safe_dump(value,allow_unicode=True,sort_keys=False),
            _physical_table_name=lambda schema,table,**kwargs:kwargs.get('yaml_table_name') or table,
            _prototype_review_yaml_repo_path=lambda entity,schema,table:f'meta/{entity}/{schema}/{table}/meta_data_file.yaml')
        exec(compile(ast.Module(body=[function],type_ignores=[]),'api/main.py','exec'),namespace)
        result=yaml.safe_load(namespace[function.name](item=dict(target_fqn='dm.Orders',entity_name='NEW',object_type='TABLE',
            _entity_move=dict(target='NEW',target_entity_id=4,source_table_id=12,source_yaml='table_name: Orders\ntable_schema: dm\nentity_name: OLD\ntable_id: 12\ngrants: [{grantee: bi, privileges: [SELECT]}]'))))
        self.assertEqual(result['table_id'],12);self.assertEqual(result['entity_id'],4)
        self.assertEqual(result['table_name'],'Orders');self.assertEqual(result['entity_name'],'NEW')
        self.assertEqual(result['grants'],[dict(grantee='bi',privileges=['SELECT'])]);allocator.assert_not_called()
    def test_preparing_move_preserves_shared_sql_links_and_catalog_id(self):
        source=Path('api/main.py').read_text();tree=ast.parse(source)
        functions=[node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name in {'_prototype_review_refresh_yaml_identity','_prototype_review_prepare_yaml_for_issue'}]
        from typing import Optional
        engine=Mock();allocator=Mock(side_effect=AssertionError('no allocation'))
        validation=Mock(side_effect=lambda **kwargs:{'normalized':{'yaml_content':kwargs['yaml_content'].replace('meta/OWNER/','meta/INCORRECT/')}})
        namespace=dict(__name__='api.main',Optional=Optional,Any=object,yaml=yaml,engine=engine,BASE_DIR=Path('.'),
            ENTITY_META_DIR='prod',DEV_ENTITY_META_DIR='dev',DEV_DATABASE_URL='',init_entity_dev_meta_bundle=allocator,
            _dump_yaml=lambda value:yaml.safe_dump(value,allow_unicode=True,sort_keys=False),
            _physical_table_name=lambda schema,table,**kwargs:kwargs.get('yaml_table_name') or table,
            _prototype_review_yaml_repo_path=lambda entity,schema,table:f'meta/{entity}/{schema}/{table}/meta_data_file.yaml',
            _prototype_review_collect_target_sql=lambda *args:{},validate_entity_dev_meta_bundle=validation)
        exec(compile(ast.Module(body=functions,type_ignores=[]),'api/main.py','exec'),namespace)
        raw='table_name: orders\ntable_schema: dm\ntable_id: 12\nentity_name: OLD\nsql_query_insert_init: meta/OWNER/dm/orders/sql_query_insert_init.sql\n'
        result=yaml.safe_load(namespace['_prototype_review_prepare_yaml_for_issue'](item=dict(target_fqn='dm.orders',entity_name='NEW',
            _entity_move=dict(source='OLD',target='NEW',target_entity_id=4,source_table_id=12,source_yaml=raw,source_directory='meta/OLD/dm/orders')),related_files=[]))
        self.assertEqual(result['sql_query_insert_init'],'meta/OWNER/dm/orders/sql_query_insert_init.sql')
        self.assertEqual(result['table_id'],12);self.assertEqual(result['entity_id'],4)
        self.assertEqual(validation.call_args.kwargs['source_object_key'],'OLD/dm/orders')
        allocator.assert_not_called();engine.connect.assert_not_called()


class NewObjectSqlTests(unittest.TestCase):
    def test_blocks_are_scoped_by_object_even_when_filename_contains_insert(self):
        collect=fixtures._load_collect_target_sql()
        sql="""drop table if exists dm.insert_orders;
create table dm.insert_orders(id int);
comment on table dm.insert_orders is 'orders';
alter table dm.insert_orders owner to gpetl;
grant select on dm.insert_orders to bi;
create temp table pg_temp.prepare_rows as select 1 id;
insert into dm.insert_orders select id from pg_temp.prepare_rows;
delete from dm.insert_orders where id = 0;
create table dm.other(id int);
insert into dm.other select 2;
comment on table dm.other is 'other';"""
        result=collect('dm.insert_orders',[dict(path='dm/dm.insert_orders.sql',sql=sql)])
        for text in ('create table dm.insert_orders','comment on table','alter table','grant select'):
            self.assertIn(text,result['recreate_sql'])
        self.assertNotIn('insert into',result['recreate_sql'])
        self.assertIn('create temp table',result['insert_sql']);self.assertIn('insert into dm.insert_orders',result['insert_sql'])
        self.assertIn('delete from dm.insert_orders',result['truncate_sql'])
        self.assertNotIn('dm.other',''.join(result.values()))
    def test_do_block_is_not_broken_or_duplicated_between_scripts(self):
        sql="DO $$ BEGIN DROP TABLE IF EXISTS dm.orders; CREATE TABLE dm.orders(id int); INSERT INTO dm.orders SELECT 1; END $$;"
        result=fixtures._load_collect_target_sql()('dm.orders',[dict(path='orders.sql',sql=sql)])
        self.assertEqual(result['recreate_sql'],'');self.assertIn('CREATE TABLE dm.orders',result['insert_sql'])
        self.assertEqual(result['insert_sql'].count('DO $$'),1)


class WorkspaceMoveTests(unittest.TestCase):
    def setUp(self):
        temporary=TemporaryDirectory();self.addCleanup(temporary.cleanup);self.root=Path(temporary.name)
        self.repo=self.root/'repo';self.repo.mkdir();self.remote=self.root/'remote.git'
        self.git('init');self.git('config','user.name','Test');self.git('config','user.email','test@example.com')
        subprocess.run(['git','init','--bare',str(self.remote)],check=True,capture_output=True)
        self.git('remote','add','origin',str(self.remote))
        self.source=self.repo/'meta/TRANSPORTATION/dm/orders';self.source.mkdir(parents=True)
        self.destination=self.repo/'meta/REPORTING/dm/orders'
        data=dict(table_schema='dm',table_name='orders',table_id=12,entity_id=1,entity_name='TRANSPORTATION',grants=[dict(grantee='bi',privileges=['SELECT'])])
        for field,name in (('sql_query_recreate_init','sql_query_recreate_init.sql'),('sql_query_insert_init','sql_query_insert_init.sql'),('sql_query_truncate','sql_query_truncate.sql')):
            data[field]='meta/TRANSPORTATION/dm/orders/'+name
            (self.source/name).write_text('-- '+name+'\n')
        self.snapshot=yaml.safe_dump(data,sort_keys=False)
        (self.source/'meta_data_file.yaml').write_text(self.snapshot)
        (self.source/'custom.sql').write_text("-- meta/TRANSPORTATION/dm/orders/reference.sql\nSELECT 1;")
        (self.source/'binary.dat').write_bytes(bytes([0,255,1]))
        self.other=self.repo/'meta/TRANSPORTATION/dm/other/meta_data_file.yaml';self.other.parent.mkdir(parents=True)
        self.other.write_text('table_schema: dm\ntable_name: other\nentity_name: TRANSPORTATION\n')
        self.replica=self.repo/'meta/REPLICA/dm/orders/meta_data_file.yaml';self.replica.parent.mkdir(parents=True)
        self.replica.write_text(self.snapshot.replace('entity_name: TRANSPORTATION','entity_name: REPLICA'))
        self.git('add','.');self.git('commit','-m','initial')
        self.new_yaml=self.snapshot.replace('TRANSPORTATION','REPORTING').replace('entity_id: 1','entity_id: 4')
        patcher=patch.object(workspace,'yaml',yaml);patcher.start();self.addCleanup(patcher.stop)
        patcher=patch.object(workspace,'_ensure_branch_workspace',return_value=('feature/DWH-99',self.repo));patcher.start();self.addCleanup(patcher.stop)
    def git(self,*args):return subprocess.run(['git',*args],cwd=self.repo,check=True,capture_output=True,text=True).stdout.strip()
    def save(self,**changes):
        params=dict(git_repo_value=str(self.repo),entity_git_root_value='meta',workspace_root_value=str(self.root),workspace_owner='user',
            branch_name='feature/DWH-99',base_branch='main',entity_name='REPORTING',schema_name='dm',table_name='orders',
            yaml_content=self.new_yaml,recreate_sql='CREATE TABLE dm.orders(id int);',insert_sql='INSERT INTO dm.orders SELECT 2;',
            truncate_sql='TRUNCATE dm.orders;',task_id='DWH-99',author='test@example.com',move_from_entity='TRANSPORTATION',source_yaml_snapshot=self.snapshot)
        params.update(changes);return workspace.save_meta_workspace_branch_gp_bundle(**params)
    def test_moves_all_files_and_shared_references_in_git_without_other_objects(self):
        other=self.other.read_bytes();result=self.save()
        self.assertFalse(self.source.exists());self.assertTrue(self.destination.is_dir())
        self.assertEqual((self.destination/'binary.dat').read_bytes(),bytes([0,255,1]))
        self.assertIn('meta/REPORTING/dm/orders/',(self.destination/'custom.sql').read_text())
        self.assertEqual(self.other.read_bytes(),other)
        self.assertNotIn('TRANSPORTATION/dm/orders/',self.replica.read_text())
        self.assertEqual(yaml.safe_load((self.destination/'meta_data_file.yaml').read_text())['table_id'],12)
        self.assertIn('meta/TRANSPORTATION/dm/orders/custom.sql',result['changed_files'])
        self.assertIn(self.replica.relative_to(self.repo).as_posix(),result['changed_files'])
        self.assertEqual(self.git('status','--porcelain'),'')
        self.assertEqual(self.git('rev-parse','HEAD'),self.git('rev-parse','refs/remotes/origin/feature/DWH-99'))
    def test_retry_does_not_move_again_or_create_another_commit(self):
        self.save();head=self.git('rev-parse','HEAD');result=self.save()
        self.assertFalse(result['committed']);self.assertEqual(self.git('rev-parse','HEAD'),head)
    def test_stale_snapshot_stops_before_moving(self):
        (self.source/'meta_data_file.yaml').write_text(self.snapshot+'# modified\n')
        with self.assertRaises(workspace.BranchRevisionConflictError):self.save()
        self.assertTrue(self.source.exists());self.assertFalse(self.destination.exists())
    def test_destination_collision_does_not_overwrite_or_delete_source(self):
        self.destination.mkdir(parents=True);(self.destination/'meta_data_file.yaml').write_text(self.new_yaml)
        with self.assertRaisesRegex(ValueError,'уже существует'):self.save()
        self.assertTrue(self.source.exists())
    def test_replica_without_own_sql_does_not_receive_unwanted_sql_files(self):
        result=self.save(script_kinds=[])
        self.assertTrue((self.destination/'custom.sql').exists())
        self.assertEqual((self.destination/'sql_query_insert_init.sql').read_text(),'-- sql_query_insert_init.sql\n')
        self.assertTrue(result['committed'])
    def test_legacy_layout_source_is_moved_by_yaml_identity(self):
        legacy=self.repo/'meta/dm/orders';legacy.parent.mkdir(parents=True)
        self.source.rename(legacy);self.source=legacy
        self.snapshot=self.snapshot.replace('meta/TRANSPORTATION/dm/orders/','meta/dm/orders/')
        (legacy/'meta_data_file.yaml').write_text(self.snapshot)
        self.new_yaml=self.snapshot.replace('entity_name: TRANSPORTATION','entity_name: REPORTING').replace('entity_id: 1','entity_id: 4').replace('meta/dm/orders/','meta/REPORTING/dm/orders/')
        self.git('add','-A');self.git('commit','-m','legacy fixture')
        self.save();self.assertFalse(legacy.exists());self.assertTrue((self.destination/'meta_data_file.yaml').exists())


class DbtEntityMoveTests(unittest.TestCase):
    def test_existing_sql_yaml_move_to_new_entity_and_old_paths_are_deleted(self):
        old_yml=dbt_registry_path('dm','orders','OLD');old_sql=dbt_model_sql_path('dm','orders','OLD')
        git=dbt.Git({old_yml:dbt.registry(entities=['OLD']),old_sql:'create table dm.orders(ID int);'})
        git.publish([dbt.item(entities='NEW',_entity_move={'source':'OLD','target':'NEW'})],files=[dbt.sql_file()])
        files=git.branches['feature/DWH-42']
        self.assertNotIn(old_yml,files);self.assertNotIn(old_sql,files)
        self.assertIn(dbt_registry_path('dm','orders','NEW'),files)
        self.assertEqual(yaml.safe_load(files[dbt_registry_path('dm','orders','NEW')])['relation']['entity'],['NEW'])
    def test_variant_move_does_not_reintroduce_old_entity(self):
        old_yml=dbt_registry_path('dm','orders','OLD');old_sql=dbt_model_sql_path('dm','orders','OLD')
        variant=old_sql.rsplit('/',1)[0]+'/_variants/OTHER/'+old_sql.rsplit('/',1)[1]
        git=dbt.Git({old_yml:dbt.registry(entities=['OLD','OTHER']),old_sql:'select 1;',variant:'select 2;'})
        git.publish([dbt.item(entities='NEW',_entity_move={'source':'OLD','target':'NEW'})],files=[dbt.sql_file()])
        files=git.branches['feature/DWH-42']
        yaml_path=dbt_registry_path('dm','orders','NEW')
        self.assertEqual(yaml.safe_load(files[yaml_path])['relation']['entity'],['NEW','OTHER'])
        self.assertFalse(any('/OLD/' in path for path in files if path.startswith(dbt.ROOT)))
