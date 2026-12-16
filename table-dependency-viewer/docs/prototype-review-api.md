# API Prototype Review: задачи по MR и STG

Пользователь может запускать проверки и создавать задачи через API приложения без открытия интерфейса. Используются те же обработчики, серверные подключения, GitLab/YouTrack-настройки и правила заполнения, что и на странице Prototype Review. Это создание задачи и MR, а не автоматический релиз.

## Доступ и адрес

Нужны активная учётная запись приложения и доступ к его адресу по сети. Для приведённых методов достаточно авторизации: роль `admin` не требуется, несмотря на `/api/admin/` в URL. Вход — через email и пароль приложения, не через токен YouTrack или GitLab.

- Через фронтенд: `http://APP_HOST:15312` либо обычный адрес приложения. `/auth/` и `/api/` проксируются в API.
- Напрямую: `http://APP_HOST:5312` (порты могут быть изменены в `.env`).
- Swagger: `http://APP_HOST:5312/docs`.
- OpenAPI JSON: `http://APP_HOST:5312/openapi.json`.

На адресе фронтенда `/docs` сейчас не проксируется в backend; для Swagger нужен адрес API. Если снаружи настроен HTTPS/reverse proxy, используйте его доступный адрес.

Во всех рабочих запросах нужен заголовок:

```http
Authorization: Bearer <access_token>
Content-Type: application/json
```

Получить токен:

```http
POST /auth/login
```

```json
{"email": "user@rusal.com", "password": "ПАРОЛЬ_ПРИЛОЖЕНИЯ"}
```

Ответ содержит `access_token`, `role`, `email`, `username`. При истечении токена выполните вход повторно. Серверные токены GitLab/YouTrack клиенту не передаются.

## Готовая коллекция Postman

Импортируйте [prototype-review.postman_collection.json](api/prototype-review.postman_collection.json).

В переменных коллекции заполните:

| Переменная | Значение |
|---|---|
| `api_base` | Адрес приложения/API без завершающего `/` и без `/api` |
| `email`, `password` | Учётная запись приложения |
| `mode` | `khd` или `ohd` |
| `mr_url` | Ссылка на MR/diffs для сценария с MR |
| `entity_name` | Сущность/расписание КХД, например `TRANSPORTATION`; для ОХД не требуется |
| `direction` | Непустое значение «Дашборд КХД/Направление», используемое в задаче |
| `issue_summary` | Заголовок задачи |
| `release_date` | Необязательно, `YYYY-MM-DD` |
| `parent_issue` | Необязательно, номер родительской задачи |

Используйте локальные значения переменных; не экспортируйте коллекцию с заполненными паролем и access token.

Запускайте запросы вручную по выбранному сценарию. **Не запускайте всю коллекцию через Runner:** запросы 6, 7 и 8 — альтернативы, каждый создаёт реальную задачу.

- MR: **1 → 3 → 4 (до completed) → 6**.
- Одна или несколько STG: **1 → 2 → 5 (отдельно для каждой таблицы) → 7**.
- Общая задача MR + STG: **1 → 3 → 4 (до completed) → 2 → 5 (для каждой STG) → 8**. Генерацию STG также можно выполнить до review MR.

Запрос 4 сохраняет подготовленный `review_items_json`, запрос 5 накапливает `source_loads_json`. При повторной генерации того же target запись заменяется. Чтобы начать новый набор STG, вручную установите `source_loads_json=[]`; чтобы исключить таблицу, удалите её запись из массива. При смене контура очистите этот массив и выполните проверку нового MR.

В запросе 5 обязательно замените демонстрационные таблицу, поля и `server_id` на свои. Это не dry run: функция создаёт/пересоздаёт таблицу и загружает данные в DEV.

## Методы

Префикс всех методов ниже: `/api/admin/prototype-review`.

| Метод | Путь | Назначение |
|---|---|---|
| POST | `/run-start` | Запустить асинхронную проверку MR; возвращает `job_id` |
| GET | `/run-status/{job_id}` | Статус запуска, статусы объектов и итоговый результат |
| POST | `/check-table` | Перепроверить строки/дубли по новым ключам; SQL MR не запускается |
| POST | `/create-issue` | Создать одну задачу по MR или набору STG |
| POST | `/create-combined-issue` | Создать одну задачу по MR и набору STG вместе |
| GET | `/source-load/servers?mode=khd` | Получить доступные `server_id` выбранного контура |
| GET | `/source-load/tables?target_schema=stg&mode=khd` | Получить таблицы target |
| GET | `/source-load/table-details?target_schema=stg&target_table=NAME&mode=khd` | Параметры из dbt/ETL YAML и поля DEV-таблицы |
| POST | `/source-load/run` | Сгенерировать и загрузить одну STG-таблицу |
| POST | `/source-load/create-issue` | Старый метод создания задачи по одной STG; для новых интеграций используйте `/create-issue` и `source_loads` |

Параметр `mode` передаётся в JSON для POST и в query string для справочников. Для ОХД замените `khd` на `ohd`.

## Сценарий MR

### 1. Запуск

```http
POST /api/admin/prototype-review/run-start
```

```json
{
  "mode": "khd",
  "mr_input": "https://GITLAB/NAMESPACE/PROJECT/-/merge_requests/123/diffs",
  "entity_name": "TRANSPORTATION",
  "create_issue": false
}
```

Ответ:

```json
{"status": "queued", "job_id": "32-символьный-id"}
```

Проверка выполняет SQL в DEV выбранного контура. `create_issue` оставьте `false`: задача создаётся отдельным запросом.

### 2. Получение результата

```http
GET /api/admin/prototype-review/run-status/<job_id>
```

Опрос — примерно раз в секунду. Статусы запуска: `queued`, `running`, `completed`, `error`.

- `item_statuses` — текущие этапы объектов; `item_id_aliases` — сопоставления исправленных ID при перезапуске.
- `status=error` — смотрите `error`.
- `status=completed` — смотрите `result.status`, `result.review_items`, `result.validation_errors` и предупреждения. Само завершение не означает отсутствие ошибок SQL/дублей.
- `result.mapping_required=true` — сначала нужно сопоставить SQL-алгоритмы сущностям; результат содержит `mapping_groups`. Можно сделать это в интерфейсе или передать `sql_variant_mappings` в следующий `/run-start`.

Для новых объектов могут потребоваться сущность и ключи. Ключи можно передать в `/run-start` через `item_overrides`, используя ID из результата:

```json
{
  "mode": "khd",
  "mr_input": "https://GITLAB/NAMESPACE/PROJECT/-/merge_requests/123",
  "entity_name": "TRANSPORTATION",
  "item_overrides": [
    {"item_id": "dm.example::TABLE", "key_attributes": ["id"]}
  ]
}
```

Для выборочного повторного запуска дополнительно передайте `selected_item_ids`. Он возвращает результаты выбранных объектов; клиенту нужно объединить их с сохранёнными результатами остальных. Простая коллекция Postman ориентирована на полный запуск и не выполняет такое объединение автоматически.

### 3. Создание задачи

```http
POST /api/admin/prototype-review/create-issue
```

В теле нужны `mode`, `mr_input`, `direction`, заголовок и массив `review_items`, подготовленный из результата review. Коллекция делает преобразование автоматически; для собственной интеграции:

- Сохраните `item_id`, `target_fqn`, `path`, `paths`, `sql_fingerprint`, `sql_variant_mode`, `variant_key`, `object_type`, `table_id`, `is_new`.
- Передайте `entity_name` (несколько сущностей — через запятую), `key_attributes`, `scd_type`, `version_key`, `filter`, `null_conditions` и необходимые настройки ClickHouse/стендов.
- Перенесите `checks.row_count` в `row_count`, `checks.duplicate_groups` в `duplicate_groups`, `duration_sec` — без изменения.
- Для SCD2 заполните `version_key`. Для КХД и ОХД заполните сущность; несколько сущностей передавайте через запятую.
- `yaml_content` не нужно собирать вручную: при создании задачи приложение подготавливает metadata.

Не подменяйте `review_items` одним именем таблицы и не выбрасывайте `sql_fingerprint`: по нему сервер проверяет, не изменился ли SQL после review. Если SQL изменился — повторите review.

## Сценарий STG

### 1. Получить серверы

```http
GET /api/admin/prototype-review/source-load/servers?mode=khd
```

Ответ: `{"items":[...]}`. Выберите `server_id` из своего контура.

### 2. Сгенерировать каждую таблицу

```http
POST /api/admin/prototype-review/source-load/run
```

```json
{
  "mode": "khd",
  "target_schema": "stg",
  "target_table": "RAL_ZAL_RESIDUES",
  "source_schema": "SAPSR3",
  "source_table": "ZAL_RESIDUES",
  "server_id": 1,
  "fields": "MANDT,GJAHR,PORT",
  "source_filter": "\"MANDT\" = '700'",
  "distribution_field": "RN",
  "primary_key": "MANDT, GJAHR, PORT",
  "entity_name": "TRANSPORTATION"
}
```

Допустимые схемы — `stg` и `dict_stg`. Для всех полей источника используйте `fields="ALL"`. В КХД и ОХД `entity_name` обязателен. Переданные сущности сохраняются списком в `relation.entity`. Теги STG ОХД содержат схему, сущности и алиас сервера в одинарных кавычках; теги КХД — схему и сущности. Необязательный `source_filter` сохраняется в dbt YAML источника; первичная генерация в DEV использует прежний вызов функции.

В ответе проверьте `status="ok"`; сохраните `recreate_sql`, `insert_sql`, `truncate_sql`, `yaml_content`, `yaml_contents`, `fields`. `notices` — диагностический вывод; его не добавляют к SQL. Ответ с `status="error"` не подходит для создания задачи, даже при HTTP 200.

Повторите запрос для остальных таблиц. Каждый запрос синхронный и реально выполняет функцию загрузки.

### 3. Одна задача на весь набор

```http
POST /api/admin/prototype-review/create-issue
```

```json
{
  "mode": "khd",
  "mr_input": "",
  "issue_summary": "Добавить STG-таблицы",
  "direction": "ЗНАЧЕНИЕ_НАПРАВЛЕНИЯ",
  "review_items": [],
  "expected_source_load_count": 2,
  "source_loads": [
    {
      "mode": "khd", "target_schema": "stg", "target_table": "RAL_ZAL_RESIDUES",
      "source_schema": "SAPSR3", "source_table": "ZAL_RESIDUES", "server_id": 1,
      "fields": "MANDT,GJAHR,PORT", "primary_key": "MANDT, GJAHR, PORT",
      "distribution_field": "RN", "entity_name": "TRANSPORTATION", "load_status": "ok",
      "recreate_sql": "RECREATE_SQL_ИЗ_ОТВЕТА_ПЕРВОЙ_ГЕНЕРАЦИИ",
      "yaml_content": "YAML_CONTENT_ИЗ_ОТВЕТА_ПЕРВОЙ_ГЕНЕРАЦИИ",
      "yaml_contents": {}
    },
    {
      "mode": "khd", "target_schema": "stg", "target_table": "SECOND_TABLE",
      "source_schema": "SAPSR3", "source_table": "SECOND_SOURCE", "server_id": 1,
      "fields": "ID", "primary_key": "ID", "distribution_field": "RN",
      "entity_name": "TRANSPORTATION", "load_status": "ok",
      "recreate_sql": "RECREATE_SQL_ИЗ_ОТВЕТА_ВТОРОЙ_ГЕНЕРАЦИИ",
      "yaml_content": "YAML_CONTENT_ИЗ_ОТВЕТА_ВТОРОЙ_ГЕНЕРАЦИИ",
      "yaml_contents": {}
    }
  ]
}
```

Это шаблон: имена, параметры и строки-заглушки SQL/YAML замените данными своих успешных генераций. Передавайте исходное тело `/source-load/run` плюс `recreate_sql`, `insert_sql`, `truncate_sql`, `yaml_content`, `yaml_contents` из ответа и `load_status="ok"`. Коллекция собирает эти объекты в `source_loads_json` автоматически. `expected_source_load_count` должен совпадать с длиной массива.

## Общая задача MR + STG

Используйте `/create-combined-issue`: в одном JSON передайте проверенные `review_items`, `mr_input` и все успешные `source_loads`. Дополнительно обязательны `task_kind="combined"` и `expected_source_load_count`. Коллекция содержит отдельный запрос 8 для этого сценария. Одна и та же таблица не должна одновременно присутствовать как STG и объект diff.

## Результат создания и повторные запросы

Успех создания задачи проверяется по `issue.issue_id` и `issue.link`. Для публикации дополнительно проверьте `meta_error`, `meta_mr_error`, `dbt_registry_error`, а также `meta_mr` и `dbt_registry`. API может вернуть HTTP 200 с созданной YouTrack-задачей, но ошибкой публикации MR.

Не повторяйте автоматически POST создания задачи или генерации STG после тайм-аута. Идемпотентного ключа для этих методов сейчас нет: задача могла уже создаться, а SQL — выполниться. Сначала проверьте YouTrack, GitLab и состояние операции. Для длительных синхронных операций настройте тайм-ауты HTTP-клиента и прокси; для MR используйте именно асинхронный `/run-start`.

Состояния review хранятся в памяти API. Перезапуск контейнера теряет `job_id`; сохраните полученный результат на стороне клиента. Сохранение переменных Postman не восстанавливает потерянный серверный запуск.

В КХД SQL и STG выполняются в `DEV_DATABASE_URL`, в ОХД — только в `OHD_DEV_DATABASE_URL`. Сервисная учётная запись БД и токены GitLab/YouTrack берутся из настроек сервера. Получателем задачи, MR и уведомлений управляет та же логика приложения, что и при работе через интерфейс.

Для `/source-load/table-details` параметры существующих объектов с `on_dbt=true` берутся из dbt registry YAML; для legacy-сущностей КХД — из ETL YAML/SQL. ОХД читает свой dbt registry. Поле `fields` существующей таблицы берётся только из DEV-колонок, без `DTTM_INSERTED`, `DTTM_UPDATED`, `JOB_NAME`, `DELETED_FLAG`, `IS_ACTUAL`, `RN`. `fields_source=dev` означает физические колонки, `unspecified` — таблицы ещё нет и используется `ALL`. `metadata_source=dbt|etl|none` указывает источник остальных параметров.


При генерации `/source-load/run` возвращается `change_snapshot: {"existed": true, "fields": ["ID", "OLD_FIELD"]}` — состояние DEV до вызова функции. Сохраните первый снимок карточки и передайте его в соответствующем элементе `source_loads` при создании задачи; результат повторной генерации не должен заменять исходный снимок. Необязательный `change_comment` содержит пояснение аналитика для релиза. API использует эти сведения для описания, а не для изменения SQL или определения порядка выполнения.


В dbt КХД и ОХД publication размещает файлы в `models_metadata/schema/entity`. Первая сущность определяется сортировкой имён; остальные получают `relation.path: schema/FIRST_ENTITY/schema.table.yml`. В payload по-прежнему передаются entity_name/entity_names, новые поля запроса не нужны. Чтение параметров совместимо с прежними путями. При обновлении объекта результат `dbt_registry.files` включает create/update новых путей и delete старых; всё публикуется одним коммитом. Для схем STG с JDBC SQL вызова функции в dbt не создаётся.
