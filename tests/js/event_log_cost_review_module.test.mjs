import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const source=fs.readFileSync(new URL('../../dashboard/event_log_cost_review.js',import.meta.url),'utf8');
const workspace=fs.readFileSync(new URL('../../dashboard/event_log_workspace.js',import.meta.url),'utf8');

test('cost extension loads without DOM or data access',()=>{
  const scope={window:{}};
  vm.runInNewContext(source,scope);
  assert.deepEqual(Object.keys(scope.window),['owgEventLogCostReview']);
  assert.equal(typeof scope.window.owgEventLogCostReview.create,'function');
  assert.equal(Object.isFrozen(scope.window.owgEventLogCostReview),true);
});

test('workspace uses extension and optional calculation policy',()=>{
  assert.match(workspace,/featureEnabled\?\.\('event-log-cost-analysis'\)/);
  assert.doesNotMatch(workspace,/function ensurePrice\(/);
  assert.match(source,/function ensurePrice\(/);
  assert.match(source,/if\(analysisEnabled\)actions\.append\(run\)/);
  assert.match(source,/if\(!analysisEnabled\|\|!currentSelection\(\)\)return/);
  assert.match(source,/actions\.append\(saveModel,restore,forget\)/);
  assert.doesNotMatch(source,/encodeURIComponent\(state\.logId\)/);
});
