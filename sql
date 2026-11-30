read -r -p "Email в приложении: " REVIEW_EMAIL 
  read -r -s -p "Пароль приложения: " REVIEW_PASSWORD 
  printf '\n' 
 
  printf '%s\0%s' "$REVIEW_EMAIL" "$REVIEW_PASSWORD" | 
  docker compose exec -T api python -c ' 
  import sys, json 
  from urllib.request import Request, build_opener, ProxyHandler 
  from urllib.error import HTTPError 
 
  email, password = sys.stdin.read().split("\0", 1) 
  opener = build_opener(ProxyHandler({})) 
  base = "http://127.0.0.1:8000" 
  job = "1158ace7b363465f9f40c191c1314deb" 
 
  try: 
      print("Вход в приложение…", flush=True) 
      request = Request( 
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
 
  unset REVIEW_EMAIL REVIEW_PASSWORD
