tail -n +2 "$0" | tr -d '\015' | bash -s -- "$@"; exit "${PIPESTATUS[2]}" # Normalize CRLF before executing the script.
# Диагностика доступа OHD_YOUTRACK_TOKEN к родительской задаче.
# Это Bash-команда, не SQL-запрос для DBeaver.
# Запуск из /root/table-dependency-viewer: bash ytrack_ohd_debug.sql
# Только GET-запросы; значения токенов не выводятся.

docker compose exec -T api python - <<'PY'
import json
from urllib.error import HTTPError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request
from api import config
from api.services.prototype_review_ohd import ohd_settings
from api.services.prototype_review import _normalize_bool
from api.services.entity_dev_meta import _urlopen_without_proxy

settings = ohd_settings()
token = settings.get("youtrack_token") or ""
base = config.YOUTRACK_URL.rstrip("/")
issue_id = "SDS-558"
server = urlsplit(base)
print("Сервер YouTrack:", server.hostname, "базовый путь:", server.path or "/", flush=True)
print("Диагностика: lookup-v3", flush=True)
print("Проект ОХД в настройках:", settings.get("youtrack_project_id"), settings.get("youtrack_project"), flush=True)
print("OHD_YOUTRACK_TOKEN:", "задан" if token else "ПУСТО", flush=True)
if not token:
    print("Задайте OHD_YOUTRACK_TOKEN в окружении API и пересоздайте контейнер.")
    raise SystemExit(2)
if token.lower().startswith("bearer ") or "\n" in token or "\r" in token:
    print("Неверный формат токена: укажите только значение токена без Bearer и переводов строки.")
    raise SystemExit(2)


def redact(value):
    return str(value).replace(token, "***")


statuses = {}


def read(label, path):
    print("\n" + label, flush=True)
    request = Request(base + path, headers={"Authorization": "Bearer " + token, "Accept": "application/json", "Cache-Control": "no-cache"})
    try:
        with _urlopen_without_proxy(request, timeout=15,
                                   ssl_verify=_normalize_bool(config.YOUTRACK_SSL_VERIFY)) as response:
            data = json.loads(response.read().decode("utf-8") or "{}")
        statuses[label] = 200
        print("HTTP 200", flush=True)
        return data
    except HTTPError as error:
        statuses[label] = error.code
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

project_id = str(settings.get("youtrack_project_id") or "")
if project_id:
    project = read("2. Настроенный проект ОХД",
                   "/api/admin/projects/" + quote(project_id, safe="") + "?fields=id,name,shortName")
    if project is not None:
        print(redact(json.dumps(project, ensure_ascii=False)), flush=True)

issue_fields = "id,idReadable,summary,project(id,name,shortName)"
issue_label = "3. Прямое чтение " + issue_id
issue = read(issue_label,
             "/api/issues/" + quote(issue_id, safe="") + "?" + urlencode({"fields": issue_fields}))
if issue is not None:
    print(redact(json.dumps(issue, ensure_ascii=False)), flush=True)

found = read("4. Поиск " + issue_id,
             "/api/issues?" + urlencode({"query": issue_id, "fields": issue_fields, "$top": 10}))
if found is not None:
    print(redact(json.dumps(found, ensure_ascii=False, indent=2)), flush=True)
exact = [item for item in found or [] if isinstance(item, dict)
         and str(item.get("idReadable") or "").casefold() == issue_id.casefold()] if isinstance(found, list) else []

if issue is None and not exact and project_id:
    seen = {}
    complete = False
    offset = 0
    for page in range(50):
        batch = read("5. Список задач SDS, страница " + str(page + 1),
                     "/api/admin/projects/" + quote(project_id, safe="") + "/issues?"
                     + urlencode({"fields": issue_fields, "$top": 100, "$skip": offset}))
        if not isinstance(batch, list):
            print("Список получен не полностью: запрос не вернул массив задач.", flush=True)
            break
        if not batch:
            complete = True
            break
        fresh = {str(item.get("id") or item.get("idReadable")): item for item in batch
                 if isinstance(item, dict) and (item.get("id") or item.get("idReadable"))}
        if not fresh.keys() - seen.keys():
            print("API повторил страницу: пагинация не подтверждена, список неполный.", flush=True)
            break
        seen.update(fresh)
        exact = [item for item in seen.values() if str(item.get("idReadable") or "").casefold() == issue_id.casefold()]
        if exact:
            print("Найдена точная задача в списке проекта:", redact(json.dumps(exact, ensure_ascii=False)), flush=True)
            break
        offset += len(batch)
    else:
        print("Достигнут лимит 50 страниц; список неполный.", flush=True)
    print("Получено уникальных задач:", len(seen), "полный список:", complete, flush=True)
    prefix = issue_id.rsplit("-", 1)[0] + "-"
    numbered = sorted((item for item in seen.values()
                       if str(item.get("idReadable") or "").startswith(prefix)
                       and str(item["idReadable"])[len(prefix):].isdigit()),
                      key=lambda item: int(str(item["idReadable"])[len(prefix):]))
    print("10 наибольших доступных номеров:", redact(json.dumps(numbered[-10:], ensure_ascii=False)), flush=True)
    if complete and not exact:
        print("В полном списке доступных этому токену задач проекта точного номера нет.", flush=True)

if issue is None and len(exact) == 1 and exact[0].get("id"):
    internal_id = str(exact[0]["id"])
    candidate = read("6. Чтение найденной задачи по внутреннему ID " + internal_id,
                     "/api/issues/" + quote(internal_id, safe="") + "?" + urlencode({"fields": issue_fields}))
    if candidate is not None:
        print(redact(json.dumps(candidate, ensure_ascii=False)), flush=True)
        if str(candidate.get("idReadable") or "").casefold() == issue_id.casefold():
            issue = candidate
        else:
            print("Номер найденной задачи не совпадает; её поля не используются.", flush=True)

if issue is not None:
    fields = "idReadable,customFields(name,value(name,localizedName,presentation,text))"
    reference = str(issue.get("id") or issue_id)
    details = read("7. Поля родительской задачи",
                   "/api/issues/" + quote(reference, safe="") + "?" + urlencode({"fields": fields}))
    if details is not None:
        relevant = [field for field in details.get("customFields") or []
                    if field.get("name") in {"Направление", "Дашборд КХД/Направление", settings.get("direction_field")}]
        print(redact(json.dumps(relevant, ensure_ascii=False, indent=2)), flush=True)

if 401 in statuses.values():
    print("\nЕсть ответ 401: соответствующий запрос не авторизован. Проверьте токен и его действительность.")
if statuses.get(issue_label) == 404:
    if issue is not None:
        print("\nПрямое чтение по номеру вернуло 404, но точная задача прочитана по внутреннему ID.")
    elif exact:
        print("\nПоиск нашёл точный номер, но чтение задачи не подтвердилось. Сравните ответы выше.")
    else:
        print("\nПрямое чтение, поиск и список проекта не подтвердили чтение задачи. Причину нужно сверить с доступом и данными YouTrack.")
        print("Сравните полную ссылку задачи в браузере, проект и номера задач в списке выше.")
if issue is not None:
    print("\nЗадача доступна; результат чтения полей указан выше.")
PY
