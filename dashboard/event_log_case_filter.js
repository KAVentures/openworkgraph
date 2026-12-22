/* Event-log case filter: follower rules, case and event attribute, endpoint,
 * duration, period, frequency, rework, tag and "never does" conditions, the
 * case attribute finder, and saved, imported and exported filter sets. Split
 * from event_log_workspace.js without behavior change. The workspace keeps
 * the active filter in its own state and binds its shared helpers through
 * the versioned event-log-case-filter-v1 contract; this file has no other
 * access to workspace state. */
(function(){
  'use strict';
  // Workspace helpers, bound by the event-log workspace before rendering.
  let MORE_FILTER_KEYS,activityLabelLookup,analyse,api,button,download,el,field,filterOn,followSpec,followText,getJSON,globalCohort,input,intersectStartPeriod,logPath,section,select,state,status,table;
  const KIT=["MORE_FILTER_KEYS","activityLabelLookup","analyse","api","button","download","el","field","filterOn","followSpec","followText","getJSON","globalCohort","input","intersectStartPeriod","logPath","section","select","state","status","table"];
  function bind(kit){
    const missing=KIT.filter(name=>!kit||kit[name]===undefined);
    if(missing.length)throw new Error('Event-log workspace helpers missing: '+missing.join(', '));
    ({MORE_FILTER_KEYS,activityLabelLookup,analyse,api,button,download,el,field,filterOn,followSpec,followText,getJSON,globalCohort,input,intersectStartPeriod,logPath,section,select,state,status,table}=kit);
    return sections;
  }
  const countText=(r,what)=>what+' '+(r.min!==undefined&&r.max!==undefined?(r.min===r.max?'= '+r.min:r.min+'–'+r.max):r.min!==undefined?'\u2265 '+r.min:'\u2264 '+r.max);
  const utcFilterTime=value=>value.endsWith('T00:00:00Z')?value.slice(0,10):value.replace('T',' ').replace('Z',' UTC');
  const moreFilterText=a=>[a.started_from?'started from '+utcFilterTime(a.started_from):'',
    a.started_before?'started before '+utcFilterTime(a.started_before):'',
    a.resource?'contains resource '+JSON.stringify(a.resource):'',
    a.event_attribute?'event attribute '+a.event_attribute:'',a.ended_from?'ended from '+a.ended_from.slice(0,10):'',a.ended_before?'ended before '+a.ended_before.slice(0,10):'',a.events?countText(a.events,'events per case'):'',a.path_cases?countText(a.path_cases,'cases on the same path'):'',a.rework===true?'repeats an activity':a.rework===false?'repeats no activity':'',a.tag?'tagged '+JSON.stringify(a.tag):'',a.without_tag?'not tagged '+JSON.stringify(a.without_tag):'',a.without_activity?'never does '+JSON.stringify(a.without_activity):''].filter(Boolean).join('; ');
  const rangeText=r=>(r.min!==undefined?r.min+' ≤ ':'')+r.name+(r.max!==undefined?' < '+r.max:'');
  const hoursText=s=>Number((s/3600).toFixed(3))+' h';
  const durationText=d=>'case duration '+(d.min!==undefined?'\u2265 '+hoursText(d.min):'')+(d.min!==undefined&&d.max!==undefined?' and ':'')+(d.max!==undefined?'< '+hoursText(d.max):'');
  const attrText=()=>[state.attr.attribute,state.attr.attribute_range?rangeText(state.attr.attribute_range):'',state.attr.starts_with?'starts with '+JSON.stringify(state.attr.starts_with):'',state.attr.ends_with?'ends with '+JSON.stringify(state.attr.ends_with):'',state.attr.duration?durationText(state.attr.duration):'',moreFilterText(state.attr)].filter(Boolean).join('; ');
  function caseAttributeSearch(attrValue,rangeName,rangeMin,rangeMax){
    const panel=el('details');
    panel.appendChild(el('summary','Find a case attribute'));
    const query=input('owgCaseAttributeSearch','search','Part of an attribute name');query.maxLength=200;
    const search=button('Search attributes','secondary');search.id='owgCaseAttributeSearchRun';
    const row=el('div',null,'row');row.style.alignItems='end';row.append(field('Attribute name to find',query),search);
    const message=el('p');message.id='owgCaseAttributeSearchStatus';message.setAttribute('role','status');
    const results=el('div');results.id='owgCaseAttributeSearchResults';
    panel.append(row,message,results);
    const generation=state.generation;
    let request=0;
    query.oninput=()=>{request++;search.disabled=false;results.replaceChildren();message.textContent='';};
    search.onclick=async()=>{
      const term=query.value.trim();
      if(!term){message.textContent='Enter part of an attribute name.';query.focus();return;}
      const ticket=++request;
      search.disabled=true;message.textContent='Searching case attributes…';results.replaceChildren();
      try{
        const result=await getJSON(logPath('case-attribute-values',{search:term}));
        if(generation!==state.generation||ticket!==request)return;
        message.textContent=result.names_total
          ? 'Showing '+result.attributes.length+' of '+result.names_total+' matching attributes.'+
            (result.names_truncated?' Enter a more specific name to narrow the results.':'')
          : 'No case attribute names match this search.';
        for(const [index,attribute] of result.attributes.entries()){
          const heading=el('h4',attribute.name);
          const info=el('p',Number(attribute.cases).toLocaleString()+' cases have this attribute.'+
            (attribute.numeric?' Numeric values range from '+attribute.min+' to '+attribute.max+'.':''),'muted');
          const actions=el('div',null,'row');
          if(attribute.numeric){
            const useRange=button('Use for numeric range','secondary');
            useRange.setAttribute('aria-label','Use '+attribute.name+' for numeric range');
            useRange.onclick=()=>{
              if(rangeName.value!==attribute.name){rangeMin.value='';rangeMax.value='';}
              rangeName.value=attribute.name;rangeMin.focus();
            };
            actions.appendChild(useRange);
          }
          const choices=attribute.top_values.filter(item=>attribute.name.trim()===attribute.name&&
            !attribute.name.includes('=')&&item.value.trim()===item.value&&
            Array.from(attribute.name+'='+item.value).length<=200);
          if(choices.length){
            const values=select('owgCaseAttributeSearchValue'+index,choices.map(item=>[
              item.value,item.value+' ('+item.cases+' cases)'
            ]));
            const useValue=button('Use value','secondary');
            useValue.setAttribute('aria-label','Use value for '+attribute.name);
            useValue.onclick=()=>{attrValue.value=attribute.name+'='+values.value;attrValue.focus();};
            actions.append(field('Common values for '+attribute.name,values),useValue);
          }
          results.append(heading,info,actions);
        }
      }catch(error){if(generation===state.generation&&ticket===request)message.textContent=error.message;}
      finally{if(ticket===request)search.disabled=false;}
    };
    query.onkeydown=event=>{if(event.key==='Enter'){event.preventDefault();if(!search.disabled)search.click();}};
    return panel;
  }
  const followRow=rule=>({from:rule.from,to:rule.to,mode:(rule.negate?'not-':'')+rule.mode,
    ...(rule.min_hours!==undefined?{min_hours:rule.min_hours}:{}),...(rule.max_hours!==undefined?{max_hours:rule.max_hours}:{})});
  function caseFilterSection(activityNames){
    const box=section('Case filter');box.id='owgCaseFilter';
    box.appendChild(el('div','Keep only cases where one activity is (or is never) followed by another, directly or later, or that start or end with an activity or last a given time. Every rule must hold. The filter applies to the overview, variants, activities, KPIs, process map and playback, dotted chart, waiting time, drift, discovery and organization; other sections use every case. Matching describes recorded order only.','muted'));
    box.appendChild(el('div','Suggestions show up to 500 frequent activities. Enter an exact label to override a suggestion; matching is literal and an unknown label may match no cases.','muted'));
    const draft=state.follows.map(followRow);
    const rows=el('div');rows.id='owgCaseFilterRules';
    const add=button('Add rule','secondary');add.id='owgCaseFilterAdd';
    const apply=button('Apply filter');apply.id='owgCaseFilterApply';
    const clear=button('Clear filter','secondary');clear.id='owgCaseFilterClear';
    const contains=input('owgCaseFilterContainsActivity','text','Exact activity label (optional)');contains.maxLength=400;contains.value=state.caseActivity;
    const containsLookup=activityLabelLookup(contains,{id:part=>'owgCaseFilterContainsActivity'+part,subject:'case filter activity'});contains.addEventListener('input',containsLookup.reset);
    const activeText=[...state.follows.map(followText),...(state.caseActivity?['contains activity '+JSON.stringify(state.caseActivity)]:[]),attrText()].filter(Boolean).join('; ');
    const message=el('div',filterOn()?'Active: '+activeText+'.':'No case filter: every case is included.','muted');
    // Case attributes (from the import or a joined case table): one value, and/or a numeric range.
    const attrValue=input('owgCaseFilterAttribute','text','for example Region=EU');attrValue.maxLength=200;attrValue.value=state.attr.attribute||'';
    const rangeName=input('owgCaseFilterRangeName','text','for example amount');rangeName.maxLength=200;
    const rangeMin=input('owgCaseFilterRangeMin','number','from (inclusive)');rangeMin.step='any';
    const rangeMax=input('owgCaseFilterRangeMax','number','below (exclusive)');rangeMax.step='any';
    if(state.attr.attribute_range){const r=state.attr.attribute_range;rangeName.value=r.name;if(r.min!==undefined)rangeMin.value=r.min;if(r.max!==undefined)rangeMax.value=r.max;}
    const attrRow=el('div',null,'row');attrRow.style.alignItems='end';
    attrRow.append(field('Case attribute equals (name=value)',attrValue),field('Numeric case attribute',rangeName),field('From',rangeMin),field('Below',rangeMax));
    const resource=input('owgCaseFilterResource','text','Exact resource label');
    const eventAttribute=input('owgCaseFilterEventAttribute','text','for example channel=web');
    for(const node of [resource,eventAttribute]){node.maxLength=400;node.autocomplete='off';}
    resource.value=state.attr.resource||'';eventAttribute.value=state.attr.event_attribute||'';
    const resourceLookup=activityLabelLookup(resource,{id:part=>'owgCaseFilterResource'+part,
      subject:'resource label',kind:'resource'});
    resource.addEventListener('input',resourceLookup.reset);
    attrRow.append(field('Case contains exact resource',resource),resourceLookup.wrap,
      field('Event attribute equals (name=value)',eventAttribute));
    // Endpoints and performance filters (Disco/Celonis): first or last activity, and case duration.
    const startsWith=input('owgCaseFilterStartsWith','text','exact first activity');startsWith.maxLength=400;startsWith.value=state.attr.starts_with||'';
    const endsWith=input('owgCaseFilterEndsWith','text','exact last activity');endsWith.maxLength=400;endsWith.value=state.attr.ends_with||'';
    const durMin=input('owgCaseFilterDurationMin','number','hours');durMin.step='any';durMin.min='0';
    const durMax=input('owgCaseFilterDurationMax','number','hours');durMax.step='any';durMax.min='0';
    if(state.attr.duration){if(state.attr.duration.min!==undefined)durMin.value=state.attr.duration.min/3600;if(state.attr.duration.max!==undefined)durMax.value=state.attr.duration.max/3600;}
    const endRow=el('div',null,'row');endRow.style.alignItems='end';
    endRow.append(field('Case starts with',startsWith),field('Case ends with',endsWith),field('Case duration at least (hours)',durMin),field('Case duration below (hours)',durMax));
    // Date bounds are inclusive at the start and exclusive at the end.
    const startedFrom=input('owgCaseFilterStartedFrom','date'),startedBefore=input('owgCaseFilterStartedBefore','date');
    const endedFrom=input('owgCaseFilterEndedFrom','date',''),endedBefore=input('owgCaseFilterEndedBefore','date','');
    const evMin=input('owgCaseFilterEventsMin','number','events'),evMax=input('owgCaseFilterEventsMax','number','events');
    const pathMin=input('owgCaseFilterPathMin','number','cases'),pathMax=input('owgCaseFilterPathMax','number','cases');
    for(const n of [evMin,evMax,pathMin,pathMax]){n.step='1';n.min='1';}
    const reworkPick=select('owgCaseFilterRework',[['','Any'],['true','Repeats an activity'],['false','Repeats no activity']]);
    // Case tags (yours, or added from unusual cases, alignments or root causes): keep tagged or untagged cases.
    const tagName=input('owgCaseFilterTag','text','tag');tagName.maxLength=60;tagName.autocomplete='off';
    const tagMode=select('owgCaseFilterTagMode',[['tag','Has the tag'],['without_tag','Does not have the tag']]);
    // Cases that never do an activity (the opposite of "contains activity").
    const withoutActivity=input('owgCaseFilterWithoutActivity','text','Exact activity label');withoutActivity.maxLength=200;withoutActivity.autocomplete='off';
    const a0=state.attr;
    if(a0.without_activity)withoutActivity.value=a0.without_activity;
    const startFields=[['started_from',startedFrom],['started_before',startedBefore]];
    for(const [key,node] of startFields)if(a0[key])node.value=a0[key].slice(0,10);
    if(a0.ended_from)endedFrom.value=a0.ended_from.slice(0,10);if(a0.ended_before)endedBefore.value=a0.ended_before.slice(0,10);
    if(a0.events){if(a0.events.min!==undefined)evMin.value=a0.events.min;if(a0.events.max!==undefined)evMax.value=a0.events.max;}
    if(a0.path_cases){if(a0.path_cases.min!==undefined)pathMin.value=a0.path_cases.min;if(a0.path_cases.max!==undefined)pathMax.value=a0.path_cases.max;}
    if(a0.rework!==undefined)reworkPick.value=String(a0.rework);
    if(a0.tag){tagName.value=a0.tag;tagMode.value='tag';}else if(a0.without_tag){tagName.value=a0.without_tag;tagMode.value='without_tag';}
    const moreRow=el('div',null,'row');moreRow.style.alignItems='end';
    moreRow.append(field('Case started on or after (UTC)',startedFrom),field('Case started before (UTC)',startedBefore),
      field('Case ended on or after',endedFrom),field('Case ended before',endedBefore),field('Events per case at least',evMin),field('Events per case at most',evMax),
      field('Path followed by at least (cases)',pathMin),field('Path followed by at most (cases)',pathMax),field('Rework',reworkPick),
      field('Case tag',tagName),field('Tag condition',tagMode),field('Case never does activity',withoutActivity));
    function readCount(lo,hi,what){
      if(lo.value===''&&hi.value==='')return undefined;
      const r={};if(lo.value!=='')r.min=Number(lo.value);if(hi.value!=='')r.max=Number(hi.value);
      if([r.min,r.max].some(v=>v!==undefined&&!(Number.isInteger(v)&&v>=1)))throw new Error(what+' bounds must be whole numbers of 1 or more.');
      if(r.min!==undefined&&r.max!==undefined&&r.min>r.max)throw new Error(what+': the lower bound must not be above the upper bound.');
      return r;
    }
    function readAttr(){
      const out={},value=attrValue.value.trim();
      if(value){if(!value.includes('=')||!value.split('=')[0].trim())throw new Error('Write the case attribute as name=value.');out.attribute=value;}
      const actor=resource.value, eventValue=eventAttribute.value.trim();
      if(actor){
        if(Array.from(actor).length>200)throw new Error('Enter a resource label of at most 200 characters.');
        out.resource=actor;
      }
      if(eventValue){
        const separator=eventValue.indexOf('=');
        if(separator<1||!eventValue.slice(0,separator).trim()||Array.from(eventValue).length>200){
          throw new Error('Write the event attribute as name=value, up to 200 characters.');
        }
        out.event_attribute=eventValue;
      }
      const name=rangeName.value.replace(/^[\p{White_Space}\u001c-\u001f]+|[\p{White_Space}\u001c-\u001f]+$/gu,'');
      if(name||rangeMin.value||rangeMax.value){
        if(!name)throw new Error('Name the numeric case attribute.');
        const r={name};if(rangeMin.value!=='')r.min=Number(rangeMin.value);if(rangeMax.value!=='')r.max=Number(rangeMax.value);
        if(r.min===undefined&&r.max===undefined)throw new Error('Give a lower bound, an upper bound or both.');
        if((r.min!==undefined&&!Number.isFinite(r.min))||(r.max!==undefined&&!Number.isFinite(r.max)))throw new Error('Numeric range bounds must be finite numbers.');
        if(r.min!==undefined&&r.max!==undefined&&!(r.min<r.max))throw new Error('The lower bound must be below the upper bound.');
        out.attribute_range=r;}
      for(const [key,node,what] of [['starts_with',startsWith,'first'],['ends_with',endsWith,'last']]){
        const v=node.value;if(!v)continue;
        if(/^[\p{White_Space}\u001c-\u001f]*$/u.test(v)||Array.from(v).length>200)throw new Error('Enter a '+what+' activity label of at most 200 characters.');
        out[key]=v;}
      if(durMin.value!==''||durMax.value!==''){
        const d={};if(durMin.value!=='')d.min=Number(durMin.value)*3600;if(durMax.value!=='')d.max=Number(durMax.value)*3600;
        if([d.min,d.max].some(v=>v!==undefined&&!(Number.isFinite(v)&&v>=0)))throw new Error('Case duration bounds must be zero or more hours.');
        if(d.min!==undefined&&d.max!==undefined&&!(d.min<d.max))throw new Error('The shortest case duration must be below the longest.');
        out.duration=d;}
      for(const [key,node] of startFields){
        if(node.value)out[key]=node.value===a0[key]?.slice(0,10)?a0[key]:node.value+'T00:00:00Z';
      }
      intersectStartPeriod(out,{});
      if(endedFrom.value)out.ended_from=endedFrom.value+'T00:00:00Z';
      if(endedBefore.value)out.ended_before=endedBefore.value+'T00:00:00Z';
      if(out.ended_from&&out.ended_before&&!(out.ended_from<out.ended_before))throw new Error('The end period is empty: the first date must be before the second.');
      const events=readCount(evMin,evMax,'Events per case'),paths=readCount(pathMin,pathMax,'Path frequency');
      if(events)out.events=events;if(paths)out.path_cases=paths;
      if(reworkPick.value)out.rework=reworkPick.value==='true';
      const never=withoutActivity.value;
      if(never){if(/^[\p{White_Space}\u001c-\u001f]*$/u.test(never)||Array.from(never).length>200)throw new Error('Enter an activity label of at most 200 characters for "never does".');out.without_activity=never;}
      const t=tagName.value.trim();if(t){if(Array.from(t).length>60)throw new Error('A tag has at most 60 characters.');out[tagMode.value]=t;}
      return out;
    }
    message.id='owgCaseFilterStatus';message.setAttribute('role','status');message.tabIndex=-1;
    const names=activityNames.slice(0,500).map(a=>[a,a]);
    function render(){
      rows.replaceChildren(...draft.map((rule,i)=>{
        const n=i+1;
        const from=select('owgCaseFilterFrom'+n,names),mode=select('owgCaseFilterMode'+n,[['eventual','is eventually followed by'],['direct','is directly followed by'],['not-eventual','is never eventually followed by'],['not-direct','is never directly followed by']]),to=select('owgCaseFilterTo'+n,names);
        const exactFrom=input('owgCaseFilterFromExact'+n,'text','Exact label (optional)'),exactTo=input('owgCaseFilterToExact'+n,'text','Exact label (optional)');
        // 400 UTF-16 units allow 200 supplementary Unicode characters; the
        // literal rule validator enforces 200 Unicode code points.
        exactFrom.maxLength=exactTo.maxLength=400;
        const has=value=>names.some(option=>option[0]===value);
        from.value=has(rule.from)?rule.from:(names[0]?.[0]||'');
        to.value=has(rule.to)?rule.to:(names[0]?.[0]||'');mode.value=rule.mode;
        exactFrom.value=has(rule.from)?'':rule.from;exactTo.value=has(rule.to)?'':rule.to;
        from.onchange=()=>{exactFrom.value='';rule.from=from.value;fromLookup.reset();};
        to.onchange=()=>{exactTo.value='';rule.to=to.value;toLookup.reset();};
        const fromLookup=activityLabelLookup(exactFrom,{id:part=>'owgCaseFilterFrom'+part+n,subject:'activity for rule '+n}),toLookup=activityLabelLookup(exactTo,{id:part=>'owgCaseFilterTo'+part+n,subject:'later activity for rule '+n});
        exactFrom.oninput=()=>{rule.from=exactFrom.value||from.value;fromLookup.reset();};
        exactTo.oninput=()=>{rule.to=exactTo.value||to.value;toLookup.reset();};mode.onchange=()=>{rule.mode=mode.value;};
        const minH=input('owgCaseFilterMinHours'+n,'number','hours'),maxH=input('owgCaseFilterMaxHours'+n,'number','hours');
        for(const [node,key] of [[minH,'min_hours'],[maxH,'max_hours']]){node.min='0';node.step='any';if(rule[key]!==undefined)node.value=rule[key];node.oninput=()=>{rule[key]=node.value;};}
        const remove=button('Remove','secondary');remove.setAttribute('aria-label','Remove rule '+n);remove.onclick=()=>{draft.splice(i,1);render();};
        const row=el('div',null,'row');row.style.alignItems='end';
        row.append(field('Rule '+n+': activity',from),field('Rule '+n+': exact activity',exactFrom),fromLookup.wrap,field('Rule '+n+': order',mode),field('Rule '+n+': later activity',to),field('Rule '+n+': exact later activity',exactTo),toLookup.wrap,
          field('Rule '+n+': after at least (hours)',minH),field('Rule '+n+': within (hours)',maxH),remove);
        return row;
      }));
      add.disabled=draft.length>=5;
    }
    add.onclick=()=>{draft.push({from:names[0]?.[0]||'',to:(names[1]||names[0])?.[0]||'',mode:'eventual'});render();const focus=document.getElementById((names.length?'owgCaseFilterFrom':'owgCaseFilterFromExact')+draft.length);if(focus)focus.focus();};
    apply.onclick=()=>{try{if(contains.value&&(/^[\p{White_Space}\u001c-\u001f]*$/u.test(contains.value)||Array.from(contains.value).length>200))throw new Error('Enter an activity label of at most 200 characters.');
      const follows=followSpec(draft),attr=readAttr();state.follows=follows;state.attr=attr;state.caseActivity=contains.value;analyse().catch(error=>status(error.message));}catch(error){message.textContent=error.message;}};
    clear.onclick=()=>{state.follows=[];state.attr={};state.caseActivity='';analyse().catch(error=>status(error.message));};
    render();
    const controls=el('div',null,'row');controls.append(add,apply,clear);
    box.append(rows,field('Case contains exact activity',contains),containsLookup.wrap,attrRow,
      caseAttributeSearch(attrValue,rangeName,rangeMin,rangeMax),endRow,moreRow,controls,message,filterSetBlock(activityNames));
    return box;
  }

  // Named follower-rule sets saved with the log, applied to every filtered view at once.
  function filterSetBlock(activityNames){
    const wrap=el('div');wrap.id='owgFilterSets';
    const name=input('owgFilterSetName','text','Filter name');name.maxLength=120;
    const save=button('Save active filter','secondary');save.id='owgFilterSetSave';save.disabled=!filterOn();
    const message=el('div',filterOn()?'':'Apply a filter to save it.','muted');message.id='owgFilterSetStatus';message.setAttribute('role','status');
    const list=el('div');list.id='owgFilterSetList';
    const preview=el('div');preview.id='owgFilterSetPreview';
    const row=el('div',null,'row');row.style.alignItems='end';row.append(field('Name for the active filter',name),save);
    const transfer=document.createElement('details');
    const file=input('owgFilterSetFile','file');file.accept='.json,application/json';
    const importButton=button('Import filter','secondary');importButton.disabled=true;
    const inspect=button('Preview filter file','secondary');inspect.disabled=true;
    const importPreview=el('div');importPreview.id='owgFilterImportPreview';importPreview.setAttribute('role','status');
    let selectedDocument=null,importTurn=0;
    const importRow=el('div',null,'row');importRow.style.alignItems='end';
    importRow.append(field('OpenWorkGraph filter JSON',file),inspect,importButton);
    transfer.append(el('summary','Import a filter from another log'),importRow,importPreview);
    wrap.append(el('h4','Saved filters'),row,transfer,message,list,preview);
    const base=()=>'/v1/event-logs/'+encodeURIComponent(state.logId)+'/filter-sets';
    const generation=state.generation;
    async function previewFilter(set){
      const heading=el('h5',set.name);heading.tabIndex=-1;
      const progress=el('div','Counting matching cases…','muted');progress.setAttribute('role','status');
      const page=el('div');page.append(heading,progress);
      preview.replaceChildren(page);heading.focus();
      const notion=set.case_type||state.caseType;
      const params=new URLSearchParams();
      if(notion)params.set('case_type',notion);
      const url='/v1/event-logs/'+encodeURIComponent(state.logId)+'/cases/query?'+params;
      const current=()=>generation===state.generation&&page.isConnected;
      try{
        const result=await (await api(url,{method:'POST',headers:{'Content-Type':'application/json'},
          body:JSON.stringify({cohort:set.cohort,limit:5})})).json();
        if(!current())return;
        const count=result.selected_cases;
        progress.textContent=Number(count).toLocaleString()+(count===1?' matching case in ':' matching cases in ')+result.case_notion+'.';
        if(result.cases.length){
          page.append(el('div','Showing the first '+result.cases.length+' case keys.','muted'),
            table(['Case','Events'],result.cases.map(item=>[item.case_id,item.events])));
        }
      }catch(error){if(current())progress.textContent=error.message;}
    }
    async function refresh(){
      const params=new URLSearchParams();
      if(state.caseType)params.set('case_type',state.caseType);
      const r=await getJSON(base()+'?'+params);if(generation!==state.generation)return;
      preview.replaceChildren();
      list.replaceChildren(r.filter_sets.length?table(['Filter','Case notion','Rules','Notes',''],r.filter_sets.map(set=>{
        const follows=set.cohort.follows||[],activity=set.cohort.activity||'',other=Object.keys(set.cohort).filter(k=>!['follows','attribute','attribute_range','activity','starts_with','ends_with','duration',...MORE_FILTER_KEYS].includes(k));
        const attr={...(set.cohort.attribute?{attribute:set.cohort.attribute}:{}),...(set.cohort.attribute_range?{attribute_range:set.cohort.attribute_range}:{}),...(set.cohort.starts_with?{starts_with:set.cohort.starts_with}:{}),...(set.cohort.ends_with?{ends_with:set.cohort.ends_with}:{}),...(set.cohort.duration?{duration:set.cohort.duration}:{}),...Object.fromEntries(MORE_FILTER_KEYS.filter(k=>set.cohort[k]!==undefined).map(k=>[k,set.cohort[k]]))};
        const use=button('Apply','secondary');use.setAttribute('aria-label','Apply saved filter '+set.name);use.disabled=!(follows.length||Object.keys(attr).length||activity)||other.length>0;
        const casePicker=document.getElementById('owgEventLogCaseType');
        const available=!set.case_type||Array.from(casePicker.options).some(option=>option.value===set.case_type);
        if(!available)use.disabled=true;
        use.onclick=()=>{
          if(set.case_type&&state.caseType!==set.case_type){
            casePicker.value=set.case_type;
            casePicker.dispatchEvent(new Event('change'));
          }
          state.follows=follows;state.attr=attr;state.caseActivity=activity;
          analyse().catch(error=>status(error.message));
        };
        const update=button('Update from active filter','secondary');
        update.setAttribute('aria-label','Update saved filter '+set.name+' from active filter');
        update.disabled=!filterOn();
        update.onclick=async()=>{
          if(!window.confirm('Replace the saved filter “'+set.name+'” with the current active filter?'))return;
          const actionsToHold=[use,showCases,exportButton,del];
          const previousDisabled=actionsToHold.map(control=>control.disabled);
          update.disabled=true;list.inert=true;
          actionsToHold.forEach(control=>{control.disabled=true;});
          preview.replaceChildren();
          message.textContent='Updating saved filter…';
          try{
            const body={name:set.name,cohort:globalCohort(),case_type:state.caseType||null,
              expected_definition_sha256:set.definition_sha256};
            await api(base()+'/'+encodeURIComponent(set.set_id)+'/update',{
              method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
            if(generation!==state.generation)return;
            await refresh();
            if(generation!==state.generation)return;
            message.textContent='Updated "'+set.name+'" from the active filter.';
          }catch(error){if(generation===state.generation){
            message.textContent=error.message;
            try{await refresh();}catch(refreshError){message.textContent=error.message+'; refresh failed: '+refreshError.message;}
          }}
          finally{list.inert=false;if(generation===state.generation&&update.isConnected){
            update.disabled=!filterOn();
            actionsToHold.forEach((control,index)=>{control.disabled=previousDisabled[index];});
          }}
        };
        const del=button('Delete','secondary');del.setAttribute('aria-label','Delete saved filter '+set.name);
        del.onclick=async()=>{try{await api(base()+'/'+encodeURIComponent(set.set_id)+'/delete',{method:'POST'});message.textContent='Saved filter deleted.';await refresh();}catch(error){message.textContent=error.message;}};
        const notes=[...(!available?['Saved case notion is unavailable']:[]),
          ...(set.activities_not_in_log.length?['Unavailable in this case view: '+set.activities_not_in_log.join(', ')]:[]),
          ...(set.log_appended_since_saved?['Newer exports were appended since it was saved']:[]),
          ...(other.length?['Also filters by '+other.join(', ')+', which this panel cannot apply']:[])];
        const exportButton=button('Export JSON','secondary');exportButton.setAttribute('aria-label','Export saved filter '+set.name);
        exportButton.onclick=()=>{
          const document={format:r.format,name:set.name,cohort:set.cohort};
          if(set.case_type)document.case_type=set.case_type;
          download('owg-case-filter.json',JSON.stringify(document,null,2),'application/json');
        };
        const showCases=button('Preview','secondary');showCases.setAttribute('aria-label','Preview saved filter '+set.name);
        showCases.disabled=!available;showCases.onclick=()=>previewFilter(set);
        const actions=el('span');actions.append(use,' ',showCases,' ',update,' ',exportButton,' ',del);
        return [set.name,set.case_type||'Current selection',[...follows.map(followText),...(activity?['contains activity '+JSON.stringify(activity)]:[]),attr.attribute||'',attr.attribute_range?rangeText(attr.attribute_range):'',attr.starts_with?'starts with '+JSON.stringify(attr.starts_with):'',attr.ends_with?'ends with '+JSON.stringify(attr.ends_with):'',attr.duration?durationText(attr.duration):'',moreFilterText(attr)].filter(Boolean).join('; ')||'—',notes.join('. ')||'—',actions];
      })):el('div','No saved filters yet.','muted'));
    }
    file.onchange=()=>{
      importTurn++;selectedDocument=null;importPreview.replaceChildren();
      importButton.disabled=true;inspect.disabled=!file.files.length;
    };
    inspect.onclick=async()=>{
      const selected=file.files[0],turn=++importTurn;
      selectedDocument=null;importButton.disabled=true;importPreview.replaceChildren();
      if(!selected)return;
      if(selected.size>65536){importPreview.textContent='Choose a filter file up to 64 KB.';return;}
      const current=()=>generation===state.generation&&wrap.isConnected&&turn===importTurn;
      inspect.disabled=true;importPreview.textContent='Checking this filter…';
      try{
        const result=await(await api(base()+'/import/preview',{
          method:'POST',headers:{'Content-Type':'application/json'},body:selected
        })).json();
        if(!current())return;
        selectedDocument=result.definition;importButton.disabled=false;
        importPreview.textContent=result.definition.name+' · '+Number(result.matching_cases).toLocaleString()+
          ' of '+Number(result.cases_before_filter).toLocaleString()+' cases match in '+result.case_notion+'. '+
          (result.activities_not_in_log.length?'Unavailable activities: '+result.activities_not_in_log.map(JSON.stringify).join(', ')+'.':'All named activities are present.');
      }catch(error){if(current())importPreview.textContent=error.message;}
      finally{if(current())inspect.disabled=false;}
    };
    importButton.onclick=async()=>{
      const definition=selectedDocument,turn=++importTurn;
      if(!definition)return;
      selectedDocument=null;importButton.disabled=inspect.disabled=file.disabled=true;
      try{
        const imported=await(await api(base()+'/import',{method:'POST',headers:{'Content-Type':'application/json'},
          body:JSON.stringify(definition)})).json();
        if(generation!==state.generation||turn!==importTurn)return;
        file.value='';importPreview.replaceChildren();message.textContent='Imported "'+imported.name+'".';await refresh();
      }catch(error){if(generation===state.generation&&turn===importTurn)message.textContent=error.message;}
      finally{if(generation===state.generation&&turn===importTurn){file.disabled=false;inspect.disabled=!file.files.length;}}
    };
    save.onclick=async()=>{
      try{
        const definition={name:name.value,cohort:globalCohort(),case_type:state.caseType||null};
        await api(base(),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(definition)});
        message.textContent='Saved "'+name.value.trim()+'".';name.value='';await refresh();
      }catch(error){message.textContent=error.message;}
    };
    refresh().catch(error=>{message.textContent=error.message;});
    return wrap;
  }

  const sections=Object.freeze({caseFilterSection});
  window.owgEventLogCaseFilter={bind};
  // Pure filter summaries, for direct checks.
  window.__owgEventLogCaseFilterModel=Object.freeze({durationText,moreFilterText,rangeText});
  window.owgDashboardModules?.publishContract?.('event-log','event-log-case-filter-v1',window.owgEventLogCaseFilter);
})();
