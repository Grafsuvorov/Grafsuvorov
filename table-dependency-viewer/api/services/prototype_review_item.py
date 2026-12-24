"""Resolution of a single table in the prototype review workflow."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Optional

from .entity_dev_meta import _physical_table_name


@dataclass(frozen=True)
class PrototypeReviewItemDependencies:
    find_meta: Callable[[str], dict[str, Any] | None]
    find_meta_variants: Callable[[str], list[dict[str, Any]]]
    init_meta_bundle: Callable[..., dict[str, Any]]
    get_click_meta_index: Callable[[], dict[str, Any]]
    clean_table_name: Callable[[str], str | None]
    collect_target_sql: Callable[..., dict[str, Any]]
    validate_meta_bundle: Callable[..., dict[str, Any]]
    extract_dependencies: Callable[..., list[str]]
    apply_yaml_dependencies: Callable[[str, list[str]], str]
    impact_summary: Callable[[str], dict[str, Any]]
    query_table_checks: Callable[..., dict[str, Any]]
    existing_null_conditions: Callable[[str, str], list[str]]
    item_needs_attention: Callable[[dict[str, Any]], tuple[bool, list[str]]]
    engine: Any
    base_dir: Any
    entity_meta_dir: Any
    dev_entity_meta_dir: Any
    dev_database_url: str
    existing_duplicate_filter: Callable[[str, str], str] = lambda _schema, _table: ""


def _variant_owns_sql(variant: dict[str, Any]) -> bool:
    entity_name = str((variant or {}).get("entity_name") or "").strip().lower()
    if not entity_name:
        return False
    for field_name in ("sql_query_recreate_init", "sql_query_insert_init", "sql_query_truncate"):
        sql_path = str((variant or {}).get(field_name) or "").replace("\\", "/").lower()
        if f"/etl_loads_entity/{entity_name}/" in sql_path or f"/{entity_name}/" in sql_path:
            return True
    return False


def _order_meta_variants(meta_variants: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        meta_variants,
        key=lambda variant: (
            not _variant_owns_sql(variant),
            str((variant or {}).get("entity_name") or "").strip().lower(),
        ),
    )


def resolve_prototype_review_item(
    *,
    target_fqn: str,
    path_value: str = "",
    execution_row: Optional[dict[str, Any]] = None,
    known_schemas: Optional[set[str]] = None,
    file_item: Optional[dict[str, Any]] = None,
    related_files: Optional[list[dict[str, Any]]] = None,
    fallback_entity_name: str = "",
    key_attributes_override: Optional[list[str]] = None,
    object_type_hint: str = "",
    sql_variant_mode: str = "",
    reserved_table_ids: Optional[set[int]] = None,
    resolver: PrototypeReviewItemDependencies,
) -> dict[str, Any]:
    meta = resolver.find_meta(target_fqn)
    meta_variants = _order_meta_variants(resolver.find_meta_variants(target_fqn))
    if sql_variant_mode == "separate":
        requested_order = [n.strip().lower() for n in str(fallback_entity_name).split(",") if n.strip()]
        requested = set(requested_order)
        meta_variants = [m for m in meta_variants if str(m.get("entity_name") or "").lower() in requested]
        meta_variants.sort(key=lambda m: requested_order.index(str(m.get("entity_name") or "").lower()))
        meta = meta_variants[0] if meta_variants else None
    elif meta_variants:
        meta = {**(meta or {}), **meta_variants[0]}
    schema_name, table_name = target_fqn.split(".", 1)
    table_name = _physical_table_name(
        schema_name, table_name, yaml_table_name=(meta or {}).get("table_name"),
        sql_text="\n".join(str(file.get("sql") or "") for file in (related_files or [file_item or {}])),
    )
    physical_target_fqn = f"{schema_name}.{table_name}"
    detected_keys = list(key_attributes_override or []) or list((meta or {}).get("key_attributes") or [])
    entity_names = []
    entity_names_seen = set()
    for variant in meta_variants:
        value = str((variant or {}).get("entity_name") or "").strip()
        if not value:
            continue
        key = value.lower()
        if key in entity_names_seen:
            continue
        entity_names_seen.add(key)
        entity_names.append(value)
    entity_name = (
        str(fallback_entity_name or "").strip().upper()
        or (", ".join(entity_names) if entity_names else str((meta or {}).get("entity_name") or "").strip())
        or None
    )
    click_idx = resolver.get_click_meta_index()
    click_meta = (click_idx.get("meta") or {}).get((schema_name.lower(), table_name.lower())) or (click_idx.get("meta") or {}).get((schema_name.lower(), resolver.clean_table_name(table_name.lower())))
    clickhouse_keys = list(((click_meta or {}).get("order_by") or []))
    table_load_mode = str((meta or {}).get("table_load_mode") or "").strip()
    dependencies: list[str] = []
    impact = resolver.impact_summary(target_fqn)
    is_new = not meta
    item_object_type = (
        str(object_type_hint or "").strip().upper()
        or str((meta or {}).get("object_type") or "").strip().upper()
        or ("VIEW" if schema_name.lower().endswith("_view") else "TABLE")
    )
    if item_object_type != "TABLE":
        detected_keys = []
    checks = {"row_count": None, "duplicate_groups": None, "distributed_by": None}
    checks_error = None
    current_execution = execution_row or {"status": "skipped", "duration_sec": 0.0}
    if str(current_execution.get("status") or "") == "ok" and item_object_type in {"TABLE", "VIEW"}:
        try:
            checks = resolver.query_table_checks(
                dev_database_url=resolver.dev_database_url,
                target_fqn=physical_target_fqn,
                key_attributes=detected_keys if item_object_type == "TABLE" else [],
            )
        except Exception as exc:
            checks = {"row_count": None, "duplicate_groups": None, "distributed_by": None}
            checks_error = str(exc)
    item_warnings: list[str] = []
    null_conditions: list[str] = []
    duplicate_filter = ""
    if item_object_type == "TABLE":
        try:
            null_conditions = resolver.existing_null_conditions(schema_name, table_name)
        except Exception as exc:
            item_warnings.append(f"Не удалось загрузить существующие DQ nulls: {exc}")
        try:
            duplicate_filter = resolver.existing_duplicate_filter(schema_name, table_name)
        except Exception as exc:
            item_warnings.append(f"Не удалось загрузить существующий DQ filter: {exc}")
    if item_object_type == "TABLE" and not detected_keys:
        item_warnings.append("Ключевые поля не найдены автоматически")
    if current_execution.get("status") == "error":
        item_warnings.append(f"Ошибка в файле `{path_value}`: {current_execution.get('error_message') or 'SQL не выполнился'}")
    if checks.get("duplicate_groups") not in (None, 0):
        item_warnings.append(f"Обнаружены дубли по ключу: {checks.get('duplicate_groups')}")
    if checks_error:
        item_warnings.append(f"Не удалось посчитать строки/дубли в DEV: {checks_error}")
    requires_item_input, missing_fields = resolver.item_needs_attention({
        "is_new": is_new,
        "entity_name": entity_name,
        "key_attributes": detected_keys,
        "object_type": item_object_type,
    })
    return {
        "path": path_value,
        "target_fqn": physical_target_fqn,
        # The metadata catalogue is authoritative for an existing object.
        # Carry its identity through the browser form to issue creation.
        "table_id": (meta or {}).get("table_id"),
        "object_type": item_object_type,
        "entity_name": entity_name,
        "entity_names": entity_names,
        "load_mode": table_load_mode,
        "key_attributes": detected_keys,
        "auto_detected_key_attributes": detected_keys,
        "scd_type": "scd1",
        "version_key": [],
        "filter": duplicate_filter,
        "null_conditions": null_conditions,
        "clickhouse_keys": clickhouse_keys,
        "dependencies": dependencies,
        "execution": current_execution,
        "duration_sec": float(current_execution.get("duration_sec") or 0.0),
        "checks": checks,
        "impact": impact,
        "yaml_bundle": None,
        "is_new": is_new,
        "stand_dev": True,
        "stand_prod": True,
        "copy_to_clickhouse": bool(clickhouse_keys),
        "requires_user_input": requires_item_input,
        "missing_fields": missing_fields,
        "warnings": item_warnings,
    }
