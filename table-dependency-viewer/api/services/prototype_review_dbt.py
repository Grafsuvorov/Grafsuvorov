"""Pure path, parsing and rendering helpers for Prototype Review dbt files."""

import ast
import json
import io
import tokenize
import os
import re
from pathlib import Path
from posixpath import join as posix_join
from typing import Any, Optional

DBT_DQ_TECHNICAL_ROOT = os.getenv("DBT_DQ_TECHNICAL_ROOT", "dbt_greenplum_elt/models/dq/technical")
DBT_REGISTRY_ROOT = os.getenv("DBT_REGISTRY_ROOT", "dbt_greenplum_elt/models_metadata")
ENTITY_META_GIT_META_ROOT = os.getenv(
    "ENTITY_META_GIT_META_ROOT",
    "meta_info/database/greenplum/schema_name/tech_etl/etl_loads_entity",
)


def _object_directory_name(table_name: str) -> str:
    return re.sub(r"[^a-z0-9_]+", "", str(table_name or "").strip().strip('"').lower())


def yaml_repo_path(entity_name: str, schema_name: str, table_name: str) -> str:
    table_directory = _object_directory_name(table_name) or str(table_name or "").strip()
    return posix_join(Path(ENTITY_META_GIT_META_ROOT).as_posix().strip("/"), str(entity_name or "").strip(), str(schema_name or "").strip(), table_directory, "meta_data_file.yaml")


def sorted_entity_names(values) -> list[str]:
    candidates = re.split(r'[,;\n]+', values) if isinstance(values, str) else values or []
    unique = {}
    for candidate in candidates:
        name = str(candidate).strip().upper()
        if not name:
            continue
        if not re.fullmatch(r'\w[\w .-]*', name):
            raise ValueError('Некорректное имя сущности для каталога dbt: ' + name)
        unique.setdefault(name.casefold(), name)
    return sorted(unique.values(), key=lambda name: (name.casefold(), name))


def dbt_registry_path(schema_name: str, table_name: str, entity_name: str | None = None) -> str:
    schema_name_norm = str(schema_name or "").strip().strip('"').lower()
    if not re.fullmatch(r'[a-z_][a-z0-9_]*', schema_name_norm):
        raise ValueError('Некорректная схема каталога dbt')
    # A quoted Greenplum relation may contain `/`.  It remains unchanged in
    # the registry content and dbt alias, but must never create subfolders in
    # a Git file path.
    table_name_norm = _object_directory_name(table_name)
    if not table_name_norm:
        raise ValueError('Невозможно сформировать безопасное имя файла dbt для таблицы')
    parts = [str(DBT_REGISTRY_ROOT or "dbt_greenplum_elt/models_metadata").strip("/"), schema_name_norm]
    if entity_name is not None:
        names = sorted_entity_names([entity_name])
        if not names:
            raise ValueError('Укажите сущность для каталога dbt')
        parts.append(names[0])
    return posix_join(*parts, f"{schema_name_norm}.{table_name_norm}.yml")


def dbt_model_sql_path(schema_name: str, table_name: str, entity_name: str | None = None) -> str:
    """Path of the SQL model stored alongside the dbt metadata registry."""
    return dbt_registry_path(schema_name, table_name, entity_name).rsplit('.', 1)[0] + '.sql'


def dbt_variant_sql_path(schema_name: str, table_name: str, entity_name: str) -> str:
    entity = str(entity_name or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", entity):
        raise ValueError("Некорректная сущность SQL-варианта dbt")
    base = dbt_model_sql_path(schema_name, table_name)
    directory, filename = base.rsplit("/", 1)
    return posix_join(directory, "_variants", entity, filename)


def dbt_duplicates_path(schema_name: str, table_name: str) -> str:
    schema_name_norm = str(schema_name or "").strip().lower()
    table_name_norm = _object_directory_name(table_name) or str(table_name or "").strip().lower()
    return posix_join(str(DBT_DQ_TECHNICAL_ROOT or "dbt_greenplum_elt/models/dq/technical").strip("/"), f"dq_{schema_name_norm}_s_{table_name_norm}_s_duplicates.sql")


def dbt_nulls_path(schema_name: str, table_name: str) -> str:
    schema_name_norm = str(schema_name or "").strip().lower()
    table_name_norm = _object_directory_name(table_name) or str(table_name or "").strip().lower()
    return posix_join(str(DBT_DQ_TECHNICAL_ROOT or "dbt_greenplum_elt/models/dq/technical").strip("/"), f"dq_{schema_name_norm}_s_{table_name_norm}_s_nulls.sql")


def parse_null_conditions(content: Optional[str]) -> list[str]:
    source = str(content or "")
    match = re.search(r"\bcheck_conditions\s*=\s*\[", source)
    if not match:
        return []
    start, depth, quote, escaped, end = match.end() - 1, 0, "", False, None
    for index in range(start, len(source)):
        char = source[index]
        if quote:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = ""
            continue
        if char in {"'", '"'}:
            quote = char
        elif char == "[":
            depth += 1
        elif char == "]":
            depth -= 1
            if depth == 0:
                end = index + 1
                break
    if end is None:
        raise ValueError("В существующей DQ nulls-модели не закрыт список check_conditions")
    try:
        values = ast.literal_eval(source[start:end])
    except (SyntaxError, ValueError) as exc:
        raise ValueError("Не удалось разобрать check_conditions существующей DQ nulls-модели") from exc
    if not isinstance(values, (list, tuple)):
        raise ValueError("check_conditions существующей DQ nulls-модели должен быть списком")
    return [str(value).strip() for value in values if str(value).strip()]


def parse_duplicates_filter(content: Optional[str]) -> str:
    """Extract the optional filter from the ``duplicates`` DQ registry entry."""
    in_duplicates = False
    for line in str(content or "").splitlines():
        check_match = re.match(r'^\s*-\s*check_type\s*:\s*["\']?([^"\'#\s]+)', line)
        if check_match:
            in_duplicates = check_match.group(1).strip().lower() == "duplicates"
            continue
        if not in_duplicates:
            continue
        filter_match = re.match(r"^\s*filter\s*:\s*(.*?)\s*$", line)
        if not filter_match:
            continue
        value = filter_match.group(1).strip()
        if not value or value.lower() in {"null", "none", "~"}:
            return ""
        if value.startswith('"'):
            try:
                decoded = json.loads(value)
                return str(decoded).strip() if decoded is not None else ""
            except (TypeError, ValueError, json.JSONDecodeError):
                pass
        return value.strip("'").strip()
    return ""


def dbt_key_list(key_attributes: list[Any]) -> str:
    values = [str(value).strip() for value in key_attributes if str(value).strip()]
    if not values:
        raise ValueError("Не заполнены ключевые поля для DQ duplicates")
    return "[" + ", ".join("'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'" for value in values) + "]"


def _dq_table_alias(content: str, table_name: str | None) -> str:
    """Set a real config keyword, leaving other settings and SQL untouched."""
    if table_name is None:
        return content
    table_name = str(table_name)
    if table_name.startswith('"') and table_name.endswith('"'):
        table_name = table_name[1:-1].replace('""', '"')
    if not table_name:
        raise ValueError('Не определено физическое имя таблицы для DQ alias')
    match = re.search(r'\{\{-?\s*(config\s*\()', content)
    if not match:
        raise ValueError('В DQ-модели не найден config для добавления alias')
    start = match.start(1)
    source = content[start:]
    lines = source.splitlines(keepends=True)
    depth = 0
    end = None
    try:
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            if token.type == tokenize.OP and token.string == '(':
                depth += 1
            elif token.type == tokenize.OP and token.string == ')':
                depth -= 1
                if depth == 0:
                    end = sum(map(len, lines[:token.end[0]-1])) + token.end[1]
                    break
        call = ast.parse(source[:end], mode='eval').body if end is not None else None
    except (SyntaxError, tokenize.TokenError, IndentationError) as exc:
        raise ValueError('Не удалось разобрать config DQ-модели для alias') from exc
    if not isinstance(call, ast.Call):
        raise ValueError('Не удалось разобрать config DQ-модели для alias')
    def offset(line, column):
        # AST columns are UTF-8 byte offsets; token positions use characters.
        return start + sum(map(len, lines[:line-1])) + len(lines[line-1].encode('utf-8')[:column].decode('utf-8'))
    aliases = [keyword for keyword in call.keywords if keyword.arg == 'alias']
    if len(aliases) > 1:
        raise ValueError('В DQ-модели найдено несколько параметров alias')
    value = json.dumps(table_name, ensure_ascii=False)
    if aliases:
        node = aliases[0].value
        begin, finish = offset(node.lineno, node.col_offset), offset(node.end_lineno, node.end_col_offset)
        return content[:begin] + value + content[finish:]
    arguments = [*call.args, *[keyword.value for keyword in call.keywords]]
    if arguments:
        last = max(arguments, key=lambda node: (node.end_lineno, node.end_col_offset))
        position = offset(last.end_lineno, last.end_col_offset)
        return content[:position] + ',\n    alias              = ' + value + content[position:]
    position = start + end - 1
    return content[:position] + '\n    alias              = ' + value + '\n' + content[position:]


def build_duplicates_model(item: dict[str, Any]) -> str:
    check_columns = dbt_key_list(item.get("key_attributes") or [])
    content = "\n".join(["{{- config(", "    error_code         = 'dq_all0001',", "    detail_store_flag  = true,", "    detail_store_limit = none,", "    check_type         = 'duplicates',", f"    check_columns      = {check_columns},", "    tags               = ['dq', 'technical', 'duplicates']", "    ) -}}", ""])

    table_name = item.get('table_name')
    if table_name is None and '.' in str(item.get('target_fqn') or ''):
        table_name = item['target_fqn'].split('.', 1)[1]
    return _dq_table_alias(content, table_name)


def build_nulls_model(item: dict[str, Any]) -> str:
    conditions = [str(value).strip() for value in (item.get("null_conditions") or []) if str(value).strip()]
    if not conditions:
        raise ValueError("Не заполнены условия для DQ nulls")
    rendered = ",\n".join(f"        {json.dumps(value, ensure_ascii=False)}" for value in conditions)
    return "\n".join(["{{- config(", "    error_code         = 'dq_all0003',", "    detail_store_flag  = true,", "    detail_store_limit = none,", "    check_type         = 'nulls',", "    check_conditions   = [", rendered, "    ],", "    check_filter       = none,", "    tags               = ['dq', 'technical', 'nulls']", "    ) -}}", ""])


def update_duplicates_model(content: str, key_attributes: list[Any], table_name: str | None = None) -> str:
    check_columns = dbt_key_list(key_attributes)
    pattern = re.compile(r"(?P<prefix>\bcheck_columns\s*=\s*)\[(?P<body>.*?)\]", re.DOTALL)
    source = _dq_table_alias(str(content or ""), table_name)
    if len(list(pattern.finditer(source))) != 1:
        raise ValueError("В DQ-модели не найден единственный параметр check_columns")
    updated = pattern.sub(lambda match: f"{match.group('prefix')}{check_columns}", source, count=1)
    limit_pattern = re.compile(r"(?P<prefix>\bdetail_store_limit\s*=\s*)[^,\r\n]+(?P<suffix>,?)")
    limit_matches = list(limit_pattern.finditer(updated))
    if len(limit_matches) > 1:
        raise ValueError("В DQ-модели найдено несколько параметров detail_store_limit")
    if limit_matches:
        return limit_pattern.sub(lambda match: f"{match.group('prefix')}none{match.group('suffix')}", updated, count=1)

    flag_pattern = re.compile(r"(?m)^(?P<indent>\s*)detail_store_flag\s*=\s*[^\r\n]+\r?$")
    if not flag_pattern.search(updated):
        raise ValueError("В DQ-модели не найден параметр detail_store_flag для добавления detail_store_limit")
    return flag_pattern.sub(
        lambda match: f"{match.group(0)}\n{match.group('indent')}detail_store_limit = none,",
        updated,
        count=1,
    )


def _source_yaml_identifier(value: Any) -> str:
    value = str(value)
    # Keep ordinary source identifiers readable, without changing YAML types
    # or letting punctuation/newlines introduce extra YAML fields.
    if re.fullmatch(r"[A-Za-z_/$][A-Za-z0-9_/$.-]*", value) and value.lower() not in {
        "null", "true", "false", "yes", "no", "on", "off", "y", "n",
    }:
        return value
    return json.dumps(value, ensure_ascii=False)


def build_registry_yaml(item: dict[str, Any], *, source_target_fqn: str = "") -> str:
    target_fqn = str(item.get("target_fqn") or "").strip()
    if "." not in target_fqn:
        raise ValueError(f"Не удалось определить schema/table для dbt registry: {target_fqn or '—'}")
    schema_name, table_name = (source_target_fqn or target_fqn).split(".", 1)
    unique_key = [str(value).strip() for value in (item.get("key_attributes") or []) if str(value).strip()]
    if not unique_key:
        raise ValueError(f"Для {target_fqn} не заполнен unique_key")
    scd_type = str(item.get("scd_type") or "scd1").strip().lower()
    if scd_type not in {"scd1", "scd2"}:
        raise ValueError(f"Для {target_fqn} указан неподдерживаемый scd_type: {scd_type}")
    version_key = [str(value).strip() for value in (item.get("version_key") or []) if str(value).strip()]
    if scd_type == "scd2" and not version_key:
        raise ValueError(f"Для SCD2-объекта {target_fqn} не заполнен version_key")
    raw_entities = item.get("entity_names") or item.get("entity_name") or []
    if isinstance(raw_entities, str):
        entity_candidates = re.split(r"[,;\n]+", raw_entities)
    else:
        entity_candidates = [
            part
            for value in raw_entities
            for part in re.split(r"[,;\n]+", str(value or ""))
        ]
    entities = list(dict.fromkeys(
        str(value).strip() for value in entity_candidates if str(value).strip()
    ))
    ohd = item.get("review_mode") == "ohd"
    dq_filter = str(item.get("filter") or "").strip()
    if not dq_filter:
        legacy_filters = [str(value).strip() for value in (item.get("filters") or []) if str(value).strip()]
        dq_filter = legacy_filters[0] if legacy_filters else ""
    lines = ["relation:", "  # наименование схемы", f"  schema_name: {schema_name}", "  # наименование таблицы", f"  table_name: {table_name}", "  # тип scd (scd1, scd2)", f"  scd_type: {scd_type}", "  unique_key: # список полей уникального ключа", *[f"    - {value}" for value in unique_key]]
    source = item.get("source") if schema_name.lower() in {"stg", "dict_stg"} else None
    if source:
        tags = list(dict.fromkeys([schema_name, *entities, source["source_server_alias"]]))
        tag_list = "[" + ", ".join("'" + str(tag).replace("'", "''") + "'" for tag in tags) + "]" if ohd else json.dumps(tags, ensure_ascii=False)
        lines.insert(5, f"  tags: {tag_list}")
        # JDBC STG registries always use SCD1 and the technical RN column.
        lines = ["  scd_type: scd1" if line.startswith("  scd_type:") else line for line in lines]
        key_start = lines.index("  unique_key: # список полей уникального ключа")
        lines[key_start + 1:key_start + 1 + len(unique_key)] = [f"    - {json.dumps(value, ensure_ascii=False)}" for value in unique_key]
    if entities:
        lines.extend(["  entity:", *[f"    - {value}" for value in entities]])
    if scd_type == "scd2":
        lines.extend(["  version_key: #Актуально только для scd_type: scd2, в остальных случаях блок не создавать", *[f"    - {value}" for value in version_key]])
    if source:
        if not source.get("source_server_alias") or not source.get("source_schema_name") or not source.get("source_table_name"):
            raise ValueError(f"Для JDBC-источника {target_fqn} не определены сервер, схема или таблица")
        lines.extend(["  distributed_by: '\"RN\"'", "  source:", "    source_type: jdbc",
                      f"    source_server_alias: {_source_yaml_identifier(source['source_server_alias'])}"])
        source_filter = str(source.get("source_filter") or "").strip()
        lines.extend(["    source_filter: |-", *[f"      {line}" for line in source_filter.splitlines()]] if source_filter else ['    source_filter: ""'])
        lines.extend([f"    source_schema_name: {_source_yaml_identifier(source['source_schema_name'])}",
                      f"    source_table_name: {_source_yaml_identifier(source['source_table_name'])}"])
        source_keys = source.get("source_unique_key") or unique_key
        lines.extend(["    source_unique_key: # ключ источника для распределения загрузки (v_pk)",
                      *[f"      - {json.dumps(value, ensure_ascii=False)}" for value in source_keys]])
        source_columns = source.get("source_columns") or []
        lines.extend(["    source_columns: # поля источника для загрузки (fields_list)",
                      *[f"      - {json.dumps(value, ensure_ascii=False)}" for value in source_columns]]
                     if source_columns else ["    source_columns: [] # все поля источника (ALL)"])
    lines.extend(["dq:", '  - check_type: "duplicates"', "    detail_store_flag: true", "    detail_store_limit: null"])
    if dq_filter:
        lines.append(f"    filter: {json.dumps(dq_filter, ensure_ascii=False)}")
    null_conditions = [str(value).strip() for value in (item.get("null_conditions") or []) if str(value).strip()]
    if null_conditions:
        lines.extend(['  - check_type: "nulls"', "    detail_store_flag: true", "    detail_store_limit: null", "    conditions:", *[f"      - {json.dumps(value, ensure_ascii=False)}" for value in null_conditions]])
    return "\n".join(lines) + "\n"


# Compatibility aliases while callers are migrated away from main.py names.
_prototype_review_yaml_repo_path = yaml_repo_path
_prototype_review_dbt_registry_path = dbt_registry_path
_prototype_review_dbt_model_sql_path = dbt_model_sql_path
_prototype_review_dbt_dq_path = dbt_duplicates_path
_prototype_review_dbt_nulls_path = dbt_nulls_path
_prototype_review_parse_null_conditions = parse_null_conditions
_prototype_review_parse_duplicates_filter = parse_duplicates_filter
_prototype_review_dbt_key_list = dbt_key_list
_prototype_review_build_dbt_dq_model = build_duplicates_model
_prototype_review_build_dbt_nulls_model = build_nulls_model
_prototype_review_update_dbt_dq_model = update_duplicates_model
_prototype_review_build_dbt_registry_yaml = build_registry_yaml
