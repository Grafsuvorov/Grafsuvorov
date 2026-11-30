#!/usr/bin/env bash
# Run from the directory containing docker-compose.yml. No API restart required.
set -u
REVIEW_MODE="${1:---scan}"
trap 'unset REVIEW_EMAIL REVIEW_PASSWORD' EXIT
if [[ "$REVIEW_MODE" == "--scan" ]]; then
  REVIEW_SINCE="${REVIEW_LOG_SINCE:-6h}"
  printf 'Поиск ID проверок в логах API за %s...\n' "$REVIEW_SINCE"
  mapfile -t REVIEW_JOB_IDS < <(
    docker compose logs --since="$REVIEW_SINCE" api |
      sed -n 's#.*GET /api/admin/prototype-review/run-status/\([[:xdigit:]]\{32\}\).*#\1#p' |
      awk '!seen[$0]++'
  )
  if (( ${#REVIEW_JOB_IDS[@]} == 0 )); then
    printf 'ID не найдены. Для большего периода: REVIEW_LOG_SINCE=24h bash scripts/review_status_debug.sh --scan\n'
    exit 1
  fi
  printf 'Найдено запусков: %s. Вход нужен только для чтения их статусов.\n' "${#REVIEW_JOB_IDS[@]}"
elif [[ "$REVIEW_MODE" =~ ^[[:xdigit:]]{32}$ ]]; then
  REVIEW_JOB_IDS=("$REVIEW_MODE")
  printf 'Диагностика Prototype Review: %s\n' "$REVIEW_MODE"
else
  printf 'Использование: bash scripts/review_status_debug.sh [--scan | JOB_ID]\n'
  exit 1
fi
IFS= read -r -p 'Ваш email для входа в приложение: ' REVIEW_EMAIL || exit 1
IFS= read -r -s -p 'Ваш пароль приложения (ввод скрыт): ' REVIEW_PASSWORD || exit 1
printf '\n'
printf '%s\0%s' "$REVIEW_EMAIL" "$REVIEW_PASSWORD" |
  docker compose exec -T api python -c '
import sys, json
from urllib.request import Request, build_opener, ProxyHandler
from urllib.error import HTTPError

email, password = sys.stdin.read().split("\0", 1)
scan = sys.argv[1] == "--scan"
jobs = sys.argv[2:]
base = "http://127.0.0.1:8000"
opener = build_opener(ProxyHandler({}))

def read_json(request):
    with opener.open(request, timeout=15) as response:
        return json.load(response)

def describe(data):
    keys = ("job_id", "status", "current", "total", "current_target", "current_file", "last_event", "error")
    item = {key: data.get(key) for key in keys}
    result = data.get("result") or {}
    mr = result.get("mr") or {}
    item.update(result_status=result.get("status"), mr_url=mr.get("web_url"),
                mr_iid=mr.get("iid"), mr_author=mr.get("author"),
                initiator_email=data.get("initiator_email"))
    return item

try:
    print("1. Вход в приложение...", flush=True)
    token = read_json(Request(base + "/auth/login",
        data=json.dumps({"email": email.strip(), "password": password}).encode(),
        headers={"Content-Type": "application/json"}, method="POST"))["access_token"]
    del password
    print("2. Чтение статусов...", flush=True)
    active = []
    missing = 0
    for job in jobs:
        try:
            data = read_json(Request(base + "/api/admin/prototype-review/run-status/" + job,
                headers={"Authorization": "Bearer " + token}))
        except HTTPError as error:
            if error.code == 404:
                error.close()
                missing += 1
                print(job + " | not_found: ID есть в логах, но отсутствует в памяти API", flush=True)
                continue
            raise
        item = describe(data)
        if not scan:
            print(json.dumps(item, ensure_ascii=False, indent=2))
            continue
        status = str(item.get("status") or "unknown")
        target = item.get("current_target") or item.get("current_file") or "этап до выполнения SQL"
        mr = item.get("mr_url") or ("!" + str(item["mr_iid"]) if item.get("mr_iid") else "не записан для активного запуска")
        print(job + " | " + status + " | " + target + " | MR: " + mr, flush=True)
        if status in {"queued", "running"}:
            active.append(item)
    if scan:
        print("\nАКТИВНЫЕ ПРОВЕРКИ: " + str(len(active)))
        print(json.dumps(active, ensure_ascii=False, indent=2))
        print("Email инициатора старые версии API не сохраняют. Вход под вашим аккаунтом не выбирает проверку этого аккаунта.")
        if missing:
            print("Некоторые запуски могли исчезнуть после перезапуска API; ID также может принадлежать другому процессу API.")
except HTTPError as error:
    print("HTTP", error.code, error.read().decode(errors="replace"))
    error.close()
    sys.exit(1)
except Exception as error:
    print(type(error).__name__ + ": " + str(error))
    sys.exit(1)
' "$REVIEW_MODE" "${REVIEW_JOB_IDS[@]}"
