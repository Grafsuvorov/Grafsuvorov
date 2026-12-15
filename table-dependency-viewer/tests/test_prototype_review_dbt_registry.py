from __future__ import annotations

import ast
import unittest
from pathlib import Path
from typing import Any

from api.services import prototype_review_dbt


def _load_functions():
    source = Path("api/main.py").read_text(encoding="utf-8")
    module = ast.parse(source, filename="api/main.py")
    names = {"_prototype_item_needs_attention"}
    nodes = [
        node for node in module.body
        if isinstance(node, ast.FunctionDef) and node.name in names
    ]
    isolated_module = ast.Module(body=nodes, type_ignores=[])
    namespace = {"Any": Any}
    exec(compile(isolated_module, "api/main.py", "exec"), namespace)
    namespace.update({
        name: getattr(prototype_review_dbt, name)
        for name in (
            "_prototype_review_dbt_registry_path",
            "_prototype_review_dbt_dq_path",
            "_prototype_review_parse_null_conditions",
            "_prototype_review_dbt_key_list",
            "_prototype_review_build_dbt_dq_model",
            "_prototype_review_update_dbt_dq_model",
            "_prototype_review_build_dbt_registry_yaml",
        )
    })
    return namespace


class PrototypeReviewDbtRegistryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.functions = _load_functions()

    def test_scd1_omits_version_key_distribution_and_empty_filter(self) -> None:
        build = self.functions["_prototype_review_build_dbt_registry_yaml"]

        content = build({
            "target_fqn": "dict_dds.address",
            "key_attributes": ["address_code", "international_display_format_code"],
            "scd_type": "scd1",
            "version_key": ["valid_from", "valid_to"],
            "filter": "",
        })

        self.assertNotIn("version_key:", content)
        self.assertNotIn("distributed_by:", content)
        self.assertNotIn("    filter:", content)
        self.assertNotIn("error_code:", content)
        self.assertIn("    - address_code\n    - international_display_format_code", content)
        self.assertIn("# наименование схемы", content)
        self.assertIn('check_type: "duplicates"', content)
        self.assertIn("detail_store_limit: null", content)

    def test_scd2_includes_version_key_and_filter(self) -> None:
        build = self.functions["_prototype_review_build_dbt_registry_yaml"]

        content = build({
            "target_fqn": "dds.accounting_documents",
            "key_attributes": ["unit_balance_code", "fiscal_year"],
            "scd_type": "scd2",
            "version_key": ["dttm_from", "dttm_to"],
            "filter": "is_active is true",
        })

        self.assertIn("    - dttm_from\n    - dttm_to", content)
        self.assertIn('filter: "is_active is true"', content)
        self.assertIn("#Актуально только для scd_type: scd2", content)

    def test_registry_includes_all_entities(self) -> None:
        build = self.functions["_prototype_review_build_dbt_registry_yaml"]

        content = build({
            "target_fqn": "dds.account_debt_1c",
            "key_attributes": ["dt_report", "unit_balance_code"],
            "entity_name": "BI_FI\nMANAGEMENT_REPORTING_1, BI_FI",
        })

        self.assertIn(
            "  entity:\n    - BI_FI\n    - MANAGEMENT_REPORTING_1\n",
            content,
        )

    def test_registry_preserves_source_table_name_case(self) -> None:
        build = self.functions["_prototype_review_build_dbt_registry_yaml"]

        content = build({
            "target_fqn": "DDS.Accounting_Documents",
            "key_attributes": ["document_id"],
        })

        self.assertIn("schema_name: DDS", content)
        self.assertIn("table_name: Accounting_Documents", content)

    def test_scd2_requires_only_version_key_besides_unique_key(self) -> None:
        needs_attention = self.functions["_prototype_item_needs_attention"]

        required, missing = needs_attention({
            "object_type": "TABLE",
            "entity_name": "ACCOUNTING",
            "key_attributes": ["id"],
            "scd_type": "scd2",
            "version_key": [],
        })

        self.assertTrue(required)
        self.assertNotIn("дистрибуция", missing)
        self.assertIn("version key для SCD2", missing)

    def test_ohd_requires_entity_keys_and_version_like_khd(self) -> None:
        check = self.functions["_prototype_item_needs_attention"]
        item = {"is_new": True, "review_mode": "ohd", "entity_name": "", "key_attributes": ["id"]}
        self.assertIn("сущность", check(item)[1])
        self.assertIn("сущность", check({**item, "review_mode": "khd"})[1])
        self.assertIn("ключевые поля", check({**item, "key_attributes": []})[1])
        self.assertIn("version key для SCD2", check({**item, "scd_type": "scd2"})[1])
        registry = prototype_review_dbt.build_registry_yaml({**item, "entity_name": "DAILY", "target_fqn": "ods.example"})
        self.assertIn("  entity:\n    - DAILY", registry)

    def test_registry_path_is_scoped_by_schema(self) -> None:
        build_path = self.functions["_prototype_review_dbt_registry_path"]

        self.assertEqual(
            build_path("DDS", "Accounting_Documents"),
            "dbt_greenplum_elt/models_metadata/dds/dds.accounting_documents.yml",
        )

    def test_model_sql_path_is_scoped_by_schema(self) -> None:
        self.assertEqual(
            prototype_review_dbt.dbt_model_sql_path("DDS", "Toro_Order_Operations"),
            "dbt_greenplum_elt/models_metadata/dds/dds.toro_order_operations.sql",
        )

    def test_dq_path_uses_schema_table_mask(self) -> None:
        build_path = self.functions["_prototype_review_dbt_dq_path"]

        self.assertEqual(
            build_path("DDS", "Account_Debt_1C"),
            "dbt_greenplum_elt/models/dq/technical/dq_dds_s_account_debt_1c_s_duplicates.sql",
        )

    def test_reads_existing_null_conditions_for_editing(self) -> None:
        parse = self.functions["_prototype_review_parse_null_conditions"]
        content = '''{{- config(
    check_conditions = [
        "supplier_code is not null and supplier_name is null",
        'delivery_date is null'
    ],
    tags = ['dq', 'technical', 'nulls']
) -}}'''

        self.assertEqual(parse(content), [
            "supplier_code is not null and supplier_name is null",
            "delivery_date is null",
        ])

    def test_missing_null_conditions_returns_empty_list(self) -> None:
        parse = self.functions["_prototype_review_parse_null_conditions"]
        self.assertEqual(parse("{{ config(tags=['dq']) }}"), [])

    def test_new_dq_model_contains_review_keys(self) -> None:
        build = self.functions["_prototype_review_build_dbt_dq_model"]

        content = build({"key_attributes": ["dt_report", "unit_balance_code", "posting_uid_code_1c"]})

        self.assertIn(
            "check_columns      = ['dt_report', 'unit_balance_code', 'posting_uid_code_1c']",
            content,
        )
        self.assertIn("error_code         = 'dq_all0001'", content)
        self.assertIn("detail_store_limit = none", content)
        self.assertIn("tags               = ['dq', 'technical', 'duplicates']", content)

    def test_existing_dq_model_changes_only_check_columns(self) -> None:
        update = self.functions["_prototype_review_update_dbt_dq_model"]
        original = """{{- config(
    error_code         = 'custom_code',
    detail_store_limit = 30,
    check_columns      = ['old_key'],
    tags               = ['dq', 'technical', 'duplicates']
    ) -}}

-- custom model comment
select 1
"""

        updated = update(original, ["new_key", "second_key"])

        self.assertIn("check_columns      = ['new_key', 'second_key']", updated)
        self.assertIn("detail_store_limit = none", updated)
        self.assertNotIn("detail_store_limit = 30", updated)
        self.assertIn("error_code         = 'custom_code'", updated)
        self.assertIn("-- custom model comment\nselect 1", updated)
        self.assertNotIn("old_key", updated)


if __name__ == "__main__":
    unittest.main()
