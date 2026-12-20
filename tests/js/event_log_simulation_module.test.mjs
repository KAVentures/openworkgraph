import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const moduleSource=fs.readFileSync(new URL('../../dashboard/event_log_simulation.js',import.meta.url),'utf8');
const workspaceSource=fs.readFileSync(new URL('../../dashboard/event_log_workspace.js',import.meta.url),'utf8');

test('simulation extension loads without touching the DOM or work data',()=>{
  const scope={window:{}};
  vm.runInNewContext(moduleSource,scope);
  assert.equal(typeof scope.window.owgEventLogSimulation.create,'function');
  assert.equal(Object.isFrozen(scope.window.owgEventLogSimulation),true);
  assert.deepEqual(Object.keys(scope.window),['owgEventLogSimulation']);
});

test('workspace owns only the simulation host interface, not its rendering',()=>{
  assert.match(workspaceSource,/feature\.create\(Object\.freeze\(\{state:selected,/);
  assert.doesNotMatch(workspaceSource,/function capacityPanel\(/);
  assert.doesNotMatch(workspaceSource,/function validationBlock\(/);
  assert.match(moduleSource,/function capacityPanel\(/);
  assert.match(moduleSource,/function validationBlock\(/);
  assert.match(moduleSource,/function simulationSection\(/);
  assert.match(workspaceSource,/window\.__owgEventLogModel=\{/);
});
