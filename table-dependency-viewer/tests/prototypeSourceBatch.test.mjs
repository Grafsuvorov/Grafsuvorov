import test from 'node:test';
import assert from 'node:assert/strict';
import { summarizeSourceBatch, sourceDetailsForm } from '../src/utils/prototypeSourceBatch.js';
const a = { selected: true, ready: { target_schema: 'stg', target_table: 'First' }, busy: false };
test('another unfinished table blocks submission while preserving successful result', () => {
  const state = summarizeSourceBatch([a, { selected: true, ready: null }]);
  assert.equal(state.valid, false); assert.equal(state.ready, 1); assert.deepEqual(state.loads, [a.ready]);
});
test('deselecting a failed table permits submitting remaining successful tables', () => {
  const state = summarizeSourceBatch([a, { selected: false, ready: null }]);
  assert.equal(state.valid, true); assert.equal(state.selected, 1);
});
test('duplicate targets cannot silently overwrite one another', () => {
  const state = summarizeSourceBatch([a, { ...a, ready: { target_schema: 'stg', target_table: 'FIRST' } }]);
  assert.equal(state.valid, false); assert.equal(state.errors.length, 1);
});
test('editing or regenerating a row invalidates only that row and never submits a running result', () => {
  assert.equal(summarizeSourceBatch([a, { ...a, busy: true }]).valid, false);
  assert.deepEqual(summarizeSourceBatch([a, { ...a, ready: null }]).loads, [a.ready]);
});

test('existing target matching ignores display quotes and case without changing physical name', async () => {
  const { sourceTargetKey, sourceDetailsForm } = await import('../src/utils/prototypeSourceBatch.js');
  assert.equal(sourceTargetKey(' "BIP_/BIC/Name" '), sourceTargetKey('bip_/bic/name'));
  const form = { target_table: 'bip_/bic/name', fields: 'ALL', server_id: '', primary_key: '', source_schema: '' };
  const next = sourceDetailsForm(form, { table_name: 'BIP_/BIC/Name', fields: 'ID,KEY', primary_key: '"ID"', metadata: { source_id: 2, source_schema_name: 'SAPSR3' } });
  assert.equal(next.target_table, 'BIP_/BIC/Name');
  assert.equal(next.server_id, '2'); assert.equal(next.fields, 'ID,KEY'); assert.equal(next.source_schema, 'SAPSR3');
});
test('autofill preserves fields manually edited while the lookup was pending', async () => {
  const { sourceDetailsForm } = await import('../src/utils/prototypeSourceBatch.js');
  const next = sourceDetailsForm({ fields: 'CUSTOM', primary_key: 'MANUAL' },
    { fields: 'ID,KEY', primary_key: '"ID"', entity_name: 'DAILY' }, new Set(['fields', 'primary_key']));
  assert.equal(next.fields, 'CUSTOM'); assert.equal(next.primary_key, 'MANUAL'); assert.equal(next.entity_name, 'DAILY');
});

test('missing STG confirmation from an old server cannot look like complete success', async () => {
  const { sourceTaskWarning } = await import('../src/utils/prototypeSourceBatch.js');
  const loads = [{ target_schema: 'stg', target_table: 'First' }, { target_schema: 'stg', target_table: 'Second' }];
  assert.match(sourceTaskWarning({ issue: { issue_id: 'DWH-19' } }, loads), /не подтвердил/);
  assert.equal(sourceTaskWarning({ issue: { issue_id: 'DWH-19' }, task_contents: { source_targets: ['stg.Second', 'stg.First'] } }, loads), '');
  assert.match(sourceTaskWarning({ issue: { issue_id: 'DWH-19' }, task_contents: { source_targets: ['stg.First'] } }, loads), /не подтвердил/);
});

test('combined button explicitly names both STG and diff counts', async () => {
  const { combinedTaskLabel } = await import('../src/utils/prototypeSourceBatch.js');
  assert.equal(combinedTaskLabel(2, 1), 'Создать общую задачу · Объекты: 2 · diff: 1');
});

test('saved YAML projection and keys win over physical DEV fields', async () => {
  const { sourceDetailsForm } = await import('../src/utils/prototypeSourceBatch.js');
  const result = sourceDetailsForm({ fields: 'ALL', primary_key: '' }, {
    fields: 'ID,DEV_ONLY', primary_key: 'DEV_ONLY', metadata: { fields: 'ID,SOURCE', key_attributes: ['ID'] }
  });
  assert.equal(result.fields, 'ID,SOURCE');
  assert.equal(result.primary_key, '"ID"');
});

test('creation explains missing common metadata and permits the complete STG and diff batch', async () => {
  const { taskCreationBlockReason } = await import('../src/utils/prototypeSourceBatch.js');
  const args = { mrInput: '78', result: {}, sources: summarizeSourceBatch([a]), items: [{ target_fqn: 'dm.example' }], hasDirection: false, unresolvedItemsCount: 0 };
  assert.match(taskCreationBlockReason(args), /Дашборд КХД/);
  assert.equal(taskCreationBlockReason({ ...args, hasDirection: true }), '');
  assert.match(taskCreationBlockReason({ ...args, hasDirection: true, unresolvedItemsCount: 2 }), /diff: 2/);
  assert.match(taskCreationBlockReason({ ...args, sources: summarizeSourceBatch([a, { selected: true }]) }), /генерацию/);
  assert.match(taskCreationBlockReason({ ...args, result: null }), /ревью/);
  assert.match(taskCreationBlockReason({ ...args, items: [{ source_stale: true }] }), /SQL/);
  assert.match(taskCreationBlockReason({ ...args, result: { issue: { issue_id: 'DWH-42' } } }), /DWH-42/);
});


test('dbt source filter and entities autofill without replacing a manual filter', () => {
  const form = { target_table: 'T', source_filter: '' };
  const details = { metadata: { source_filter: '\"MANDT\" = \'700\'', entity: ['DAILY'] } };
  assert.equal(sourceDetailsForm(form, details).source_filter, '\"MANDT\" = \'700\'');
  assert.equal(sourceDetailsForm(form, details).entity_name, 'DAILY');
  assert.equal(sourceDetailsForm({ ...form, source_filter: 'manual' }, details, new Set(['source_filter'])).source_filter, 'manual');
});

test('parent lookup keeps the selected contour and returns dashboard text', async () => {
  const { lookupPrototypeParentIssue } = await import('../src/utils/prototypeSourceBatch.js');
  for (const mode of ['khd', 'ohd']) {
    const calls = [];
    const api = { prototypeReviewParentIssue: async (...args) => {
      calls.push(args);
      return { issue_id: 'SDS-17', direction: ' FI-0100 Дебиторская и кредиторская задолженность ' };
    } };
    const result = await lookupPrototypeParentIssue(api, ' sds-17 ', mode);
    assert.deepEqual(calls, [['SDS-17', mode]]);
    assert.equal(result.direction, 'FI-0100 Дебиторская и кредиторская задолженность');
  }
});

test('empty parent dashboard is reported instead of silently preserving unrelated direction', async () => {
  const { lookupPrototypeParentIssue } = await import('../src/utils/prototypeSourceBatch.js');
  await assert.rejects(lookupPrototypeParentIssue({ prototypeReviewParentIssue: async () => ({ direction: '' }) },
    'SDS-17', 'ohd'), /SDS-17.*Дашборд КХД\/Направление/);
  await assert.rejects(lookupPrototypeParentIssue({ prototypeReviewParentIssue: async () => { throw Error('HTTP 403'); } },
    'SDS-17', 'ohd'), /HTTP 403/);
});

test('dbt details restore saved source columns instead of physical DEV columns', () => {
  const form = { fields: 'ALL', primary_key: '', source_filter: '' };
  const details = { fields_source: 'dev', metadata_source: 'dbt', fields: 'Id,/BIC/KEY,Value',
    metadata: { fields: 'STALE_YAML_FIELD', unique_key: ['Id', '/BIC/KEY'], source_schema_name: 'SAPSR3',
      source_table_name: '/RUSAL/TABLE', source_filter: 'ID > 0', source_id: 29, distribution_field: 'RN' } };
  const result = sourceDetailsForm(form, details);
  assert.equal(result.fields, 'STALE_YAML_FIELD');
  assert.equal(result.primary_key, '"Id" || "/BIC/KEY"');
  assert.equal(result.source_schema, 'SAPSR3');
  assert.equal(result.source_table, '/RUSAL/TABLE');
  assert.equal(result.server_id, '29');
  assert.equal(result.source_filter, 'ID > 0');
  assert.equal(result.distribution_field, 'RN');
  assert.equal(sourceDetailsForm({ ...form, fields: 'MANUAL' }, details, new Set(['fields'])).fields, 'MANUAL');
});

test('dbt source and DQ keys remain independent and manual changes survive lookup', () => {
  const details = { metadata_source: 'dbt', fields: 'EBELN,EBELP', metadata: {
    fields: 'EBELN,EBELP', primary_key: '"MANDT" || "EBELN" || "EBELP"',
    target_unique_key: '"EBELN" || "EBELP"', unique_key: ['EBELN', 'EBELP']
  } };
  const result = sourceDetailsForm({}, details);
  assert.equal(result.primary_key, '"MANDT" || "EBELN" || "EBELP"');
  assert.equal(result.target_unique_key, '"EBELN" || "EBELP"');
  assert.equal(sourceDetailsForm({ target_unique_key: 'CUSTOM' }, details,
    new Set(['target_unique_key'])).target_unique_key, 'CUSTOM');
  assert.equal(sourceDetailsForm({}, { ...details, metadata: { ...details.metadata, fields: 'ALL' } }).fields, 'ALL');
});
