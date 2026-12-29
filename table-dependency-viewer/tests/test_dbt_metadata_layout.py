import base64
import copy
import os
import unittest
from unittest.mock import patch
from urllib.parse import unquote
try:
    import yaml
    if not hasattr(yaml,'safe_dump'):raise ImportError('real PyYAML required')
except ImportError as error:
    raise unittest.SkipTest('Install tests/requirements-maintenance.txt for dbt migration tests') from error
from api.services import prototype_review_delivery as delivery
from api.services import prototype_review_dbt as paths
from api.services import key_changes
from api.services.dbt_metadata_layout import MetadataRepository, key_migration_files

ROOT=paths.DBT_REGISTRY_ROOT


def registry(entities=('ZETA','ALPHA'),table='orders',key='ID'):
    return yaml.safe_dump({'relation':{'schema_name':'dm','table_name':table,'entity':list(entities),'unique_key':[key]},
        'dq':[{'check_type':'duplicates','filter':'active = true'}]},sort_keys=False)


class Git:
    def __init__(self,files):self.branches={'main':dict(files)};self.calls=[];self.commits=[];self.mrs=[]
    def content(self,*,file_path,ref,**kw):return self.branches.get(ref,{}).get(file_path)
    def exists(self,*,path,**kw):return unquote(path.rsplit('/',1)[-1]) in self.branches
    def request(self,*,path,method='GET',query=None,payload=None,**kw):
        self.calls.append((path,method,query,payload,kw))
        if path=='repository/tree':
            files=sorted(p for p in self.branches[query['ref']] if p.startswith(query['path']+'/'))
            start=(query['page']-1)*query['per_page']
            return [{'type':'blob','path':p} for p in files[start:start+query['per_page']]]
        if path.startswith('repository/files/'):
            name=unquote(path[len('repository/files/'):]);content=self.branches[query['ref']][name]
            return {'content':base64.b64encode(content.encode()).decode(),'encoding':'base64','last_commit_id':'rev-1'}
        if path=='repository/commits':
            branch=payload['branch'];files=dict(self.branches.get(branch,self.branches[payload.get('start_branch','main')]))
            for action in payload['actions']:
                name=action['file_path']
                if action['action']=='delete':del files[name]
                else:files[name]=action['content']
            self.branches[branch]=files;self.commits.append(copy.deepcopy(payload));return {'id':'commit-1'}
        if path=='merge_requests' and method=='GET':return self.mrs
        if path=='merge_requests':
            result={'iid':1,'web_url':'https://git.example/mr/1'};self.mrs=[result];return result
        raise AssertionError((path,method))
    def repo(self):return MetadataRepository(project='dbt',token='test',ref='main',api_url='https://git.example/api/v4',read_file=self.content,request=self.request)
    def publish(self,items,files=(),deleted=(),mode='khd'):
        with patch.dict(os.environ,{'DBT_GITLAB_TOKEN':'test','DBT_GITLAB_PROJECT':'dbt','DBT_GITLAB_TARGET_BRANCH':'main'}), \
             patch.object(delivery,'file_content',self.content),patch.object(delivery,'resource_exists',self.exists),patch.object(delivery,'_gitlab_json_request',self.request):
            return delivery.publish_dbt_registry(task_id='SDS-42' if mode=='ohd' else 'DWH-42',author='user',review_items=items,
                changed_files=list(files),deleted_files=list(deleted),mode=mode,
                **({'gitlab_project':'ohd/dbt','gitlab_token':'ohd','gitlab_api_url':'https://ohd.example/api/v4'} if mode=='ohd' else {}))


def item(entities='ZETA, ALPHA',**extra):
    return {'target_fqn':'dm.orders','object_type':'TABLE','entity_name':entities,'key_attributes':['ID'],'paths':['orders.sql'],**extra}


def sql_file(text='create table dm.orders(ID int); insert into dm.orders select 1;'):
    return {'path':'orders.sql','statements':text.split(';')[:-1],'sql':text}


class LayoutTests(unittest.TestCase):
    def test_both_contours_migrate_legacy_sql_and_yaml_atomically_and_keep_dq(self):
        old_yaml=paths.dbt_registry_path('dm','orders');old_sql=paths.dbt_model_sql_path('dm','orders')
        for mode in ('khd','ohd'):
            git=Git({old_yaml:registry(),old_sql:'OLD SQL',paths.dbt_duplicates_path('dm','orders'):paths.build_duplicates_model({'key_attributes':['ID']})})
            git.publish([item()], [sql_file()],mode=mode)
            branch='feature/'+('SDS-42' if mode=='ohd' else 'DWH-42');result=git.branches[branch]
            main=paths.dbt_registry_path('dm','orders','ALPHA');alias=paths.dbt_registry_path('dm','orders','ZETA')
            self.assertNotIn(old_yaml,result);self.assertNotIn(old_sql,result)
            self.assertEqual(yaml.safe_load(result[alias]),{'relation':{'path':'dm/ALPHA/dm.orders.yml'}})
            self.assertEqual(yaml.safe_load(result[main])['relation']['entity'],['ALPHA','ZETA'])
            self.assertIn(paths.dbt_model_sql_path('dm','orders','ALPHA'),result)
            self.assertEqual(len(git.commits),1)
            self.assertIn(old_yaml,git.branches['main'])
            actions=git.commits[0]['actions']
            self.assertTrue(all(a.get('last_commit_id') for a in actions if a['action'] in {'update','delete'}))
            git.publish([item()],[sql_file()],mode=mode)
            self.assertEqual(len(git.commits),1)

    def test_readers_follow_new_references_and_legacy_files(self):
        git=Git({f'{ROOT}/dm/ZETA/dm.orders.yml':'relation:\n  path: dm/ALPHA/dm.orders.yml\n',f'{ROOT}/dm/ALPHA/dm.orders.yml':registry()})
        found=git.repo().find('dm','orders',['ZETA'])
        self.assertEqual(found['path'],f'{ROOT}/dm/ALPHA/dm.orders.yml')
        self.assertEqual(found['registry']['relation']['unique_key'],['ID'])
        git=Git({paths.dbt_registry_path('dm','orders'):registry()})
        self.assertEqual(git.repo().find('dm','orders')['path'],paths.dbt_registry_path('dm','orders'))

    def test_changing_primary_entity_moves_all_files_and_removes_obsolete_aliases(self):
        git=Git({f'{ROOT}/dm/ALPHA/dm.orders.yml':registry(),f'{ROOT}/dm/ALPHA/dm.orders.sql':'KEEP SQL',
                 f'{ROOT}/dm/ZETA/dm.orders.yml':'relation:\n  path: dm/ALPHA/dm.orders.yml\n'})
        git.publish([item('GAMMA, BETA')])
        result=git.branches['feature/DWH-42']
        self.assertNotIn(f'{ROOT}/dm/ALPHA/dm.orders.sql',result)
        self.assertNotIn(f'{ROOT}/dm/ZETA/dm.orders.yml',result)
        self.assertEqual(result[f'{ROOT}/dm/BETA/dm.orders.sql'],'KEEP SQL')
        self.assertEqual(yaml.safe_load(result[f'{ROOT}/dm/GAMMA/dm.orders.yml'])['relation']['path'],'dm/BETA/dm.orders.yml')

    def test_stg_has_registry_aliases_and_loader_sql_with_model_name(self):
        git=Git({})
        git.publish([item(target_fqn='stg.orders',source_load_sql='select tech_etl.loader();',source={'source_server_alias':'oracle','source_schema_name':'SRC','source_table_name':'ORDERS'})])
        files=git.branches['feature/DWH-42']
        self.assertIn(f'{ROOT}/stg/ALPHA/stg.orders.yml',files)
        self.assertIn(f'{ROOT}/stg/ZETA/stg.orders.yml',files)
        model_path=paths.dbt_model_sql_path('stg','orders','ALPHA')
        self.assertEqual(files[model_path], '-- dbt-модель: stg_s_orders\nselect tech_etl.loader();\n')
        self.assertFalse(any('/ZETA/' in path and path.endswith('.sql') for path in files))

    def test_different_algorithms_are_kept_under_primary_entity(self):
        git=Git({})
        files=[{'path':'a.sql','sql':'insert into dm.orders select 1;','statements':['insert into dm.orders select 1']},
               {'path':'z.sql','sql':'insert into dm.orders select 2;','statements':['insert into dm.orders select 2']}]
        items=[item('ALPHA',item_id='alpha',paths=['a.sql'],sql_variant_mode='separate'),item('ZETA',item_id='zeta',paths=['z.sql'],sql_variant_mode='separate')]
        git.publish(items,files)
        result=git.branches['feature/DWH-42']
        self.assertIn('select 1',result[f'{ROOT}/dm/ALPHA/dm.orders.sql'])
        self.assertIn('select 2',result[f'{ROOT}/dm/ALPHA/_variants/ZETA/dm.orders.sql'])
        self.assertNotIn(f'{ROOT}/dm/ZETA/dm.orders.sql',result)

    def test_source_loader_sql_keeps_parameters_moves_with_yaml_and_is_idempotent(self):
        from api.services.prototype_source_batch import source_dbt_items
        for mode in ('khd', 'ohd'):
            for schema in ('stg', 'dict_stg'):
                with self.subTest(mode=mode, schema=schema):
                    table = 'TR2_/RUSAL/EKBE'
                    call = ("select tech_etl.etl_source_to_greenplum_new(\n"
                            "  v_source_schema_name := 'SAPSR3',\n"
                            "  v_source_table_name := '/RUSAL/EKBE',\n"
                            "  v_fields_list := 'EBELN,EBELP',\n"
                            f"  v_target_schema_name := '{schema.upper()}',\n"
                            f"  v_target_table_name := '{table}',\n"
                            "  v_server_id := '29',\n"
                            "  v_distribution_field := 'RN',\n"
                            "  v_pk := '\"MANDT\" || \"EBELN\" || \"EBELP\"'\n);")
                    load = dict(target_schema=schema, target_table=table, primary_key='MANDT,EBELN,EBELP',
                                fields='EBELN,EBELP', entity_name='ZETA, ALPHA', mode=mode,
                                source_schema='SAPSR3', source_table='/RUSAL/EKBE',
                                _source_server={'server_name':'oracle'},
                                recreate_sql='NOTICE: temporary DDL\n' + call + '\nNOTICE: Status: OK')
                    old_yaml=paths.dbt_registry_path(schema,table)
                    old_sql=paths.dbt_model_sql_path(schema,table)
                    git=Git({old_yaml:yaml.safe_dump({'relation':{'schema_name':schema,'table_name':table,
                        'entity':['ZETA','ALPHA'],'unique_key':['MANDT','EBELN','EBELP']}}), old_sql:'OLD CALL'})
                    git.publish(source_dbt_items([load]),mode=mode)
                    result=git.branches['feature/'+('SDS-42' if mode=='ohd' else 'DWH-42')]
                    new_sql=paths.dbt_model_sql_path(schema,table,'ALPHA')
                    self.assertEqual(result[new_sql],f'-- dbt-модель: {schema}_s_tr2_rusalekbe\n'+call+'\n')
                    self.assertNotIn(old_sql,result)
                    self.assertNotIn(old_yaml,result)
                    self.assertEqual(len([p for p in result if p.startswith(ROOT) and p.endswith('.sql')]),1)
                    self.assertEqual(yaml.safe_load(result[paths.dbt_registry_path(schema,table,'ZETA')]),
                        {'relation':{'path':f'{schema}/ALPHA/{schema}.tr2_rusalekbe.yml'}})
                    git.publish(source_dbt_items([load]),mode=mode)
                    self.assertEqual(len(git.commits),1)

    def test_view_has_shared_sql_registry_and_alias_without_dq(self):
        git=Git({});git.publish([item(target_fqn='dm_view.orders',object_type='VIEW',key_attributes=[])],
            [sql_file('create view dm_view.orders as select 1;')])
        result=git.branches['feature/DWH-42']
        self.assertIn(f'{ROOT}/dm_view/ALPHA/dm_view.orders.sql',result)
        self.assertEqual(yaml.safe_load(result[f'{ROOT}/dm_view/ZETA/dm_view.orders.yml'])['relation']['path'],'dm_view/ALPHA/dm_view.orders.yml')
        self.assertFalse(any('/dq/' in path for path in result))

    def test_cycles_traversal_broken_links_and_collision_stop_before_commit(self):
        for reference in ('dm/ZETA/dm.orders.yml','../secret.yml','dm/MISSING/dm.orders.yml'):
            git=Git({f'{ROOT}/dm/ZETA/dm.orders.yml':'relation:\n  path: '+reference+'\n'})
            with self.assertRaises(ValueError):git.publish([item()],[sql_file()])
            self.assertFalse(git.commits)
        git=Git({paths.dbt_registry_path('dm','orders'):registry(table='different')})
        with self.assertRaisesRegex(ValueError,'не совпадает'):git.publish([item()],[sql_file()])
        self.assertFalse(git.commits)

    def test_conflicting_full_registries_are_not_silently_removed(self):
        git=Git({paths.dbt_registry_path('dm','orders'):registry(),f'{ROOT}/dm/ALPHA/dm.orders.yml':registry(key='OTHER')})
        with self.assertRaisesRegex(ValueError,'противоречащие'):git.publish([item()],[sql_file()])
        self.assertFalse(git.commits)

    def test_tree_pagination_does_not_delete_other_objects(self):
        git=Git({f'{ROOT}/dm/OTHER/dm.other{i}.yml':'unrelated' for i in range(101)})
        git.branches['main'][f'{ROOT}/dm/ZETA/dm.orders.yml']=registry()
        git.publish([item()],[sql_file()])
        self.assertTrue(any(call[2].get('page')==2 for call in git.calls if call[0]=='repository/tree'))
        self.assertTrue(all(f'{ROOT}/dm/OTHER/dm.other{i}.yml' in git.branches['feature/DWH-42'] for i in range(101)))

    def test_key_only_change_migrates_sql_aliases_and_key_in_one_commit(self):
        git=Git({paths.dbt_registry_path('dm','orders'):registry(),paths.dbt_model_sql_path('dm','orders'):'KEEP SQL'})
        repo=git.repo();found=repo.find('dm','orders')
        files=key_migration_files(repo,'dm','orders',found)
        context={'old_keys':{'dbt':['ID']},'repositories':{'dbt':{'project':'dbt','token':'test','api_url':'https://git.example/api/v4','ssl_verify':True,'target_branch':'main'}},'files':files}
        plan=key_changes.make_plan(context,'khd','dm','orders',['NEW_KEY'],'Reason','Finance')
        with patch.object(key_changes,'resource_exists',git.exists),patch.object(key_changes,'file_content',git.content),patch.object(key_changes,'_gitlab_json_request',git.request):
            key_changes.publish(context['repositories']['dbt'],'DWH-42',plan['files'],'user')
        result=git.branches['feature/DWH-42']
        self.assertEqual(result[f'{ROOT}/dm/ALPHA/dm.orders.sql'],'KEEP SQL')
        self.assertEqual(yaml.safe_load(result[f'{ROOT}/dm/ALPHA/dm.orders.yml'])['relation']['unique_key'],['NEW_KEY'])
        self.assertNotIn(paths.dbt_registry_path('dm','orders'),result)

    def test_source_key_change_preserves_saved_loader_sql(self):
        for schema in ('stg','dict_stg'):
            old_yaml=paths.dbt_registry_path(schema,'orders')
            old_sql=paths.dbt_model_sql_path(schema,'orders')
            call=f'-- dbt-модель: {schema}_s_orders\nselect tech_etl.etl_source_to_greenplum_new();\n'
            content=yaml.safe_dump({'relation':{'schema_name':schema,'table_name':'orders',
                'entity':['DAILY'],'unique_key':['ID'],'source':{'source_type':'jdbc'}}})
            git=Git({old_yaml:content,old_sql:call})
            repo=git.repo()
            files=key_migration_files(repo,schema,'orders',repo.find(schema,'orders'))
            moved=next(f for f in files if f['path']==paths.dbt_model_sql_path(schema,'orders','DAILY'))
            self.assertEqual(moved['after'],call)

    def test_safe_entity_and_sap_paths(self):
        self.assertEqual(paths.dbt_registry_path('dict_stg','TR2_/RUSAL/LFA1_HIST','FINANCE'),f'{ROOT}/dict_stg/FINANCE/dict_stg.tr2_rusallfa1_hist.yml')
        for entity in ('../x','x/y','x\\y','.', 'x\ny'):
            with self.assertRaises(ValueError):paths.dbt_registry_path('stg','orders',entity)

    def test_concurrent_edit_blocks_the_entire_move(self):
        old=paths.dbt_registry_path('dm','orders')
        git=Git({old:registry()});original_request=git.request
        def request(**kwargs):
            data=original_request(**kwargs)
            if kwargs['path'].startswith('repository/files/'):
                data['content']=base64.b64encode(b'changed after snapshot').decode()
            return data
        git.request=request
        with self.assertRaisesRegex(ValueError,'изменился'):
            git.publish([item()],[sql_file()])
        self.assertFalse(git.commits)
        self.assertIn(old,git.branches['main'])

    def test_selective_review_preserves_the_unreviewed_algorithm(self):
        git=Git({paths.dbt_registry_path('dm','orders'):registry(),paths.dbt_model_sql_path('dm','orders'):'KEEP ALPHA SQL',
                 f'{ROOT}/dm/_variants/ZETA/dm.orders.sql':'OLD ZETA SQL'})
        git.publish([item('ZETA',sql_variant_mode='separate')],[sql_file('insert into dm.orders select 2;')])
        result=git.branches['feature/DWH-42']
        self.assertEqual(result[f'{ROOT}/dm/ALPHA/dm.orders.sql'],'KEEP ALPHA SQL')
        self.assertIn('select 2',result[f'{ROOT}/dm/ALPHA/_variants/ZETA/dm.orders.sql'])
        self.assertNotIn(f'{ROOT}/dm/_variants/ZETA/dm.orders.sql',result)

    def test_single_file_review_does_not_remove_old_variants(self):
        git=Git({paths.dbt_registry_path('dm','orders'):registry(),paths.dbt_model_sql_path('dm','orders'):'OLD ALPHA SQL',
                 f'{ROOT}/dm/_variants/ZETA/dm.orders.sql':'KEEP ZETA SQL'})
        git.publish([item('ALPHA')],[sql_file('insert into dm.orders select 3;')])
        result=git.branches['feature/DWH-42']
        self.assertIn('select 3',result[f'{ROOT}/dm/ALPHA/dm.orders.sql'])
        self.assertEqual(result[f'{ROOT}/dm/ALPHA/_variants/ZETA/dm.orders.sql'],'KEEP ZETA SQL')
        self.assertIn(f'{ROOT}/dm/ZETA/dm.orders.yml',result)

    def test_deleted_table_removes_entity_registries_sql_and_dq(self):
        git=Git({f'{ROOT}/dm/ALPHA/dm.orders.yml':registry(),f'{ROOT}/dm/ALPHA/dm.orders.sql':'SQL',
                 f'{ROOT}/dm/ZETA/dm.orders.yml':'relation:\n  path: dm/ALPHA/dm.orders.yml\n',
                 paths.dbt_duplicates_path('dm','orders'):paths.build_duplicates_model({'key_attributes':['ID']})})
        git.publish([],deleted=[{'path':'dm/dm.orders.sql'}])
        self.assertEqual(git.branches['feature/DWH-42'],{})

    def test_ohd_registry_context_reads_alias_without_using_khd(self):
        from api.services.prototype_review_ohd import OhdReviewContext
        git=Git({paths.dbt_registry_path('dm','orders'):'relation:\n  path: dm/ALPHA/dm.orders.yml\n',
                 f'{ROOT}/dm/ALPHA/dm.orders.yml':registry()})
        reads=[]
        context=OhdReviewContext(settings={'project':'ohd/dbt','token':'ohd','api_url':'https://ohd.example/api/v4',
            'ssl_verify':False,'dev_database_url':'ohd-dev'},read_file=lambda **kw: reads.append(kw) or git.content(**kw),request=git.request,base_resolver=None)
        value=context.registry('dm.orders')
        self.assertEqual(value['relation']['unique_key'],['ID'])
        self.assertEqual(len(reads),2)
        self.assertTrue(all(call['project']=='ohd/dbt' and call['api_url']=='https://ohd.example/api/v4' for call in reads))
