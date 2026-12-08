from __future__ import annotations

import ast
import json
from pathlib import Path
from typing import Any
import sys
import types
import unittest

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

from api.services.prototype_review import _normalize_fqn


def _load_group_dependencies():
    source = Path("api/main.py").read_text(encoding="utf-8")
    module = ast.parse(source, filename="api/main.py")
    function_node = next(
        node for node in module.body
        if isinstance(node, ast.FunctionDef) and node.name == "_prototype_review_group_dependencies"
    )
    isolated_module = ast.Module(body=[function_node], type_ignores=[])
    namespace = {"_normalize_fqn": _normalize_fqn, "Any": Any}
    exec(compile(isolated_module, "api/main.py", "exec"), namespace)
    return namespace["_prototype_review_group_dependencies"]


class PrototypeReviewGroupDependenciesTests(unittest.TestCase):
    def test_preserves_quoted_schema_case_in_depends_on(self) -> None:
        group_dependencies = _load_group_dependencies()

        result = group_dependencies(["ZTSD.SourceTable", "ztsd.sourcetable"])

        self.assertEqual(result, {"ZTSD": ["SourceTable"]})

    def apply_dependencies(self, payload, dependencies):
        tree = ast.parse(Path('api/main.py').read_text())
        node = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                    and n.name == '_prototype_review_apply_yaml_dependencies')
        context = {'yaml': types.SimpleNamespace(safe_load=json.loads), '_dump_yaml': json.dumps,
                   '_prototype_review_group_dependencies': _load_group_dependencies()}
        exec(compile(ast.Module(body=[node], type_ignores=[]), 'api/main.py', 'exec'), context)
        return json.loads(context['_prototype_review_apply_yaml_dependencies'](json.dumps(payload), dependencies))

    def test_function_call_without_visible_sources_keeps_external_dependency(self):
        for schema in ('raw_ext', 'dict_raw_ext'):
            with self.subTest(schema=schema):
                payload = {'table_id': 123, 'depends_on': {schema: ['TR2_/RUSAL/HFM_CODE_READ']}}
                self.assertEqual(self.apply_dependencies(payload, []), payload)

    def test_preserves_external_edges_and_refreshes_ordinary_sql_sources(self):
        payload = {'depends_on': {'DICT_RAW_EXT': ['Target_READ'], 'ods': ['old_source']}}
        result = self.apply_dependencies(payload, ['dict_raw_ext.target_read', 'ods.New_Source'])
        self.assertEqual(result['depends_on'], {'DICT_RAW_EXT': ['Target_READ'], 'ods': ['New_Source']})

    def test_new_objects_only_receive_discovered_sources(self):
        self.assertEqual(self.apply_dependencies({'table_id': 1}, ['dds.Source'])['depends_on'],
                         {'dds': ['Source']})
        self.assertEqual(self.apply_dependencies({'depends_on': {'ods': ['old']}}, [])['depends_on'], {})


if __name__ == "__main__":
    unittest.main()
