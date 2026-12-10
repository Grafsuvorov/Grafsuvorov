"""Server-side entity migration flags and ETL placeholders for dbt objects."""
import re
from sqlalchemy import text


class DbtEntityLookup:
    def __init__(self, engine):
        self.engine = engine
        self.flags = None

    def __call__(self, entity_name):
        if self.flags is None:
            with self.engine.connect() as conn:
                rows = [dict(row) for row in conn.execute(text('SELECT * FROM tech_etl.dbt_entities_meta')).mappings().all()]
                by_id = {}
                if any(not row.get('entity_name') and row.get('entity_id') is not None for row in rows):
                    by_id = {str(row['entity_id']): row['entity_name'] for row in conn.execute(
                        text('SELECT entity_id, entity_name FROM tech_etl.entities_meta')).mappings().all()}
            flags = {}
            for row in rows:
                name = str(row.get('entity_name') or by_id.get(str(row.get('entity_id'))) or '').strip().casefold()
                if 'on_dbt' not in row:
                    raise ValueError('В tech_etl.dbt_entities_meta отсутствует on_dbt')
                enabled = str(row.get('on_dbt') or '').strip().casefold() in {'true', 't', '1', 'yes', 'on'}
                if enabled and not name:
                    raise ValueError('Не удалось определить сущность с on_dbt=true')
                if name:
                    if name in flags and flags[name] != enabled:
                        raise ValueError(f'Противоречивый on_dbt для сущности {name}')
                    flags[name] = enabled
            self.flags = flags
        return self.flags.get(str(entity_name or '').strip().casefold(), False)


def entity_yaml(content, entity, schema, table, directory):
    """Point each entity to its own scripts, retaining other YAML fields/IDs."""
    values = {'entity_name': entity, 'table_schema': schema, 'table_name': table,
              'sql_query_recreate_init': directory + '/sql_query_recreate_init.sql',
              'sql_query_insert_init': directory + '/sql_query_insert_init.sql',
              'sql_query_truncate': directory + '/sql_query_truncate.sql'}
    import json
    for key, value in values.items():
        # JSON strings are valid YAML scalars and keep SAP names/case intact.
        scalar = json.dumps(str(value), ensure_ascii=False)
        pattern = re.compile(rf'(?m)^{key}:[^\r\n]*(?:\r?\n[ \t]+[^\r\n]*)*')
        line = f'{key}: {scalar}'
        content = pattern.sub(lambda _: line, content, count=1) if pattern.search(content) else content.rstrip() + '\n' + line + '\n'
    return content


def get_model_name(schema_name: str, table_name: str) -> str:
    table_name = table_name.replace('\\', '').replace('/', '').lower()
    return f"{schema_name}_s_{table_name}"


def placeholder_scripts(schema, table):
    model = get_model_name(schema, table)
    sql = f"SELECT 'dbt' AS dbt; --см. dbt-модель {model}\n"
    return {key: sql for key in ('recreate_sql', 'insert_sql', 'truncate_sql')}


def source_delivery_groups(load, yamls, path_for, on_dbt):
    """Split mixed schedules so real SQL and dbt stubs never share files."""
    names = list(yamls)
    flags = {name: bool(on_dbt(name)) if callable(on_dbt) else False for name in names}
    original = {key: str(load.get(key) or '') for key in ('recreate_sql', 'insert_sql', 'truncate_sql')}
    if not any(flags.values()):
        return [(names[0], yamls[names[0]], original, {name: yamls[name] for name in names[1:]})]
    result = []
    for name in names:
        directory = path_for(name, load['target_schema'].lower(), load['target_table']).rsplit('/', 1)[0]
        content = entity_yaml(yamls[name], name, load['target_schema'], load['target_table'], directory)
        scripts = placeholder_scripts(load['target_schema'], load['target_table']) if flags[name] else original
        result.append((name, content, scripts, {}))
    return result
