import { reviewItemNeedsRetry } from './prototypeReviewRetry.js';

const labels = {
  queued: ['В очереди', 'pending'],
  running: ['Выполняется SQL в DEV', 'pending'],
  sql_done: ['SQL выполнен · ожидает проверок', 'pending'],
  checking: ['Проверяем объект, строки и дубли', 'pending'],
  ok: ['Проверка пройдена', 'success'],
  warning: ['Проверено · есть замечания', 'warning'],
  error: ['Ошибка проверки', 'error'],
  skipped: ['Выполнение в DEV не требуется', 'success'],
  interrupted: ['Проверка не завершена', 'error'],
};

export function reviewItemProgress(item, progress, running) {
  if (item.rechecking) return { status: 'checking', label: 'Проверяем строки и дубли', tone: 'pending' };
  const id = progress?.item_id_aliases?.[item.item_id] || item.item_id;
  const live = progress?.item_statuses?.[id];
  let status;
  if (running && live) status = live.status;
  else if (progress?.local_error && live && !['ok', 'warning', 'error', 'skipped'].includes(live.status)) status = 'interrupted';
  else if (item.recheck_error || item.execution?.status === 'error' || item.preparation?.status === 'error' || item.validation_errors?.length
    || (item.warnings || []).some(w => String(w).startsWith('Не удалось посчитать строки/дубли в DEV:'))) status = 'error';
  else if (reviewItemNeedsRetry(item) || item.requires_user_input || item.warnings?.length) status = 'warning';
  else status = item.is_clickhouse_view ? 'skipped' : item.execution?.status === 'ok' ? 'ok' : 'queued';
  const [label, tone] = labels[status] || labels.queued;
  return { status, label, tone };
}

export function reviewProgressSummary(progress) {
  const entries = Object.values(progress?.item_statuses || {});
  const done = entries.filter(item => ['ok', 'warning', 'error', 'skipped'].includes(item.status)).length;
  const active = entries.find(item => ['running', 'checking'].includes(item.status));
  return { done, total: entries.length, active: active?.target_fqn || progress?.current_target || '' };
}
