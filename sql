[root@rgm-s-dwhapp01 table-dependency-viewer]#  read -r -p "Email в приложении: " REVIEW_EMAIL
Email в приложении:   request = Request(
          base + "/auth/login",
          data=json.dumps({"email": email, "password": password}).encode(),
          headers={"Content-Type": "application/json"},
          method="POST",
  )
  with opener.open(request, timeout=15) as response:
          token = json.load(response)["access_token"]

  print("Чтение статуса проверки…", flush=True)
  request = Request(
          base + "/api/admin/prototype-review/run-status/" + job,
          headers={"Authorization": "Bearer " + token},
  )
  with opener.open(request, timeout=15) as response:
          data = json.load(response)

  fields = ("job_id", "status", "current", "total",
                        "current_target", "current_file", "last_event", "error")
  print(json.dumps(
          {key: data.get(key) for key in fields},
          ensure_ascii=False, indent=2,
  ))
except HTTPError as error:
  print("HTTP", error.code, error.read().decode())
except Exception as error:
  r).__name__ + ":", str(error))
'

unset REVIEW_EMAIL REVIEW_PASSWORD[root@rgm-s-dwhapp01 table-dependency-viewer]#   base + "/auth/login",
-bash: base: command not found
[root@rgm-s-dwhapp01 table-dependency-viewer]#   data=json.dumps({"email": email, "password": password}).encode(),
-bash: syntax error near unexpected token `('
[root@rgm-s-dwhapp01 table-dependency-viewer]#   headers={"Content-Type": "application/json"},
-bash: application/json},: No such file or directory
[root@rgm-s-dwhapp01 table-dependency-viewer]#   method="POST",
[root@rgm-s-dwhapp01 table-dependency-viewer]#   )
-bash: syntax error near unexpected token `)'
[root@rgm-s-dwhapp01 table-dependency-viewer]#   with opener.open(request, timeout=15) as response:
-bash: syntax error near unexpected token `('
[root@rgm-s-dwhapp01 table-dependency-viewer]#   token = json.load(response)["access_token"]
-bash: syntax error near unexpected token `('
[root@rgm-s-dwhapp01 table-dependency-viewer]#
[root@rgm-s-dwhapp01 table-dependency-viewer]#   print("Чтение статуса проверки…", flush=True)
-bash: syntax error near unexpected token `"Чтение статуса проверки…",'
[root@rgm-s-dwhapp01 table-dependency-viewer]#   request = Request(
-bash: syntax error near unexpected token `('
[root@rgm-s-dwhapp01 table-dependency-viewer]#   base + "/api/admin/prototype-review/run-status/" + job,
-bash: base: command not found
[root@rgm-s-dwhapp01 table-dependency-viewer]#   headers={"Authorization": "Bearer " + token},
-bash: Bearer : command not found
[root@rgm-s-dwhapp01 table-dependency-viewer]#   )
-bash: syntax error near unexpected token `)'
[root@rgm-s-dwhapp01 table-dependency-viewer]#   with opener.open(request, timeout=15) as response:
-bash: syntax error near unexpected token `('
[root@rgm-s-dwhapp01 table-dependency-viewer]#   data = json.load(response)
-bash: syntax error near unexpected token `('
[root@rgm-s-dwhapp01 table-dependency-viewer]#
[root@rgm-s-dwhapp01 table-dependency-viewer]#   fields = ("job_id", "status", "current", "total",
-bash: syntax error near unexpected token `('
[root@rgm-s-dwhapp01 table-dependency-viewer]#
Display all 2080 possibilities? (y or n)
[root@rgm-s-dwhapp01 table-dependency-viewer]# t_target", "current_file", "last_event", "error")
>   print(json.dumps(
>   {key: data.get(key) for key in fields},
>   ensure_ascii=False, indent=2,
>   ))
> except HTTPError as error:
>   print("HTTP", error.code, error.read().decode())
> except Exception as error:
>   r).__name__ + ":", str(error))
> '
>
> unset REVIEW_EMAIL REVIEW_PASSWOR
