import os
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch
from api.services.object_grants_repository import etl_repository,load_etl_yaml


class RepositorySelectionTests(unittest.TestCase):
    def setUp(self):
        self.repo=dict(project='dwh/etl',token='secret',api_url='https://git.example/api/v4',ssl_verify=True,target_branch='main')
    def resolve(self):return etl_repository(fallback_project='analysts/sql',token='secret',api_url='https://git.example/api/v4',ssl_verify=True)
    def test_explicit_project_wins_without_reading_checkout(self):
        with patch.dict(os.environ,{'OBJECT_GRANTS_ETL_PROJECT':'https://git.example/dwh/etl.git','ENTITY_META_GIT_REPO':'/missing','OBJECT_GRANTS_ETL_TOKEN':''}),patch('api.services.object_grants_repository.subprocess.run') as run:
            self.assertEqual(self.resolve()['project'],'dwh/etl');run.assert_not_called()
    def test_origin_selects_delivery_repo_instead_of_analyst_project(self):
        with patch.dict(os.environ,{'OBJECT_GRANTS_ETL_PROJECT':'','ENTITY_META_GIT_REPO':'/checkout','OBJECT_GRANTS_ETL_TOKEN':''}),patch('api.services.object_grants_repository.subprocess.run',return_value=SimpleNamespace(returncode=0,stdout='git@git.example:dwh/etl.git\n')):
            self.assertEqual(self.resolve(),self.repo)
    def test_missing_checkout_is_not_silently_replaced_with_another_project(self):
        with patch.dict(os.environ,{'OBJECT_GRANTS_ETL_PROJECT':'','ENTITY_META_GIT_REPO':'/missing'}),patch('api.services.object_grants_repository.subprocess.run',return_value=SimpleNamespace(returncode=1,stdout='')):
            with self.assertRaisesRegex(ValueError,'OBJECT_GRANTS_ETL_PROJECT'):self.resolve()
    def test_origin_server_mismatch_is_explicit(self):
        with patch.dict(os.environ,{'OBJECT_GRANTS_ETL_PROJECT':'','ENTITY_META_GIT_REPO':'/checkout'}),patch('api.services.object_grants_repository.subprocess.run',return_value=SimpleNamespace(returncode=0,stdout='https://other.example/dwh/etl.git')):
            with self.assertRaisesRegex(ValueError,'не совпадает'):self.resolve()
    def test_fallback_when_checkout_and_explicit_project_absent(self):
        with patch.dict(os.environ,{'OBJECT_GRANTS_ETL_PROJECT':'','ENTITY_META_GIT_REPO':'','OBJECT_GRANTS_ETL_TOKEN':''}):
            self.assertEqual(self.resolve()['project'],'analysts/sql')
    def test_explicit_branch_controls_yaml_ref_and_branch_probe(self):
        with patch.dict(os.environ,{'OBJECT_GRANTS_ETL_PROJECT':'dwh/etl','OBJECT_GRANTS_ETL_BRANCH':'release','OBJECT_GRANTS_ETL_TOKEN':''}):
            repo=self.resolve()
        read=Mock(return_value=None);request=Mock(return_value={})
        with self.assertRaisesRegex(ValueError,'ветка release доступны'):
            load_etl_yaml(repo,'meta.yml',read_file=read,request=request)
        self.assertEqual(read.call_args.kwargs['ref'],'release')
        self.assertEqual(request.call_args.kwargs['path'],'repository/branches/release')

    def test_existing_file_does_not_trigger_diagnostic_probes(self):
        read=Mock(return_value='table_name: sb_wuc\n');request=Mock()
        self.assertEqual(load_etl_yaml(self.repo,'meta.yml',read_file=read,request=request),'table_name: sb_wuc\n')
        request.assert_not_called();self.assertEqual(read.call_args.kwargs['ref'],'main')
    def test_inaccessible_project_is_not_reported_as_missing_yaml(self):
        request=Mock(side_effect=ValueError('GitLab вернул 404'))
        with self.assertRaisesRegex(ValueError,'не подтвердил доступ к ETL-проекту') as error:
            load_etl_yaml(self.repo,'meta.yml',read_file=Mock(return_value=None),request=request)
        self.assertIn('dwh/etl',str(error.exception));request.assert_called_once()
    def test_missing_branch_is_reported_separately(self):
        request=Mock(side_effect=[{},ValueError('GitLab вернул 404')])
        with self.assertRaisesRegex(ValueError,'Ветка main'):
            load_etl_yaml(self.repo,'meta.yml',read_file=Mock(return_value=None),request=request)
        self.assertEqual(request.call_args.kwargs['path'],'repository/branches/main')
    def test_actual_missing_file_in_accessible_branch_has_project_and_path(self):
        request=Mock(return_value={})
        with self.assertRaisesRegex(ValueError,'проект и ветка main доступны') as error:
            load_etl_yaml(self.repo,'meta/BI_SB_WUC/dm/sb_wuc/meta_data_file.yaml',read_file=Mock(return_value=None),request=request)
        self.assertIn('meta/BI_SB_WUC',str(error.exception));self.assertIn('dwh/etl',str(error.exception))
        self.assertTrue(all(call.kwargs['method']=='GET' for call in request.call_args_list))
    def test_permission_error_is_not_converted_to_missing_file(self):
        request=Mock()
        with self.assertRaisesRegex(ValueError,'403'):
            load_etl_yaml(self.repo,'meta.yml',read_file=Mock(side_effect=ValueError('GitLab вернул 403')),request=request)
        request.assert_not_called()
