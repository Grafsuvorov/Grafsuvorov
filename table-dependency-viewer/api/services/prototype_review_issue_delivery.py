"""Delivery of prototype review metadata and dbt changes."""

from __future__ import annotations

from dataclasses import dataclass
from posixpath import join as posix_join
from typing import Any, Callable

from .prototype_review import infer_removed_table_targets
from .stg_source_loader import source_load_entity_names, canonical_source_load_sql
from .prototype_source_batch import source_load_items, source_dbt_items
from .prototype_dbt_entities import entity_yaml, placeholder_scripts, source_delivery_groups
import yaml


def _publish_object_bundle(dependencies, *, item, entity, content, scripts, author, issue_id, branch_name):
    schema,table=item['target_fqn'].split('.',1)
    move=item.get('_entity_move') or {}
    moving=entity==move.get('target')
    extra={}
    if moving:
        directory=dependencies.yaml_repo_path(entity,schema.lower(),table).rsplit('/',1)[0]
        payload=yaml.safe_load(content) or {}
        extra=dict(move_from_entity=move.get('source_canonical') or move['source'],
            source_yaml_snapshot=move.get('source_yaml_snapshot'),
            script_kinds=[kind for kind,field in (('recreate_sql','sql_query_recreate_init'),('insert_sql','sql_query_insert_init'),('truncate_sql','sql_query_truncate'))
                          if str(payload.get(field) or '').startswith(directory+'/')])
    return dependencies.save_gp_bundle(git_repo_value=dependencies.entity_git_repo,
        entity_git_root_value=dependencies.entity_git_root,workspace_root_value=dependencies.workspace_root,workspace_owner=author,
        branch_name=branch_name,base_branch=dependencies.base_branch,entity_name=entity,schema_name=schema.lower(),table_name=table,
        yaml_content=content,recreate_sql=scripts.get('recreate_sql',''),insert_sql=scripts.get('insert_sql',''),
        truncate_sql=scripts.get('truncate_sql',''),task_id=issue_id,author=author,**extra)


def _complete_scripts(dependencies,item,files):
    scripts=dependencies.collect_target_sql(item['target_fqn'],files)
    if item.get('_entity_move') and callable(dependencies.existing_etl_scripts):
        existing=dependencies.existing_etl_scripts(item['_entity_move']['source_yaml'])
        scripts={kind:scripts.get(kind) or existing.get(kind) or '' for kind in ('recreate_sql','insert_sql','truncate_sql')}
    if not scripts.get('truncate_sql') and str(item.get('object_type') or 'TABLE').upper()=='TABLE':
        schema,table=item['target_fqn'].split('.',1)
        scripts['truncate_sql']='TRUNCATE TABLE "'+schema.replace('"','""')+'"."'+table.replace('"','""')+'";\n'
    return scripts


@dataclass(frozen=True)
class PrototypeIssueDeliveryDependencies:
    collect_target_sql: Callable[..., dict[str, Any]]
    save_gp_bundle: Callable[..., dict[str, Any]]
    save_file: Callable[..., dict[str, Any]]
    delete_object: Callable[..., dict[str, Any]]
    create_meta_mr: Callable[..., dict[str, Any]]
    publish_dbt: Callable[..., dict[str, Any]]
    add_comment: Callable[..., Any]
    yaml_repo_path: Callable[..., str]
    engine: Any
    base_dir: Any
    dev_entity_root: Any
    dev_click_root: Any
    entity_git_repo: str
    entity_git_root: str
    click_git_root: str
    workspace_root: str
    base_branch: str
    target_branch: str
    gitlab_api_url: str
    gitlab_project: str
    gitlab_token: str
    gitlab_ssl_verify: bool
    youtrack_url: str
    youtrack_token: str
    youtrack_ssl_verify: bool
    prepare_source_load: Callable[..., dict[str, str]] | None = None
    entity_on_dbt: Callable[[str], bool] | None = None
    source_server: Callable[..., dict] | None = None
    existing_etl_scripts: Callable[[str], dict] | None = None
    # Keep accepting older dependency builders; existing dbt objects are now updated too.
    etl_object_exists: Callable[..., bool] | None = None


def deliver_prototype_issue(
    *,
    issue_result: dict[str, Any],
    review_items: list[dict[str, Any]],
    bundle: dict[str, Any],
    user: Any,
    dependencies: PrototypeIssueDeliveryDependencies,
    source_load: dict[str, Any] | list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    author = getattr(user, "email", None) or getattr(user, "username", None) or "prototype-review"
    source_loads = source_load_items(source_load)
    meta_branch = None
    meta_files = []
    meta_error = None
    meta_mr = None
    meta_mr_error = None
    dbt_registry = None
    dbt_registry_error = None
    raw_issue_id = str((issue_result.get("raw") or {}).get("id") or "").strip()
    if raw_issue_id:
        issue_id = str(issue_result.get("issue_id") or "").strip().upper()
        branch_name = f"feature/{issue_id}"

        active_targets = {
            str(item.get("target_fqn") or "").strip().lower()
            for item in review_items
            if str(item.get("target_fqn") or "").strip()
        }
        deleted_table_targets = infer_removed_table_targets(
            files=bundle.get("files") or [],
            deleted_files=bundle.get("deleted_files") or [],
            active_targets=active_targets,
        )
        for item in review_items:
            target_fqn = str(item.get("target_fqn") or "").strip().lower()
            if item.get("is_clickhouse_view"):
                if "." not in target_fqn:
                    continue
                _schema_name, table_name = target_fqn.split(".", 1)
                paths = {str(path or "").strip() for path in (item.get("paths") or []) if str(path or "").strip()}
                click_sql = "\n\n".join(
                    str(file_item.get("sql") or "").strip()
                    for file_item in (bundle.get("files") or [])
                    if str(file_item.get("path") or "").strip() in paths
                    and str(file_item.get("sql") or "").strip()
                )
                if not click_sql:
                    meta_error = f"Не найден SQL ClickHouse view для `{target_fqn}`"
                    break
                try:
                    save_result = dependencies.save_file(
                        git_repo_value=dependencies.entity_git_repo,
                        workspace_root_value=dependencies.workspace_root,
                        workspace_owner=author,
                        branch_name=branch_name,
                        base_branch=dependencies.base_branch,
                        file_path=posix_join(str(dependencies.click_git_root).strip("/"), "dm_view", f"{table_name}.sql"),
                        content=click_sql + "\n",
                        task_id=issue_id,
                        author=author,
                        expected_revision=None,
                    )
                    meta_files.append({"target_fqn": target_fqn, "entity_name": None, "file_path": save_result.get("file_path") or save_result.get("path"), "branch_name": save_result.get("branch_name"), "committed": bool(save_result.get("committed")), "action": "clickhouse_view", "changed_files": save_result.get("changed_files") or []})
                    meta_branch = save_result.get("branch_name") or meta_branch
                except Exception as exc:
                    meta_error = str(exc)
                    break
                continue
            yaml_content = str(item.get("yaml_content") or "").strip()
            if not yaml_content:
                continue
            entity_name = str(item.get("entity_name") or "").strip()
            if "." not in target_fqn or not entity_name:
                continue
            schema_name, table_name = target_fqn.split(".", 1)
            try:
                physical_schema, physical_table = str(item.get("target_fqn") or target_fqn).strip().split(".", 1)
                entity_yamls = {entity_name: yaml_content, **(item.get("replica_yaml_contents") or {})}
                moved = {name: bool(dependencies.entity_on_dbt(name)) if callable(dependencies.entity_on_dbt) else False for name in entity_yamls}
                if any(moved.values()):
                    for name, content in entity_yamls.items():
                        directory = dependencies.yaml_repo_path(name, schema_name, table_name).rsplit("/", 1)[0]
                        scripts = placeholder_scripts(physical_schema, physical_table) if moved[name] else dependencies.collect_target_sql(target_fqn, [f for f in bundle.get("files") or [] if f.get("path") in set(item.get("paths") or [item.get("path")])])
                        if not moved[name]:
                            existing = dependencies.existing_etl_scripts(content) if callable(dependencies.existing_etl_scripts) else {}
                            scripts = {key: scripts.get(key) or existing.get(key) or "" for key in ("recreate_sql", "insert_sql", "truncate_sql")}
                            if not scripts["truncate_sql"]:
                                quoted_schema = physical_schema.replace('"', '""')
                                quoted_table = physical_table.replace('"', '""')
                                scripts["truncate_sql"] = f'TRUNCATE TABLE "{quoted_schema}"."{quoted_table}";'
                        content = entity_yaml(content, name, physical_schema, physical_table, directory)
                        if name==(item.get('_entity_move') or {}).get('target'):
                            saved=_publish_object_bundle(dependencies,item=item,entity=name,content=content,scripts=scripts,
                                author=author,issue_id=issue_id,branch_name=branch_name)
                            meta_files.append(dict(target_fqn=target_fqn,entity_name=name,file_path=directory,branch_name=branch_name,
                                changed_files=saved.get('changed_files') or [],action='move',move_from_entity=item['_entity_move']['source']))
                            meta_branch=branch_name
                            continue
                        changed = []
                        for file_path, file_content in [(dependencies.yaml_repo_path(name, schema_name, table_name), content),
                            *[(directory + "/" + filename, scripts.get(kind)) for kind, filename in (
                                ("recreate_sql", "sql_query_recreate_init.sql"), ("insert_sql", "sql_query_insert_init.sql"), ("truncate_sql", "sql_query_truncate.sql"))]]:
                            if not file_content:
                                continue
                            saved = dependencies.save_file(git_repo_value=dependencies.entity_git_repo,
                                workspace_root_value=dependencies.workspace_root, workspace_owner=author,
                                branch_name=branch_name, base_branch=dependencies.base_branch,
                                file_path=file_path, content=str(file_content).rstrip() + "\n", task_id=issue_id,
                                author=author, expected_revision=None)
                            changed.extend(saved.get("changed_files") or [])
                        meta_files.append({"target_fqn": target_fqn, "entity_name": name,
                            "file_path": directory, "branch_name": branch_name, "changed_files": changed})
                        meta_branch = branch_name
                    continue
                if item.get('is_new') or item.get('_entity_move'):
                    paths=set(item.get('paths') or [item.get('path')])
                    related=[file for file in bundle.get('files') or [] if file.get('path') in paths]
                    for name,content in entity_yamls.items():
                        directory=dependencies.yaml_repo_path(name,schema_name,table_name).rsplit('/',1)[0]
                        moving=name==(item.get('_entity_move') or {}).get('target')
                        if moving or (item.get('is_new') and name==entity_name):
                            scripts=_complete_scripts(dependencies,item,related)
                            saved=_publish_object_bundle(dependencies,item=item,entity=name,content=content,scripts=scripts,
                                author=author,issue_id=issue_id,branch_name=branch_name)
                        else:
                            saved=dependencies.save_file(git_repo_value=dependencies.entity_git_repo,workspace_root_value=dependencies.workspace_root,
                                workspace_owner=author,branch_name=branch_name,base_branch=dependencies.base_branch,
                                file_path=dependencies.yaml_repo_path(name,schema_name,table_name),content=content,task_id=issue_id,author=author,expected_revision=None)
                        meta_files.append(dict(target_fqn=target_fqn,entity_name=name,file_path=directory,branch_name=branch_name,
                            changed_files=saved.get('changed_files') or [],action='move' if moving else 'create' if item.get('is_new') else 'update',
                            move_from_entity=(item.get('_entity_move') or {}).get('source') if moving else None))
                    meta_branch=branch_name
                    continue
                # Ordinary reviews publish metadata only. Explicit alternative
                # algorithms also deliver their own scoped SQL below.
                save_result = dependencies.save_file(
                    git_repo_value=dependencies.entity_git_repo,
                    workspace_root_value=dependencies.workspace_root,
                    workspace_owner=author,
                    branch_name=branch_name,
                    base_branch=dependencies.base_branch,
                    file_path=dependencies.yaml_repo_path(entity_name, schema_name, table_name),
                    content=yaml_content,
                    task_id=str(issue_result.get("issue_id") or "").strip().upper(),
                    author=author,
                    expected_revision=None,
                )
                if item.get("sql_variant_mode") == "separate":
                    paths = set(item.get("paths") or [])
                    related = [f for f in bundle.get("files") or [] if f.get("path") in paths]
                    scripts = dependencies.collect_target_sql(target_fqn, related)
                    parent_path = dependencies.yaml_repo_path(entity_name, schema_name, table_name).rsplit("/", 1)[0]
                    for kind, filename in (("recreate_sql", "sql_query_recreate_init.sql"),
                                           ("insert_sql", "sql_query_insert_init.sql"),
                                           ("truncate_sql", "sql_query_truncate.sql")):
                        content = str(scripts.get(kind) or "").strip()
                        if not content:
                            continue
                        script_result = dependencies.save_file(
                            git_repo_value=dependencies.entity_git_repo,
                            workspace_root_value=dependencies.workspace_root, workspace_owner=author,
                            branch_name=branch_name, base_branch=dependencies.base_branch,
                            file_path=posix_join(parent_path, filename), content=content + "\n",
                            task_id=issue_id, author=author, expected_revision=None,
                        )
                        save_result["changed_files"] = [*(save_result.get("changed_files") or []), *(script_result.get("changed_files") or [])]
                for replica_entity_name, replica_yaml in (item.get("replica_yaml_contents") or {}).items():
                    replica_name = str(replica_entity_name or "").strip()
                    if not replica_name:
                        continue
                    replica_result = dependencies.save_file(
                        git_repo_value=dependencies.entity_git_repo,
                        workspace_root_value=dependencies.workspace_root,
                        workspace_owner=author,
                        branch_name=branch_name,
                        base_branch=dependencies.base_branch,
                        file_path=dependencies.yaml_repo_path(replica_name, schema_name, table_name),
                        content=str(replica_yaml or ""),
                        task_id=str(issue_result.get("issue_id") or "").strip().upper(),
                        author=author,
                        expected_revision=None,
                    )
                    save_result["changed_files"] = [
                        *(save_result.get("changed_files") or []),
                        *(replica_result.get("changed_files") or []),
                    ]
                    save_result["branch_name"] = replica_result.get("branch_name") or save_result.get("branch_name")
                meta_files.append(
                    {
                        "target_fqn": target_fqn,
                        "entity_name": entity_name,
                        "file_path": save_result.get("file_path") or save_result.get("path"),
                        "branch_name": save_result.get("branch_name"),
                        "committed": bool(save_result.get("committed")),
                        "action": "create" if item.get("is_new") else "update",
                        "changed_files": save_result.get("changed_files") or [],
                    }
                )
                meta_branch = save_result.get("branch_name") or meta_branch
            except Exception as exc:
                meta_error = str(exc)
                break
        # Unlike regular prototype-review objects, the source loader already
        # produced the canonical recreate/insert/truncate scripts.  Put those
        # files into the same task branch so one engineer MR contains both the
        # SQL diff metadata and the STG source-load change.
        for source_load in source_loads:
            if meta_error:
                break
            schema_name = str(source_load.get("target_schema") or "").strip().lower()
            table_name = str(source_load.get("target_table") or "").strip()
            entity_names = source_load_entity_names(source_load.get("entity_name"))
            entity_name = entity_names[0] if entity_names else ""
            yaml_content = str(source_load.get("yaml_content") or "").strip()
            if not all((schema_name, table_name, entity_name, yaml_content)):
                meta_error = "Для загрузки из источника не заполнены схема, таблица, сущность или YAML"
            elif f"{schema_name}.{table_name}".lower() in active_targets:
                meta_error = f"STG-объект {schema_name}.{table_name} уже присутствует в diff"
            else:
                try:
                    if dependencies.prepare_source_load is None:
                        raise ValueError("Не настроено определение идентификаторов сущностей загрузки")
                    yaml_contents = dependencies.prepare_source_load(source_load=source_load, author=author)
                    all_changed = []
                    for group_name, group_yaml, scripts, replicas in source_delivery_groups(
                        source_load, yaml_contents, dependencies.yaml_repo_path, dependencies.entity_on_dbt):
                        source_result = dependencies.save_gp_bundle(
                            git_repo_value=dependencies.entity_git_repo,
                            entity_git_root_value=dependencies.entity_git_root,
                            workspace_root_value=dependencies.workspace_root,
                            workspace_owner=author,
                            branch_name=branch_name,
                            base_branch=dependencies.base_branch,
                            entity_name=group_name,
                            schema_name=schema_name,
                            table_name=table_name,
                            yaml_content=group_yaml,
                            recreate_sql=scripts["recreate_sql"],
                            insert_sql=scripts["insert_sql"],
                            truncate_sql=scripts["truncate_sql"],
                            replica_yaml_contents=replicas,
                            task_id=issue_id,
                            author=author,
                        )
                        all_changed.extend(source_result.get("changed_files") or [])
                    source_result["changed_files"] = all_changed
                    meta_files.append({
                        "target_fqn": f"{schema_name}.{table_name}",
                        "entity_name": entity_name,
                        "entity_names": entity_names,
                        "file_path": source_result.get("path"),
                        "branch_name": source_result.get("branch_name"),
                        "committed": bool(source_result.get("committed")),
                        "action": "source_load",
                        "changed_files": source_result.get("changed_files") or [],
                    })
                    meta_branch = source_result.get("branch_name") or meta_branch
                except Exception as exc:
                    meta_error = str(exc)
        if not meta_error:
            for target_fqn in sorted(deleted_table_targets):
                schema_name, table_name = target_fqn.split(".", 1)
                try:
                    delete_result = dependencies.delete_object(
                        git_repo_value=dependencies.entity_git_repo,
                        entity_git_root_value=dependencies.entity_git_root,
                        workspace_root_value=dependencies.workspace_root,
                        workspace_owner=author,
                        branch_name=branch_name,
                        base_branch=dependencies.base_branch,
                        schema_name=schema_name,
                        table_name=table_name,
                        task_id=issue_id,
                        author=author,
                    )
                    meta_files.append(
                        {
                            "target_fqn": target_fqn,
                            "entity_name": delete_result.get("entity_name"),
                            "file_path": delete_result.get("path"),
                            "branch_name": delete_result.get("branch_name"),
                            "committed": bool(delete_result.get("committed")),
                            "action": "delete",
                            "changed_files": delete_result.get("changed_files") or [],
                        }
                    )
                    meta_branch = delete_result.get("branch_name") or meta_branch
                except Exception as exc:
                    meta_error = str(exc)
                    break
        if not meta_error and meta_branch:
            try:
                meta_mr = dependencies.create_meta_mr(
                    engine=dependencies.engine,
                    base_dir=dependencies.base_dir,
                    entity_dev_root_value=dependencies.dev_entity_root,
                    click_dev_root_value=dependencies.dev_click_root,
                    git_repo_value=dependencies.entity_git_repo,
                    entity_git_root_value=dependencies.entity_git_root,
                    click_git_root_value=dependencies.click_git_root,
                    gitlab_token=dependencies.gitlab_token,
                    gitlab_project=dependencies.gitlab_project,
                    gitlab_api_url=dependencies.gitlab_api_url,
                    gitlab_ssl_verify=dependencies.gitlab_ssl_verify,
                    task_id=str(issue_result.get("issue_id") or "").strip().upper(),
                    release_branch=dependencies.target_branch,
                    branch_name=meta_branch,
                    mr_title=(
                        f"{str(issue_result.get('issue_id') or '').strip().upper()}: "
                        f"Engineer MR to {dependencies.target_branch}"
                    ),
                    author=author,
                )
                if meta_mr.get("mr_url") and dependencies.youtrack_url and dependencies.youtrack_token:
                    dependencies.add_comment(
                        base_url=dependencies.youtrack_url,
                        token=dependencies.youtrack_token,
                        issue_id=str(issue_result.get("issue_id") or "").strip().upper(),
                        ssl_verify=dependencies.youtrack_ssl_verify,
                        text=(
                            "MR создан из Prototype Review для инженера.\n"
                            f"Ссылка: {meta_mr.get('mr_url')}\n"
                            f"Ветка: {meta_mr.get('feature_branch') or '—'} -> "
                            f"{meta_mr.get('release_branch') or dependencies.target_branch}"
                        ),
                    )
                    meta_mr["task_link_attached"] = True
            except Exception as exc:
                meta_mr_error = str(exc)
        try:
            dbt_registry = dependencies.publish_dbt(
                task_id=issue_id,
                author=author,
                review_items=[*review_items, *source_dbt_items(source_loads)],
                changed_files=bundle.get("files") or [],
                deleted_files=bundle.get("deleted_files") or [],
            )
            if dbt_registry.get("mr_url") and dependencies.youtrack_url and dependencies.youtrack_token:
                dependencies.add_comment(
                    base_url=dependencies.youtrack_url,
                    token=dependencies.youtrack_token,
                    issue_id=issue_id,
                    ssl_verify=dependencies.youtrack_ssl_verify,
                    text=(
                        "MR с SQL объектов, ключами и DQ-настройками создан в dbt-проекте.\n"
                        f"Ссылка: {dbt_registry.get('mr_url')}\n"
                        f"Ветка: {dbt_registry.get('branch_name')} -> {dbt_registry.get('target_branch')}"
                    ),
                )
                dbt_registry["task_link_attached"] = True
        except Exception as exc:
            dbt_registry_error = str(exc)
    return {
        "meta_branch": meta_branch,
        "meta_files": meta_files,
        "meta_error": meta_error,
        "meta_mr": meta_mr,
        "meta_mr_error": meta_mr_error,
        "dbt_registry": dbt_registry,
        "dbt_registry_error": dbt_registry_error,
    }
