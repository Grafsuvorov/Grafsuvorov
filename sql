
[root@rgm-s-dwhapp01 table-dependency-viewer]# docker compose logs --since=3h api | grep 'prototype-review/                   run-status/' | tail -20
table-dependency-viewer-api-1  | INFO:     172.22.0.3:60362 - "GET /api/admin/prototype-review/run-status/1                   158ace7b363465f9f40c191c1314deb HTTP/1.1" 200 OK
table-dependency-viewer-api-1  | INFO:     172.22.0.3:60370 - "GET /api/admin/prototype-review/run-status/1                   158ace7b363465f9f40c191c1314deb HTTP/1.1" 200 OK
table-dependency-viewer-api-1  | INFO:     172.22.0.3:60374 - "GET /api/admin/prototype-review/run-status/1                   158ace7b363465f9f40c191c1314deb HTTP/1.1" 200 OK
table-dependency-viewer-api-1  | INFO:     172.22.0.3:60378 - "GET /api/admin/prototype-review/run-status/1                   158ace7b363465f9f40c191c1314deb HTTP/1.1" 200 OK
table-dependency-viewer-api-1  | INFO:     172.22.0.3:60388 - "GET /api/admin/prototype-review/run-status/1                   158ace7b363465f9f40c191c1314deb HTTP/1.1" 200 OK
table-dependency-viewer-api-1  | INFO:     172.22.0.3:60392 - "GET /api/admin/prototype-review/run-status/1                   158ace7b363465f9f40c191c1314deb HTTP/1.1" 200 OK
table-dependency-viewer-api-1  | INFO:     172.22.0.3:60400 - "GET /api/admin/prototype-review/run-status/1                   158ace7b363465f9f40c191c1314deb HTTP/1.1" 200 OK
table-dependency-viewer-api-1  | INFO:     172.22.0.3:60406 - "GET /api/admin/prototype-review/run-status/1                   158ace7b363465f9f40c191c1314deb HTTP/1.1" 200 OK
table-dependency-viewer-api-1  | INFO:     172.22.0
