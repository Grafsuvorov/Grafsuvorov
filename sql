вот задача https://yt.rusal.ru/issue/SDS-558
Сервер YouTrack: yt.rusal.ru
OHD_YOUTRACK_TOKEN: задан

1. Учётка токена
HTTP 200
{"login": "tech_dwh", "name": "tech_dwh", "$type": "Me"}

2. Доступ к SDS-558
HTTP 404 {"error":"Not Found","error_description":"Entity with id SDS-558 not found"}

Токен действующий, но задача не найдена или недоступна этой учётке.
Проверьте номер, сервер и доступ учётки токена к задаче, включая ограничения видимости.
[root@rgm-s-dwhapp01 scripts]# bash ytrack_ohd_debug.sql
Сервер YouTrack: yt.rusal.ru базовый путь: /
Диагностика: lookup-v2
Проект ОХД в настройках: 0-83 ОХД - Общее Хранилище Данных (Данные партнеров)
OHD_YOUTRACK_TOKEN: задан

1. Учётка токена
HTTP 200
{"login": "tech_dwh", "name": "tech_dwh", "$type": "Me"}

2. Настроенный проект ОХД
HTTP 200
{"shortName": "SDS", "name": "ОХД - Общее Хранилище Данных (Данные партнеров)", "id": "0-83", "$type": "Project"}

3. Прямое чтение SDS-558
HTTP 404 {"error":"Not Found","error_description":"Entity with id SDS-558 not found"}

4. Поиск SDS-558
HTTP 200
[
  {
    "summary": "Согласовать ТЗ 558",
    "idReadable": "DWH-17308",
    "project": {
      "shortName": "DWH",
      "name": "КХД",
      "id": "0-30",
      "$type": "Project"
    },
    "id": "2-137865",
    "$type": "Issue"
  },
  {
    "summary": "взять в работу тз 558",
    "idReadable": "DWH-17314",
    "project": {
      "shortName": "DWH",
      "name": "КХД",
      "id": "0-30",
      "$type": "Project"
    },
    "id": "2-138006",
    "$type": "Issue"
  },
  {
    "summary": "Supply chain - СГП (Добавление полей)",
    "idReadable": "DWH-5772",
    "project": {
      "shortName": "DWH",
      "name": "КХД",
      "id": "0-30",
      "$type": "Project"
    },
    "id": "2-26042",
    "$type": "Issue"
  },
  {
    "summary": "Новый дашборд - Ежедневная отгрузка на внутренний рынок",
    "idReadable": "DWH-6084",
    "project": {
      "shortName": "DWH",
      "name": "КХД",
      "id": "0-30",
      "$type": "Project"
    },
    "id": "2-27844",
    "$type": "Issue"
  },
  {
    "summary": "Тестирование тз 307+310 витрина \"Отклонения между датой регитрации и датой начала_окончания хранения\"",
    "idReadable": "DWH-9098",
    "project": {
      "shortName": "DWH",
      "name": "КХД",
      "id": "0-30",
      "$type": "Project"
    },
    "id": "2-45501",
    "$type": "Issue"
  },
  {
    "summary": "протестировать работоспособность ДАШБОРДА по оборотной ведомости",
    "idReadable": "DWH-6051",
    "project": {
      "shortName": "DWH",
      "name": "КХД",
      "id": "0-30",
      "$type": "Project"
    },
    "id": "2-27665",
    "$type": "Issue"
  },
  {
    "summary": "Макет Рентабельность от 12.03.26",
    "idReadable": "DWH-11079",
    "project": {
      "shortName": "DWH",
      "name": "КХД",
      "id": "0-30",
      "$type": "Project"
    },
    "id": "2-58688",
    "$type": "Issue"
  },
  {
    "summary": "PR 0040 Добавить показатель БП для \"Отгрузки ГП\"",
    "idReadable": "KPID-1097",
    "project": {
      "shortName": "KPID",
      "name": "КХД. KPI Dashboards",
      "id": "0-195",
      "$type": "Project"
    },
    "id": "2-58889",
    "$type": "Issue"
  },
  {
    "summary": "статистика в Supply chain - добавление вагонов",
    "idReadable": "DWH-6829",
    "project": {
      "shortName": "DWH",
      "name": "КХД",
      "id": "0-30",
      "$type": "Project"
    },
    "id": "2-32184",
    "$type": "Issue"
  },
  {
    "summary": "LE-0021 Оборотный капитал – Глинозем. (Порт РФ)",
    "idReadable": "DWH-16287",
    "project": {
      "shortName": "DWH",
      "name": "КХД",
      "id": "0-30",
      "$type": "Project"
    },
    "id": "2-91226",
    "$type": "Issue"
  }
]

5. Первые 5 доступных задач настроенного проекта
HTTP 200
[
  {
    "summary": "Дашборд движения судов из NextVoyage",
    "idReadable": "SDS-5",
    "project": {
      "shortName": "SDS",
      "name": "ОХД - Общее Хранилище Данных (Данные партнеров)",
      "id": "0-83",
      "$type": "Project"
    },
    "id": "2-2433",
    "$type": "Issue"
  },
  {
    "summary": "lte модель данных",
    "idReadable": "SDS-4",
    "project": {
      "shortName": "SDS",
      "name": "ОХД - Общее Хранилище Данных (Данные партнеров)",
      "id": "0-83",
      "$type": "Project"
    },
    "id": "2-6858",
    "$type": "Issue"
  },
  {
    "summary": "График долгосрочной аренды (HIRE_Long)",
    "idReadable": "SDS-1",
    "project": {
      "shortName": "SDS",
      "name": "ОХД - Общее Хранилище Данных (Данные партнеров)",
      "id": "0-83",
      "$type": "Project"
    },
    "id": "2-6984",
    "$type": "Issue"
  },
  {
    "summary": "Сравнение Baltic Indexes и фактических ставок по заказам",
    "idReadable": "SDS-2",
    "project": {
      "shortName": "SDS",
      "name": "ОХД - Общее Хранилище Данных (Данные партнеров)",
      "id": "0-83",
      "$type": "Project"
    },
    "id": "2-6986",
    "$type": "Issue"
  },
  {
    "summary": "BUNKER  Учет расходов на топливо и сопоставление с рынком",
    "idReadable": "SDS-3",
    "project": {
      "shortName": "SDS",
      "name": "ОХД - Общее Хранилище Данных (Данные партнеров)",
      "id": "0-83",
      "$type": "Project"
    },
    "id": "2-7005",
    "$type": "Issue"
  }
]

Прямое чтение и поиск не подтвердили задачу. Это ещё не доказывает проблему прав.
Сравните полную ссылку задачи в браузере, проект и номера задач в списке выше.
