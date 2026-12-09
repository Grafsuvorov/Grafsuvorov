[root@rgm-s-dwhapp01 table-dependency-viewer]# docker compose exec -T api python -c 'from api import config; from api.serv           ices.prototype_review_ohd import ohd_settings; from api.services.prototype_review import _normalize_bool; from api.service           s.entity_dev_meta import _urlopen_without_proxy; from urllib.request import Request; s=ohd_settings(); r=_urlopen_without_           proxy(Request(config.YOUTRACK_URL.rstrip("/")+"/api/users/me?fields=login,name", headers={"Authorization":"Bearer "+s["you           track_token"]}), timeout=15, ssl_verify=_normalize_bool(config.YOUTRACK_SSL_VERIFY)); print(r.read().decode())'
Traceback (most recent call last):
                                    File "<string>", line 1, in <module>
                                                                          File "/app/api/services/entity_dev_meta.py", lin           e 988, in _urlopen_without_proxy
                                    return opener.open(req, timeout=timeout)
                                                                                       ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
                                                                                                                                     File "/usr/local/lib/python3.11/urllib/request.py", line 525, in open
                                                                         response = meth(req, response)
                                                                                                                      ^^^^           ^^^^^^^^^^^^^^^
                 File "/usr/local/lib/python3.11/urllib/request.py", line 634, in http_response
                                                                                                   response = self.parent.           error(
                     ^^^^^^^^^^^^^^^^^^
                                         File "/usr/local/lib/python3.11/urllib/request.py", line 563, in error
                                                                                                                   return            self._call_chain(*args)
                                  ^^^^^^^^^^^^^^^^^^^^^^^
                                                           File "/usr/local/lib/python3.11/urllib/request.py", line 496, i           n _call_chain
                 result = func(*args)
                                                  ^^^^^^^^^^^
                                                               File "/usr/local/lib/python3.11/urllib/request.py", line 64           3, in http_error_default
                            raise HTTPError(req.full_url, code, msg, hdrs, fp)
                                                                              urllib.error.HTTPError: HTTP Error 401: Unau           thorized
[root@rgm-s-dwhapp01 table-dependency-viewer]#
