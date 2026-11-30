#!/usr/bin/env bash
# Run from the directory containing docker-compose.yml.
set -u
REVIEW_JOB_ID="${1:-1158ace7b363465f9f40c191c1314deb}"
trap 'unset REVIEW_EMAIL REVIEW_PASSWORD' EXIT
printf 'Диагностика Prototype Review: %s\n' "$REVIEW_JOB_ID"
IFS= read -r -p 'Email для входа в приложение: ' REVIEW_EMAIL || exit 1
IFS= read -r -s -p 'Пароль приложения (ввод скрыт): ' REVIEW_PASSWORD || exit 1
printf '\n'
printf '%s\0%s' "$REVIEW_EMAIL" "$REVIEW_PASSWORD" |
  docker compose exec -T api python -c '
import sys, json
from urllib.request import Request, build_opener, ProxyHandler
from urllib.error import HTTPError

email, password = sys.stdin.read().split("\0", 1)
job = sys.argv[1]
base = "http://127.0.0.1:8000"
opener = build_opener(ProxyHandler({}))
try:
    print("1. Вход в приложение...", flush=True)
    request = Request(base + "/auth/login",
        data=json.dumps({"email": email.strip(), "password": password}).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    with opener.open(request, timeout=15) as response:
        token = json.load(response)["access_token"]
    del password
    print("2. Чтение статуса проверки...", flush=True)
    request = Request(base + "/api/admin/prototype-review/run-status/" + job,
        headers={"Authorization": "Bearer " + token})
    with opener.open(request, timeout=15) as response:
        data = json.load(response)
    keys = ("job_id", "status", "current", "total", "current_target",
            "current_file", "last_event", "error")
    result = {key: data.get(key) for key in keys}
    result["result_status"] = (data.get("result") or {}).get("status")
    print(json.dumps(result, ensure_ascii=False, indent=2))
except HTTPError as error:
    print("HTTP", error.code, error.read().decode(errors="replace"))
    sys.exit(1)
except Exception as error:
    print(type(error).__name__ + ": " + str(error))
    sys.exit(1)
' "$REVIEW_JOB_ID"
