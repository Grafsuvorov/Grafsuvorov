export async function lookupPrototypeParentIssue(api, issueValue, mode) {
  const issueId = String(issueValue || "").trim().toUpperCase();
  const context = await api.prototypeReviewParentIssue(issueId, mode);
  const direction = String(context?.direction || "").trim();
  if (!direction) {
    throw new Error(`В задаче ${issueId} не удалось прочитать «Дашборд КХД/Направление». Проверьте заполнение поля и доступ токена приложения к нему.`);
  }
  return { ...context, issue_id: context?.issue_id || issueId, direction };
}

export function summarizeSourceBatch(rows) {
  const selected = rows.filter((row) => row.selected);
  const loads = selected.filter((row) => row.ready && !row.busy).map((row) => row.ready);
  const seen = new Set();
  const errors = [];
  for (const load of loads) {
    const target = `${load.target_schema}.${load.target_table}`.toLowerCase();
    if (seen.has(target)) errors.push(`Таблица ${load.target_schema}.${load.target_table} добавлена несколько раз`);
    seen.add(target);
  }
  return { loads, selected: selected.length, ready: loads.length,
    valid: loads.length === selected.length && !errors.length, busy: rows.some((row) => row.busy || row.lookupBusy), errors };
}

export function sourceTargetKey(value) {
  return String(value || '').trim().replace(/^"|"$/g, '').toLowerCase();
}

export function sourceDetailsForm(form, details, touched = new Set()) {
  const meta = details.metadata || {};
  const values = {
    fields: details.metadata_source !== "dbt" && details.fields_source === "dev" ? details.fields : (meta.fields || details.fields || "ALL"),
    primary_key: meta.primary_key || (meta.key_attributes || meta.unique_key || []).map((name) => `"${name}"`).join(' || ') || details.primary_key,
    target_unique_key: meta.target_unique_key || (meta.unique_key || meta.key_attributes || []).map((name) => `"${name}"`).join(' || '),
    source_schema: meta.source_schema_name,
    source_table: meta.source_table_name,
    source_filter: meta.source_filter ?? "",
    entity_name: details.entity_name || meta.entity_name || (Array.isArray(meta.entity) ? meta.entity.join(", ") : meta.entity),
    distribution_field: meta.distribution_field,
    server_id: meta.source_id == null ? undefined : String(meta.source_id),
  };
  const next = { ...form, target_table: details.table_name || form.target_table };
  for (const [key, value] of Object.entries(values)) {
    if (value !== undefined && value !== null && value !== '' && !touched.has(key)) next[key] = value;
  }
  return next;
}

export function sourceTaskWarning(response, submittedLoads) {
  if (!response?.issue?.issue_id || !submittedLoads.length) return '';
  const expected = submittedLoads.map((load) => `${load.target_schema}.${load.target_table}`.toLowerCase()).sort();
  const actual = response.task_contents?.source_targets?.map((target) => target.toLowerCase()).sort();
  if (!actual || expected.join('|') !== actual.join('|')) {
    return `Задача ${response.issue.issue_id} создана, но API не подтвердил включение всех объектов из источников (${expected.join(', ')}). Проверьте состав задачи и обновление API; повторное создание создаст другую задачу.`;
  }
  return '';
}

export function combinedTaskLabel(sourceCount, diffCount) {
  return `Создать общую задачу · Объекты: ${sourceCount} · diff: ${diffCount}`;
}

export function taskCreationBlockReason({ mrInput, result, sources, items, hasDirection, unresolvedItemsCount }) {
  if (result?.issue?.issue_id) return `Задача ${result.issue.issue_id} уже создана`;
  if (sources.busy) return 'Дождитесь завершения генерации и подстановки параметров объектов';
  if (!sources.valid) return sources.errors?.[0] || 'Завершите генерацию всех выбранных объектов или снимите их выбор';
  if (!String(mrInput || '').trim() && !sources.loads.length) return 'Добавьте объекты из источников или выполните ревью MR';
  if (String(mrInput || '').trim()) {
    if (!result || result.mapping_required) return 'Сначала выполните ревью указанного MR';
    if (result.composition_stale) return 'Состав объектов MR изменился. Запустите полный review перед созданием задачи';
    if (items.some((item) => item.source_stale)) return 'SQL некоторых объектов изменился. Перезапустите отмеченные объекты';
    if (items.some((item) => item.sql_variant_mode === 'separate' && item.checks_stale)) return 'Ключи алгоритма изменились. Повторите review алгоритмов';
    if (unresolvedItemsCount > 0) return `Заполните обязательные поля у объектов diff: ${unresolvedItemsCount}`;
    if (!items.length && !result.deleted_files?.length) return 'В ревью нет объектов для создания задачи';
  }
  if (!hasDirection) return 'Заполните обязательное поле «Дашборд КХД/Направление» в общих параметрах задачи';
  return '';
}
