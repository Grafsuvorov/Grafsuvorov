import test from 'node:test';
import assert from 'node:assert/strict';
import {pendingOperation,rememberOperation,forgetOperation,operationRecovery} from '../src/utils/objectAccessSession.js';
const key='tdv:object-grants:pending';
function storage(value){const data=new Map(value?[[key,JSON.stringify(value)]]:[]);return {getItem:key=>data.get(key)||null,setItem:(key,value)=>data.set(key,value),removeItem:key=>data.delete(key)};}

test('unsubmitted legacy previews are discarded after status check',()=>{
  const saved=storage({owner:'author',objects:[{table_name:'old'}],grantee:'old-role',preview:{operation_id:'old',files:[{diff:'stale'}]}});
  assert.deepEqual(pendingOperation(saved,'author'),{operation_id:'old',submitted:false});
  assert.equal(operationRecovery({operation_id:'old',state:'previewed'}),null);
  forgetOperation(saved,'author');assert.equal(saved.getItem(key),null);
});
test('only the operation identity is persisted, without form values or diff',()=>{
  const saved=storage();rememberOperation(saved,'author','running-id');
  assert.deepEqual(JSON.parse(saved.getItem(key)),{owner:'author',operation_id:'running-id'});
});
test('completed operations clear while incomplete task links can be recovered',()=>{
  assert.equal(operationRecovery({state:'done',result:{issue:{issue_id:'DWH-1'}}}),null);
  assert.equal(operationRecovery({state:'done',links_pending:true}).state,'links_pending');
  assert.equal(operationRecovery({state:'done',task_pending:true}).state,'task_pending');
});
test('partial and uncertain operations preserve status and result without restoring form fields',()=>{
  for(const state of ['partial','uncertain','processing','creating_issue']){
    const response={operation_id:'id',state,result:{issue:{issue_id:'DWH-1'}}};
    assert.deepEqual(operationRecovery(response),response);
  }
  assert.equal(operationRecovery({state:'invalid',result:{merge_requests:[]}}),null);
});
test('recovery and cleanup are scoped to the current account',()=>{
  const saved=storage({owner:'author',operation_id:'private-id'});
  assert.equal(pendingOperation(saved,'other'),null);
  forgetOperation(saved,'other');assert.deepEqual(pendingOperation(saved,'author'),{operation_id:'private-id',submitted:true});
});

test('submitted request with previewed server state resumes the same operation identity',()=>{
  const saved=storage();rememberOperation(saved,'author','attempted-id');
  const pending=pendingOperation(saved,'author');
  const recovery=operationRecovery({operation_id:pending.operation_id,state:'previewed'},pending.submitted);
  assert.equal(recovery.operation_id,'attempted-id');assert.equal(recovery.state,'ready');
});
