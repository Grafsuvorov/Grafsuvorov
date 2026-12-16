"""Run with FastAPI, SQLAlchemy, PyYAML and httpx installed. No corporate connections."""
import ast
import base64
import copy
from contextlib import contextmanager
from datetime import date
import json
from pathlib import Path
import re
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4
try:
    from fastapi import FastAPI, HTTPException
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine
    from sqlalchemy.pool import StaticPool
    import yaml
except ImportError as error:
    raise unittest.SkipTest('Install tests/requirements-maintenance.txt to run maintenance integration tests') from error
from api.services import support_tables as support
from api.services import key_changes as keys
from api.routers.support import build_support_router
from api.routers.key_changes import build_key_change_router


class Result:
    def __init__(self, rows=(), rowcount=0): self.rows=list(rows);self.rowcount=rowcount
    def mappings(self): return self
    def all(self): return self.rows
    def first(self): return self.rows[0] if self.rows else None
    def scalar(self):
        row=self.first()
        return next(iter(row.values())) if row else None


class Connection:
    def __init__(self, conn, owner): self.conn,self.owner=conn,owner
    def execute(self, query, params=None):
        sql=str(query);self.owner.sql.append(sql)
        if self.owner.fail_audit and sql.startswith('INSERT INTO tech_etl.app_support_change'):
            raise RuntimeError('audit failure')
        if self.owner.fail_backup and sql.startswith('INSERT INTO rls.app_support_bi_users_backup'):
            raise RuntimeError('backup failure')
        if self.owner.fail_restore_insert and sql.startswith('INSERT INTO rls.rls_bi_users'):
            raise RuntimeError('restore insert failure')
        if sql.startswith(('SET LOCAL','LOCK TABLE')):return Result()
        if 'FROM pg_catalog.pg_tables' in sql:
            table=re.search("tablename='([^']+)'",sql)[1]
            schema=re.search("schemaname='([^']+)'",sql)[1]
            return Result([{'exists':1}]) if self.conn.exec_driver_sql(f"SELECT name FROM {schema}.sqlite_master WHERE name=?",(table,)).first() else Result()
        sql=re.sub(r' DISTRIBUTED BY \([^)]*\)','',sql)
        sql=sql.replace('DEFAULT now()','DEFAULT CURRENT_TIMESTAMP')
        sql=sql.replace("created_at < now()-interval '20 minutes'", "created_at < datetime('now','-20 minutes')")
        sql=sql.replace(' ILIKE ', ' LIKE ')
        result=self.conn.exec_driver_sql(sql,params or {})
        if not result.returns_rows:return Result(rowcount=result.rowcount)
        rows=[dict(row) for row in result.mappings().all()]
        for row in rows:
            if 'is_deleted' in row and row['is_deleted'] is not None:row['is_deleted']=bool(row['is_deleted'])
        return Result(rows,result.rowcount)


class DB:
    def __init__(self):
        self.engine=create_engine('sqlite://',poolclass=StaticPool,connect_args={'check_same_thread':False})
        self.sql=[];self.fail_audit=False;self.fail_backup=False;self.fail_restore_insert=False
        with self.engine.begin() as conn:
            for schema in ('rls','tech_etl','pg_catalog','dm'):
                conn.exec_driver_sql(f"ATTACH DATABASE ':memory:' AS {schema}")
            conn.exec_driver_sql('CREATE TABLE rls.rls_bi_users(ad_user TEXT, role TEXT, role_descr TEXT, timestamp DATE, is_deleted BOOLEAN)')
            conn.exec_driver_sql('CREATE TABLE dm.orders(ID INTEGER, NEW_KEY TEXT)')
            conn.exec_driver_sql('INSERT INTO dm.orders VALUES (1,\'A\'),(2,\'B\')')
            conn.exec_driver_sql('CREATE TABLE pg_catalog.pg_class(oid INTEGER,relnamespace INTEGER,relname TEXT,relkind TEXT)')
            conn.exec_driver_sql('CREATE TABLE pg_catalog.pg_namespace(oid INTEGER,nspname TEXT)')
            conn.exec_driver_sql('CREATE TABLE pg_catalog.pg_attribute(attrelid INTEGER,attnum INTEGER,attisdropped BOOLEAN,attname TEXT)')
            conn.exec_driver_sql("INSERT INTO pg_catalog.pg_namespace VALUES(1,'dm')")
            conn.exec_driver_sql("INSERT INTO pg_catalog.pg_class VALUES(1,1,'orders','r')")
            conn.exec_driver_sql("INSERT INTO pg_catalog.pg_attribute VALUES(1,1,0,'ID'),(1,2,0,'NEW_KEY')")
    @contextmanager
    def begin(self):
        with self.engine.begin() as conn:yield Connection(conn,self)
    @contextmanager
    def connect(self):
        with self.engine.connect() as conn:yield Connection(conn,self)
    def rows(self):
        with self.connect() as conn:return conn.execute('SELECT * FROM rls.rls_bi_users').mappings().all()
    def close(self):self.engine.dispose()


def user(request):
    role=request.headers.get('x-test-role')
    if not role:raise HTTPException(401,'Authentication required')
    return SimpleNamespace(email='staff@example.com',role=role)


class SupportTests(unittest.TestCase):
    def setUp(self):
        self.db=DB();self.factory=Mock(return_value=self.db)
        app=FastAPI();app.include_router(build_support_router(user,self.factory))
        self.client=TestClient(app);self.headers={'x-test-role':'support'}
    def tearDown(self):self.client.close();self.db.close()
    def payload(self):
        return dict(operation_id=str(uuid4()),action='insert',before=None,
            after=dict(ad_user='KomlevDA',role='BI_ALL',role_descr='Команда ДЕ',timestamp='2025-03-06',is_deleted=False),
            reason='Обращение 123: доступ BI',confirmation='KomlevDA')
    def call(self,path,payload):return self.client.post('/api/support/tables/bi-users/'+path,json=payload,headers=self.headers)
    def backup(self):
        with self.db.connect() as conn:
            return conn.execute('SELECT * FROM rls.app_support_bi_users_backup ORDER BY ad_user').mappings().all()
    def test_multiple_roles_share_backup_audit_and_safe_replay(self):
        payload=self.payload();payload['additional_roles']=[' BI_READ ']
        preview=self.call('preview',payload)
        self.assertEqual(preview.status_code,200,preview.text)
        self.assertEqual(preview.json()['row_count'],2)
        self.assertEqual([row['role'] for row in preview.json()['rows']],['BI_ALL','BI_READ'])
        self.assertEqual(self.db.rows(),[])
        self.assertEqual(self.call('apply',payload).status_code,200)
        self.assertEqual([row['role'] for row in self.db.rows()],['BI_ALL','BI_READ'])
        self.assertEqual(self.backup(),[])
        self.assertEqual(sum(q.startswith('DELETE FROM rls.app_support_bi_users_backup_state') for q in self.db.sql),1)
        history=self.client.get('/api/support/tables/bi-users/history',headers=self.headers).json()['items']
        self.assertEqual(len(history),1)
        self.assertEqual(history[0]['actor_email'],'staff@example.com')
        self.assertEqual([r['role'] for r in history[0]['after']['rows']],['BI_ALL','BI_READ'])
        self.assertTrue(self.call('apply',payload).json()['replayed'])
        self.assertEqual(len(self.db.rows()),2)
        altered={**payload,'additional_roles':['OTHER']}
        self.assertEqual(self.call('apply',altered).status_code,409)

    def test_multiple_roles_conflict_never_partially_adds(self):
        initial=self.payload();self.assertEqual(self.call('apply',initial).status_code,200)
        payload=self.payload();payload['after']['role']='NEW_ROLE';payload['additional_roles']=['BI_ALL']
        self.assertEqual(self.call('preview',payload).status_code,409)
        self.assertEqual(self.call('apply',payload).status_code,409)
        self.assertEqual([r['role'] for r in self.db.rows()],['BI_ALL'])
        self.assertEqual(self.backup(),[])

    def test_multiple_roles_roll_back_on_second_insert_or_audit_failure(self):
        payload=self.payload();payload['additional_roles']=['BI_READ']
        original=Connection.execute
        def fail_second(connection, query, params=None):
            if str(query).startswith('INSERT INTO rls.rls_bi_users') and params.get('role')=='BI_READ':
                raise RuntimeError('second insert failed')
            return original(connection,query,params)
        with patch.object(Connection,'execute',fail_second):
            self.assertEqual(self.call('apply',payload).status_code,503)
        self.assertEqual(self.db.rows(),[])
        self.db.fail_audit=True
        self.assertEqual(self.call('apply',payload).status_code,503)
        self.assertEqual(self.db.rows(),[])
        self.db.fail_audit=False
        self.assertEqual(self.call('apply',payload).status_code,200)
        self.assertEqual(len(self.db.rows()),2)
        self.assertEqual(self.backup(),[])

    def test_multiple_roles_validation_and_authorization(self):
        for extra in (['BI_ALL'],[' '],['bad\nrole'],['x']*20):
            payload=self.payload();payload['additional_roles']=extra
            self.assertIn(self.call('apply',payload).status_code,(400,422))
        payload=self.payload();payload['additional_roles']=['BI_READ']
        for role in ('analyst','viewer'):
            response=self.client.post('/api/support/tables/bi-users/apply',json=payload,headers={'x-test-role':role})
            self.assertEqual(response.status_code,403)
        payload['action']='update';payload['before']=payload['after']
        self.assertEqual(self.call('apply',payload).status_code,400)
        self.assertEqual(self.db.rows(),[])

    def test_backup_replaces_full_snapshot_and_replay_does_not_replace_it(self):
        first=self.payload()
        self.assertEqual(self.call('apply',first).status_code,200)
        self.assertEqual(self.backup(),[])  # The initial table was empty.
        second=self.payload();second['after']['ad_user']='Other';second['confirmation']='Other'
        self.assertEqual(self.call('apply',second).status_code,200)
        initial_backup=self.backup()
        self.assertEqual([r['ad_user'] for r in initial_backup],['KomlevDA'])
        self.assertEqual(initial_backup[0]['backup_operation_id'],second['operation_id'])
        self.assertEqual(initial_backup[0]['backup_actor_email'],'staff@example.com')
        edit={**first,'operation_id':str(uuid4()),'action':'update','before':first['after'],
              'after':{**first['after'],'is_deleted':True}}
        self.assertEqual(self.call('preview',edit).status_code,200)
        self.assertEqual(self.backup(),initial_backup)
        self.assertEqual(self.call('apply',edit).status_code,200)
        snapshot=self.backup()
        self.assertEqual([r['ad_user'] for r in snapshot],['KomlevDA','Other'])
        self.assertFalse(snapshot[0]['is_deleted'])
        self.assertTrue(self.db.rows()[0]['is_deleted'])
        self.assertTrue(self.call('apply',edit).json()['replayed'])
        self.assertEqual(self.backup(),snapshot)
    def test_backup_and_data_roll_back_on_backup_or_audit_failure(self):
        first=self.payload();self.assertEqual(self.call('apply',first).status_code,200)
        second=self.payload();second['after']['ad_user']='Other';second['confirmation']='Other'
        self.assertEqual(self.call('apply',second).status_code,200)
        snapshot=self.backup();live=self.db.rows()
        for failure in ('fail_backup','fail_audit'):
            fresh=self.payload();fresh['after']['ad_user']='Third';fresh['confirmation']='Third'
            setattr(self.db,failure,True)
            self.assertEqual(self.call('apply',fresh).status_code,503)
            setattr(self.db,failure,False)
            self.assertEqual(self.backup(),snapshot)
            self.assertEqual(self.db.rows(),live)
    def restore_preview(self):
        return self.client.get('/api/support/tables/bi-users/backup',headers=self.headers).json()
    def restore_body(self, snapshot):
        return dict(operation_id=str(uuid4()),backup_hash=snapshot['backup_hash'],current_hash=snapshot['current_hash'],
                    reason='Восстановить ошибочно изменённые данные',confirmation='rls.rls_bi_users')
    def test_restore_empty_backup_is_valid_audited_and_replay_safe(self):
        self.assertFalse(self.restore_preview()['available'])
        self.assertEqual(self.call('apply',self.payload()).status_code,200)
        snapshot=self.restore_preview()
        self.assertTrue(snapshot['available']);self.assertEqual(snapshot['backup_count'],0)
        body=self.restore_body(snapshot)
        self.assertEqual(self.call('restore',body).status_code,200)
        self.assertEqual(self.db.rows(),[])
        saved=self.backup();self.assertEqual(saved[0]['ad_user'],'KomlevDA')
        self.assertTrue(self.call('restore',body).json()['replayed'])
        self.assertEqual(self.backup(),saved)
        log=self.client.get('/api/support/tables/bi-users/history',headers=self.headers).json()['items']
        restored=next(row for row in log if row['action']=='restore')
        self.assertEqual(restored['before']['row_count'],1)
        self.assertEqual(restored['after']['row_count'],0)
        # Restoring again reverses the restore, including all five original fields.
        self.assertEqual(self.call('restore',self.restore_body(self.restore_preview())).status_code,200)
        self.assertEqual(support.clean_row(self.db.rows()[0]),self.payload()['after'])
    def test_restore_rejects_stale_backup_or_live_data_and_wrong_confirmation(self):
        self.call('apply',self.payload())
        body=self.restore_body(self.restore_preview())
        self.assertEqual(self.call('restore',{**body,'confirmation':'yes'}).status_code,400)
        with self.db.begin() as conn:
            conn.execute("UPDATE rls.rls_bi_users SET role_descr='external edit'")
        self.assertEqual(self.call('restore',body).status_code,409)
        body=self.restore_body(self.restore_preview())
        other=self.payload();other['after']['ad_user']='Other';other['confirmation']='Other'
        self.call('apply',other)
        self.assertEqual(self.call('restore',body).status_code,409)
        self.assertEqual(len(self.db.rows()),2)
    def test_restore_rollback_on_failure_and_role_gate(self):
        self.call('apply',self.payload())
        # Add a second row so restoration inserts a nonempty backup.
        other=self.payload();other['after']['ad_user']='Other';other['confirmation']='Other'
        self.call('apply',other)
        body=self.restore_body(self.restore_preview());live=self.db.rows();saved=self.backup()
        for failure in ('fail_backup','fail_audit','fail_restore_insert'):
            setattr(self.db,failure,True)
            self.assertEqual(self.call('restore',body).status_code,503)
            setattr(self.db,failure,False)
            self.assertEqual(self.db.rows(),live);self.assertEqual(self.backup(),saved)
        for role in ('analyst','engineer'):
            response=self.client.post('/api/support/tables/bi-users/restore',json=body,headers={'x-test-role':role})
            self.assertEqual(response.status_code,403)
        self.headers={'x-test-role':'admin'}
        self.assertEqual(self.call('restore',body).status_code,200)
        self.assertEqual(len(self.db.rows()),1)
    def test_restore_preserves_nulls_and_duplicate_rows(self):
        with self.db.begin() as conn:
            conn.execute('INSERT INTO rls.rls_bi_users(ad_user) VALUES (NULL),(NULL)')
        self.call('apply',self.payload())
        self.assertEqual(self.call('restore',self.restore_body(self.restore_preview())).status_code,200)
        self.assertEqual(self.db.rows(),[{k:None for k in support.COLUMNS}]*2)
    def test_role_gate_unknown_table_and_extra_fields(self):
        for role in ('analyst','engineer'):
            self.assertEqual(self.client.get('/api/support/tables',headers={'x-test-role':role}).status_code,403)
        self.assertEqual(self.client.get('/api/support/tables').status_code,401)
        self.assertEqual(self.client.get('/api/support/tables/not-allowed',headers=self.headers).status_code,404)
        self.factory.assert_not_called()
        body=self.payload();body['actor_email']='forged@example.com'
        self.assertEqual(self.call('apply',body).status_code,422)
    def test_insert_is_audited_and_same_operation_is_idempotent(self):
        body=self.payload()
        self.assertEqual(self.call('preview',body).status_code,200)
        self.assertEqual(self.db.rows(),[])
        self.assertEqual(self.call('apply',body).status_code,200)
        response=self.call('apply',body)
        self.assertTrue(response.json()['replayed'])
        self.assertEqual(len(self.db.rows()),1)
        history=self.client.get('/api/support/tables/bi-users/history',headers=self.headers).json()['items']
        self.assertEqual(len(history),1)
        self.assertEqual(history[0]['actor_email'],'staff@example.com')
        self.assertEqual(history[0]['after']['ad_user'],'KomlevDA')
        self.assertIsNone(history[0]['before'])
        self.assertIn('LOCK TABLE rls.rls_bi_users IN EXCLUSIVE MODE',self.db.sql)
    def test_update_snapshot_duplicate_and_audit_rollback(self):
        body=self.payload();self.call('apply',body)
        old=body['after'];edit={**body,'operation_id':str(uuid4()),'action':'update','before':old,'after':{**old,'is_deleted':True}}
        self.assertEqual(self.call('apply',edit).status_code,200)
        stale={**edit,'operation_id':str(uuid4()),'after':{**old,'role_descr':'Новая команда'}}
        self.assertEqual(self.call('apply',stale).status_code,409)
        self.assertEqual(self.call('apply',{**body,'operation_id':str(uuid4())}).status_code,409)
        self.db.fail_audit=True
        fresh=self.payload();fresh['after']['ad_user']='Other';fresh['confirmation']='Other'
        self.assertEqual(self.call('apply',fresh).status_code,503)
        self.assertEqual(len(self.db.rows()),1)
        self.assertTrue(self.db.rows()[0]['is_deleted'])
    def test_confirmation_id_reuse_and_sql_injection_are_safe(self):
        body=self.payload();body['confirmation']='wrong'
        self.assertEqual(self.call('apply',body).status_code,400)
        body['confirmation']='KomlevDA';body['after']['role']="BI'; DROP TABLE rls.rls_bi_users; --"
        self.assertEqual(self.call('apply',body).status_code,200)
        changed=copy.deepcopy(body);changed['after']['role_descr']='different'
        self.assertEqual(self.call('apply',changed).status_code,409)
        self.assertEqual(self.db.rows()[0]['role'],body['after']['role'])
    def test_distribution_key_is_never_in_update_set(self):
        body=self.payload();self.call('apply',body)
        changed={**body,'operation_id':str(uuid4()),'action':'update','before':body['after'],
                 'after':{**body['after'],'role':'BI_OTHER'}}
        self.assertEqual(self.call('apply',changed).status_code,200)
        statements=[sql for sql in self.db.sql if sql.startswith('UPDATE rls.rls_bi_users')]
        self.assertTrue(statements)
        self.assertNotIn('ad_user=',statements[-1].split('WHERE')[0])
        changed['after']['ad_user']='OtherLogin'
        changed['confirmation']='OtherLogin'
        changed['operation_id']=str(uuid4())
        self.assertEqual(self.call('apply',changed).status_code,400)

    def test_ambiguous_pair_never_updates_multiple_rows(self):
        with self.db.begin() as conn:
            conn.execute("INSERT INTO rls.rls_bi_users VALUES ('A','R','one',NULL,0),('A','R','two',NULL,0)")
        body=self.payload();body.update(action='update',before=dict(ad_user='A',role='R',role_descr='one',timestamp=None,is_deleted=False))
        body['after']={**body['before'],'role_descr':'changed'};body['confirmation']='A'
        self.assertEqual(self.call('apply',body).status_code,409)
        self.assertEqual(len(self.db.rows()),2)


class KeyTests(unittest.TestCase):
    def setUp(self):
        self.db=DB();self.actor=SimpleNamespace(email='staff@example.com',role='analyst')
        self.issue=Mock(return_value={'issue_id':'DWH-123','link':'https://yt.example/issue/DWH-123'})
        self.repo={'project':'dwh/dbt','token':'SECRET','api_url':'https://git.example/api/v4','ssl_verify':True,'target_branch':'main'}
        self.registry='relation:\n  schema_name: dm\n  table_name: orders\n  unique_key:\n    - "ID"\n  source:\n    source_filter: \'x > 0\'\n  tags: [dm, DAILY]\ndq:\n  - check_type: duplicates\n'
        self.context=Mock(return_value={'old_keys':{'dbt':['ID']},'repositories':{'dbt':self.repo},'files':[
            {'repository':'dbt','path':'registry.yml','kind':'dbt','before':self.registry},
            {'repository':'dbt','path':'dq.sql','kind':'dq','before':keys.build_duplicates_model({'key_attributes':['ID']})}]})
        @contextmanager
        def source(mode):yield self.db
        self.service=keys.KeyChanges(self.db,source,self.context,self.issue)
    def tearDown(self):self.db.close()
    def preview(self):return self.service.preview(self.actor,'khd','dm','orders',['NEW_KEY'],'Изменить ключ по заявке','Финансы')
    def test_created_issue_explains_old_new_key_and_checked_data(self):
        preview = self.preview()
        with patch.object(keys, 'publish', return_value={'mr_url':'https://git.example/mr/1'}):
            result = self.service.apply(self.actor, preview['operation_id'])
        self.assertEqual(result['issue']['issue_id'], 'DWH-123')
        actor, plan = self.issue.call_args.args
        text = keys.key_change_description(actor, plan)
        self.assertIn('**Объект:** `dm.orders`', text)
        self.assertIn('dbt: `ID`', text)
        self.assertIn('**Станет:** `NEW_KEY`', text)
        self.assertIn('Изменить ключ по заявке', text)
        self.assertIn('Строк: 2.', text)
        self.assertIn('Групп дублей: 0.', text)
        self.assertIn('registry.yml', text)
    def test_preview_keeps_source_tags_and_never_touches_business_data(self):
        preview=self.preview();self.assertTrue(preview['valid']);self.assertEqual(preview['checks']['duplicate_groups'],0)
        self.issue.assert_not_called()
        with self.db.connect() as conn:
            plan=conn.execute('SELECT plan FROM tech_etl.app_key_change_request').scalar()
        self.assertNotIn('SECRET',plan)
        modified=yaml.safe_load(json.loads(plan)['files'][0]['after'])
        self.assertEqual(modified['relation']['unique_key'],['NEW_KEY'])
        self.assertEqual(modified['relation']['source'],{'source_filter':'x > 0'})
        self.assertEqual(modified['relation']['tags'],['dm','DAILY'])
        self.assertFalse(any('ALTER TABLE' in q or 'UPDATE dm.orders' in q for q in self.db.sql))
    def test_quoted_target_is_resolved_without_changing_case(self):
        result=self.service.inspect('khd','"dm"','"orders"')
        self.assertEqual((result['schema'],result['table']),('dm','orders'))

    def test_duplicates_and_nulls_allowed_but_bad_columns_and_noop_blocked(self):
        with self.db.begin() as conn:conn.execute("UPDATE dm.orders SET NEW_KEY='A'")
        preview = self.preview()
        self.assertTrue(preview['valid'])
        self.assertEqual(preview['checks']['duplicate_groups'], 1)
        with self.db.begin() as conn:conn.execute('UPDATE dm.orders SET NEW_KEY=NULL WHERE ID=2')
        preview=self.preview()
        self.assertTrue(preview['valid'])
        self.assertEqual(preview['checks']['null_rows'], 1)
        with self.assertRaises(ValueError):
            self.service.preview(self.actor,'khd','dm','orders',['NOT_A_COLUMN'],'request','Finance')
        with self.assertRaises(ValueError):keys.make_plan(self.context.return_value,'khd','dm','orders',['ID'],'reason','Finance')
        self.issue.assert_not_called()
    def test_existing_duplicates_do_not_prevent_task_creation(self):
        with self.db.begin() as conn:conn.execute("UPDATE dm.orders SET NEW_KEY='A'")
        operation=self.preview()['operation_id']
        with patch.object(keys, 'publish', return_value={'mr_url':'https://git/mr/1'}):
            result=self.service.apply(self.actor, operation)
        self.assertEqual(result['issue']['issue_id'], 'DWH-123')
        self.issue.assert_called_once()

    def test_existing_nulls_do_not_prevent_task_creation(self):
        with self.db.begin() as conn:conn.execute('UPDATE dm.orders SET NEW_KEY=NULL WHERE ID=2')
        operation=self.preview()['operation_id']
        with patch.object(keys, 'publish', return_value={'mr_url':'https://git/mr/1'}):
            result=self.service.apply(self.actor, operation)
        self.assertEqual(result['issue']['issue_id'], 'DWH-123')
        self.issue.assert_called_once()

    def test_repeated_apply_returns_same_task_and_partial_delivery_resumes(self):
        preview=self.preview();operation=preview['operation_id']
        with patch.object(keys,'publish',side_effect=RuntimeError('Git unavailable')):
            result=self.service.apply(self.actor,operation)
        self.assertIn('delivery_error',result);self.issue.assert_called_once()
        with patch.object(keys,'publish',return_value={'mr_url':'https://git/mr/1'}):
            result=self.service.apply(self.actor,operation)
            self.assertEqual(result['merge_requests'][0]['mr_url'],'https://git/mr/1')
            self.assertEqual(self.service.apply(self.actor,operation),result)
        self.issue.assert_called_once()
    def test_unauthorized_owner_stale_metadata_and_uncertain_youtrack_never_retry_post(self):
        operation=self.preview()['operation_id']
        with self.assertRaises(ValueError):self.service.apply(SimpleNamespace(email='other@example.com'),operation)
        self.context.return_value['files'][0]['before']=self.registry+'# changed\n'
        with self.assertRaisesRegex(ValueError,'Metadata изменились'):self.service.apply(self.actor,operation)
        self.issue.assert_not_called()
        self.context.return_value['files'][0]['before']=self.registry
        operation=self.preview()['operation_id'];self.issue.side_effect=TimeoutError()
        with self.assertRaisesRegex(ValueError,'не подтверждено'):self.service.apply(self.actor,operation)
        with self.assertRaisesRegex(ValueError,'Повторное создание заблокировано'):self.service.apply(self.actor,operation)
        self.issue.assert_called_once()
    def test_data_are_checked_again_before_youtrack(self):
        operation=self.preview()['operation_id']
        with self.db.begin() as conn:conn.execute("UPDATE dm.orders SET NEW_KEY='A'")
        with patch.object(keys, 'publish', return_value={'mr_url':'https://git/mr/1'}):
            result = self.service.apply(self.actor, operation)
        self.assertEqual(result['issue']['issue_id'], 'DWH-123')
        self.issue.assert_called_once()

    def test_nulls_after_preview_do_not_prevent_creation(self):
        operation=self.preview()['operation_id']
        with self.db.begin() as conn:conn.execute('UPDATE dm.orders SET NEW_KEY=NULL WHERE ID=2')
        with patch.object(keys, 'publish', return_value={'mr_url':'https://git/mr/1'}):
            result=self.service.apply(self.actor, operation)
        self.assertEqual(result['issue']['issue_id'], 'DWH-123')
        self.issue.assert_called_once()
        self.assertEqual(self.issue.call_args.args[1]['checks']['null_rows'], 1)
    def test_gitlab_uses_revision_and_rejects_races(self):
        f={'path':'registry.yml','before':'old','after':'new'}
        calls=[]
        def git(**kw):
            calls.append(kw)
            if kw['path'].startswith('repository/files/'):
                return {'last_commit_id':'c1','content':base64.b64encode(b'old').decode()}
            if kw['path']=='merge_requests':return [{'web_url':'https://git/mr/1'}]
            return {}
        with patch.object(keys,'resource_exists',return_value=False),patch.object(keys,'file_content',return_value='old'),patch.object(keys,'_gitlab_json_request',side_effect=git):
            keys.publish(self.repo,'DWH-123',[f],'staff@example.com')
        commit=next(c for c in calls if c['path']=='repository/commits')
        self.assertEqual(commit['payload']['actions'][0]['last_commit_id'],'c1')
        self.assertEqual(commit['payload']['start_branch'],'main')
        with patch.object(keys,'resource_exists',return_value=False),patch.object(keys,'file_content',return_value='concurrent'),patch.object(keys,'_gitlab_json_request') as git_mock:
            with self.assertRaisesRegex(ValueError,'изменился'):keys.publish(self.repo,'DWH-123',[f],'staff@example.com')
            git_mock.assert_not_called()
    def test_yaml_indentless_keys_and_api_rejects_client_plan(self):
        original='table_id: 7\nkey_attributes:\n- OLD\nsql_query_insert_init: original.sql\n'
        updated=keys.replace_key(original,'key_attributes',['NEW_KEY'])
        self.assertEqual(yaml.safe_load(updated),{'table_id':7,'key_attributes':['NEW_KEY'],'sql_query_insert_init':'original.sql'})
        app=FastAPI();app.include_router(build_key_change_router(user,lambda:self.service))
        with TestClient(app) as client:
            self.assertEqual(client.post('/api/key-changes/apply',json={'operation_id':str(uuid4())}).status_code,401)
            self.assertEqual(client.post('/api/key-changes/apply',headers={'x-test-role':'support'},json={'operation_id':str(uuid4()),'plan':{'forged':True}}).status_code,422)



class AccessAndContextTests(unittest.TestCase):
    def load_function(self,name,namespace):
        path='api/auth.py' if name in ('register','create_user') else 'api/main.py'
        node=next(n for n in ast.parse(Path(path).read_text()).body if isinstance(n,ast.FunctionDef) and n.name==name)
        node.decorator_list=[]
        exec(compile(ast.Module(body=[node],type_ignores=[]),path,'exec'),namespace)
        return namespace[name]

    def test_support_is_admin_assigned_and_cannot_self_register(self):
        from fastapi import status
        created=Mock(return_value=SimpleNamespace(id=1,email='new@example.com',username='New',role='support'))
        ns=dict(UserRegister=object,UserCreate=object,Request=object,AUTH_ALLOW_REGISTER=True,
            ALLOWED_ROLES={'analyst','engineer','admin','support'},status=status,HTTPException=HTTPException,
            _get_user_by_email=lambda _:None,_create_user=created,_write_audit_event=Mock(),
            _create_access_token=lambda *args:'test-token',TokenResponse=lambda **kw:kw,UserMe=lambda **kw:kw,
            get_current_user_from_request=lambda _:SimpleNamespace(role='admin'))
        register=self.load_function('register',ns)
        payload=SimpleNamespace(email='new@example.com',username='New',password='password',role='support')
        with self.assertRaises(HTTPException) as error:register(payload,None)
        self.assertEqual(error.exception.status_code,403);created.assert_not_called()
        create=self.load_function('create_user',ns)
        self.assertEqual(create(payload,None)['role'],'support')
        ns['get_current_user_from_request']=lambda _:SimpleNamespace(role='analyst')
        with self.assertRaises(HTTPException):create(payload,None)

    def test_missing_dev_url_never_returns_production_fallback(self):
        ns=dict(DEV_DATABASE_URL='',dev_engine=object(),HTTPException=HTTPException)
        get=self.load_function('_support_dev_engine',ns)
        with self.assertRaises(HTTPException) as error:get()
        self.assertEqual(error.exception.status_code,503)
        ns['DEV_DATABASE_URL']='dev-only'
        self.assertIs(get(),ns['dev_engine'])

    def test_key_context_respects_ohd_and_mixed_entity_metadata_ownership(self):
        class Engine:
            @contextmanager
            def connect(self):
                yield SimpleNamespace(execute=lambda *a,**k:Result([{'entity_name':'LEGACY'},{'entity_name':'MOVED'}]))
        registry='relation:\n  schema_name: dm\n  table_name: orders\n  unique_key: [ID]\n  entity: [MOVED]\n'
        ns=dict(engine=Engine(),TABLE_TABLES_META='tech_etl.tables_meta',TABLE_ENTITIES_META='tech_etl.entities_meta',
            text=lambda sql:sql,DbtEntityLookup=lambda _:lambda name:name=='MOVED',
            _parse_gitlab_project=lambda p:p,DBT_GITLAB_PROJECT='khd/dbt',DBT_GITLAB_TOKEN='khd-dbt',
            GITLAB_API_URL='https://khd/api/v4',GITLAB_SSL_VERIFY=True,DBT_GITLAB_TARGET_BRANCH='main',
            GITLAB_PROJECT='khd/etl',GITLAB_TOKEN='etl-token',PROTOTYPE_ETL_BASE_BRANCH='master',PROTOTYPE_ETL_TARGET_BRANCH='release',
            _prototype_review_yaml_repo_path=lambda e,s,t:f'meta/{e}/{s}/{t}.yml',yaml=yaml,
            source_load_entity_names=lambda value:value.split(','),
            ohd_settings=lambda:dict(project='ohd/dbt',token='ohd-token',api_url='https://ohd/api/v4',ssl_verify=False),
            __package__='api')
        read=Mock(side_effect=lambda **kw:'table_schema: dm\ntable_name: orders\nkey_attributes: [ID]\n' if kw['project']=='khd/etl' else registry if kw['file_path'].endswith('.yml') else keys.build_duplicates_model({'key_attributes':['ID']}))
        ns['_prototype_gitlab_file_content']=read
        ns['_gitlab_json_request']=Mock(return_value=[])
        context=self.load_function('_key_change_context',ns)
        result=context('khd','dm','orders')
        self.assertEqual(set(result['repositories']),{'dbt','etl'})
        self.assertEqual(result['repositories']['etl']['target_branch'],'release')
        self.assertEqual(result['repositories']['etl']['base_branch'],'master')
        self.assertTrue(any('/LEGACY/' in f['path'] for f in result['files']))
        self.assertFalse(any(f['repository']=='etl' and '/MOVED/' in f['path'] for f in result['files']))
        read.reset_mock();ns['engine']=SimpleNamespace(connect=Mock(side_effect=AssertionError('No KHD calls')))
        result=context('ohd','dm','orders')
        self.assertEqual(set(result['repositories']),{'dbt'})
        self.assertTrue(all(call.kwargs['project']=='ohd/dbt' for call in read.call_args_list))

if __name__=='__main__':unittest.main()
