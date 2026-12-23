import {test} from 'node:test';
import assert from 'node:assert/strict';
import {describeExecution,runStart} from '../../dashboard/ai_implementation_evidence_picker.js';
test('a run is described by what the owner saw, not only its hash',()=>{
  assert.equal(describeExecution({observed:{duration_seconds:254,apps:['Zendesk','Stripe'],titles:['Ticket 4821\n refund - Zendesk']}}),
    '4 min · Zendesk → Stripe · “Ticket 4821 refund - Zendesk”');
  assert.equal(describeExecution({observed:{duration_seconds:20,apps:[],titles:[]}}),'under 1 min');
});
test('missing or unexpected descriptions stay empty',()=>{
  for(const run of [undefined,{},{observed:null},{observed:'x'},{observed:{apps:'x',titles:[1,' '],duration_seconds:-1}}])assert.equal(describeExecution(run),'');
  assert.equal(runStart(undefined),'Unknown start');assert.notEqual(runStart('2026-12-22T09:06:37+00:00'),'Unknown start');
});
