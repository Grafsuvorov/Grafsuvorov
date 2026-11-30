import test from 'node:test';
import assert from 'node:assert/strict';
import { holidayOperationResult, observeHolidayLoads, holidayLoadKind } from '../src/utils/holidayLoadFeedback.js';
const pause = () => new Promise(resolve => setTimeout(resolve, 25));
const json = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } });
const fixture = (fetch) => {
  const events = [];
  const target = { fetch, location: { href: 'http://app.test/', origin: 'http://app.test' }, setTimeout, clearTimeout };
  const stop = observeHolidayLoads(kind => events.push(kind), target, { quietMs: 5 });
  return { target, events, stop };
};
test('actual background and SQL outcomes take priority over HTTP/wrapper success', () => {
  for (const body of [{ job_id: 'j' }, { status: 'running' }, { status: 'ok', response: { dag_run_state: 'syncing' } }]) assert.equal(holidayOperationResult(body), 'pending');
  for (const body of [{ status: 'ok', response: { dag_run_state: 'failed' } }, { status: 'completed', result: { execution: [{ status: 'error' }] } }, { status: 'ok', validation_errors: ['bad SQL'] }, { status: 'ok', dbt_registry_error: 'failed' }, { status: 'ok', issue: { status: 'not_configured' } }]) assert.equal(holidayOperationResult(body), 'error');
  assert.equal(holidayOperationResult({ status: 'completed', result: { execution: [{ status: 'ok' }] } }), 'success');
});
test('concurrent page requests produce one reaction with errors taking precedence', async () => {
  const f = fixture(async path => json({}, path.includes('entity-meta') ? 500 : 200));
  try { await Promise.all([f.target.fetch('/api/admin/dev-meta/validate', { method: 'POST' }), f.target.fetch('/api/admin/entity-meta/validate', { method: 'POST' }), f.target.fetch('/api/admin/prototype-review/check-table', { method: 'POST' })]); await pause(); assert.deepEqual(f.events, ['error']); }
  finally { f.stop(); }
});
test('background polls are quiet until the final result, duplicate final polls are quiet too', async () => {
  let body = { job_id: 'j' };
  const f = fixture(async () => json(body));
  try {
    await f.target.fetch('/api/admin/prototype-review/run-start', { method: 'POST' }); await pause();
    body = { status: 'running' }; await f.target.fetch('/api/admin/prototype-review/run-status/j'); await pause();
    assert.deepEqual(f.events, []);
    body = { status: 'completed', result: { execution: [{ status: 'error' }] } };
    await f.target.fetch('/api/admin/prototype-review/run-status/j'); await pause();
    await f.target.fetch('/api/admin/prototype-review/run-status/j'); await pause();
    assert.deepEqual(f.events, ['error']);
  } finally { f.stop(); }
});
test('inspection leaves the real response body available to the caller', async () => {
  const body = { valid: true, warnings: [] };
  const f = fixture(async () => json(body));
  try { const response = await f.target.fetch('/api/admin/dev-meta/validate', { method: 'POST' }); assert.deepEqual(await response.json(), body); await pause(); assert.deepEqual(f.events, ['success']); }
  finally { f.stop(); }
});
test('large read-only responses do not get cloned and parsed for decorations', async () => {
  const f = fixture(async () => ({ ok: true, clone: () => { throw Error('Must not clone catalog'); } }));
  try { await f.target.fetch('/api/tables'); await pause(); assert.deepEqual(f.events, []); } finally { f.stop(); }
});
test('network failure is reported and rethrown unchanged, canceled requests are quiet', async () => {
  const failure = new Error('network');
  const f = fixture(async () => { throw failure; });
  try { await assert.rejects(f.target.fetch('/api/admin/dev-meta/validate', { method: 'POST' }), error => error === failure); await pause(); assert.deepEqual(f.events, ['error']); } finally { f.stop(); }
  const a = fixture(async () => { const error = new Error('canceled'); error.name = 'AbortError'; throw error; });
  try { await assert.rejects(a.target.fetch('/api/admin/dev-meta/validate', { method: 'POST' })); await pause(); assert.deepEqual(a.events, []); } finally { a.stop(); }
});
test('auth, static assets and other origins are ignored; switching theme restores transport', async () => {
  const original = async () => json({});
  const f = fixture(original);
  await Promise.all(['/auth/audit/event', '/assets/page.js', 'http://another.test/api/metrics'].map(path => f.target.fetch(path)));
  await pause(); assert.deepEqual(f.events, []);
  await f.target.fetch('/api/admin/dev-meta/validate', { method: 'POST' }); f.stop(); await pause();
  assert.deepEqual(f.events, []); assert.equal(f.target.fetch, original);
});
test('theme change during a request never shows its delayed reaction', async () => {
  let resolve;
  const f = fixture(() => new Promise(r => { resolve = r; }));
  const request = f.target.fetch('/api/admin/dev-meta/validate', { method: 'POST' }); f.stop(); resolve(json({})); await request; await pause();
  assert.deepEqual(f.events, []);
});

test('HTTP 202 acceptance is not a completion reaction', async () => {
  const f = fixture(async () => json({}, 202));
  try { await f.target.fetch('/api/admin/prototype-review/run-start', { method: 'POST' }); await pause(); assert.deepEqual(f.events, []); } finally { f.stop(); }
});

test('ordinary clicks, saves, searches and task creation are quiet even on HTTP errors', async () => {
  const f = fixture(async () => json({ detail: 'error' }, 500));
  try {
    for (const path of ['/api/tables','/api/metrics','/api/admin/dev-meta/save','/api/admin/dev-meta/lock','/api/admin/prototype-review/create-combined-issue','/api/admin/prototype-review/source-load/tables','/api/admin/meta-workspace/branch-file']) {
      await f.target.fetch(path, { method: 'POST' });
      await f.target.fetch(path);
    }
    await pause(); assert.deepEqual(f.events, []);
  } finally { f.stop(); }
});
test('only explicit completion responses finish a poll', async () => {
  let body = { status: 'ok' };
  const f = fixture(async () => json(body));
  try {
    const request = { method: 'POST', body: JSON.stringify({ dag_run_id: 'run-1' }) };
    await f.target.fetch('/api/admin/dev-copy/dag-status', request); await pause(); assert.deepEqual(f.events, []);
    body = { response: { dag_run_state: 'running' } };
    await f.target.fetch('/api/admin/dev-copy/dag-status', request); await pause(); assert.deepEqual(f.events, []);
    body = { response: { dag_run_state: 'success' } };
    await f.target.fetch('/api/admin/dev-copy/dag-status', request); await pause(); assert.deepEqual(f.events, ['success']);
  } finally { f.stop(); }
});
test('bulk validation failures never show a success reaction', () => {
  assert.equal(holidayOperationResult({summary:{invalid:2},gp_results:[{valid:false}]}),'error');
});
test('allowed operation routes and HTTP methods are explicit', () => {
  assert.equal(holidayLoadKind('/api/admin/prototype-review/run-status/j'),'poll');
  for (const path of ['/api/admin/dev-copy/schema-sync/dag-status','/api/admin/dev-meta/dag-status']) assert.equal(holidayLoadKind(path,'POST'),'poll');
  for (const path of ['/api/admin/prototype-review/source-load/run','/api/admin/entity-meta/run-sql','/api/admin/meta-workspace/validate-all','/api/admin/prototype-review/business-dq/validate']) assert.equal(holidayLoadKind(path,'POST'),'check');
  assert.equal(holidayLoadKind('/api/admin/dev-meta/run-dag','POST'),'start');
  assert.equal(holidayLoadKind('/api/admin/dev-meta/validate','GET'),null);
});
