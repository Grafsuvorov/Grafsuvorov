В модели dbt замените эту строку на:

sql
toDate(JSONExtractString(assumeNotNull(d.check_result), 'dt_report')) AS dt_report,

assumeNotNull превращает Nullable(String) в обычный String, и дата снова не-Nullable. Остальной запрос не меняйте.

Перед этим проверьте, что в check_result нет пустых значений, иначе assumeNotNull подставит пустую строку, и результат toDate для такой строки может быть неожиданным (дата 1970-01-01 или ошибка, точно не знаю для вашей версии):

sql
SELECT count() AS null_rows
FROM dm_view.check_result_detail
WHERE error_code = 'dq_sd0522' AND check_result IS NULL;

Если null_rows = 0, замена безопасна. Если не ноль, скажите, что делать с такими строками: пропустить их (AND d.check_result IS NOT NULL в WHERE) или оставлять дату по умолчанию.

Быстрая проверка выражения до запуска dbt:

sql
SELECT toTypeName(toDate(JSONExtractString(assumeNotNull(check_result), 'dt_report'))) AS t
FROM dm_view.check_result_detail
WHERE error_code = 'dq_sd0522'
LIMIT 1;

Должно вернуться Date.

Дальше
Поменяйте строку в модели и пересоздайте вью: dbt run -s dq_sd0522 (имя модели у вас может отличаться). Структуру вью ClickHouse запоминает при создании, поэтому без пересоздания ошибка останется.
Проверьте: SELECT * FROM dm_view.dq_sd0522 LIMIT 10.

Если такие вью (dq_sd...) строятся по одному шаблону, у остальных может быть та же ошибка. Если dt_report берётся из JSON одинаково, исправьте это место в общем шаблоне или макросе, а не в каждой модели отдельно.

Claude Code входит в состав этого приложения
