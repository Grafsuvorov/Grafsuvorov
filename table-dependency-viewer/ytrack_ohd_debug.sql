# Диагностика владельца OHD_YOUTRACK_TOKEN.
# Выполнить в терминале сервера из /root/table-dependency-viewer.
# Это команда Bash, не SQL-запрос для DBeaver.
# Выполняется только GET /api/users/me; токен не выводится.

docker compose exec -T api python -c 'from api import config; from api.services.prototype_review_ohd import ohd_settings; from api.services.prototype_review import _normalize_bool; from api.services.entity_dev_meta import _urlopen_without_proxy; from urllib.request import Request; s=ohd_settings(); r=_urlopen_without_proxy(Request(config.YOUTRACK_URL.rstrip("/")+"/api/users/me?fields=login,name", headers={"Authorization":"Bearer "+s["youtrack_token"]}), timeout=15, ssl_verify=_normalize_bool(config.YOUTRACK_SSL_VERIFY)); print(r.read().decode())'
