from __future__ import annotations

import ast
from dataclasses import fields
import re
import sys
import types
import unittest
from pathlib import Path
from types import SimpleNamespace
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

sqlalchemy_stub = types.ModuleType("sqlalchemy")
sqlalchemy_stub.create_engine = lambda *args, **kwargs: None
sqlalchemy_stub.text = lambda value: value
sys.modules.setdefault("sqlalchemy", sqlalchemy_stub)

yaml_stub = types.ModuleType("yaml")
yaml_stub.SafeDumper = object
yaml_stub.dump = lambda *args, **kwargs: ""
yaml_stub.safe_load = lambda *args, **kwargs: {}
sys.modules.setdefault("yaml", yaml_stub)

dotenv_stub = types.ModuleType("dotenv")
dotenv_stub.load_dotenv = lambda *args, **kwargs: None
sys.modules.setdefault("dotenv", dotenv_stub)

import api.services.entity_dev_meta as entity_dev_meta
import api.services.prototype_review_delivery as prototype_review_delivery
import api.services.stg_source_loader as stg_source_loader
from api.services.prototype_review_variants import variant_groups, apply_variant_mappings, validate_issue_variants
import api.services.prototype_review as prototype_review
import api.services.prototype_review_workflow as prototype_review_workflow
from api.services.entity_dev_meta import (
    _automatic_source_id,
    _build_default_yaml,
    _build_depends_on,
    _build_generated_yaml,
    _next_table_id,
    _reserve_next_table_id,
    validate_entity_dev_meta_bundle,
)
from api.services.meta_workspace import _read_branch_gp_sql_from_yaml
from api.services.prototype_review import (
    build_review_execution_plan,
    create_ytrack_issue,
    link_ytrack_issues,
    extract_sql_dependencies,
    infer_review_targets,
    infer_removed_table_targets,
    find_ytrack_release_slots,
    get_ytrack_issue_context,
    load_merge_request_sql_bundle,
)
from api.services.prototype_review_workflow import (
    PrototypeReviewWorkflowDependencies,
    build_prototype_review_result,
)
from api.services.prototype_review_issue_delivery import (
    PrototypeIssueDeliveryDependencies,
    deliver_prototype_issue,
)
from api.services.prototype_review_dbt import (
    dbt_duplicates_path,
    dbt_nulls_path,
    dbt_registry_path,
    parse_duplicates_filter,
    yaml_repo_path,
)
from api.services.prototype_review_issue_workflow import (
    PrototypeIssueWorkflowDependencies,
    create_prototype_review_issue,
)
from api.services.prototype_review_item import (
    PrototypeReviewItemDependencies,
    resolve_prototype_review_item,
)
from api.services.stg_source_loader import _parse_output, _primary_key_expression, source_loader_parameters_from_sql


class PrototypeReviewWorkflowTests(unittest.TestCase):
    def test_parses_existing_duplicates_filter_from_registry(self) -> None:
        content = '''
relation:
  schema_name: dict_dds
  table_name: toro_technical_place
dq:
  - check_type: "duplicates"
    detail_store_flag: true
    detail_store_limit: null
    filter: "deleted_flag is false"
'''
        self.assertEqual(parse_duplicates_filter(content), "deleted_flag is false")

    def test_source_loader_normalizes_compound_primary_key(self) -> None:
        self.assertEqual(
            _primary_key_expression('"VBELN" || "MANDT"'),
            '"VBELN" || "MANDT"',
        )
        self.assertEqual(
            _primary_key_expression("VBELN, MANDT"),
            '"VBELN" || "MANDT"',
        )
        with self.assertRaisesRegex(ValueError, "Первичный ключ"):
            _primary_key_expression("")

    def test_source_loader_restores_parameters_from_recreate_sql(self) -> None:
        params = source_loader_parameters_from_sql("""
            select tech_etl.etl_source_to_greenplum_new(
                v_source_schema_name := 'SAPSR3',
                v_source_table_name := '/RUSAL/LEPORT',
                v_fields_list := 'MANDT,BL',
                v_distribution_field := 'RN',
                v_pk := '"CONTAINER" || "MANDT"'
            );
        """)
        self.assertEqual(params["source_schema_name"], "SAPSR3")
        self.assertEqual(params["source_table_name"], "/RUSAL/LEPORT")
        self.assertEqual(params["distribution_field"], "RN")
        self.assertEqual(params["primary_key"], '"CONTAINER" || "MANDT"')

    def test_source_loader_uses_function_call_not_temporary_ddl_for_recreate_sql(self) -> None:
        parsed = _parse_output([
            'NOTICE: DDL CREATE TABLE: DROP TABLE IF EXISTS STG."LIKP"; create table STG."LIKP" (...);',
            'NOTICE: DML INSERT QUERY: INSERT INTO STG."LIKP" SELECT * FROM RAW_EXT."LIKP_READ";',
            'NOTICE: Value: 28549856',
            'NOTICE: Status: data was inserted to the target table',
            'NOTICE: QUERY CREATE WITH FIELDS: select tech_etl.etl_source_to_greenplum_new(v_source_schema_name := \'SAPSR3\');',
        ], "stg", "LIKP")
        self.assertEqual(
            parsed["recreate_sql"],
            "select tech_etl.etl_source_to_greenplum_new(v_source_schema_name := 'SAPSR3');",
        )
        self.assertEqual(parsed["insert_sql"], 'INSERT INTO STG."LIKP" SELECT * FROM RAW_EXT."LIKP_READ";')

    def test_builds_warning_result_for_deleted_file_without_dev_execution(self) -> None:
        captured = {}

        def load_bundle(**kwargs):
            captured.update(kwargs)
            return {
                "mr": {"iid": 17},
                "files": [],
                "deleted_files": [{"path": "dds/dds.old_table.sql"}],
            }

        dependencies = PrototypeReviewWorkflowDependencies(
            load_bundle=load_bundle,
            get_meta_and_index=lambda: ([], {}),
            resolve_item=lambda **_kwargs: {},
            execute_review=lambda **_kwargs: ([], []),
            gitlab_api_url="https://gitlab.example/api/v4",
            gitlab_project="etl/project",
            gitlab_token="token",
            gitlab_ssl_verify=True,
            analyst_gitlab_project="analyst/project",
            dev_database_url="postgresql://dev",
        )
        payload = SimpleNamespace(
            mr_input="17",
            task_text="",
            issue_summary="Review prototype",
            dependent_views=[],
            linked_issues=[],
            release_date="",
            direction="",
            business_key_changed=None,
            entity_name="",
        )

        result = build_prototype_review_result(payload, None, dependencies=dependencies)

        self.assertEqual(result["status"], "warning")
        self.assertEqual(result["deleted_files"], [{"path": "dds/dds.old_table.sql"}])
        self.assertIn("Удалённый SQL-файл", result["validation_warnings"][0])
        self.assertEqual(result["task_context"]["summary"], "Review prototype")
        self.assertEqual(captured["default_project"], "analyst/project")

    def test_resolves_review_item_without_collecting_dependencies(self) -> None:
        resolved = []

        def resolve_item(**kwargs):
            resolved.append(kwargs)
            return {
                "target_fqn": kwargs["target_fqn"],
                "object_type": "TABLE",
                "requires_user_input": False,
                "warnings": [],
            }

        dependencies = PrototypeReviewWorkflowDependencies(
            load_bundle=lambda **_kwargs: {"mr": {}, "files": [], "deleted_files": []},
            get_meta_and_index=lambda: ([{"table_schema": "dds"}], {}),
            resolve_item=resolve_item,
            execute_review=lambda **_kwargs: ([], []),
            gitlab_api_url="https://gitlab.example/api/v4",
            gitlab_project="etl/project",
            gitlab_token="token",
            gitlab_ssl_verify=True,
            analyst_gitlab_project="analyst/project",
            dev_database_url="postgresql://dev",
        )
        payload = SimpleNamespace(
            mr_input="17",
            task_text="",
            issue_summary="",
            dependent_views=[],
            linked_issues=[],
            release_date="",
            direction="",
            business_key_changed=None,
            entity_name="",
        )
        target = {
            "item_id": "dds.orders::TABLE",
            "target_fqn": "dds.orders",
            "path": "dds/dds.orders.sql",
            "paths": ["dds/dds.orders.sql"],
            "object_type": "TABLE",
        }

        with patch.object(prototype_review_workflow, "infer_review_targets", return_value=[target]):
            result = build_prototype_review_result(payload, None, dependencies=dependencies)

        self.assertEqual(resolved[0]["target_fqn"], "dds.orders")
        self.assertEqual(result["review_items"][0]["dependencies"], [])


class PrototypeIssueDeliveryTests(unittest.TestCase):
    def test_publishes_dbt_changes_and_attaches_mr_to_issue(self) -> None:
        published = []
        comments = []

        def forbidden(**_kwargs):
            raise AssertionError("metadata delivery should not run without review items")

        def publish_dbt(**kwargs):
            published.append(kwargs)
            return {
                "mr_url": "https://gitlab.example/dbt/-/merge_requests/5",
                "branch_name": "feature/DWH-17",
                "target_branch": "main",
            }

        dependencies = PrototypeIssueDeliveryDependencies(
            collect_target_sql=forbidden,
            save_gp_bundle=forbidden,
            save_file=forbidden,
            delete_object=forbidden,
            create_meta_mr=forbidden,
            publish_dbt=publish_dbt,
            add_comment=lambda **kwargs: comments.append(kwargs),
            yaml_repo_path=lambda *_args: "unused.yml",
            engine=None,
            base_dir=Path("."),
            dev_entity_root=Path("entity"),
            dev_click_root=Path("click"),
            entity_git_repo="meta",
            entity_git_root="entity",
            click_git_root="click",
            workspace_root="workspace",
            base_branch="main",
            target_branch="release",
            gitlab_api_url="https://gitlab.example/api/v4",
            gitlab_project="etl/project",
            gitlab_token="token",
            gitlab_ssl_verify=True,
            youtrack_url="https://youtrack.example",
            youtrack_token="yt-token",
            youtrack_ssl_verify=True,
        )

        result = deliver_prototype_issue(
            issue_result={"issue_id": "DWH-17", "raw": {"id": "2-17"}},
            review_items=[],
            bundle={"files": [], "deleted_files": []},
            user=SimpleNamespace(email="engineer@example.com", username="engineer"),
            dependencies=dependencies,
        )

        self.assertEqual(published[0]["task_id"], "DWH-17")
        self.assertEqual(published[0]["author"], "engineer@example.com")
        self.assertTrue(result["dbt_registry"]["task_link_attached"])
        self.assertEqual(comments[0]["issue_id"], "DWH-17")
        self.assertIn("MR с SQL объектов", comments[0]["text"])

    def test_new_object_delivery_writes_sql_bundle_and_replica_yaml(self) -> None:
        saved_files = []
        saved_bundles=[]

        def forbidden(**_kwargs):
            raise AssertionError("Prototype Review must not publish SQL scripts")

        def save_file(**kwargs):
            saved_files.append(kwargs)
            return {
                "file_path": kwargs["file_path"],
                "branch_name": kwargs["branch_name"],
                "committed": True,
                "changed_files": [kwargs["file_path"]],
            }

        dependencies = PrototypeIssueDeliveryDependencies(
            collect_target_sql=_load_collect_target_sql(),
            save_gp_bundle=lambda **kwargs: saved_bundles.append(kwargs) or {'branch_name':kwargs['branch_name']},
            save_file=save_file,
            delete_object=forbidden,
            create_meta_mr=lambda **_kwargs: {},
            publish_dbt=lambda **_kwargs: {},
            add_comment=lambda **_kwargs: None,
            yaml_repo_path=lambda entity, schema, table: f"meta/{entity}/{schema}/{table}/meta_data_file.yaml",
            engine=None,
            base_dir=Path("."),
            dev_entity_root=Path("entity"),
            dev_click_root=Path("click"),
            entity_git_repo="meta",
            entity_git_root="entity",
            click_git_root="click",
            workspace_root="workspace",
            base_branch="main",
            target_branch="release",
            gitlab_api_url="https://gitlab.example/api/v4",
            gitlab_project="etl/project",
            gitlab_token="token",
            gitlab_ssl_verify=True,
            youtrack_url="",
            youtrack_token="",
            youtrack_ssl_verify=True,
        )

        deliver_prototype_issue(
            issue_result={"issue_id": "DWH-17", "raw": {"id": "2-17"}},
            review_items=[{
                "target_fqn": "dds.orders",
                "entity_name": "ORDERS",
                "is_new": True,
                "paths":['dds/orders.sql'],
                "yaml_content": "table_name: orders\n",
                "replica_yaml_contents": {"ORDERS_ARCHIVE": "table_name: orders\n"},
            }],
            bundle={"files": [{"path": "dds/orders.sql",'sql':'create table dds.orders (id int); insert into dds.orders select 1;'}], "deleted_files": []},
            user=SimpleNamespace(email="engineer@example.com", username="engineer"),
            dependencies=dependencies,
        )

        self.assertEqual([item["file_path"] for item in saved_files], [
            "meta/ORDERS_ARCHIVE/dds/orders/meta_data_file.yaml",
        ])
        self.assertEqual(len(saved_bundles),1)
        self.assertIn('create table dds.orders',saved_bundles[0]['recreate_sql'])
        self.assertIn('insert into dds.orders',saved_bundles[0]['insert_sql'])
        self.assertIn('TRUNCATE TABLE "dds"."orders"',saved_bundles[0]['truncate_sql'])


class PrototypeIssueWorkflowTests(unittest.TestCase):
    @staticmethod
    def dependencies(**overrides):
        values = {field.name: None for field in fields(PrototypeIssueWorkflowDependencies)}
        values.update(overrides)
        return PrototypeIssueWorkflowDependencies(**values)

    def test_requires_dashboard_direction_before_external_calls(self) -> None:
        payload = SimpleNamespace(direction="")
        with self.assertRaisesRegex(ValueError, "Дашборд КХД/Направление"):
            create_prototype_review_issue(payload, None, dependencies=self.dependencies())

    def test_creates_links_and_delivers_valid_review(self) -> None:
        created = []
        payload = SimpleNamespace(
            direction="Finance",
            mr_input="17",
            task_text="",
            review_items=[],
            issue_summary="Prototype finance",
            linked_issues=["DWH-10"],
            release_date="2026-10-12",
            business_key_changed=False,
        )

        def create_issue(**kwargs):
            created.append(kwargs)
            return {"issue_id": "DWH-17", "raw": {"id": "2-17"}}

        dependencies = self.dependencies(
            load_bundle=lambda **_kwargs: {"mr": {"source_branch": "feature/x"}, "deleted_files": []},
            parse_task=lambda _text: {},
            prepare_yaml=lambda **_kwargs: "",
            item_needs_attention=lambda _item: (False, []),
            build_description=lambda **_kwargs: "Generated description",
            create_issue=create_issue,
            link_issues=lambda **_kwargs: [{"issue_id": "DWH-10", "status": "linked"}],
            deliver_issue=lambda **_kwargs: {"meta_branch": None, "dbt_registry": {"status": "created"}},
            build_issue_link=lambda issue_id: f"https://youtrack.example/issue/{issue_id}",
            delivery=object(),
            youtrack_url="https://youtrack.example",
            youtrack_ssl_verify=True,
        )

        result = create_prototype_review_issue(payload, SimpleNamespace(email="user@example.com"), dependencies=dependencies)

        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["issue"]["link"], "https://youtrack.example/issue/DWH-17")
        self.assertEqual(result["issue_links"][0]["issue_id"], "DWH-10")
        self.assertEqual(result["dbt_registry"]["status"], "created")
        self.assertEqual(created[0]["direction"], "Finance")
        self.assertEqual(created[0]["release_date"], "2026-10-12")

    def test_inherits_direction_from_parent_issue(self) -> None:
        created = []
        payload = SimpleNamespace(
            direction="",
            parent_issue="DWH-10",
            mr_input="17",
            task_text="",
            review_items=[],
            issue_summary="Prototype finance",
            linked_issues=[],
            release_date="",
            business_key_changed=False,
        )
        dependencies = self.dependencies(
            get_parent_issue_context=lambda **_kwargs: {"issue_id": "DWH-10", "direction": "Финансы"},
            load_bundle=lambda **_kwargs: {"mr": {"source_branch": "feature/x"}, "deleted_files": []},
            parse_task=lambda _text: {},
            prepare_yaml=lambda **_kwargs: "",
            item_needs_attention=lambda _item: (False, []),
            build_description=lambda **_kwargs: "Generated description",
            create_issue=lambda **kwargs: created.append(kwargs) or {"issue_id": "DWH-17", "raw": {}},
            link_issues=lambda **_kwargs: [],
            link_parent_issue=lambda **_kwargs: {"status": "linked", "parent_issue": "DWH-10"},
            deliver_issue=lambda **_kwargs: {"meta_branch": None, "dbt_registry": {"status": "created"}},
            build_issue_link=lambda issue_id: f"https://youtrack.example/issue/{issue_id}",
            delivery=object(),
            youtrack_url="https://youtrack.example",
            youtrack_ssl_verify=True,
        )

        create_prototype_review_issue(payload, SimpleNamespace(email="user@example.com"), dependencies=dependencies)

        self.assertEqual(created[0]["direction"], "Финансы")

    def test_prepares_yaml_and_dependencies_only_when_creating_issue(self) -> None:
        calls = []
        review_item = {
            "target_fqn": "dds.orders",
            "entity_name": "ORDERS",
            "object_type": "TABLE",
            "key_attributes": ["order_id"],
            "paths": ["dds/dds.orders.sql"],
            "manual_scripts": [
                {"filename": f"script_{index}.sql", "content": f"select {index};"}
                for index in range(3)
            ],
        }
        payload = SimpleNamespace(
            direction="Finance",
            mr_input="17",
            task_text="",
            review_items=[SimpleNamespace(model_dump=lambda: dict(review_item))],
            issue_summary="Prototype finance",
            linked_issues=[],
            release_date="",
            business_key_changed=False,
            parent_issue="",
            diff_comment="",
        )

        def prepare_yaml(**kwargs):
            calls.append(("prepare", [item["path"] for item in kwargs["related_files"]]))
            return "table_name: orders\n"

        def extract_dependencies(files, **_kwargs):
            calls.append(("dependencies", [item["path"] for item in files]))
            return ["ods.orders"]

        def apply_yaml_dependencies(content, values):
            calls.append(("apply", list(values)))
            return content + "depends_on: ods.orders\n"

        delivered = {}
        attached = []
        dependencies = self.dependencies(
            load_bundle=lambda **_kwargs: {
                "mr": {"source_branch": "feature/x"},
                "files": [{"path": "dds/dds.orders.sql", "sql_text": "select 1"}],
                "deleted_files": [],
            },
            parse_task=lambda _text: {},
            prepare_yaml=prepare_yaml,
            extract_dependencies=extract_dependencies,
            apply_yaml_dependencies=apply_yaml_dependencies,
            item_needs_attention=lambda _item: (False, []),
            build_description=lambda **_kwargs: "Generated description",
            create_issue=lambda **_kwargs: {"issue_id": "DWH-17", "raw": {"id": "2-17"}},
            link_issues=lambda **_kwargs: [],
            attach_files=lambda **kwargs: attached.extend(kwargs["files"]) or [],
            deliver_issue=lambda **kwargs: delivered.update(kwargs) or {},
            build_issue_link=lambda issue_id: f"https://youtrack.example/issue/{issue_id}",
            delivery=object(),
            youtrack_url="https://youtrack.example",
            youtrack_ssl_verify=True,
        )

        create_prototype_review_issue(payload, SimpleNamespace(email="user@example.com"), dependencies=dependencies)

        self.assertEqual(calls, [
            ("dependencies", ["dds/dds.orders.sql"]),
            ("prepare", ["dds/dds.orders.sql"]),
            ("apply", ["ods.orders"]),
        ])
        self.assertIn("depends_on: ods.orders", delivered["review_items"][0]["yaml_content"])
        self.assertEqual([item["filename"] for item in attached], [
            "script_0.sql",
            "script_1.sql",
            "script_2.sql",
        ])

    def test_creates_replica_yaml_for_each_comma_separated_entity(self) -> None:
        payload = SimpleNamespace(
            direction="Finance",
            mr_input="17",
            task_text="",
            review_items=[SimpleNamespace(model_dump=lambda: {
                "target_fqn": "dds.hr_employee_attendance",
                "entity_name": "MANAGEMENT_REPORTING_1, MANAGEMENT_REPORTING_2",
                "paths": ["dds/recreate.sql", "dds/insert.sql"],
                "key_attributes": ["id"],
            })],
            issue_summary="Prototype finance",
            linked_issues=[],
            release_date="",
            business_key_changed=False,
            parent_issue="",
            diff_comment="",
        )
        prepared_entities = []
        delivered = {}

        def prepare_yaml(**kwargs):
            entity_name = kwargs["item"]["entity_name"]
            prepared_entities.append(entity_name)
            return "\n".join([
                f"entity_name: {entity_name}",
                f"sql_query_recreate_init: sql/{entity_name}/recreate.sql",
                f"sql_query_insert_init: sql/{entity_name}/insert.sql",
                f"sql_query_truncate: sql/{entity_name}/truncate.sql",
                "",
            ])

        dependencies = self.dependencies(
            load_bundle=lambda **_kwargs: {
                "mr": {"source_branch": "feature/x"},
                "files": [{"path": "dds/recreate.sql"}, {"path": "dds/insert.sql"}],
                "deleted_files": [],
            },
            parse_task=lambda _text: {},
            prepare_yaml=prepare_yaml,
            extract_dependencies=lambda *_args, **_kwargs: ["ods.hr_employee_attendance"],
            apply_yaml_dependencies=lambda content, _values: content + "depends_on: {}\n",
            item_needs_attention=lambda _item: (False, []),
            build_description=lambda **_kwargs: "Generated description",
            create_issue=lambda **_kwargs: {"issue_id": "DWH-17", "raw": {"id": "2-17"}},
            link_issues=lambda **_kwargs: [],
            attach_files=lambda **_kwargs: [],
            deliver_issue=lambda **kwargs: delivered.update(kwargs) or {},
            build_issue_link=lambda issue_id: f"https://youtrack.example/issue/{issue_id}",
            delivery=object(),
            youtrack_url="https://youtrack.example",
            youtrack_ssl_verify=True,
        )

        create_prototype_review_issue(payload, SimpleNamespace(email="user@example.com"), dependencies=dependencies)

        item = delivered["review_items"][0]
        self.assertEqual(prepared_entities, ["MANAGEMENT_REPORTING_1", "MANAGEMENT_REPORTING_2"])
        self.assertEqual(item["entity_name"], "MANAGEMENT_REPORTING_1")
        self.assertEqual(item["replica_entity_names"], ["MANAGEMENT_REPORTING_2"])
        replica_yaml = item["replica_yaml_contents"]["MANAGEMENT_REPORTING_2"]
        self.assertIn("entity_name: MANAGEMENT_REPORTING_2", replica_yaml)
        self.assertIn("sql/MANAGEMENT_REPORTING_1/recreate.sql", replica_yaml)
        self.assertNotIn("sql/MANAGEMENT_REPORTING_2/recreate.sql", replica_yaml)


class PrototypeReviewItemTests(unittest.TestCase):
    def test_table_review_does_not_prepare_or_validate_yaml(self) -> None:
        def must_not_run(*_args, **_kwargs):
            raise AssertionError("YAML preparation must only run while creating the issue")

        resolver = PrototypeReviewItemDependencies(
            find_meta=lambda _fqn: {
                "entity_name": "ORDERS",
                "key_attributes": ["order_id"],
                "table_load_mode": "full",
            },
            find_meta_variants=lambda _fqn: [{"entity_name": "ORDERS"}],
            init_meta_bundle=must_not_run,
            get_click_meta_index=lambda: {"meta": {}},
            clean_table_name=lambda value: value,
            collect_target_sql=must_not_run,
            validate_meta_bundle=must_not_run,
            extract_dependencies=must_not_run,
            apply_yaml_dependencies=must_not_run,
            impact_summary=lambda _fqn: {"tables": [], "count": 0},
            query_table_checks=lambda **_kwargs: {"row_count": 1, "duplicate_groups": 0},
            existing_null_conditions=lambda _schema, _table: [],
            existing_duplicate_filter=lambda _schema, _table: "deleted_flag is false",
            item_needs_attention=lambda _item: (False, []),
            engine=None,
            base_dir=Path("."),
            entity_meta_dir=Path("meta"),
            dev_entity_meta_dir=Path("meta-dev"),
            dev_database_url="postgresql://dev",
        )

        result = resolve_prototype_review_item(
            target_fqn="dds.orders",
            execution_row={"status": "ok"},
            related_files=[{"path": "dds/dds.orders.sql"}],
            resolver=resolver,
        )

        self.assertIsNone(result["yaml_bundle"])
        self.assertEqual(result["key_attributes"], ["order_id"])
        self.assertEqual(result["filter"], "deleted_flag is false")

    def test_orders_entities_by_sql_owner_and_prefills_all_variants(self) -> None:
        def must_not_run(*_args, **_kwargs):
            raise AssertionError("unexpected call")

        resolver = PrototypeReviewItemDependencies(
            find_meta=lambda _fqn: {"entity_name": "MANAGEMENT_REPORTING_2"},
            find_meta_variants=lambda _fqn: [
                {
                    "entity_name": "MANAGEMENT_REPORTING_2",
                    "sql_query_recreate_init": "meta/etl_loads_entity/MANAGEMENT_REPORTING_1/dds/hr_employee_attendance/sql_query_recreate_init.sql",
                },
                {
                    "entity_name": "MANAGEMENT_REPORTING_1",
                    "key_attributes": ["id"],
                    "sql_query_recreate_init": "meta/etl_loads_entity/MANAGEMENT_REPORTING_1/dds/hr_employee_attendance/sql_query_recreate_init.sql",
                },
                {
                    "entity_name": "MANAGEMENT_REPORTING_3",
                    "sql_query_recreate_init": "meta/etl_loads_entity/MANAGEMENT_REPORTING_1/dds/hr_employee_attendance/sql_query_recreate_init.sql",
                },
            ],
            init_meta_bundle=must_not_run,
            get_click_meta_index=lambda: {"meta": {}},
            clean_table_name=lambda value: value,
            collect_target_sql=must_not_run,
            validate_meta_bundle=must_not_run,
            extract_dependencies=must_not_run,
            apply_yaml_dependencies=must_not_run,
            impact_summary=lambda _fqn: {"tables": [], "count": 0},
            query_table_checks=lambda **_kwargs: {"row_count": 1, "duplicate_groups": 0},
            existing_null_conditions=lambda _schema, _table: [],
            item_needs_attention=lambda _item: (False, []),
            engine=None,
            base_dir=Path("."),
            entity_meta_dir=Path("meta"),
            dev_entity_meta_dir=Path("meta-dev"),
            dev_database_url="postgresql://dev",
        )

        result = resolve_prototype_review_item(
            target_fqn="dds.hr_employee_attendance",
            execution_row={"status": "ok"},
            resolver=resolver,
        )

        self.assertEqual(result["entity_names"], [
            "MANAGEMENT_REPORTING_1",
            "MANAGEMENT_REPORTING_2",
            "MANAGEMENT_REPORTING_3",
        ])
        self.assertEqual(result["entity_name"], "MANAGEMENT_REPORTING_1, MANAGEMENT_REPORTING_2, MANAGEMENT_REPORTING_3")
        self.assertEqual(result["key_attributes"], ["id"])

    def test_resolves_new_view_without_table_keys_or_dq_lookup(self) -> None:
        def no_meta_bundle(**_kwargs):
            raise ValueError("metadata does not exist")

        def must_not_run(*_args, **_kwargs):
            raise AssertionError("table-only dependency must not run for a skipped view")

        resolver = PrototypeReviewItemDependencies(
            find_meta=lambda _fqn: None,
            find_meta_variants=lambda _fqn: [],
            init_meta_bundle=no_meta_bundle,
            get_click_meta_index=lambda: {"meta": {}},
            clean_table_name=lambda value: value,
            collect_target_sql=must_not_run,
            validate_meta_bundle=must_not_run,
            extract_dependencies=must_not_run,
            apply_yaml_dependencies=must_not_run,
            impact_summary=lambda _fqn: {"downstream_count": 0},
            query_table_checks=must_not_run,
            existing_null_conditions=must_not_run,
            item_needs_attention=lambda _item: (False, []),
            engine=None,
            base_dir=Path("."),
            entity_meta_dir=Path("meta"),
            dev_entity_meta_dir=Path("meta-dev"),
            dev_database_url="postgresql://dev",
        )

        result = resolve_prototype_review_item(
            target_fqn="dm_view.orders",
            object_type_hint="VIEW",
            resolver=resolver,
        )

        self.assertEqual(result["object_type"], "VIEW")
        self.assertEqual(result["key_attributes"], [])
        self.assertEqual(result["null_conditions"], [])
        self.assertTrue(result["is_new"])
        self.assertFalse(result["requires_user_input"])


def _load_collect_target_sql():
    source = Path("api/main.py").read_text(encoding="utf-8")
    module = ast.parse(source, filename="api/main.py")
    node = next(
        item
        for item in module.body
        if isinstance(item, ast.FunctionDef) and item.name == "_prototype_review_collect_target_sql"
    )
    namespace = {
        "re": re,
        "TARGET_PATTERNS": prototype_review.TARGET_PATTERNS,
        "CREATE_OBJECT_PATTERNS": prototype_review.CREATE_OBJECT_PATTERNS,
        "DROP_TARGET_PATTERNS": prototype_review.DROP_TARGET_PATTERNS,
        "DELETE_TARGET_PATTERNS": prototype_review.DELETE_TARGET_PATTERNS,
        "TRUNCATE_TARGET_PATTERNS": prototype_review.TRUNCATE_TARGET_PATTERNS,
        "COMMENT_TARGET_PATTERNS": prototype_review.COMMENT_TARGET_PATTERNS,
        "_normalize_fqn": prototype_review._normalize_fqn,
        "_normalize_relation_ref": prototype_review._normalize_relation_ref,
        "_strip_sql_comments": prototype_review._strip_sql_comments,
    }
    exec(compile(ast.Module(body=[node], type_ignores=[]), "api/main.py", "exec"), namespace)
    return namespace["_prototype_review_collect_target_sql"]


class LoadMergeRequestSqlBundleTests(unittest.TestCase):
    class FakeResponse:
        def __init__(self, body: bytes):
            self.body = body

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return self.body

    @staticmethod
    def _mr_payload():
        return {
            "iid": 17,
            "sha": "head-sha",
            "source_branch": "DWH-17-rename",
            "diff_refs": {"head_sha": "head-sha"},
        }

    def test_ssl_setting_is_preserved_for_mr_changes_and_sql_file_requests(self):
        for value, expected in ((False, False), ("false", False), (True, True), ("true", True), (None, True), ("", True)):
            seen = []
            def request(**kwargs):
                seen.append(kwargs["ssl_verify"])
                return {"changes": [{"new_path": "ods.sql", "old_path": "ods.sql"}]} if kwargs["path"].endswith("/changes") else self._mr_payload()
            def raw(request, **kwargs):
                seen.append(kwargs["ssl_verify"])
                return self.FakeResponse(b"insert into ods.target select 1;")
            with self.subTest(value=value), patch.object(prototype_review, "_gitlab_json_request", side_effect=request), \
                 patch.object(prototype_review, "_urlopen_without_proxy", side_effect=raw):
                bundle = load_merge_request_sql_bundle(gitlab_api_url="https://ohd.example/api/v4", gitlab_project="ohd/analyst",
                    gitlab_token="secret", gitlab_ssl_verify=value, mr_input="17", default_project="ohd/analyst")
                self.assertEqual(seen, [expected, expected, expected])
                self.assertEqual(len(bundle["files"]), 1)

    def test_renamed_file_is_loaded_from_new_path(self) -> None:
        changes = [{
            "old_path": "sql/old_name.sql",
            "new_path": "sql/new_name.sql",
            "renamed_file": True,
            "deleted_file": False,
            "new_file": False,
        }]
        requested_urls = []

        def fake_gitlab_request(**kwargs):
            return {"changes": changes} if kwargs["path"].endswith("/changes") else self._mr_payload()

        def fake_urlopen(request, **_kwargs):
            requested_urls.append(request.full_url)
            return self.FakeResponse(b"insert into dm.target select 1;")

        with (
            patch.object(prototype_review, "_gitlab_json_request", side_effect=fake_gitlab_request),
            patch.object(prototype_review, "_urlopen_without_proxy", side_effect=fake_urlopen),
        ):
            bundle = load_merge_request_sql_bundle(
                gitlab_api_url="https://gitlab.example/api/v4",
                gitlab_project="group/project",
                gitlab_token="token",
                gitlab_ssl_verify="true",
                mr_input="https://gitlab.example/group/project/-/merge_requests/17/diffs",
                default_project="group/project",
            )

        self.assertEqual(bundle["files"][0]["path"], "sql/new_name.sql")
        self.assertEqual(bundle["files"][0]["old_path"], "sql/old_name.sql")
        self.assertEqual(bundle["files"][0]["change_type"], "renamed")
        self.assertIn("sql%2Fnew_name.sql", requested_urls[0])
        self.assertNotIn("old_name", requested_urls[0])

    def test_delete_plus_add_rename_does_not_fetch_deleted_path(self) -> None:
        changes = [
            {
                "old_path": "sql/old_name.sql",
                "new_path": "sql/old_name.sql",
                "renamed_file": False,
                "deleted_file": True,
                "new_file": False,
            },
            {
                "old_path": "sql/new_name.sql",
                "new_path": "sql/new_name.sql",
                "renamed_file": False,
                "deleted_file": False,
                "new_file": True,
            },
        ]
        requested_urls = []

        def fake_gitlab_request(**kwargs):
            return {"changes": changes} if kwargs["path"].endswith("/changes") else self._mr_payload()

        def fake_urlopen(request, **_kwargs):
            requested_urls.append(request.full_url)
            return self.FakeResponse(b"insert into dm.target select 1;")

        with (
            patch.object(prototype_review, "_gitlab_json_request", side_effect=fake_gitlab_request),
            patch.object(prototype_review, "_urlopen_without_proxy", side_effect=fake_urlopen),
        ):
            bundle = load_merge_request_sql_bundle(
                gitlab_api_url="https://gitlab.example/api/v4",
                gitlab_project="group/project",
                gitlab_token="token",
                gitlab_ssl_verify="true",
                mr_input="17",
                default_project="group/project",
            )

        self.assertEqual([item["path"] for item in bundle["files"]], ["sql/new_name.sql"])
        self.assertEqual([item["path"] for item in bundle["deleted_files"]], ["sql/old_name.sql"])
        self.assertEqual(len(requested_urls), 1)
        self.assertIn("sql%2Fnew_name.sql", requested_urls[0])

    def test_deletion_only_merge_request_is_loaded_without_fetching_removed_file(self) -> None:
        changes = [{
            "old_path": "dds/dds.account_debt_1c.sql",
            "new_path": "dds/dds.account_debt_1c.sql",
            "renamed_file": False,
            "deleted_file": True,
            "new_file": False,
        }]

        def fake_gitlab_request(**kwargs):
            return {"changes": changes} if kwargs["path"].endswith("/changes") else self._mr_payload()

        with (
            patch.object(prototype_review, "_gitlab_json_request", side_effect=fake_gitlab_request),
            patch.object(prototype_review, "_urlopen_without_proxy") as fake_urlopen,
        ):
            bundle = load_merge_request_sql_bundle(
                gitlab_api_url="https://gitlab.example/api/v4",
                gitlab_project="group/project",
                gitlab_token="token",
                gitlab_ssl_verify="true",
                mr_input="17",
                default_project="group/project",
            )

        self.assertEqual(bundle["files"], [])
        self.assertEqual(
            [item["path"] for item in bundle["deleted_files"]],
            ["dds/dds.account_debt_1c.sql"],
        )
        fake_urlopen.assert_not_called()


class YTrackIssueContextTests(unittest.TestCase):
    def test_ohd_parent_reads_string_dashboard_instead_of_enum_direction(self):
        payload = json.dumps({
            "idReadable": "SDS-17", "summary": "Parent OHD task",
            "customFields": [
                {"name": "Направление", "value": {"name": "Финансы"}},
                {"name": "Дашборд КХД/Направление", "value": "FI-0100 Дебиторская и кредиторская задолженность"},
            ],
        }).encode("utf-8")
        with patch.object(prototype_review, "_urlopen_without_proxy",
                          return_value=LoadMergeRequestSqlBundleTests.FakeResponse(payload)):
            result = get_ytrack_issue_context(base_url="https://youtrack.example", token="ohd-token",
                issue_id="sds-17", direction_field_name="Дашборд КХД/Направление", ssl_verify="true")
        self.assertEqual(result["issue_id"], "SDS-17")
        self.assertEqual(result["direction"], "FI-0100 Дебиторская и кредиторская задолженность")

    def test_reads_dashboard_direction_from_parent_issue(self) -> None:
        payload = json.dumps({
            "idReadable": "DWH-17",
            "summary": "Parent task",
            "customFields": [{
                "name": "Дашборд КХД/Направление",
                "value": {"localizedName": "Финансы"},
            }],
        }).encode("utf-8")

        with patch.object(
            prototype_review,
            "_urlopen_without_proxy",
            return_value=LoadMergeRequestSqlBundleTests.FakeResponse(payload),
        ):
            result = get_ytrack_issue_context(
                base_url="https://youtrack.example",
                token="token",
                issue_id="dwh-17",
                direction_field_name="Дашборд КХД/Направление",
                ssl_verify="true",
            )

        self.assertEqual(result["issue_id"], "DWH-17")
        self.assertEqual(result["direction"], "Финансы")

    def test_finds_release_slots_by_actual_release_date(self) -> None:
        payload = json.dumps([
            {
                "idReadable": "DWH-21",
                "summary": "Релиз КХД 21",
                "customFields": [
                    {"name": "Тип карточки", "value": {"name": "Release Slot"}},
                    {"name": "Фактическая дата релиза", "value": 1791763200000},
                ],
            },
            {
                "idReadable": "DWH-22",
                "summary": "Другой день",
                "customFields": [
                    {"name": "Тип карточки", "value": {"name": "Release Slot"}},
                    {"name": "Фактическая дата релиза", "value": 1791849600000},
                ],
            },
            {
                "idReadable": "DWH-23",
                "summary": "Не слот",
                "customFields": [
                    {"name": "Тип карточки", "value": {"name": "Task"}},
                    {"name": "Фактическая дата релиза", "value": 1791763200000},
                ],
            },
        ]).encode("utf-8")

        with patch.object(
            prototype_review,
            "_urlopen_without_proxy",
            return_value=LoadMergeRequestSqlBundleTests.FakeResponse(payload),
        ):
            result = find_ytrack_release_slots(
                base_url="https://youtrack.example",
                token="token",
                release_date="2026-10-12",
                card_type_field_name="Тип карточки",
                card_type_value="Release Slot",
                actual_release_date_field_name="Фактическая дата релиза",
                ssl_verify="true",
            )

        self.assertEqual(result, [{"issue_id": "DWH-21", "summary": "Релиз КХД 21", "release_date": "2026-10-12"}])


class RemovedTableTargetsTests(unittest.TestCase):
    def test_native_rename_removes_old_physical_table(self) -> None:
        result = infer_removed_table_targets(
            files=[{
                "path": "dds/dds.new_name.sql",
                "old_path": "dds/dds.old_name.sql",
                "new_path": "dds/dds.new_name.sql",
                "change_type": "renamed",
            }],
            deleted_files=[],
            active_targets={"dds.new_name"},
        )

        self.assertEqual(result, {"dds.old_name"})

    def test_delete_plus_add_same_object_is_treated_as_move(self) -> None:
        result = infer_removed_table_targets(
            files=[{
                "path": "dds/dds.target.sql",
                "old_path": "dds/dds.target.sql",
                "new_path": "dds/dds.target.sql",
                "change_type": "added",
            }],
            deleted_files=[{
                "path": "dds/dds.target.sql",
                "old_path": "dds/dds.target.sql",
                "change_type": "deleted",
            }],
            active_targets={"dds.target"},
        )

        self.assertEqual(result, set())

    def test_deleted_helper_sql_does_not_remove_object(self) -> None:
        result = infer_removed_table_targets(
            files=[],
            deleted_files=[{
                "path": "etl_loads_entity/ENTITY/dds/target/sql_query_insert_init.sql",
                "change_type": "deleted",
            }],
            active_targets=set(),
        )

        self.assertEqual(result, set())


class InferReviewTargetsTests(unittest.TestCase):
    def test_ignores_commented_out_targets(self) -> None:
        sql = '''
        -- insert into dm.sales_material_turnover_detailed_20251010 select 1;
        /* create table dm.sales_material_turnover_detailed_20251010 (id int); */
        create table dm.sales_material_turnover_detailed (id int);
        insert into dm.sales_material_turnover_detailed select 1;
        '''
        files = [{
            "path": "dm/sales_material_turnover_detailed.sql",
            "sql": sql,
            "statements": prototype_review._split_sql_statements(sql),
        }]

        result = infer_review_targets(files)

        self.assertEqual([item["target_fqn"] for item in result], ["dm.sales_material_turnover_detailed"])
        self.assertEqual(prototype_review.infer_final_target(files), "dm.sales_material_turnover_detailed")

    def test_uses_quoted_table_name_from_sql_instead_of_sanitized_filename(self) -> None:
        sql = '''
        drop table if exists ods."/rusal/lepervlka_ral";
        create table ods."/rusal/lepervlka_ral" (id varchar);
        '''
        result = infer_review_targets([{
            "path": "ods/ods._rusal_lepervlka_ral.sql",
            "sql": sql,
            "statements": prototype_review._split_sql_statements(sql),
        }])

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["target_fqn"], "ods./rusal/lepervlka_ral")
        self.assertNotIn("ods._rusal_lepervlka_ral", result[0]["all_targets"])

    def test_uses_filename_only_when_sql_has_no_target(self) -> None:
        result = infer_review_targets([{
            "path": "ods/ods.technical_helper.sql",
            "sql": "select current_date;",
            "statements": ["select current_date"],
        }])

        self.assertEqual(result[0]["target_fqn"], "ods.technical_helper")

    def test_groups_recreate_and_insert_files_for_one_table(self) -> None:
        files = [
            {
                "path": "dds/dds.hr_employee_attendance_recreate.sql",
                "sql": "create table dds.hr_employee_attendance (id int);",
                "statements": ["create table dds.hr_employee_attendance (id int)"],
            },
            {
                "path": "dds/dds.hr_employee_attendance_insert.sql",
                "sql": "insert into dds.hr_employee_attendance select 1;",
                "statements": ["insert into dds.hr_employee_attendance select 1"],
            },
        ]

        result = infer_review_targets(files)

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["target_fqn"], "dds.hr_employee_attendance")
        self.assertEqual(result[0]["paths"], [item["path"] for item in files])


class SqlStatementSplittingTests(unittest.TestCase):
    def test_line_and_nested_block_comments_do_not_split_statements(self):
        sql = """-- don't split here; nor after a quote '
SELECT 1 /* outer; /* nested; ' */ still comment; */;
-- only a comment; ' trailing
"""
        statements = prototype_review._split_sql_statements(sql)
        self.assertEqual(len(statements), 1)
        self.assertIn("SELECT 1", statements[0])

    def test_quoted_values_identifiers_and_escaped_strings(self):
        for sql in ("SELECT 'it''s;ready'; SELECT 2;", 'SELECT "semi;""colon" FROM dm.t; SELECT 2;',
                    r"SELECT E'it\'s;ready'; SELECT 2;"):
            with self.subTest(sql=sql):
                statements = prototype_review._split_sql_statements(sql)
                self.assertEqual(len(statements), 2)
                self.assertEqual(statements[1], "SELECT 2")

    def test_dollar_quoted_bodies_remain_one_statement(self):
        for tag in ("$$", "$body$"):
            sql = f"DO {tag} BEGIN RAISE NOTICE 'a;b'; -- comment;\nPERFORM 1; END {tag}; SELECT 2;"
            with self.subTest(tag=tag):
                statements = prototype_review._split_sql_statements(sql)
                self.assertEqual(len(statements), 2)
                self.assertIn("PERFORM 1;", statements[0])
                self.assertEqual(statements[1], "SELECT 2")

    def test_comment_only_fragments_are_not_executable_objects(self):
        self.assertEqual(prototype_review._split_sql_statements("-- comment;\n/* another; */; -- end;"), [])

    def test_trailing_line_comment_does_not_hide_sql_delimiter(self):
        sql = "INSERT INTO dm.t SELECT 1 -- trailing comment\n; INSERT INTO dm.t SELECT 2;"
        files = [{"path": "dm/dm.t.sql", "sql": sql, "statements": prototype_review._split_sql_statements(sql)}]
        plan = build_review_execution_plan(files=files, review_targets=infer_review_targets(files))
        executable = prototype_review._strip_sql_comments(plan[0]["sql_text"])
        self.assertRegex(executable, r"SELECT 1\s*;\s*INSERT INTO dm.t SELECT 2")
        bundle = _load_collect_target_sql()("dm.t", files)
        self.assertRegex(prototype_review._strip_sql_comments(bundle["insert_sql"]), r"SELECT 1\s*;\s*INSERT")

    def test_semicolon_in_graph_plan_comment_is_not_sql(self):
        sql = """
-- stg.sapxi_casting_schedule (GRAPH_PLAN)
CREATE TABLE IF NOT EXISTS stg.sapxi_casting_schedule (PLAN_ID NUMERIC);
COMMENT ON TABLE stg.sapxi_casting_schedule IS 'STG: график литья; JSON';
-- ---- INSERT (JSON parse: jsonb_array_elements) ----
-- NOTE: all SI_GraphPlan_AI rows are parsed; document_text must be JSON (::jsonb).
INSERT INTO stg.sapxi_casting_schedule (PLAN_ID)
SELECT (j.value ->> 'PLAN_ID')::NUMERIC
FROM landing."INPUT_DATA_AS_TEXT_FROM_SAPXI_IN" l,
jsonb_array_elements(l.document_text::jsonb -> 'GRAPH_PLAN') AS j(value)
WHERE l.flow_id = 'SI_GraphPlan_AI';
"""
        statements = prototype_review._split_sql_statements(sql)
        self.assertEqual(len(statements), 3)
        self.assertTrue(prototype_review._strip_sql_comments(statements[2]).strip().startswith("INSERT INTO"))
        files = [{"path": "stg/stg.sapxi_casting_schedule.sql", "sql": sql, "statements": statements}]
        plan = build_review_execution_plan(files=files, review_targets=infer_review_targets(files))
        executable = prototype_review._strip_sql_comments(plan[0]["sql_text"])
        self.assertNotIn("document_text must be JSON", executable)
        self.assertIn("l.document_text::jsonb", executable)


class CollectTargetSqlTests(unittest.TestCase):
    def test_new_object_bundle_keeps_temp_preparation_and_splits_target_ddl(self) -> None:
        collect = _load_collect_target_sql()
        statements = [
            "drop table if exists dm.target cascade",
            "create table dm.target (id int)",
            "comment on table dm.target is 'Target'",
            "drop table if exists pg_temp.source_rows",
            "create temp table pg_temp.source_rows (id int)",
            "insert into pg_temp.source_rows select id from dds.source",
            "truncate table dm.target",
            "insert into dm.target select id from pg_temp.source_rows",
        ]

        result = collect(
            "dm.target",
            [{
                "path": "dm/dm.target.sql",
                "sql": ";\n".join(statements) + ";",
                "statements": statements,
            }],
        )

        self.assertIn("create table dm.target", result["recreate_sql"])
        self.assertIn("comment on table dm.target", result["recreate_sql"])
        self.assertIn("create temp table pg_temp.source_rows", result["insert_sql"])
        self.assertIn("insert into pg_temp.source_rows", result["insert_sql"])
        self.assertIn("insert into dm.target", result["insert_sql"])
        self.assertIn("truncate table dm.target", result["truncate_sql"])
        self.assertNotIn("create temp table", result["recreate_sql"])


class ExtractSqlDependenciesTests(unittest.TestCase):
    def test_ignores_ctes_and_aliases_used_in_extract_expressions(self) -> None:
        files = [{
            "statements": [
                """
                with t as (select * from dm_calc.source_data)
                select extract(year from t.dt_report)
                from t
                join dict_dds.calendar as mld on mld.dt = t.dt_report
                where extract(day from mld.dt) > 0
                """,
            ],
        }]

        result = extract_sql_dependencies(files, known_schemas={"dm_calc", "dict_dds"})

        self.assertEqual(result, ["dm_calc.source_data", "dict_dds.calendar"])

    def test_preserves_case_for_quoted_fqn_without_quotes(self) -> None:
        files = [
            {
                "statements": [
                    'insert into ods.target_table select * from "ODS"."SourceTable"',
                ]
            }
        ]

        result = extract_sql_dependencies(files, known_schemas={"ods"})

        self.assertEqual(result, ["ODS.SourceTable"])

    def test_deduplicates_quoted_and_unquoted_same_dependency(self) -> None:
        files = [
            {
                "statements": [
                    'select * from "ODS"."SourceTable"',
                    "select * from ods.sourcetable",
                ]
            }
        ]

        result = extract_sql_dependencies(files, known_schemas={"ods"})

        self.assertEqual(result, ["ODS.SourceTable"])


class PrototypeReviewExecutionPlanTests(unittest.TestCase):
    def test_greenplum_table_with_clickhouse_grant_stays_a_table(self) -> None:
        target = "dm.transportation_metal_shipment_plan_vs_actual"
        statements = [
            f"drop table if exists {target} cascade",
            f"create table if not exists {target} (dt_report date) distributed by (dt_report)",
            f"grant on cluster '{{cluster}}' select on {target} to navigator",
            f"insert into {target} select current_date",
        ]
        path = f"dm/{target}.sql"
        targets = infer_review_targets([{
            "path": path, "sql": ";\n".join(statements) + ";", "statements": statements,
        }])
        self.assertEqual(len(targets), 1)
        self.assertEqual(targets[0]["target_fqn"], target)
        self.assertEqual(targets[0]["object_type"], "TABLE")
        self.assertFalse(targets[0]["is_clickhouse_view"])
        self.assertFalse(targets[0]["skip_dev_execution"])
        self.assertEqual(targets[0]["execution_paths"], [path])

    def test_cluster_in_comments_literals_or_other_statements_is_not_view_ddl(self) -> None:
        for sql in [
            "-- create view dm.v on cluster c as select 1;\ncreate table dm.t (id int);",
            "comment on table dm.t is 'create view dm.v on cluster c as select 1';",
            "select 'cluster', 'create view dm.v on cluster c as select 1';",
            "create view dm.v as select 'cluster' as name;",
            "create view dm.v as select 1; grant on cluster c select on dm.v to navigator;",
            "create table dm.t on cluster c (id Int32);",
        ]:
            with self.subTest(sql=sql):
                self.assertFalse(prototype_review._is_clickhouse_view_sql(sql))

    def test_clickhouse_view_ddl_supports_comments_and_quoted_names(self) -> None:
        for sql in [
            'CREATE OR REPLACE VIEW "analytics"."v" ON CLUSTER c AS SELECT 1;',
            "create view if not exists analytics.v /* deployment */ on cluster '{cluster}' as select 1;",
            "drop view if exists analytics.v on cluster c;",
        ]:
            with self.subTest(sql=sql):
                self.assertTrue(prototype_review._is_clickhouse_view_sql(sql))

    def test_registry_restores_source_spelling_after_target_normalization(self) -> None:
        for name in ("SALES_PLAN", "sales_plan", "Sales_Plan"):
            for quoted in (False, True):
                with self.subTest(name=name, quoted=quoted):
                    identifier = f'"{name}"' if quoted else name
                    content = prototype_review_delivery.build_registry_yaml(
                        {"target_fqn": "dm.sales_plan", "key_attributes": ["id"]},
                        source_target_fqn=prototype_review._registry_target_spelling("dm.sales_plan", f"create table dm.{identifier} (id int); insert into dm.{identifier} select 1;"),
                    )
                    self.assertIn(f"  table_name: {name}\n", content)

    def test_registry_uses_target_ddl_not_comments_helpers_or_old_spelling(self) -> None:
        content = prototype_review_delivery.build_registry_yaml(
            {"target_fqn": "dm.sales_plan", "key_attributes": ["id"]},
            source_target_fqn=prototype_review._registry_target_spelling("dm.sales_plan", """-- create table dm.SALES_PLAN (id int);
                select 'create table dm.SALES_PLAN (id int)';
                create table dm.HELPER (id int);
                drop table dm.SALES_PLAN;
                create table dm.sales_plan (id int);
            """),
        )
        self.assertIn("  table_name: sales_plan\n", content)

    def test_registry_restores_insert_only_source_name_and_keeps_paths_normalized(self) -> None:
        content = prototype_review_delivery.build_registry_yaml(
            {"target_fqn": "stg./source/table", "key_attributes": ["id"]},
            source_target_fqn=prototype_review._registry_target_spelling("stg./source/table", 'insert into stg."/SOURCE/Table" select 1;'),
        )
        self.assertIn("  table_name: /SOURCE/Table\n", content)
        self.assertEqual(prototype_review_delivery.dbt_registry_path("stg", "/SOURCE/Table"),
                         "dbt_greenplum_elt/models_metadata/stg/stg.sourcetable.yml")

    def test_cluster_sql_is_clickhouse_view_and_is_not_scheduled_in_dev(self) -> None:
        files = [{
            "path": "views/sales_summary.sql",
            "sql": "create view analytics.sales_summary on cluster company_cluster as select 1;",
            "statements": ["create view analytics.sales_summary on cluster company_cluster as select 1"],
        }]

        review_targets = infer_review_targets(files)

        self.assertEqual(len(review_targets), 1)
        self.assertEqual(review_targets[0]["target_fqn"], "dm_view.sales_summary")
        self.assertEqual(review_targets[0]["object_type"], "VIEW")
        self.assertTrue(review_targets[0]["is_clickhouse_view"])
        self.assertTrue(review_targets[0]["skip_dev_execution"])
        self.assertEqual(review_targets[0]["execution_paths"], [])

    def test_keeps_temp_table_preparation_for_single_file_target(self) -> None:
        statements = [
            "drop table if exists pg_temp.shipdata1",
            "create temp table pg_temp.shipdata1 (id int)",
            "insert into pg_temp.shipdata1 select 1",
            "drop table if exists dm.target cascade",
            "create table dm.target (id int)",
            "insert into dm.target select id from pg_temp.shipdata1",
        ]
        files = [{
            "path": "dm/dm.target.sql",
            "sql": ";\n".join(statements) + ";",
            "statements": statements,
        }]

        review_targets = infer_review_targets(files)
        plan = build_review_execution_plan(files=files, review_targets=review_targets, known_schemas={"dm"})

        self.assertEqual(len(plan), 1)
        sql_text = plan[0].get("sql_text") or ""
        self.assertIn("create temp table pg_temp.shipdata1", sql_text)
        self.assertIn("insert into pg_temp.shipdata1 select 1", sql_text)
        self.assertIn("insert into dm.target select id from pg_temp.shipdata1", sql_text)
        self.assertLess(
            sql_text.index("create temp table pg_temp.shipdata1"),
            sql_text.index("insert into dm.target select id from pg_temp.shipdata1"),
        )

    def test_orders_targets_by_internal_dependencies_even_within_same_file(self) -> None:
        sql = """
        drop table if exists dict_dds.posting_period cascade;
        create table if not exists dict_dds.posting_period (id int);
        insert into dict_dds.posting_period select id from dict_dds.posting_period_change_history;
        drop table if exists dict_dds.posting_period_change_history cascade;
        create table if not exists dict_dds.posting_period_change_history (id int);
        insert into dict_dds.posting_period_change_history select 1 as id;
        """
        files = [{
            "path": "sample.sql",
            "sql": sql,
            "statements": [
                'drop table if exists dict_dds.posting_period cascade',
                'create table if not exists dict_dds.posting_period (id int)',
                'insert into dict_dds.posting_period select id from dict_dds.posting_period_change_history',
                'drop table if exists dict_dds.posting_period_change_history cascade',
                'create table if not exists dict_dds.posting_period_change_history (id int)',
                'insert into dict_dds.posting_period_change_history select 1 as id',
            ],
        }]

        review_targets = infer_review_targets(files)
        plan = build_review_execution_plan(files=files, review_targets=review_targets, known_schemas={"dict_dds"})

        self.assertEqual(
            [item.get("target_fqn") for item in plan],
            ["dict_dds.posting_period_change_history", "dict_dds.posting_period"],
        )
        self.assertIn('insert into dict_dds.posting_period_change_history select 1 as id', plan[0].get("sql_text") or "")
        self.assertNotIn('posting_period_change_history select 1 as id', plan[1].get("sql_text") or "")


class CreateYTrackIssueTests(unittest.TestCase):
    def test_resolves_assignee_by_ui_user_email(self) -> None:
        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def read(self):
                return b'{"id": "2-17", "idReadable": "DWH-17"}'

        captured = {}
        assignee_field = {
            "id": "assignee-field",
            "$type": "UserProjectCustomField",
            "field": {"name": "Assignee", "fieldType": {"id": "user", "valueType": "user"}},
        }

        def resolve_user(**kwargs):
            captured.setdefault("queries", []).append(kwargs["user_query"])
            return {"login": "ui.user"}

        def fake_urlopen(request, **_kwargs):
            captured["payload"] = json.loads(request.data.decode("utf-8"))
            return FakeResponse()

        with (
            patch.object(prototype_review, "_resolve_ytrack_project_id", return_value="0-1"),
            patch.object(prototype_review, "_get_ytrack_project_custom_fields", return_value=[assignee_field]),
            patch.object(prototype_review, "_resolve_ytrack_user_value", side_effect=resolve_user),
            patch.object(prototype_review, "_urlopen_without_proxy", side_effect=fake_urlopen),
        ):
            create_ytrack_issue(
                base_url="https://youtrack.example",
                project_id="0-1",
                project="DWH",
                token="token",
                queue="DWH",
                issue_type="task",
                ssl_verify="false",
                summary="Prototype",
                description="",
                assignee_query="User.Name@company.ru",
                assignee_fallback_query="Suvorov Nikita",
            )

        self.assertEqual(captured["queries"], ["User.Name@company.ru"])
        assignee = next(item for item in captured["payload"]["customFields"] if item["name"] == "Assignee")
        self.assertEqual(assignee["value"], {"login": "ui.user"})

    def test_sends_dashboard_direction_as_custom_field(self) -> None:
        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def read(self):
                return b'{"id": "2-89955", "idReadable": "KHD-1"}'

        captured = {}

        def fake_urlopen(request, **_kwargs):
            captured["payload"] = json.loads(request.data.decode("utf-8"))
            return FakeResponse()

        dashboard_field = {
            "id": "173-627",
            "$type": "EnumProjectCustomField",
            "field": {
                "name": "Дашборд КХД/Направление",
                "fieldType": {"id": "enum", "valueType": "enum"},
            },
        }
        with (
            patch.object(prototype_review, "_resolve_ytrack_project_id", return_value="0-1"),
            patch.object(prototype_review, "_get_ytrack_project_custom_fields", return_value=[dashboard_field]),
            patch.object(prototype_review, "_urlopen_without_proxy", side_effect=fake_urlopen),
        ):
            create_ytrack_issue(
                base_url="https://youtrack.example",
                project_id="0-1",
                project="KHD",
                token="token",
                queue="KHD",
                issue_type="task",
                ssl_verify="false",
                summary="Проверка",
                description="",
                direction="Финансы / Оборотный капитал",
                direction_field_name="Дашборд КХД/Направление",
            )

        self.assertEqual(
            captured["payload"]["customFields"],
            [{
                "id": "173-627",
                "name": "Дашборд КХД/Направление",
                "$type": "SingleEnumIssueCustomField",
                "value": {"name": "Финансы / Оборотный капитал"},
            }],
        )

    def test_links_created_issue_to_related_issues(self) -> None:
        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

        requests = []

        def fake_urlopen(request, **_kwargs):
            requests.append({
                "url": request.full_url,
                "payload": json.loads(request.data.decode("utf-8")),
            })
            return FakeResponse()

        with patch.object(prototype_review, "_urlopen_without_proxy", side_effect=fake_urlopen):
            result = link_ytrack_issues(
                base_url="https://youtrack.example",
                token="token",
                issue_id="KHD-10",
                linked_issue_ids=["DWH-1", "dwh-2", "DWH-1"],
                ssl_verify="false",
            )

        self.assertEqual(result, {"status": "ok", "linked": ["DWH-1", "DWH-2"], "errors": []})
        self.assertEqual([item["url"] for item in requests], [
            "https://youtrack.example/api/commands",
            "https://youtrack.example/api/commands",
        ])
        self.assertEqual(requests[0]["payload"], {
            "query": "relates to DWH-1",
            "issues": [{"idReadable": "KHD-10"}],
        })


class PrototypeSqlAlgorithmTests(unittest.TestCase):
    @staticmethod
    def files():
        return [dict(path=path, sql=sql, statements=[sql]) for path, sql in [
            ("dm.sb_wuc.sql", "insert into dm.sb_wuc select 1;"),
            ("dm_update.sb_wuc.sql", "insert into dm.sb_wuc select 2;"),
        ]]

    @staticmethod
    def mappings():
        return [dict(target_fqn="dm.sb_wuc", mode="separate", variants=[
            dict(entity_name="SB_WUC", paths=["dm.sb_wuc.sql"]),
            dict(entity_name="2HOURS", paths=["dm_update.sb_wuc.sql"]),
        ])]

    def targets(self):
        files = self.files()
        targets = infer_review_targets(files)
        return apply_variant_mappings(files, targets, variant_groups(files, targets), self.mappings())

    def test_same_physical_target_yields_two_execution_units_without_mixing_sql(self):
        targets = self.targets()
        plan = build_review_execution_plan(files=self.files(), review_targets=targets)
        self.assertEqual(len(plan), 2)
        self.assertEqual(len({p["item_id"] for p in plan}), 2)
        self.assertIn("select 1", plan[0]["sql_text"])
        self.assertNotIn("select 2", plan[0]["sql_text"])
        self.assertIn("select 2", plan[1]["sql_text"])
        self.assertTrue(all(t["requires_pretruncate"] for t in targets))

    def test_shared_choice_keeps_one_algorithm_for_multiple_entities(self):
        files = self.files(); targets = infer_review_targets(files)
        mapped = apply_variant_mappings(files, targets, variant_groups(files, targets),
            [dict(target_fqn="dm.sb_wuc", mode="shared", entity_name="SB_WUC, 2HOURS")])
        plan = build_review_execution_plan(files=files, review_targets=mapped)
        self.assertEqual(len(plan), 1)
        self.assertIn("select 1", plan[0]["sql_text"])
        self.assertIn("select 2", plan[0]["sql_text"])
        self.assertEqual(mapped[0]["mapped_entity_name"], "SB_WUC, 2HOURS")

    def test_recreate_insert_truncate_files_are_not_two_algorithms(self):
        files = [dict(path=p, sql=s, statements=[s]) for p, s in [
            ("recreate.sql", "create table dm.sb_wuc (id int);"),
            ("insert.sql", "insert into dm.sb_wuc select 1;"),
            ("truncate.sql", "truncate table dm.sb_wuc;"),
        ]]
        self.assertEqual(variant_groups(files, infer_review_targets(files)), [])

    def test_shared_ddl_is_included_in_each_separate_execution(self):
        files = self.files() + [dict(path="recreate.sql", sql="create table dm.sb_wuc (id int);", statements=["create table dm.sb_wuc (id int);"])]
        targets = infer_review_targets(files)
        mapped = apply_variant_mappings(files, targets, variant_groups(files, targets), self.mappings())
        self.assertTrue(all("recreate.sql" in t["paths"] for t in mapped))
        self.assertTrue(all(not t["requires_pretruncate"] for t in mapped))

    def test_missing_file_assignment_and_overlapping_entity_are_rejected(self):
        for error in ("missing", "same_entity", "same_file"):
            mappings = self.mappings()
            if error == "missing": mappings[0]["variants"][1]["paths"] = []
            if error == "same_entity": mappings[0]["variants"][1]["entity_name"] = "sb_wuc"
            if error == "same_file": mappings[0]["variants"][1]["paths"] = ["dm.sb_wuc.sql"]
            files = self.files(); targets = infer_review_targets(files)
            with self.subTest(error=error), self.assertRaises(ValueError):
                apply_variant_mappings(files, targets, variant_groups(files, targets), mappings)

    def test_create_rejects_dropped_or_implicit_algorithm(self):
        items = [{**t, "entity_name": t["mapped_entity_name"]} for t in self.targets()]
        validate_issue_variants(items, self.files())
        with self.assertRaisesRegex(ValueError, "Не все алгоритмы"):
            validate_issue_variants(items[:1], self.files())
        with self.assertRaises(ValueError):
            validate_issue_variants([{**items[0], "sql_variant_mode": None}, items[1]], self.files())

    def test_duplicate_unit_ids_fail_instead_of_hanging_execution_plan(self):
        targets = self.targets(); targets[1]["item_id"] = targets[0]["item_id"]
        with self.assertRaisesRegex(ValueError, "Повторный item_id"):
            build_review_execution_plan(files=self.files(), review_targets=targets)

    def workflow(self, mappings=None, selected=None):
        events = []; current = {"rows": None}
        def execute(**kwargs):
            sql = kwargs["files"][0]["sql"]
            current["rows"] = 10 if "select 1" in sql else 20
            events.append(("execute", current["rows"]))
            target = kwargs["review_targets"][0]
            return [], [dict(item_id=target["item_id"], path=kwargs["files"][0]["path"], status="ok", duration_sec=1)]
        def resolve(**kwargs):
            events.append(("check", current["rows"]))
            return dict(target_fqn=kwargs["target_fqn"], entity_name=kwargs["fallback_entity_name"],
                        checks={"row_count": current["rows"], "duplicate_groups": 0}, warnings=[], key_attributes=["id"])
        deps = PrototypeReviewWorkflowDependencies(load_bundle=lambda **k: {"files": self.files(), "mr": {}},
            get_meta_and_index=lambda: ([dict(table_schema="dm")], {}), resolve_item=resolve, execute_review=execute,
            gitlab_api_url="", gitlab_project="", gitlab_token="", gitlab_ssl_verify=True,
            analyst_gitlab_project="", dev_database_url="fixture")
        payload = SimpleNamespace(mr_input="1", task_text="", issue_summary="", dependent_views=[], linked_issues=[],
            release_date="", direction="", business_key_changed=None, entity_name="", sql_variant_mappings=mappings,
            selected_item_ids=selected)
        result = build_prototype_review_result(payload, SimpleNamespace(email="fixture"), dependencies=deps)
        return result, events

    def test_ambiguous_review_requires_mapping_before_any_dev_execution(self):
        result, events = self.workflow()
        self.assertTrue(result["mapping_required"])
        self.assertEqual(events, [])

    def test_each_algorithm_is_checked_before_next_overwrites_same_table(self):
        result, events = self.workflow(self.mappings())
        self.assertEqual(events, [("execute", 10), ("check", 10), ("execute", 20), ("check", 20)])
        self.assertEqual([i["checks"]["row_count"] for i in result["review_items"]], [10, 20])
        self.assertEqual([i["entity_name"] for i in result["review_items"]], ["SB_WUC", "2HOURS"])

    def test_retry_runs_only_selected_algorithm_of_same_physical_table(self):
        selected = self.targets()[1]["item_id"]
        result, events = self.workflow(self.mappings(), selected=[selected])
        self.assertTrue(result["partial"])
        self.assertEqual(events, [("execute", 20), ("check", 20)])
        self.assertEqual(len(result["review_items"]), 1)
        self.assertEqual(len(result["source_manifest"]), 2)
        self.assertEqual(result["review_items"][0]["entity_name"], "2HOURS")

    def test_stale_or_empty_selection_rejected_before_execution(self):
        for selection in (["old-item-id"], []):
            with self.subTest(selection=selection), self.assertRaisesRegex(ValueError, "Состав объектов"):
                self.workflow(self.mappings(), selected=selection)

    def test_dbt_stores_each_variant_sql_but_one_common_registry(self):
        items = [{**t, "entity_name": t["mapped_entity_name"], "key_attributes": ["id"], "scd_type": "scd1"} for t in self.targets()]
        result, commits = PrototypeViewDbtDeliveryTests.publish(items, self.files())
        actions = commits[0]["actions"]
        models = [a for a in actions if "/models_metadata/" in a["file_path"] and a["file_path"].endswith(".sql")]
        self.assertEqual(len(models), 2)
        night = next(m for m in models if "/SB_WUC/" in m["file_path"])
        day = next(m for m in models if "/2HOURS/" in m["file_path"] and "/_variants/" not in m["file_path"])
        self.assertIn("select 1", night["content"]); self.assertNotIn("select 2", night["content"])
        self.assertIn("select 2", day["content"]); self.assertNotIn("select 1", day["content"])
        registry = [a for a in actions if a["file_path"].endswith(".yml") and "schema_name:" in a.get("content", "")]
        self.assertEqual(len(registry), 1)
        self.assertIn("    - SB_WUC", registry[0]["content"])
        self.assertIn("    - 2HOURS", registry[0]["content"])

    def test_conflicting_variant_dq_settings_do_not_silently_overwrite_registry(self):
        items = [{**t, "entity_name": t["mapped_entity_name"], "key_attributes": ["id"]} for t in self.targets()]
        items[1]["key_attributes"] = ["different_key"]
        with self.assertRaisesRegex(ValueError, "Разные DQ/SCD"):
            PrototypeViewDbtDeliveryTests.publish(items, self.files())
        with self.assertRaisesRegex(ValueError, "Разные DQ/SCD"):
            validate_issue_variants(items, self.files())

    def test_variant_resolver_uses_metadata_of_selected_entity(self):
        metas = [dict(table_schema="dm", table_name="sb_wuc", entity_name=name, table_id=tid,
                      key_attributes=[key], table_load_mode=mode)
                 for name, tid, key, mode in [("SB_WUC", 101, "night_key", "TRUNCATE_INIT"),
                                              ("2HOURS", 202, "day_key", "INCREMENT")]]
        checked = []
        resolver = SimpleNamespace(
            find_meta=lambda _: metas[0], find_meta_variants=lambda _: metas,
            get_click_meta_index=lambda: {"meta": {}}, clean_table_name=lambda n: n,
            impact_summary=lambda _: {}, item_needs_attention=lambda _: (False, []),
            existing_null_conditions=lambda *a: [], existing_duplicate_filter=lambda *a: "",
            query_table_checks=lambda **kw: checked.append(kw) or {"row_count": 1, "duplicate_groups": 0},
            dev_database_url="fixture",
        )
        results = [resolve_prototype_review_item(target_fqn="dm.sb_wuc", fallback_entity_name=name,
            sql_variant_mode="separate", execution_row={"status": "ok"}, resolver=resolver)
            for name in ("SB_WUC", "2HOURS")]
        self.assertEqual([r["table_id"] for r in results], [101, 202])
        self.assertEqual([r["entity_names"] for r in results], [["SB_WUC"], ["2HOURS"]])
        self.assertEqual([r["key_attributes"] for r in checked], [["night_key"], ["day_key"]])

    def test_insert_only_variant_preserves_existing_shared_ddl_links(self):
        module = ast.parse(Path("api/main.py").read_text())
        node = next(n for n in module.body if isinstance(n, ast.FunctionDef)
                    and n.name == "_prototype_review_prepare_yaml_for_issue")
        original = {"sql_query_recreate_init": "meta/SB_WUC/recreate.sql",
                    "sql_query_truncate": "meta/SB_WUC/truncate.sql",
                    "sql_query_insert_init": "meta/SB_WUC/insert.sql"}
        own = {key: value.replace("SB_WUC", "2HOURS") for key, value in original.items()}
        namespace = {"Any": object, "Optional": __import__('typing').Optional,
                     "yaml": SimpleNamespace(safe_load=json.loads), "_dump_yaml": json.dumps,
                     "_prototype_review_refresh_yaml_identity": lambda **kw: json.dumps(original),
                     "_prototype_review_collect_target_sql": _load_collect_target_sql(),
                     "validate_entity_dev_meta_bundle": lambda **kw: {"normalized": {"yaml_content": json.dumps(own)}}}
        namespace.update({key: None for key in ("engine", "BASE_DIR", "ENTITY_META_DIR", "DEV_ENTITY_META_DIR", "DEV_DATABASE_URL")})
        exec(compile(ast.Module(body=[node], type_ignores=[]), "api/main.py", "exec"), namespace)
        result = json.loads(namespace[node.name](
            item={"target_fqn": "dm.sb_wuc", "entity_name": "2HOURS", "sql_variant_mode": "separate"},
            related_files=[self.files()[1]]))
        self.assertEqual(result["sql_query_insert_init"], "meta/2HOURS/insert.sql")
        self.assertEqual(result["sql_query_recreate_init"], original["sql_query_recreate_init"])
        self.assertEqual(result["sql_query_truncate"], original["sql_query_truncate"])

    def test_engineering_mr_receives_own_insert_sql_for_each_entity(self):
        saved = []
        def save(**kwargs):
            saved.append(kwargs); return dict(branch_name="feature/DWH-17", changed_files=[])
        params = {f.name: "" for f in fields(PrototypeIssueDeliveryDependencies)}
        params.update(collect_target_sql=_load_collect_target_sql(), save_file=save,
            yaml_repo_path=lambda entity, schema, table: f"meta/{entity}/{schema}/{table}/meta_data_file.yaml",
            create_meta_mr=lambda **k: {}, publish_dbt=lambda **k: {})
        items = [{**t, "entity_name": t["mapped_entity_name"], "yaml_content": "fixture"} for t in self.targets()]
        result = deliver_prototype_issue(issue_result={"issue_id": "DWH-17", "raw": {"id": "2-17"}}, review_items=items,
            bundle={"files": self.files(), "deleted_files": []}, user=SimpleNamespace(email="fixture"),
            dependencies=PrototypeIssueDeliveryDependencies(**params))
        self.assertIsNone(result["meta_error"])
        inserts = [f for f in saved if f["file_path"].endswith("sql_query_insert_init.sql")]
        self.assertEqual(len(inserts), 2)
        self.assertIn("select 1", inserts[0]["content"])
        self.assertIn("/SB_WUC/", inserts[0]["file_path"])
        self.assertNotIn("select 2", inserts[0]["content"])
        self.assertIn("select 2", inserts[1]["content"])
        self.assertIn("/2HOURS/", inserts[1]["file_path"])

    def test_variant_scripts_preserve_statement_separators_after_mr_parsing(self):
        sql = "create temp table tmp_rows (id int); insert into tmp_rows select 1; insert into dm.sb_wuc select * from tmp_rows;"
        result = _load_collect_target_sql()("dm.sb_wuc", [{"path": "dm.sb_wuc.sql", "sql": sql,
            "statements": prototype_review._split_sql_statements(sql)}])
        self.assertRegex(result["insert_sql"], r"create temp table tmp_rows \(id int\)\s*;")
        self.assertRegex(result["insert_sql"], r"insert into tmp_rows select 1\s*;")
        self.assertTrue(result["insert_sql"].endswith(";"))


class PrototypeReviewRetryTests(unittest.TestCase):
    def test_two_files_of_one_object_do_not_create_phantom_review_object(self):
        files = [{"path": path, "sql": sql, "statements": prototype_review._split_sql_statements(sql)}
                 for path, sql in [("config_files/meta/dm/failed_recreate.sql", "create table dm.failed(id int);"),
                                   ("config_files/meta/dm/failed_insert.sql", "insert into dm.failed select invalid_column;")]]
        def execute(**kw):
            plan = build_review_execution_plan(files=kw["files"], review_targets=kw["review_targets"])
            return [], [{**unit, "status": "error" if "invalid_column" in unit["sql_text"] else "ok",
                         "error_message": "unknown column" if "invalid_column" in unit["sql_text"] else ""} for unit in plan]
        dependencies = PrototypeReviewWorkflowDependencies(
            load_bundle=lambda **kw: {"files": files, "mr": {}}, get_meta_and_index=lambda: ([], {}),
            resolve_item=lambda **kw: {"target_fqn": kw["target_fqn"], "execution": kw["execution_row"], "warnings": []},
            execute_review=execute, gitlab_api_url="", gitlab_project="", gitlab_token="",
            gitlab_ssl_verify=True, analyst_gitlab_project="", dev_database_url="fixture")
        payload = SimpleNamespace(mr_input="1", task_text="", issue_summary="", dependent_views=[], linked_issues=[],
            release_date="", direction="", business_key_changed=None, entity_name="")
        result = build_prototype_review_result(payload, None, dependencies=dependencies)
        self.assertEqual([item["item_id"] for item in result["review_items"]], ["dm.failed::TABLE"])
        self.assertEqual(result["status"], "error")
        files[1].update(sql="insert into dm.failed select 1;", statements=["insert into dm.failed select 1"])
        payload.selected_item_ids = [item["item_id"] for item in result["review_items"]]
        retried = build_prototype_review_result(payload, None, dependencies=dependencies)
        self.assertEqual(retried["status"], "ok")
        self.assertEqual(len(retried["execution"]), 1)
        self.assertEqual([item["item_id"] for item in retried["review_items"]], ["dm.failed::TABLE"])

    def run_selected(self, files, target="dm.failed", overrides=None, selected_id=None):
        targets = infer_review_targets(files)
        chosen = next(t for t in targets if t["target_fqn"] == target)
        executed, checked = [], []
        def execute(**kw):
            executed.extend(kw["files"])
            t = kw["review_targets"][0]
            return [], [{"item_id": t["item_id"], "status": "ok", "path": t["path"]}]
        def resolve(**kw):
            checked.append(kw)
            return {"target_fqn": kw["target_fqn"], "warnings": [], "checks": {}, "execution": kw["execution_row"]}
        dependencies = PrototypeReviewWorkflowDependencies(
            load_bundle=lambda **kw: {"files": files, "mr": {}}, get_meta_and_index=lambda: ([], {}),
            resolve_item=resolve, execute_review=execute, gitlab_api_url="", gitlab_project="", gitlab_token="",
            gitlab_ssl_verify=True, analyst_gitlab_project="", dev_database_url="fixture")
        payload = SimpleNamespace(mr_input="1", task_text="", issue_summary="", dependent_views=[], linked_issues=[],
            release_date="", direction="", business_key_changed=None, entity_name="",
            selected_item_ids=[selected_id or chosen["item_id"]],
            item_overrides=[{"item_id": selected_id or chosen["item_id"], **(overrides or {})}])
        result = build_prototype_review_result(payload, None, dependencies=dependencies)
        return result, executed, checked

    def test_retry_does_not_execute_successful_neighbour_in_same_file(self):
        sql = "insert into dm.success select 1; insert into dm.failed select 2;"
        result, executed, checked = self.run_selected([{"path": "objects.sql", "sql": sql,
            "statements": prototype_review._split_sql_statements(sql)}], overrides={"key_attributes": ["new_key"]})
        self.assertEqual(len(executed), 1)
        self.assertIn("dm.failed", executed[0]["sql"])
        self.assertNotIn("dm.success", executed[0]["sql"])
        self.assertEqual(len(checked), 1)
        self.assertEqual(checked[0]["key_attributes_override"], ["new_key"])
        self.assertEqual([i["target_fqn"] for i in result["review_items"]], ["dm.failed"])

    def test_corrected_target_name_rebound_by_file_without_rerunning_successful_neighbour(self):
        files = [{"path": p, "sql": s, "statements": prototype_review._split_sql_statements(s)} for p, s in [
            ("dm/dm.failed.sql", "insert into dm.failed select 2;"),
            ("dm/dm.success.sql", "insert into dm.success select 1;")]]
        result, executed, checked = self.run_selected(files, selected_id="dm.failed_typo::TABLE", overrides={
            "target_fqn": "dm.failed_typo", "paths": ["dm/dm.failed.sql"], "object_type": "TABLE",
            "entity_name": "NIGHT", "key_attributes": ["new_key"]})
        self.assertEqual(result["item_id_aliases"], {"dm.failed_typo::TABLE": "dm.failed::TABLE"})
        self.assertEqual(len(executed), 1)
        self.assertNotIn("dm.success", executed[0]["sql"])
        self.assertEqual(checked[0]["key_attributes_override"], ["new_key"])

    def test_ambiguous_file_correction_requires_explicit_review(self):
        sql = "insert into dm.failed select 1; insert into dm.second select 2;"
        with self.assertRaisesRegex(ValueError, "однозначно"):
            self.run_selected([{"path": "objects.sql", "sql": sql, "statements": prototype_review._split_sql_statements(sql)}],
                selected_id="dm.old::TABLE", overrides={"target_fqn": "dm.old", "paths": ["objects.sql"]})

    def test_changed_variant_id_matches_only_its_entity(self):
        from api.services.prototype_review_retry import resolve_retry_item_ids
        targets = PrototypeSqlAlgorithmTests().targets()
        old = {"item_id": "old-variant", "target_fqn": "dm.sb_wuc", "object_type": "TABLE",
            "sql_variant_mode": "separate", "entity_name": "2hours", "paths": ["dm_update.sb_wuc.sql"]}
        selected, aliases = resolve_retry_item_ids(["old-variant"], targets, [old])
        self.assertEqual(selected, {targets[1]["item_id"]})
        self.assertEqual(aliases, {"old-variant": targets[1]["item_id"]})

    def test_validation_of_unselected_file_does_not_block_selected_object(self):
        files = [{"path": p, "sql": s, "statements": prototype_review._split_sql_statements(s)} for p, s in [
            ("dm.failed.sql", "insert into dm.failed select 200;"),
            ("dm.other.sql", "insert into dm.other select * from userdata.secret;")]]
        result, executed, _ = self.run_selected(files)
        self.assertEqual(result["status"], "ok")
        self.assertIn("select 200", executed[0]["sql"])
        self.assertNotIn("userdata", executed[0]["sql"])

    def test_downstream_results_marked_stale_without_automatic_execution(self):
        files = [{"path": p, "sql": s, "statements": prototype_review._split_sql_statements(s)} for p, s in [
            ("dm.failed.sql", "insert into dm.failed select 200;"),
            ("dm.downstream.sql", "insert into dm.downstream select * from dm.failed;")]]
        result, executed, _ = self.run_selected(files)
        self.assertEqual(len(executed), 1)
        self.assertEqual(result["invalidated_item_ids"], ["dm.downstream::TABLE"])

    def test_source_snapshot_prevents_publishing_changed_sql_with_old_checks(self):
        from api.services.prototype_review_retry import sql_fingerprint, validate_review_sources
        files = [{"path": "dm.failed.sql", "sql": "insert into dm.failed select 1;"}]
        item = {"target_fqn": "dm.failed", "paths": ["dm.failed.sql"]}
        item["sql_fingerprint"] = sql_fingerprint(item, files)
        validate_review_sources([item], files)
        with self.assertRaisesRegex(ValueError, "изменился после проверки"):
            validate_review_sources([item], [{"path": "dm.failed.sql", "sql": "insert into dm.failed select 2;"}])

    def test_prepare_failure_prevents_insert_execution(self):
        sql = "insert into dm.failed select 1;"
        files = [{"path": "dm.failed.sql", "sql": sql, "statements": [sql]}]
        cursor = SimpleNamespace(execute=lambda *_: self.fail("INSERT must not run after failed TRUNCATE"), close=lambda: None)
        conn = SimpleNamespace(cursor=lambda: cursor, close=lambda: None)
        engine = SimpleNamespace(raw_connection=lambda: conn, dispose=lambda: None)
        with patch.object(prototype_review, "create_engine", return_value=engine), patch.object(
            prototype_review, "prepare_target_table_in_dev", side_effect=RuntimeError("lock timeout")):
            prep, rows = prototype_review.execute_sql_review_items_in_dev(
                dev_database_url="fixture", files=files, review_targets=infer_review_targets(files))
        self.assertEqual(prep[0]["status"], "error")
        self.assertEqual(rows[0]["status"], "error")
        self.assertIn("lock timeout", rows[0]["error_message"])


class SourceLoadEntityIdentityTests(unittest.TestCase):
    @staticmethod
    def yaml_text(entity="FIRST", table_id=101, entity_id=11):
        return (f"table_schema: stg\ntable_name: target\nentity_name: {entity}\n"
                f"table_id: {table_id}\nentity_id: {entity_id}\n"
                "sql_query_insert_init: meta/FIRST/stg/target/insert.sql\n")

    @staticmethod
    def parse_yaml(source):
        result = {}
        for line in str(source or "").splitlines():
            if ":" in line and not line.startswith(" "):
                key, value = line.split(":", 1)
                value = value.strip().strip('"').strip("'")
                result[key] = int(value) if value.isdigit() else value
        return result

    class Engine:
        def __init__(self, existing=None, owners=None):
            self.existing = existing or {}
            self.owners = owners or {}
        def connect(self): return self
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def execute(self, query, params):
            value = self.existing.get(params.get("entity_id"))
            owner = self.owners.get(params.get("table_id"))
            return SimpleNamespace(scalar=lambda: value, mappings=lambda: SimpleNamespace(first=lambda: owner))

    def prepare(self, names=None, **kwargs):
        return stg_source_loader.prepare_source_load_yaml_contents(
            engine=kwargs.pop("engine", self.Engine()), yaml_content=kwargs.pop("yaml_content", self.yaml_text()),
            entity_names=names or ["FIRST", "SECOND", "THIRD"], schema_name=kwargs.pop("schema_name", "stg"), table_name="target", **kwargs,
        )

    def test_each_entity_has_own_ids_and_plain_name(self):
        with (
            patch.object(entity_dev_meta.yaml, "safe_load", side_effect=self.parse_yaml),
            patch.object(entity_dev_meta, "_lookup_entity_id", side_effect=lambda _, n: {"FIRST": 11, "SECOND": 22, "THIRD": 33}[n]),
            patch.object(entity_dev_meta, "_reserve_next_table_id", side_effect=[102, 103]) as reserve,
        ):
            result = self.prepare()
        self.assertEqual(reserve.call_count, 2)
        self.assertEqual([self.parse_yaml(t)["table_id"] for t in result.values()], [101, 102, 103])
        self.assertEqual([self.parse_yaml(t)["entity_id"] for t in result.values()], [11, 22, 33])
        for name, content in result.items():
            self.assertIn(f"entity_name: {name}\n", content)
            self.assertNotIn(f'entity_name: "{name}"', content)
            self.assertIn("sql_query_insert_init: meta/FIRST/stg/target/insert.sql", content)

    def test_old_dict_stg_draft_dependency_is_corrected_before_publication(self):
        original = self.yaml_text().replace('table_schema: stg', 'table_schema: dict_stg') + 'depends_on:\n  raw_ext:\n    - target_READ\n'
        def parse(value):
            result = self.parse_yaml(value)
            if '\n  raw_ext:' in value:
                result['depends_on'] = {'raw_ext': ['target_READ']}
            return result
        with (
            patch.object(entity_dev_meta.yaml, 'safe_load', side_effect=parse),
            patch.object(entity_dev_meta, '_lookup_entity_id', side_effect=lambda _, n: {'FIRST': 11, 'SECOND': 22, 'THIRD': 33}[n]),
            patch.object(entity_dev_meta, '_reserve_next_table_id', side_effect=[102, 103]),
        ):
            contents = self.prepare(yaml_content=original, schema_name='dict_stg')
        for content in contents.values():
            self.assertIn('depends_on:\n  dict_raw_ext:\n    - target_READ', content)
            self.assertNotIn('\n  raw_ext:', content)

    def test_preview_ids_are_reused_on_issue_creation(self):
        drafts = {name: self.yaml_text(name, tid, eid) for name, tid, eid in
                  [("FIRST", 101, 11), ("SECOND", 102, 22), ("THIRD", 103, 33)]}
        with (
            patch.object(entity_dev_meta.yaml, "safe_load", side_effect=self.parse_yaml),
            patch.object(entity_dev_meta, "_lookup_entity_id", side_effect=lambda _, n: {"FIRST": 11, "SECOND": 22, "THIRD": 33}[n]),
            patch.object(entity_dev_meta, "_reserve_next_table_id", side_effect=AssertionError("must not allocate again")),
        ):
            result = self.prepare(yaml_contents=drafts)
        self.assertEqual(result, drafts)

    def test_old_source_form_fields_are_removed_for_all_entity_yamls(self):
        original = self.yaml_text() + "source_schema_name: SAPSR3\nsource_table_name: ZAL_RESIDUES\nfields: MANDT\nprimary_key: MANDT\ndistribution_field: RN\n"
        with (
            patch.object(entity_dev_meta.yaml, "safe_load", side_effect=self.parse_yaml),
            patch.object(entity_dev_meta, "_lookup_entity_id", side_effect=lambda _, n: {"FIRST": 11, "SECOND": 22, "THIRD": 33}[n]),
            patch.object(entity_dev_meta, "_reserve_next_table_id", side_effect=[102, 103]),
        ):
            contents = self.prepare(yaml_content=original)
        self.assertEqual(len(contents), 3)
        for content in contents.values():
            parsed = self.parse_yaml(content)
            self.assertTrue(parsed["table_id"] > 0)
            self.assertIn("sql_query_insert_init", parsed)
            self.assertTrue(stg_source_loader.SOURCE_FORM_YAML_FIELDS.isdisjoint(parsed))

    def test_existing_entity_specific_catalog_ids_are_preserved(self):
        with (
            patch.object(entity_dev_meta.yaml, "safe_load", side_effect=self.parse_yaml),
            patch.object(entity_dev_meta, "_lookup_entity_id", side_effect=lambda _, n: {"FIRST": 11, "SECOND": 22}[n]),
            patch.object(entity_dev_meta, "_reserve_next_table_id", side_effect=AssertionError("existing IDs must survive")),
        ):
            result = self.prepare(names=["FIRST", "SECOND"], engine=self.Engine(existing={11: 501, 22: 702}))
        self.assertEqual(self.parse_yaml(result["FIRST"])["table_id"], 501)
        self.assertEqual(self.parse_yaml(result["SECOND"])["table_id"], 702)

    def test_git_identity_survives_when_object_not_yet_loaded_into_catalog(self):
        with (
            patch.object(entity_dev_meta.yaml, "safe_load", side_effect=self.parse_yaml),
            patch.object(entity_dev_meta, "_lookup_entity_id", side_effect=lambda _, n: {"FIRST": 11, "SECOND": 22}[n]),
            patch.object(entity_dev_meta, "_reserve_next_table_id", side_effect=AssertionError("Git ID must survive")),
        ):
            result = self.prepare(names=["FIRST", "SECOND"],
                read_existing_yaml=lambda n: self.yaml_text(n, 801, 22) if n == "SECOND" else None)
        self.assertEqual(self.parse_yaml(result["SECOND"])["table_id"], 801)

    def test_duplicate_draft_ids_stop_publication(self):
        with (
            patch.object(entity_dev_meta.yaml, "safe_load", side_effect=self.parse_yaml),
            patch.object(entity_dev_meta, "_lookup_entity_id", side_effect=lambda _, n: {"FIRST": 11, "SECOND": 22}[n]),
            self.assertRaisesRegex(ValueError, "Одинаковый table_id"),
        ):
            self.prepare(names=["FIRST", "SECOND"], yaml_contents={"FIRST": self.yaml_text(), "SECOND": self.yaml_text("SECOND", 101, 22)})

    def test_id_owned_by_another_object_is_rejected(self):
        with (
            patch.object(entity_dev_meta.yaml, "safe_load", side_effect=self.parse_yaml),
            patch.object(entity_dev_meta, "_lookup_entity_id", return_value=11),
            self.assertRaisesRegex(ValueError, "принадлежит другому объекту"),
        ):
            self.prepare(names=["FIRST"], engine=self.Engine(owners={101: dict(entity_id=99, table_schema="stg", table_name="target")}))

    def test_changed_target_requires_regeneration(self):
        with patch.object(entity_dev_meta.yaml, "safe_load", side_effect=self.parse_yaml), self.assertRaisesRegex(ValueError, "изменились"):
            self.prepare(yaml_content=self.yaml_text().replace("table_name: target", "table_name: other"))

    def test_digit_prefixed_schedule_name_stays_plain(self):
        with (
            patch.object(entity_dev_meta.yaml, "safe_load", side_effect=self.parse_yaml),
            patch.object(entity_dev_meta, "_lookup_entity_id", return_value=11),
        ):
            result = self.prepare(names=["1C_FI"], yaml_content=self.yaml_text("1C_FI"))
        self.assertIn("entity_name: 1C_FI\n", result["1C_FI"])

    def test_unknown_entity_stops_without_allocating_another_id(self):
        with (
            patch.object(entity_dev_meta.yaml, "safe_load", side_effect=self.parse_yaml),
            patch.object(entity_dev_meta, "_lookup_entity_id", side_effect=lambda _, n: 11 if n == "FIRST" else None),
            patch.object(entity_dev_meta, "_reserve_next_table_id") as reserve,
            self.assertRaisesRegex(ValueError, "Не найден entity_id"),
        ):
            self.prepare(names=["FIRST", "MISSING"])
        reserve.assert_not_called()

    def test_changed_entity_list_requires_regeneration(self):
        with patch.object(entity_dev_meta.yaml, "safe_load", side_effect=self.parse_yaml), self.assertRaisesRegex(ValueError, "Список сущностей изменился"):
            self.prepare(yaml_contents={"FIRST": self.yaml_text()})

    def test_embedded_source_delivery_passes_entity_specific_yaml_to_git(self):
        prepared = {"FIRST": self.yaml_text(), "SECOND": self.yaml_text("SECOND", 102, 22)}
        saved = []
        def save(**kwargs):
            saved.append(kwargs)
            return dict(branch_name="feature/DWH-17", changed_files=[])
        params = {f.name: "" for f in fields(PrototypeIssueDeliveryDependencies)}
        params.update(
            engine=None, collect_target_sql=lambda **kwargs: {}, save_gp_bundle=save,
            prepare_source_load=lambda **kwargs: prepared, create_meta_mr=lambda **kwargs: {},
            publish_dbt=lambda **kwargs: {},
        )
        result = deliver_prototype_issue(
            issue_result={"issue_id": "DWH-17", "raw": {"id": "2-17"}}, review_items=[],
            bundle={"files": [], "deleted_files": []}, user=SimpleNamespace(email="engineer@example.com"),
            source_load=dict(target_schema="stg", target_table="target", entity_name="FIRST, SECOND", yaml_content=self.yaml_text()),
            dependencies=PrototypeIssueDeliveryDependencies(**params),
        )
        self.assertIsNone(result["meta_error"])
        self.assertEqual(saved[0]["yaml_content"], prepared["FIRST"])
        self.assertEqual(saved[0]["replica_yaml_contents"], {"SECOND": prepared["SECOND"]})


class SourceLoaderSapNamesTests(unittest.TestCase):
    def test_sap_names_pass_to_function_unchanged_for_all_and_explicit_fields(self):
        source = "/BIC/ATR_TO13000"
        target = "BIP_/BIC/ATR_T013000"
        for fields in ("ALL", "REQUEST,/BIC/ZTRSRVTYP,DATAPAKID,RECORD"):
            with self.subTest(fields=fields):
                captured = []
                recreate = ("select tech_etl.etl_source_to_greenplum_new("
                    f"v_source_table_name := '{source}', v_target_table_name := '{target}');")
                notices = [f"NOTICE: ALL FIELDS {fields}", "NOTICE: Garbage: t",
                    f'NOTICE: DML INSERT QUERY: INSERT INTO STG."{target}" SELECT * FROM RAW_EXT."{target}_READ";',
                    "NOTICE: Value: 1688724", f"NOTICE: QUERY CREATE WITH FIELDS: {recreate}"]
                def execute(query, args):
                    captured.append((query, args))
                    raw.notices.extend(notices)
                cursor = SimpleNamespace(execute=execute, close=lambda: None)
                raw = SimpleNamespace(cursor=lambda: cursor, commit=lambda: None, close=lambda: None, notices=[])
                class Engine:
                    def connect(self): return self
                    def __enter__(self): return self
                    def __exit__(self, *args): return False
                    def execute(self, *args):
                        return SimpleNamespace(mappings=lambda: SimpleNamespace(first=lambda: {
                            "server_id": 2, "source_type": "oracle", "server_name": "oracle_sap_bi_prod"}, all=lambda: []))
                    def raw_connection(self): return raw
                result = stg_source_loader.run_source_loader(Engine(), dict(
                    source_schema="SAPSR3", source_table=source, target_schema="stg", target_table=target,
                    primary_key="REQUEST, DATAPAKID, RECORD", distribution_field="RN", server_id=2, fields=fields))
                self.assertEqual(result["status"], "ok")
                self.assertEqual(captured[0][1], ("SAPSR3", source, fields, "STG", target, "2", "RN",
                    '"REQUEST" || "DATAPAKID" || "RECORD"'))
                self.assertIn("v_source_table_name := %s", captured[0][0])
                self.assertNotIn(source, captured[0][0])
                self.assertEqual(result["recreate_sql"], recreate)
                self.assertIn(f'STG."{target}"', result["insert_sql"])
                self.assertEqual(result["truncate_sql"], f'truncate table stg."{target}";')
                self.assertEqual(source_loader_parameters_from_sql(result["recreate_sql"])["source_table_name"], source)

    def test_sap_namespace_columns_supported_in_primary_key(self):
        self.assertEqual(_primary_key_expression('REQUEST, /BIC/ZTRSRVTYP'), '"REQUEST" || "/BIC/ZTRSRVTYP"')

    def test_invalid_identifiers_still_rejected(self):
        for value in ("/", "//BIC/ABC", "/BIC/A;DROP TABLE stg.x", "/BIC/A'", "../ABC", "/BIC/A--", "A B"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                stg_source_loader._identifier(value, "Таблица источника")


class SourceLoadWithoutYamlTests(unittest.TestCase):
    class MissingYaml(Exception):
        pass

    class HttpError(Exception):
        def __init__(self, status_code, detail):
            super().__init__(detail)
            self.status_code = status_code

    def run_loader(self, existing=None, git_exists=False, git_error=None, target_schema="stg"):
        events = []
        engine = SourceLoadEntityIdentityTests.Engine(existing=existing)
        def read(**kwargs):
            if git_error:
                raise git_error
            if git_exists and kwargs["entity_name"] == "FIRST":
                return {"yaml_content": SourceLoadEntityIdentityTests.yaml_text(table_id=501).replace("table_schema: stg", f"table_schema: {target_schema}")}
            raise self.MissingYaml()
        def init(**kwargs):
            events.append("init")
            return {"yaml_content": SourceLoadEntityIdentityTests.yaml_text().replace("table_schema: stg", f"table_schema: {target_schema}")}
        def load(dev_engine, payload):
            events.append("load")
            self.assertEqual(payload["entity_name"], "FIRST")
            return {"status": "ok", "server": {"source_type": "oracle"}, "insert_sql": "insert into stg.target select 1;"}
        namespace = dict(Request=object, _require_authenticated=lambda _: SimpleNamespace(email="test@example.com"),
            source_load_entity_names=stg_source_loader.source_load_entity_names,
            read_meta_workspace_branch_gp_bundle=read, MetaWorkspaceObjectNotFoundError=self.MissingYaml,
            init_entity_dev_meta_bundle=init, target_table_exists=lambda *args: True,
            prepare_source_load_yaml_contents=stg_source_loader.prepare_source_load_yaml_contents,
            engine=engine, dev_engine=object(), yaml=entity_dev_meta.yaml, _dump_yaml=json.dumps,
            run_source_loader=load, HTTPException=self.HttpError, traceback=__import__("traceback"))
        namespace.update({key: "fixture" for key in ("ENTITY_META_GIT_REPO", "ENTITY_META_GIT_META_ROOT",
            "META_WORKSPACE_ROOT", "PROTOTYPE_ETL_BASE_BRANCH", "BASE_DIR", "ENTITY_META_DIR", "DEV_ENTITY_META_DIR")})
        module = ast.parse(Path("api/main.py").read_text())
        nodes = [n for n in module.body if isinstance(n, ast.FunctionDef) and n.name in {
            "_prototype_prepare_source_load_yamls", "run_admin_prototype_source_load"}]
        exec(compile(ast.Module(body=nodes, type_ignores=[]), "api/main.py", "exec"), namespace)
        data = dict(entity_name="FIRST, SECOND", target_schema=target_schema, target_table="target", server_id=6,
            source_schema="SRC", source_table="SOURCE_TARGET", fields="ID,SOURCE_NAME", primary_key="id", distribution_field="id")
        payload = SimpleNamespace(**data, model_dump=lambda: dict(data))
        with (
            patch.object(entity_dev_meta.yaml, "safe_load", side_effect=SourceLoadEntityIdentityTests.parse_yaml),
            patch.object(entity_dev_meta, "_lookup_entity_id", side_effect=lambda _, name: {"FIRST": 11, "SECOND": 22}[name]),
            patch.object(entity_dev_meta, "_reserve_next_table_id", return_value=102),
        ):
            result = namespace["run_admin_prototype_source_load"](payload, None)
        return result, events

    def test_hand_created_dev_table_without_yaml_generates_metadata_and_runs_function(self):
        result, events = self.run_loader()
        self.assertEqual(events, ["init", "load"])
        self.assertEqual(result["status"], "ok")
        contents = {name: json.loads(content) for name, content in result["yaml_contents"].items()}
        self.assertEqual([contents[n]["table_id"] for n in ("FIRST", "SECOND")], [101, 102])
        self.assertEqual([contents[n]["entity_id"] for n in ("FIRST", "SECOND")], [11, 22])
        self.assertEqual(contents["FIRST"]["source_id"], 6)
        self.assertEqual(contents["FIRST"]["source_type"], "ORACLE")
        for content in contents.values():
            for field in stg_source_loader.SOURCE_FORM_YAML_FIELDS:
                self.assertNotIn(field, content)

    def test_source_dependency_schema_matches_target_for_all_entities(self):
        for schema, external in (("stg", "raw_ext"), ("dict_stg", "dict_raw_ext")):
            with self.subTest(schema=schema):
                result, _ = self.run_loader(target_schema=schema)
                for content in result['yaml_contents'].values():
                    self.assertEqual(json.loads(content)['depends_on'], {external: ['target_READ']})

    def test_missing_yaml_keeps_catalog_ids_for_each_entity(self):
        result, events = self.run_loader(existing={11: 501, 22: 702})
        self.assertEqual(events, ["init", "load"])
        self.assertEqual([json.loads(result["yaml_contents"][n])["table_id"] for n in ("FIRST", "SECOND")], [501, 702])

    def test_existing_git_yaml_still_used_without_initialization(self):
        result, events = self.run_loader(existing={11: 501, 22: 702}, git_exists=True)
        self.assertEqual(events, ["load"])
        self.assertEqual(json.loads(result["yaml_content"])["table_id"], 501)

    def test_git_access_error_does_not_fall_back_to_new_metadata(self):
        with self.assertRaises(self.HttpError) as raised:
            self.run_loader(git_error=ValueError("Git access denied"))
        self.assertEqual(raised.exception.status_code, 400)
        self.assertIn("Git access denied", str(raised.exception))


class PrototypeViewDbtDeliveryTests(unittest.TestCase):
    @staticmethod
    def publish(items, files, existing=None, *, mode="khd"):
        from test_dbt_metadata_layout import Git
        git = Git(existing or {})
        items=[{**item, 'entity_name':item.get('entity_name') or 'DAILY'} for item in items]
        with (
            patch.dict('os.environ', {'DBT_GITLAB_TOKEN':'test-token','DBT_GITLAB_PROJECT':'dwh/dbt'}),
            patch.object(prototype_review_delivery,'resource_exists',git.exists),
            patch.object(prototype_review_delivery,'file_content',git.content),
            patch.object(prototype_review_delivery,'_gitlab_json_request',git.request),
        ):
            result=prototype_review_delivery.publish_dbt_registry(task_id='SDS-12345' if mode=='ohd' else 'DWH-12345',
                author='engineer@example.com',review_items=items,changed_files=files,mode=mode,
                **({'gitlab_project':'ohd/dbt','gitlab_token':'ohd-test-token','gitlab_api_url':'https://ohd.example/api/v4'} if mode=='ohd' else {}))
        return result,git.commits

    @staticmethod
    def view(name="dm_view.sales", **extra):
        return dict(target_fqn=name, object_type="VIEW", paths=["views.sql"], key_attributes=[], **extra)

    def test_view_only_review_creates_sql_and_mr_without_dq(self):
        result, commits = self.publish([self.view()], [dict(path="views.sql", statements=[
            "create or replace view dm_view.sales as select * from dm.sales;",
        ])])
        self.assertEqual(result["status"], "ok")
        self.assertTrue(result["mr_url"])
        actions = commits[0]["actions"]
        self.assertEqual(len(actions), 2)
        model = next(a for a in actions if a["file_path"].endswith(".sql"))
        self.assertEqual(model["file_path"], "dbt_greenplum_elt/models_metadata/dm_view/DAILY/dm_view.sales.sql")
        self.assertIn("create or replace view dm_view.sales", model["content"])
        self.assertFalse(any(f["file_kind"] == "dq_model" for f in result["files"]))

    def test_existing_view_sql_is_updated(self):
        path = "dbt_greenplum_elt/models_metadata/dm_view/DAILY/dm_view.sales.sql"
        _, commits = self.publish([self.view()], [dict(path="views.sql", statements=[
            "create view dm_view.sales as select 2;",
        ])], existing={path: "create view dm_view.sales as select 1;\n"})
        self.assertEqual(next(a for a in commits[0]["actions"] if a["file_path"].endswith(".sql"))["action"], "update")

    def test_unchanged_view_sql_does_not_create_an_empty_commit(self):
        files = [dict(path="views.sql", statements=["create view dm_view.sales as select 1;"])]
        _, commits = self.publish([self.view()], files)
        existing = {action["file_path"]:action["content"] for action in commits[0]["actions"]}
        result, commits = self.publish([self.view()], files, existing=existing)
        self.assertEqual(result["status"], "skipped")
        self.assertEqual(result["files"][0]["action"], "unchanged")
        self.assertEqual(commits, [])

    def test_multiple_views_in_one_file_publish_only_their_own_sql(self):
        _, commits = self.publish([self.view("dm_view.first"), self.view("dm_view.second")], [
            dict(path="views.sql", statements=["create view dm_view.first as select 1;", "create view dm_view.second as select 2;"]),
        ])
        self.assertEqual(len(commits[0]["actions"]), 4)
        first = next(a["content"] for a in commits[0]["actions"] if a["file_path"].endswith("first.sql"))
        self.assertIn("create view dm_view.first", first)
        self.assertNotIn("create view dm_view.second", first)

    def test_skipped_dev_execution_does_not_skip_greenplum_sql_publication(self):
        result, commits = self.publish([self.view(skip_dev_execution=True)], [
            dict(path="views.sql", statements=["create view dm_view.sales as select 1;"]),
        ])
        self.assertEqual(result["status"], "ok")
        self.assertEqual(len(commits[0]["actions"]), 2)

    def test_clickhouse_views_stay_out_of_greenplum_dbt(self):
        result, commits = self.publish([self.view(is_clickhouse_view=True, skip_dev_execution=True)], [
            dict(path="views.sql", statements=["create view dm_view.sales as select 1;"]),
        ])
        self.assertEqual(result["status"], "skipped")
        self.assertEqual(commits, [])

    def test_view_without_sql_is_reported_instead_of_silently_dropped(self):
        with self.assertRaisesRegex(ValueError, "Не найден SQL представления"):
            self.publish([self.view()], [])

    def test_table_registry_and_dq_are_kept_in_mixed_review(self):
        table = dict(target_fqn="dm.sales", object_type="TABLE", paths=["table.sql"], key_attributes=["id"])
        result, commits = self.publish([table, self.view()], [
            dict(path="table.sql", statements=["create table dm.sales (id int);"]),
            dict(path="views.sql", statements=["create view dm_view.sales as select * from dm.sales;"]),
        ])
        kinds = [f["file_kind"] for f in result["files"]]
        self.assertEqual(kinds.count("model_sql"), 2)
        self.assertEqual(kinds.count("registry"), 2)
        self.assertEqual(kinds.count("dq_model"), 1)
        self.assertEqual(len(commits[0]["actions"]), 5)

    def test_khd_and_ohd_registry_publish_source_name_with_original_case(self):
        for mode in ("khd", "ohd"):
            for name in ("SALES_PLAN", "sales_plan", "Sales_Plan"):
                with self.subTest(mode=mode, name=name):
                    item = dict(target_fqn="dm.sales_plan", object_type="TABLE",
                                paths=["table.sql"], key_attributes=["id"])
                    _, commits = self.publish([item], [dict(path="table.sql", statements=[
                        f"create table dm.{name} (id int);",
                    ])], mode=mode)
                    registry = next(a for a in commits[0]["actions"] if a["file_path"].endswith(".yml"))
                    self.assertIn(f"  table_name: {name}\n", registry["content"])
                    self.assertTrue(registry["file_path"].endswith("dm/DAILY/dm.sales_plan.yml"))


class PrototypeYamlFlagTests(unittest.TestCase):
    def test_refresh_keeps_mixed_case_and_existing_ids(self):
        source = ast.parse(Path("api/main.py").read_text())
        node = next(n for n in source.body if isinstance(n, ast.FunctionDef) and n.name == "_prototype_review_refresh_yaml_identity")
        physical = "s1c_SI_AluminaRemains_AI"
        for target in (physical, physical.lower()):
            with self.subTest(target=target):
                generated = dict(table_name=physical.lower(), table_schema="stg", table_id=7440,
                                 entity_id=34, entity_name="TRANSPORTATION", object_type="TABLE")
                namespace = {
                    "yaml": SimpleNamespace(safe_load=json.loads), "_dump_yaml": json.dumps,
                    "_physical_table_name": entity_dev_meta._physical_table_name,
                    "engine": SimpleNamespace(connect=lambda: __import__("contextlib").nullcontext(None)),
                    "BASE_DIR": Path.cwd(), "ENTITY_META_DIR": "prod", "DEV_ENTITY_META_DIR": "dev",
                    "TABLE_TABLES_META": "tech_etl.tables_meta",
                    "init_entity_dev_meta_bundle": lambda **kwargs: {"exists": True, "yaml_content": json.dumps(generated)},
                    "get_table_id_by_fqn": lambda *args: 7440,
                }
                exec(compile(ast.Module(body=[node], type_ignores=[]), "api/main.py", "exec"), namespace)
                result = json.loads(namespace[node.name](item={
                    "target_fqn": f"stg.{target}", "entity_name": "TRANSPORTATION",
                    "yaml_content": json.dumps(dict(table_name=physical, table_id=7440, entity_id=34)),
                }))
                self.assertEqual(result["table_name"], physical)
                self.assertEqual(result["table_id"], 7440)
                self.assertEqual(result["entity_id"], 34)

    def test_refresh_preserves_explicit_or_existing_flag(self) -> None:
        source = ast.parse(Path("api/main.py").read_text())
        node = next(n for n in source.body if isinstance(n, ast.FunctionDef) and n.name == "_prototype_review_refresh_yaml_identity")
        for existing, submitted, generated_flag, expected in (
            (True, {}, True, True),
            (True, {"flag_has_views": False}, True, False),
            (False, {"flag_has_views": False}, True, False),
            (False, {}, True, False),
        ):
            with self.subTest(existing=existing, submitted=submitted):
                generated = {
                    "table_name": "sales", "table_schema": "dm", "table_id": 7,
                    "entity_name": "SALES", "object_type": "TABLE", "flag_has_views": generated_flag,
                }
                namespace = {
                    "yaml": SimpleNamespace(safe_load=json.loads), "_dump_yaml": json.dumps,
                    "_physical_table_name": entity_dev_meta._physical_table_name,
                    "engine": SimpleNamespace(connect=lambda: __import__("contextlib").nullcontext(None)),
                    "BASE_DIR": Path.cwd(), "ENTITY_META_DIR": "prod", "DEV_ENTITY_META_DIR": "dev",
                    "TABLE_TABLES_META": "tech_etl.tables_meta",
                    "init_entity_dev_meta_bundle": lambda **kwargs: {"exists": existing, "yaml_content": json.dumps(generated)},
                    "get_table_id_by_fqn": lambda *args: 7,
                }
                exec(compile(ast.Module(body=[node], type_ignores=[]), "api/main.py", "exec"), namespace)
                result = json.loads(namespace[node.name](item={
                    "target_fqn": "dm.sales", "entity_name": "SALES", "object_type": "TABLE",
                    "yaml_content": json.dumps(submitted),
                }))
                self.assertIs(result["flag_has_views"], expected)
                self.assertEqual(result["object_type"], "TABLE")


class EntityMetaDependenciesTests(unittest.TestCase):
    def test_generated_mixed_case_table_name_keeps_lowercase_git_directory(self):
        name = "s1c_SI_AluminaRemains_AI"
        with TemporaryDirectory() as prod, TemporaryDirectory() as dev, patch.object(entity_dev_meta, "_lookup_entity_id", return_value=34):
            payload = _build_generated_yaml(
                engine=None, prod_root=Path(prod), dev_root=Path(dev),
                entity_name="TRANSPORTATION", schema_name="stg", table_name=name,
            )
        self.assertEqual(payload["table_name"], name)
        self.assertIn("/stg/s1c_si_aluminaremains_ai/", payload["sql_query_recreate_init"])

    def test_bundle_identity_preserves_physical_case_and_id_across_refresh(self):
        original = {"table_name": "s1c_SI_AluminaRemains_AI", "table_id": 7440, "entity_id": 34, "object_type": "TABLE"}
        with (
            patch.object(entity_dev_meta, "_load_yaml_text", return_value=original),
            patch.object(entity_dev_meta, "_dump_yaml", side_effect=json.dumps),
        ):
            content = entity_dev_meta._apply_bundle_identity(
                yaml_content="fixture", entity_name="TRANSPORTATION", schema_name="stg",
                table_name="s1c_si_aluminaremains_ai", entity_id=34,
            )
        payload = json.loads(content)
        self.assertEqual(payload["table_name"], "s1c_SI_AluminaRemains_AI")
        self.assertEqual(payload["table_id"], 7440)
        self.assertEqual(payload["entity_id"], 34)

    def test_quoted_sql_recovers_case_from_normalized_target(self):
        name = entity_dev_meta._physical_table_name(
            "stg", "s1c_si_aluminaremains_ai", yaml_table_name="s1c_si_aluminaremains_ai",
            sql_text='create table "stg"."s1c_SI_AluminaRemains_AI" (id int);',
        )
        self.assertEqual(name, "s1c_SI_AluminaRemains_AI")

    def test_case_detection_ignores_comments_and_sql_string_literals(self):
        sql = '''-- stg."S1C_SI_ALUMINAREMAINS_AI"
        /* stg."S1C_SI_ALUMINAREMAINS_AI" */
        select 'stg."S1C_SI_ALUMINAREMAINS_AI"';
        create table stg."s1c_SI_AluminaRemains_AI" (id int);
        '''
        self.assertEqual(entity_dev_meta._physical_table_name("stg", "s1c_si_aluminaremains_ai", sql_text=sql), "s1c_SI_AluminaRemains_AI")

    def test_validation_restores_case_without_changing_identity(self):
        original = dict(table_name="s1c_si_aluminaremains_ai", table_schema="stg", table_id=7440,
                        entity_id=34, entity_name="TRANSPORTATION", object_type="TABLE")
        with (
            patch.object(entity_dev_meta.yaml, "safe_load", return_value=original),
            patch.object(entity_dev_meta, "_dump_yaml", side_effect=json.dumps),
        ):
            result = validate_entity_dev_meta_bundle(
                base_dir=Path.cwd(), prod_root_value="missing-prod-root", dev_root_value="missing-dev-root",
                entity_name="TRANSPORTATION", schema_name="stg", table_name="s1c_si_aluminaremains_ai",
                key_attributes=["id"], source_object_key=None, yaml_content="fixture",
                recreate_sql='create table stg."s1c_SI_AluminaRemains_AI" (id int);',
                insert_sql='insert into stg."s1c_SI_AluminaRemains_AI" select 1;', truncate_sql="select 1;",
            )
        payload = json.loads(result["normalized"]["yaml_content"])
        self.assertEqual(payload["table_name"], "s1c_SI_AluminaRemains_AI")
        self.assertEqual(payload["table_id"], 7440)
        self.assertEqual(payload["entity_id"], 34)

    def test_review_item_preserves_quoted_target_for_yaml_refresh_and_dev_checks(self):
        checks = []
        def query(**kwargs):
            checks.append(kwargs["target_fqn"])
            return {"row_count": 1, "duplicate_groups": 0}
        resolver = SimpleNamespace(
            find_meta=lambda _: None, find_meta_variants=lambda _: [], get_click_meta_index=lambda: {"meta": {}},
            clean_table_name=lambda name: name,
            impact_summary=lambda _: {}, item_needs_attention=lambda _: (False, []),
            existing_null_conditions=lambda *a: [], existing_duplicate_filter=lambda *a: "",
            query_table_checks=query, dev_database_url="fixture",
        )
        result = resolve_prototype_review_item(
            target_fqn="stg.s1c_si_aluminaremains_ai", execution_row={"status": "ok"},
            related_files=[{"sql": 'create table stg."s1c_SI_AluminaRemains_AI" (id int);'}], resolver=resolver,
        )
        self.assertEqual(result["target_fqn"], "stg.s1c_SI_AluminaRemains_AI")
        self.assertEqual(checks, ["stg.s1c_SI_AluminaRemains_AI"])

    def test_new_table_does_not_inherit_neighbour_view_flags(self) -> None:
        with (
            TemporaryDirectory() as prod_dir,
            TemporaryDirectory() as dev_dir,
            patch.object(entity_dev_meta, "_find_template_payload", return_value={
                "object_type": "VIEW", "flag_has_views": True, "entity_id": 65,
            }),
            patch.object(entity_dev_meta, "_collect_used_table_ids", return_value={200}),
        ):
            payload = _build_generated_yaml(
                engine=None, prod_root=Path(prod_dir), dev_root=Path(dev_dir),
                entity_name="ENTITY", schema_name="dm", table_name="new_table",
            )
        self.assertEqual(payload["object_type"], "TABLE")
        self.assertIs(payload["flag_has_views"], False)
        self.assertEqual(payload["entity_id"], 65)
        self.assertTrue(payload["sql_query_insert_init"].endswith("sql_query_insert_init.sql"))

    def test_target_ddl_overrides_stale_view_type_without_using_helper_view(self) -> None:
        payload = {
            "table_name": "sales", "table_schema": "dm", "table_id": 6587,
            "entity_name": "SALES", "object_type": "VIEW", "flag_has_views": False,
            "table_load_mode": "TRUNCATE_INIT", "depends_on": {},
        }
        sql = "create view dm.helper as select 1; create table dm.sales (id int);"
        with (
            patch.object(entity_dev_meta.yaml, "safe_load", return_value=payload),
            patch.object(entity_dev_meta, "_dump_yaml", side_effect=json.dumps),
        ):
            result = validate_entity_dev_meta_bundle(
                base_dir=Path.cwd(), prod_root_value="missing-prod-root", dev_root_value="missing-dev-root",
                entity_name="SALES", schema_name="dm", table_name="sales", key_attributes=["id"],
                source_object_key=None, yaml_content="placeholder", recreate_sql=sql,
                insert_sql="insert into dm.sales select 1;", truncate_sql="truncate table dm.sales;",
            )
        normalized = json.loads(result["normalized"]["yaml_content"])
        self.assertEqual(normalized["object_type"], "TABLE")
        self.assertIs(normalized["flag_has_views"], False)
        self.assertNotEqual(normalized["sql_query_insert_init"], normalized["sql_query_recreate_init"])
        self.assertFalse(any("dm.helper" in error for error in result["errors"]))

    def test_view_validation_preserves_explicit_has_views_setting(self) -> None:
        payload = {
            "table_name": "sales", "table_schema": "dm", "table_id": 6587,
            "entity_name": "SALES", "object_type": "VIEW", "flag_has_views": False,
            "table_load_mode": "TRUNCATE_INIT", "depends_on": {},
        }
        with (
            patch.object(entity_dev_meta.yaml, "safe_load", return_value=payload),
            patch.object(entity_dev_meta, "_dump_yaml", side_effect=json.dumps),
        ):
            result = validate_entity_dev_meta_bundle(
                base_dir=Path.cwd(), prod_root_value="missing-prod-root", dev_root_value="missing-dev-root",
                entity_name="SALES", schema_name="dm", table_name="sales", key_attributes=[],
                source_object_key=None, yaml_content="placeholder",
                recreate_sql="create view dm.sales as select 1;", insert_sql="", truncate_sql="",
            )
        normalized = json.loads(result["normalized"]["yaml_content"])
        self.assertEqual(normalized["object_type"], "VIEW")
        self.assertIs(normalized["flag_has_views"], False)

    def test_ignores_ctes_and_aliases_in_depends_on(self) -> None:
        sql = """
        with t as (select * from dm_calc.source_data)
        select extract(year from t.dt_report)
        from t
        join dict_dds.calendar as mld on mld.dt = t.dt_report
        where extract(day from mld.dt) > 0
        """

        self.assertEqual(
            _build_depends_on(sql, target_schema="dm", target_table="target", known_schemas={"dm_calc", "dict_dds"}),
            {"dict_dds": ["calendar"], "dm_calc": ["source_data"]},
        )

    def test_ignores_relation_alias_used_in_extract_expression(self) -> None:
        sql = """
        create temp table pg_temp.calendar_plant_table (cal_day date);
        select cpt2.cal_day
        from pg_temp.calendar_plant_table as cpt2
        join dict_dds.material_stock_normative as msn
          on extract(year from cpt2.cal_day) = 2026;
        """

        self.assertEqual(
            _build_depends_on(sql, target_schema="dm", target_table="material_alumina_balance", known_schemas=set()),
            {"dict_dds": ["material_stock_normative"]},
        )

    def test_ignores_extract_from_cte_alias(self) -> None:
        sql = """
        with calendar_rows as (select current_date as cal_day)
        select extract(year from cpt2.cal_day)
        from calendar_rows as cpt2
        join dm.production_cost_plan as plan on true;
        """

        self.assertEqual(
            _build_depends_on(sql, target_schema="dm", target_table="target", known_schemas=set()),
            {"dm": ["production_cost_plan"]},
        )

    def test_source_id_is_automatic_outside_staging_schemas(self) -> None:
        self.assertIsNone(_automatic_source_id("stg"))
        self.assertIsNone(_automatic_source_id("dict_stg"))
        self.assertEqual(_automatic_source_id("dm"), 15)
        self.assertEqual(_automatic_source_id("dm_calc"), 15)
        self.assertEqual(_automatic_source_id("dds"), 6)
        self.assertEqual(_automatic_source_id("dm_view"), 6)

    def test_dm_view_insert_path_points_to_recreate_sql(self) -> None:
        payload = _build_default_yaml("SALES_MARGIN", "dm_view", "margin_report")

        self.assertEqual(payload["source_id"], 6)
        self.assertEqual(
            payload["sql_query_insert_init"],
            payload["sql_query_recreate_init"],
        )
        self.assertTrue(payload["sql_query_recreate_init"].endswith("/sql_query_recreate_init.sql"))

    def test_table_insert_path_remains_separate(self) -> None:
        payload = _build_default_yaml("SALES_MARGIN", "dm", "margin_report")

        self.assertEqual(payload["source_id"], 15)
        self.assertRegex(payload["start_date"], r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")
        self.assertTrue(payload["sql_query_recreate_init"].endswith("/sql_query_recreate_init.sql"))
        self.assertTrue(payload["sql_query_insert_init"].endswith("/sql_query_insert_init.sql"))

    def test_slashes_in_physical_table_name_do_not_create_nested_etl_directories(self) -> None:
        payload = _build_default_yaml("TRANSPORTATION", "ods", "/rusal/shipdata_ral")

        self.assertIn("/ods/rusalshipdata_ral/", payload["sql_query_recreate_init"])
        self.assertNotIn("/ods//rusal/shipdata_ral/", payload["sql_query_recreate_init"])
        self.assertEqual(
            yaml_repo_path("TRANSPORTATION", "ods", "/rusal/shipdata_ral"),
            "meta_info/database/greenplum/schema_name/tech_etl/etl_loads_entity/TRANSPORTATION/ods/rusalshipdata_ral/meta_data_file.yaml",
        )

    def test_slashes_in_physical_table_name_do_not_create_nested_dbt_directories(self) -> None:
        table_name = "/rusal/leport_ral"

        self.assertEqual(
            dbt_duplicates_path("ods", table_name),
            "dbt_greenplum_elt/models/dq/technical/dq_ods_s_rusalleport_ral_s_duplicates.sql",
        )
        self.assertEqual(
            dbt_nulls_path("ods", table_name),
            "dbt_greenplum_elt/models/dq/technical/dq_ods_s_rusalleport_ral_s_nulls.sql",
        )
        self.assertEqual(
            dbt_registry_path("ods", table_name),
            "dbt_greenplum_elt/models_metadata/ods/ods.rusalleport_ral.yml",
        )

    def test_next_table_id_respects_ids_reserved_in_current_review(self) -> None:
        with patch.object(entity_dev_meta, "_collect_used_table_ids", return_value={100, 101}):
            self.assertEqual(_next_table_id(Path("prod"), Path("dev")), 102)
            self.assertEqual(
                _next_table_id(Path("prod"), Path("dev"), reserved_table_ids={102, 103}),
                104,
            )

    def test_reserves_table_id_from_production_sequence(self) -> None:
        executed = []

        class FakeConnection:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def execute(self, statement, params):
                executed.append((str(statement), params))
                return SimpleNamespace(scalar=lambda: 5211)

        class FakeEngine:
            def begin(self):
                return FakeConnection()

        self.assertEqual(_reserve_next_table_id(FakeEngine()), 5211)
        self.assertIn("pg_get_serial_sequence", executed[0][0])
        self.assertEqual(executed[0][1]["table_ref"], "tech_etl.tables_meta")

    def test_generated_tables_receive_unique_ids_within_one_review(self) -> None:
        reserved_ids = set()
        with (
            TemporaryDirectory() as prod_dir,
            TemporaryDirectory() as dev_dir,
            patch.object(entity_dev_meta, "_lookup_entity_id", return_value=65),
            patch.object(entity_dev_meta, "_collect_used_table_ids", return_value={200}),
        ):
            first = _build_generated_yaml(
                engine=None,
                prod_root=Path(prod_dir),
                dev_root=Path(dev_dir),
                entity_name="ENTITY",
                schema_name="dm",
                table_name="first_table",
                reserved_table_ids=reserved_ids,
            )
            second = _build_generated_yaml(
                engine=None,
                prod_root=Path(prod_dir),
                dev_root=Path(dev_dir),
                entity_name="ENTITY",
                schema_name="dm",
                table_name="second_table",
                reserved_table_ids=reserved_ids,
            )

        self.assertEqual(first["table_id"], 201)
        self.assertEqual(second["table_id"], 202)
        self.assertEqual(reserved_ids, {201, 202})

    def test_view_uses_recreate_sql_for_dependencies_without_insert_checks(self) -> None:
        yaml_payload = {
            "table_name": "material_alumina_balance_unpivot",
            "table_schema": "dm_view",
            "entity_name": "SALES_MARGIN",
            "object_type": "VIEW",
            "table_load_mode": "TRUNCATE_INIT",
            "depends_on": {},
        }
        recreate_sql = """
        drop view if exists dm_view.material_alumina_balance_unpivot;
        create or replace view dm_view.material_alumina_balance_unpivot as
        select * from dm.material_alumina_balance;
        """
        with patch.object(entity_dev_meta.yaml, "safe_load", return_value=yaml_payload):
            result = validate_entity_dev_meta_bundle(
                base_dir=Path.cwd(), prod_root_value="missing-prod-root", dev_root_value="missing-dev-root",
                entity_name="SALES_MARGIN", schema_name="dm_view", table_name="material_alumina_balance_unpivot",
                key_attributes=[], source_object_key=None, yaml_content="placeholder", recreate_sql=recreate_sql,
                insert_sql="", truncate_sql="",
            )

        self.assertTrue(any("dm.material_alumina_balance" in error for error in result["errors"]))
        self.assertFalse(any("INSERT INTO" in error or "DROP TABLE/VIEW" in error for error in result["errors"]))

    def test_create_view_sets_insert_path_to_recreate_outside_dm_view(self) -> None:
        yaml_payload = {
            "table_name": "sales_summary",
            "table_schema": "dm",
            "table_id": 6587,
            "entity_name": "SALES_MARGIN",
            "object_type": "TABLE",
            "table_load_mode": "TRUNCATE_INIT",
            "depends_on": {},
        }
        recreate_sql = "create or replace view dm.sales_summary as select * from ods.sales;"
        with (
            patch.object(entity_dev_meta.yaml, "safe_load", return_value=yaml_payload),
            patch.object(entity_dev_meta, "_dump_yaml", side_effect=json.dumps),
        ):
            result = validate_entity_dev_meta_bundle(
                base_dir=Path.cwd(), prod_root_value="missing-prod-root", dev_root_value="missing-dev-root",
                entity_name="SALES_MARGIN", schema_name="dm", table_name="sales_summary",
                key_attributes=[], source_object_key=None, yaml_content="placeholder", recreate_sql=recreate_sql,
                insert_sql="", truncate_sql="", dev_database_url="",
            )

        normalized = json.loads(result["normalized"]["yaml_content"])
        self.assertEqual(normalized["object_type"], "VIEW")
        self.assertEqual(normalized["sql_query_insert_init"], normalized["sql_query_recreate_init"])

    def test_keeps_qualified_sources_when_schema_is_absent_from_local_catalog(self) -> None:
        sql = """
        create temp table pg_temp.payments as (
          with payment_clearing as (
            select * from dds.bank_statement_position_clearing_record
          )
          select *
          from ods.accounting_documents as ad
          join dds.payment_documents as pd on true
          join payment_clearing as cr on true
          join dds.bank_statement_documents as bsd on true
        );
        insert into dds.payment_request select * from dds.accounting_documents;
        """

        dependencies = _build_depends_on(
            sql,
            target_schema="dds",
            target_table="payment_request",
            known_schemas={"ods"},
        )

        self.assertEqual(
            dependencies,
            {
                "dds": [
                    "accounting_documents",
                    "bank_statement_documents",
                    "bank_statement_position_clearing_record",
                    "payment_documents",
                ],
                "ods": ["accounting_documents"],
            },
        )

    def test_reports_dependencies_missing_from_original_yaml(self) -> None:
        yaml_payload = {
            "table_name": "payment_request",
            "table_schema": "dds",
            "table_id": 6586,
            "entity_name": "BI_FI",
            "object_type": "TABLE",
            "table_load_mode": "TRUNCATE_INIT",
            "depends_on": {"ods": ["accounting_documents"]},
        }
        recreate_sql = """
        create table dds.payment_request (
          dttm_inserted timestamp,
          dttm_updated timestamp,
          deleted_flag bool
        )
        """
        insert_sql = """
        do $$ begin
          insert into dds.payment_request
          select * from ods.accounting_documents
          join dds.payment_documents on true;
        end; $$;
        """
        with patch.object(entity_dev_meta.yaml, "safe_load", return_value=yaml_payload):
            result = validate_entity_dev_meta_bundle(
                base_dir=Path.cwd(),
                prod_root_value="missing-prod-root",
                dev_root_value="missing-dev-root",
                entity_name="BI_FI",
                schema_name="dds",
                table_name="payment_request",
                key_attributes=[],
                source_object_key=None,
                yaml_content="placeholder",
                recreate_sql=recreate_sql,
                insert_sql=insert_sql,
                truncate_sql="truncate table dds.payment_request",
            )

        self.assertTrue(any("dds.payment_documents" in error for error in result["errors"]))


class MetaWorkspaceSqlSourceTests(unittest.TestCase):
    def test_prefers_sql_path_declared_in_branch_yaml(self) -> None:
        with TemporaryDirectory() as temp_dir:
            worktree_dir = Path(temp_dir)
            object_dir = worktree_dir / "etl_loads_entity" / "BI_FI" / "dds" / "payment_request"
            object_dir.mkdir(parents=True)
            (object_dir / "sql_query_insert_init.sql").write_text("select 'sibling'", encoding="utf-8")
            configured_path = "meta_info/custom/payment_request_insert.sql"
            configured_file = worktree_dir / configured_path
            configured_file.parent.mkdir(parents=True)
            configured_file.write_text("select 'yaml path'", encoding="utf-8")

            sql, source = _read_branch_gp_sql_from_yaml(
                worktree_dir=worktree_dir,
                object_dir=object_dir,
                yaml_payload={"sql_query_insert_init": configured_path},
                yaml_field="sql_query_insert_init",
                fallback_file_name="sql_query_insert_init.sql",
            )

        self.assertEqual(sql, "select 'yaml path'")
        self.assertEqual(source, configured_path)


if __name__ == "__main__":
    unittest.main()
