import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const source=fs.readFileSync(new URL('../../dashboard/module_registry.js',import.meta.url),'utf8');

function registry(config,readyState='complete'){
  const callbacks=[],observers=[],errors=[];
  const window={__owgDashboardModuleConfig:config};
  const document={body:{},readyState,addEventListener:(name,fn)=>{if(name==='DOMContentLoaded')callbacks.push(fn);}};
  class MutationObserver {
    constructor(render){observers.push({render});this.entry=observers.at(-1);}
    observe(target,options){this.entry.target=target;this.entry.options=options;}
  }
  vm.runInNewContext(source,{window,document,MutationObserver,reportError:error=>errors.push(error)});
  return {...window.owgDashboardModules,callbacks,observers,errors};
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


test('extensions respect feature policy and start only once in registration order',()=>{
  const values=[];
  const {register,registerExtension,callbacks}=registry({
    modules:{'event-log':{card:'x',panel:'y'}},
    companions:{quality:'event-log',simulation:'event-log-simulation'},
    features:{'event-log':true,'event-log-simulation':false}
  },'loading');
  register('event-log',()=>values.push('card'));
  registerExtension('event-log','quality',()=>values.push('quality'));
  registerExtension('event-log','quality',()=>values.push('duplicate'));
  registerExtension('event-log-simulation','simulation',()=>values.push('disabled'));
  registerExtension('unknown','unowned',()=>values.push('unknown'));
  registerExtension('event-log','bad key',()=>values.push('invalid'));
  assert.deepEqual(values,[]);
  callbacks.forEach(fn=>fn());
  assert.deepEqual(values,['card','quality']);
});

test('body-observing companions share one observer and isolate callback failures',()=>{
  const calls=[];
  const {registerExtension,observers,errors}=registry(undefined);
  let fail=false;
  registerExtension('event-log','one',()=>{calls.push('one');if(fail)throw Error('test failure');},true);
  registerExtension('event-log','two',()=>calls.push('two'),true);
  registerExtension('event-log','three',()=>calls.push('three'));
  assert.equal(observers.length,1);
  assert.deepEqual(calls,['one','two','three']);
  fail=true;
  observers[0].render();
  assert.deepEqual(calls,['one','two','three','one','two']);
  assert.equal(errors.length,1);
  assert.equal(errors[0].message,'test failure');
});


test('versioned process contracts enforce ownership and expose only declared functions',()=>{
  const {publishContract,resolveContract}=registry({
    features:{'process-mining':true,'process-catalog':true}
  });
  const api={open:()=>1,reset:()=>2,hasDraft:()=>false,reviewedDraft:()=>3,privateState:{secret:'not exported'}};
  assert.equal(publishContract('process-catalog','process-designer-v1',api),false);
  assert.equal(publishContract('process-mining','unknown-v1',api),false);
  assert.equal(publishContract('process-mining','process-designer-v1',{open:()=>1}),false);
  assert.equal(resolveContract('process-designer-v1'),undefined);
  assert.equal(publishContract('process-mining','process-designer-v1',api),true);
  const contract=resolveContract('process-designer-v1');
  assert.equal(contract.open(),1);
  assert.deepEqual(Object.keys(contract),['open','reset','hasDraft','reviewedDraft']);
  assert.equal(Object.isFrozen(contract),true);
  assert.equal(contract.privateState,undefined);
  api.open=()=>9;
  assert.equal(contract.open(),1);
  assert.equal(publishContract('process-mining','process-designer-v1',api),false);
  assert.equal(resolveContract('process-designer-v1'),contract);
});

test('disabled or unknown features cannot publish process contracts',()=>{
  const {publishContract,resolveContract}=registry({features:{'process-mining':false}});
  assert.equal(publishContract('process-mining','agent-starter-v1',{prepare(){}}),false);
  assert.equal(publishContract('process-catalog','process-catalog-v1',{}),false);
  assert.equal(resolveContract('agent-starter-v1'),undefined);
  assert.equal(resolveContract('process-catalog-v1'),undefined);
  assert.equal(resolveContract('unknown-v1'),undefined);
  const standalone=registry(undefined);
  assert.equal(standalone.publishContract('process-mining','agent-starter-v1',{prepare(){}}),true);
});


test('shared helper contracts validate the fixed owner and exact interface',()=>{
  const {publishContract,resolveContract}=registry({features:{'process-mining':true,'process-catalog':true}});
  const specs=[["process-csv-mapping-v1","process-mining",["inspectText","inspectFile","prepareSharedCaseImport"]],["process-case-join-v1","process-mining",["install","reset"]],["process-graph-v1","process-catalog",["layout","draw","drawObserved"]],["process-rule-editor-v1","process-catalog",["render","parseCondition"]],["process-decision-editor-v1","process-catalog",["render","summary"]],["process-catalog-workforce-v1","process-catalog",["install","installJournalWorkbench"]],["opportunity-review-v1","process-mining",["render","reset"]]];
  for(const [name,owner,methods] of specs){
    const api=Object.fromEntries(methods.map(method=>[method,()=>method]));
    api.privateState={};
    const wrong=owner==='process-mining'?'process-catalog':'process-mining';
    assert.equal(publishContract(wrong,name,api),false);
    assert.equal(publishContract(owner,name,{}),false);
    assert.equal(publishContract(owner,name,api),true);
    const contract=resolveContract(name);
    assert.equal(Object.isFrozen(contract),true);
    assert.deepEqual(Object.keys(contract),methods);
    for(const method of methods)assert.equal(contract[method](),method);
    assert.equal(contract.privateState,undefined);
    assert.equal(publishContract(owner,name,api),false);
  }
});


test('contract consumers are explicit, late-bound and feature-gated',()=>{
  const {publishContract,consumeContract}=registry({features:{'process-mining':true,'process-catalog':true,'event-log':false}});
  assert.equal(consumeContract('process-designer','process-catalog-v1'),undefined);
  assert.equal(publishContract('process-catalog','process-catalog-v1',{
    saveDesigner:()=>1,draftObserved:()=>2,draftDiscovered:()=>3,openSaved:()=>4
  }),true);
  assert.equal(consumeContract('process-designer','process-catalog-v1').openSaved(),4);
  assert.equal(consumeContract('process-mining','process-catalog-v1').saveDesigner(),1);
  assert.equal(consumeContract('process-decisions','process-catalog-v1'),undefined);
  assert.equal(consumeContract('unknown-asset','process-catalog-v1'),undefined);
  assert.equal(consumeContract('event-log-workspace','process-catalog-v1'),undefined);
  assert.equal(consumeContract('process-catalog','unknown-v1'),undefined);
});

test('startup ownership survives mutation and rejects stale or misattributed companions',()=>{
  const config={
    modules:{'event-log':{card:'x',panel:'y'},disabled:{card:'z',panel:'y'}},
    features:{'event-log':true,disabled:false,'event-log-simulation':true},
    companions:{compare:'event-log-simulation',blocked:'disabled'}
  };
  const api=registry(config);
  config.companions.compare='event-log';
  config.features.disabled=true;
  config.modules.extra={};
  const calls=[];
  api.register('disabled',()=>calls.push('disabled'));
  api.register('extra',()=>calls.push('extra'));
  api.registerExtension('disabled','blocked',()=>calls.push('blocked'));
  api.registerExtension('event-log','compare',()=>calls.push('wrong owner'));
  api.registerExtension('event-log','unknown',()=>calls.push('unknown'));
  api.registerExtension('event-log-simulation','compare',()=>calls.push('correct'));
  assert.deepEqual(calls,['correct']);
  assert.equal(api.enabled('disabled'),false);
  assert.equal(api.featureEnabled('disabled'),false);
});

test('missing companion inventory cannot mount extensions on a served page',()=>{
  const api=registry({modules:{'event-log':{}}});
  assert.equal(api.featureEnabled('event-log-simulation'),false);
  api.registerExtension('event-log','unknown',()=>assert.fail('unlisted companion'));
});

test('dashboard reporting requires startup opt-in and honors withdrawal',()=>{
  for(const [initial,current,expected] of [[false,true,0],[true,false,0],[true,true,1]]){
    const config={modules:{demo:{card:'card',panel:'panel'}},features:{demo:true},usageEnabled:initial};
    const requests=[];
    const window={__owgDashboardModuleConfig:config,fetch:async(...args)=>requests.push(args)};
    let click;
    const card={contains:()=>true,getClientRects:()=>[{}]};
    const panel={contains:node=>node===card};
    const document={
      readyState:'complete',
      getElementById:id=>({card,panel})[id],
      addEventListener:(name,fn)=>{if(name==='click')click=fn;}
    };
    vm.runInNewContext(source,{window,document});
    window.owgDashboardModules.register('demo',()=>{});
    config.usageEnabled=current;
    config.modules.demo.card='other';
    const target={closest:()=>({value:'private content'})};
    click({isTrusted:false,target});
    assert.equal(requests.length,0);
    click({isTrusted:true,target});
    click({isTrusted:true,target});
    assert.equal(requests.length,expected);
    if(expected){
      assert.equal(requests[0][0],'/v1/module-usage/dashboard/demo');
      assert.equal(requests[0][1].body,undefined);
    }
  }
});


test('event-log and workforce companion calls use declared consumer and provider features',()=>{
  const api=registry({features:{'event-log':true,'process-catalog':true,'process-mining':true}});
  for(const name of ['signals','predictions','domain-packs','object-review','conformance','analysis','temporal','comparison']){
    const contract='event-log-'+name+'-v1';
    assert.equal(api.publishContract('event-log',contract,{bind:()=>name}),true);
    assert.equal(api.consumeContract('event-log-workspace',contract).bind(),name);
    assert.equal(api.consumeContract('process-catalog',contract),undefined);
  }
  assert.equal(api.publishContract('process-catalog','process-catalog-workforce-v1',{install:()=>1,installJournalWorkbench:()=>2}),true);
  assert.equal(api.consumeContract('process-catalog','process-catalog-workforce-v1').install(),1);
  assert.equal(api.publishContract('process-catalog','process-catalog-v1',{saveDesigner:()=>1,draftObserved:()=>2,draftDiscovered:()=>3,openSaved:()=>4}),true);
  assert.equal(api.consumeContract('process-catalog-workforce','process-catalog-v1').openSaved(),4);
  assert.equal(api.consumeContract('process-catalog-workforce','process-catalog-workforce-v1'),undefined);
  const disabled=registry({features:{'event-log':false,'process-catalog':true}});
  assert.equal(disabled.publishContract('process-catalog','process-catalog-v1',{saveDesigner(){},draftObserved(){},draftDiscovered(){},openSaved(){}}),true);
  assert.equal(disabled.consumeContract('event-log-workspace','process-catalog-v1'),undefined);
});
