import test from 'node:test';
import assert from 'node:assert/strict';
import {entityText,entityMoveError} from '../src/utils/prototypeEntityMove.js';

test('entity input becomes uppercase without changing field/table names',()=>{
  assert.equal(entityText('transportation, Daily'),'TRANSPORTATION, DAILY');
  assert.equal(entityText('Транспортировка'),'ТРАНСПОРТИРОВКА');
});
test('only an explicit valid single-entity move can be submitted',()=>{
  assert.equal(entityMoveError({}), '');
  assert.ok(entityMoveError({move_from_entity:'OLD',move_to_entity:''}));
  for(const to of ['old','A,B','A/B','A\\B','A;B'])assert.ok(entityMoveError({move_from_entity:'OLD',move_to_entity:to}));
  assert.ok(entityMoveError({move_from_entity:'OLD',move_to_entity:'OTHER',original_entity_names:['OLD','OTHER']}));
  assert.equal(entityMoveError({move_from_entity:'OLD',move_to_entity:'NEW',original_entity_names:['OLD']}),'');
});
