const RUNNING = new Set(['queued', 'running', 'syncing', 'pending', 'starting', 'in_progress', 'accepted']);
const FAILED = new Set(['error', 'failed', 'failure', 'upstream_failed', 'not_configured', 'partial', 'cancelled', 'canceled']);

// Only deliberate checks and data-loading operations, never ordinary UI reads/writes.
export function holidayLoadKind(path, method = 'GET') {
  method = method.toUpperCase();
  if (method === 'GET' && /^\/api\/admin\/prototype-review\/run-status\/[^/]+\/?$/.test(path)) return 'poll';
  if (method !== 'POST') return null;
  if (/^\/api\/admin\/(?:dev-meta|dev-copy(?:\/schema-sync)?)\/dag-status\/?$/.test(path)) return 'poll';
  if (/^\/api\/admin\/(?:prototype-review\/run-start|(?:dev-meta|dev-copy(?:\/schema-sync)?)\/run-dag)\/?$/.test(path)) return 'start';
  if (/^\/api\/admin\/(?:prototype-review\/(?:run|check-table|source-load\/run|business-dq\/validate)|(?:dev-meta|entity-meta)\/validate|entity-meta\/run-sql|meta-workspace\/validate-all)\/?$/.test(path)) return 'check';
  return null;
}

function hasTerminalState(payload) {
  if (!payload || typeof payload !== 'object') return false;
  const state = String(payload.dag_run_state || payload.state || payload.status || '').toLowerCase();
  if (RUNNING.has(state)) return false;
  if (FAILED.has(state) || ['completed', 'success'].includes(state)) return true;
  return ['result', 'response', 'dag_run'].some(key => hasTerminalState(payload[key]));
}

// HTTP 200 can still contain a failed SQL check or an unfinished background job.
export function holidayOperationResult(payload) {
  if (!payload || typeof payload !== 'object') return 'success';
  const state = String(payload.dag_run_state || payload.state || payload.status || '').toLowerCase();
  if (FAILED.has(state) || payload.success === false || payload.valid === false || payload.validation?.valid === false || payload.summary?.invalid > 0) return 'error';
  if (payload.error || payload.error_message || payload.meta_error || payload.meta_mr_error || payload.dbt_registry_error || payload.attachment_error || payload.validation_errors?.length || payload.issue?.status === 'not_configured') return 'error';
  if (RUNNING.has(state)) return 'pending';
  for (const key of ['execution', 'preparation', 'review_items', 'results', 'gp_results', 'click_results']) {
    if (Array.isArray(payload[key]) && payload[key].some(item => item?.status === 'error' || item?.execution?.status === 'error' || item?.valid === false || item?.validation?.valid === false)) return 'error';
  }
  for (const key of ['result', 'response', 'dag_run']) {
    if (payload[key] && typeof payload[key] === 'object') {
      const nested = holidayOperationResult(payload[key]);
      if (nested !== 'success') return nested;
    }
  }
  if ((payload.job_id || payload.launch_job_id) && !['completed', 'success', 'ok'].includes(state)) return 'pending';
  return 'success';
}

export function observeHolidayLoads(onResult, target = window, { quietMs = 650 } = {}) {
  const original = target.fetch;
  let active = true, pending = 0, outcome = null, timer = null;
  const terminals = new Map();
  const schedule = () => {
    target.clearTimeout(timer);
    if (!active || pending || !outcome) return;
    timer = target.setTimeout(() => {
      if (!active) return;
      const result = outcome;
      outcome = null;
      onResult(result);
    }, quietMs);
  };
  const record = (kind, terminalKey) => {
    if (!active || kind === 'pending') return;
    if (terminalKey) {
      if (terminals.get(terminalKey) === kind) return;
      terminals.set(terminalKey, kind);
      if (terminals.size > 128) terminals.delete(terminals.keys().next().value);
    }
    if (outcome !== 'error') outcome = kind;
  };
  const wrapped = async (input, init) => {
    let url;
    try { url = new URL(typeof input === 'string' || input instanceof URL ? String(input) : input.url, target.location.href); } catch { return original.call(target, input, init); }
    if (url.origin !== target.location.origin || !url.pathname.startsWith('/api/')) return original.call(target, input, init);
    const method = String(init?.method || input?.method || 'GET').toUpperCase();
    const kind = holidayLoadKind(url.pathname, method);
    if (!kind) return original.call(target, input, init);
    const poll = kind === 'poll';
    let requestBody = {};
    if (poll && typeof init?.body === 'string') { try { requestBody = JSON.parse(init.body); } catch { /* non-JSON request */ } }
    pending += 1;
    target.clearTimeout(timer);
    try {
      const response = await original.call(target, input, init);
      if (!active) return response;
      let payload;
      if (response.ok && response.headers?.get('content-type')?.includes('json')) {
        try { payload = await response.clone().json(); } catch { record('error'); return response; }
      }
      const id = payload?.job_id || payload?.response?.launch_job_id || payload?.launch_job_id || payload?.response?.dag_run_id || payload?.dag_run_id || requestBody.launch_job_id || requestBody.dag_run_id || url.pathname;
      let result = response.ok ? holidayOperationResult(payload) : 'error';
      if (response.ok && (response.status === 202 || kind === 'start' && result !== 'error' || poll && !hasTerminalState(payload))) result = 'pending';
      record(result, poll ? `${id}` : null);
      return response;
    } catch (error) {
      if (error?.name !== 'AbortError') record('error', poll ? String(requestBody.launch_job_id || requestBody.dag_run_id || url.pathname) : null);
      throw error;
    } finally { pending -= 1; schedule(); }
  };
  target.fetch = wrapped;
  return () => {
    active = false;
    target.clearTimeout(timer);
    if (target.fetch === wrapped) target.fetch = original;
  };
}
