const identifier = '(?:"(?:[^"\\r\\n]|"")+"|[\\p{L}_][\\p{L}\\p{N}_$/]*)';
const relation = new RegExp(`^(${identifier})\\.(${identifier})$`, 'u');
const unquote = (s) => s.startsWith('"') ? s.slice(1, -1).replaceAll('""', '"') : s;
export function parseCopyList(text, filter = '') {
  const rows = [], targets = new Map();
  for (const [index, line] of text.split(/\r?\n/).entries()) {
    if (!line.trim()) continue;
    const parts = line.trim().split(/\s*(?:→|->)\s*/);
    const source = relation.exec(parts[0]), target = relation.exec(parts[1] || parts[0]);
    if (parts.length > 2 || !source || !target) throw new Error(`Строка ${index + 1}: укажите schema.table или schema.table → schema.table`);
    const [ss, st] = source.slice(1).map(unquote), [ts, tt] = target.slice(1).map(unquote);
    if (ts.toLowerCase() === 'dm_view') throw new Error(`Строка ${index + 1}: выгрузка в dm_view запрещена`);
    const key = JSON.stringify([ts, tt]), from = JSON.stringify([ss, st]);
    if (targets.has(key)) {
      if (targets.get(key) === from) continue;
      throw new Error(`Строка ${index + 1}: несколько источников для ${ts}.${tt}`);
    }
    targets.set(key, from);
    rows.push({ payload: {source_table_schema:ss, source_table_name:st, target_table_schema:ts, target_table_name:tt, where:filter.trim()}, state:'pending' });
  }
  if (!rows.length) throw new Error('Добавьте хотя бы один объект');
  if (rows.length > 50) throw new Error('За один раз можно добавить до 50 объектов');
  return rows;
}
export function copyRequestId() {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 15) | 64; bytes[8] = (bytes[8] & 63) | 128;
  const h = Array.from(bytes, b => b.toString(16).padStart(2, '0')).join('');
  return `${h.slice(0,8)}-${h.slice(8,12)}-${h.slice(12,16)}-${h.slice(16,20)}-${h.slice(20)}`;
}
export const copyTerminal = row => ['success', 'failed'].includes(row.state);

// A status failure pauses the queue: it never means the previous run has finished.
export async function runCopyQueue(rows, {api, update, current, alive, paused, wait = () => new Promise(r => setTimeout(r, 7000))}) {
  for (let i = 0; i < rows.length; i++) {
    if (!alive() || paused()) return 'Очередь приостановлена';
    let row = rows[i];
    if (copyTerminal(row)) continue;
    const save = patch => {row = {...row, ...patch}; rows[i] = row; update([...rows]);};
    try {
      if (!row.run?.dag_run_id) {
        const status = await api.status();
        if (!alive() || paused()) return 'Очередь приостановлена';
        if (!status?.window?.allowed || !status?.airflow?.configured) return 'Запуск недоступен. Продолжите очередь в рабочее окно 08:00–21:00 МСК.';
        save({state:'launching', error:null});
        const result = await api.runDag({...row.payload, request_id:row.request_id});
        const data = result?.response || {}, run = data.response || data;
        if (!run.dag_run_id) throw new Error('Сервер не подтвердил номер запуска. Нажмите «Продолжить» для проверки.');
        save({run:{dag_run_id:run.dag_run_id, dag_run_state:run.state || 'queued', auto_unpaused:Boolean(data.auto_unpaused)}, state:run.state || 'queued'});
      }
      while (alive()) {
        current(row.run);
        const result = await api.dagStatus({dag_run_id:row.run.dag_run_id, auto_unpaused:Boolean(row.run.auto_unpaused)});
        const run = result?.response;
        if (!run?.dag_run_state) throw new Error('Сервер не вернул статус DAG');
        save({run, state:run.dag_run_state.toLowerCase(), error:null});
        if (!alive()) return 'Очередь приостановлена';
        current(run);
        if (run.terminated_due_to_window) return run.window_message || 'Рабочее окно закончилось. Очередь приостановлена.';
        if (copyTerminal(row)) break;
        await wait();
      }
    } catch (error) {
      save({state:row.run ? 'poll_error' : 'launch_error', error:error.message || 'Не удалось получить ответ сервера'});
      return 'Очередь приостановлена. Нажмите «Продолжить»: текущий запуск будет проверен перед следующим.';
    }
  }
  return rows.every(copyTerminal) ? 'Обработка списка завершена' : 'Очередь приостановлена';
}
