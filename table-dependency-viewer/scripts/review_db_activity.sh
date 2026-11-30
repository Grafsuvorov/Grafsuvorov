#!/usr/bin/env bash
# Read-only activity snapshot from the KHD DEV connection used by review.
set -u
if (( $# != 1 )); then
  printf 'Использование: bash scripts/review_db_activity.sh ИМЯ_ТАБЛИЦЫ или --all\n'
  exit 1
fi
printf 'Диагностика DEV КХД v2 (DEV_DATABASE_URL), фильтр: %s\n' "$1"
docker compose exec -T api python - "$1" <<'PY'
import json, sys
from sqlalchemy import create_engine, text
from api.config import DEV_DATABASE_URL

if not DEV_DATABASE_URL:
    raise SystemExit("DEV_DATABASE_URL не настроен")
engine = create_engine(DEV_DATABASE_URL, connect_args={
    "connect_timeout": 5,
    "options": "-c statement_timeout=15000 -c default_transaction_read_only=on",
})
try:
    with engine.connect() as conn:
        identity = dict(conn.execute(text("SELECT current_database() AS database, current_user AS db_user, inet_server_addr()::text AS server, version() AS version")).mappings().one())
        settings = dict(conn.execute(text("SELECT current_setting('track_activities') AS track_activities, current_setting('track_activity_query_size') AS track_activity_query_size")).mappings().one())
        target = sys.argv[1]
        rows = []
        mode = "all_active_and_service_sessions"
        if target != "--all":
            rows = conn.execute(text("""
                SELECT clock_timestamp() - a.query_start AS query_age,
                       clock_timestamp() - a.xact_start AS transaction_age, a.*
                FROM pg_catalog.pg_stat_activity a
                WHERE a.pid <> pg_backend_pid()
                  AND a.query ILIKE :pattern
                ORDER BY a.query_start NULLS LAST
            """), {"pattern": "%" + target + "%"}).mappings().all()
            if rows:
                mode = "object_matches"
        if not rows:
            rows = conn.execute(text("""
                SELECT clock_timestamp() - a.query_start AS query_age,
                       clock_timestamp() - a.xact_start AS transaction_age, a.*
                FROM pg_catalog.pg_stat_activity a
                WHERE a.pid <> pg_backend_pid()
                  AND (a.state IS DISTINCT FROM 'idle' OR a.usename = current_user)
                ORDER BY CASE WHEN a.state = 'idle' THEN 1 ELSE 0 END,
                         a.query_start NULLS LAST
                LIMIT 80
            """)).mappings().all()
        sessions = [dict(row) for row in rows]
        result = {"diagnostic_version": 2, "connection": identity, "settings": settings,
                  "mode": mode, "sessions": sessions}
        if mode != "object_matches" and target != "--all":
            result["note"] = "Имя таблицы в SQL не найдено. Показаны активные сессии и сессии пользователя сервиса, включая COMMIT и idle in transaction."
        if any("insufficient privilege" in str(row.get("query") or "").lower() for row in sessions):
            result["visibility_note"] = "Тексты некоторых чужих запросов скрыты правами. Для полного просмотра потребуется администратор базы."
        print(json.dumps(result, ensure_ascii=False, default=str, indent=2))
finally:
    engine.dispose()
PY
