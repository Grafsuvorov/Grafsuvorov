"""Explicit movement of one object's entity membership, never an entire entity."""
from .prototype_review_dbt import sorted_entity_names


def prepare_entity_move(item, *, mode, existing_entities, source_bundle=None, target_entity_id=None, on_dbt=None):
    source=sorted_entity_names(item.get('move_from_entity'))
    target=sorted_entity_names(item.get('move_to_entity'))
    if len(source)!=1 or len(target)!=1:raise ValueError('Для переноса выберите одну исходную и одну новую сущность')
    source,target=source[0],target[0]
    if source==target:raise ValueError('Исходная и новая сущности совпадают')
    existing=sorted_entity_names(existing_entities)
    if source not in existing:raise ValueError('Объект не найден в исходной сущности '+source)
    if target in existing:raise ValueError('Объект уже существует в целевой сущности '+target)
    if item.get('is_clickhouse_view'):raise ValueError('Перенос сущности доступен только объектам Greenplum')
    if mode!='ohd':
        if target_entity_id is None:raise ValueError('Новая сущность '+target+' не найдена в metadata. Сначала добавьте сущность')
        if callable(on_dbt) and bool(on_dbt(source))!=bool(on_dbt(target)):
            raise ValueError('Перенос между ETL и dbt требует отдельной миграции. Выберите сущность в том же framework')
        if not source_bundle or not source_bundle.get('exists'):raise ValueError('Не найдены исходные ETL-файлы объекта в '+source)
    active=sorted_entity_names(item.get('entity_name')) if item.get('sql_variant_mode')=='separate' else existing
    if source not in active:raise ValueError('Исходная сущность не относится к выбранному SQL-алгоритму')
    # Keep the original primary entity's position when it owns shared SQL.
    active_input=[str(name).strip().upper() for name in (existing_entities if isinstance(existing_entities,list) else existing)]
    ordered=[name for name in active_input if name in active]
    ordered.extend(name for name in active if name not in ordered)
    names=[target if name==source else name for name in ordered]
    return dict(move_from_entity=source,move_to_entity=target,entity_name=', '.join(names),entity_names=names,is_new=False,
        _entity_move=dict(source=source,target=target,target_entity_id=target_entity_id,
            source_yaml=(source_bundle or {}).get('yaml_content','')))
