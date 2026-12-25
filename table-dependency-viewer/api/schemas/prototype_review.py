from typing import Any, Dict, List, Optional, Union, Literal

from pydantic import BaseModel


class PrototypeReviewModePayload(BaseModel):
    mode: Literal["khd", "ohd"] = "khd"


class PrototypeReviewRunPayload(PrototypeReviewModePayload):
    mr_input: str
    selected_item_ids: Optional[List[str]] = None
    item_overrides: Optional[List[Dict[str, Any]]] = None
    sql_variant_mappings: Optional[List[Dict[str, Any]]] = None
    key_attributes: Optional[List[str]] = None
    create_issue: bool = False
    task_text: Optional[str] = None
    target_table_fqn: Optional[str] = None
    entity_name: Optional[str] = None
    issue_summary: Optional[str] = None
    load_mode: Optional[str] = None
    stand_dev: bool = True
    stand_prod: bool = True
    copy_to_clickhouse: Optional[bool] = None
    dependent_views: Optional[List[str]] = None
    linked_issues: Optional[List[str]] = None
    release_date: Optional[str] = None
    direction: Optional[str] = None
    business_key_changed: Optional[bool] = None
    parent_issue: Optional[str] = None
    diff_comment: Optional[str] = None


class PrototypeReviewTableCheckPayload(PrototypeReviewModePayload):
    mr_input: str
    item_id: Optional[str] = None
    target_fqn: str
    entity_name: Optional[str] = None
    key_attributes: Optional[List[str]] = None


class PrototypeReviewYamlRefreshPayload(PrototypeReviewModePayload):
    target_fqn: str
    entity_name: str
    key_attributes: Optional[List[str]] = None
    object_type: Optional[str] = None
    is_clickhouse_view: Optional[bool] = False
    yaml_content: Optional[str] = None


class PrototypeReviewItemPayload(BaseModel):
    move_from_entity: Optional[str] = None
    move_to_entity: Optional[str] = None
    sql_fingerprint: Optional[str] = None
    sql_variant_mode: Optional[str] = None
    variant_key: Optional[str] = None
    item_id: Optional[str] = None
    path: Optional[str] = None
    paths: Optional[List[str]] = None
    target_fqn: str
    table_id: Optional[int] = None
    entity_name: Optional[str] = None
    key_attributes: Optional[List[str]] = None
    scd_type: Optional[str] = "scd1"
    version_key: Optional[List[str]] = None
    filter: Optional[str] = None
    null_conditions: Optional[List[str]] = None
    clickhouse_keys: Optional[List[str]] = None
    dependent_views: Optional[List[str]] = None
    is_new: Optional[bool] = None
    object_type: Optional[str] = None
    duration_sec: Optional[float] = None
    row_count: Optional[int] = None
    duplicate_groups: Optional[int] = None
    dependencies: Optional[List[str]] = None
    impact_tables: Optional[List[Dict[str, Any]]] = None
    yaml_content: Optional[str] = None
    stand_dev: Optional[bool] = True
    stand_prod: Optional[bool] = True
    copy_to_clickhouse: Optional[bool] = None
    comment: Optional[str] = None
    manual_script_name: Optional[str] = None
    manual_scripts: Optional[List[Dict[str, Any]]] = None


class PrototypeReviewCreateIssuePayload(PrototypeReviewModePayload):
    mr_input: str = ""
    task_text: Optional[str] = None
    issue_summary: Optional[str] = None
    load_mode: Optional[str] = None
    stand_dev: bool = True
    stand_prod: bool = True
    copy_to_clickhouse: Optional[bool] = None
    linked_issues: Optional[List[str]] = None
    release_date: Optional[str] = None
    direction: Optional[str] = None
    business_key_changed: Optional[bool] = None
    parent_issue: Optional[str] = None
    diff_comment: Optional[str] = None
    source_load: Optional["PrototypeReviewSourceLoadIssuePayload"] = None
    source_loads: Optional[List["PrototypeReviewSourceLoadIssuePayload"]] = None
    expected_source_load_count: Optional[int] = None
    review_items: List[PrototypeReviewItemPayload]


class PrototypeReviewCombinedIssuePayload(PrototypeReviewCreateIssuePayload):
    task_kind: Literal["combined"] = "combined"
    source_loads: List["PrototypeReviewSourceLoadIssuePayload"]
    expected_source_load_count: int


class PrototypeReviewSourceLoadPayload(PrototypeReviewModePayload):
    target_schema: str = "stg"
    target_table: str
    source_schema: str
    source_table: str
    server_id: int
    fields: str = "ALL"
    source_filter: str = ""
    distribution_field: str = "RN"
    primary_key: str
    target_unique_key: str = ""
    entity_name: str = ""
    change_comment: str = ""


class PrototypeSourceChangeSnapshot(BaseModel):
    existed: bool
    fields: List[str]


class PrototypeReviewSourceLoadIssuePayload(PrototypeReviewSourceLoadPayload):
    change_snapshot: Optional[PrototypeSourceChangeSnapshot] = None
    resolved_fields: str = ""
    yaml_content: str = ""
    yaml_contents: Optional[Dict[str, str]] = None
    recreate_sql: str = ""
    insert_sql: str = ""
    truncate_sql: str = ""
    load_status: str = "ok"
    issue_summary: Optional[str] = None
    linked_issues: Optional[List[str]] = None
    direction: Optional[str] = None
    release_date: Optional[str] = None
    parent_issue: Optional[str] = None
    existing_issue_id: Optional[str] = None


class BusinessDqPreviewPayload(BaseModel):
    mr_input: str
    business_area: str
    business_area_code: Optional[str] = None


class BusinessDqCreatePayload(BusinessDqPreviewPayload):
    checks: List[Dict[str, Any]]
    detail_store_limit: Optional[Union[int, str]] = 100000
    stand_dev: bool = True
    stand_prod: bool = True
    issue_summary: Optional[str] = None
    direction: Optional[str] = None
    release_date: Optional[str] = None
    parent_issue: Optional[str] = None
