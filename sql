 0, in _load_unlocked
table-dependency-viewer-api-1  |   File "<frozen importlib._bootstrap_external>"               , line 940, in exec_module
table-dependency-viewer-api-1  |   File "<frozen importlib._bootstrap>", line 24               1, in _call_with_frames_removed
table-dependency-viewer-api-1  |   File "/app/api/main.py", line 154, in <module               >
table-dependency-viewer-api-1  |     from .services.dev_meta import (
table-dependency-viewer-api-1  | ImportError: cannot import name 'preserve_click               _schedule' from 'api.services.dev_meta' (/app/api/services/dev_meta.py)
table-dependency-viewer-api-1  | Traceback (most recent call last):
table-dependency-viewer-api-1  |   File "/usr/local/bin/uvicorn", line 8, in <mo               dule>
table-dependency-viewer-api-1  |     sys.exit(main())
table-dependency-viewer-api-1  |              ^^^^^^
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /click/core.py", line 1653, in __call__
table-dependency-viewer-api-1  |     return self.main(*args, **kwargs)
table-dependency-viewer-api-1  |            ^^^^^^^^^^^^^^^^^^^^^^^^^^
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /click/core.py", line 1560, in main
table-dependency-viewer-api-1  |     rv = self.invoke(ctx)
table-dependency-viewer-api-1  |          ^^^^^^^^^^^^^^^^
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /click/core.py", line 1414, in invoke
table-dependency-viewer-api-1  |     return ctx.invoke(self.callback, **ctx.para               ms)
table-dependency-viewer-api-1  |            ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^               ^^^
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /click/core.py", line 911, in invoke
table-dependency-viewer-api-1  |     return callback(*args, **kwargs)
table-dependency-viewer-api-1  |            ^^^^^^^^^^^^^^^^^^^^^^^^^
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /uvicorn/main.py", line 468, in main
table-dependency-viewer-api-1  |     run(
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /uvicorn/main.py", line 643, in run
table-dependency-viewer-api-1  |     config.load_app()
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /uvicorn/config.py", line 435, in load_app
table-dependency-viewer-api-1  |     return import_from_string(self.app)
table-dependency-viewer-api-1  |            ^^^^^^^^^^^^^^^^^^^^^^^^^^^^
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /uvicorn/importer.py", line 19, in import_from_string
table-dependency-viewer-api-1  |     module = importlib.import_module(module_str               )
table-dependency-viewer-api-1  |              ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^               ^
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/importlib/__i               nit__.py", line 126, in import_module
table-dependency-viewer-api-1  |     return _bootstrap._gcd_import(name[level:],                package, level)
table-dependency-viewer-api-1  |            ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^               ^^^^^^^^^^^^^^^^
table-dependency-viewer-api-1  |   File "<frozen importlib._bootstrap>", line 12               04, in _gcd_import
table-dependency-viewer-api-1  |   File "<frozen importlib._bootstrap>", line 11               76, in _find_and_load
table-dependency-viewer-api-1  |   File "<frozen importlib._bootstrap>", line 11               47, in _find_and_load_unlocked
table-dependency-viewer-api-1  |   File "<frozen importlib._bootstrap>", line 69               0, in _load_unlocked
table-dependency-viewer-api-1  |   File "<frozen importlib._bootstrap_external>"               , line 940, in exec_module
table-dependency-viewer-api-1  |   File "<frozen importlib._bootstrap>", line 24               1, in _call_with_frames_removed
table-dependency-viewer-api-1  |   File "/app/api/main.py", line 154, in <module               >
table-dependency-viewer-api-1  |     from .services.dev_meta import (
table-dependency-viewer-api-1  | ImportError: cannot import name 'preserve_click               _schedule' from 'api.services.dev_meta' (/app/api/services/dev_meta.py)
table-dependency-viewer-api-1  | Traceback (most recent call last):
table-dependency-viewer-api-1  |   File "/usr/local/bin/uvicorn", line 8, in <mo               dule>
table-dependency-viewer-api-1  |     sys.exit(main())
table-dependency-viewer-api-1  |              ^^^^^^
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /click/core.py", line 1653, in __call__
table-dependency-viewer-api-1  |     return self.main(*args, **kwargs)
table-dependency-viewer-api-1  |            ^^^^^^^^^^^^^^^^^^^^^^^^^^
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /click/core.py", line 1560, in main
table-dependency-viewer-api-1  |     rv = self.invoke(ctx)
table-dependency-viewer-api-1  |          ^^^^^^^^^^^^^^^^
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /click/core.py", line 1414, in invoke
table-dependency-viewer-api-1  |     return ctx.invoke(self.callback, **ctx.para               ms)
table-dependency-viewer-api-1  |            ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^               ^^^
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /click/core.py", line 911, in invoke
table-dependency-viewer-api-1  |     return callback(*args, **kwargs)
table-dependency-viewer-api-1  |            ^^^^^^^^^^^^^^^^^^^^^^^^^
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /uvicorn/main.py", line 468, in main
table-dependency-viewer-api-1  |     run(
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /uvicorn/main.py", line 643, in run
table-dependency-viewer-api-1  |     config.load_app()
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /uvicorn/config.py", line 435, in load_app
table-dependency-viewer-api-1  |     return import_from_string(self.app)
table-dependency-viewer-api-1  |            ^^^^^^^^^^^^^^^^^^^^^^^^^^^^
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /uvicorn/importer.py", line 19, in import_from_string
table-dependency-viewer-api-1  |     module = importlib.import_module(module_str               )
table-dependency-viewer-api-1  |              ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^               ^
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/importlib/__i               nit__.py", line 126, in import_module
table-dependency-viewer-api-1  |     return _bootstrap._gcd_import(name[level:],                package, level)
table-dependency-viewer-api-1  |            ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^               ^^^^^^^^^^^^^^^^
table-dependency-viewer-api-1  |   File "<frozen importlib._bootstrap>", line 12               04, in _gcd_import
table-dependency-viewer-api-1  |   File "<frozen importlib._bootstrap>", line 11               76, in _find_and_load
table-dependency-viewer-api-1  |   File "<frozen importlib._bootstrap>", line 11               47, in _find_and_load_unlocked
table-dependency-viewer-api-1  |   File "<frozen importlib._bootstrap>", line 69               0, in _load_unlocked
table-dependency-viewer-api-1  |   File "<frozen importlib._bootstrap_external>"               , line 940, in exec_module
table-dependency-viewer-api-1  |   File "<frozen importlib._bootstrap>", line 24               1, in _call_with_frames_removed
table-dependency-viewer-api-1  |   File "/app/api/main.py", line 154, in <module               >
table-dependency-viewer-api-1  |     from .services.dev_meta import (
table-dependency-viewer-api-1  | ImportError: cannot import name 'preserve_click               _schedule' from 'api.services.dev_meta' (/app/api/services/dev_meta.py)
table-dependency-viewer-api-1  | Traceback (most recent call last):
table-dependency-viewer-api-1  |   File "/usr/local/bin/uvicorn", line 8, in <mo               dule>
table-dependency-viewer-api-1  |     sys.exit(main())
table-dependency-viewer-api-1  |              ^^^^^^
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /click/core.py", line 1653, in __call__
table-dependency-viewer-api-1  |     return self.main(*args, **kwargs)
table-dependency-viewer-api-1  |            ^^^^^^^^^^^^^^^^^^^^^^^^^^
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /click/core.py", line 1560, in main
table-dependency-viewer-api-1  |     rv = self.invoke(ctx)
table-dependency-viewer-api-1  |          ^^^^^^^^^^^^^^^^
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /click/core.py", line 1414, in invoke
table-dependency-viewer-api-1  |     return ctx.invoke(self.callback, **ctx.para               ms)
table-dependency-viewer-api-1  |            ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^               ^^^
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /click/core.py", line 911, in invoke
table-dependency-viewer-api-1  |     return callback(*args, **kwargs)
table-dependency-viewer-api-1  |            ^^^^^^^^^^^^^^^^^^^^^^^^^
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /uvicorn/main.py", line 468, in main
table-dependency-viewer-api-1  |     run(
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /uvicorn/main.py", line 643, in run
table-dependency-viewer-api-1  |     config.load_app()
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /uvicorn/config.py", line 435, in load_app
table-dependency-viewer-api-1  |     return import_from_string(self.app)
table-dependency-viewer-api-1  |            ^^^^^^^^^^^^^^^^^^^^^^^^^^^^
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /uvicorn/importer.py", line 19, in import_from_string
table-dependency-viewer-api-1  |     module = importlib.import_module(module_str               )
table-dependency-viewer-api-1  |              ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^               ^
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/importlib/__i               nit__.py", line 126, in import_module
table-dependency-viewer-api-1  |     return _bootstrap._gcd_import(name[level:],                package, level)
table-dependency-viewer-api-1  |            ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^               ^^^^^^^^^^^^^^^^
table-dependency-viewer-api-1  |   File "<frozen importlib._bootstrap>", line 12               04, in _gcd_import
table-dependency-viewer-api-1  |   File "<frozen importlib._bootstrap>", line 11               76, in _find_and_load
table-dependency-viewer-api-1  |   File "<frozen importlib._bootstrap>", line 11               47, in _find_and_load_unlocked
table-dependency-viewer-api-1  |   File "<frozen importlib._bootstrap>", line 69               0, in _load_unlocked
table-dependency-viewer-api-1  |   File "<frozen importlib._bootstrap_external>"               , line 940, in exec_module
table-dependency-viewer-api-1  |   File "<frozen importlib._bootstrap>", line 24               1, in _call_with_frames_removed
table-dependency-viewer-api-1  |   File "/app/api/main.py", line 154, in <module               >
table-dependency-viewer-api-1  |     from .services.dev_meta import (
table-dependency-viewer-api-1  | ImportError: cannot import name 'preserve_click               _schedule' from 'api.services.dev_meta' (/app/api/services/dev_meta.py)
table-dependency-viewer-api-1  | Traceback (most recent call last):
table-dependency-viewer-api-1  |   File "/usr/local/bin/uvicorn", line 8, in <mo               dule>
table-dependency-viewer-api-1  |     sys.exit(main())
table-dependency-viewer-api-1  |              ^^^^^^
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /click/core.py", line 1653, in __call__
table-dependency-viewer-api-1  |     return self.main(*args, **kwargs)
table-dependency-viewer-api-1  |            ^^^^^^^^^^^^^^^^^^^^^^^^^^
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /click/core.py", line 1560, in main
table-dependency-viewer-api-1  |     rv = self.invoke(ctx)
table-dependency-viewer-api-1  |          ^^^^^^^^^^^^^^^^
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /click/core.py", line 1414, in invoke
table-dependency-viewer-api-1  |     return ctx.invoke(self.callback, **ctx.para               ms)
table-dependency-viewer-api-1  |            ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^               ^^^
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /click/core.py", line 911, in invoke
table-dependency-viewer-api-1  |     return callback(*args, **kwargs)
table-dependency-viewer-api-1  |            ^^^^^^^^^^^^^^^^^^^^^^^^^
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /uvicorn/main.py", line 468, in main
table-dependency-viewer-api-1  |     run(
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /uvicorn/main.py", line 643, in run
table-dependency-viewer-api-1  |     config.load_app()
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /uvicorn/config.py", line 435, in load_app
table-dependency-viewer-api-1  |     return import_from_string(self.app)
table-dependency-viewer-api-1  |            ^^^^^^^^^^^^^^^^^^^^^^^^^^^^
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /uvicorn/importer.py", line 19, in import_from_string
table-dependency-viewer-api-1  |     module = importlib.import_module(module_str               )
table-dependency-viewer-api-1  |              ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^               ^
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/importlib/__i               nit__.py", line 126, in import_module
table-dependency-viewer-api-1  |     return _bootstrap._gcd_import(name[level:],                package, level)
table-dependency-viewer-api-1  |            ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^               ^^^^^^^^^^^^^^^^
table-dependency-viewer-api-1  |   File "<frozen importlib._bootstrap>", line 12               04, in _gcd_import
table-dependency-viewer-api-1  |   File "<frozen importlib._bootstrap>", line 11               76, in _find_and_load
table-dependency-viewer-api-1  |   File "<frozen importlib._bootstrap>", line 11               47, in _find_and_load_unlocked
table-dependency-viewer-api-1  |   File "<frozen importlib._bootstrap>", line 69               0, in _load_unlocked
table-dependency-viewer-api-1  |   File "<frozen importlib._bootstrap_external>"               , line 940, in exec_module
table-dependency-viewer-api-1  |   File "<frozen importlib._bootstrap>", line 24               1, in _call_with_frames_removed
table-dependency-viewer-api-1  |   File "/app/api/main.py", line 154, in <module               >
table-dependency-viewer-api-1  |     from .services.dev_meta import (
table-dependency-viewer-api-1  | ImportError: cannot import name 'preserve_click               _schedule' from 'api.services.dev_meta' (/app/api/services/dev_meta.py)
table-dependency-viewer-api-1  | Traceback (most recent call last):
table-dependency-viewer-api-1  |   File "/usr/local/bin/uvicorn", line 8, in <mo               dule>
table-dependency-viewer-api-1  |     sys.exit(main())
table-dependency-viewer-api-1  |              ^^^^^^
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /click/core.py", line 1653, in __call__
table-dependency-viewer-api-1  |     return self.main(*args, **kwargs)
table-dependency-viewer-api-1  |            ^^^^^^^^^^^^^^^^^^^^^^^^^^
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /click/core.py", line 1560, in main
table-dependency-viewer-api-1  |     rv = self.invoke(ctx)
table-dependency-viewer-api-1  |          ^^^^^^^^^^^^^^^^
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /click/core.py", line 1414, in invoke
table-dependency-viewer-api-1  |     return ctx.invoke(self.callback, **ctx.para               ms)
table-dependency-viewer-api-1  |            ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^               ^^^
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /click/core.py", line 911, in invoke
table-dependency-viewer-api-1  |     return callback(*args, **kwargs)
table-dependency-viewer-api-1  |            ^^^^^^^^^^^^^^^^^^^^^^^^^
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /uvicorn/main.py", line 468, in main
table-dependency-viewer-api-1  |     run(
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /uvicorn/main.py", line 643, in run
table-dependency-viewer-api-1  |     config.load_app()
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /uvicorn/config.py", line 435, in load_app
table-dependency-viewer-api-1  |     return import_from_string(self.app)
table-dependency-viewer-api-1  |            ^^^^^^^^^^^^^^^^^^^^^^^^^^^^
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/site-packages               /uvicorn/importer.py", line 19, in import_from_string
table-dependency-viewer-api-1  |     module = importlib.import_module(module_str               )
table-dependency-viewer-api-1  |              ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^               ^
table-dependency-viewer-api-1  |   File "/usr/local/lib/python3.11/importlib/__i               nit__.py", line 126, in import_module
table-dependency-viewer-api-1  |     return _bootstrap._gcd_import(name[level:],                package, level)
table-dependency-viewer-api-1  |            ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^               ^^^^^^^^^^^^^^^^
table-dependency-viewer-api-1  |   File "<frozen importlib._bootstrap>", line 12               04, in _gcd_import
table-dependency-viewer-api-1  |   File "<frozen importlib._bootstrap>", line 11               76, in _find_and_load
table-dependency-viewer-api-1  |   File "<frozen importlib._bootstrap>", line 11               47, in _find_and_load_unlocked
table-dependency-viewer-api-1  |   File "<frozen importlib._bootstrap>", line 69               0, in _load_unlocked
table-dependency-viewer-api-1  |   File "<frozen importlib._bootstrap_external>"               , line 940, in exec_module
table-dependency-viewer-api-1  |   File "<frozen importlib._bootstrap>", line 24               1, in _call_with_frames_removed
table-dependency-viewer-api-1  |   File "/app/api/main.py", line 154, in <module               >
table-dependency-viewer-api-1  |     from .services.dev_meta import (
table-dependency-viewer-api-1  | ImportError: cannot import name 'preserve_click               _schedule' from 'api.services.dev_meta' (/app/api/services/dev_meta.py)
