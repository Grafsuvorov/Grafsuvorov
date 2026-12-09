
ytrack_ohd_debug.sql: line 5: $'\r': command not found
')rack_ohd_debug.sql: line 72: warning: here-document at line 6 delimited by end-of-file (wanted `PY
Сервер YouTrack: yt.rusal.ru
OHD_YOUTRACK_TOKEN: задан

1. Учётка токена
HTTP 200
{"login": "tech_dwh", "name": "tech_dwh", "$type": "Me"}

2. Доступ к SDS-558
HTTP 404 {"error":"Not Found","error_description":"Entity with id SDS-558 not found"}

401: запрос не авторизован; проверьте токен и его действительность.
404 для задачи: проверьте номер, сервер и доступ учётки токена к задаче.
200 для задачи: задача доступна; далее проверяем чтение её полей.
Traceback (most recent call last):
  File "<stdin>", line 66, in <module>
NameError: name 'PY' is not defined
