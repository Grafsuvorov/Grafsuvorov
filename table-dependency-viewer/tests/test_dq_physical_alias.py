import ast
import unittest
from api.services.prototype_review_dbt import build_duplicates_model, update_duplicates_model, dbt_duplicates_path
from api.services.key_changes import make_plan


def config(source):
    return ast.parse(source[source.index('config('):source.index(') -}}')+1],mode='eval').body


def alias(source):
    return ast.literal_eval(next(kw.value for kw in config(source).keywords if kw.arg=='alias'))


class PhysicalAliasTests(unittest.TestCase):
    def test_new_model_preserves_slashes_case_and_quotes(self):
        for table in ('/rusal/closeinv_ral','/RUSAL/CLOSEINV_RAL','lower_table','Mixed_Table','Таблица', 'a"b', 'a\\b'):
            with self.subTest(table=table):
                source=build_duplicates_model({'key_attributes':['vbeln'], 'table_name':table})
                self.assertEqual(alias(source),table)
                self.assertEqual(source,update_duplicates_model(source,['vbeln'],table_name=table))

    def test_update_repairs_missing_or_wrong_alias_preserving_other_config_and_sql(self):
        original=build_duplicates_model({'key_attributes':['OLD']})
        original=original.replace("tags               = ['dq', 'technical', 'duplicates']", "tags               = ['dq', 'technical', 'duplicates'],\n    check_filter       = \"comment alias = 'wrong', Кириллица\"")+'select 1; -- custom SQL\n'
        updated=update_duplicates_model(original,['vbeln'],table_name='/rusal/closeinv_ral')
        self.assertEqual(alias(updated),'/rusal/closeinv_ral')
        self.assertIn('Кириллица',updated);self.assertTrue(updated.endswith('select 1; -- custom SQL\n'))
        wrong=updated.replace('"/rusal/closeinv_ral"','"WRONG"')
        self.assertEqual(update_duplicates_model(wrong,['vbeln'],table_name='/rusal/closeinv_ral'),updated)

    def test_existing_trailing_comma_and_inline_comment_are_valid(self):
        original=build_duplicates_model({'key_attributes':['OLD']}).replace("'duplicates']\n", "'duplicates'], # tags comment\n")
        updated=update_duplicates_model(original,['NEW'],table_name='ABC')
        self.assertEqual(alias(updated),'ABC')
        self.assertIn('# tags comment',updated)

    def test_key_change_repairs_existing_alias_and_adds_it_to_new_models(self):
        registry='relation:\n  unique_key: [OLD]\n'
        for before in (None,build_duplicates_model({'key_attributes':['OLD']})):
            context=dict(old_keys={'dbt':['OLD']},repositories={},files=[
                dict(repository='dbt',path='registry.yml',kind='dbt',before=registry),
                dict(repository='dbt',path='dq.sql',kind='dq',before=before)])
            plan=make_plan(context,'ohd','ods','/RUSAL/CLOSEINV_RAL',['NEW'],'Reason','FI')
            source=next(file['after'] for file in plan['files'] if file['kind']=='dq')
            self.assertEqual(alias(source),'/RUSAL/CLOSEINV_RAL')

    def test_publication_uses_physical_sql_name_in_both_contours(self):
        from test_dbt_metadata_layout import Git,item,sql_file
        for mode in ('khd','ohd'):
            for existing in (False,True):
                with self.subTest(mode=mode,existing=existing):
                    path=dbt_duplicates_path('ods','/rusal/closeinv_ral')
                    git=Git({path:build_duplicates_model({'key_attributes':['OLD']})} if existing else {})
                    git.publish([item(target_fqn='ods./rusal/closeinv_ral',key_attributes=['vbeln'])],
                        files=[sql_file('create table ods."/RUSAL/CLOSEINV_RAL"(vbeln int);')],mode=mode)
                    created=git.branches['feature/SDS-42' if mode=='ohd' else 'feature/DWH-42'][path]
                    self.assertEqual(alias(created),'/RUSAL/CLOSEINV_RAL')
