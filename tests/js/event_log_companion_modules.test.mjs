import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const read=path=>fs.readFileSync(new URL('../../'+path,import.meta.url),'utf8');
const registrySource=read('dashboard/module_registry.js');
const workspaceSource=read('dashboard/event_log_workspace.js');
const companions={
  'event-log-signals-v1':{path:'dashboard/event_log_signals.js',global:'owgEventLogSignals',sections:['signalSection']},
  'event-log-predictions-v1':{path:'dashboard/event_log_predictions.js',global:'owgEventLogPredictions',sections:['predictionSection','nextActivitySection']},
  'event-log-domain-packs-v1':{path:'dashboard/event_log_domain_packs.js',global:'owgEventLogDomainPacks',sections:['domainPackSection']},
  'event-log-object-review-v1':{path:'dashboard/event_log_object_review.js',global:'owgEventLogObjectReview',sections:['objectMapSection','objectRelationshipSection']},
  'event-log-analysis-v1':{path:'dashboard/event_log_analysis.js',global:'owgEventLogAnalysis',sections:['analysisSection']},
  'event-log-comparison-v1':{path:'dashboard/event_log_comparison.js',global:'owgEventLogComparison',sections:['impactSection','breakdownSection','clusterSection','rootCauseSection']},
  'event-log-organization-v1':{path:'dashboard/event_log_organization.js',global:'owgEventLogOrganization',sections:['organizationSection','complianceSection']},
  'event-log-case-filter-v1':{path:'dashboard/event_log_case_filter.js',global:'owgEventLogCaseFilter',sections:['caseFilterSection']},
  'event-log-temporal-v1':{path:'dashboard/event_log_temporal.js',global:'owgEventLogTemporal',sections:['timePatternSection','waitingSection','dueDatesSection','driftSection']},
  'event-log-conformance-v1':{path:'dashboard/event_log_conformance.js',global:'owgEventLogConformance',sections:['modelChangeSection','modelQualitySection','footprintsSection','petriReplaySection','temporalProfileSection']},
};
const declaredKit=source=>JSON.parse(source.match(/const KIT=(\[[^\]]*\]);/)[1]);

function load(config,paths){
  const window={};
  if(config)window.__owgDashboardModuleConfig=config;
  const document={readyState:'complete',addEventListener(){}};
  const context={window,document,MutationObserver:class{observe(){}}};
  vm.runInNewContext(registrySource,context);
  for(const path of paths)vm.runInNewContext(read(path),context);
  return window;
}

test('companions publish only a bind method under the event-log owner',()=>{
  const window=load({modules:{'event-log':{card:'owgEventLogCard',panel:'panel-evidence'}},features:{'event-log':true}},
    Object.values(companions).map(c=>c.path));
  for(const [name,companion] of Object.entries(companions)){
    const contract=window.owgDashboardModules.resolveContract(name);
    assert.deepEqual(Object.keys(contract),['bind'],name);
    assert.equal(Object.isFrozen(contract),true);
    assert.equal(window.owgDashboardModules.publishContract('process-mining',name,{bind(){}}),false,'wrong owner');
    assert.equal(typeof window[companion.global].bind,'function');
  }
});

test('a disabled event-log feature resolves no signal or prediction contract',()=>{
  const window=load({modules:{},features:{'event-log':false}},Object.values(companions).map(c=>c.path));
  for(const name of Object.keys(companions))assert.equal(window.owgDashboardModules.resolveContract(name),undefined);
});

test('binding names every missing workspace helper and returns only the declared sections',()=>{
  for(const companion of Object.values(companions)){
    const source=read(companion.path);
    const window=load(undefined,[companion.path]);
    const kit=declaredKit(source);
    assert.throws(()=>window[companion.global].bind({}),new RegExp('helpers missing: '+kit[0]));
    const partial=Object.fromEntries(kit.slice(1).map(name=>[name,()=>{}]));
    assert.throws(()=>window[companion.global].bind(partial),new RegExp('helpers missing: '+kit[0]+'$'));
    const sections=window[companion.global].bind(Object.fromEntries(kit.map(name=>[name,()=>{}])));
    assert.deepEqual(Object.keys(sections),companion.sections);
    assert.equal(Object.isFrozen(sections),true);
  }
});

test('the workspace supplies every helper each companion declares',()=>{
  const supplied=workspaceSource.match(/if\(found\)return found\.bind\(\{([^}]*)\}\);/)[1].split(',');
  for(const companion of Object.values(companions)){
    for(const name of declaredKit(read(companion.path)))assert.ok(supplied.includes(name),companion.path+' needs '+name);
    for(const section of companion.sections)
      assert.doesNotMatch(workspaceSource,new RegExp('function '+section+'\\('),section+' is defined only in its companion');
  }
});

test('pure rule builders remain available for direct checks',()=>{
  const signals=load(undefined,[companions['event-log-signals-v1'].path]).__owgEventLogSignalModel;
  assert.deepEqual(Object.keys(signals),['newCaseChange','signalRule']);
  assert.throws(()=>signals.signalRule({name:''}),/Name the signal/);
  const predictions=load(undefined,[companions['event-log-predictions-v1'].path]).__owgEventLogPredictionModel;
  assert.deepEqual(Object.keys(predictions),['predictionSpec']);
  assert.equal(predictions.predictionSpec({ends:['Close']}).limit,50);
  const organization=load(undefined,[companions['event-log-organization-v1'].path]).__owgEventLogOrganizationModel;
  assert.deepEqual(Object.keys(organization),['complianceRule']);
  assert.equal(Object.isFrozen(organization),true);
  assert.deepEqual({...organization.complianceRule({template:'response_within',a:'Order',b:'Pay',hours:'2'})},{template:'response_within',a:'Order',b:'Pay',seconds:7200});
  assert.throws(()=>organization.complianceRule({template:'precedence',a:'Order',b:'Order'}),/different activity B/);
  const caseFilter=load(undefined,[companions['event-log-case-filter-v1'].path]).__owgEventLogCaseFilterModel;
  assert.deepEqual(Object.keys(caseFilter),['durationText','moreFilterText','rangeText']);
  assert.equal(Object.isFrozen(caseFilter),true);
  assert.equal(caseFilter.durationText({min:3600,max:5400}),'case duration \u2265 1 h and < 1.5 h');
  assert.equal(caseFilter.rangeText({name:'amount',min:10}),'10 \u2264 amount');
  assert.equal(caseFilter.moreFilterText({started_from:'2026-01-02T00:00:00Z',started_before:'2026-01-03T04:05:06Z',events:{min:2,max:2},rework:false}),
    'started from 2026-01-02; started before 2026-01-03 04:05:06 UTC; events per case = 2; repeats no activity');
});
