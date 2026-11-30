import test from 'node:test';
import assert from 'node:assert/strict';
import { holidayOperationResult, observeHolidayLoads } from '../src/utils/holidayLoadFeedback.js';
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
  const f = fixture(async path => json({}, path.includes('bad') ? 500 : 200));
  try { await Promise.all([f.target.fetch('/api/metrics'), f.target.fetch('/api/bad'), f.target.fetch('/api/tables')]); await pause(); assert.deepEqual(f.events, ['error']); }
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
  const body = { status: 'ok', issue: { issue_id: 'DWH-1' } };
  const f = fixture(async () => json(body));
  try { const response = await f.target.fetch('/api/admin/prototype-review/create-issue', { method: 'POST' }); assert.deepEqual(await response.json(), body); await pause(); assert.deepEqual(f.events, ['success']); }
  finally { f.stop(); }
});
test('large read-only responses do not get cloned and parsed for decorations', async () => {
  const f = fixture(async () => ({ ok: true, clone: () => { throw Error('Must not clone catalog'); } }));
  try { await f.target.fetch('/api/tables'); await pause(); assert.deepEqual(f.events, ['success']); } finally { f.stop(); }
});
test('network failure is reported and rethrown unchanged, canceled requests are quiet', async () => {
  const failure = new Error('network');
  const f = fixture(async () => { throw failure; });
  try { await assert.rejects(f.target.fetch('/api/metrics'), error => error === failure); await pause(); assert.deepEqual(f.events, ['error']); } finally { f.stop(); }
  const a = fixture(async () => { const error = new Error('canceled'); error.name = 'AbortError'; throw error; });
  try { await assert.rejects(a.target.fetch('/api/tables')); await pause(); assert.deepEqual(a.events, []); } finally { a.stop(); }
});
test('auth, static assets and other origins are ignored; switching theme restores transport', async () => {
  const original = async () => json({});
  const f = fixture(original);
  await Promise.all(['/auth/audit/event', '/assets/page.js', 'http://another.test/api/metrics'].map(path => f.target.fetch(path)));
  await pause(); assert.deepEqual(f.events, []);
  await f.target.fetch('/api/metrics'); f.stop(); await pause();
  assert.deepEqual(f.events, []); assert.equal(f.target.fetch, original);
});
test('theme change during a request never shows its delayed reaction', async () => {
  let resolve;
  const f = fixture(() => new Promise(r => { resolve = r; }));
  const request = f.target.fetch('/api/metrics'); f.stop(); resolve(json({})); await request; await pause();
  assert.deepEqual(f.events, []);
});

test('HTTP 202 acceptance is not a completion reaction', async () => {
  const f = fixture(async () => json({}, 202));
  try { await f.target.fetch('/api/jobs/start', { method: 'POST' }); await pause(); assert.deepEqual(f.events, []); } finally { f.stop(); }
});
