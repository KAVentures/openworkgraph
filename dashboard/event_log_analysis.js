/* Event-log analysis builder: grouped measures, saved case metrics and
 * metric bundles, stage and activity comparisons.
 * Split from event_log_workspace.js without behavior change. The workspace
 * binds its shared helpers through the versioned event-log-analysis-v1
 * contract; this file has no other access to workspace state. */
(function(){
  'use strict';
  // Workspace helpers, bound by the event-log workspace before rendering.
  let el,state,field,button,show,select,api,input,table,setOptions,download,getJSON,duration,section,pct,globalCohort,filterOn,exportButtons,activityLabelLookup;
  const KIT=["el","state","field","button","show","select","api","input","table","setOptions","download","getJSON","duration","section","pct","globalCohort","filterOn","exportButtons","activityLabelLookup"];
  function bind(kit){
    const missing=KIT.filter(name=>!kit||kit[name]===undefined);
    if(missing.length)throw new Error('Event-log workspace helpers missing: '+missing.join(', '));
    ({el,state,field,button,show,select,api,input,table,setOptions,download,getJSON,duration,section,pct,globalCohort,filterOn,exportButtons,activityLabelLookup}=kit);
    return sections;
  }
  const ANALYSIS_DIMENSIONS={
    cases:[['','(none)'],['start_month','Start month'],['start_week','Start week'],['end_week','End week'],['first_activity','First activity'],['last_activity','Last activity'],['variant','Variant'],['has_rework','Rework'],['attribute','Case attribute…']],
    events:[['','(none)'],['activity','Activity'],['resource','Resource'],['month','Month'],['week','Week'],['weekday','Weekday'],['hour','Hour of day'],['attribute','Event attribute…']]};
  const ANALYSIS_MEASURES={
    cases:[['count','Number of cases'],['share','Share of cases'],['median:duration_seconds','Median case time'],['p90:duration_seconds','90th percentile case time'],['avg:duration_seconds','Average case time'],['avg:events','Average events per case'],['max:events','Most events in a case']],
    events:[['count','Number of events'],['cases','Number of cases'],['share','Share of events']]};
  // Builds an analysis spec from form values; throws a readable error.
  function analysisSpec(values){
    const dims=[];
    for(const [kind,name] of [[values.dim1,values.attr1],[values.dim2,values.attr2]]){
      if(!kind)continue;
      if(kind==='attribute'){const n=String(name||'').trim();if(!n)throw new Error('Enter the attribute name.');dims.push('attribute:'+n);}else dims.push(kind);
    }
    const measures=[values.measure1,values.measure2].filter(Boolean).map(m=>{const i=m.indexOf(':');return i<0?{fn:m}:{fn:m.slice(0,i),of:m.slice(i+1)};});
    const spec={level:values.level,dimensions:dims,measures,limit:Number(values.limit)||100};
    if(values.caseType)spec.case_type=values.caseType;
    if(values.cohort&&Object.keys(values.cohort).length)spec.cohort=values.cohort;
    if(values.level==='cases'&&values.metrics&&values.metrics.length)spec.metrics=values.metrics;
    if(values.level==='cases'){
      const where={};const h=Number(values.hours);
      if(values.hours!==''&&values.hours!==undefined){if(!(h>=0))throw new Error('Enter hours as a number.');where.duration_over_seconds=Math.round(h*3600);}
      if(values.endsWith)where.ends_with=values.endsWith;
      if(Object.keys(where).length)spec.where=where;
    }
    return spec;
  }

  // Restore only analysis specs the visible builder can faithfully represent.
  // Validate the complete draft before changing any form controls or metric state.
  function analysisDraft(spec,selectedCaseType=''){
    if(!spec||typeof spec!=='object'||Array.isArray(spec))throw new Error('Saved analysis has no usable definition.');
    // Stored specs echo every optional field as null; null means "not set".
    const unset=o=>o&&typeof o==='object'&&!Array.isArray(o)?Object.fromEntries(Object.entries(o).filter(([,v])=>v!==null)):o;
    const unsetMetric=m=>{const out=unset(m);
      // The default stage selector means nothing without a stage, as the builder writes it.
      if(out&&typeof out==='object'&&!out.from_activity&&!out.to_activity&&out.stage_occurrence==='first')delete out.stage_occurrence;
      return out;};
    spec={...spec,where:unset(spec.where),metrics:Array.isArray(spec.metrics)?spec.metrics.map(unsetMetric):spec.metrics};
    const allowed=new Set(['level','dimensions','measures','limit','metrics','where','case_type','cohort']);
    // A stored spec echoes server defaults; only a non-default value is an unsupported option.
    const defaults={activity_in:'[]',order:'"first_measure_desc"',time_zone:'null',time_of_week:'null'};
    if(Object.keys(spec).some(k=>!allowed.has(k)&&!(Object.hasOwn(defaults,k)&&JSON.stringify(spec[k]??null)===defaults[k])))
      throw new Error('This saved analysis uses options not supported by the builder; use Run instead.');
    if(!['cases','events'].includes(spec.level)||spec.limit!==100)throw new Error('This saved analysis cannot be edited in this builder; use Run instead.');
    if((spec.case_type||'')!==selectedCaseType)throw new Error('Select the saved analysis case notion before loading it.');
    const cohort=spec.cohort??{};
    if(typeof cohort!=='object'||Array.isArray(cohort))throw new Error('Saved analysis has an invalid case filter.');
    if(!Array.isArray(spec.dimensions)||spec.dimensions.length>2)throw new Error('Saved analysis dimensions cannot be edited here.');
    const dimOptions=new Set(ANALYSIS_DIMENSIONS[spec.level].map(x=>x[0]));
    const dims=spec.dimensions.map(d=>{
      if(typeof d!=='string')throw new Error('Saved analysis has an invalid dimension.');
      if(d.startsWith('attribute:')){
        const attribute=d.slice(10);
        if(!attribute.trim())throw new Error('Saved analysis has an empty attribute dimension.');
        return {kind:'attribute',attribute};
      }
      if(!d||!dimOptions.has(d))throw new Error('Saved analysis uses an unsupported dimension.');
      return {kind:d,attribute:''};
    });
    const where=spec.where||{};
    if(!where||typeof where!=='object'||Array.isArray(where)||Object.keys(where).some(k=>!['duration_over_seconds','ends_with'].includes(k)))
      throw new Error('Saved analysis uses filters not supported by the builder.');
    if(spec.level!=='cases'&&Object.keys(where).length)throw new Error('Event analysis has unsupported case filters.');
    let hours='';
    if(Object.hasOwn(where,'duration_over_seconds')){
      const seconds=where.duration_over_seconds;
      if(!Number.isSafeInteger(seconds)||seconds<0)throw new Error('Saved analysis has an invalid duration filter.');
      hours=String(seconds/3600);
    }
    if(where.ends_with!==undefined&&typeof where.ends_with!=='string')throw new Error('Saved analysis has an invalid ending activity.');
    const metrics=spec.metrics||[];
    if(!Array.isArray(metrics)||metrics.length>4||(spec.level==='events'&&metrics.length))
      throw new Error('Saved analysis has metrics the builder cannot represent.');
    const prior=new Set();
    for(const m of metrics){
      if(!m||typeof m!=='object'||Array.isArray(m)||!METRIC_KINDS.some(k=>k[0]===m.kind))
        throw new Error('Saved analysis has an unsupported metric.');
      if(typeof m.name!=='string'||!/^[a-z][a-z0-9_]{0,39}$/.test(m.name)||prior.has(m.name))
        throw new Error('Saved analysis has invalid or duplicate metric names.');
      if(m.kind==='arithmetic'){
        if(m.expression_version!=='1'||!['add','subtract','multiply','divide','minimum','maximum','average','absolute_difference'].includes(m.operation))
          throw new Error('Saved analysis has an unsupported arithmetic expression.');
        for(const operand of [m.left,m.right]){
          if(!operand||!['metric','constant'].includes(operand.kind))throw new Error('Saved analysis has an invalid arithmetic operand.');
          if(operand.kind==='metric'&&!prior.has(operand.name))throw new Error('Saved analysis has an out-of-order metric dependency.');
          if(operand.kind==='constant'&&(!Number.isFinite(operand.value)||typeof operand.unit!=='string'||!/^[A-Za-z%$€£¥/._ -]{1,20}$/.test(operand.unit)))
            throw new Error('Saved analysis has an invalid typed constant.');
        }
      }else{
        // Reuse the form's validation rules for supported non-arithmetic metrics.
        caseMetric({name:m.name,kind:m.kind,from:m.from_activity,to:m.to_activity,
          fromOccurrence:m.from_occurrence,toOccurrence:m.to_occurrence,activity:m.activity,
          attribute:m.attribute,unit:m.unit,statistic:m.statistic,missingPolicy:m.missing_policy,
          statActivity:m.activity,stageFrom:m.from_activity,stageTo:m.to_activity,
          stageOccurrence:m.stage_occurrence});
      }
      prior.add(m.name);
    }
    if(!Array.isArray(spec.measures)||spec.measures.length<1||spec.measures.length>2)
      throw new Error('Saved analysis has an unsupported measure selection.');
    const standard=new Set(ANALYSIS_MEASURES[spec.level].map(x=>x[0]));
    const measures=spec.measures.map(m=>{
      if(!m||typeof m!=='object'||typeof m.fn!=='string')throw new Error('Saved analysis has an invalid measure.');
      const value=m.of==null?m.fn:m.fn+':'+m.of;
      if(!standard.has(value)&&!(spec.level==='cases'&&['median','avg','sum','max'].includes(m.fn)&&
          typeof m.of==='string'&&m.of.startsWith('metric:')&&prior.has(m.of.slice(7))))
        throw new Error('Saved analysis uses a measure not available in the builder.');
      return value;
    });
    return {level:spec.level,dim1:dims[0]?.kind||'',attr1:dims[0]?.attribute||'',
      dim2:dims[1]?.kind||'',attr2:dims[1]?.attribute||'',measure1:measures[0],
      measure2:measures[1]||'',hours,endsWith:where.ends_with||'',
      metrics:metrics.map(m=>JSON.parse(JSON.stringify(m))),cohort:JSON.parse(JSON.stringify(cohort))};
  }

  // One typed case metric from form values; throws a readable error.
  function caseMetric(values){
    const name=String(values.name||'').trim();
    if(!/^[a-z][a-z0-9_]{0,39}$/.test(name))throw new Error('Name the metric with lower-case letters, digits and _ (for example wait_for_approval).');
    if(values.kind==='time_between'){
      if(!values.from||!values.to)throw new Error('Choose both activities.');
      return {name,kind:'time_between',from_activity:values.from,to_activity:values.to,from_occurrence:values.fromOccurrence||'first',to_occurrence:values.toOccurrence||'first'};
    }
    if(values.kind==='activity_count'){if(!values.activity)throw new Error('Choose the activity to count.');return {name,kind:'activity_count',activity:values.activity};}
    if(values.kind==='arithmetic'){
      const operand=side=>{
        if(values[side+'Kind']==='constant'){
          const raw=String(values[side+'Value']??'').trim(),value=Number(raw),unit=String(values[side+'Unit']||'ratio').trim();
          if(!raw||!Number.isFinite(value))throw new Error('Enter a finite constant for the '+side+' operand.');
          if(!/^[A-Za-z%$€£¥/._ -]{1,20}$/.test(unit))throw new Error('Enter the constant unit, or ratio for a dimensionless number.');
          return {kind:'constant',value,unit};
        }
        const ref=String(values[side+'Metric']||'');
        if(!/^[a-z][a-z0-9_]{0,39}$/.test(ref)||ref===name)throw new Error('Choose an earlier metric for the '+side+' operand.');
        return {kind:'metric',name:ref};
      };
      if(!['add','subtract','multiply','divide','minimum','maximum','average','absolute_difference'].includes(values.operation))throw new Error('Choose the arithmetic operation.');
      return {name,kind:'arithmetic',expression_version:'1',operation:values.operation,left:operand('left'),right:operand('right')};
    }
    if(values.kind==='event_attribute_statistic'){
      const attribute=String(values.attribute||'').trim(),unit=String(values.unit||'').trim();
      const statistic=String(values.statistic||''),missingPolicy=String(values.missingPolicy||'');
      const stageFrom=String(values.stageFrom||''),stageTo=String(values.stageTo||'');
      if(!attribute)throw new Error('Enter the numeric event attribute name.');
      if(!/^[A-Za-z%$€£¥/._ -]{1,20}$/.test(unit))throw new Error('Enter the unit of the values, for example EUR or kg.');
      if(!['average','minimum','maximum','median','p90','total','population_stddev'].includes(statistic))throw new Error('Choose a supported within-case statistic.');
      if(!['available','complete'].includes(missingPolicy))throw new Error('Choose how to handle missing numeric values.');
      if(!!stageFrom!==!!stageTo)throw new Error('Choose both stage start and end, or leave both empty.');
      if(!['first','last_completed'].includes(values.stageOccurrence||'first'))throw new Error('Choose the first or last completed stage.');
      const metric={name,kind:'event_attribute_statistic',attribute,unit,statistic,missing_policy:missingPolicy};
      if(values.statActivity)metric.activity=String(values.statActivity);
      if(stageFrom){metric.from_activity=stageFrom;metric.to_activity=stageTo;metric.stage_occurrence=values.stageOccurrence||'first';}
      return metric;
    }
    if(values.kind==='event_attribute_sum'||values.kind==='case_attribute_number'){
      const attribute=String(values.attribute||'').trim(),unit=String(values.unit||'').trim();
      if(!attribute)throw new Error('Enter the attribute name.');
      if(!/^[A-Za-z%$€£¥/._ -]{1,20}$/.test(unit))throw new Error('Enter the unit of the values, for example EUR or kg.');
      return {name,kind:values.kind,attribute,unit};
    }
    throw new Error('Choose what the metric measures.');
  }
  // Build a reproducible first/last comparison from the same observed stage and
  // missingness policy. The signed delta is last minus first, never an absolute change.
  function stageComparisonMetrics(baseMetric, relative=false){
    if(baseMetric.kind!=='event_attribute_statistic'||!baseMetric.from_activity||!baseMetric.to_activity)
      throw new Error('Choose a numeric event statistic with both stage start and end.');
    if(baseMetric.name.length>(relative?31:34))
      throw new Error('Use a base metric name of at most '+(relative?31:34)+' characters for the stage comparison.');
    const first={...baseMetric,name:baseMetric.name+'_first',stage_occurrence:'first'};
    const last={...baseMetric,name:baseMetric.name+'_last',stage_occurrence:'last_completed'};
    const delta={name:baseMetric.name+'_delta',kind:'arithmetic',expression_version:'1',
      operation:'subtract',left:{kind:'metric',name:last.name},right:{kind:'metric',name:first.name}};
    if(relative){
      const fraction={name:baseMetric.name+'_relative',kind:'arithmetic',expression_version:'1',
        operation:'divide',left:{kind:'metric',name:delta.name},right:{kind:'metric',name:first.name}};
      return [first,last,delta,fraction];
    }
    return [first,last,delta];
  }
  // Compose an exact-activity A/B comparison from existing typed case metrics.
  // This does not infer missing business activity or convert declared units.
  function activityComparisonMetrics(baseMetric,activityA,activityB){
    if(baseMetric.kind!=='event_attribute_statistic')
      throw new Error('Choose a numeric event statistic to compare activities.');
    if(baseMetric.from_activity||baseMetric.to_activity)
      throw new Error('Clear stage start and end before comparing two activities.');
    if(baseMetric.activity)
      throw new Error('Clear Only this activity before choosing two comparison activities.');
    if(!activityA||!activityB||activityA===activityB)
      throw new Error('Choose two different activities for the comparison.');
    if(baseMetric.name.length>34)
      throw new Error('Use a base metric name of at most 34 characters for the activity comparison.');
    const first={...baseMetric,name:baseMetric.name+'_a',activity:activityA};
    const second={...baseMetric,name:baseMetric.name+'_b',activity:activityB};
    const delta={name:baseMetric.name+'_delta',kind:'arithmetic',expression_version:'1',
      operation:'subtract',left:{kind:'metric',name:second.name},right:{kind:'metric',name:first.name}};
    return [first,second,delta];
  }
  // A selected activity's recorded contribution to the whole-case numeric total.
  // A fraction is not necessarily bounded by 0..1 when recorded values have signs.
  function activityShareMetrics(baseMetric){
    if(baseMetric.kind!=='event_attribute_statistic'||baseMetric.statistic!=='total')
      throw new Error('Choose Total as the within-case numeric statistic for an activity fraction.');
    if(!baseMetric.activity)
      throw new Error('Choose Only this activity to calculate its fraction of the whole case.');
    if(baseMetric.from_activity||baseMetric.to_activity)
      throw new Error('Clear stage start and end for a whole-case activity fraction.');
    if(baseMetric.name.length>31)
      throw new Error('Use a base metric name of at most 31 characters for an activity fraction.');
    const selected={...baseMetric,name:baseMetric.name+'_selected'};
    const whole={...baseMetric,name:baseMetric.name+'_all'};
    delete whole.activity;
    const fraction={name:baseMetric.name+'_fraction',kind:'arithmetic',expression_version:'1',
      operation:'divide',left:{kind:'metric',name:selected.name},right:{kind:'metric',name:whole.name}};
    return [selected,whole,fraction];
  }
  // Refactor a typed metric graph as one draft operation. References are exact
  // metric identifiers, not text substitutions, so constants and source
  // attribute names cannot be rewritten accidentally.
  function refactorMetricGraph(definitions,oldName,replacement,selectedMeasures){
    const index=definitions.findIndex(m=>m.name===oldName);
    if(index<0)throw new Error('Select a metric to edit first.');
    if(definitions.some((m,i)=>i!==index&&m.name===replacement.name))
      throw new Error('Another metric already has that name.');
    const rewritten=definitions.map((m,i)=>{
      const copy=JSON.parse(JSON.stringify(i===index?replacement:m));
      if(i>index&&copy.kind==='arithmetic'){
        for(const side of ['left','right']){
          if(copy[side].kind==='metric'&&copy[side].name===oldName)
            copy[side].name=replacement.name;
        }
      }
      return copy;
    });
    const earlier=new Set();
    for(const metric of rewritten){
      if(earlier.has(metric.name))throw new Error('Metric names must be unique.');
      if(metric.kind==='arithmetic')for(const operand of [metric.left,metric.right]){
        if(operand.kind==='metric'&&!earlier.has(operand.name))
          throw new Error('Arithmetic operands must reference an earlier metric.');
      }
      earlier.add(metric.name);
    }
    const measures=selectedMeasures.map(value=>{
      if(typeof value!=='string')return value;
      for(const fn of ['median','avg','sum','max']){
        if(value===fn+':metric:'+oldName)return fn+':metric:'+replacement.name;
      }
      return value;
    });
    return {metrics:rewritten,measures};
  }
  // Load saved typed metrics as a dependency-ordered, all-or-nothing draft.
  // Saved templates belong to the current log; never substitute a different
  // same-name definition or turn a missing operand into an observed zero.
  function savedMetricBundle(target,savedEntries,currentMetrics){
    const validName=name=>typeof name==='string'&&/^[a-z][a-z0-9_]{0,39}$/.test(name);
    const normalized=value=>{
      if(Array.isArray(value))return value.map(normalized);
      if(value&&typeof value==='object')
        return Object.fromEntries(Object.keys(value).sort().map(key=>[key,normalized(value[key])]));
      return value;
    };
    const identical=(a,b)=>JSON.stringify(normalized(a))===JSON.stringify(normalized(b));
    if(!target||!validName(target.name))throw new Error('Invalid saved metric name.');
    const saved=new Map(),ambiguous=new Set();
    for(const entry of savedEntries){
      const metric=entry.metric||entry;
      if(!metric||!validName(metric.name))continue;
      if(saved.has(metric.name)&&!identical(saved.get(metric.name),metric))ambiguous.add(metric.name);
      else saved.set(metric.name,metric);
    }
    const current=new Map(currentMetrics.map(metric=>[metric.name,metric]));
    if(current.has(target.name))throw new Error('This analysis already has a metric named '+target.name+'.');
    const added=[],done=new Set(),visiting=new Set();
    const visit=name=>{
      if(!validName(name))throw new Error('A saved metric has an invalid dependency name.');
      if(ambiguous.has(name))throw new Error('Saved metric '+name+' has conflicting templates; resolve them before adding.');
      const metric=saved.get(name);
      if(current.has(name)){
        if(metric&&!identical(metric,current.get(name)))
          throw new Error('Metric '+name+' already exists with a different definition.');
        return;
      }
      if(!metric)throw new Error('Missing saved dependency '+name+'. Save it for reuse or add it to this analysis first.');
      if(done.has(name))return;
      if(visiting.has(name))throw new Error('Saved metric dependency cycle at '+name+'.');
      if(!METRIC_KINDS.some(([kind])=>kind===metric.kind))
        throw new Error('Saved metric '+name+' has an unsupported type.');
      visiting.add(name);
      if(metric.kind==='arithmetic'){
        if(metric.expression_version!=='1'||!['add','subtract','multiply','divide','minimum','maximum','average','absolute_difference'].includes(metric.operation))
          throw new Error('Saved metric '+name+' uses unsupported arithmetic.');
        for(const operand of [metric.left,metric.right]){
          if(operand?.kind==='metric')visit(operand.name);
          else if(operand?.kind!=='constant'||!Number.isFinite(operand.value)||
            typeof operand.unit!=='string'||!/^[A-Za-z%$€£¥/._ -]{1,20}$/.test(operand.unit))
            throw new Error('Saved metric '+name+' has an invalid typed operand.');
        }
      }
      visiting.delete(name);done.add(name);
      added.push(JSON.parse(JSON.stringify(metric)));
      if(currentMetrics.length+added.length>4)
        throw new Error('Saved metric and dependencies exceed four case metrics; remove metrics first.');
    };
    visit(target.name);
    return added;
  }
  const METRIC_KINDS=[['time_between','Time from one activity to another'],['activity_count','How often an activity occurs'],['event_attribute_statistic','Numeric event values within each case or stage'],['event_attribute_sum','Sum of a numeric event attribute'],['case_attribute_number','A numeric case attribute'],['arithmetic','Arithmetic on earlier metrics']];
  function metricText(m){
    if(m.kind==='time_between')return m.name+': time from the '+m.from_occurrence+' '+m.from_activity+' to the '+m.to_occurrence+' '+m.to_activity;
    if(m.kind==='activity_count')return m.name+': number of '+m.activity+' events';
    if(m.kind==='event_attribute_statistic'){
      const label={average:'average',minimum:'minimum',maximum:'maximum',median:'median',p90:'90th percentile',total:'total',population_stddev:'population standard deviation'}[m.statistic]||m.statistic;
      return m.name+': '+label+' of event attribute '+m.attribute+(m.activity?' at '+m.activity:'')+
        (m.from_activity?' from '+m.from_activity+' to '+m.to_activity+' ('+(m.stage_occurrence||'first')+' completed stage)':'')+
        ' ('+m.unit+', '+m.missing_policy+' numeric values)';
    }
    if(m.kind==='arithmetic'){
      const text=o=>o.kind==='metric'?o.name:String(o.value)+' '+o.unit;
      const pair={minimum:'Smaller of',maximum:'Larger of',average:'Average of',absolute_difference:'Absolute difference between'}[m.operation];
      if(pair)return m.name+': '+pair+' '+text(m.left)+' and '+text(m.right);
      return m.name+': '+text(m.left)+' '+({add:'+',subtract:'−',multiply:'×',divide:'÷'}[m.operation])+' '+text(m.right);
    }
    return m.name+': '+(m.kind==='event_attribute_sum'?'sum of event attribute ':'case attribute ')+m.attribute+' ('+m.unit+')';
  }

  function analysisSection(activityNames,inspection){
    const metrics=[];let editingMetric=null;
    const box=section('Build an analysis');box.id='owgEventLogAnalysis';
    box.appendChild(el('div','Group cases or events by up to two dimensions and choose what to measure. The choices are fixed, so no query text is ever run directly.','muted'));
    const level=select('owgAnalysisLevel',[['cases','Cases'],['events','Events']]);
    const activeCohort=filterOn()?globalCohort():null;
    let loadedCohort=null;
    const caseScope=select('owgAnalysisScope',[]),scopeField=field('Cases to analyse',caseScope);
    function setScopeOptions(cohort){
      loadedCohort=Object.keys(cohort).some(key=>key!=='label')?cohort:null;
      const options=[['all','All cases'],...(activeCohort?[['active','Current case filter']]:[]),
        ...(loadedCohort?[['saved','Saved case filter']]:[])];
      setOptions(caseScope,options);caseScope.value=loadedCohort?'saved':'all';show(scopeField,options.length>1);
    }
    setScopeOptions({});
    const dim1=select('owgAnalysisDim1',[]),dim2=select('owgAnalysisDim2',[]);
    const attr1=input('owgAnalysisAttr1','text','attribute name'),attr2=input('owgAnalysisAttr2','text','attribute name');
    const measure1=select('owgAnalysisMeasure1',[]),measure2=select('owgAnalysisMeasure2',[]);
    const hours=input('owgAnalysisHours','number','any');hours.min='0';hours.step='any';
    const endsWith=input('owgAnalysisEnds','text','any activity');
    const run=button('Run analysis');run.id='owgAnalysisRun';
    const background=input('owgAnalysisBackground','checkbox');background.checked=true;
    const retainJob=input('owgAnalysisRetainJob','checkbox');retainJob.checked=false;
    const jobConsoleHost=el('div');
    background.addEventListener('change',()=>{retainJob.disabled=!background.checked;if(!background.checked)retainJob.checked=false;});
    const cancel=button('Cancel analysis','secondary');cancel.id='owgAnalysisCancel';cancel.disabled=true;
    let running=false,cancelRequested=false,job=null,attempt=0;
    const name=input('owgAnalysisName','text','Analysis name');name.maxLength=120;
    const save=button('Save analysis','secondary');save.id='owgAnalysisSave';save.disabled=true;
    const f={attr1:field('First attribute',attr1),attr2:field('Second attribute',attr2),hours:field('Only cases longer than (hours)',hours),ends:field('Only cases ending with',endsWith)};
    const sync=()=>{
      const keep=[dim1.value,dim2.value,measure1.value,measure2.value];
      setOptions(dim1,ANALYSIS_DIMENSIONS[level.value]);setOptions(dim2,ANALYSIS_DIMENSIONS[level.value]);
      const extra=level.value==='cases'?metrics.flatMap(m=>[['median','Median'],['avg','Average'],['sum','Total'],['max','Highest']].map(([fn,label])=>[fn+':metric:'+m.name,label+' '+m.name])):[];
      setOptions(measure1,[...ANALYSIS_MEASURES[level.value],...extra]);setOptions(measure2,[['','(none)'],...ANALYSIS_MEASURES[level.value],...extra]);
      [dim1,dim2,measure1,measure2].forEach((node,i)=>{if([...node.options].some(o=>o.value===keep[i]))node.value=keep[i];});
      show(f.attr1,dim1.value==='attribute');show(f.attr2,dim2.value==='attribute');show(f.hours,level.value==='cases');show(f.ends,level.value==='cases');
    };
    level.onchange=dim1.onchange=dim2.onchange=sync;sync();
    const row=el('div',null,'row');row.style.alignItems='end';
    row.append(field('Analyse',level),scopeField,field('Group by',dim1),f.attr1,field('Then by',dim2),f.attr2,field('Measure',measure1),field('Also measure',measure2),f.hours,f.ends,run,cancel);
    // Case metrics: typed per-case values that the measures above can use.
    const names=(activityNames||[]).slice(0,500).map(a=>[a,a]);
    const mKind=select('owgMetricKind',METRIC_KINDS),mName=input('owgMetricName','text','wait_for_approval');mName.maxLength=40;
    const mFrom=select('owgMetricFrom',names),mTo=select('owgMetricTo',names),mActivity=select('owgMetricActivity',names);
    const occurrences=[['first','first'],['last','last']];
    const mFromOcc=select('owgMetricFromOccurrence',occurrences),mToOcc=select('owgMetricToOccurrence',occurrences);
    const mAttribute=input('owgMetricAttribute','text','amount'),mUnit=input('owgMetricUnit','text','EUR');mUnit.maxLength=20;
    const mStatistic=select('owgMetricStatistic',[['average','Average'],['minimum','Minimum'],['maximum','Maximum'],['median','Median'],['p90','90th percentile'],['total','Total'],['population_stddev','Population standard deviation']]);
    const mMissing=select('owgMetricMissingPolicy',[['available','Use available finite values'],['complete','Require every matching event to have a finite value']]);
    const mStatActivity=select('owgMetricStatActivity',[['','(all activities)'],...names]);
    const mStageFrom=select('owgMetricStageFrom',[['','(whole case)'],...names]);
    const mStageTo=select('owgMetricStageTo',[['','(whole case)'],...names]);
    const mStageOccurrence=select('owgMetricStageOccurrence',[['first','First observed completed stage'],['last_completed','Last completed stage (ignore unfinished trailing stage)']]);
    const mCompareActivityA=select('owgMetricCompareActivityA',[['','(choose activity A)'],...names]);
    const mCompareActivityB=select('owgMetricCompareActivityB',[['','(choose activity B)'],...names]);
    const mOperation=select('owgMetricOperation',[['add','Add'],['subtract','Subtract'],['multiply','Multiply'],['divide','Divide'],['minimum','Smaller of two values'],['maximum','Larger of two values'],['average','Average of two values'],['absolute_difference','Absolute difference (nonnegative)']]);
    const operands={};
    for(const side of ['left','right']){
      const title=side==='left'?'Left':'Right';
      operands[side]={kind:select('owgMetric'+title+'Kind',[['metric','Earlier metric'],['constant','Typed constant']]),
        metric:select('owgMetric'+title+'Metric',[]),value:input('owgMetric'+title+'Value','number','constant'),unit:input('owgMetric'+title+'Unit','text','ratio')};
      operands[side].value.step='any';operands[side].unit.maxLength=20;
    }
    const mAdd=button('Add metric to this analysis','secondary');mAdd.id='owgMetricAdd';
    const mUpdate=button('Update selected metric','secondary');mUpdate.id='owgMetricUpdate';mUpdate.disabled=true;
    const mSave=button('Save metric for reuse','secondary');mSave.id='owgMetricSave';
    const mCompare=button('Compare first and last completed stages (3 metrics)','secondary');mCompare.id='owgMetricCompareStages';
    const mCompareRelative=button('Compare fractional first-to-last change (4 metrics)','secondary');mCompareRelative.id='owgMetricCompareRelative';
    const mCompareActivities=button('Compare two activities (3 metrics)','secondary');mCompareActivities.id='owgMetricCompareActivities';
    const mCompareShare=button('Compare selected activity with whole-case total (3 metrics)','secondary');mCompareShare.id='owgMetricCompareActivityShare';
    const mf={from:field('From activity',mFrom),fromOcc:field('Occurrence of the from activity',mFromOcc),to:field('To activity',mTo),toOcc:field('Occurrence of the to activity',mToOcc),
      activity:field('Activity to count',mActivity),attribute:field('Attribute',mAttribute),unit:field('Unit of the values',mUnit),
      statistic:field('Statistic within each case',mStatistic),missing:field('Missing numeric values',mMissing),
      statActivity:field('Only this activity (optional)',mStatActivity),stageFrom:field('Stage start (optional)',mStageFrom),
      stageTo:field('Stage end (optional)',mStageTo),stageOccurrence:field('Which completed stage',mStageOccurrence),
      compareActivityA:field('Comparison activity A',mCompareActivityA),compareActivityB:field('Comparison activity B',mCompareActivityB),
      operation:field('Operation',mOperation)};
    for(const side of ['left','right'])for(const key of ['kind','metric','value','unit'])mf[side+key]=field((side==='left'?'Left':'Right')+' '+({kind:'operand',metric:'metric',value:'constant',unit:'constant unit'}[key]),operands[side][key]);
    // Add exact-label lookup to each activity selector without altering the typed metric contract.
    const metricActivities=new Map();
    for(const [key,control,subject] of [
      ['from',mFrom,'metric start activity'],['to',mTo,'metric end activity'],['activity',mActivity,'metric activity'],
      ['statActivity',mStatActivity,'metric filtered activity'],['stageFrom',mStageFrom,'metric stage start'],
      ['stageTo',mStageTo,'metric stage end'],['compareActivityA',mCompareActivityA,'comparison activity A'],
      ['compareActivityB',mCompareActivityB,'comparison activity B']]){
      const exact=input(control.id+'Exact','text','Exact activity label (optional)');exact.maxLength=400;
      const lookup=activityLabelLookup(exact,{id:part=>control.id+part,subject});
      const note=el('div','An exact label overrides the suggestion.','muted');
      mf[key].append(field('Exact '+subject,exact),lookup.wrap,note);
      let suggestion=control.value,added=null,changing=false;
      const assign=(value,notify)=>{
        if(added){added.remove();added=null;}
        if(value&&Array.from(value).length<=200){
          if(!Array.from(control.options).some(option=>option.value===value)){
            added=document.createElement('option');added.value=value;added.textContent=value;control.appendChild(added);
          }
          control.value=value;note.textContent='An exact label overrides the suggestion.';
        }else{
          control.value=value?'':suggestion;
          note.textContent=value?'Activity labels must have at most 200 characters.':'An exact label overrides the suggestion.';
        }
        if(notify){changing=true;control.dispatchEvent(new Event('change',{bubbles:true}));changing=false;}
      };
      exact.addEventListener('input',()=>{lookup.reset();assign(exact.value,true);});
      control.addEventListener('change',()=>{
        if(changing)return;
        const value=control.value;
        if(added){added.remove();added=null;}
        if(Array.from(control.options).some(option=>option.value===value))suggestion=value;
        control.value=suggestion;exact.value='';lookup.reset();note.textContent='An exact label overrides the suggestion.';
      });
      metricActivities.set(control,{exact,field:mf[key],set(value){
        const v=String(value||'');lookup.reset();
        const listed=Array.from(control.options).some(option=>option!==added&&option.value===v);
        if(listed){if(added){added.remove();added=null;}control.value=v;suggestion=v;exact.value='';}
        else{exact.value=v;assign(v,false);}
      }});
    }
    const mSync=()=>{const k=mKind.value;show(mf.from,k==='time_between');show(mf.fromOcc,k==='time_between');show(mf.to,k==='time_between');show(mf.toOcc,k==='time_between');
      const numeric=k==='event_attribute_statistic';
      show(mf.activity,k==='activity_count');show(mf.attribute,numeric||k.endsWith('_number')||k.endsWith('_sum'));show(mf.unit,numeric||k.endsWith('_number')||k.endsWith('_sum'));
      show(mf.statistic,numeric);show(mf.missing,numeric);show(mf.statActivity,numeric);show(mCompare,numeric);show(mCompareRelative,numeric);show(mCompareActivities,numeric);show(mCompareShare,numeric);
      show(mf.compareActivityA,numeric);show(mf.compareActivityB,numeric);
      show(mf.stageFrom,numeric);show(mf.stageTo,numeric);show(mf.stageOccurrence,numeric&&(!!mStageFrom.value||!!mStageTo.value));
      show(mf.operation,k==='arithmetic');
      for(const side of ['left','right'])for(const key of ['kind','metric','value','unit'])show(mf[side+key],k==='arithmetic'&&(key==='kind'||(key==='metric'?operands[side].kind.value==='metric':operands[side].kind.value==='constant')));
    };
    operands.left.kind.onchange=operands.right.kind.onchange=mSync;
    mKind.onchange=mStageFrom.onchange=mStageTo.onchange=mSync;mSync();
    const metricRow=el('div',null,'row');metricRow.style.alignItems='end';
    metricRow.append(field('Case metric',mKind),field('Metric name',mName),...Object.values(mf),mAdd,mUpdate,mCompare,mCompareRelative,mCompareActivities,mCompareShare,mSave);
    const metricList=el('div');metricList.id='owgMetricList';
    const library=el('div');library.id='owgMetricLibrary';
    const metricBox=document.createElement('fieldset');metricBox.style.cssText='border:1px solid var(--line,#ccc);border-radius:6px;padding:8px;margin-top:8px';
    const legend=el('legend','Case metrics (optional)');metricBox.append(legend,el('div','Define up to four values per case, then choose a measure. Numeric event statistics use only observed finite values; choose available or require all matching rows, optionally one activity and a first or last completed stage. Compare first and last completed stages adds three metrics atomically; fractional first-to-last change adds four, including (last minus first) divided by first, and selects a dimensionless ratio (2 means +200%, not 2%). A zero first-stage value leaves relative change unknown. Compare two distinct activities adds A, B, and signed B minus A as three ordinary metrics; absent or invalid matching values remain unknown. Compare a selected activity with the whole case using Total and Only this activity: the selected total divided by all recorded totals is a ratio, not a guaranteed 0–100% share. Missing selected values or zero whole-case totals remain unknown. Clear stage boundaries and the single-activity filter before comparing. Unfinished stages are not completed. Times are in seconds; declared units are never converted. Arithmetic uses earlier metrics or typed constants; ratio means dimensionless. Add/subtract need identical units; division by zero is missing. Saved arithmetic templates can add their saved dependencies together, but conflicting or missing definitions are refused atomically. Editing a metric name updates its dependent arithmetic and selected measures in the draft; rerun before saving or exporting. Save an analysis to retain all definitions together.','muted'),metricRow,metricList,library);
    const readMetric=()=>{
      if([...metricActivities.values()].some(item=>!item.field.hidden&&Array.from(item.exact.value).length>200))
        throw new Error('Activity labels must have at most 200 characters.');
      return caseMetric({kind:mKind.value,name:mName.value,from:mFrom.value,to:mTo.value,fromOccurrence:mFromOcc.value,toOccurrence:mToOcc.value,activity:mActivity.value,attribute:mAttribute.value,unit:mUnit.value,statistic:mStatistic.value,missingPolicy:mMissing.value,statActivity:mStatActivity.value,stageFrom:mStageFrom.value,stageTo:mStageTo.value,stageOccurrence:mStageOccurrence.value,operation:mOperation.value,
        ...Object.fromEntries(Object.entries(operands).flatMap(([side,controls])=>Object.entries(controls).map(([key,node])=>[side+key[0].toUpperCase()+key.slice(1),node.value])))});
    };
    // A changed metric draft cannot reuse an earlier result or its export/share grants.
    // Invalidate synchronously, including when a dependent metric is removed.
    function invalidateAnalysisResult(){
      resetSharing();last=null;lastSpec=null;out.replaceChildren();exports.enable(false);
      save.disabled=true;prepareShare.disabled=true;prepareCases.disabled=true;prepareCompany.disabled=true;
    }
    caseScope.onchange=()=>{
      invalidateAnalysisResult();
      message.textContent='Case selection changed. Run the analysis to review the new result.';
    };
    function useMetric(metric){
      if(running)throw new Error('Wait for the current analysis to finish or cancel it before changing this draft.');
      if(metrics.some(m=>m.name===metric.name))throw new Error('This analysis already has a metric named '+metric.name+'.');
      if(metrics.length>=4)throw new Error('Use at most 4 case metrics.');
      if(metric.kind==='arithmetic')for(const o of [metric.left,metric.right])if(o.kind==='metric'&&!metrics.some(m=>m.name===o.name))throw new Error('Add earlier metric '+o.name+' first.');
      metrics.push(metric);renderMetrics();invalidateAnalysisResult();
    }
    function renderMetrics(){
      metricList.replaceChildren(...metrics.map((m,i)=>{const item=el('div',metricText(m)+' ');
        const edit=button('Edit','secondary');edit.setAttribute('aria-label','Edit metric '+m.name);
        edit.onclick=()=>{try{populateMetric(m);editingMetric=m.name;mUpdate.disabled=false;message.textContent='Editing '+m.name+'. Update the selected metric to apply changes; the saved analysis remains unchanged.';}catch(error){message.textContent=error.message;}};
        const rm=button('Remove','secondary');rm.setAttribute('aria-label','Remove metric '+m.name);rm.onclick=()=>{
        if(running){message.textContent='Wait for the current analysis to finish or cancel it before changing this draft.';return;}
        const dependent=metrics.find(x=>x.kind==='arithmetic'&&[x.left,x.right].some(o=>o.kind==='metric'&&o.name===m.name));
        if(dependent){message.textContent='Remove dependent metric '+dependent.name+' first.';return;}
        metrics.splice(i,1);if(editingMetric===m.name){editingMetric=null;mUpdate.disabled=true;}renderMetrics();invalidateAnalysisResult();};item.append(edit,rm);return item;}));
      for(const controls of Object.values(operands)){
        const keep=controls.metric.value;setOptions(controls.metric,metrics.length?metrics.map(m=>[m.name,m.name]):[['','(add an earlier metric)']]);
        if(metrics.some(m=>m.name===keep))controls.metric.value=keep;
      }
      sync();
    }
    function populateMetric(m){
      const choose=(control,value)=>metricActivities.get(control).set(value);
      mKind.value=m.kind;mName.value=m.name;
      if(m.kind==='time_between'){
        choose(mFrom,m.from_activity);choose(mTo,m.to_activity);
        mFromOcc.value=m.from_occurrence||'first';mToOcc.value=m.to_occurrence||'first';
      }else if(m.kind==='activity_count')choose(mActivity,m.activity);
      else if(m.kind==='event_attribute_statistic'||m.kind==='event_attribute_sum'||m.kind==='case_attribute_number'){
        mAttribute.value=m.attribute||'';mUnit.value=m.unit||'';
        if(m.kind==='event_attribute_statistic'){
          mStatistic.value=m.statistic;mMissing.value=m.missing_policy||'available';
          choose(mStatActivity,m.activity);choose(mStageFrom,m.from_activity);choose(mStageTo,m.to_activity);
          mStageOccurrence.value=m.stage_occurrence||'first';
        }
      }else if(m.kind==='arithmetic'){
        mOperation.value=m.operation;
        for(const side of ['left','right']){
          const operand=m[side],controls=operands[side];controls.kind.value=operand.kind;
          if(operand.kind==='metric')controls.metric.value=operand.name;
          else{controls.value.value=String(operand.value);controls.unit.value=operand.unit;}
        }
      }
      mSync();
    }
    const saveRow=el('div',null,'row');saveRow.style.alignItems='end';saveRow.append(field('Name',name),save);
    const message=el('div',null,'muted');message.id='owgAnalysisStatus';message.setAttribute('role','status');
    const out=el('div');out.id='owgAnalysisResults';
    const savedList=el('div');savedList.id='owgAnalysisSaved';
    let last=null,lastSpec=null;
    let sharingAttempt=0,sharingSnapshot=null,casePacket=null,caseDownloadReady=false,bundlePacket=null;
    const prepareShare=button('Prepare sharing snapshot','secondary');prepareShare.id='owgAnalysisPrepareShare';prepareShare.disabled=true;
    const prepareCases=button('Prepare case sharing files','secondary');prepareCases.id='owgAnalysisPrepareCases';prepareCases.disabled=true;
    const prepareCompany=button('Prepare paired company handoff','secondary');prepareCompany.id='owgAnalysisPrepareCompany';prepareCompany.disabled=true;
    const sharing=el('div');sharing.id='owgAnalysisSharingPreview';sharing.hidden=true;
    const sharingTable=el('div');sharingTable.style.overflowX='auto';
    const sharingInfo=el('p',null,'muted');sharingInfo.style.overflowWrap='anywhere';
    const sharingConsent=input('owgAnalysisSharingConsent','checkbox');
    const sharingDownload=button('Download reviewed snapshot','secondary');sharingDownload.id='owgAnalysisSharingDownload';sharingDownload.disabled=true;
    const freshness=button('Check snapshot freshness','secondary');freshness.id='owgAnalysisFreshness';freshness.disabled=true;
    const freshnessStatus=el('p','Freshness not checked.','muted');freshnessStatus.id='owgAnalysisFreshnessStatus';freshnessStatus.setAttribute('role','status');
    sharing.append(el('p','This snapshot recomputes the analysis, replaces group labels with codes and omits raw events, case IDs, filter values and metric definitions. Declared units and numeric values may still be sensitive. Review every cell before sharing. Upload the downloaded file to your organization’s Shared analyses portal; downloading sends nothing to a Gateway.'),sharingTable,sharingInfo,
      freshness,freshnessStatus,field('I reviewed this snapshot and intend to share it with my organization',sharingConsent),sharingDownload);
    const casePane=el('div');casePane.hidden=true;const caseTable=el('div');caseTable.style.overflowX='auto';
    const caseConsent=input('owgAnalysisCaseConsent','checkbox');const caseDownload=button('Download reviewed case dataset','secondary');caseDownload.id='owgAnalysisCaseDownload';caseDownload.disabled=true;
    const bundleDownload=button('Download paired company handoff','secondary');bundleDownload.id='owgAnalysisBundleDownload';bundleDownload.disabled=true;bundleDownload.hidden=true;
    casePane.append(el('p','This separate case file contains complete coded cases and within-case elapsed microseconds. Original case/activity/person labels, resources, attributes and absolute dates are omitted. Codes, topology and timings are still sensitive and are not anonymization. Codes apply only to this file; no group-row mapping or cross-case time order is disclosed. Review every timeline below. A separate case-read scope and explicit revision grant are required at the Gateway.'),caseTable,field('I reviewed the complete coded case timelines and intend this case-level disclosure',caseConsent),caseDownload,bundleDownload,
      el('p','A paired handoff contains both the minimized aggregate and these coded case timelines. Downloading sends nothing to the company portal. Publishing the aggregate and attaching case data still require distinct confirmations there.','muted'));sharing.append(casePane);
    function resetSharing(){caseDownloadReady=false;casePacket=null;bundlePacket=null;bundleDownload.hidden=true;bundleDownload.disabled=true;casePane.hidden=true;caseTable.replaceChildren();caseConsent.checked=false;caseDownload.disabled=true;sharingAttempt++;sharingSnapshot=null;sharing.hidden=true;sharingConsent.checked=false;sharingDownload.disabled=true;freshness.disabled=true;freshnessStatus.textContent='Freshness not checked.';freshnessStatus.dataset.stale='true';}
    // A consent withdrawal invalidates an in-flight authorization even if the box is rechecked before HTTP completes.
    let sharingConsentRevision=0;
    function sharingReady(){
      sharingDownload.disabled=!sharingConsent.checked||!sharingSnapshot||freshnessStatus.dataset.stale==='true';
      caseDownload.disabled=!caseConsent.checked||!casePacket||!caseDownloadReady;
      bundleDownload.disabled=!bundlePacket||!sharingConsent.checked||!caseConsent.checked||freshnessStatus.dataset.stale==='true';
    }
    sharingConsent.onchange=()=>{sharingConsentRevision++;sharingReady();};
    async function prepareSharing(withCases=false,company=false){
      if(!lastSpec)return;
      resetSharing();const attempt=sharingAttempt;prepareShare.disabled=true;prepareCases.disabled=true;prepareCompany.disabled=true;
      try{
        const result=await(await api(base()+(company?'/company-handoff-preview':withCases?'/case-sharing-preview':'/analysis-sharing-preview'),{
          method:'POST',headers:{'Content-Type':'application/json',
            ...(company?{'X-OWG-Company-Handoff-Preview':'true'}:withCases?{'X-OWG-Case-Sharing-Preview':'true'}:{'X-OWG-Analysis-Sharing-Preview':'true'})},
          body:JSON.stringify(lastSpec)})).json();
        const r=withCases?result.aggregate_snapshot:result;
        if(generation!==state.generation||attempt!==sharingAttempt)return;
        sharingSnapshot=r;sharing.hidden=false;freshness.disabled=withCases;freshnessStatus.dataset.stale=String(!withCases);freshnessStatus.textContent=withCases?'Paired preview was recomputed; review both files before download.':'Freshness not checked. Check current source, metric definitions and numeric results before downloading.';
        if(company){bundlePacket=result;bundleDownload.hidden=false;}
        if(withCases){casePacket=result.case_dataset;caseDownloadReady=true;casePane.hidden=false;caseTable.replaceChildren(...casePacket.cases.map(c=>{const details=el('details'),summary=el('summary',c.code+' · '+c.events.length+' events'),list=el('ol');for(const e of c.events)list.append(el('li',e.activity+' · '+e.elapsed_microseconds/1000000+' seconds since case start'));details.append(summary,list);return details;}));}
        sharingTable.replaceChildren(table(r.columns.map(c=>c.heading+(c.aggregation?' · '+c.aggregation:'')+(c.value_basis?' · '+c.value_basis:'')+(c.metric_slot?' '+c.metric_slot:'')+(c.unit?' ('+c.unit+')':'')),r.rows),
          ...r.metric_coverage.map(c=>el('p','Metric '+c.slot+': '+c.with_value+' cases with a value; '+c.without_value+' without; '+c.missing_operand+' missing operand; '+c.zero_divisor+' zero divisor; '+c.non_finite+' nonfinite.')));
        sharingInfo.textContent=r.matching_cases+' selected cases; '+r.matching_rows+' selected '+r.level+' rows. '+(r.rows_truncated?'Only the bounded result rows are included. ':'')+r.non_finite_results_withheld+' output results withheld as nonfinite. Generated '+r.generated_at+'. Source fingerprint: '+r.source_content_sha256+'. Analysis fingerprint: '+r.analysis_spec_sha256+'. Group codes apply only within this snapshot; source freshness after export is unknown.';
      }catch(error){if(generation===state.generation&&attempt===sharingAttempt)message.textContent=error.message;}
      finally{if(generation===state.generation&&attempt===sharingAttempt){prepareShare.disabled=!lastSpec;prepareCases.disabled=!lastSpec;prepareCompany.disabled=!lastSpec;}}
    };
    freshness.onclick=async()=>{
      if(!sharingSnapshot||!lastSpec||generation!==state.generation)return;
      const attempt=sharingAttempt,snapshot=sharingSnapshot,spec=lastSpec;
      freshness.disabled=true;freshnessStatus.dataset.stale='true';sharingDownload.disabled=true;freshnessStatus.textContent='Checking current source and metric lineage…';
      try{
        const response=await api(base()+'/analysis-sharing-freshness',{method:'POST',headers:{'Content-Type':'application/json','X-OWG-Analysis-Sharing-Preview':'true'},body:JSON.stringify({spec,snapshot})});
        if(!response.ok)throw new Error('Freshness check failed ('+response.status+').');
        const result=await response.json();
        if(generation!==state.generation||attempt!==sharingAttempt||snapshot!==sharingSnapshot)return;
        if(result.format!=='openworkgraph.analysis-snapshot-freshness.v1'||typeof result.lineage_current!=='boolean'||typeof result.current_results_match!=='boolean')throw new Error('Unexpected freshness response.');
        freshnessStatus.textContent=!result.lineage_current?'Snapshot lineage is stale. Prepare and review a new snapshot before sharing.':!result.current_results_match?'Snapshot values differ from the current recomputation. Prepare and review a new snapshot before sharing.':'Current source, specification, metric lineage and minimized values match. Original publication and source authenticity are not verified.';
        freshnessStatus.dataset.stale=String(!result.lineage_current||!result.current_results_match);sharingDownload.disabled=!result.lineage_current||!result.current_results_match||!sharingConsent.checked;
      }catch(error){if(generation===state.generation&&attempt===sharingAttempt){freshnessStatus.textContent=error.message+' Freshness unknown; prepare a new snapshot.';freshnessStatus.dataset.stale='true';sharingDownload.disabled=true;}}
      finally{if(generation===state.generation&&attempt===sharingAttempt)freshness.disabled=false;}
    };
    prepareShare.onclick=()=>prepareSharing();prepareCases.onclick=()=>prepareSharing(true);prepareCompany.onclick=()=>prepareSharing(true,true);
    caseConsent.onchange=sharingReady;
    caseDownload.onclick=async()=>{
      if(!caseConsent.checked||!casePacket||!sharingSnapshot||!lastSpec||!caseDownloadReady||generation!==state.generation||caseDownload.disabled)return;
      // The preview is not a download authorization. Recompute both files under
      // the server's case-sharing lock and reject any changed case sequence,
      // elapsed timing, source/spec fingerprint or aggregate numeric result.
      const attempt=sharingAttempt,selectedGeneration=state.generation;
      const packet=casePacket,snapshot=sharingSnapshot,spec=lastSpec;
      // Single-use reviewed preview: a failed, cancelled or revoked attempt
      // cannot be rearmed by toggling the consent checkbox.
      caseDownloadReady=false;
      caseDownload.disabled=true;
      try{
        const response=await api(base()+'/case-sharing-preview',{method:'POST',
          headers:{'Content-Type':'application/json','X-OWG-Case-Sharing-Preview':'true'},
          body:JSON.stringify(spec)});
        if(!response.ok)throw new Error('Case revalidation failed ('+response.status+').');
        const current=await response.json();
        if(attempt!==sharingAttempt||selectedGeneration!==state.generation||
           packet!==casePacket||snapshot!==sharingSnapshot||!caseConsent.checked)return;
        const freshPacket=current.case_dataset, freshAggregate=current.aggregate_snapshot;
        // generated_at is intentionally excluded: a fresh recomputation has a
        // different clock time even when the complete minimized data is equal.
        const stablePacket=p=>JSON.stringify([p?.source_content_sha256,p?.analysis_spec_sha256,p?.cases]);
        const stableAggregate=p=>JSON.stringify([p?.source_content_sha256,p?.analysis_spec_sha256,
          p?.columns,p?.rows,p?.metric_coverage,p?.matching_cases,p?.matching_rows,
          p?.rows_truncated,p?.non_finite_results_withheld]);
        if(!freshPacket||!freshAggregate||stablePacket(packet)!==stablePacket(freshPacket)||
           stableAggregate(snapshot)!==stableAggregate(freshAggregate)){
          throw new Error('Case dataset or aggregate changed; prepare and review a new paired preview.');
        }
        download('owg-analysis-case-dataset.json',JSON.stringify(packet),'application/json');
        caseConsent.checked=false;
        freshnessStatus.textContent='Case download revalidated against the current saved log. Later changes cannot be ruled out.';
      }catch(error){
        if(attempt===sharingAttempt&&selectedGeneration===state.generation)
          freshnessStatus.textContent=error.message+' Case download refused.';
      }finally{
        // A fresh preview and explicit review are required before another download.
        if(attempt===sharingAttempt&&selectedGeneration===state.generation)caseDownload.disabled=true;
      }
    };
    bundleDownload.onclick=async()=>{
      if(!bundlePacket||!caseConsent.checked||!sharingConsent.checked||!lastSpec||
         freshnessStatus.dataset.stale==='true'||generation!==state.generation||bundleDownload.disabled)return;
      const attempt=sharingAttempt,snapshot=sharingSnapshot,cases=casePacket,spec=lastSpec,reviewedBundle=bundlePacket,consentRevision=sharingConsentRevision;
      if(!snapshot||!cases||reviewedBundle.aggregate_snapshot!==snapshot||reviewedBundle.case_dataset!==cases||
         snapshot.source_content_sha256!==cases.source_content_sha256||
         snapshot.analysis_spec_sha256!==cases.analysis_spec_sha256||
         snapshot.matching_cases!==cases.cases.length)return;
      bundleDownload.disabled=true;freshnessStatus.dataset.stale='true';
      freshnessStatus.textContent='Rechecking source, metric lineage and paired snapshot before download…';
      try{
        const result=await(await api(base()+'/analysis-sharing-freshness',{method:'POST',
          headers:{'Content-Type':'application/json','X-OWG-Analysis-Sharing-Preview':'true'},
          body:JSON.stringify({spec,snapshot})})).json();
        if(attempt!==sharingAttempt||generation!==state.generation||snapshot!==sharingSnapshot||
           cases!==casePacket||reviewedBundle!==bundlePacket||!caseConsent.checked||!sharingConsent.checked||
           consentRevision!==sharingConsentRevision)return;
        if(result.format!=='openworkgraph.analysis-snapshot-freshness.v1'||
           result.lineage_current!==true||result.current_results_match!==true){
          freshnessStatus.textContent='Paired handoff stale or changed. Prepare and review a new handoff.';
          return;
        }
        download('owg-company-analysis-handoff.json',JSON.stringify(reviewedBundle),'application/json');
        caseConsent.checked=false;sharingConsent.checked=false;
        freshnessStatus.textContent='Current source and aggregate verified at download. Changes after the check remain possible.';
      }catch(error){
        if(attempt===sharingAttempt&&generation===state.generation)
          freshnessStatus.textContent=error.message+' No handoff downloaded.';
      }finally{
        if(attempt===sharingAttempt&&generation===state.generation)
          sharingReady();
      }
    };
    sharingDownload.onclick=async()=>{
      if(!sharingConsent.checked||!sharingSnapshot||!lastSpec||freshnessStatus.dataset.stale==='true'||generation!==state.generation||sharingDownload.disabled)return;
      const attempt=sharingAttempt,snapshot=sharingSnapshot,spec=lastSpec,selectedGeneration=state.generation,consentRevision=sharingConsentRevision;
      // A reviewed preview is single-use, even if the HTTP request fails or consent changes.
      sharingDownload.disabled=true;freshness.disabled=true;freshnessStatus.dataset.stale='true';
      freshnessStatus.textContent='Authorizing the reviewed export against the current saved log…';
      try{
        const reviewed={spec,source_content_sha256:snapshot.source_content_sha256,
          analysis_spec_sha256:snapshot.analysis_spec_sha256,
          metric_definition_sha256:snapshot.metric_definition_sha256};
        const headers={'Content-Type':'application/json','X-OWG-Analysis-Sharing-Preview':'true'};
        const authorization=await api(base()+'/analysis-sharing-authorize',{method:'POST',
          headers,body:JSON.stringify(reviewed)});
        if(!authorization.ok)throw new Error('Analysis authorization refused ('+authorization.status+').');
        const grant=await authorization.json();
        if(!grant.ticket||attempt!==sharingAttempt||selectedGeneration!==state.generation||
           snapshot!==sharingSnapshot||!sharingConsent.checked||consentRevision!==sharingConsentRevision)return;
        const response=await api(base()+'/analysis-sharing-download',{method:'POST',
          headers,body:JSON.stringify({...reviewed,ticket:grant.ticket})});
        if(!response.ok)throw new Error('Source-bound download refused ('+response.status+').');
        const current=await response.json();
        if(attempt!==sharingAttempt||selectedGeneration!==state.generation||snapshot!==sharingSnapshot||!sharingConsent.checked||consentRevision!==sharingConsentRevision)return;
        // The server recomputes under the workspace lock; do not release changed
        // minimized values even if their lineage is unexpectedly identical.
        if(current.source_content_sha256!==snapshot.source_content_sha256||
           current.analysis_spec_sha256!==snapshot.analysis_spec_sha256||
           JSON.stringify(current.metric_definition_sha256)!==JSON.stringify(snapshot.metric_definition_sha256)||
           JSON.stringify(current.columns)!==JSON.stringify(snapshot.columns)||
           JSON.stringify(current.rows)!==JSON.stringify(snapshot.rows)){
          throw new Error('Reviewed snapshot differs from the current recomputation.');
        }
        download('owg-analysis-snapshot.json',JSON.stringify(current,null,2),'application/json');
        sharingConsent.checked=false;
        freshnessStatus.textContent='Downloaded the server-recomputed, source-bound snapshot. Prepare and review again for another export.';
      }catch(error){
        if(attempt===sharingAttempt&&selectedGeneration===state.generation)
          freshnessStatus.textContent=error.message+' Prepare and review a new snapshot.';
      }finally{
        if(attempt===sharingAttempt&&selectedGeneration===state.generation){
          sharingDownload.disabled=true;freshness.disabled=true;
        }
      }
    };
    // Ordinary JSON/CSV exports are source-bound too: recompute under the saved-log
    // API lock immediately before download. Never release a cached result if its
    // data or metric coverage changed since the user reviewed it.
    let exportAttempt=0;
    async function verifiedAnalysisExport(){
      if(running||!last||!lastSpec||generation!==state.generation)throw new Error('Run and review the analysis before exporting.');
      const selected=last,spec=lastSpec,selectedGeneration=state.generation,request=++exportAttempt;
      const response=await api(base()+'/analysis-source-bound',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(spec)});
      const current=await response.json();
      if(request!==exportAttempt||selectedGeneration!==state.generation||selected!==last||spec!==lastSpec||running)
        throw new Error('Analysis changed during export. Run and review it again.');
      const stable=r=>JSON.stringify([r.columns,r.rows,r.units,r.matching,r.rows_truncated,r.metrics,r.non_finite_results_withheld]);
      if(!selected.source_content_sha256||!current.source_content_sha256||current.source_content_sha256!==selected.source_content_sha256||stable(current)!==stable(selected)){
        invalidateAnalysisResult();
        throw new Error('Saved-log data or analysis results changed. Run and review the analysis again before downloading.');
      }
      return current;
    }
    const exports=exportButtons('owgAnalysis',()=>last,r=>[r.columns,...r.rows],verifiedAnalysisExport,error=>{message.textContent=error.message;});
    box.append(field('Run as a cancellable local job',background),field('Retain a successful background result in this session until expiry',retainJob),jobConsoleHost,
      el('p','Local jobs have a two-minute deadline including queue time. They use the log when execution starts; results are static. Results expire after ten minutes or restart. Leaving this view stops polling; work may continue until its deadline. Nothing is uploaded.','muted'),
      row,metricBox,message,out,exports.node,prepareShare,prepareCases,prepareCompany,sharing,saveRow,savedList);
    mAdd.onclick=()=>{try{useMetric(readMetric());message.textContent='Metric added; choose it under Measure.';}catch(error){message.textContent=error.message;}};
    mUpdate.onclick=()=>{
      try{
        if(running)throw new Error('Wait for the current analysis to finish or cancel it before changing this draft.');
        const index=metrics.findIndex(m=>m.name===editingMetric);
        if(index<0)throw new Error('Select a metric to edit first.');
        const next=readMetric(),old=editingMetric;
        // Resolve every dependent and selected measure before mutating the UI.
        // A refused refactor leaves the complete draft and its exports intact.
        const draft=refactorMetricGraph(metrics,old,next,[measure1.value,measure2.value]);
        metrics.splice(0,metrics.length,...draft.metrics);
        editingMetric=null;mUpdate.disabled=true;renderMetrics();
        measure1.value=draft.measures[0];measure2.value=draft.measures[1];
        // A previous result and its export/share grants belong to the old definition.
        resetSharing();last=null;lastSpec=null;out.replaceChildren();exports.enable(false);
        save.disabled=true;prepareShare.disabled=true;prepareCases.disabled=true;prepareCompany.disabled=true;
        message.textContent='Metric updated in this draft; dependent arithmetic and selected measures follow any rename. Run analysis to recalculate before saving or exporting.';
      }catch(error){message.textContent=error.message;}
    };
    function addStageComparison(relative){
      try{
        if(running)throw new Error('Wait for the current analysis to finish or cancel it before changing this draft.');
        const proposed=stageComparisonMetrics(readMetric(),relative);
        if(metrics.length+proposed.length>4)throw new Error('A stage comparison needs '+(relative?'four':'three')+' free metric slots (four maximum). Remove other metrics first.');
        const existing=new Set(metrics.map(m=>m.name));
        if(proposed.some(m=>existing.has(m.name)))throw new Error('A comparison metric name already exists. Choose a different base name.');
        // Validate the entire batch before mutation; no half-added comparisons.
        metrics.push(...proposed);renderMetrics();invalidateAnalysisResult();
        // Case metrics cannot be measured at the event level.
        level.value='cases';sync();
        measure1.value='avg:metric:'+proposed[proposed.length-1].name;measure2.value='';
        message.textContent=relative
          ?'Added first, last completed, signed change, and fractional change metrics. Ratio 2 means +200%; zero first-stage values and missing stages remain unknown.'
          :'Added first, last completed, and signed last minus first metrics. Run analysis; missing stages remain unknown.';
      }catch(error){message.textContent=error.message;}
    }
    mCompare.onclick=()=>addStageComparison(false);
    mCompareRelative.onclick=()=>addStageComparison(true);
    mCompareActivities.onclick=()=>{
      try{
        if(running)throw new Error('Wait for the current analysis to finish or cancel it before changing this draft.');
        const proposed=activityComparisonMetrics(readMetric(),mCompareActivityA.value,mCompareActivityB.value);
        if(metrics.length+proposed.length>4)
          throw new Error('An activity comparison needs three free metric slots (four maximum). Remove other metrics first.');
        const existing=new Set(metrics.map(m=>m.name));
        if(proposed.some(m=>existing.has(m.name)))
          throw new Error('An activity comparison metric name already exists. Choose a different base name.');
        // Validate the entire batch before mutation, including dependency order.
        metrics.push(...proposed);renderMetrics();invalidateAnalysisResult();
        level.value='cases';sync();
        measure1.value='avg:metric:'+proposed[2].name;measure2.value='';
        message.textContent='Added activity A, activity B, and signed B minus A metrics. Missing activity values remain unknown, never zero.';
      }catch(error){message.textContent=error.message;}
    };
    mCompareShare.onclick=()=>{
      try{
        if(running)throw new Error('Wait for the current analysis to finish or cancel it before changing this draft.');
        const proposed=activityShareMetrics(readMetric());
        if(metrics.length+proposed.length>4)
          throw new Error('An activity fraction needs three free metric slots (four maximum). Remove other metrics first.');
        const existing=new Set(metrics.map(m=>m.name));
        if(proposed.some(m=>existing.has(m.name)))
          throw new Error('An activity fraction metric name already exists. Choose a different base name.');
        // The numerator, denominator and typed division are one atomic addition.
        metrics.push(...proposed);renderMetrics();invalidateAnalysisResult();
        level.value='cases';sync();
        measure1.value='avg:metric:'+proposed[2].name;measure2.value='';
        message.textContent='Added selected activity total, whole-case total and their fraction. Missing values and zero denominators remain unknown; signed totals may produce ratios outside 0–1.';
      }catch(error){message.textContent=error.message;}
    };
    mSave.onclick=async()=>{try{await api(base()+'/metrics',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({metric:readMetric()})});message.textContent='Metric saved for reuse.';await refreshLibrary();}catch(error){message.textContent=error.message;}};
    async function refreshLibrary(){
      const r=await getJSON(base()+'/metrics');if(generation!==state.generation)return;
      library.replaceChildren(r.metrics.length?table(['Saved metric','',''],r.metrics.map(entry=>{
        const m=entry.metric;const add=button('Add','secondary');add.setAttribute('aria-label','Add saved metric '+m.name);
        add.onclick=()=>{try{
          if(running)throw new Error('Wait for the current analysis to finish or cancel it before changing this draft.');
          const additions=savedMetricBundle(m,r.metrics,metrics);
          metrics.push(...additions);renderMetrics();
          resetSharing();last=null;lastSpec=null;out.replaceChildren();exports.enable(false);
          save.disabled=true;prepareShare.disabled=true;prepareCases.disabled=true;prepareCompany.disabled=true;
          message.textContent='Added '+additions.length+' saved metric'+(additions.length===1?'':'s')+
            ' in dependency order. Choose a measure and rerun before saving or exporting.';
        }catch(error){message.textContent=error.message;}};
        const del=button('Delete','secondary');del.setAttribute('aria-label','Delete saved metric '+m.name);
        del.onclick=async()=>{try{await api(base()+'/metrics/'+encodeURIComponent(entry.metric_id)+'/delete',{method:'POST'});message.textContent='Saved metric deleted.';await refreshLibrary();}catch(error){message.textContent=error.message;}};
        return [metricText(m),add,del];})):el('div','No saved metrics yet.','muted'));
    }
    const generation=state.generation;
    const base=()=>'/v1/event-logs/'+encodeURIComponent(state.logId);
    const cell=(column,value,unit)=>value===null||value===undefined?'—':unit==='seconds'?duration(value):unit==='share'?pct(value):typeof value==='number'?Number(value).toLocaleString()+(unit&&!['cases','events','activities'].includes(unit)?' '+unit:''):String(value);
    cancel.onclick=async()=>{
      const cancellationAttempt=attempt;
      cancelRequested=true;cancel.disabled=true;message.textContent='Cancellation requested; no result will be displayed.';
      if(job)try{await api(job+'/cancel',{method:'POST',signal:AbortSignal.timeout(10000)});}catch(_){
        if(generation===state.generation&&box.isConnected&&cancellationAttempt===attempt)message.textContent='Cancellation could not be confirmed. No result will be displayed; the local deadline still applies.';
      }
    };
    function reviewedGroups(result){
      const panel=el('div');panel.id='owgAnalysisGroupCases';
      let sequence=0;
      const controls=result.rows.map((_,index)=>{
        const open=button('Review cases','secondary');
        open.setAttribute('aria-label','Review cases in result row '+(index+1));
        open.onclick=()=>load(index,0);
        return open;
      });
      const columns=[...result.columns,'Case evidence'];
      const grid=table(columns,result.rows.map((row,index)=>[
        ...row.map((value,i)=>cell(result.columns[i],value,result.units?.[result.columns[i]])),
        controls[index]
      ]));
      async function load(index,offset){
        const ticket=++sequence;
        const current=()=>ticket===sequence&&last===result&&generation===state.generation&&panel.isConnected;
        const heading=el('h4','Cases in result row '+(index+1));heading.tabIndex=-1;
        const progress=el('p','Loading cases…','muted');progress.setAttribute('role','status');
        panel.replaceChildren(heading,progress);heading.focus();
        try{
          const page=await(await api(base()+'/analysis/groups/cases',{method:'POST',
            headers:{'Content-Type':'application/json'},body:JSON.stringify({
              spec:result.spec,group_sha256:result.case_review_groups[index],offset,
              expected_case_review_sha256:result.case_review_sha256
            })
          })).json();
          if(!current())return;
          const previous=button('Previous case page','secondary'),next=button('Next case page','secondary');
          previous.disabled=page.offset===0;next.disabled=page.next_offset===null;
          previous.onclick=()=>load(index,Math.max(0,page.offset-25));
          next.onclick=()=>load(index,page.next_offset);
          progress.textContent=page.cases.length?
            'Showing '+(page.offset+1)+'–'+(page.offset+page.cases.length)+' of '+page.matching_cases+' cases.':
            'No cases in this group.';
          const metrics=result.metrics||[];
          if(page.cases.length)panel.append(table(
            ['Case','Case duration','Events','Distinct activities',...metrics.map(metric=>metric.name),'Evidence'],
            page.cases.map(item=>{
              const events=button('Open case','secondary');events.setAttribute('aria-label','Open analysis case '+item.case_id);
              events.onclick=()=>{if(current())inspection.open(item.case_id,page.case_notion);};
              return [item.case_id,duration(item.duration_seconds),item.event_count,item.distinct_activities,
                ...metrics.map(metric=>cell(metric.name,item.metrics[metric.name],metric.unit)),events];
            })
          ),previous,next);
        }catch(error){if(current())progress.textContent=error.message;}
      }
      return [grid,panel];
    }

    async function execute(spec){
      if(running)throw new Error('Wait for this analysis or cancel it first.');
      const ownAttempt=++attempt,jobBase=base()+'/analysis-jobs';
      const retainSuccessful=background.checked&&retainJob.checked;let retainedComplete=false;
      const current=()=>generation===state.generation&&box.isConnected&&ownAttempt===attempt;
      running=true;cancelRequested=false;job=null;run.disabled=true;caseScope.disabled=true;background.disabled=true;cancel.disabled=!background.checked;retainJob.disabled=true;
      resetSharing();last=null;lastSpec=null;out.replaceChildren();exports.enable(false);save.disabled=true;prepareShare.disabled=true;prepareCases.disabled=true;prepareCompany.disabled=true;
      let r;
      try{
        if(background.checked){
          message.textContent='Submitting local analysis…';
          const submitted=await (await api(jobBase+'?source_bound=true',{method:'POST',signal:AbortSignal.timeout(10000),headers:{'Content-Type':'application/json'},body:JSON.stringify(spec)})).json();
          job=jobBase+'/'+encodeURIComponent(submitted.job_id);
          let status=submitted;
          while(current()&&!cancelRequested&&['queued','running'].includes(status.state)){
            message.textContent=status.state==='queued'?'Analysis queued locally…':'Analysis running locally…';
            await new Promise(resolve=>setTimeout(resolve,250));
            if(!current()||cancelRequested)break;
            status=await(await api(job,{signal:AbortSignal.timeout(10000)})).json();
          }
          if(!current()||cancelRequested)return;
          if(status.state!=='succeeded')throw new Error(status.state==='timed_out'?'Analysis reached its deadline; no partial result was returned.':status.state==='cancelled'?'Analysis cancelled; no result was returned.':status.error||'Analysis failed; no partial result was returned.');
          // The retained bytes are from the same cancellable query and source
          // fingerprint, not a second execution against a possibly newer log.
          if(!status.source_bound_result_available)throw Error('This background job has no source-bound result. Rerun the analysis.');
          r=await(await api(job+'/result',{signal:AbortSignal.timeout(10000)})).json();
          if(!/^[a-f0-9]{64}$/.test(r.source_content_sha256||''))throw Error('Source-bound job result is incomplete; rerun the analysis.');
          if(cancelRequested||!current())return;
          retainedComplete=retainSuccessful;
        }else{
          message.textContent='Analysis running…';
          r=await (await api(base()+'/analysis-source-bound',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(spec)})).json();
          if(!current())return;
        }
      }catch(error){if(current())message.textContent=error.message;return;}
      finally{
        const cleanup=job;job=null;running=false;
        // Deletion cancels unfinished work and erases retained bytes. Failure is bounded by server expiry.
        if(cleanup&&!(retainedComplete&&current()&&!cancelRequested))api(cleanup+'/delete',{method:'POST',signal:AbortSignal.timeout(10000)}).catch(()=>{});
        if(current()){run.disabled=false;caseScope.disabled=false;background.disabled=false;cancel.disabled=true;retainJob.disabled=!background.checked;
          if(cancelRequested)message.textContent='Analysis cancelled in this view; no result was displayed. Server cleanup requested; its deadline still applies.';}
      }
      if(!current())return;
      message.textContent='Analysis complete. Static result; rerun after changing the log.';
      resetSharing();last=r;lastSpec=spec;exports.enable(true);save.disabled=false;prepareShare.disabled=false;prepareCases.disabled=false;prepareCompany.disabled=false;
      const units=r.units||{};
      out.replaceChildren(el('div',Number(r.matching.cases).toLocaleString()+' matching cases'+(r.rows_truncated?'; showing the first '+r.rows.length+' rows.':'.'),'muted'),
        ...(r.case_notion?[el('div','Case notion: '+r.case_notion+'.','muted')]:[]),
        ...(r.case_review_sha256?reviewedGroups(r):
          [table(r.columns,r.rows.map(row=>row.map((v,i)=>cell(r.columns[i],v,units[r.columns[i]]))))]),
        ...(r.metrics||[]).map(c=>el('div',c.name+': '+Number(c.cases_with_value).toLocaleString()+' cases have a value, '+Number(c.cases_without_value).toLocaleString()+' do not'
          +(c.cases_without_from_activity!==undefined?' ('+c.cases_without_from_activity+' without '+c.definition.from_activity+', '+c.cases_without_to_activity+' without '+c.definition.to_activity+', '+c.cases_where_to_precedes_from+' where '+c.definition.to_activity+' comes first)':'')
          +(c.definition.kind==='arithmetic'?' ('+c.cases_with_missing_operand+' with a missing operand, '+c.cases_with_zero_divisor+' with a zero divisor; unit '+c.unit+')':'')
          +(c.cases_with_non_finite_value?' ('+c.cases_with_non_finite_value+' with a value that is not a finite number, such as NaN or an overflowing sum)':'')+'; cases without a value are left out of its measures.','muted')),
        ...(r.non_finite_results_withheld?[el('div',r.non_finite_results_withheld+' results overflowed and are shown as —.','muted')]:[]));
    }
    function templateImportControls(){
      const panel=document.createElement('details');panel.id='owgAnalysisTemplate';
      panel.appendChild(el('summary','Import an analysis definition'));
      const file=input('owgAnalysisTemplateFile','file');file.accept='.json,application/json';
      const apply=button('Save imported analysis','secondary');apply.disabled=true;
      const statusLine=el('div',null,'muted');statusLine.setAttribute('role','status');
      const preview=el('div');
      const row=el('div',null,'row');row.append(field('Analysis definition file',file),apply);
      panel.append(row,statusLine,preview);
      const endpoint=base()+'/analyses/template';
      let revision=0,reviewed=null;
      const current=ticket=>generation===state.generation&&ticket===revision&&panel.isConnected;
      const send=async(path,body)=>(await api(endpoint+path,{method:'POST',
        headers:{'Content-Type':'application/json'},body})).json();
      file.onchange=async()=>{
        const ticket=++revision,selected=file.files?.[0];
        reviewed=null;apply.disabled=true;preview.replaceChildren();statusLine.textContent='';
        if(!selected)return;
        if(selected.size>65536){statusLine.textContent='Choose an analysis definition up to 64 KiB.';return;}
        statusLine.textContent='Checking analysis definition…';
        try{
          const body=await selected.text();
          if(!current(ticket))return;
          const plan=await send('/preview',body);
          if(!current(ticket))return;
          const {name,spec}=plan.analysis;
          statusLine.textContent=plan.duplicate?'This analysis is already saved.':plan.available_slots?'Ready to save.':'The saved analysis list is full.';
          preview.replaceChildren(table(['Setting','Value'],[
            ['Name',name],['Data level',spec.level],['Case notion',spec.case_type],
            ['Case filter',Object.keys(spec.cohort).length?JSON.stringify(spec.cohort):'All cases'],
            ['Dimensions',spec.dimensions.join(', ')||'None'],
            ['Measures',spec.measures.map(measure=>measure.fn+(measure.of?' of '+measure.of:'')).join(', ')],
            ['Case metrics',spec.metrics.map(metric=>metric.name).join(', ')||'None']
          ]));
          if(!plan.duplicate&&plan.available_slots){reviewed=body;apply.disabled=false;}
        }catch(error){if(current(ticket))statusLine.textContent=error.message;}
      };
      apply.onclick=async()=>{
        if(!reviewed||generation!==state.generation)return;
        const ticket=++revision,body=reviewed;
        reviewed=null;file.disabled=true;apply.disabled=true;statusLine.textContent='Saving definition…';
        try{
          const result=await send('/import',body);
          if(!current(ticket))return;
          file.value='';preview.replaceChildren();
          statusLine.textContent=result.added?'Analysis definition saved.':'This analysis is already saved.';
          await refresh();
        }catch(error){if(current(ticket)){file.value='';preview.replaceChildren();statusLine.textContent=error.message;}}
        finally{if(current(ticket))file.disabled=false;}
      };
      return panel;
    }
    box.appendChild(templateImportControls());
    import('/analysis-job-console.js').then(m=>{if(jobConsoleHost.isConnected&&generation===state.generation)m.mount(jobConsoleHost,{api,isCurrent:()=>generation===state.generation&&box.isConnected});}).catch(()=>{if(jobConsoleHost.isConnected)jobConsoleHost.textContent='Job console unavailable; analysis remains available.';});

    async function refresh(){
      const r=await getJSON(base()+'/analyses');if(generation!==state.generation)return;
      savedList.replaceChildren(r.analyses.length?table(['Saved analysis','Case notion','','','',''],r.analyses.map(a=>{
        const open=button('Run','secondary');open.setAttribute('aria-label','Run saved analysis '+a.name);
        open.onclick=()=>execute({...a.spec}).catch(error=>{message.textContent=error.message;});
        const load=button('Load into builder','secondary');load.setAttribute('aria-label','Load saved analysis '+a.name+' into builder');
        load.onclick=()=>{
          try{
            if(running)throw new Error('Wait for the current analysis to finish or cancel it before loading a draft.');
            const draft=analysisDraft(a.spec,state.caseType);
            // All checks have passed; replace the draft in one synchronous operation.
            level.value=draft.level;
            setScopeOptions(draft.cohort);
            metrics.splice(0,metrics.length,...draft.metrics);
            editingMetric=null;mUpdate.disabled=true;renderMetrics();
            dim1.value=draft.dim1;dim2.value=draft.dim2;
            attr1.value=draft.attr1;attr2.value=draft.attr2;
            hours.value=draft.hours;endsWith.value=draft.endsWith;
            sync();measure1.value=draft.measure1;measure2.value=draft.measure2;
            resetSharing();last=null;lastSpec=null;out.replaceChildren();exports.enable(false);
            save.disabled=true;prepareShare.disabled=true;prepareCases.disabled=true;prepareCompany.disabled=true;name.value='';
            message.textContent='Loaded '+a.name+' into the builder. Edit and run it, then save under a new name; the original is unchanged.';
          }catch(error){message.textContent=error.message;}
        };
        const download=button('Download definition','secondary');
        download.setAttribute('aria-label','Download definition for '+a.name);
        download.onclick=async()=>{
          download.disabled=true;
          try{
            const blob=await (await api(base()+'/analyses/'+encodeURIComponent(a.analysis_id)+'/template')).blob();
            if(generation!==state.generation||!box.isConnected)return;
            const link=el('a');link.href=URL.createObjectURL(blob);link.download=a.analysis_id+'-analysis.json';
            document.body.appendChild(link);link.click();link.remove();
            setTimeout(()=>URL.revokeObjectURL(link.href),1000);
          }catch(error){if(generation===state.generation)message.textContent=error.message;}
          finally{download.disabled=false;}
        };
        const del=button('Delete','secondary');del.setAttribute('aria-label','Delete saved analysis '+a.name);
        del.onclick=async()=>{try{await api(base()+'/analyses/'+encodeURIComponent(a.analysis_id)+'/delete',{method:'POST'});message.textContent='Analysis deleted.';await refresh();}catch(error){message.textContent=error.message;}};
        return [a.name,a.spec.case_type||'Default',open,load,download,del];})):el('div','No saved analyses yet.','muted'));
    }
    run.onclick=async()=>{
      try{
        message.textContent='';
        const cohort={active:activeCohort,saved:loadedCohort}[caseScope.value];
        await execute(analysisSpec({level:level.value,dim1:dim1.value,attr1:attr1.value,dim2:dim2.value,attr2:attr2.value,
          measure1:measure1.value,measure2:measure2.value,hours:hours.value,endsWith:endsWith.value.trim(),metrics:[...metrics],
          caseType:state.caseType,cohort}));
      }catch(error){message.textContent=error.message;}
    };
    save.onclick=async()=>{
      try{
        if(!lastSpec)throw new Error('Run the analysis first.');
        await api(base()+'/analyses',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:name.value.trim(),spec:lastSpec})});
        message.textContent='Analysis saved.';name.value='';await refresh();
      }catch(error){message.textContent=error.message;}
    };
    refresh().catch(error=>{message.textContent=error.message;});
    refreshLibrary().catch(error=>{message.textContent=error.message;});
    return box;
  }
  const sections=Object.freeze({analysisSection});
  window.__owgEventLogAnalysisModel=Object.freeze({analysisSpec,analysisDraft,caseMetric,refactorMetricGraph,savedMetricBundle,stageComparisonMetrics,activityComparisonMetrics,activityShareMetrics,metricText});
  window.owgEventLogAnalysis={bind};
  window.owgDashboardModules?.publishContract?.('event-log','event-log-analysis-v1',window.owgEventLogAnalysis);
})();
