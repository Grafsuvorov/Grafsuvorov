from __future__ import annotations

import fcntl
import json
import re
import shutil
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy import text

from .dev_meta import _audit_dev_meta, _resolve_root, ensure_dev_meta_tables, validate_dev_meta_content
from .entity_dev_meta import (
    ENTITY_LOCK_SCHEMA,
    _ensure_git_identity,
    _load_yaml_text,
    _object_directory_name,
    _gitlab_graphql_request,
    _gitlab_json_request,
    _list_task_entity_object_keys,
    _object_dir_from_key,
    _parse_gitlab_project,
    _run_git,
    _sync_task_objects_to_worktree,
    validate_entity_dev_meta_bundle,
)

try:
    import yaml
except ModuleNotFoundError:  # pragma: no cover
    yaml = None


class BranchRevisionConflictError(PermissionError):
    pass


class MetaWorkspaceObjectNotFoundError(ValueError):
    """The requested GP metadata object is absent from the selected Git ref."""


CLICK_DIFF_SYSTEM_FIELDS = {"dttm_inserted", "dttm_updated", "deleted_flag", "job_name"}


def _load_yaml_if_possible(text_content: str) -> dict[str, Any]:
    if not yaml:
        return {}
    try:
        data = yaml.safe_load(text_content) or {}
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def _find_child_case_insensitive(parent: Path, name: str) -> Path | None:
    if not parent.is_dir():
        return None
    wanted = str(name or "").casefold()
    return next((child for child in parent.iterdir() if child.name.casefold() == wanted), None)


def _resolve_gp_object_dir(
    *, worktree_dir: Path, entity_git_root_value: str, entity_name: str, schema_name: str, table_name: str
) -> tuple[Path, Path]:
    """Resolve the Git tree path without treating identifier case as significant."""
    current = worktree_dir / Path(entity_git_root_value)
    relative = Path(entity_git_root_value)
    # A Greenplum relation may itself contain `/`, e.g. ``/RUSAL/BP_SCHEDP``.
    # In the ETL Git tree it is stored as a single directory without those
    # separators (``rusalbp_schedp``), never as a nested or absolute path.
    table_directory = _object_directory_name(table_name) or str(table_name or "").strip().strip("/")
    for segment in (entity_name, schema_name, table_directory):
        child = _find_child_case_insensitive(current, segment)
        if child is None:
            current = current / segment
            relative = relative / segment
        else:
            current = child
            relative = relative / child.name
    return current.resolve(), relative


def _read_branch_gp_sql_from_yaml(
    *,
    worktree_dir: Path,
    object_dir: Path,
    yaml_payload: dict[str, Any],
    yaml_field: str,
    fallback_file_name: str,
) -> tuple[str, str]:
    """Read GP SQL from the path declared in branch YAML, then fall back locally.

    Meta Workspace previously always read the sibling SQL file. Release validation
    resolves the path stored in YAML from the selected Git ref, so the two checks
    could inspect different files when those paths diverged.
    """
    worktree_root = worktree_dir.resolve()
    configured_path = str(yaml_payload.get(yaml_field) or "").strip().replace("\\", "/")
    candidates: list[tuple[Path, str]] = []
    if configured_path:
        raw_path = Path(configured_path)
        if not raw_path.is_absolute():
            candidates.append((worktree_root / raw_path, configured_path))
    candidates.append((object_dir / fallback_file_name, f"fallback:{fallback_file_name}"))

    seen: set[Path] = set()
    for candidate, source in candidates:
        resolved = candidate.resolve()
        if resolved in seen or not str(resolved).startswith(str(worktree_root)):
            continue
        seen.add(resolved)
        if resolved.is_file():
            return resolved.read_text(encoding="utf-8"), source
    return "", configured_path or f"fallback:{fallback_file_name}"


def _build_click_attribute_index(meta: dict[str, Any]) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    attributes = meta.get("attributes")
    if not isinstance(attributes, list):
        return result
    for item in attributes:
        if not isinstance(item, dict):
            continue
        key = str(item.get("column_name_click") or item.get("column_name_gp") or "").strip().lower()
        if key:
            result[key] = item
    return result


def _normalized_attr_value(value: Any) -> str:
    if value is None:
        return "∅"
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value).strip()


def _normalized_attr_compare_value(field_name: str, value: Any) -> str:
    normalized = _normalized_attr_value(value)
    if field_name in {"data_type_click", "data_type_gp"}:
        return re.sub(r"\s+", "", normalized)
    if field_name == "is_nullable":
        return re.sub(r"\s+", " ", normalized).strip().upper()
    if field_name == "default":
        return re.sub(r"\s+", " ", normalized).strip()
    if field_name == "column_name_gp":
        return normalized.strip()
    return normalized


def _attr_field_label(field_name: str) -> str:
    return {
        "data_type_click": "тип ClickHouse",
        "data_type_gp": "тип GP",
        "is_nullable": "nullable",
        "default": "default",
        "column_name_gp": "колонка GP",
    }.get(field_name, field_name)


def _compare_click_meta_attributes(base_meta: dict[str, Any], head_meta: dict[str, Any]) -> list[str]:
    base_index = _build_click_attribute_index(base_meta)
    head_index = _build_click_attribute_index(head_meta)
    if not base_index and not head_index:
        return []

    tracked_fields = ("data_type_click", "data_type_gp", "is_nullable", "default", "column_name_gp")
    messages: list[str] = []

    added = sorted(name for name in head_index.keys() - base_index.keys() if name not in CLICK_DIFF_SYSTEM_FIELDS)
    removed = sorted(name for name in base_index.keys() - head_index.keys() if name not in CLICK_DIFF_SYSTEM_FIELDS)
    changed: list[str] = []

    for column_name in sorted(base_index.keys() & head_index.keys()):
        if column_name in CLICK_DIFF_SYSTEM_FIELDS:
            continue
        before = base_index[column_name]
        after = head_index[column_name]
        diffs: list[str] = []
        for field_name in tracked_fields:
            old_value = _normalized_attr_compare_value(field_name, before.get(field_name))
            new_value = _normalized_attr_compare_value(field_name, after.get(field_name))
            if old_value != new_value:
                diffs.append(f"{_attr_field_label(field_name)}: `{old_value}` -> `{new_value}`")
        if diffs:
            changed.append(f"`{column_name}`: " + "; ".join(diffs))

    if added:
        preview = ", ".join(f"`{name}`" for name in added[:8])
        messages.append(f"Добавлены поля: {preview}" + (" …" if len(added) > 8 else ""))
    if removed:
        preview = ", ".join(f"`{name}`" for name in removed[:8])
        messages.append(f"Удалены поля: {preview}" + (" …" if len(removed) > 8 else ""))
    if changed:
        messages.append("Изменены поля:")
        messages.extend(changed[:12])
        if len(changed) > 12:
            messages.append(f"… и ещё {len(changed) - 12}")
    return messages


_FETCH_REF_ERROR_RE = re.compile(r"cannot lock ref '([^']+)'")
_INDEX_LOCK_ERROR_RE = re.compile(r"index\.lock")
_INDEX_CORRUPT_ERROR_RE = re.compile(r"index file smaller than expected", re.IGNORECASE)
_INDEX_WRITE_ERROR_RE = re.compile(r"could not write new index file", re.IGNORECASE)
_WORKSPACE_FS_ERROR_RE = re.compile(
    r"(unable to unlink old|unable to create file|cannot create directory at).*(No such file or directory)?",
    re.IGNORECASE,
)
_WORKTREE_EXISTS_ERROR_RE = re.compile(r"already exists", re.IGNORECASE)


def _workspace_slug(value: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", str(value or "").strip().lower()).strip("-")
    return slug or "default"


def _workspace_path(workspace_root_value: str, workspace_owner: str) -> Path:
    return Path(workspace_root_value).resolve() / _workspace_slug(workspace_owner) / "repo"


def _git_origin_url(git_repo_root: Path) -> str:
    return _run_git(git_repo_root, ["remote", "get-url", "origin"])


def _with_repo_lock(git_repo_root: Path, callback):
    lock_path = git_repo_root / ".meta-workspace-fetch.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+", encoding="utf-8") as lock_file:
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
        try:
            return callback()
        finally:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def _run_repo_locked_git(git_repo_root: Path, args: list[str], *, cwd: Path | None = None) -> str:
    return _with_repo_lock(git_repo_root, lambda: _run_git(git_repo_root, args, cwd=cwd))


def _with_workspace_lock(workspace_dir: Path, callback):
    lock_path = workspace_dir.parent / ".workspace.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+", encoding="utf-8") as lock_file:
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
        try:
            return callback()
        finally:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def _clear_stale_index_lock(workspace_dir: Path) -> None:
    index_lock = workspace_dir / ".git" / "index.lock"
    if index_lock.exists():
        try:
            index_lock.unlink()
        except Exception:
            pass


def _clear_corrupt_index(workspace_dir: Path) -> None:
    index_path = workspace_dir / ".git" / "index"
    if index_path.exists():
        try:
            index_path.unlink()
        except Exception:
            pass


def _run_workspace_git(git_repo_root: Path, args: list[str], *, cwd: Path) -> str:
    last_error = None
    for attempt in range(2):
        try:
            return _run_git(git_repo_root, args, cwd=cwd)
        except ValueError as exc:
            last_error = exc
            error_text = str(exc)
            if attempt > 0:
                raise
            recovered = False
            if _INDEX_LOCK_ERROR_RE.search(error_text):
                _clear_stale_index_lock(cwd)
                recovered = True
            if _INDEX_CORRUPT_ERROR_RE.search(error_text):
                _clear_corrupt_index(cwd)
                recovered = True
            if _INDEX_WRITE_ERROR_RE.search(error_text):
                _clear_stale_index_lock(cwd)
                _clear_corrupt_index(cwd)
                recovered = True
            if not recovered:
                raise
            time.sleep(0.1)
    if last_error:
        raise last_error
    return ""


def _workspace_git_ok(git_repo_root: Path, workspace_dir: Path) -> bool:
    if not (workspace_dir / ".git").exists():
        return False
    try:
        _run_workspace_git(git_repo_root, ["rev-parse", "--is-inside-work-tree"], cwd=workspace_dir)
        return True
    except Exception:
        return False


def _workspace_matches_target(git_repo_root: Path, workspace_dir: Path, target_ref: str) -> bool:
    if not _workspace_git_ok(git_repo_root, workspace_dir):
        return False
    try:
        current_head = _run_workspace_git(git_repo_root, ["rev-parse", "HEAD"], cwd=workspace_dir).strip()
        target_head = _run_git(git_repo_root, ["rev-parse", target_ref]).strip()
        return bool(current_head) and current_head == target_head
    except Exception:
        return False


def _fetch_prune_origin(git_repo_root: Path, *, cwd: Path | None = None) -> None:
    def _run_fetch():
        last_error = None
        for attempt in range(2):
            try:
                _run_git(git_repo_root, ["fetch", "--prune", "origin"], cwd=cwd)
                return
            except ValueError as exc:
                last_error = exc
                match = _FETCH_REF_ERROR_RE.search(str(exc))
                if not match or attempt > 0:
                    raise
                ref_name = str(match.group(1) or "").strip()
                if ref_name:
                    try:
                        _run_git(git_repo_root, ["update-ref", "-d", ref_name], cwd=cwd)
                    except Exception:
                        pass
                time.sleep(0.2)
        if last_error:
            raise last_error

    if cwd is None:
        _with_repo_lock(git_repo_root, _run_fetch)
    else:
        _run_fetch()


def _cleanup_legacy_owner_workspaces(*, git_repo_root: Path, owner_root: Path, keep_path: Path) -> None:
    if not owner_root.exists():
        return
    keep_resolved = keep_path.resolve()
    for child in owner_root.iterdir():
        child_resolved = child.resolve()
        if child_resolved == keep_resolved:
            continue
        if child.is_dir():
            try:
                _run_repo_locked_git(git_repo_root, ["worktree", "remove", "--force", str(child)])
            except Exception:
                pass
            shutil.rmtree(child, ignore_errors=True)
        else:
            try:
                child.unlink()
            except Exception:
                pass


def _drop_workspace_dir(*, git_repo_root: Path, workspace_dir: Path) -> None:
    try:
        _run_repo_locked_git(git_repo_root, ["worktree", "remove", "--force", str(workspace_dir)])
    except Exception:
        pass
    try:
        _run_repo_locked_git(git_repo_root, ["worktree", "prune"])
    except Exception:
        pass
    if workspace_dir.exists():
        if workspace_dir.is_dir():
            shutil.rmtree(workspace_dir, ignore_errors=True)
        else:
            workspace_dir.unlink(missing_ok=True)


def _ensure_workspace_repo(*, git_repo_root: Path, workspace_dir: Path, target_ref: str) -> None:
    _drop_workspace_dir(git_repo_root=git_repo_root, workspace_dir=workspace_dir)
    workspace_dir.parent.mkdir(parents=True, exist_ok=True)
    last_error = None
    for attempt in range(2):
        try:
            _run_repo_locked_git(
                git_repo_root,
                ["worktree", "add", "--force", "--detach", str(workspace_dir), target_ref],
            )
            break
        except Exception as exc:
            last_error = exc
            if attempt > 0 or not _WORKTREE_EXISTS_ERROR_RE.search(str(exc)):
                _drop_workspace_dir(git_repo_root=git_repo_root, workspace_dir=workspace_dir)
                raise
            _drop_workspace_dir(git_repo_root=git_repo_root, workspace_dir=workspace_dir)
            time.sleep(0.1)
    else:
        if last_error:
            raise last_error
    if not (workspace_dir / ".git").exists():
        raise ValueError(f"Не удалось создать workspace `{workspace_dir}`")


def _recreate_workspace_repo(
    *,
    git_repo_root: Path,
    workspace_dir: Path,
    target_ref: str,
    author: str | None = None,
) -> None:
    _drop_workspace_dir(git_repo_root=git_repo_root, workspace_dir=workspace_dir)
    _ensure_workspace_repo(git_repo_root=git_repo_root, workspace_dir=workspace_dir, target_ref=target_ref)
    if author:
        _ensure_git_identity(repo_root=git_repo_root, cwd=workspace_dir, author=author)


def _ensure_branch_workspace(
    *,
    git_repo_root: Path,
    workspace_root_value: str,
    workspace_owner: str,
    branch_name: str,
    base_branch: str,
    author: str | None = None,
) -> tuple[str, Path]:
    branch_name_norm = str(branch_name or "").strip()
    if not branch_name_norm:
        raise ValueError("Укажите имя ветки")
    base_branch_norm = str(base_branch or "").strip() or "main"
    workspace_root = Path(workspace_root_value or "/var/lib/table-dependency-viewer/meta-workspaces").resolve()
    worktree_dir = _workspace_path(str(workspace_root), workspace_owner)

    _fetch_prune_origin(git_repo_root)
    try:
        _run_repo_locked_git(git_repo_root, ["worktree", "prune"])
    except Exception:
        pass
    remote_branch_exists = bool(_run_git(git_repo_root, ["ls-remote", "--heads", "origin", branch_name_norm]))
    if not remote_branch_exists and not bool(_run_git(git_repo_root, ["ls-remote", "--heads", "origin", base_branch_norm])):
        raise ValueError(f"Base-ветка `{base_branch_norm}` не найдена в origin")

    owner_root = worktree_dir.parent
    owner_root.mkdir(parents=True, exist_ok=True)

    target_ref = f"origin/{branch_name_norm}" if remote_branch_exists else f"origin/{base_branch_norm}"

    def _sync_workspace_checkout():
        _clear_stale_index_lock(worktree_dir)

        if author:
            _ensure_git_identity(repo_root=git_repo_root, cwd=worktree_dir, author=author)
        if not _workspace_matches_target(git_repo_root, worktree_dir, target_ref):
            _run_workspace_git(git_repo_root, ["reset", "--hard", target_ref], cwd=worktree_dir)
            _run_workspace_git(git_repo_root, ["clean", "-fdx"], cwd=worktree_dir)

    def _prepare_workspace():
        _cleanup_legacy_owner_workspaces(git_repo_root=git_repo_root, owner_root=owner_root, keep_path=worktree_dir)
        if not _workspace_matches_target(git_repo_root, worktree_dir, target_ref):
            _recreate_workspace_repo(
                git_repo_root=git_repo_root,
                workspace_dir=worktree_dir,
                target_ref=target_ref,
                author=author,
            )
        elif author:
            _ensure_git_identity(repo_root=git_repo_root, cwd=worktree_dir, author=author)
        _sync_workspace_checkout()

    _with_workspace_lock(worktree_dir, _prepare_workspace)
    return branch_name_norm, worktree_dir


def _branch_exists(repo_root: Path, ref_name: str) -> bool:
    try:
        _run_git(repo_root, ["rev-parse", "--verify", ref_name])
        return True
    except Exception:
        return False


def _resolve_branch_ref(repo_root: Path, branch_name: str) -> str:
    branch_norm = str(branch_name or "").strip()
    if not branch_norm:
        raise ValueError("Укажите имя ветки")
    candidates = [branch_norm]
    if not branch_norm.startswith("origin/"):
        candidates.append(f"origin/{branch_norm}")
    for candidate in candidates:
        if _branch_exists(repo_root, candidate):
            return candidate
    raise ValueError(f"Ветка `{branch_norm}` не найдена")


def _resolve_origin_branch_ref(repo_root: Path, branch_name: str) -> str:
    branch_norm = str(branch_name or "").strip()
    if not branch_norm:
        raise ValueError("Укажите имя ветки")
    ref_name = branch_norm if branch_norm.startswith("origin/") else f"origin/{branch_norm}"
    try:
        _run_git(repo_root, ["rev-parse", "--verify", ref_name])
        return ref_name
    except Exception as exc:
        raise ValueError(f"Ветка `{branch_norm}` не найдена в origin") from exc


def _push_branch_ref(branch_name: str) -> str:
    branch_norm = str(branch_name or "").strip()
    if not branch_norm:
        raise ValueError("Укажите имя ветки")
    if branch_norm.startswith("refs/"):
        return branch_norm
    return f"refs/heads/{branch_norm}"


def list_meta_workspace_branches(*, git_repo_value: str) -> dict[str, Any]:
    if not git_repo_value:
        raise ValueError("Не настроен ENTITY_META_GIT_REPO")
    git_repo_root = Path(git_repo_value).resolve()
    _fetch_prune_origin(git_repo_root)
    output = _run_git(
        git_repo_root,
        ["for-each-ref", "--sort=-committerdate", "--format=%(refname:strip=3)", "refs/remotes/origin"],
    )
    branches: list[str] = []
    seen: set[str] = set()
    for line in output.splitlines():
        item = str(line or "").strip()
        if not item or item == "HEAD":
            continue
        key = item.lower()
        if key in seen:
            continue
        seen.add(key)
        branches.append(item)
    return {"items": branches}


def create_meta_workspace_branch(*, git_repo_value: str, branch_name: str, base_branch: str) -> dict[str, Any]:
    if not git_repo_value:
        raise ValueError("Не настроен ENTITY_META_GIT_REPO")
    git_repo_root = Path(git_repo_value).resolve()
    branch_name_norm = str(branch_name or "").strip()
    if not branch_name_norm:
        raise ValueError("Укажите имя новой ветки")
    base_branch_norm = str(base_branch or "").strip() or "main"

    _fetch_prune_origin(git_repo_root)
    if bool(_run_git(git_repo_root, ["ls-remote", "--heads", "origin", branch_name_norm])):
        return {
            "branch_name": branch_name_norm,
            "base_branch": base_branch_norm,
            "created": False,
            "already_exists": True,
        }
    if not bool(_run_git(git_repo_root, ["ls-remote", "--heads", "origin", base_branch_norm])):
        raise ValueError(f"Base-ветка `{base_branch_norm}` не найдена в origin")

    worktree_dir = Path(tempfile.mkdtemp(prefix=f"meta-workspace-branch-{branch_name_norm.replace('/', '-')}-"))
    try:
        _run_git(git_repo_root, ["worktree", "add", "-b", branch_name_norm, str(worktree_dir), f"origin/{base_branch_norm}"])
        _run_git(git_repo_root, ["push", "-u", "origin", branch_name_norm], cwd=worktree_dir)
    finally:
        try:
            _run_git(git_repo_root, ["worktree", "remove", "--force", str(worktree_dir)])
        except Exception:
            pass
        shutil.rmtree(worktree_dir, ignore_errors=True)

    return {
        "branch_name": branch_name_norm,
        "base_branch": base_branch_norm,
        "created": True,
        "already_exists": False,
    }


def _parse_name_status(raw_output: str) -> list[tuple[str, str]]:
    result: list[tuple[str, str]] = []
    for line in str(raw_output or "").splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        result.append((parts[0].strip().upper(), parts[-1].strip()))
    return result


def _git_show_text(repo_root: Path, ref_name: str, rel_path: str) -> str:
    try:
        return _run_git(repo_root, ["show", f"{ref_name}:{rel_path}"])
    except Exception:
        return ""


def _git_object_oid(repo_root: Path, ref_name: str, rel_path: str, *, cwd: Path | None = None) -> str:
    rel_norm = str(rel_path or "").strip().strip("/")
    if not rel_norm:
        return ""
    try:
        return str(_run_git(repo_root, ["rev-parse", f"{ref_name}:{rel_norm}"], cwd=cwd)).strip()
    except Exception:
        return ""


def _build_branch_file_revision(repo_root: Path, ref_name: str, rel_path: str, *, cwd: Path | None = None) -> dict[str, str]:
    path_norm = str(rel_path or "").strip().strip("/")
    return {
        "type": "file",
        "path": path_norm,
        "oid": _git_object_oid(repo_root, ref_name, path_norm, cwd=cwd),
    }


def _build_branch_gp_revision(repo_root: Path, ref_name: str, object_rel: Path, *, cwd: Path | None = None) -> dict[str, Any]:
    files = [
        "meta_data_file.yaml",
        "sql_query_recreate_init.sql",
        "sql_query_insert_init.sql",
        "sql_query_truncate.sql",
    ]
    mapping = {
        file_name: _git_object_oid(repo_root, ref_name, (object_rel / file_name).as_posix(), cwd=cwd)
        for file_name in files
    }
    return {
        "type": "gp_bundle",
        "path": object_rel.as_posix(),
        "files": mapping,
    }


def _assert_branch_file_revision_matches(
    repo_root: Path,
    ref_name: str,
    rel_path: str,
    expected_revision: dict[str, Any] | None,
    *,
    cwd: Path | None = None,
) -> None:
    if not expected_revision:
        return
    actual_revision = _build_branch_file_revision(repo_root, ref_name, rel_path, cwd=cwd)
    if (
        str(expected_revision.get("path") or "").strip().strip("/") != actual_revision["path"]
        or str(expected_revision.get("oid") or "") != actual_revision["oid"]
    ):
        raise BranchRevisionConflictError(
            f"Файл `{actual_revision['path']}` изменился в ветке после открытия. Обновите его и повторите сохранение."
        )


def _assert_branch_gp_revision_matches(
    repo_root: Path,
    ref_name: str,
    object_rel: Path,
    expected_revision: dict[str, Any] | None,
    *,
    cwd: Path | None = None,
) -> None:
    if not expected_revision:
        return
    actual_revision = _build_branch_gp_revision(repo_root, ref_name, object_rel, cwd=cwd)
    expected_path = str(expected_revision.get("path") or "").strip().strip("/")
    actual_path = actual_revision["path"]
    expected_files = expected_revision.get("files") or {}
    actual_files = actual_revision["files"]
    if expected_path != actual_path or {
        str(key): str(value or "")
        for key, value in expected_files.items()
    } != actual_files:
        raise BranchRevisionConflictError(
            f"Объект `{actual_path}` изменился в ветке после открытия. Обновите его и повторите сохранение."
        )


def _git_list_tree_files(repo_root: Path, ref_name: str, rel_root: str) -> list[str]:
    args = ["ls-tree", "-r", "--name-only", ref_name]
    rel_root_norm = str(rel_root or "").strip().strip("/")
    if rel_root_norm:
        args.extend(["--", rel_root_norm])
    output = _run_git(repo_root, args)
    return [line.strip() for line in output.splitlines() if line.strip()]


def _git_path_exists(repo_root: Path, ref_name: str, rel_path: str) -> bool:
    return str(rel_path or "").strip() in set(_git_list_tree_files(repo_root, ref_name, rel_path))


def _entity_root_parts(entity_git_root_value: str) -> tuple[str, ...]:
    return tuple(part for part in Path(entity_git_root_value).as_posix().split("/") if part)


def _click_root_parts(click_git_root_value: str) -> tuple[str, ...]:
    return tuple(part for part in Path(click_git_root_value).as_posix().split("/") if part)


def _build_branch_catalog(
    *,
    git_repo_root: Path,
    entity_git_root_value: str,
    click_git_root_value: str,
    workspace_root_value: str,
    workspace_owner: str,
    branch_name: str,
    base_branch: str,
) -> dict[str, Any]:
    branch_ref = _resolve_origin_branch_ref(git_repo_root, branch_name)
    base_ref = _resolve_origin_branch_ref(git_repo_root, base_branch)
    diff_output = _run_git(
        git_repo_root,
        ["diff", "--name-status", f"{base_ref}...{branch_ref}"],
    )
    entity_root_parts = _entity_root_parts(entity_git_root_value)
    click_root_parts = _click_root_parts(click_git_root_value)
    gp_map: dict[str, dict[str, Any]] = {}
    click_map: dict[str, dict[str, Any]] = {}
    for status, raw_path in _parse_name_status(diff_output):
        path_parts = tuple(part for part in Path(raw_path).as_posix().split("/") if part)
        if entity_root_parts and path_parts[: len(entity_root_parts)] == entity_root_parts:
            rel = path_parts[len(entity_root_parts):]
            if len(rel) >= 4:
                entity_name, schema_name, table_name = rel[0], rel[1], rel[2]
                object_key = f"{entity_name}/{schema_name}/{table_name}"
                item = gp_map.setdefault(
                    object_key,
                    {
                        "object_key": object_key,
                        "entity_name": entity_name,
                        "schema_name": schema_name,
                        "table_name": table_name,
                        "changed_files": [],
                        "statuses": set(),
                    },
                )
                item["changed_files"].append("/".join(rel[3:]))
                item["statuses"].add(status[:1])
            continue
        if click_root_parts and path_parts[: len(click_root_parts)] == click_root_parts:
            rel = path_parts[len(click_root_parts):]
            if len(rel) >= 2:
                schema_name = rel[0]
                file_name = "/".join(rel[1:])
                object_key = f"{schema_name}/{file_name}"
                item = click_map.setdefault(
                    object_key,
                    {
                        "object_key": object_key,
                        "schema_name": schema_name,
                        "file_name": file_name,
                        "file_path": raw_path,
                        "object_kind": "view" if schema_name == "dm_view" else "table",
                        "statuses": set(),
                    },
                )
                item["statuses"].add(status[:1])
    gp_items = []
    for item in gp_map.values():
        status_marks = item.pop("statuses", set())
        item["changed_files"] = sorted(set(item["changed_files"]))
        item["change_type"] = "new" if "A" in status_marks else "deleted" if status_marks == {"D"} else "modified"
        gp_items.append(item)
    click_items = []
    for item in click_map.values():
        status_marks = item.pop("statuses", set())
        item["change_type"] = "new" if "A" in status_marks else "deleted" if status_marks == {"D"} else "modified"
        click_items.append(item)
    return {
        "branch_name": re.sub(r"^origin/", "", branch_ref),
        "base_branch": re.sub(r"^origin/", "", base_ref),
        "gp_objects": sorted(gp_items, key=lambda row: (row["entity_name"], row["schema_name"], row["table_name"])),
        "click_objects": sorted(click_items, key=lambda row: (row["schema_name"], row["file_name"])),
        "workspace_path": "",
    }


def build_meta_workspace_branch_tree(
    *,
    git_repo_value: str,
    entity_git_root_value: str,
    click_git_root_value: str,
    workspace_root_value: str,
    workspace_owner: str,
    branch_name: str,
    base_branch: str,
) -> dict[str, Any]:
    if not git_repo_value:
        raise ValueError("Не настроен ENTITY_META_GIT_REPO")
    git_repo_root = Path(git_repo_value).resolve()
    branch_ref, worktree_dir = _ensure_branch_workspace(
        git_repo_root=git_repo_root,
        workspace_root_value=workspace_root_value,
        workspace_owner=workspace_owner,
        branch_name=branch_name,
        base_branch=base_branch,
    )
    catalog = _build_branch_catalog(
        git_repo_root=git_repo_root,
        entity_git_root_value=entity_git_root_value,
        click_git_root_value=click_git_root_value,
        workspace_root_value=workspace_root_value,
        workspace_owner=workspace_owner,
        branch_name=branch_name,
        base_branch=base_branch,
    )
    changed_paths = {
        item
        for _status, item in _parse_name_status(
            _run_git(
                git_repo_root,
                [
                    "diff",
                    "--name-status",
                    f"{_resolve_origin_branch_ref(git_repo_root, base_branch)}...{_resolve_origin_branch_ref(git_repo_root, branch_name)}",
                ],
            )
        )
    }

    gp_tree_map: dict[str, dict[str, dict[str, list[dict[str, Any]]]]] = {}
    gp_root = (worktree_dir / entity_git_root_value).resolve()
    if gp_root.exists():
        for file_path in gp_root.rglob("*"):
            if not file_path.is_file():
                continue
            raw_path = file_path.relative_to(worktree_dir).as_posix()
            path_parts = tuple(part for part in Path(raw_path).as_posix().split("/") if part)
            root_parts = _entity_root_parts(entity_git_root_value)
            if path_parts[: len(root_parts)] != root_parts:
                continue
            rel = path_parts[len(root_parts):]
            if len(rel) < 4:
                continue
            entity_name, schema_name, table_name = rel[0], rel[1], rel[2]
            file_name = "/".join(rel[3:])
            gp_tree_map.setdefault(entity_name, {}).setdefault(schema_name, {}).setdefault(table_name, []).append(
                {
                    "file_name": file_name,
                    "file_path": raw_path,
                    "changed": raw_path in changed_paths,
                }
            )

    gp_entities = []
    for entity_name, schema_map in sorted(gp_tree_map.items(), key=lambda item: item[0].lower()):
        schemas = []
        for schema_name, table_map in sorted(schema_map.items(), key=lambda item: item[0].lower()):
            tables = []
            for table_name, files in sorted(table_map.items(), key=lambda item: item[0].lower()):
                files_sorted = sorted(files, key=lambda item: item["file_name"].lower())
                tables.append(
                    {
                        "table_name": table_name,
                        "changed": any(item["changed"] for item in files_sorted),
                        "files": files_sorted,
                    }
                )
            schemas.append({"schema_name": schema_name, "tables": tables})
        gp_entities.append({"entity_name": entity_name, "schemas": schemas})

    click_tree_map: dict[str, list[dict[str, Any]]] = {}
    click_root = (worktree_dir / click_git_root_value).resolve()
    if click_root.exists():
        for file_path in click_root.rglob("*"):
            if not file_path.is_file():
                continue
            raw_path = file_path.relative_to(worktree_dir).as_posix()
            path_parts = tuple(part for part in Path(raw_path).as_posix().split("/") if part)
            root_parts = _click_root_parts(click_git_root_value)
            if path_parts[: len(root_parts)] != root_parts:
                continue
            rel = path_parts[len(root_parts):]
            if len(rel) < 2:
                continue
            schema_name = rel[0]
            file_name = "/".join(rel[1:])
            click_tree_map.setdefault(schema_name, []).append(
                {
                    "file_name": file_name,
                    "file_path": raw_path,
                    "changed": raw_path in changed_paths,
                }
            )

    click_schemas = [
        {
            "schema_name": schema_name,
            "files": sorted(files, key=lambda item: item["file_name"].lower()),
        }
        for schema_name, files in sorted(click_tree_map.items(), key=lambda item: item[0].lower())
    ]

    return {
        "branch_name": re.sub(r"^origin/", "", branch_ref),
        "base_branch": catalog["base_branch"],
        "gp_entities": gp_entities,
        "click_schemas": click_schemas,
        "workspace_path": str(worktree_dir),
    }


def read_meta_workspace_branch_file(
    *,
    git_repo_value: str,
    workspace_root_value: str,
    workspace_owner: str,
    branch_name: str,
    base_branch: str,
    file_path: str,
) -> dict[str, Any]:
    if not git_repo_value:
        raise ValueError("Не настроен ENTITY_META_GIT_REPO")
    path_norm = str(file_path or "").strip().strip("/")
    if not path_norm:
        raise ValueError("Не указан путь к файлу")
    git_repo_root = Path(git_repo_value).resolve()
    branch_ref, worktree_dir = _ensure_branch_workspace(
        git_repo_root=git_repo_root,
        workspace_root_value=workspace_root_value,
        workspace_owner=workspace_owner,
        branch_name=branch_name,
        base_branch=base_branch,
    )
    target_path = (worktree_dir / path_norm).resolve()
    if not str(target_path).startswith(str(worktree_dir.resolve())):
        raise ValueError("Некорректный путь файла")
    if not target_path.exists():
        raise ValueError(f"Файл `{path_norm}` не найден в ветке `{branch_name}`")
    content = target_path.read_text(encoding="utf-8")
    return {
        "branch_name": re.sub(r"^origin/", "", branch_ref),
        "file_path": path_norm,
        "content": content,
        "revision": _build_branch_file_revision(git_repo_root, "HEAD", path_norm, cwd=worktree_dir),
        "workspace_path": str(worktree_dir),
    }


def read_meta_workspace_branch_gp_bundle(
    *,
    git_repo_value: str,
    entity_git_root_value: str,
    workspace_root_value: str,
    workspace_owner: str,
    branch_name: str,
    base_branch: str,
    entity_name: str,
    schema_name: str,
    table_name: str,
) -> dict[str, Any]:
    if not git_repo_value:
        raise ValueError("Не настроен ENTITY_META_GIT_REPO")
    git_repo_root = Path(git_repo_value).resolve()
    branch_ref, worktree_dir = _ensure_branch_workspace(
        git_repo_root=git_repo_root,
        workspace_root_value=workspace_root_value,
        workspace_owner=workspace_owner,
        branch_name=branch_name,
        base_branch=base_branch,
    )
    object_dir, object_rel = _resolve_gp_object_dir(
        worktree_dir=worktree_dir,
        entity_git_root_value=entity_git_root_value,
        entity_name=entity_name,
        schema_name=schema_name,
        table_name=table_name,
    )
    if not str(object_dir).startswith(str(worktree_dir.resolve())):
        raise ValueError("Некорректный путь объекта")
    yaml_path = object_dir / "meta_data_file.yaml"
    if not yaml_path.exists():
        raise MetaWorkspaceObjectNotFoundError(
            f"Объект `{entity_name}/{schema_name}/{table_name}` не найден в ветке `{branch_name}`"
        )
    yaml_content = yaml_path.read_text(encoding="utf-8")
    payload = _load_yaml_text(yaml_content)
    recreate_sql, recreate_sql_source = _read_branch_gp_sql_from_yaml(
        worktree_dir=worktree_dir,
        object_dir=object_dir,
        yaml_payload=payload,
        yaml_field="sql_query_recreate_init",
        fallback_file_name="sql_query_recreate_init.sql",
    )
    insert_sql, insert_sql_source = _read_branch_gp_sql_from_yaml(
        worktree_dir=worktree_dir,
        object_dir=object_dir,
        yaml_payload=payload,
        yaml_field="sql_query_insert_init",
        fallback_file_name="sql_query_insert_init.sql",
    )
    truncate_sql, truncate_sql_source = _read_branch_gp_sql_from_yaml(
        worktree_dir=worktree_dir,
        object_dir=object_dir,
        yaml_payload=payload,
        yaml_field="sql_query_truncate",
        fallback_file_name="sql_query_truncate.sql",
    )
    return {
        "branch_name": re.sub(r"^origin/", "", branch_ref),
        "entity_name": entity_name,
        "schema_name": schema_name,
        "table_name": table_name,
        "object_key": f"{entity_name}/{schema_name}/{table_name}",
        "yaml_content": yaml_content,
        "key_attributes": payload.get("key_attributes") if isinstance(payload.get("key_attributes"), list) else [],
        "recreate_sql": recreate_sql,
        "insert_sql": insert_sql,
        "truncate_sql": truncate_sql,
        "sql_sources": {
            "recreate_sql": recreate_sql_source,
            "insert_sql": insert_sql_source,
            "truncate_sql": truncate_sql_source,
        },
        "revision": _build_branch_gp_revision(git_repo_root, "HEAD", object_rel, cwd=worktree_dir),
        "source": "branch",
        "exists": True,
        "path": object_rel.as_posix(),
        "workspace_path": str(worktree_dir),
    }


def save_meta_workspace_branch_file(
    *,
    git_repo_value: str,
    workspace_root_value: str,
    workspace_owner: str,
    branch_name: str,
    base_branch: str,
    file_path: str,
    content: str,
    task_id: str,
    author: str,
    expected_revision: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if not git_repo_value:
        raise ValueError("Не настроен ENTITY_META_GIT_REPO")
    branch_name_norm = str(branch_name or "").strip()
    if not branch_name_norm:
        raise ValueError("Укажите ветку")
    base_branch_norm = str(base_branch or "").strip() or "main"
    file_path_norm = str(file_path or "").strip().strip("/")
    if not file_path_norm:
        raise ValueError("Не указан путь к файлу")

    git_repo_root = Path(git_repo_value).resolve()
    branch_ref, worktree_dir = _ensure_branch_workspace(
        git_repo_root=git_repo_root,
        workspace_root_value=workspace_root_value,
        workspace_owner=workspace_owner,
        branch_name=branch_name_norm,
        base_branch=base_branch_norm,
        author=author,
    )
    committed = False

    def _save_file():
        nonlocal committed
        _assert_branch_file_revision_matches(git_repo_root, "HEAD", file_path_norm, expected_revision, cwd=worktree_dir)

        target_path = (worktree_dir / file_path_norm).resolve()
        if not str(target_path).startswith(str(worktree_dir.resolve())):
            raise ValueError("Некорректный путь файла")
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_text(str(content or ""), encoding="utf-8")

        status_output = _run_workspace_git(git_repo_root, ["status", "--porcelain", "--", file_path_norm], cwd=worktree_dir)
        if status_output:
            _run_workspace_git(git_repo_root, ["add", "--", file_path_norm], cwd=worktree_dir)
            task_id_norm = str(task_id or "").strip().upper()
            commit_prefix = task_id_norm if task_id_norm else branch_name_norm
            _run_workspace_git(git_repo_root, ["commit", "-m", f"{commit_prefix}: update {Path(file_path_norm).name}"], cwd=worktree_dir)
            committed = True

        _run_workspace_git(git_repo_root, ["push", "origin", f"HEAD:{_push_branch_ref(branch_ref)}"], cwd=worktree_dir)

    _with_workspace_lock(worktree_dir, _save_file)
    return {
        "branch_name": branch_name_norm,
        "base_branch": base_branch_norm,
        "file_path": file_path_norm,
        "committed": committed,
        "revision": _build_branch_file_revision(git_repo_root, "HEAD", file_path_norm, cwd=worktree_dir),
        "workspace_path": str(worktree_dir),
    }


def _find_gp_object_dir_by_fqn(
    *,
    worktree_dir: Path,
    entity_git_root_value: str,
    schema_name: str,
    table_name: str,
    entity_name: str | None = None,
) -> Path:
    root_rel = Path(str(entity_git_root_value or "").strip().strip("/"))
    if root_rel.is_absolute() or not root_rel.parts or ".." in root_rel.parts:
        raise ValueError("Некорректный корневой путь GP metadata")
    metadata_root = (worktree_dir / root_rel).resolve()
    worktree_root = worktree_dir.resolve()
    if metadata_root != worktree_root and worktree_root not in metadata_root.parents:
        raise ValueError("Некорректный корневой путь GP metadata")
    schema_norm = str(schema_name or "").strip().lower()
    table_norm = str(table_name or "").strip().lower()
    matches: list[Path] = []
    if metadata_root.exists():
        # The ETL repository contains both layouts used over its lifetime:
        #   <root>/<entity>/<schema>/<table>/meta_data_file.yaml
        #   <root>/<schema>/<table>/meta_data_file.yaml
        # Do not infer identity from path depth.  The YAML fields are the
        # authoritative identity and allow deletion to work for both layouts.
        for yaml_path in metadata_root.rglob("meta_data_file.yaml"):
            if not yaml_path.is_file():
                continue
            try:
                payload = yaml.safe_load(yaml_path.read_text(encoding="utf-8")) or {}
            except Exception:
                continue
            if not isinstance(payload, dict):
                continue
            payload_schema = str(payload.get("table_schema") or "").strip().strip('"').lower()
            payload_table = str(payload.get("table_name") or "").strip().strip('"').lower()
            entity_matches=entity_name is None or str(payload.get('entity_name') or '').strip().casefold()==entity_name.strip().casefold()
            if payload_schema == schema_norm and payload_table == table_norm and entity_matches:
                matches.append(yaml_path.parent)
    if not matches:
        raise MetaWorkspaceObjectNotFoundError(f"Объект `{schema_name}.{table_name}` не найден в основном ETL-каталоге")
    if len(matches) > 1:
        variants = ", ".join(str(path.relative_to(metadata_root)) for path in matches)
        raise ValueError(f"Объект `{schema_name}.{table_name}` найден в нескольких сущностях: {variants}")
    return matches[0]


def delete_meta_workspace_branch_gp_object(
    *,
    git_repo_value: str,
    entity_git_root_value: str,
    workspace_root_value: str,
    workspace_owner: str,
    branch_name: str,
    base_branch: str,
    schema_name: str,
    table_name: str,
    task_id: str,
    author: str,
) -> dict[str, Any]:
    if not git_repo_value:
        raise ValueError("Не настроен ENTITY_META_GIT_REPO")
    branch_name_norm = str(branch_name or "").strip()
    if not branch_name_norm:
        raise ValueError("Укажите ветку")
    schema_name_norm = str(schema_name or "").strip()
    table_name_norm = str(table_name or "").strip()
    if not schema_name_norm or not table_name_norm:
        raise ValueError("Не указаны схема или таблица для удаления")

    git_repo_root = Path(git_repo_value).resolve()
    branch_ref, worktree_dir = _ensure_branch_workspace(
        git_repo_root=git_repo_root,
        workspace_root_value=workspace_root_value,
        workspace_owner=workspace_owner,
        branch_name=branch_name_norm,
        base_branch=str(base_branch or "").strip() or "main",
        author=author,
    )
    result: dict[str, Any] = {}

    def _delete_object():
        object_dir = _find_gp_object_dir_by_fqn(
            worktree_dir=worktree_dir,
            entity_git_root_value=entity_git_root_value,
            schema_name=schema_name_norm,
            table_name=table_name_norm,
        )
        object_rel = object_dir.relative_to(worktree_dir.resolve())
        try:
            object_payload = yaml.safe_load((object_dir / "meta_data_file.yaml").read_text(encoding="utf-8")) or {}
        except Exception:
            object_payload = {}
        changed_files = sorted(
            path.relative_to(worktree_dir.resolve()).as_posix()
            for path in object_dir.rglob("*")
            if path.is_file()
        )
        _run_workspace_git(git_repo_root, ["rm", "-r", "--", object_rel.as_posix()], cwd=worktree_dir)
        task_id_norm = str(task_id or "").strip().upper()
        commit_prefix = task_id_norm if task_id_norm else branch_name_norm
        _run_workspace_git(
            git_repo_root,
            ["commit", "-m", f"{commit_prefix}: delete {schema_name_norm}.{table_name_norm}"],
            cwd=worktree_dir,
        )
        _run_workspace_git(git_repo_root, ["push", "origin", f"HEAD:{_push_branch_ref(branch_ref)}"], cwd=worktree_dir)
        result.update(
            {
                "branch_name": branch_name_norm,
                "base_branch": str(base_branch or "").strip() or "main",
                "entity_name": str((object_payload or {}).get("entity_name") or "").strip() or None,
                "schema_name": schema_name_norm,
                "table_name": table_name_norm,
                "object_key": "/".join(object_rel.parts[-3:]),
                "path": object_rel.as_posix(),
                "changed_files": changed_files,
                "committed": True,
                "action": "delete",
                "workspace_path": str(worktree_dir),
            }
        )

    _with_workspace_lock(worktree_dir, _delete_object)
    return result


def _move_gp_object_directory(*, worktree_dir, entity_git_root_value, schema_name, table_name,
                              source_entity, destination, yaml_content, source_yaml_snapshot=None):
    root=worktree_dir.resolve();destination=destination.resolve()
    if root not in destination.parents:raise ValueError('Некорректный путь переноса')
    try:
        source=_find_gp_object_dir_by_fqn(worktree_dir=root,entity_git_root_value=entity_git_root_value,
            schema_name=schema_name,table_name=table_name,entity_name=source_entity)
    except MetaWorkspaceObjectNotFoundError:
        # A push can succeed before its response is lost. Resume only the same moved identity.
        existing=yaml.safe_load((destination/'meta_data_file.yaml').read_text(encoding='utf-8')) if (destination/'meta_data_file.yaml').is_file() else {}
        requested=yaml.safe_load(yaml_content) or {}
        if existing and all(existing.get(key)==requested.get(key) for key in ('table_id','entity_name','table_schema','table_name')):return []
        raise
    if source.resolve()==destination:raise ValueError('Исходный и целевой каталоги совпадают')
    if destination.exists():raise ValueError('Целевой каталог объекта уже существует: '+destination.relative_to(root).as_posix())
    if any(path.is_symlink() for path in source.rglob('*')):raise ValueError('Перенос объекта с символическими ссылками не поддерживается')
    current=(source/'meta_data_file.yaml').read_text(encoding='utf-8')
    if source_yaml_snapshot is not None and current!=source_yaml_snapshot:
        raise BranchRevisionConflictError('Исходный YAML изменился после проверки. Обновите review перед переносом')
    old=source.relative_to(root).as_posix();new=destination.relative_to(root).as_posix()
    updates={}
    metadata_root=(root/entity_git_root_value).resolve()
    for path in metadata_root.rglob('*'):
        if not path.is_file() or path.is_symlink():continue
        if path.suffix.lower() not in {'.yaml','.yml','.sql'}:continue
        if path.suffix.lower()=='.sql' and source not in path.parents:continue
        content=path.read_text(encoding='utf-8')
        rewritten=content.replace(old+'/',new+'/')
        if rewritten!=content:updates[path]=rewritten
    changed=[]
    for path in source.rglob('*'):
        if path.is_file():
            changed.extend([path.relative_to(root).as_posix(),(destination/path.relative_to(source)).relative_to(root).as_posix()])
    destination.parent.mkdir(parents=True,exist_ok=True)
    shutil.move(str(source),str(destination))
    for path,content in updates.items():
        actual=destination/path.relative_to(source) if source in path.parents else path
        actual.write_text(content,encoding='utf-8');changed.append(actual.relative_to(root).as_posix())
    return sorted(set(changed))


def save_meta_workspace_branch_gp_bundle(
    *,
    git_repo_value: str,
    entity_git_root_value: str,
    workspace_root_value: str,
    workspace_owner: str,
    branch_name: str,
    base_branch: str,
    entity_name: str,
    schema_name: str,
    table_name: str,
    yaml_content: str,
    recreate_sql: str,
    insert_sql: str,
    truncate_sql: str,
    replica_yaml_contents: dict[str, str] | None = None,
    task_id: str,
    author: str,
    expected_revision: dict[str, Any] | None = None,
    move_from_entity: str | None = None,
    source_yaml_snapshot: str | None = None,
    script_kinds: list[str] | None = None,
) -> dict[str, Any]:
    if not git_repo_value:
        raise ValueError("Не настроен ENTITY_META_GIT_REPO")
    branch_name_norm = str(branch_name or "").strip()
    if not branch_name_norm:
        raise ValueError("Укажите ветку")
    base_branch_norm = str(base_branch or "").strip() or "main"
    entity_name_norm = str(entity_name or "").strip()
    schema_name_norm = str(schema_name or "").strip()
    table_name_norm = str(table_name or "").strip()
    if not entity_name_norm or not schema_name_norm or not table_name_norm:
        raise ValueError("Укажите сущность, схему и таблицу")

    git_repo_root = Path(git_repo_value).resolve()
    table_directory = _object_directory_name(table_name_norm)
    if not table_directory:raise ValueError('Невозможно сформировать безопасный каталог таблицы')
    object_rel = Path(entity_git_root_value) / entity_name_norm / schema_name_norm / table_directory
    branch_ref, worktree_dir = _ensure_branch_workspace(
        git_repo_root=git_repo_root,
        workspace_root_value=workspace_root_value,
        workspace_owner=workspace_owner,
        branch_name=branch_name_norm,
        base_branch=base_branch_norm,
        author=author,
    )
    committed = False
    extra_move_paths=[]
    written_names=[]

    def _save_bundle():
        nonlocal committed
        _assert_branch_gp_revision_matches(git_repo_root, "HEAD", object_rel, expected_revision, cwd=worktree_dir)

        object_dir = (worktree_dir / object_rel).resolve()
        if worktree_dir.resolve() not in object_dir.parents:
            raise ValueError("Некорректный путь объекта")
        if move_from_entity:
            extra_move_paths.extend(_move_gp_object_directory(worktree_dir=worktree_dir,
                entity_git_root_value=entity_git_root_value,schema_name=schema_name_norm,table_name=table_name_norm,
                source_entity=move_from_entity,destination=object_dir,yaml_content=yaml_content,source_yaml_snapshot=source_yaml_snapshot))
        object_dir.mkdir(parents=True, exist_ok=True)

        files_to_write = {
            "meta_data_file.yaml": str(yaml_content or ""),
            "sql_query_recreate_init.sql": str(recreate_sql or ""),
            "sql_query_insert_init.sql": str(insert_sql or ""),
            "sql_query_truncate.sql": str(truncate_sql or ""),
        }
        if script_kinds is not None:
            allowed={'meta_data_file.yaml',*[{'recreate_sql':'sql_query_recreate_init.sql','insert_sql':'sql_query_insert_init.sql','truncate_sql':'sql_query_truncate.sql'}[kind] for kind in script_kinds]}
            files_to_write={name:content for name,content in files_to_write.items() if name in allowed}
        written_names.extend(files_to_write)
        for file_name, content in files_to_write.items():
            target_path = object_dir / file_name
            target_path.write_text(content, encoding="utf-8")

        for replica_entity_name, replica_yaml in (replica_yaml_contents or {}).items():
            replica_entity_name_norm = str(replica_entity_name or "").strip()
            if not replica_entity_name_norm or replica_entity_name_norm.lower() == entity_name_norm.lower():
                continue
            replica_yaml_path = (
                worktree_dir / Path(entity_git_root_value) / replica_entity_name_norm
                / schema_name_norm / table_directory / "meta_data_file.yaml"
            ).resolve()
            if not str(replica_yaml_path).startswith(str(worktree_dir.resolve())):
                raise ValueError("Некорректный путь YAML реплики")
            replica_yaml_path.parent.mkdir(parents=True, exist_ok=True)
            replica_yaml_path.write_text(str(replica_yaml or ""), encoding="utf-8")

        replica_rels = [
            Path(entity_git_root_value) / str(replica_entity_name).strip() / schema_name_norm / table_directory / "meta_data_file.yaml"
            for replica_entity_name in (replica_yaml_contents or {})
            if str(replica_entity_name or "").strip()
            and str(replica_entity_name).strip().lower() != entity_name_norm.lower()
        ]
        paths_to_stage = [object_rel, *replica_rels,*(Path(path) for path in extra_move_paths)]
        status_output = _run_workspace_git(
            git_repo_root,
            ["status", "--porcelain", "--", *(path.as_posix() for path in paths_to_stage)],
            cwd=worktree_dir,
        )
        if status_output:
            _run_workspace_git(
                git_repo_root,
                ["add", "--", *(path.as_posix() for path in paths_to_stage)],
                cwd=worktree_dir,
            )
            task_id_norm = str(task_id or "").strip().upper()
            commit_prefix = task_id_norm if task_id_norm else branch_name_norm
            _run_workspace_git(
                git_repo_root,
                ["commit", "-m", f"{commit_prefix}: update {entity_name_norm}/{schema_name_norm}/{table_name_norm}"],
                cwd=worktree_dir,
            )
            committed = True

        _run_workspace_git(git_repo_root, ["push", "origin", f"HEAD:{_push_branch_ref(branch_ref)}"], cwd=worktree_dir)

    _with_workspace_lock(worktree_dir, _save_bundle)
    return {
        "branch_name": branch_name_norm,
        "base_branch": base_branch_norm,
        "object_key": f"{entity_name_norm}/{schema_name_norm}/{table_name_norm}",
        "path": object_rel.as_posix(),
        "changed_files": sorted(set([
            *[(object_rel/name).as_posix() for name in written_names],
            *extra_move_paths,
            *[
                (Path(entity_git_root_value) / str(replica_entity_name).strip() / schema_name_norm / table_name_norm / "meta_data_file.yaml").as_posix()
                for replica_entity_name in (replica_yaml_contents or {})
                if str(replica_entity_name or "").strip()
                and str(replica_entity_name).strip().lower() != entity_name_norm.lower()
            ],
        ])),
        "committed": committed,
        "revision": _build_branch_gp_revision(git_repo_root, "HEAD", object_rel, cwd=worktree_dir),
        "workspace_path": str(worktree_dir),
    }


def save_meta_workspace_branch_gp_depends_batch(
    *,
    git_repo_value: str,
    entity_git_root_value: str,
    workspace_root_value: str,
    workspace_owner: str,
    branch_name: str,
    base_branch: str,
    items: list[dict[str, Any]],
    task_id: str,
    author: str,
) -> dict[str, Any]:
    """Save inferred ``depends_on`` YAML updates in one explicit Git action."""
    if not git_repo_value:
        raise ValueError("Не настроен ENTITY_META_GIT_REPO")
    if not items:
        raise ValueError("Нет зависимостей для сохранения")
    branch_name_norm = str(branch_name or "").strip()
    if not branch_name_norm:
        raise ValueError("Укажите ветку")
    base_branch_norm = str(base_branch or "").strip() or "main"
    git_repo_root = Path(git_repo_value).resolve()
    branch_ref, worktree_dir = _ensure_branch_workspace(
        git_repo_root=git_repo_root,
        workspace_root_value=workspace_root_value,
        workspace_owner=workspace_owner,
        branch_name=branch_name_norm,
        base_branch=base_branch_norm,
        author=author,
    )
    changed_paths: list[str] = []

    def _save_batch():
        seen: set[str] = set()
        for item in items:
            entity_name = str(item.get("entity_name") or "").strip()
            schema_name = str(item.get("schema_name") or "").strip()
            table_name = str(item.get("table_name") or "").strip()
            yaml_content = str(item.get("yaml_content") or "")
            if not entity_name or not schema_name or not table_name or not yaml_content:
                raise ValueError("Для каждого объекта укажите сущность, схему, таблицу и YAML")
            table_directory = _object_directory_name(table_name) or table_name.strip().strip("/")
            object_rel = Path(entity_git_root_value) / entity_name / schema_name / table_directory
            yaml_rel = object_rel / "meta_data_file.yaml"
            yaml_rel_text = yaml_rel.as_posix()
            if yaml_rel_text in seen:
                raise ValueError(f"Объект `{entity_name}/{schema_name}/{table_name}` передан повторно")
            seen.add(yaml_rel_text)
            _assert_branch_gp_revision_matches(
                git_repo_root, "HEAD", object_rel, item.get("expected_revision"), cwd=worktree_dir
            )
            target_path = (worktree_dir / yaml_rel).resolve()
            if not str(target_path).startswith(str(worktree_dir.resolve())):
                raise ValueError("Некорректный путь объекта")
            target_path.parent.mkdir(parents=True, exist_ok=True)
            if not target_path.exists() or target_path.read_text(encoding="utf-8") != yaml_content:
                target_path.write_text(yaml_content, encoding="utf-8")
                changed_paths.append(yaml_rel_text)

        if changed_paths:
            _run_workspace_git(git_repo_root, ["add", "--", *changed_paths], cwd=worktree_dir)
            task_id_norm = str(task_id or "").strip().upper()
            commit_prefix = task_id_norm if task_id_norm else branch_name_norm
            _run_workspace_git(
                git_repo_root,
                ["commit", "-m", f"{commit_prefix}: update depends_on for {len(changed_paths)} objects"],
                cwd=worktree_dir,
            )
        _run_workspace_git(git_repo_root, ["push", "origin", f"HEAD:{_push_branch_ref(branch_ref)}"], cwd=worktree_dir)

    _with_workspace_lock(worktree_dir, _save_batch)
    return {
        "branch_name": branch_name_norm,
        "base_branch": base_branch_norm,
        "committed": bool(changed_paths),
        "changed_paths": sorted(changed_paths),
        "workspace_path": str(worktree_dir),
    }


def validate_meta_workspace_branch(
    *,
    engine,
    base_dir: Path,
    git_repo_value: str,
    entity_git_root_value: str,
    click_git_root_value: str,
    workspace_root_value: str,
    workspace_owner: str,
    prod_root_value: str,
    dev_root_value: str,
    branch_name: str,
    base_branch: str,
    dev_database_url: str,
) -> dict[str, Any]:
    if not git_repo_value:
        raise ValueError("Не настроен ENTITY_META_GIT_REPO")
    git_repo_root = Path(git_repo_value).resolve()
    _fetch_prune_origin(git_repo_root)
    catalog = _build_branch_catalog(
        git_repo_root=git_repo_root,
        entity_git_root_value=entity_git_root_value,
        click_git_root_value=click_git_root_value,
        workspace_root_value=workspace_root_value,
        workspace_owner=workspace_owner,
        branch_name=branch_name,
        base_branch=base_branch,
    )
    branch_ref, worktree_dir = _ensure_branch_workspace(
        git_repo_root=git_repo_root,
        workspace_root_value=workspace_root_value,
        workspace_owner=workspace_owner,
        branch_name=branch_name,
        base_branch=base_branch,
    )
    gp_results: list[dict[str, Any]] = []
    click_results: list[dict[str, Any]] = []

    for item in catalog.get("gp_objects", []):
        if item.get("change_type") == "deleted":
            gp_results.append(
                {
                    **item,
                    "valid": True,
                    "skipped": True,
                    "errors": [],
                    "warnings": ["Объект удалён в ветке, проверка содержимого пропущена"],
                    "checks": [],
                }
            )
            continue
        table_directory = _object_directory_name(item["table_name"]) or str(item["table_name"]).strip().strip("/")
        object_rel = Path(entity_git_root_value) / item["entity_name"] / item["schema_name"] / table_directory
        object_dir = worktree_dir / object_rel
        yaml_content = (object_dir / "meta_data_file.yaml").read_text(encoding="utf-8") if (object_dir / "meta_data_file.yaml").exists() else ""
        yaml_payload = _load_yaml_text(yaml_content)
        recreate_sql, recreate_sql_source = _read_branch_gp_sql_from_yaml(
            worktree_dir=worktree_dir,
            object_dir=object_dir,
            yaml_payload=yaml_payload,
            yaml_field="sql_query_recreate_init",
            fallback_file_name="sql_query_recreate_init.sql",
        )
        insert_sql, insert_sql_source = _read_branch_gp_sql_from_yaml(
            worktree_dir=worktree_dir,
            object_dir=object_dir,
            yaml_payload=yaml_payload,
            yaml_field="sql_query_insert_init",
            fallback_file_name="sql_query_insert_init.sql",
        )
        truncate_sql, truncate_sql_source = _read_branch_gp_sql_from_yaml(
            worktree_dir=worktree_dir,
            object_dir=object_dir,
            yaml_payload=yaml_payload,
            yaml_field="sql_query_truncate",
            fallback_file_name="sql_query_truncate.sql",
        )
        validation = validate_entity_dev_meta_bundle(
            engine=engine,
            base_dir=base_dir,
            prod_root_value=prod_root_value,
            dev_root_value=dev_root_value,
            entity_name=item["entity_name"],
            schema_name=item["schema_name"],
            table_name=item["table_name"],
            key_attributes=yaml_payload.get("key_attributes") if isinstance(yaml_payload.get("key_attributes"), list) else [],
            source_object_key=None,
            yaml_content=yaml_content,
            recreate_sql=recreate_sql,
            insert_sql=insert_sql,
            truncate_sql=truncate_sql,
            dev_database_url=dev_database_url,
        )
        validation["infos"] = [
            *(validation.get("infos") or []),
            f"SQL из ветки: insert `{insert_sql_source}`",
            f"SQL из ветки: recreate `{recreate_sql_source}`",
            f"SQL из ветки: truncate `{truncate_sql_source}`",
        ]
        gp_results.append(
            {
                **item,
                **validation,
                "revision": _build_branch_gp_revision(git_repo_root, "HEAD", object_rel, cwd=worktree_dir),
                "skipped": False,
            }
        )

    for item in catalog.get("click_objects", []):
        if item.get("change_type") == "deleted":
            click_results.append(
                {
                    **item,
                    "valid": True,
                    "skipped": True,
                    "errors": [],
                    "warnings": ["Файл удалён в ветке, проверка содержимого пропущена"],
                    "infos": [],
                }
            )
            continue
        click_path = worktree_dir / click_git_root_value / item["schema_name"] / item["file_name"]
        content = click_path.read_text(encoding="utf-8") if click_path.exists() else ""
        validation = validate_dev_meta_content(
            content=content,
            schema_name=item["schema_name"],
            dev_database_url=dev_database_url,
        )
        infos: list[str] = []
        if item.get("change_type") in {"modified", "renamed"}:
            rel_path = Path(click_git_root_value) / item["schema_name"] / item["file_name"]
            try:
                base_content = _run_git(
                    git_repo_root,
                    ["show", f"{base_branch}:{str(rel_path).replace(chr(92), '/')}"],
                    cwd=worktree_dir,
                )
            except Exception:
                base_content = ""
            if base_content:
                infos = _compare_click_meta_attributes(
                    _load_yaml_if_possible(base_content),
                    _load_yaml_if_possible(content),
                )
        click_results.append({**item, **validation, "infos": infos, "skipped": False})

    all_results = [*gp_results, *click_results]
    return {
        **catalog,
        "gp_results": gp_results,
        "click_results": click_results,
        "summary": {
            "total": len(all_results),
            "valid": sum(1 for item in all_results if item.get("valid")),
            "invalid": sum(1 for item in all_results if not item.get("valid")),
            "warnings": sum(len(item.get("warnings") or []) for item in all_results),
            "infos": sum(len(item.get("infos") or []) for item in all_results),
        },
    }


def _list_task_click_meta_files(*, engine, task_id: str) -> list[dict[str, str]]:
    ensure_dev_meta_tables(engine)
    with engine.begin() as conn:
        rows = conn.execute(
            text(
                """
                SELECT schema_name, file_name, action, details
                FROM tech_etl.app_dev_meta_audit
                WHERE schema_name IN ('dm', 'dm_view')
                ORDER BY created_at
                """
            )
        ).mappings().all()

    result: dict[tuple[str, str], dict[str, str]] = {}
    task_norm = str(task_id or "").strip().upper()
    for row in rows:
        try:
            details = json.loads(row.get("details") or "{}")
        except Exception:
            details = {}
        if str(details.get("task_id") or "").strip().upper() != task_norm:
            continue
        schema_name = str(row.get("schema_name") or "").strip()
        file_name = str(row.get("file_name") or "").strip()
        action = str(row.get("action") or "").strip().lower()
        if not schema_name or not file_name:
            continue
        result[(schema_name, file_name)] = {
            "schema_name": schema_name,
            "file_name": file_name,
            "action": action,
        }
    return sorted(result.values(), key=lambda item: (item["schema_name"], item["file_name"]))


def _sync_click_task_files_to_worktree(
    *,
    dev_root: Path,
    worktree_click_root: Path,
    files: list[dict[str, str]],
) -> dict[str, list[str]]:
    updated_paths: list[str] = []
    removed_paths: list[str] = []
    for item in files:
        schema_name = item["schema_name"]
        file_name = item["file_name"]
        dev_path = dev_root / schema_name / file_name
        repo_path = worktree_click_root / schema_name / file_name
        if dev_path.exists():
            repo_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dev_path, repo_path)
            updated_paths.append(str(repo_path))
        elif repo_path.exists():
            repo_path.unlink()
            removed_paths.append(str(repo_path))
            parent = repo_path.parent
            while parent != worktree_click_root and parent.exists():
                try:
                    parent.rmdir()
                except OSError:
                    break
                parent = parent.parent
    return {"updated_paths": updated_paths, "removed_paths": removed_paths}


def _sync_meta_workspace_branch(
    *,
    engine,
    base_dir: Path,
    entity_dev_root_value: str,
    click_dev_root_value: str,
    git_repo_value: str,
    entity_git_root_value: str,
    click_git_root_value: str,
    task_id: str,
    branch_name: str,
    base_branch: str,
    author: str,
) -> dict[str, Any]:
    task_id_norm = str(task_id or "").strip().upper()
    if not task_id_norm or not task_id_norm.startswith("DWH-"):
        raise ValueError("Номер задачи должен быть в формате DWH-12345")
    branch_name_norm = str(branch_name or "").strip()
    if not branch_name_norm:
        raise ValueError("Укажите ветку для сохранения")
    base_branch_norm = str(base_branch or "").strip()
    if not base_branch_norm:
        raise ValueError("Укажите base-ветку")
    if not git_repo_value:
        raise ValueError("Не настроен ENTITY_META_GIT_REPO")

    entity_dev_root = _resolve_root(base_dir, entity_dev_root_value)
    click_dev_root = _resolve_root(base_dir, click_dev_root_value)
    git_repo_root = Path(git_repo_value).resolve()
    entity_git_root_rel = Path(entity_git_root_value)
    click_git_root_rel = Path(click_git_root_value)

    entity_object_keys = _list_task_entity_object_keys(engine=engine, task_id=task_id_norm)
    click_files = _list_task_click_meta_files(engine=engine, task_id=task_id_norm)
    if not entity_object_keys and not click_files:
        raise ValueError(f"Не найдено изменений для задачи {task_id_norm}")

    _run_git(git_repo_root, ["fetch", "--prune", "origin"])
    remote_branch_exists = bool(_run_git(git_repo_root, ["ls-remote", "--heads", "origin", branch_name_norm]))
    if not remote_branch_exists and not bool(_run_git(git_repo_root, ["ls-remote", "--heads", "origin", base_branch_norm])):
        raise ValueError(f"Base-ветка `{base_branch_norm}` не найдена в origin")

    worktree_dir = Path(tempfile.mkdtemp(prefix=f"meta-workspace-sync-{task_id_norm.lower()}-"))
    try:
        if remote_branch_exists:
            _run_git(git_repo_root, ["worktree", "add", "-B", branch_name_norm, str(worktree_dir), f"origin/{branch_name_norm}"])
        else:
            _run_git(git_repo_root, ["worktree", "add", "-B", branch_name_norm, str(worktree_dir), f"origin/{base_branch_norm}"])
        _ensure_git_identity(repo_root=git_repo_root, cwd=worktree_dir, author=author)

        entity_sync = {"updated_paths": [], "removed_paths": []}
        if entity_object_keys:
            entity_sync = _sync_task_objects_to_worktree(
                dev_root=entity_dev_root,
                worktree_meta_root=worktree_dir / entity_git_root_rel,
                object_keys=entity_object_keys,
            )

        click_sync = {"updated_paths": [], "removed_paths": []}
        if click_files:
            click_sync = _sync_click_task_files_to_worktree(
                dev_root=click_dev_root,
                worktree_click_root=worktree_dir / click_git_root_rel,
                files=click_files,
            )

        status_output = _run_git(git_repo_root, ["status", "--porcelain"], cwd=worktree_dir)
        committed = False
        if status_output:
            _run_git(git_repo_root, ["add", "."], cwd=worktree_dir)
            _run_git(git_repo_root, ["commit", "-m", f"{task_id_norm}: sync meta workspace changes"], cwd=worktree_dir)
            committed = True

        _run_git(git_repo_root, ["push", "origin", f"HEAD:{_push_branch_ref(branch_name_norm)}"], cwd=worktree_dir)

        _audit_dev_meta(
            engine,
            ENTITY_LOCK_SCHEMA,
            task_id_norm,
            author,
            "sync_meta_workspace_branch",
            "",
            {
                "task_id": task_id_norm,
                "feature_branch": branch_name_norm,
                "base_branch": base_branch_norm,
                "gp_object_keys": sorted(entity_object_keys),
                "click_files": click_files,
                "committed": committed,
            },
        )
        return {
            "task_id": task_id_norm,
            "branch_name": branch_name_norm,
            "base_branch": base_branch_norm,
            "gp_object_keys": sorted(entity_object_keys),
            "click_files": click_files,
            "updated_paths": [*entity_sync["updated_paths"], *click_sync["updated_paths"]],
            "removed_paths": [*entity_sync["removed_paths"], *click_sync["removed_paths"]],
            "committed": committed,
        }
    finally:
        try:
            _run_git(git_repo_root, ["worktree", "remove", "--force", str(worktree_dir)])
        except Exception:
            pass
        shutil.rmtree(worktree_dir, ignore_errors=True)


def create_meta_workspace_mr(
    *,
    engine,
    base_dir: Path,
    entity_dev_root_value: str,
    click_dev_root_value: str,
    git_repo_value: str,
    entity_git_root_value: str,
    click_git_root_value: str,
    gitlab_token: str,
    gitlab_project: str,
    gitlab_api_url: str,
    gitlab_ssl_verify: str,
    task_id: str,
    release_branch: str,
    branch_name: str | None = None,
    mr_title: str | None = None,
    author: str,
) -> dict[str, Any]:
    task_id_norm = str(task_id or "").strip().upper()
    if not task_id_norm or not task_id_norm.startswith("DWH-"):
        raise ValueError("Номер задачи должен быть в формате DWH-12345")
    release_branch_norm = str(release_branch or "").strip() or "main"
    if not git_repo_value:
        raise ValueError("Не настроен ENTITY_META_GIT_REPO")
    if not gitlab_token:
        raise ValueError("Не настроен GITLAB_TOKEN")

    entity_dev_root = _resolve_root(base_dir, entity_dev_root_value)
    click_dev_root = _resolve_root(base_dir, click_dev_root_value)
    git_repo_root = Path(git_repo_value).resolve()
    entity_git_root_rel = Path(entity_git_root_value)
    click_git_root_rel = Path(click_git_root_value)
    ssl_verify = str(gitlab_ssl_verify or "true").strip().lower() not in {"0", "false", "no", "off"}
    project_ref = _parse_gitlab_project(gitlab_project) or _parse_gitlab_project(
        _run_git(git_repo_root, ["remote", "get-url", "origin"])
    )
    if not project_ref:
        raise ValueError("Не удалось определить GitLab project")

    entity_object_keys = _list_task_entity_object_keys(engine=engine, task_id=task_id_norm)
    click_files = _list_task_click_meta_files(engine=engine, task_id=task_id_norm)
    source_branch = str(branch_name or "").strip() or f"feature/{task_id_norm}"
    _run_git(git_repo_root, ["fetch", "origin"])
    release_exists = _run_git(git_repo_root, ["ls-remote", "--heads", "origin", release_branch_norm])
    if not release_exists:
        raise ValueError(f"Release-ветка `{release_branch_norm}` не найдена в origin")

    if branch_name:
        remote_source_exists = _run_git(git_repo_root, ["ls-remote", "--heads", "origin", source_branch])
        if not remote_source_exists:
            raise ValueError(f"Ветка `{source_branch}` не найдена в origin. Сначала сохраните изменения в ветку.")
    elif not entity_object_keys and not click_files:
        raise ValueError(f"Не найдено изменений для задачи {task_id_norm}")

    worktree_dir = Path(tempfile.mkdtemp(prefix=f"meta-workspace-{task_id_norm.lower()}-"))
    try:
        remote_feature_exists = bool(_run_git(git_repo_root, ["ls-remote", "--heads", "origin", source_branch]))
        if remote_feature_exists:
            _run_git(git_repo_root, ["worktree", "add", "-B", source_branch, str(worktree_dir), f"origin/{source_branch}"])
        else:
            _run_git(git_repo_root, ["worktree", "add", "-B", source_branch, str(worktree_dir), f"origin/{release_branch_norm}"])
        _ensure_git_identity(repo_root=git_repo_root, cwd=worktree_dir, author=author)

        entity_sync = {"updated_paths": [], "removed_paths": []}
        if not branch_name and entity_object_keys:
            entity_sync = _sync_task_objects_to_worktree(
                dev_root=entity_dev_root,
                worktree_meta_root=worktree_dir / entity_git_root_rel,
                object_keys=entity_object_keys,
            )

        click_sync = {"updated_paths": [], "removed_paths": []}
        if not branch_name and click_files:
            click_sync = _sync_click_task_files_to_worktree(
                dev_root=click_dev_root,
                worktree_click_root=worktree_dir / click_git_root_rel,
                files=click_files,
            )

        status_output = _run_git(git_repo_root, ["status", "--porcelain"], cwd=worktree_dir)
        if status_output:
            _run_git(git_repo_root, ["add", "."], cwd=worktree_dir)
            _run_git(git_repo_root, ["commit", "-m", f"{task_id_norm}: update meta workspace objects"], cwd=worktree_dir)

        _run_git(git_repo_root, ["push", "origin", f"HEAD:{_push_branch_ref(source_branch)}"], cwd=worktree_dir)

        description_lines = [
            f"Task: {task_id_norm}",
            f"Author: {author}",
            f"Source branch: {source_branch}",
            "",
            "GP objects:",
            *([f"- {item}" for item in sorted(entity_object_keys)] or ["- none"]),
            "",
            "Click files:",
            *([f"- {item['schema_name']}/{item['file_name']}" for item in click_files] or ["- none"]),
        ]
        existing = _gitlab_json_request(
            api_url=gitlab_api_url,
            project=project_ref,
            token=gitlab_token,
            ssl_verify=ssl_verify,
            path="merge_requests",
            method="GET",
            query={"state": "opened", "source_branch": source_branch, "target_branch": release_branch_norm},
        )
        if existing:
            mr_data = existing[0]
        else:
            title_value = str(mr_title or "").strip() or f"{task_id_norm}: Meta workspace changes"
            mr_data = _gitlab_json_request(
                api_url=gitlab_api_url,
                project=project_ref,
                token=gitlab_token,
                ssl_verify=ssl_verify,
                path="merge_requests",
                method="POST",
                payload={
                    "source_branch": source_branch,
                    "target_branch": release_branch_norm,
                    "title": title_value,
                    "description": "\n".join(description_lines),
                    "remove_source_branch": False,
                },
            )

        _audit_dev_meta(
            engine,
            ENTITY_LOCK_SCHEMA,
            task_id_norm,
            author,
            "create_meta_workspace_mr",
            "",
            {
                "task_id": task_id_norm,
                "feature_branch": source_branch,
                "release_branch": release_branch_norm,
                "gp_object_keys": sorted(entity_object_keys),
                "click_files": click_files,
                "source_branch": source_branch,
                "mr_url": mr_data.get("web_url"),
            },
        )
        return {
            "task_id": task_id_norm,
            "feature_branch": source_branch,
            "release_branch": release_branch_norm,
            "gp_object_keys": sorted(entity_object_keys),
            "click_files": click_files,
            "updated_paths": [*entity_sync["updated_paths"], *click_sync["updated_paths"]],
            "removed_paths": [*entity_sync["removed_paths"], *click_sync["removed_paths"]],
            "mr_url": mr_data.get("web_url"),
            "mr_iid": mr_data.get("iid"),
        }
    finally:
        try:
            _run_git(git_repo_root, ["worktree", "remove", "--force", str(worktree_dir)])
        except Exception:
            pass
        shutil.rmtree(worktree_dir, ignore_errors=True)


def publish_dev_click_meta_to_branch(
    *,
    base_dir: Path,
    dev_root_value: str,
    git_repo_value: str,
    click_git_root_value: str,
    gitlab_token: str,
    gitlab_project: str,
    gitlab_api_url: str,
    gitlab_ssl_verify: str,
    schema_name: str,
    file_name: str,
    author: str,
    target_branch: str = "develop",
) -> dict[str, Any]:
    """Publish one tested DEV Click YAML through a merged GitLab MR.

    The DEV Meta flow keeps its existing deployment and DAG run intact.  This
    helper only mirrors the exact YAML to Git after the run has been started.
    """
    schema_norm = str(schema_name or "").strip().lower()
    file_name_norm = str(file_name or "").strip()
    target_branch_norm = str(target_branch or "develop").strip() or "develop"
    if not re.fullmatch(r"[a-z0-9_]+", schema_norm):
        raise ValueError("Некорректная схема ClickHouse")
    if Path(file_name_norm).name != file_name_norm or not file_name_norm.endswith((".yaml", ".yml")):
        raise ValueError("Некорректное имя YAML-файла ClickHouse")
    if not git_repo_value:
        raise ValueError("Не настроен ENTITY_META_GIT_REPO")
    if not gitlab_token:
        raise ValueError("Не настроен GITLAB_TOKEN")

    dev_root = _resolve_root(base_dir, dev_root_value)
    source_path = (dev_root / schema_norm / file_name_norm).resolve()
    if not str(source_path).startswith(str(dev_root.resolve())) or not source_path.is_file():
        raise ValueError(f"DEV YAML `{schema_norm}/{file_name_norm}` не найден")
    source_content = source_path.read_text(encoding="utf-8")

    git_repo_root = Path(git_repo_value).resolve()
    # The branch below is pushed to origin, so the MR must be created in that
    # exact GitLab project.  A stale GITLAB_PROJECT used to make us create the
    # MR in another project, where GitLab quite correctly could not find the
    # source branch.
    origin_url = _run_git(git_repo_root, ["remote", "get-url", "origin"])
    project_ref = _parse_gitlab_project(origin_url) or _parse_gitlab_project(gitlab_project)
    if not project_ref:
        raise ValueError("Не удалось определить GitLab project")
    ssl_verify = str(gitlab_ssl_verify or "true").strip().lower() not in {"0", "false", "no", "off"}
    _run_git(git_repo_root, ["fetch", "origin"])
    if not _run_git(git_repo_root, ["ls-remote", "--heads", "origin", target_branch_norm]):
        raise ValueError(f"Ветка `{target_branch_norm}` не найдена в origin")

    file_stem = Path(file_name_norm).stem
    branch_suffix = re.sub(r"[^a-z0-9_-]+", "-", f"{schema_norm}-{file_stem}".lower()).strip("-")
    source_branch = f"auto/dev-meta/{branch_suffix}-{uuid.uuid4().hex[:8]}"
    worktree_dir = Path(tempfile.mkdtemp(prefix="dev-meta-git-"))
    try:
        _run_git(git_repo_root, ["worktree", "add", "-B", source_branch, str(worktree_dir), f"origin/{target_branch_norm}"])
        _ensure_git_identity(repo_root=git_repo_root, cwd=worktree_dir, author=author)
        destination = worktree_dir / Path(click_git_root_value) / schema_norm / file_name_norm
        destination.parent.mkdir(parents=True, exist_ok=True)
        target_content = destination.read_text(encoding="utf-8") if destination.is_file() else None
        relative_path = destination.relative_to(worktree_dir).as_posix()
        if source_content == target_content:
            return {
                "status": "unchanged",
                "reason": "DEV YAML is identical to origin/develop",
                "target_branch": target_branch_norm,
                "file_path": relative_path,
            }
        destination.write_text(source_content, encoding="utf-8")
        # Do not rely on `git status`: index flags or an ignore rule may hide
        # an edited metadata file. The direct content comparison above is the
        # source of truth, and -f stages the exact selected YAML only.
        _run_git(git_repo_root, ["add", "-f", "--", relative_path], cwd=worktree_dir)
        _run_git(git_repo_root, ["commit", "-m", f"DEV Meta: sync {schema_norm}/{file_name_norm}"], cwd=worktree_dir)
        _run_git(git_repo_root, ["push", "origin", f"HEAD:{_push_branch_ref(source_branch)}"], cwd=worktree_dir)
        if not _run_git(git_repo_root, ["ls-remote", "--heads", "origin", _push_branch_ref(source_branch)]):
            raise ValueError(f"После push ветка `{source_branch}` не найдена в origin")

        mr_data = _gitlab_json_request(
            api_url=gitlab_api_url,
            project=project_ref,
            token=gitlab_token,
            ssl_verify=ssl_verify,
            path="merge_requests",
            method="POST",
            payload={
                "source_branch": source_branch,
                "target_branch": target_branch_norm,
                "title": f"DEV Meta: {schema_norm}/{file_name_norm}",
                "description": f"Автоматическая синхронизация DEV Meta после запуска DEV DAG.\\nАвтор: {author}",
                "remove_source_branch": True,
            },
        )
        merge_payload = {"should_remove_source_branch": True, "merge_when_pipeline_succeeds": False}
        merge_method = "PUT"
        try:
            # This is GitLab's documented API method for accepting an MR.
            merge_result = _gitlab_json_request(
                api_url=gitlab_api_url,
                project=project_ref,
                token=gitlab_token,
                ssl_verify=ssl_verify,
                path=f"merge_requests/{mr_data.get('iid')}/merge",
                method="PUT",
                payload=merge_payload,
            )
        except ValueError as exc:
            if "GitLab вернул 405" not in str(exc):
                raise
            # The corporate proxy blocks the REST /merge path altogether.  The
            # same GitLab operation is available through GraphQL over a regular
            # POST /api/graphql request.
            mr_sha = str(mr_data.get("sha") or "").strip()
            if not mr_sha:
                raise ValueError("GitLab не вернул SHA созданного MR для автоматического merge") from exc
            def _graphql_merge_attempt() -> dict[str, Any]:
                graphql_data = _gitlab_graphql_request(
                    api_url=gitlab_api_url,
                    token=gitlab_token,
                    ssl_verify=ssl_verify,
                    query="""
                        mutation AcceptMergeRequest($input: MergeRequestAcceptInput!) {
                          mergeRequestAccept(input: $input) {
                            errors
                            mergeRequest { iid state mergeCommitSha }
                          }
                        }
                    """,
                    variables={
                        "input": {
                            "projectPath": project_ref,
                            "iid": str(mr_data.get("iid")),
                            "sha": mr_sha,
                            "shouldRemoveSourceBranch": True,
                        }
                    },
                )
                return (graphql_data.get("mergeRequestAccept") or {}) if isinstance(graphql_data, dict) else {}

            merge_method = "GraphQL mergeRequestAccept"
            graphql_result = _graphql_merge_attempt()
            graphql_errors = graphql_result.get("errors") or []
            # Right after MR creation GitLab may still calculate its merge
            # status. The UI exposes the Merge button only after that check,
            # which normally takes about a minute on this instance.
            retry_count = 0
            while (
                graphql_errors
                and any("cannot be merged" in str(item).lower() for item in graphql_errors)
                and retry_count < 18
            ):
                time.sleep(5)
                retry_count += 1
                graphql_result = _graphql_merge_attempt()
                graphql_errors = graphql_result.get("errors") or []
            if retry_count:
                merge_method = f"GraphQL mergeRequestAccept (after {retry_count * 5}s wait)"
            if graphql_errors:
                raise ValueError(f"GitLab не принял MR через GraphQL: {', '.join(map(str, graphql_errors))}")
            graphql_mr = graphql_result.get("mergeRequest") or {}
            merge_result = {"merge_commit_sha": graphql_mr.get("mergeCommitSha")}
        return {
            "status": "merged",
            "file_path": relative_path,
            "source_branch": source_branch,
            "target_branch": target_branch_norm,
            "mr_iid": mr_data.get("iid"),
            "mr_url": mr_data.get("web_url"),
            "merge_commit_sha": merge_result.get("merge_commit_sha"),
            "merge_method": merge_method,
        }
    finally:
        try:
            _run_git(git_repo_root, ["worktree", "remove", "--force", str(worktree_dir)])
        except Exception:
            pass
        shutil.rmtree(worktree_dir, ignore_errors=True)


def sync_meta_workspace_branch(
    *,
    engine,
    base_dir: Path,
    workspace_root_value: str,
    prod_root_value: str,
    entity_dev_root_value: str,
    click_dev_root_value: str,
    git_repo_value: str,
    entity_git_root_value: str,
    click_git_root_value: str,
    task_id: str,
    branch_name: str,
    base_branch: str,
    author: str,
    dev_database_url: str,
) -> dict[str, Any]:
    validation = validate_meta_workspace_branch(
        engine=engine,
        base_dir=base_dir,
        git_repo_value=git_repo_value,
        entity_git_root_value=entity_git_root_value,
        click_git_root_value=click_git_root_value,
        workspace_root_value=workspace_root_value,
        workspace_owner=author,
        prod_root_value=prod_root_value,
        dev_root_value=entity_dev_root_value,
        branch_name=branch_name,
        base_branch=base_branch,
        dev_database_url=dev_database_url,
    )
    invalid_count = int((validation.get("summary") or {}).get("invalid") or 0)
    if invalid_count > 0:
        raise ValueError("Сохранить в ветку можно только после того, как все ошибки проверки будут исправлены.")
    return _sync_meta_workspace_branch(
        engine=engine,
        base_dir=base_dir,
        entity_dev_root_value=entity_dev_root_value,
        click_dev_root_value=click_dev_root_value,
        git_repo_value=git_repo_value,
        entity_git_root_value=entity_git_root_value,
        click_git_root_value=click_git_root_value,
        task_id=task_id,
        branch_name=branch_name,
        base_branch=base_branch,
        author=author,
    )
