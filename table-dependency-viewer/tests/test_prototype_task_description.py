import unittest
from api.services.prototype_task_description import source_load_description, task_objects
from test_prototype_source_batch import description, load


class TaskDescriptionTests(unittest.TestCase):
    def test_all_setting_keeps_resolved_field_diff_and_distinct_dq_key(self):
        source = {**load(), 'fields': 'ALL', 'resolved_fields': 'ID,NEW_FIELD',
                  'primary_key': 'MANDT,ID', 'target_unique_key': 'ID',
                  'change_snapshot': {'existed': True, 'fields': ['ID']}}
        text = source_load_description(source, 1)
        self.assertIn('**Добавленные поля:** NEW_FIELD', text)
        self.assertIn('**Ключ загрузки:** MANDT,ID', text)
        self.assertIn('**Уникальный ключ для DQ:** ID', text)

    def test_combined_task_follows_pipeline_even_with_sources_added_after_diff(self):
        schemas = ['dm_view','dm','dm_calc','dds','ods','dict_ods','dict_stg','stg']
        items = [{'target_fqn':schema+'.diff_object','entity_name':'DAILY','key_attributes':['ID']} for schema in schemas]
        original = list(items)
        source = {**load(), 'fields':'ID,NEW_FIELD', 'change_snapshot':{'existed':False,'fields':[]}}
        text = description(mr={},task_context={'source_loads':[source]},initiator={},review_items=items)
        ordered = task_objects(items,[source])
        expected = ['stg.diff_object','stg.First','dict_stg.diff_object','ods.diff_object','dict_ods.diff_object',
                    'dds.diff_object','dm_calc.diff_object','dm.diff_object','dm_view.diff_object']
        self.assertEqual([row['target_fqn'] for row in ordered],expected)
        positions = [text.index('stg."First"') if target=='stg.First' else text.index(target) for target in expected]
        self.assertEqual(positions,sorted(positions))
        self.assertEqual(items,original)
        self.assertEqual(text.count('## MR'),1)

    def test_existing_stg_lists_added_removed_fields_and_release_instructions(self):
        source = {**load(mode='ohd'),'fields':'ID,NEW_FIELD,RN,DTTM_UPDATED',
            'change_snapshot':{'existed':True,'fields':['ID','OLD_FIELD','RN']},
            'source_filter':'ID > 0','change_comment':'Добавить поле по заявке 123'}
        text = source_load_description(source,1)
        self.assertIn('изменение существующей таблицы',text)
        self.assertIn('**Добавленные поля:** NEW_FIELD',text)
        self.assertIn('**Исключённые поля:** OLD_FIELD',text)
        self.assertNotIn('DTTM_UPDATED',text)
        self.assertIn('ID > 0',text)
        self.assertIn('dbt registry YAML и DQ',text)
        self.assertIn('Добавить поле по заявке 123',text)
        self.assertIn('согласовать с владельцами',text)

    def test_old_generations_and_all_do_not_invent_new_fields(self):
        text=source_load_description({**load(),'fields':'ALL'},1)
        self.assertIn('исходный состав не зафиксирован',text)
        self.assertNotIn('**Добавленные поля:**',text)
        self.assertNotIn('новая таблица',text)
        text=source_load_description({**load(),'fields':'ID', 'change_snapshot':{'existed':True,'fields':['ID']}},1)
        self.assertIn('Состав полей не изменился',text)

    def test_new_table_has_source_keys_and_fields(self):
        text=source_load_description({**load(),'fields':'ID,NEW_FIELD','change_snapshot':{'existed':False,'fields':[]}},1)
        self.assertIn('**Тип изменения:** новая таблица',text)
        self.assertIn('**Поля новой таблицы:** ID, NEW_FIELD',text)
        self.assertIn('oracle_test',text)
        self.assertIn('**Ключ загрузки:**',text)
        self.assertIn('Создать таблицу target',text)
