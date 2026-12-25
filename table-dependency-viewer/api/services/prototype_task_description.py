"""Presentation order and release instructions for source-generated STG objects."""
import re

LAYERS = ('stg', 'dict_stg', 'ods', 'dict_ods', 'dds', 'dict_dds', 'dm_calc', 'dm', 'dm_view')
TECHNICAL_FIELDS = {'rn', 'dttm_inserted', 'dttm_updated', 'job_name', 'deleted_flag', 'is_actual'}


def pipeline_key(item):
    target = str(item.get('target_fqn') or '')
    schema = target.split('.', 1)[0].strip('"').lower()
    return (LAYERS.index(schema) if schema in LAYERS else len(LAYERS), target.casefold())


def task_objects(review_items, source_loads):
    sources = [{'_source_load': load, 'target_fqn': f"{load['target_schema']}.{load['target_table']}"} for load in source_loads]
    return sorted([*review_items, *sources], key=pipeline_key)


def source_fields(value):
    if isinstance(value, str):
        if value.strip().upper() == 'ALL':
            return None
        value = re.split(r'[,\n]+', value)
    return list(dict.fromkeys(str(field).strip().strip('"') for field in (value or [])
        if str(field).strip() and str(field).strip().strip('"').lower() not in TECHNICAL_FIELDS))


def source_load_description(load, index):
    snapshot = load.get('change_snapshot')
    if hasattr(snapshot, 'model_dump'):
        snapshot = snapshot.model_dump()
    after = source_fields(load.get('resolved_fields') or load.get('fields', 'ALL'))
    before = source_fields((snapshot or {}).get('fields'))
    added = [field for field in after if field not in before] if after is not None and snapshot else []
    removed = [field for field in before if field not in after] if after is not None and snapshot else []
    new = snapshot is not None and not snapshot.get('existed')
    status = 'новая таблица' if new else 'изменение существующей таблицы' if snapshot else 'изменение таблицы — исходный состав не зафиксирован'
    server = load.get('_source_server') or {}
    server_name = server.get('source_server_alias') or server.get('server_name') or server.get('name') or load.get('server_id') or '—'
    lines = [f'## STG {index}', '', f'**Таблица target:** {load["target_schema"]}."{load["target_table"]}";',
        f'**Тип изменения:** {status}.',
        '**Основание сравнения:** состояние таблицы в DEV перед первой генерацией.' if snapshot else '**Основание сравнения:** данных до генерации нет; для сравнения выполните генерацию новым интерфейсом.',
        f'**Источник:** {load.get("source_schema")}.{load.get("source_table")};',
        f'**Сервер источника:** {server_name};', f'**Расписание:** {load.get("entity_name")};',
        f'**Ключ загрузки:** {load.get("primary_key") or "—"}',
        f'**Уникальный ключ для DQ:** {load.get("target_unique_key") or load.get("primary_key") or "—"}',
        f'**Распределение:** {load.get("distribution_field") or "RN"}',
        f'**Фильтр источника:** {load.get("source_filter") or "без фильтра"}',
        f'**Поля источника:** {", ".join(after) if after is not None else "ALL — полный список не получен"}']
    if added:
        lines.append(f'**{"Поля новой таблицы" if new else "Добавленные поля"}:** {", ".join(added)}')
    if removed:
        lines.append(f'**Исключённые поля:** {", ".join(removed)}')
    lines.extend(['', '**Что сделать при релизе:**'])
    if new:
        lines.append('- Создать таблицу target и настроить её загрузку из указанного источника.')
    else:
        lines.append('- Обновить таблицу target и настройки загрузки по подготовленному MR.')
        if added:
            lines.append('- Добавить перечисленные новые поля в target и состав загружаемых данных.')
        if removed:
            lines.append('- Удаление перечисленных полей согласовать с владельцами зависимых объектов перед релизом.')
        if snapshot and after is not None and not added and not removed:
            lines.append('- Состав полей не изменился; проверить настройки источника, сущности, ключа и фильтра по diff YAML.')
    lines.append('- ' + ('Обновить dbt registry YAML и DQ-модель.' if load.get('mode') == 'ohd' else
                          'Обновить ETL/dbt-файлы выбранных сущностей согласно MR и признаку on_dbt.'))
    lines.append('- После загрузки проверить наличие полей, количество строк и дубли по указанному ключу.')
    if str(load.get('change_comment') or '').strip():
        lines.extend(['', '**Комментарий аналитика:**', str(load['change_comment']).strip()])
    return '\n'.join(lines)
