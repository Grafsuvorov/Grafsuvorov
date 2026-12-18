"""Exercise the allowlisted tables, backup isolation and audited edits against SQL."""
import unittest
from uuid import uuid4
from fastapi import FastAPI
from fastapi.testclient import TestClient
from api.routers.support import build_support_router
from api.services.support_catalog import CATALOG
from test_maintenance_features import DB, user


class SupportCatalogTests(unittest.TestCase):
    def setUp(self):
        self.db=DB()
        with self.db.engine.begin() as conn:
            conn.exec_driver_sql('CREATE TABLE rls.rls_bi_pbe_users(ad_user TEXT, role TEXT, role_descr TEXT, timestamp DATE, is_deleted BOOLEAN)')
            for name in ('rls_bi_roles','rls_bi_pbe_roles'):
                conn.exec_driver_sql(f'CREATE TABLE rls.{name}(role TEXT NOT NULL,unit_id TEXT,rls_type TEXT,dt_created DATE,source_system TEXT NOT NULL)')
        app=FastAPI();app.include_router(build_support_router(user,lambda:self.db))
        self.client=TestClient(app);self.headers={'x-test-role':'support'}
    def tearDown(self):self.client.close();self.db.close()
    def post(self,table,path,body):
        return self.client.post(f'/api/support/tables/{table}/{path}',json=body,headers=self.headers)
    def get(self,table,path=''):
        return self.client.get(f'/api/support/tables/{table}'+('/'+path if path else ''),headers=self.headers)
    def payload(self,table):
        row=dict(ad_user='marchukkv',role='BI_PBE_101000C',role_descr='DWH-18630',timestamp='2026-12-07',is_deleted=False) if table=='bi-pbe-users' else dict(role='BI_Metallcom',unit_id='F307',rls_type='user_to_plant_code',dt_created='2026-06-17',source_system='SAP')
        return dict(action='insert',before=None,after=row,reason='Заявка DWH-123',operation_id=str(uuid4()),confirmation=row.get('ad_user') or row['role'])

    def test_catalog_exposes_exactly_allowlisted_fields(self):
        items=self.client.get('/api/support/tables',headers=self.headers).json()['items']
        self.assertEqual(self.client.get('/api/support/tables',headers=self.headers).json()['environment'],'PROD')
        self.assertEqual({v['id'] for v in items},set(CATALOG))
        self.assertIn('unit_id',next(v for v in items if v['id']=='bi-roles')['fields'])
        self.assertEqual(self.get('tech_etl.anything').status_code,404)
        for role in ('analyst','viewer'):
            self.assertEqual(self.client.get('/api/support/tables/bi-roles',headers={'x-test-role':role}).status_code,403)

    def test_new_tables_preview_insert_update_audit_restore_and_replay(self):
        for table in ('bi-roles','bi-pbe-roles','bi-pbe-users'):
            with self.subTest(table=table):
                payload=self.payload(table)
                self.assertEqual(self.post(table,'preview',payload).status_code,200)
                self.assertFalse(self.get(table,'backup').json()['available'])
                result=self.post(table,'apply',payload)
                self.assertEqual(result.status_code,200,result.text)
                self.assertTrue(self.post(table,'apply',payload).json()['replayed'])
                row=self.get(table).json()['items'][0]
                edit={**payload,'action':'update','before':row,'after':{**row,('role_descr' if table=='bi-pbe-users' else 'unit_id'):'changed'},'operation_id':str(uuid4())}
                self.assertEqual(self.post(table,'apply',edit).status_code,200)
                snapshot=self.get(table,'backup').json()
                self.assertEqual(snapshot['backup_count'],1)
                self.assertEqual(snapshot['backup_sample'][0]['role'],payload['after']['role'])
                restore=dict(operation_id=str(uuid4()),backup_hash=snapshot['backup_hash'],current_hash=snapshot['current_hash'],reason='Откат по заявке',confirmation=CATALOG[table]['name'])
                self.assertEqual(self.post(table,'restore',restore).status_code,200)
                self.assertTrue(self.post(table,'restore',restore).json()['replayed'])
                self.assertEqual(self.get(table).json()['items'],[row])
                self.assertEqual(len(self.get(table,'history').json()['items']),3)

    def test_role_identity_supports_multiple_units_types_and_nulls(self):
        body=self.payload('bi-roles')
        for unit,kind in [('F307','user_to_plant_code'),('F124','user_to_plant_code'),('F307','user_to_unit_balance_code'),(None,None)]:
            body['operation_id']=str(uuid4());body['after'].update(unit_id=unit,rls_type=kind)
            self.assertEqual(self.post('bi-roles','apply',body).status_code,200)
        body['operation_id']=str(uuid4())
        self.assertEqual(self.post('bi-roles','apply',body).status_code,409)
        self.assertEqual(len(self.get('bi-roles').json()['items']),4)
        self.assertEqual(len(self.client.get('/api/support/tables/bi-roles?search=F124',headers=self.headers).json()['items']),1)

    def test_distribution_role_is_fixed_and_stale_edits_are_rejected(self):
        body=self.payload('bi-pbe-roles');self.post('bi-pbe-roles','apply',body)
        edit={**body,'action':'update','before':body['after'],'after':{**body['after'],'role':'OTHER'},'operation_id':str(uuid4())}
        self.assertEqual(self.post('bi-pbe-roles','apply',edit).status_code,400)
        edit['after']={**body['after'],'unit_id':'another'}
        self.assertEqual(self.post('bi-pbe-roles','apply',edit).status_code,200)
        edit['operation_id']=str(uuid4());edit['after']['unit_id']='third'
        self.assertEqual(self.post('bi-pbe-roles','apply',edit).status_code,409)

    def test_each_table_keeps_its_own_backup_and_rejects_foreign_payloads(self):
        for table in ('bi-roles','bi-pbe-roles'):
            body=self.payload(table);self.assertEqual(self.post(table,'apply',body).status_code,200)
        before=self.get('bi-roles','backup').json()
        body=self.payload('bi-pbe-roles');body['after']['unit_id']='new'
        self.assertEqual(self.post('bi-pbe-roles','apply',body).status_code,200)
        self.assertEqual(self.get('bi-roles','backup').json(),before)
        body=self.payload('bi-roles');body['after']['ad_user']='forged'
        self.assertEqual(self.post('bi-roles','apply',body).status_code,400)
        body=self.payload('bi-roles');body['additional_roles']=['OTHER']
        self.assertEqual(self.post('bi-roles','apply',body).status_code,400)

    def test_multi_role_pbe_users_remains_atomic(self):
        body=self.payload('bi-pbe-users');body['additional_roles']=['BI_PBE_101000A']
        self.assertEqual(self.post('bi-pbe-users','apply',body).status_code,200)
        self.assertEqual(len(self.get('bi-pbe-users').json()['items']),2)
        body['operation_id']=str(uuid4());body['after']['role']='NEW'
        self.assertEqual(self.post('bi-pbe-users','apply',body).status_code,409)
        self.assertEqual(len(self.get('bi-pbe-users').json()['items']),2)

    def test_audit_error_rolls_back_data_and_existing_backup(self):
        table='bi-roles';body=self.payload(table)
        self.assertEqual(self.post(table,'apply',body).status_code,200)
        snapshot=self.get(table,'backup').json()
        self.db.fail_audit=True
        body['operation_id']=str(uuid4());body['after']['unit_id']='new'
        self.assertEqual(self.post(table,'apply',body).status_code,503)
        self.assertEqual(len(self.get(table).json()['items']),1)
        self.assertEqual(self.get(table,'backup').json(),snapshot)
