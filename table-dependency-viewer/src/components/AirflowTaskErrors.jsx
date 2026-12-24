import React from 'react';

export default function AirflowTaskErrors({tasks}) {
  if (!tasks?.length) return null;
  return <div className="dev-meta-dag-failed"><div className="dev-copy-failed-list">
    {tasks.map(task => {
      const summary = task.error_summary;
      const link = /^https?:\/\//i.test(task.log_url || '') ? task.log_url : null;
      return <div key={`${task.task_id}:${task.map_index ?? -1}:${task.try_number || 0}`} className="dev-copy-failed-item airflow-task-error">
        <strong>{summary?.title || (task.state === 'upstream_failed' ? 'Шаг остановлен из-за ошибки предыдущего шага' : 'Ошибка загрузки')}</strong>
        {summary?.reason && <p>{summary.reason}</p>}
        {summary?.action && <p className="airflow-error-action">{summary.action}</p>}
        <div className="muted">Шаг: <span className="mono">{task.task_id}</span>{task.map_index >= 0 ? ` · Элемент: ${task.map_index}` : ""}</div>
        <details><summary>Технические подробности</summary>
          <div className="muted">Статус: {task.state} · Попытка: {task.try_number || '—'}</div>
          {task.error_excerpt ? <pre className="dev-copy-failed-log">{task.error_excerpt}</pre> : <p className="muted">Текст ошибки Airflow недоступен.</p>}
        </details>
        {link && <a href={link} target="_blank" rel="noopener noreferrer">Открыть журнал в Airflow</a>}
      </div>;
    })}
  </div></div>;
}
