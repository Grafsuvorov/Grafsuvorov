"""Explain known DAG failures using explicit log evidence, without external services."""
import json
import re


def sanitize_log(value):
    value = re.sub(r'([a-z][a-z0-9+.-]*://)([^\s/@:]+):([^\s/@]+)@', r'\1***:***@', str(value or ''), flags=re.I)
    value = re.sub(r'(?i)(authorization\s*[:=]\s*(?:bearer|basic)\s+)\S+', r'\1***', value)
    return re.sub(r'''(?ix)((?:password|passwd|secret|access_token|refresh_token|api_key|token) ["']? \s*[:=]\s* ["']?)[^\s,"';}]+''', r'\1***', value)


def log_lines(raw):
    text = str(raw or '')
    try:
        data = json.loads(text)
        if isinstance(data, dict) and isinstance(data.get('content'), str):
            text = data['content']
    except (ValueError, TypeError):
        pass
    text = re.sub(r'\x1b\[[0-9;]*m', '', text)
    return [line.strip() for line in text.splitlines() if line.strip()]


def error_excerpt(raw):
    lines = log_lines(raw)
    if not lines:
        return None
    # Include actual database exceptions, not just generic "Task failed" markers.
    roots = [i for i, line in enumerate(lines) if re.search(
        r'(?:[\w.]+(?:Error|Exception)|psycopg2\.errors\.\w+):|DB::Exception:|^ERROR:|^DETAIL:|^HINT:', line)]
    selected = set()
    for i in roots[-6:]:
        selected.update(range(i, min(i + 3, len(lines))))
    if not selected:
        selected.update(range(max(0, len(lines) - 6), len(lines)))
    return sanitize_log('\n'.join(lines[i] for i in sorted(selected)))[:4000]


def explain_airflow_failure(raw, *, state='failed', task_id=''):
    if state == 'upstream_failed':
        return {'code':'upstream_failed', 'title':'Шаг не запустился из-за ошибки предыдущего шага',
                'reason':'Airflow остановил зависимый шаг после сбоя в цепочке загрузки.',
                'action':'Найдите шаг со статусом «Ошибка» и устраните его причину перед повторным запуском.'}
    lines = log_lines(raw)
    # Ignore SQL echoed before the failure and routine warnings.
    root = next((i for i in range(len(lines)-1, -1, -1) if re.search(
        r'(?:[\w.]+(?:Error|Exception)|psycopg2\.errors\.\w+):|DB::Exception:|^ERROR:', lines[i])), None)
    evidence = '\n'.join(lines[root:root+8]) if root is not None else '\n'.join(
        line for line in lines if re.search(r'\bERROR\b|\bFATAL\b', line))
    evidence = sanitize_log(evidence)
    lower = evidence.lower()
    def result(code, title, reason, action):
        return {'code':code, 'title':title, 'reason':reason, 'action':action}
    field = re.search(r'''column\s+["']([^"']+)["'].*(?:does not exist|not found)''', evidence, re.I)
    if field:
        name = field[1]
        if 'distributed by' in lower:
            # LIKE in the last executed statement identifies the copied structure.
            # Do not infer a replacement column from unrelated SELECT expressions.
            prefix = '\n'.join(lines[:root]) if root is not None else ''
            identifiers = r'(?:"(?:[^"]|"")+"|[A-Za-z_][A-Za-z0-9_$]*)'
            objects = re.findall(r'\blike\s+(' + identifiers + r'\s*\.\s*' + identifiers + ')', prefix, re.I)
            object_name = objects[-1].replace('"', '') if objects else ''
            subject = f'структуре объекта «{object_name}»' if object_name else 'структуре объекта'
            return result('distribution_column_missing', 'Неверно задано поле распределения',
                f'В DISTRIBUTED BY указано поле «{name}», которого нет в {subject}.',
                f'Проверьте поля распределения в YAML загрузки в ClickHouse и структуру исходного объекта. Укажите существующее поле вместо «{name}», затем повторите запуск.')
        return result('column_missing', 'В объекте нет нужного поля',
            f'Запрос обращается к полю «{name}», которого база данных не нашла.',
            'Сверьте SQL и YAML со структурой объекта на выбранном стенде, включая регистр имени поля.')
    relation = re.search(r'''relation\s+["']([^"']+)["']\s+does not exist''', evidence, re.I)
    if relation:
        return result('relation_missing', 'Исходный объект не найден',
            f'База данных не нашла объект «{relation[1]}».',
            'Проверьте схему, имя и стенд. Убедитесь, что объект создан перед запуском загрузки.')
    if 'permission denied' in lower or 'not enough privileges' in lower or 'access_denied' in lower:
        return result('permission_denied', 'Недостаточно прав для загрузки',
            'Учётной записи загрузки не хватает прав на одну из операций.',
            'Передайте поддержке имя шага и технические подробности: нужно проверить права сервисной учётной записи.')
    if 'no space left on device' in lower or 'disk full' in lower:
        return result('disk_full', 'Закончилось свободное место',
            'На одном из серверов загрузки недостаточно места для записи данных.',
            'Передайте ошибку поддержке для проверки диска и временных файлов, затем повторите загрузку.')
    if any(v in lower for v in ('statement timeout', 'lock timeout', 'deadlock detected')):
        return result('database_timeout', 'База данных прервала выполнение запроса',
            'Запрос превысил допустимое время выполнения или столкнулся с блокировкой.',
            'Попросите поддержку проверить нагрузку и блокировки перед повторным запуском.')
    if any(v in lower for v in ('connection refused', 'connection timed out', 'could not connect', 'name or service not known', 'temporary failure in name resolution')):
        return result('connection_failed', 'Не удалось подключиться к сервису загрузки',
            'В журнале зафиксирована ошибка сетевого подключения.',
            'Передайте поддержке технические подробности для проверки доступности сервиса и настроек подключения.')
    if not lines:
        return result('log_unavailable', 'Шаг завершился с ошибкой, журнал недоступен',
            'Airflow вернул статус ошибки, но не предоставил текст журнала.',
            'Откройте журнал шага в Airflow или передайте поддержке номер запуска и имя шага.')
    return result('unknown', 'Ошибка выполнения шага загрузки',
        'Шаг завершился с ошибкой. Автоматически определить её причину по журналу не удалось.',
        'Откройте технические подробности и передайте их поддержке вместе с номером запуска.')
