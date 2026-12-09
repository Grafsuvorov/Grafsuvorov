# Диагностика доступа OHD_YOUTRACK_TOKEN к родительской задаче.
# Это Bash-команда, не SQL-запрос для DBeaver.
# Запуск из /root/table-dependency-viewer: bash ytrack_ohd_debug.sql
# Только GET-запросы; значения токенов не выводятся.

docker compose exec -T api python - <<'PY'
import json
from urllib.error import HTTPError
from urllib.parse import quote, urlsplit
from urllib.request import Request
from api import config
from api.services.prototype_review_ohd import ohd_settings
from api.services.prototype_review import _normalize_bool
from api.services.entity_dev_meta import _urlopen_without_proxy

settings = ohd_settings()
token = settings.get("youtrack_token") or ""
base = config.YOUTRACK_URL.rstrip("/")
issue_id = "SDS-558"
print("Сервер YouTrack:", urlsplit(base).hostname, flush=True)
print("OHD_YOUTRACK_TOKEN:", "задан" if token else "ПУСТО", flush=True)
if not token:
    print("Задайте OHD_YOUTRACK_TOKEN в окружении API и пересоздайте контейнер.")
    raise SystemExit(2)
if token.lower().startswith("bearer ") or "\n" in token or "\r" in token:
    print("Неверный формат токена: укажите только значение токена без Bearer и переводов строки.")
    raise SystemExit(2)


def redact(value):
    return str(value).replace(token, "***")


def read(label, path):
    print("\n" + label, flush=True)
    request = Request(base + path, headers={"Authorization": "Bearer " + token, "Accept": "application/json"})
    try:
        with _urlopen_without_proxy(request, timeout=15,
                                   ssl_verify=_normalize_bool(config.YOUTRACK_SSL_VERIFY)) as response:
            data = json.loads(response.read().decode("utf-8") or "{}")
        print("HTTP 200", flush=True)
        return data
    except HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")
        print("HTTP", error.code, redact(body)[:1500], flush=True)
        error.close()
    except Exception as error:
        # Do not print exception arguments: an invalid header may contain a token.
        print("Запрос не выполнен:", type(error).__name__, flush=True)
    return None


user = read("1. Учётка токена", "/api/users/me?fields=login,name")
if user is not None:
    print(redact(json.dumps(user, ensure_ascii=False)), flush=True)

issue = read("2. Доступ к " + issue_id,
             "/api/issues/" + quote(issue_id, safe="") + "?fields=id,idReadable,summary,project(id,name)")
if issue is not None:
    print(redact(json.dumps(issue, ensure_ascii=False)), flush=True)
    fields = "idReadable,customFields(name,value(name,localizedName,presentation,text))"
    details = read("3. Поля родительской задачи",
                   "/api/issues/" + quote(issue_id, safe="") + "?fields=" + quote(fields, safe=",()"))
    if details is not None:
        relevant = [field for field in details.get("customFields") or []
                    if field.get("name") in {"Направление", "Дашборд КХД/Направление", settings.get("direction_field")}]
        print(redact(json.dumps(relevant, ensure_ascii=False, indent=2)), flush=True)

print("\n401: запрос не авторизован; проверьте токен и его действительность.")
print("404 для задачи: проверьте номер, сервер и доступ учётки токена к задаче.")
print("200 для задачи: задача доступна; далее проверяем чтение её полей.")
PY
