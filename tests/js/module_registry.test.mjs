import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const source=fs.readFileSync(new URL('../../dashboard/module_registry.js',import.meta.url),'utf8');

function registry(config,readyState='complete'){
  const callbacks=[];
  const window={__owgDashboardModuleConfig:config};
  const document={readyState,addEventListener:(name,fn)=>{if(name==='DOMContentLoaded')callbacks.push(fn);}};
  vm.runInNewContext(source,{window,document});
  return {...window.owgDashboardModules,callbacks};
}

test('explicit inventory refuses stale disabled cards and duplicate mounts',()=>{
  let count=0;
  const {register}=registry({modules:{'focus-report':{card:'x',panel:'y'}}});
  register('offline-work-log',()=>count++);
  register('focus-report',()=>count++);
  register('focus-report',()=>count++);
  assert.equal(count,1);
});

test('standalone fallback preserves DOM-ready build order',()=>{
  const values=[];
  const {register,callbacks}=registry(undefined,'loading');
  register('one',()=>values.push('one'));
  register('two',()=>values.push('two'));
  assert.deepEqual(values,[]);
  callbacks.forEach(fn=>fn());
  assert.deepEqual(values,['one','two']);
});

test('empty explicit inventory mounts nothing',()=>{
  let count=0;
  registry({modules:{}}).register('focus-report',()=>count++);
  assert.equal(count,0);
});


test('feature availability is independent of root-card registration',()=>{
  const {enabled,featureEnabled}=registry({
    modules:{'event-log':{card:'x',panel:'y'}},
    features:{'event-log':true,'event-log-simulation':false,'event-log-model-review':true}
  });
  assert.equal(enabled('event-log'),true);
  assert.equal(enabled('event-log-model-review'),false);
  assert.equal(featureEnabled('event-log-model-review'),true);
  assert.equal(featureEnabled('event-log-simulation'),false);
  assert.equal(featureEnabled('unknown'),false);
  assert.equal(registry(undefined).featureEnabled('event-log-simulation'),true);
  assert.equal(registry({features:{}}).featureEnabled('event-log'),false);
});
