import {test} from 'node:test';
import assert from 'node:assert/strict';
import {parseCopyList, runCopyQueue} from '../src/utils/devCopyQueue.js';

test('list preserves quoted physical names, maps targets, deduplicates and validates all rows', () => {
  const rows = parseCopyList('dm.a\ndm.a\ndict_stg."TR2_/RUSAL/HFM_CODE" → dict_stg."Other.Table"', 'id > 1');
  assert.equal(rows.length, 2);
  assert.equal(rows[1].payload.source_table_name, 'TR2_/RUSAL/HFM_CODE');
  assert.equal(rows[1].payload.target_table_name, 'Other.Table');
  assert.equal(rows[0].payload.where, 'id > 1');
  for (const value of ['dm.a\nnot_a_table', 'dm.a -> dm_view.a', 'dm.a -> dm.x\ndm.b -> dm.x', '', Array.from({length:51}, (_, i) => `dm.t${i}`).join('\n')]) assert.throws(() => parseCopyList(value));
});
function setup({failure=false, disconnect=false} = {}) {
  const rows = parseCopyList('dm.a\ndm.b').map((row, i) => ({...row, request_id:`id-${i}`}));
  const events = [], polls = {};
  const api = {
    status:async () => ({window:{allowed:true}, airflow:{configured:true}}),
    runDag:async payload => {events.push(`launch:${payload.source_table_name}`); return {response:{response:{dag_run_id:payload.request_id, state:'queued'}}};},
    dagStatus:async ({dag_run_id:id}) => {
      events.push(`poll:${id}`); polls[id] = (polls[id] || 0) + 1;
      if (disconnect && id === 'id-0') throw new Error('network');
      return {response:{dag_run_id:id, dag_run_state:polls[id] === 1 ? 'running' : failure && id === 'id-0' ? 'failed' : 'success'}};
    },
  };
  const options = {api, update:() => {}, current:() => {}, alive:() => true, paused:() => false, wait:async () => {}};
  return {rows, options, events};
}
test('launches serially only after prior terminal status, continues after a confirmed failed DAG', async () => {
  const {rows, options, events} = setup({failure:true});
  await runCopyQueue(rows, options);
  assert.deepEqual(events, ['launch:a','poll:id-0','poll:id-0','launch:b','poll:id-1','poll:id-1']);
  assert.deepEqual(rows.map(r => r.state), ['failed','success']);
});
test('poll error never launches next; resume only polls known run, then advances', async () => {
  const {rows, options, events} = setup({disconnect:true});
  await runCopyQueue(rows, options);
  assert.equal(rows[0].state, 'poll_error'); assert.equal(rows[1].state, 'pending');
  const recovery = setup(); options.api.dagStatus = recovery.options.api.dagStatus;
  await runCopyQueue(rows, options);
  assert.equal(events.filter(e => e === 'launch:a').length, 1);
  assert.equal(rows[1].state, 'success');
});
test('ambiguous launch retries with same request ID; remaining objects wait', async () => {
  const {rows, options, events} = setup();
  const launch = options.api.runDag, ids = [];
  options.api.runDag = async payload => {ids.push(payload.request_id); throw new Error('timeout');};
  await runCopyQueue(rows, options);
  assert.equal(rows[0].state, 'launch_error'); assert.equal(rows[1].state, 'pending');
  options.api.runDag = async payload => {ids.push(payload.request_id); return launch(payload);};
  await runCopyQueue(rows, options);
  assert.deepEqual(ids.slice(0,2), ['id-0','id-0']);
  assert.equal(events.filter(e => e === 'launch:b').length, 1);
});
test('pause waits for current to finish, then stops before next object', async () => {
  const {rows, options, events} = setup(); let pause = false;
  options.wait = async () => {pause = true;}; options.paused = () => pause;
  await runCopyQueue(rows, options);
  assert.equal(rows[0].state, 'success'); assert.equal(rows[1].state, 'pending');
  assert.equal(events.includes('launch:b'), false);
});
test('window closure or configuration absence prevents next launch', async () => {
  const {rows, options, events} = setup();
  options.api.status = async () => ({window:{allowed:false}, airflow:{configured:true}});
  await runCopyQueue(rows, options); assert.deepEqual(events, []);
});
test('leaving page never launches subsequent objects; current run ID is saved', async () => {
  const {rows, options, events} = setup(); let alive = true;
  options.alive = () => alive; const launch = options.api.runDag;
  options.api.runDag = async payload => {alive = false; return launch(payload);};
  await runCopyQueue(rows, options);
  assert.equal(rows[0].run.dag_run_id, 'id-0'); assert.deepEqual(events, ['launch:a']);
});
