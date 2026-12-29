"""Publish Prototype Review SQL, registry and technical DQ to dbt GitLab."""

import os
import re
from typing import Any, Optional
from urllib import parse as urlparse

from .entity_dev_meta import _gitlab_json_request, _parse_gitlab_project
from .gitlab_delivery import file_content, resource_exists
from .prototype_review import build_review_execution_plan, infer_removed_table_targets, _registry_target_spelling
from .prototype_review_variants import validate_common_variant_settings, entity_names
from .prototype_review_dbt import (
    build_duplicates_model,
    build_nulls_model,
    build_registry_yaml,
    dbt_duplicates_path,
    dbt_model_sql_path,
    dbt_variant_sql_path,
    dbt_nulls_path,
    dbt_registry_path,
    update_duplicates_model,
    sorted_entity_names,
)

from .dbt_metadata_layout import MetadataRepository, registry_layout
from .prototype_dbt_entities import get_model_name


def publish_dbt_registry(
    *,
    task_id: str,
    author: str,
    review_items: list[dict[str, Any]],
    changed_files: Optional[list[dict[str, Any]]] = None,
    deleted_files: Optional[list[dict[str, Any]]] = None,
    mode: str = "khd",
    gitlab_project: Optional[str] = None,
    gitlab_token: Optional[str] = None,
    gitlab_api_url: Optional[str] = None,
    gitlab_ssl_verify: bool = True,
) -> dict[str, Any]:
    task_id_norm = str(task_id or "").strip().upper()
    if not re.fullmatch(r"[A-Z][A-Z0-9_]*-\d+" if mode == "ohd" else r"DWH-\d+", task_id_norm):
        raise ValueError("Некорректный номер задачи YouTrack ОХД" if mode == "ohd"
                         else "Номер задачи для dbt MR должен быть в формате DWH-12345")
    if mode == "ohd" and (not gitlab_project or not gitlab_token or not gitlab_api_url):
        raise ValueError("Для ОХД не настроен отдельный GitLab API/project/token")
    token = gitlab_token if mode == "ohd" else os.getenv("DBT_GITLAB_TOKEN", "")
    project_ref = _parse_gitlab_project(gitlab_project if mode == "ohd" else os.getenv("DBT_GITLAB_PROJECT", "dwh/dbt"))
    if not token:
        raise ValueError("Не настроен DBT_GITLAB_TOKEN")
    if not project_ref:
        raise ValueError("Не настроен DBT_GITLAB_PROJECT")

    branch_name = f"feature/{task_id_norm}"
    target_branch = "main" if mode == "ohd" else os.getenv("DBT_GITLAB_TARGET_BRANCH", "main").strip() or "main"
    api_url = gitlab_api_url if mode == "ohd" else os.getenv("GITLAB_API_URL", "")
    ssl_verify = gitlab_ssl_verify if mode == "ohd" else os.getenv("GITLAB_SSL_VERIFY", "true").strip().lower() not in {"0", "false", "no", "off"}
    lookup_options = {"api_url": api_url, "ssl_verify": ssl_verify} if mode == "ohd" else {}
    branch_exists = resource_exists(project=project_ref, token=token, path=f"repository/branches/{urlparse.quote(branch_name, safe='')}", **lookup_options)
    content_ref = branch_name if branch_exists else target_branch
    repository = MetadataRepository(project=project_ref,token=token,ref=content_ref,read_file=file_content,request=_gitlab_json_request,**lookup_options)
    obsolete = {}
    dbt_files: dict[str, dict[str, Any]] = {}
    sql_review_targets = [
        {
            **item,
            "execution_paths": item.get("execution_paths") or item.get("paths") or [item.get("path")],
            # Publication is independent of whether SQL was executed in DEV.
            "skip_dev_execution": False,
        }
        for item in review_items
        if not item.get("is_clickhouse_view") and not item.get("source_load_sql")
    ]
    sql_by_target = {
        str(plan_item.get("item_id") or plan_item.get("target_fqn") or "").strip().lower(): str(plan_item.get("sql_text") or "").strip()
        for plan_item in build_review_execution_plan(
            files=changed_files or [],
            review_targets=sql_review_targets,
            parse_dependencies=mode != "ohd",
        )
        if str(plan_item.get("target_fqn") or "").strip()
    }
    sql_by_target.update({str(item.get("item_id") or item.get("target_fqn")).lower(): item["source_load_sql"]
                          for item in review_items if item.get("source_load_sql")})
    validate_common_variant_settings(review_items)
    grouped = {}
    for item in review_items:
        if item.get("is_clickhouse_view") or str(item.get("object_type") or "TABLE").upper() not in {"TABLE","VIEW"}:
            continue
        target = str(item.get("target_fqn") or "").strip()
        if "." in target:grouped.setdefault(target.casefold(),[]).append(item)
    active_targets=set(grouped)
    for target_key, items in grouped.items():
        item=items[0];target_fqn=item['target_fqn'];schema_name,table_name=target_fqn.split('.',1)
        old_files=repository.object_files(schema_name,table_name)
        names=sorted_entity_names([name for row in items for name in sorted_entity_names(row.get('entity_names') or row.get('entity_name'))])
        entity_moves={row['_entity_move']['source']:row['_entity_move']['target'] for row in items if row.get('_entity_move')}
        object_type=str(item.get('object_type') or 'TABLE').upper()
        source_load=schema_name.lower() in {'stg','dict_stg'} and any(row.get('source_load_sql') for row in items)
        previous_algorithms={content.strip() for path,content in old_files.items() if path.endswith('.sql')}
        preserve_algorithms=not source_load and not any(row.get('sql_variant_mode')=='shared' for row in items) and (len(previous_algorithms)>1 or any('/_variants/' in path for path in old_files))
        separate=any(row.get('sql_variant_mode')=='separate' for row in items) or preserve_algorithms
        if separate or not names:
            for path in old_files:
                if path.endswith(('.yml','.yaml')):
                    previous=repository.resolve(path,schema_name,table_name)['registry']['relation'].get('entity') or []
                    names=sorted_entity_names([*names,*[entity_moves.get(name,name) for name in sorted_entity_names(previous)]])
        if not names:raise ValueError('Для размещения dbt-файлов укажите сущность '+target_fqn)
        sqls={}
        for row in items:
            sql=sql_by_target.get(str(row.get('item_id') or row['target_fqn']).lower())
            if sql:sqls[(sorted_entity_names(row.get('entity_names') or row.get('entity_name')) or names)[0]]=sql+'\n'
        primary=names[0]
        legacy_sqls={path:content for path,content in old_files.items() if path.endswith('.sql')}
        # Keep previously published algorithms which were not rerun in a selective review.
        if separate:
            for path,content in legacy_sqls.items():
                parts=path.split('/')
                owner=parts[-2].upper() if parts[-2]!=schema_name else primary
                owner=entity_moves.get(owner,owner)
                sqls.setdefault(owner,content)
            if primary not in sqls and sqls:
                sqls[primary]=next(iter(sqls.values()))
        elif not sqls and legacy_sqls and not source_load:
            contents=set(legacy_sqls.values())
            if len(contents)>1:raise ValueError('Найдены разные SQL-алгоритмы '+target_fqn+'; сопоставьте их сущностям перед переносом')
            sqls[primary]=next(iter(contents))
        model_sql=next(iter(sqls.values()),'')
        if object_type=='VIEW' and not model_sql:raise ValueError(f'Не найден SQL представления `{target_fqn}` для публикации в dbt')
        spelling=_registry_target_spelling(target_fqn,model_sql)
        if object_type=='VIEW':
            physical_schema,physical_table=spelling.split('.',1)
            content='relation:\n  schema_name: '+physical_schema+'\n  table_name: '+physical_table+'\n  entity:\n'+''.join('    - '+name+'\n' for name in names)
        else:
            content=build_registry_yaml({**item,'entity_names':names},source_target_fqn=spelling)
        previous=repository.find(schema_name,table_name)
        previous_relation=(previous['registry'].get('relation') or {}) if previous else {}
        if 'grants' in previous_relation:
            from .object_grants import replace_grants_block
            content=replace_grants_block(content,'dbt',previous_relation['grants'])
        primary,registry_files=registry_layout(schema_name,table_name,names,content)
        for path,content in registry_files.items():
            if path in dbt_files and dbt_files[path]['target_fqn']!=target_fqn:raise ValueError('Коллизия путей разных объектов: '+path)
            dbt_files[path]={'target_fqn':target_fqn,'file_path':path,'file_kind':'registry','content':content}
        for owner,sql in sqls.items():
            if owner!=primary and primary in sqls and sql.strip()==sqls[primary].strip():continue
            if separate and owner!=primary:
                base=dbt_model_sql_path(schema_name,table_name,primary)
                directory,filename=base.rsplit('/',1)
                model_path=directory+'/_variants/'+sorted_entity_names([owner])[0]+'/'+filename
            else:model_path=dbt_model_sql_path(schema_name,table_name,primary)
            if source_load:
                sql=f"-- dbt-модель: {get_model_name(schema_name.lower(),table_name)}\n{sql}"
            if model_path in dbt_files and dbt_files[model_path].get('content')!=sql:
                raise ValueError('Несколько разных SQL претендуют на один файл '+model_path)
            dbt_files[model_path]={'target_fqn':target_fqn,'file_path':model_path,'file_kind':'model_sql','content':sql}
        obsolete.update({path:(target_fqn,content) for path,content in old_files.items() if path not in dbt_files})
        if object_type=='VIEW':continue
        duplicates_path=dbt_duplicates_path(schema_name,table_name)
        dbt_files[duplicates_path]={'target_fqn':target_fqn,'file_path':duplicates_path,'file_kind':'dq_model','table_name':spelling.split('.',1)[1],'key_attributes':item.get('key_attributes') or []}
        nulls_path=dbt_nulls_path(schema_name,table_name)
        dbt_files[nulls_path]={'target_fqn':target_fqn,'file_path':nulls_path,'file_kind':'nulls_model','null_conditions':[str(value).strip() for value in item.get('null_conditions') or [] if str(value).strip()]}

    deleted_targets = infer_removed_table_targets(files=changed_files or [], deleted_files=deleted_files or [], active_targets=active_targets)
    if not dbt_files and not deleted_targets:
        return {"status": "skipped", "reason": "В review нет SQL, registry или DQ для публикации", "files": []}

    actions: list[dict[str, Any]] = []
    result_files: list[dict[str, Any]] = []

    for file_data in dbt_files.values():
        file_path = file_data["file_path"]
        existing_content = repository.read(file_path)
        if file_data["file_kind"] == "dq_model":
            content = update_duplicates_model(existing_content, file_data["key_attributes"], table_name=file_data["table_name"]) if existing_content is not None else build_duplicates_model({"key_attributes": file_data["key_attributes"], "table_name": file_data["table_name"]})
        elif file_data["file_kind"] == "nulls_model":
            if not file_data["null_conditions"]:
                if existing_content is None:
                    continue
                actions.append({"action": "delete", "file_path": file_path})
                result_files.append({"target_fqn": file_data["target_fqn"], "file_path": file_path, "file_kind": "nulls_model", "action": "delete"})
                continue
            content = build_nulls_model({"null_conditions": file_data["null_conditions"]})
        else:
            content = file_data["content"]
        action = "update" if existing_content is not None else "create"
        if existing_content == content:
            result_files.append({"target_fqn": file_data["target_fqn"], "file_path": file_path, "file_kind": file_data["file_kind"], "action": "unchanged"})
            continue
        actions.append({"action": action, "file_path": file_path, "content": content, "encoding": "text"})
        result_files.append({"target_fqn": file_data["target_fqn"], "file_path": file_path, "file_kind": file_data["file_kind"], "action": action})

    for target_fqn in sorted(deleted_targets):
        schema_name,table_name=target_fqn.split('.',1)
        obsolete.update({path:(target_fqn,content) for path,content in repository.object_files(schema_name,table_name).items()})
        for path in (dbt_duplicates_path(schema_name,table_name),dbt_nulls_path(schema_name,table_name)):
            content=repository.read(path)
            if content is not None:obsolete[path]=(target_fqn,content)
    for path,(target_fqn,content) in obsolete.items():
        if path in dbt_files:continue
        actions.append({'action':'delete','file_path':path})
        result_files.append({'target_fqn':target_fqn,'file_path':path,'file_kind':'legacy_metadata','action':'delete'})

    if not actions:
        return {"status": "skipped", "reason": "SQL, registry и DQ-модели уже актуальны", "branch_name": branch_name, "target_branch": target_branch, "files": result_files}

    repository.guard_actions(actions)
    commit_payload: dict[str, Any] = {"branch": branch_name, "commit_message": f"{task_id_norm}: sync dbt metadata, SQL and DQ", "actions": actions}
    if not branch_exists:
        commit_payload["start_branch"] = target_branch
    request_args = {"api_url": api_url, "project": project_ref, "token": token, "ssl_verify": ssl_verify}
    commit_data = _gitlab_json_request(**request_args, path="repository/commits", method="POST", payload=commit_payload)

    undeleted_paths = [str(action.get("file_path") or "") for action in actions if action.get("action") == "delete" and file_content(project=project_ref, token=token, file_path=str(action.get("file_path") or ""), ref=branch_name, **lookup_options) is not None]
    if undeleted_paths:
        raise ValueError("После dbt-коммита не удалены файлы: " + ", ".join(sorted(undeleted_paths)))

    existing_mrs = _gitlab_json_request(**request_args, path="merge_requests", method="GET", query={"state": "opened", "source_branch": branch_name, "target_branch": target_branch})
    mr_data = existing_mrs[0] if existing_mrs else _gitlab_json_request(
        **request_args,
        path="merge_requests",
        method="POST",
        payload={
            "source_branch": branch_name,
            "target_branch": target_branch,
            "title": f"{task_id_norm}: dbt metadata, SQL and DQ",
            "description": "\n".join([f"Task: {task_id_norm}", f"Author: {author}", "", "dbt files:", *[f"- {item['action']}: {item['file_path']}" for item in result_files]]),
            "remove_source_branch": False,
        },
    )
    return {"status": "ok", "project": project_ref, "branch_name": branch_name, "target_branch": target_branch, "commit_id": commit_data.get("id"), "files": result_files, "mr_url": mr_data.get("web_url"), "mr_iid": mr_data.get("iid")}


_prototype_review_publish_dbt_registry = publish_dbt_registry
