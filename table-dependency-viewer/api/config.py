from dotenv import load_dotenv
import os

load_dotenv()


def _env_int(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None:
        return default
    value = str(value).strip()
    if not value:
        return default
    try:
        return int(value)
    except ValueError:
        return default


def _env_list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]

TABLE_LOADING_HISTORY   = os.getenv("TABLE_LOADING_HISTORY", "tech_etl.log_objects_loading_history")
TABLE_ENTITIES_META     = os.getenv("TABLE_ENTITIES_META", "tech_etl.entities_meta")
TABLE_TABLES_META       = os.getenv("TABLE_TABLES_META", "tech_etl.tables_meta")
TABLE_TABLE_COMPARE     = os.getenv("TABLE_TABLE_COMPARE", "tech_monitoring.vw_table_compare")
TABLE_YT_SLA            = os.getenv("TABLE_YT_SLA", "tech_etl.yt_sla")
TABLE_TABLES_META_CLICK = os.getenv("TABLE_TABLES_META_CLICK", "tech_etl.tables_meta_clickhouse_upload")
DATABASE_URL            = os.getenv("DATABASE_URL")
DBT_LOGS_DATABASE_URL   = os.getenv("DBT_LOGS_DATABASE_URL", "")
TABLE_YTREK_INCIDENTS   = os.getenv("TABLE_YTREK_INCIDENTS", "tech_etl.ytrek_incidents")
TABLE_DATA_QUALITY      = os.getenv("TABLE_DATA_QUALITY", "dq.data_quality_results")
TABLE_RELEASE_LOG       = os.getenv("TABLE_RELEASE_LOG", "public.release_log")
TABLE_RELEASE_OBJECTS   = os.getenv("TABLE_RELEASE_OBJECTS", "public.release_objects")
TABLE_YT_ISSUE_SNAPSHOT = os.getenv("TABLE_YT_ISSUE_SNAPSHOT", "tech_etl.yt_issue_snapshot")
TABLE_YT_ISSUE_CUSTOM   = os.getenv("TABLE_YT_ISSUE_CUSTOM", "tech_etl.yt_issue_custom_field")
TABLE_YT_ISSUE_TIMELINE = os.getenv("TABLE_YT_ISSUE_TIMELINE", "tech_etl.yt_issue_timeline")
TABLE_YT_ISSUE_WORKLOG  = os.getenv("TABLE_YT_ISSUE_WORKLOG", "tech_etl.yt_issue_worklog")
TABLE_YT_ISSUE_COMMENT  = os.getenv("TABLE_YT_ISSUE_COMMENT", "tech_etl.yt_issue_comment")
TABLE_CLICK_LOAD_RUN    = os.getenv("TABLE_CLICK_LOAD_RUN", "public.click_fact_table_load_run")
TABLE_CLICK_LOAD_STAGE  = os.getenv("TABLE_CLICK_LOAD_STAGE", "public.click_fact_table_load_stage")
CLICK_META_DIR          = os.getenv("CLICK_META_DIR", "config_files/meta")
DEV_CLICK_META_DIR      = os.getenv("DEV_CLICK_META_DIR", "config_files/meta_dev")
ENTITY_META_DIR         = os.getenv("ENTITY_META_DIR", "etl_loads_entity")
DEV_ENTITY_META_DIR     = os.getenv("DEV_ENTITY_META_DIR", "etl_loads_entity_dev")
DBT_MANIFEST_DIR        = os.getenv("DBT_MANIFEST_DIR", "config_files/dbt")
TABLE_DBT_MODEL_CATALOG = os.getenv("TABLE_DBT_MODEL_CATALOG", "dc_dbt.model")
TABLE_DBT_MODEL_LOG     = os.getenv("TABLE_DBT_MODEL_LOG", "tech_monitoring.log_dbt_model")
TABLE_DBT_RUN_LOG       = os.getenv("TABLE_DBT_RUN_LOG", "tech_monitoring.log_dbt_run")
DEV_COPY_SCHEMA_SYNC_DAG_ID = os.getenv("DEV_COPY_SCHEMA_SYNC_DAG_ID", "information_schema_sync")
TABLE_SAY_COMPARE_GP_METADATA_LOG = os.getenv(
    "TABLE_SAY_COMPARE_GP_METADATA_LOG",
    "tech_monitoring.say_compare_gp_metadata_log",
)
TABLE_SAY_COMPARE_GP_METADATA_PROD_VS_DEV = os.getenv(
    "TABLE_SAY_COMPARE_GP_METADATA_PROD_VS_DEV",
    "tech_monitoring.say_compare_gp_metadata_prod_vs_dev",
)
ADMIN_CICD_SCRIPT       = os.getenv("ADMIN_CICD_SCRIPT", "scripts/ci_cd.sh")
YTRACK_ISSUE_URL        = os.getenv("YTRACK_ISSUE_URL", "https://yt.rusal.ru/issue/{id}")
YOUTRACK_URL           = os.getenv("YOUTRACK_URL", "https://yt.rusal.ru")
YOUTRACK_TOKEN         = os.getenv("YOUTRACK_TOKEN", "")
YOUTRACK_PROJECT_ID    = os.getenv("YOUTRACK_PROJECT_ID", "")
DEV_DATABASE_URL        = os.getenv("DEV_DATABASE_URL", "")
OHD_DEV_DATABASE_URL    = os.getenv("OHD_DEV_DATABASE_URL", "")
AIRFLOW_DEV_BASE_URL    = os.getenv("AIRFLOW_DEV_BASE_URL", "")
AIRFLOW_DEV_OLD_BASE_URL = os.getenv("AIRFLOW_DEV_OLD_BASE_URL", "")
AIRFLOW_DEV_OLD_USERNAME = os.getenv("AIRFLOW_DEV_OLD_USERNAME", "")
AIRFLOW_DEV_OLD_PASSWORD = os.getenv("AIRFLOW_DEV_OLD_PASSWORD", "")
AIRFLOW_DEV_DAG_ID      = os.getenv("AIRFLOW_DEV_DAG_ID", "")
AIRFLOW_DEV_USERNAME    = os.getenv("AIRFLOW_DEV_USERNAME", "")
AIRFLOW_DEV_PASSWORD    = os.getenv("AIRFLOW_DEV_PASSWORD", "")
AIRFLOW_PROD_BASE_URL   = os.getenv("AIRFLOW_PROD_BASE_URL", "")
AIRFLOW_PROD_USERNAME   = os.getenv("AIRFLOW_PROD_USERNAME", "")
AIRFLOW_PROD_PASSWORD   = os.getenv("AIRFLOW_PROD_PASSWORD", "")
OBJECT_GRANTS_RUNNING_STATE = os.getenv("OBJECT_GRANTS_RUNNING_STATE", "В работе")
OBJECT_GRANTS_REVIEW_STATE = os.getenv("OBJECT_GRANTS_REVIEW_STATE", "Проверка / Тест")
OBJECT_GRANTS_COMPLETED_STATE = os.getenv("OBJECT_GRANTS_COMPLETED_STATE", "Завершена")
DEV_META_LOCK_TTL_MIN   = _env_int("DEV_META_LOCK_TTL_MIN", 30)
DEV_META_DEPLOY_HOST    = os.getenv("DEV_META_DEPLOY_HOST", "")
DEV_META_DEPLOY_PORT    = _env_int("DEV_META_DEPLOY_PORT", 22)
DEV_META_DEPLOY_USER    = os.getenv("DEV_META_DEPLOY_USER", "")
DEV_META_DEPLOY_PASSWORD = os.getenv("DEV_META_DEPLOY_PASSWORD", "")
DEV_META_DEPLOY_BASE_DIR = os.getenv("DEV_META_DEPLOY_BASE_DIR", "")
DEV_META_DEPLOY_SSH_KEY_PATH = os.getenv("DEV_META_DEPLOY_SSH_KEY_PATH", "")
DEV_META_DEPLOY_STRICT_HOST_KEY = os.getenv("DEV_META_DEPLOY_STRICT_HOST_KEY", "false")
ENTITY_META_GIT_REPO = os.getenv("ENTITY_META_GIT_REPO", "")
ENTITY_META_GIT_META_ROOT = os.getenv(
    "ENTITY_META_GIT_META_ROOT",
    "meta_info/database/greenplum/schema_name/tech_etl/etl_loads_entity",
)
GITLAB_TOKEN = os.getenv("GITLAB_TOKEN", "")
GITLAB_PROJECT = os.getenv("GITLAB_PROJECT", "")
ANALYST_GITLAB_PROJECT = os.getenv("ANALYST_GITLAB_PROJECT", "")
# OHD analysts' source MR project: GitLab namespace/project path or numeric ID.
OHD_ANALYST_GITLAB_PROJECT = os.getenv("OHD_ANALYST_GITLAB_PROJECT", "")
# Separate GitLab instance for OHD analysts and dbt/engineer delivery.
OHD_GITLAB_API_URL = os.getenv("OHD_GITLAB_API_URL", "")
OHD_GITLAB_TOKEN = os.getenv("OHD_GITLAB_TOKEN", "")
OHD_GITLAB_SSL_VERIFY = os.getenv("OHD_GITLAB_SSL_VERIFY", "true")
OHD_ANALYST_GITLAB_TOKEN = os.getenv("OHD_ANALYST_GITLAB_TOKEN", "")
OHD_DBT_GITLAB_PROJECT = os.getenv("OHD_DBT_GITLAB_PROJECT", "")
OHD_DBT_GITLAB_TOKEN = os.getenv("OHD_DBT_GITLAB_TOKEN", "")
OHD_YOUTRACK_TOKEN = os.getenv("OHD_YOUTRACK_TOKEN", "")
DBT_GITLAB_TOKEN = os.getenv("DBT_GITLAB_TOKEN", "")
DBT_GITLAB_PROJECT = os.getenv("DBT_GITLAB_PROJECT", "dwh/dbt")
DBT_REGISTRY_ROOT = os.getenv("DBT_REGISTRY_ROOT", "dbt_greenplum_elt/models_metadata")
DBT_DQ_TECHNICAL_ROOT = os.getenv("DBT_DQ_TECHNICAL_ROOT", "dbt_greenplum_elt/models/dq/technical")
DBT_GITLAB_TARGET_BRANCH = os.getenv("DBT_GITLAB_TARGET_BRANCH", "main")
PROTOTYPE_ETL_BASE_BRANCH = os.getenv("PROTOTYPE_ETL_BASE_BRANCH", "main")
PROTOTYPE_ETL_TARGET_BRANCH = os.getenv("PROTOTYPE_ETL_TARGET_BRANCH", "develop")
GITLAB_API_URL = os.getenv("GITLAB_API_URL", "")
GITLAB_SSL_VERIFY = os.getenv("GITLAB_SSL_VERIFY", "true")
CLICK_META_GIT_ROOT = os.getenv("CLICK_META_GIT_ROOT", "config_files/meta")
META_WORKSPACE_ROOT = os.getenv("META_WORKSPACE_ROOT", "/var/lib/table-dependency-viewer/meta-workspaces")
TABLE_APP_FEEDBACK = os.getenv("TABLE_APP_FEEDBACK", "tech_etl.app_feedback")

CORP_AI_API_KEY = os.getenv("CORP_AI_API_KEY", "")
CORP_AI_BASE_URL = os.getenv("CORP_AI_BASE_URL", "")
CORP_AI_MODEL = os.getenv("CORP_AI_MODEL", "coder-ultra")
CORP_AI_SSL_VERIFY = os.getenv("CORP_AI_SSL_VERIFY", "false")
CORP_AI_TIMEOUT_SEC = _env_int("CORP_AI_TIMEOUT_SEC", 60)
BOTX_CTS_URL = os.getenv("BOTX_CTS_URL", "https://usr.al.team")
BOTX_BOT_ID = os.getenv("BOTX_BOT_ID", "")
BOTX_SECRET_KEY = os.getenv("BOTX_SECRET_KEY", os.getenv("BOT_SECRET_KEY", ""))
BOTX_SSL_VERIFY = os.getenv("BOTX_SSL_VERIFY", "true")
YOUTRACK_QUEUE = os.getenv("YOUTRACK_QUEUE", "")
YOUTRACK_PROJECT = os.getenv("YOUTRACK_PROJECT", "КХД")
YOUTRACK_ISSUE_TYPE = os.getenv("YOUTRACK_ISSUE_TYPE", "task")
YOUTRACK_SSL_VERIFY = os.getenv("YOUTRACK_SSL_VERIFY", "false")
YOUTRACK_DEFAULT_ESTIMATE_MINUTES = _env_int("YOUTRACK_DEFAULT_ESTIMATE_MINUTES", 60)
YOUTRACK_ESTIMATE_FIELD_NAME = os.getenv("YOUTRACK_ESTIMATE_FIELD_NAME", "Оценка (чел./час.)")
YOUTRACK_CARD_TYPE_FIELD_NAME = os.getenv("YOUTRACK_CARD_TYPE_FIELD_NAME", "Тип карточки")
YOUTRACK_CARD_TYPE_VALUE = os.getenv("YOUTRACK_CARD_TYPE_VALUE", "Task")
YOUTRACK_ASSIGNEE_FIELD_NAME = os.getenv("YOUTRACK_ASSIGNEE_FIELD_NAME", "Assignee")
YOUTRACK_ASSIGNEE_QUERY = os.getenv("YOUTRACK_ASSIGNEE_QUERY", "Suvorov Nikita")
YOUTRACK_RELEASE_DATE_FIELD_NAME = os.getenv("YOUTRACK_RELEASE_DATE_FIELD_NAME", "Дата релиза")
YOUTRACK_RELEASE_SLOT_CARD_TYPE_VALUE = os.getenv("YOUTRACK_RELEASE_SLOT_CARD_TYPE_VALUE", "Release Slot")
YOUTRACK_ACTUAL_RELEASE_DATE_FIELD_NAME = os.getenv(
    "YOUTRACK_ACTUAL_RELEASE_DATE_FIELD_NAME",
    "Фактическая дата релиза",
)
# Не используем прежнюю YOUTRACK_DIRECTION_FIELD_NAME: в части окружений она указывала
# на другое поле «Направление». Для prototype review нужен именно dashboard-поле.
YOUTRACK_DASHBOARD_DIRECTION_FIELD_NAME = os.getenv(
    "YOUTRACK_DASHBOARD_DIRECTION_FIELD_NAME",
    "Дашборд КХД/Направление",
)
YOUTRACK_BUSINESS_KEY_CHANGED_FIELD_NAME = os.getenv("YOUTRACK_BUSINESS_KEY_CHANGED_FIELD_NAME", "Меняется бизнес-ключ")

AUTH_ENABLED = os.getenv("AUTH_ENABLED", "false")
AUTH_SECRET_KEY = os.getenv("AUTH_SECRET_KEY", "change_me")
AUTH_ACCESS_TTL_MIN = _env_int("AUTH_ACCESS_TTL_MIN", 480)
AUTH_ALLOW_REGISTER = os.getenv("AUTH_ALLOW_REGISTER", "false")
AUTH_BOOTSTRAP_ADMIN_EMAIL = os.getenv("AUTH_BOOTSTRAP_ADMIN_EMAIL")
AUTH_BOOTSTRAP_ADMIN_PASSWORD = os.getenv("AUTH_BOOTSTRAP_ADMIN_PASSWORD")
CORS_ORIGINS = _env_list(
    "CORS_ORIGINS",
    "http://rgm-s-dwhapp01.hq.root.ad:15312,http://rgm-s-dwhapp01.hq.root.ad",
)
