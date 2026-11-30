#!/usr/bin/env bash
# Read-only activity snapshot from the exact KHD DEV connection used by review.
set -u
if (( $# != 1 )); then
  printf 'Использование: bash scripts/review_db_activity.sh ИМЯ_ТАБЛИЦЫ
'
  exit 1
fi
printf 'Диагностика DEV КХД (DEV_DATABASE_URL), объект: %s\n' "$1"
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
        identity = conn.execute(text("SELECT current_database() AS database, current_user AS db_user, inet_server_addr()::text AS server")).mappings().one()
        print(json.dumps(dict(identity), ensure_ascii=False, default=str, indent=2), flush=True)
        rows = conn.execute(text("""
            SELECT clock_timestamp() - a.query_start AS query_age, a.*
            FROM pg_catalog.pg_stat_activity a
            WHERE a.pid <> pg_backend_pid()
              AND a.query ILIKE :pattern
            ORDER BY a.query_start NULLS LAST
        """), {"pattern": "%" + sys.argv[1] + "%"}).mappings().all()
        print(json.dumps([dict(row) for row in rows], ensure_ascii=False, default=str, indent=2))
finally:
    engine.dispose()
PY
