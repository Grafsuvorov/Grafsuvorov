import React, {useEffect, useRef, useState} from 'react';
import AirflowTaskErrors from './AirflowTaskErrors.jsx';
import {devCopyApi} from '../api/devCopy.js';
import {parseCopyList, copyRequestId, copyTerminal, runCopyQueue} from '../utils/devCopyQueue.js';

const labels = {pending:'Ожидает', launching:'Запускается', queued:'В очереди Airflow', running:'Загружается', success:'Загружен', failed:'Ошибка DAG', poll_error:'Статус недоступен', launch_error:'Запуск не подтверждён'};
export const copyQueueKey = email => `dev-copy-queue:${email || ''}`;
export function savedCopyQueue(email) {
  try {const rows = JSON.parse(sessionStorage.getItem(copyQueueKey(email)) || '[]'); return Array.isArray(rows) ? rows : [];} catch {return [];}
}
export default function DevCopyBatchPanel({email, disabled, onBusyChange, onPendingChange, onDagStatus}) {
  const [text, setText] = useState(''), [filter, setFilter] = useState('');
  const [rows, setRows] = useState(() => savedCopyQueue(email));
  const [busy, setBusy] = useState(false), [message, setMessage] = useState(''), [error, setError] = useState('');
  const mounted = useRef(true), locked = useRef(false), pause = useRef(false);
  useEffect(() => {mounted.current = true; return () => {mounted.current = false;};}, []);
  const save = next => {
    sessionStorage.setItem(copyQueueKey(email), JSON.stringify(next));
    if (mounted.current) setRows(next);
  };
  const start = async () => {
    if (locked.current || disabled) return;
    locked.current = true; pause.current = false;
    setError(''); setMessage('');
    let next = rows;
    try {
      if (!next.length) {next = parseCopyList(text, filter).map(row => ({...row, request_id:copyRequestId()})); save(next);}
      setBusy(true); onBusyChange(true);
      const result = await runCopyQueue([...next], {api:devCopyApi, update:save, current:run => {if (mounted.current) onDagStatus(run);}, alive:() => mounted.current, paused:() => pause.current});
      if (mounted.current) setMessage(result);
    } catch (err) {if (mounted.current) setError(err.message);}
    finally {locked.current = false; if (mounted.current) {setBusy(false); onBusyChange(false);}}
  };
  const unfinished = rows.some(row => !copyTerminal(row));
  useEffect(() => {onPendingChange(unfinished);}, [unfinished, onPendingChange]);
  const uncertain = rows.some(row => row.run && !copyTerminal(row) || ['launching','launch_error'].includes(row.state));
  return <div className="dev-copy-batch">
    <p className="muted">По одному объекту на строку. Без стрелки схема и имя в DEV совпадают с PROD. До 50 объектов. Каждый следующий DAG запускается после завершения предыдущего.</p>
    {!rows.length && <>
      <label className="admin-field"><span>Объекты PROD → DEV</span><textarea rows={6} value={text} onChange={e => setText(e.target.value)} placeholder={'dds.delivery_document_header\ndm.sb_wuc\nstg."RAL_TTZR" → stg."RAL_TTZR_TEST"'} /></label>
      <label className="admin-field"><span>Общий фильтр (необязательно, без WHERE)</span><input value={filter} onChange={e => setFilter(e.target.value)} placeholder="dt_report >= '2026-12-01'" /></label>
    </>}
    {rows.length > 0 && <>
      <p>Обработано {rows.filter(copyTerminal).length} из {rows.length} · Загружено {rows.filter(r => r.state === 'success').length} · Ошибок {rows.filter(r => r.state === 'failed').length}</p>
      <div className="dev-copy-batch-table"><table><thead><tr><th>PROD</th><th>DEV</th><th>Статус</th></tr></thead><tbody>{rows.map(row => <tr key={row.request_id}>
        <td>{row.payload.source_table_schema}.{row.payload.source_table_name}</td><td>{row.payload.target_table_schema}.{row.payload.target_table_name}</td><td><span className={`dev-copy-state dev-copy-state-${row.state}`}>{labels[row.state] || row.state}</span>{row.error && <div className="login-error">{row.error}</div>}{row.run?.failed_tasks?.length > 0 && <AirflowTaskErrors tasks={row.run.failed_tasks} />}</td>
      </tr>)}</tbody></table></div>
    </>}
    <div className="dev-meta-generator-actions">
      <button className="btn btn-primary" disabled={busy || disabled || rows.length > 0 && !unfinished} onClick={start}>{busy ? 'Загружаем по очереди…' : rows.length ? 'Продолжить очередь' : 'Загрузить список'}</button>
      {busy && <button className="btn" disabled={pause.current} onClick={() => {pause.current = true; setMessage('Текущий объект завершится, затем очередь остановится.');}}>Пауза после текущего</button>}
      {!busy && rows.length > 0 && !uncertain && <button className="btn" onClick={() => {save([]); onDagStatus(null); setMessage('');}}>Новый список</button>}
      {!busy && !unfinished && rows.some(r => r.state === 'failed') && <button className="btn" onClick={() => {save(rows.map(r => r.state === 'failed' ? {...r, request_id:copyRequestId(), run:null, state:'pending', error:null} : r)); setMessage('Нажмите «Продолжить очередь», чтобы повторить объекты с ошибками.');}}>Повторить объекты с ошибками</button>}
    </div>
    <p className="muted">Держите страницу открытой для последовательной загрузки. После обновления страницы нажмите «Продолжить очередь»: уже запущенный DAG продолжит работу.</p>
    {message && <p role="status">{message}</p>}{error && <p role="alert" className="login-error">{error}</p>}
  </div>;
}
