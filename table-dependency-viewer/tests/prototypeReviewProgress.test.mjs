import test from 'node:test';
import assert from 'node:assert/strict';
import { reviewItemProgress, reviewProgressSummary } from '../src/utils/prototypeReviewProgress.js';
const failed = { item_id: 'a', execution: { status: 'error' } };
const progress = status => ({ item_statuses: { a: { status, target_fqn: 'dm.a' } } });

test('retry immediately replaces old error with queue and live SQL/checking stages', () => {
  for (const stage of ['queued', 'running', 'sql_done', 'checking']) {
    const state = reviewItemProgress(failed, progress(stage), true);
    assert.equal(state.status, stage);
    assert.equal(state.tone, 'pending');
  }
  assert.match(reviewItemProgress(failed, progress('sql_done'), true).label, /ожидает проверок/);
});
test('unselected objects keep the previous result during a retry', () => {
  assert.equal(reviewItemProgress({ item_id: 'b', execution: { status: 'ok' } }, progress('running'), true).status, 'ok');
  assert.equal(reviewItemProgress({ ...failed, item_id: 'c' }, progress('running'), true).status, 'error');
});
test('completion uses the refreshed result and duplicate counts alone do not downgrade successful SQL', () => {
  assert.equal(reviewItemProgress({ ...failed, execution: { status: 'ok' } }, progress('queued'), false).status, 'ok');
  assert.equal(reviewItemProgress({ ...failed, execution: { status: 'ok' }, checks: { duplicate_groups: 2 } }, null, false).status, 'ok');
  assert.equal(reviewItemProgress(failed, null, false).status, 'error');
  assert.equal(reviewItemProgress({ item_id: 'v', is_clickhouse_view: true }, null, false).status, 'skipped');
});
test('corrected item IDs and explicit count checks have their own live state', () => {
  const state = { item_id_aliases: { a: 'new' }, item_statuses: { new: { status: 'running' } } };
  assert.equal(reviewItemProgress(failed, state, true).status, 'running');
  assert.equal(reviewItemProgress({ ...failed, rechecking: true }, null, false).status, 'checking');
});
test('an interrupted polling request never marks pending items as successful', () => {
  assert.equal(reviewItemProgress(failed, { ...progress('checking'), local_error: true }, false).status, 'interrupted');
});
test('SQL completion is not full object completion; summary counts only terminal states', () => {
  const summary = reviewProgressSummary({ item_statuses: {
    a: { status: 'ok' }, b: { status: 'warning' }, c: { status: 'sql_done' },
    d: { status: 'checking', target_fqn: 'dm.d' }, e: { status: 'queued' },
  } });
  assert.deepEqual(summary, { done: 2, total: 5, active: 'dm.d' });
});
