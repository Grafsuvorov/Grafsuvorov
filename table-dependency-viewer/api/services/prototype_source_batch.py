"""Validation and publication data for multiple independently generated STG tables."""
import re
from .stg_source_loader import _primary_key_expression, _fields, source_load_entity_names, canonical_source_load_sql


def source_load_items(value):
    if not value:
        return []
    return [dict(item) for item in value] if isinstance(value, list) else [dict(value)]


def payload_source_loads(payload):
    batch = getattr(payload, "source_loads", None) or []
    single = getattr(payload, "source_load", None)
    if batch and single:
        raise ValueError("Передайте source_loads или source_load, а не оба поля")
    values = batch or ([single] if single else [])
    result = [item.model_dump() if hasattr(item, "model_dump") else dict(item) for item in values]
    expected = getattr(payload, "expected_source_load_count", None)
    if expected is not None and expected != len(result):
        raise ValueError(f"Состав STG не совпадает: ожидалось {expected}, получено {len(result)}. Задача не создана; обновите API и повторите проверку состава.")
    return result


def source_keys(load):
    expression = _primary_key_expression(load.get("primary_key"))
    return re.findall(r'"([^"]+)"', expression)


def source_target_keys(load):
    return source_keys({"primary_key": load.get("target_unique_key") or load.get("primary_key")})


def validate_source_loads(loads, *, mode, review_items):
    occupied = {str(item.get("target_fqn") or "").lower() for item in review_items}
    seen = set()
    for load in loads:
        source_schema_spelling = str(load.get("target_schema") or "").strip().strip('"')
        schema = source_schema_spelling.lower()
        table = str(load.get("target_table") or "").strip().strip('"')
        target = f"{schema}.{table}"
        if schema not in {"stg", "dict_stg"} or not table:
            raise ValueError("Для STG укажите схему stg/dict_stg и имя таблицы")
        if load.get("mode", "khd") != mode:
            raise ValueError(f"STG {target} подготовлена в другом контуре. Повторите генерацию в {mode.upper()}")
        if target.lower() in occupied or target.lower() in seen:
            raise ValueError(f"STG {target} повторяется в наборе или уже присутствует в diff")
        seen.add(target.lower())
        if load.get("load_status", "ok") != "ok" or not str(load.get("recreate_sql") or "").strip():
            raise ValueError(f"STG {target}: сначала успешно выполните генерацию в DEV")
        canonical = canonical_source_load_sql(load["recreate_sql"], schema, table)
        if not canonical:
            raise ValueError(f"STG {target}: не найден вызов функции для этой таблицы; повторите генерацию")
        load["recreate_sql"] = canonical
        source_keys(load)
        source_target_keys(load)
        _fields(load.get("fields"))
        if not source_load_entity_names(load.get("entity_name")):
            raise ValueError(f"STG {target}: укажите сущность / расписание")
        if mode == "khd" and not str(load.get("yaml_content") or "").strip():
            raise ValueError(f"STG {target}: отсутствует YAML")
        load.update(target_schema=source_schema_spelling, target_table=table)


def source_dbt_items(loads):
    return [{"item_id": f"source:{load['target_schema']}.{load['target_table']}",
             "target_fqn": f"{load['target_schema']}.{load['target_table']}", "object_type": "TABLE",
             "key_attributes": source_target_keys(load), "scd_type": "scd1",
             "entity_name": load.get("entity_name", ""),
             "entity_names": source_load_entity_names(load.get("entity_name")),
             "review_mode": load.get("mode", "khd"),
             "source": {"source_type": "jdbc",
                        "source_server_alias": str((load.get("_source_server") or {}).get("source_server_alias") or (load.get("_source_server") or {}).get("server_name") or (load.get("_source_server") or {}).get("name") or ""),
                        "source_schema_name": load.get("source_schema", ""),
                        "source_table_name": load.get("source_table", ""),
                        "source_unique_key": source_keys(load),
                        "source_columns": [] if _fields(load.get("fields")) == "ALL" else _fields(load.get("fields")).split(","),
                        "source_filter": load.get("source_filter", "")},
             "source_load_sql": canonical_source_load_sql(load["recreate_sql"], load["target_schema"], load["target_table"])} for load in loads]
