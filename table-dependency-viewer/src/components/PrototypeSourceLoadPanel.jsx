import { forwardRef, useEffect, useImperativeHandle, useMemo, useRef, useState } from "react";
import SuggestionInput from "./ui/SuggestionInput.jsx";
import { adminApi } from "../api/admin.js";
import { summarizeSourceBatch, sourceTargetKey, sourceDetailsForm, sourceTaskWarning, combinedTaskLabel, lookupPrototypeParentIssue } from "../utils/prototypeSourceBatch.js";

const INITIAL = { target_schema: "stg", target_table: "", source_schema: "", source_table: "", server_id: "", fields: "ALL", source_filter: "", distribution_field: "RN", primary_key: "", target_unique_key: "", entity_name: "", change_comment: "" };

const SourceLoadEditor = forwardRef(function SourceLoadEditor({ mode, rowId, onReady, onBusy, onLookupBusy }, ref) {
  const [form, setForm] = useState(INITIAL);
  const originalSnapshot = useRef(null), generatedLoad = useRef(null);
  const [servers, setServers] = useState([]);
  const [tables, setTables] = useState([]);
  const [tablesError, setTablesError] = useState("");
  const [lookup, setLookup] = useState(null);
  const [detailsLoading, setDetailsLoading] = useState(false);
  const callbacks = useRef({ onReady, onLookupBusy }); callbacks.current = { onReady, onLookupBusy };
  const touched = useRef(new Set());
  const autoFields = useRef({});
  const loadedTarget = useRef("");
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const isOhd = mode === "ohd";
  useEffect(() => { let active = true;
    adminApi.prototypeReviewSourceServers(mode).then((v) => { if (active) setServers(v?.items || []); }).catch((e) => { if (active) setError(e.message); });
    return () => { active = false; };
  }, [mode]);
  useEffect(() => { let active = true;
    adminApi.prototypeReviewSourceTables(form.target_schema, mode).then((v) => { if (active) { setTables(v?.items || []); setTablesError(""); } }).catch((e) => { if (active) { setTables([]); setTablesError(e.message); } });
    return () => { active = false; };
  }, [form.target_schema, mode]);
  const change = (name, value) => {
    if (name === 'entity_name') value = String(value || '').toUpperCase();
    if (name === "change_comment") {
      setForm(prev => ({ ...prev, change_comment: value }));
      if (generatedLoad.current) { generatedLoad.current = { ...generatedLoad.current, change_comment: value }; onReady(generatedLoad.current); }
      return;
    }
    generatedLoad.current = null;
    onReady(null); setResult(null); setError("");
    const identityChanged = name === "target_schema" || (name === "target_table" && sourceTargetKey(form.target_table) !== sourceTargetKey(value));
    const previousAutoFields = identityChanged ? autoFields.current : {};
    if (identityChanged) { touched.current = new Set(); loadedTarget.current = ""; originalSnapshot.current = null; }
    else touched.current.add(name);
    setForm((prev) => {
      const reset = {};
      if (identityChanged) for (const [field, oldValue] of Object.entries(previousAutoFields)) {
        if (prev[field] === oldValue) reset[field] = INITIAL[field];
      }
      return { ...prev, ...reset, ...(identityChanged ? { change_comment: "" } : {}), [name]: value, ...(name === "target_schema" ? { target_table: "", fields: "ALL" } : {}) };
    });
    if (identityChanged) autoFields.current = {};
  };
  useEffect(() => {
    const target = form.target_table.trim();
    const key = `${mode}:${form.target_schema}:${sourceTargetKey(target)}`;
    if (!target || key === loadedTarget.current) { setDetailsLoading(false); return; }
    let active = true;
    setLookup({ status: "loading" }); setDetailsLoading(true); callbacks.current.onLookupBusy?.(true);
    const timer = setTimeout(async () => {
      try {
        const details = await adminApi.prototypeReviewSourceTableDetails(form.target_schema, target, mode);
        if (!active) return;
        loadedTarget.current = key;
        if (details.found === false) { setLookup({ status: "new" }); return; }
        callbacks.current.onReady(null);
        setForm((prev) => {
          const next = sourceDetailsForm(prev, details, touched.current);
          next.entity_name=String(next.entity_name || '').toUpperCase();
          autoFields.current = Object.fromEntries(Object.keys(INITIAL).filter((field) => field !== "target_table" && next[field] !== prev[field]).map((field) => [field, next[field]]));
          return next;
        });
        setLookup({ status: "found", fieldsSource: details.fields_source, metadataSource: details.metadata_source });
      } catch (e) { if (active) setLookup({ status: "error", message: e.message }); }
      finally { if (active) { setDetailsLoading(false); callbacks.current.onLookupBusy?.(false); } }
    }, 400);
    return () => { active = false; clearTimeout(timer); callbacks.current.onLookupBusy?.(false); };
  }, [form.target_schema, form.target_table, mode]);
  const complete = Boolean(form.target_table.trim() && form.source_schema.trim() && form.source_table.trim()
    && form.entity_name.trim() && form.primary_key.trim() && form.server_id);
  const run = async () => {
    if (loading || detailsLoading) return false;
    generatedLoad.current = null;
    onReady(null);
    if (!complete) { setError("Заполните источник, target, сервер, ключ и сущность"); return false; }
    setLoading(true); onBusy(true); setError(""); setResult(null);
    try {
      const response = await adminApi.prototypeReviewSourceLoadRun({ ...form, mode, server_id: Number(form.server_id) });
      setResult(response);
      if (response?.status !== "ok") throw new Error(response?.error || "Генерация не завершилась успешно");
      if (!response.recreate_sql || (!isOhd && !response.yaml_content)) throw new Error("Функция не вернула полный SQL/YAML. Проверьте результат генерации");
      if (originalSnapshot.current === null && response.change_snapshot) originalSnapshot.current = response.change_snapshot;
      generatedLoad.current = { ...form, mode, server_id: Number(form.server_id),
        resolved_fields: response.fields || "",
        change_snapshot: originalSnapshot.current,
        load_status: response.status, yaml_content: response.yaml_content || "", yaml_contents: response.yaml_contents || {},
        recreate_sql: response.recreate_sql, insert_sql: response.insert_sql || "", truncate_sql: response.truncate_sql || "" };
      onReady(generatedLoad.current);
      return true;
    } catch (e) { setError(e?.message || "Не удалось выполнить функцию загрузки"); return false; }
    finally { setLoading(false); onBusy(false); }
  };
  useImperativeHandle(ref, () => ({ run }), [form, loading, detailsLoading, mode]);
  const input = (name, label, placeholder = "") => <label className="prototype-step-field" key={name}>
    <span className="slow-select-label">{label}</span><input className="slow-entity-select" value={form[name]} placeholder={placeholder} onChange={(e) => change(name, e.target.value)} />
  </label>;
  return <>
    <p className="muted">Функция создаёт или пересоздаёт эту таблицу в DEV контура {mode.toUpperCase()} и формирует SQL загрузки.</p>
    <div className="prototype-step-grid">
      <label className="prototype-step-field"><span className="slow-select-label">Схема target</span><select className="slow-entity-select" value={form.target_schema} onChange={(e) => change("target_schema", e.target.value)}><option>stg</option><option>dict_stg</option></select></label>
      <label className="prototype-step-field"><span className="slow-select-label">Таблица target</span><SuggestionInput className="slow-entity-select" aria-label="Таблица target" options={tables.map(t=>t.table_name)} value={form.target_table} onValueChange={value=>change("target_table",value)} placeholder="Новая или существующая таблица" />
        <span className="muted">{lookup?.status === "loading" ? "Проверяем target и подставляем параметры…" : lookup?.status === "found" ? `Параметры: ${lookup.metadataSource === "dbt" ? "dbt YAML" : lookup.metadataSource === "etl" ? "ETL YAML" : "сохранённые настройки не найдены"}. Поля: ${lookup.metadataSource === "dbt" ? "настройки источника из dbt YAML; пустой список — ALL" : lookup.fieldsSource === "dev" ? "таблица в DEV, без системных колонок" : "таблицы в DEV нет, ALL"}.` : lookup?.status === "new" ? "Таблица не найдена в DEV — будет создана новая." : "Введите имя или выберите существующую таблицу из подсказок."}</span>
        {lookup?.status === "error" && <span className="page-error">Не удалось проверить target: {lookup.message}</span>}
      </label>
      {input("source_schema", "Схема источника", "SAPSR3")}
      {input("source_table", "Таблица источника", "/BIC/ATR_TO13000")}
      <div>{input("entity_name", "Сущности / расписания *", "TRANSPORTATION, TWO_HOURS")}<span className="muted">Несколько — через запятую.</span></div>
      <label className="prototype-step-field"><span className="slow-select-label">Фильтр источника для dbt (необязательно)</span><textarea className="slow-entity-select" value={form.source_filter} onChange={(e) => change("source_filter", e.target.value)} placeholder={`"MANDT" = '700'`} /></label>
      <div>{input("primary_key", "Ключ источника *", "MANDT, EBELN, EBELP")}<span className="muted">Поля для распределения загрузки. Несколько — через запятую или ||.</span></div>
      <div>{input("target_unique_key", "Уникальный ключ целевой таблицы для DQ", "EBELN, EBELP")}<span className="muted">Если пусто, используется ключ источника.</span></div>
      {input("distribution_field", "Ключ распределения", "RN")}
      <label className="prototype-step-field"><span className="slow-select-label">Сервер источника</span><select className="slow-entity-select" value={form.server_id} onChange={(e) => change("server_id", e.target.value)}><option value="">Выберите сервер</option>{servers.map((s) => <option key={s.server_id} value={s.server_id}>{s.server_name} · ID {s.server_id}</option>)}</select></label>
      <label className="prototype-step-field prototype-source-fields"><span className="slow-select-label">Поля источника</span><textarea className="slow-entity-select" value={form.fields} onChange={(e) => change("fields", e.target.value)} /><span className="muted">ALL или список полей. Изменение параметров требует повторной генерации только этой таблицы.</span></label>
      <label className="prototype-step-field prototype-source-fields"><span className="slow-select-label">Что нужно изменить / комментарий для релиза</span><textarea className="slow-entity-select" value={form.change_comment} onChange={(e) => change("change_comment", e.target.value)} placeholder="Например: добавить поля ERDAT и ERNAM; использовать существующую сущность DAILY" /><span className="muted">Попадёт в задачу. Изменение комментария не требует повторной генерации.</span></label>
    </div>
    <button type="button" className="btn btn-primary" disabled={loading || detailsLoading || !complete} onClick={run}>{loading ? "Генерация…" : result?.status === "ok" ? "Перегенерировать эту таблицу" : "Сгенерировать в DEV"}</button>
    {tablesError && <p className="page-error">Не удалось загрузить подсказки таблиц: {tablesError}. Введённое имя проверяется отдельно.</p>}
    {error && <p className="page-error">{error}</p>}
    {result && <div className="card" style={{ marginTop: 14 }}>
      {[ ["recreate_sql", "SQL создания / пересоздания"], ["insert_sql", "SQL загрузки"], ["truncate_sql", "SQL очистки"] ].map(([key, label]) => result[key] && <details key={key}><summary>{label}</summary><pre style={{ whiteSpace: "pre-wrap" }}>{result[key]}</pre></details>)}
      {Object.entries(result.yaml_contents || {}).map(([name, content]) => <details key={name}><summary>YAML · {name}</summary><pre style={{ whiteSpace: "pre-wrap" }}>{content}</pre></details>)}
      {result.status === "error" && <details><summary>Сообщения функции</summary><pre style={{ whiteSpace: "pre-wrap" }}>{(result.notices || []).join("\n")}</pre></details>}
    </div>}
  </>;
});

let nextSourceRow = 1;
const PrototypeSourceLoadPanel = forwardRef(function PrototypeSourceLoadPanel({ mode = "khd", onSourceLoadsChange,
  hasDiff = false, disabled = false, combinedAction, onTaskDefaults }, ref) {
  const [rows, setRows] = useState([]);
  const [runningAll, setRunningAll] = useState(false);
  const [task, setTask] = useState({ summary: "", direction: "", release_date: "", parent_issue: "" });
  const [parentLoading, setParentLoading] = useState(false);
  const parentLookup = useRef(0);
  useEffect(() => () => { parentLookup.current += 1; }, []);
  const [creating, setCreating] = useState(false);
  const [created, setCreated] = useState(null);
  const [error, setError] = useState("");
  const editors = useRef({});
  const onChange = useRef(onSourceLoadsChange); onChange.current = onSourceLoadsChange;
  const summary = useMemo(() => summarizeSourceBatch(rows), [rows]);
  useEffect(() => { onChange.current?.(summary); }, [summary]);
  useImperativeHandle(ref, () => ({ getSelection: () => summarizeSourceBatch(rows) }), [rows]);
  const update = (id, patch) => {
    if (!("expanded" in patch)) setCreated(null);
    setRows((prev) => prev.map((row) => row.id === id ? { ...row, ...patch } : row));
  };
  const runAll = async () => {
    setRunningAll(true);
    try { for (const row of rows.filter((r) => r.selected && !r.ready)) await editors.current[row.id]?.run(); }
    finally { setRunningAll(false); }
  };
  const lookupParent = async () => {
    if (parentLoading || !task.parent_issue.trim()) return;
    const lookupId = ++parentLookup.current;
    setParentLoading(true); setError("");
    try {
      const context = await lookupPrototypeParentIssue(adminApi, task.parent_issue, mode);
      if (lookupId !== parentLookup.current) return;
      setTask((prev) => ({ ...prev, parent_issue: context.issue_id, direction: context.direction }));
      onTaskDefaults?.("parent_issue", context.issue_id);
      onTaskDefaults?.("direction", context.direction);
    } catch (e) {
      if (lookupId === parentLookup.current) setError(e?.message || "Не удалось загрузить родительскую задачу");
    } finally {
      if (lookupId === parentLookup.current) setParentLoading(false);
    }
  };
  const createTask = async () => {
    if (creating || disabled || combinedAction?.creating) return;
    if (typeof combinedAction?.onCreate !== "function") { setError("Не подключён обработчик общей задачи. Обновите оба файла интерфейса Prototype Review"); return; }
    setCreating(true); setError("");
    try { const response = await combinedAction.onCreate(); if (response) setCreated(response); }
    catch (e) { setError(e.message); } finally { setCreating(false); }
  };
  const taskCreating = creating || Boolean(combinedAction?.creating);
  const busy = disabled || taskCreating || runningAll || parentLoading || rows.some((row) => row.busy || row.lookupBusy);
  return <section className="cc-surface prototype-source-load">
    <div className="section-title">Объекты из источников · {mode.toUpperCase()}</div>
    <p className="muted">Добавьте объекты и сгенерируйте каждый в DEV. Готовые результаты сохраняются отдельно. Затем создайте одну задачу для объектов или объедините их с проверенным diff.</p>
    <div className="prototype-import-actions">
      <button type="button" className="btn btn-primary" disabled={busy} onClick={() => { setCreated(null); setRows((prev) => [...prev, { id: nextSourceRow++, selected: true, ready: null, busy: false, expanded: true }]); }}>+ Добавить объект</button>
      <button type="button" className="btn btn-ghost" disabled={busy || !rows.some((r) => r.selected && !r.ready)} onClick={runAll}>Сгенерировать непроверенные</button>
      <span className="muted">Готово {summary.ready} из {summary.selected} выбранных</span>
    </div>
    {rows.map((row, index) => <section key={row.id} className="cc-surface" style={{ marginTop: 14 }}>
      <div className="prototype-import-actions">
        <label><input type="checkbox" checked={row.selected} disabled={busy} onChange={(e) => update(row.id, { selected: e.target.checked })} /> Объект {index + 1}</label>
        <span className="mono">{row.ready ? `${row.ready.target_schema}.${row.ready.target_table}` : "Настройте и выполните генерацию"}</span>
        <span className="prototype-badge">{row.busy ? "Генерация…" : row.lookupBusy ? "Подстановка…" : row.ready ? "Готов" : "Не готов"}</span>
        <button type="button" className="btn btn-ghost" disabled={busy} onClick={() => update(row.id, { expanded: !row.expanded })}>{row.expanded ? "Свернуть" : "Параметры и SQL"}</button>
        <button type="button" className="btn btn-ghost" disabled={busy} onClick={() => setRows((prev) => prev.filter((r) => r.id !== row.id))}>Убрать</button>
      </div>
      <fieldset hidden={!row.expanded} disabled={disabled || creating || runningAll || row.busy} style={{ border: 0, padding: 0, minWidth: 0 }}>
        <SourceLoadEditor ref={(ref) => { editors.current[row.id] = ref; }} rowId={row.id} mode={mode}
          onReady={(ready) => { update(row.id, { ready }); if (ready) update(row.id, { expanded: false }); }} onBusy={(value) => update(row.id, { busy: value })} onLookupBusy={(value) => update(row.id, { lookupBusy: value })} />
      </fieldset>
    </section>)}
    {summary.errors.map((message) => <p className="page-error" key={message}>{message}</p>)}
    {!!summary.selected && <div className="card" style={{ marginTop: 16 }}>
      <div className="section-title">Одна задача для выбранных объектов{hasDiff ? " и diff" : ""}</div>
      {hasDiff ? <>
        <p className="muted">Это одна задача, включающая выбранные объекты и объекты из MR.</p>
        {summary.loads.map((load) => <div className="mono" key={`${load.target_schema}.${load.target_table}`}>Объект · {load.target_schema}.{load.target_table}</div>)}
        {(combinedAction?.diffTargets || []).map((target) => <div className="mono" key={target}>diff · {target}</div>)}
        <div className="prototype-source-task-actions">
          <button type="button" className="btn btn-primary prototype-combined-task-button"
            disabled={busy || Boolean(combinedAction?.createdIssue)} aria-busy={taskCreating}
            onClick={createTask}>{taskCreating ? "Создаём общую задачу и MR…" : combinedAction?.createdIssue ? `Общая задача ${combinedAction.createdIssue} создана` : combinedTaskLabel(summary.selected, combinedAction?.diffTargets?.length || 0)}</button>
          {combinedAction?.reviewReady && <a className="btn btn-ghost" href="#prototype-task-parameters">Общие параметры задачи</a>}
        </div>
        {!combinedAction?.reviewReady ? <p className="muted">Сначала запустите ревью указанного MR.</p> : !combinedAction?.canCreate && !combinedAction?.createdIssue ? <p className="muted">Заполните общие параметры задачи ниже и исправьте отмеченные ошибки ревью.</p> : null}
      </> : <>
        <p className="muted">Кнопка создаст одну задачу со всеми выбранными объектами. Чтобы включить diff, укажите MR выше и выполните ревью перед созданием.</p>
        <div className="prototype-step-grid">
          {[ ["summary", "Название задачи"], ["direction", "Дашборд КХД/Направление *"], ["release_date", "Дата релиза"] ].map(([name, label]) =>
            <label key={name} className="prototype-step-field"><span className="slow-select-label">{label}</span><input className="slow-entity-select" type={name === "release_date" ? "date" : "text"} value={task[name]} disabled={busy} onChange={(e) => { setTask((prev) => ({ ...prev, [name]: e.target.value })); onTaskDefaults?.(name, e.target.value); }} /></label>)}
          <label className="prototype-step-field"><span className="slow-select-label">Родительская задача</span>
            <div style={{ display: "flex", gap: 8 }}>
              <input className="slow-entity-select" value={task.parent_issue} disabled={busy} placeholder={mode === "ohd" ? "SDS-123" : "DWH-123"}
                onChange={(e) => { const value = e.target.value.toUpperCase(); setTask((prev) => ({ ...prev, parent_issue: value })); onTaskDefaults?.("parent_issue", value); }}
                onBlur={lookupParent} />
              <button type="button" className="btn btn-ghost" disabled={busy || !task.parent_issue.trim()} onClick={lookupParent}>{parentLoading ? "Загружаем…" : "Подтянуть"}</button>
            </div>
            <span className="muted">Из родительской задачи подставится «Дашборд КХД/Направление».</span>
          </label>
        </div>
        <div className="prototype-source-task-actions">
        <button type="button" className="btn btn-primary" disabled={busy || Boolean(created?.issue?.issue_id)} aria-busy={taskCreating} onClick={createTask}>{taskCreating ? "Создаём задачу и MR…" : `Создать задачу · Объекты: ${summary.selected}`}</button>
        </div>
      </>}
      {taskCreating && <p role="status" aria-live="polite">Создаём задачу YouTrack и публикуем MR. Дождитесь результата, повторно нажимать не нужно.</p>}
      {!taskCreating && combinedAction?.blockReason && !combinedAction?.createdIssue && <p className="muted">{combinedAction.blockReason}</p>}
      {combinedAction?.error && <p className="page-error" role="alert">{combinedAction.error}</p>}
      {!summary.valid && <p className="muted">Сначала завершите генерацию всех выбранных таблиц или снимите выбор с ненужных.</p>}
    </div>}
    {error && <p className="page-error">{error}</p>}
    {created && <div className="card">{sourceTaskWarning(created, summary.loads) && <p className="page-error">{sourceTaskWarning(created, summary.loads)}</p>}<div>Задача: <a href={created.issue?.link} target="_blank" rel="noreferrer">{created.issue?.issue_id}</a></div>
      {[created.meta_mr, created.dbt_registry].filter(Boolean).map((mr, index) => mr.mr_url && <div key={index}><a href={mr.mr_url} target="_blank" rel="noreferrer">Открыть MR</a></div>)}
      {[created.meta_error, created.meta_mr_error, created.dbt_registry_error, created.attachment_error].filter(Boolean).map((message) => <p className="page-error" key={message}>{message}</p>)}
    </div>}
  </section>;
});

export default PrototypeSourceLoadPanel;
