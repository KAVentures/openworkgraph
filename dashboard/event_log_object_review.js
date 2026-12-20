/* Event-log object-centric review: object maps and relationships, object
 * rules, lifecycle state checks and reference object models.
 * Split from event_log_workspace.js without behavior change. The workspace
 * binds its shared helpers through the versioned event-log-object-review-v1
 * contract; this file has no other access to workspace state. */
(function(){
  'use strict';
  // Workspace helpers, bound by the event-log workspace before rendering.
  let el,button,show,field,table,state,input,api,select,getJSON,logPath,pct,setOptions,downloadBlob,download,exportButtons,section,graphContract,duration,flatteningSummary,caseInspector,attributeChangeSummary;
  const KIT=["el","button","show","field","table","state","input","api","select","getJSON","logPath","pct","setOptions","downloadBlob","download","exportButtons","section","graphContract","duration","flatteningSummary","caseInspector","attributeChangeSummary"];
  function bind(kit){
    const missing=KIT.filter(name=>!kit||kit[name]===undefined);
    if(missing.length)throw new Error('Event-log workspace helpers missing: '+missing.join(', '));
    ({el,button,show,field,table,state,input,api,select,getJSON,logPath,pct,setOptions,downloadBlob,download,exportButtons,section,graphContract,duration,flatteningSummary,caseInspector,attributeChangeSummary}=kit);
    return sections;
  }
  const OBJECT_RULE_TEMPLATES=[['event_cardinality','Each A event involves a number of T objects'],['object_cardinality','Each T object is related to a number of U objects'],['synchronization','A of a T comes after B of every related U'],['supplied_object_cardinality','Supplied assertions: distinct direct U neighbors of each T']];
  // Builds one object-centric rule from form values; throws a readable error.
  function objectRule(values){
    const rule={template:values.template,object_type:values.objectType};
    if(!rule.object_type)throw new Error('Choose object type T.');
    const counts=()=>{
      const min=values.min===''?0:Number(values.min),max=values.max===''?null:Number(values.max);
      if(!Number.isInteger(min)||min<0||(max!==null&&(!Number.isInteger(max)||max<min)))throw new Error('Enter whole numbers with the maximum at least the minimum.');
      if(min===0&&max===null)throw new Error('Set a minimum above 0 or a maximum.');
      rule.min=min;if(max!==null)rule.max=max;
    };
    if(values.template==='event_cardinality'){if(!values.activity)throw new Error('Choose activity A.');rule.activity=values.activity;counts();return rule;}
    if(!values.relatedType)throw new Error('Choose the related object type U.');rule.related_type=values.relatedType;
    if(values.template==='object_cardinality'){if(values.via)rule.via_activity=values.via;counts();return rule;}
    if(values.template==='supplied_object_cardinality'){
      rule.direction=values.direction||'outgoing';
      if(!['outgoing','incoming','both'].includes(rule.direction))throw new Error('Choose incoming, outgoing or both directions.');
      if(!rule.object_type.trim()||!rule.related_type.trim())throw new Error('Choose literal object types T and U.');
      if(values.exactQualifier){
        const q=values.qualifier;
        if(typeof q!=='string'||Array.from(q).length>80||/[\u0000-\u001f\u007f-\u009f\ufffe\uffff]/.test(q)||Array.from(q).some(c=>c.codePointAt(0)>=0xd800&&c.codePointAt(0)<=0xdfff))throw new Error('Use a literal relationship label of at most 80 characters without control characters.');
        rule.qualifier=q;
      }
      counts();if(rule.min>1e6||rule.max>1e6)throw new Error('Use neighbor bounds from 0 to 1,000,000.');return rule;
    }
    if(!values.activity||!values.required)throw new Error('Choose activities A and B.');
    if(values.activity===values.required&&rule.object_type===rule.related_type)throw new Error('Choose a different activity B or object type U.');
    rule.activity=values.activity;rule.required_activity=values.required;return rule;
  }

  function objectRuleSection(graph){
    const box=el('div');box.id='owgObjectRules';
    box.append(el('h4','Object rules'),el('div','Check object relations over the whole retained log; the main case filter does not select these graph assertions. Existing rules relate objects through shared events. The separate supplied-assertion rule checks direct graph shape, including objects with no events; it does not infer temporal validity, synchronization or case membership. Results describe retained links, not verified business compliance or source completeness.','muted'));
    const typeLabel=value=>value.trim()===value?value:JSON.stringify(value);
    const allTypes=(state.objectTypes||[]).map(t=>[t.object_type,typeLabel(t.object_type)]);
    const types=allTypes.length?allTypes:(graph.object_types||[]).map(t=>[t.object_type,typeLabel(t.object_type)]);
    const acts=[...new Set((graph.object_types||[]).flatMap(t=>t.activities.map(a=>a.activity)))].slice(0,500).map(a=>[a,a]);
    const template=select('owgObjectRuleTemplate',OBJECT_RULE_TEMPLATES);
    const activity=select('owgObjectRuleActivity',acts),objectType=select('owgObjectRuleType',types),relatedType=select('owgObjectRuleRelated',types);
    // Preserve the graph's primary type as the default even when the full retained list includes eventless types.
    const primary=graph.object_types?.[0]?.object_type;
    if(types.some(([value])=>value===primary))objectType.value=primary;
    const related=types.find(([value])=>value!==objectType.value);
    if(related)relatedType.value=related[0];
    const required=select('owgObjectRuleRequired',acts),via=select('owgObjectRuleVia',[['','Any shared event'],...acts]);
    const direction=select('owgObjectRuleDirection',[['outgoing','Outgoing supplied assertions'],['incoming','Incoming supplied assertions'],['both','Incoming and outgoing supplied assertions']]);
    const exact=input('owgObjectRuleExactQualifier','checkbox'),qualifier=input('owgObjectRuleQualifier','text','Exact relationship label');qualifier.maxLength=160;
    const min=input('owgObjectRuleMin','number');min.min='0';min.step='1';const max=input('owgObjectRuleMax','number');max.min='0';max.step='1';
    const add=button('Add object rule','secondary');add.id='owgObjectRuleAdd';
    const run=button('Check object rules');run.id='owgObjectRuleRun';run.disabled=true;
    const otherLogs=state.logs.filter(l=>l.log_id!==state.logId&&(l.object_relationships||['ocel','ocelxml'].includes(l.source_format)));
    const compareLog=select('owgObjectRuleCompareLog',[['','Choose a retained object log'],...otherLogs.map(l=>[l.log_id,l.name+' · '+Number(l.events).toLocaleString()+' events'])]);
    const compare=button('Compare object rules','secondary');compare.id='owgObjectRuleCompare';
    const checkRow=el('div',null,'row');checkRow.style.alignItems='end';checkRow.append(run);
    if(otherLogs.length)checkRow.append(field('Object rule comparison log',compareLog),compare);
    const f={activity:field('Activity A',activity),related:field('Related type U',relatedType),required:field('Activity B',required),via:field('Related through',via),direction:field('Supplied assertion direction',direction),exact:field('Match exact supplied qualifier',exact),qualifier:field('Supplied qualifier (empty is a valid exact label)',qualifier),min:field('At least',min),max:field('At most',max)};
    const exactActivity=input('owgObjectRuleExactActivity','text','Exact stored activity A (optional)');
    const exactRequired=input('owgObjectRuleExactRequired','text','Exact stored activity B (optional)');
    const exactVia=input('owgObjectRuleExactVia','text','Exact stored linking activity (optional)');
    for(const [picker,entry] of [[activity,exactActivity],[required,exactRequired],[via,exactVia]]){
      entry.maxLength=400;picker.addEventListener('change',()=>{entry.value='';});
    }
    f.activity.append(field('Exact activity A',exactActivity));
    f.required.append(field('Exact activity B',exactRequired));
    f.via.append(field('Exact linking activity',exactVia));
    box.appendChild(el('div','Object type choices include all retained types, including types with no events. Activity suggestions are limited to the displayed object graph. Exact entries override them and use stored event labels, before any activity mapping or hidden-activity filter.','muted'));
    if((graph.object_types||[]).length<2&&(allTypes.length>1||graph.log&&(graph.log.object_relationships||['ocel','ocelxml'].includes(graph.log.source_format))))template.value='supplied_object_cardinality';
    const sync=()=>{
      const t=template.value,supplied=t==='supplied_object_cardinality';
      show(f.activity,!['object_cardinality','supplied_object_cardinality'].includes(t));show(f.related,t!=='event_cardinality');show(f.required,t==='synchronization');show(f.via,t==='object_cardinality');
      for(const key of ['direction','exact','qualifier'])show(f[key],supplied);
      show(f.min,t!=='synchronization');show(f.max,t!=='synchronization');
    };
    template.onchange=sync;sync();
    const row=el('div',null,'row');row.style.alignItems='end';row.append(field('Rule',template),field('Object type T',objectType),...Object.values(f),add);
    const pending=el('div');pending.id='owgObjectRuleList';
    const savedPick=select('owgObjectRuleSaved',[]);
    const savedName=input('owgObjectRuleSavedName','text');savedName.maxLength=120;
    const loadSet=button('Load rule set','secondary');loadSet.id='owgObjectRuleLoadSet';
    const saveSet=button('Save as new rule set','secondary');saveSet.id='owgObjectRuleSaveSet';
    const updateSet=button('Update loaded rule set','secondary');updateSet.id='owgObjectRuleUpdateSet';
    const deleteSet=button('Delete rule set','secondary');deleteSet.id='owgObjectRuleDeleteSet';
    const savedRow=el('div',null,'row');savedRow.style.alignItems='end';
    savedRow.append(field('Saved rule sets',savedPick),loadSet,deleteSet,field('Rule set name',savedName),saveSet,updateSet);
    const savedStatus=el('div',null,'muted');savedStatus.id='owgObjectRuleSavedStatus';savedStatus.setAttribute('role','status');
    const message=el('div',null,'muted');message.id='owgObjectRuleStatus';message.setAttribute('role','status');
    const out=el('div');out.id='owgObjectRuleResults';
    const review=el('div');review.id='owgObjectRuleViolations';
    const history=el('div');history.id='owgObjectRuleObjectHistory';
    box.append(row,pending,savedRow,savedStatus,checkRow,message,out,review,history);
    const rules=[],generation=state.generation,logId=state.logId;let requestVersion=0,last=null,lastComparison=null,busy=false,comparing=false;
    const current=turn=>generation===state.generation&&box.isConnected&&turn===requestVersion;
    const logBase=id=>'/v1/event-logs/'+encodeURIComponent(id);
    const base=logBase(logId);
    const post=async(path,spec,id=logId)=>(await api(logBase(id)+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(spec)})).json();
    const number=n=>Number(n).toLocaleString();
    const unit={events:'events',objects:'objects',event_object_pairs:'event–object pairs'};
    const unknown=res=>res.unknown_reason==='analysis_memory_limit'?'Unknown within available analysis memory':'Unknown within the disclosed relation work budget';
    const utc=timestamp=>timestamp?.replace('T',' ').replace('Z',' UTC')||'—';
    let reviewTurn=0,historyTurn=0;
    const clearHistory=()=>{++historyTurn;history.replaceChildren();};
    const clearReview=()=>{++reviewTurn;review.replaceChildren();clearHistory();};
    function showHistory(valid,object,type,evidenceLogId){
      const ticket=++historyTurn,active=()=>valid()&&ticket===historyTurn;
      const title=el('h4','Event history for '+object);title.tabIndex=-1;
      const status=el('div');status.setAttribute('role','status');
      const rows=el('div'),more=button('More events','secondary');
      history.replaceChildren(title,status,rows,more);title.focus();
      let offset=0,shown=0;
      async function load(){
        more.disabled=true;status.textContent='Loading events…';
        try{
          const r=await post('/case-events/query?case_type='+encodeURIComponent(type),{case_id:object,offset,limit:50},evidenceLogId);
          if(!active())return;
          offset=r.next_offset;shown+=r.events.length;
          status.textContent='Showing '+number(shown)+' of '+number(r.total_events)+' events.';
          rows.appendChild(table(['Activity','Timestamp (UTC)','Event'],r.events.map(e=>[e.activity,utc(e.timestamp),e.event_id])));
          show(more,offset!==null);
        }catch(error){if(active())status.textContent=error.message;}
        finally{if(active())more.disabled=offset===null;}
      }
      more.onclick=load;load();
    }
    function inspect(turn,report,result,side){
      const ticket=++reviewTurn,valid=()=>current(turn)&&ticket===reviewTurn;
      const evidenceLogId=report.log.log_id;
      const title=el('h4',result.description);title.tabIndex=-1;
      const status=el('div');status.setAttribute('role','status');
      const rows=el('div'),nav=el('div',null,'row'),previous=button('Previous page','secondary'),next=button('Next page','secondary');
      const download=button('Download all violations (CSV)','secondary');download.id='owgObjectRuleViolationsCsv';download.disabled=true;
      const downloadStatus=el('div',null,'muted');downloadStatus.setAttribute('role','status');
      nav.append(previous,next,download);review.replaceChildren(title,status,rows,nav,
        el('div','The review CSV includes event and object keys. Formula-like cells are escaped for spreadsheets.','muted'),downloadStatus);title.focus();
      if(side)title.after(el('div',side+' log · '+report.log.name,'muted'));
      const spec={rule:result.rule,expected_revision:report.log_revision};
      if(result.relationship_basis){
        const basis=report.supplied_relationship_basis;
        spec.expected_graph={relationships_sha256:basis.relationships_sha256,object_index_sha256:basis.object_index_sha256};
      }
      const event=result.unit!=='objects',object=result.unit!=='events';
      const headers=[...(event?['Event','Timestamp (UTC)']:[]),...(object?['Object']:[]),'Finding',...(object?['Evidence']:[])];
      const cursors=[null];let index=0,following=null,available=false,exporting=false;
      async function load(page){
        clearHistory();previous.disabled=next.disabled=download.disabled=true;available=false;rows.inert=true;status.textContent='Loading violations…';
        try{
          const r=await post('/object-constraints/violations',{...spec,...(cursors[page]!==null?{after:cursors[page]}:{})},evidenceLogId);
          if(!valid())return;
          if(!r.complete){
            following=null;rows.replaceChildren();status.textContent=r.unknown_reason==='analysis_memory_limit'?
              'Unknown within available analysis memory.':'Unknown within the disclosed relation work budget.';
            return;
          }
          index=page;following=r.next_after;available=r.total>0;
          status.textContent=number(r.total)+(r.total===1?' violation.':' violations.')+' Showing '+number(r.violations.length)+' on this page.';
          rows.replaceChildren(r.violations.length?table(headers,r.violations.map(v=>{
            let evidence='No retained events';
            if(v.has_events){
              evidence=button('Open event history','secondary');evidence.setAttribute('aria-label','Open event history for '+v.object_id);
              evidence.onclick=()=>showHistory(valid,v.object_id,result.rule.object_type,evidenceLogId);
            }
            return [...(event?[v.event_id,utc(v.timestamp)]:[]),...(object?[v.object_id]:[]),v.detail,...(object?[evidence]:[])];
          })):el('div','No matching violations.','muted'));
        }catch(error){if(valid())status.textContent=error.message;}
        finally{if(valid()){rows.inert=false;previous.disabled=index===0;next.disabled=following===null;download.disabled=!available||exporting;}}
      }
      download.onclick=async()=>{
        if(!valid()||!available||exporting)return;
        exporting=true;download.disabled=true;downloadStatus.textContent='Preparing the complete violation worklist…';
        try{
          const response=await api(logBase(evidenceLogId)+'/object-constraints/violations/export',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(spec)});
          const blob=await response.blob();if(!valid())return;
          downloadBlob(blob,evidenceLogId+'-object-rule-violations.review.csv');
          downloadStatus.textContent='Downloaded '+(response.headers.get('X-OWG-Rows')||'the matching')+' violations.';
        }catch(error){if(valid())downloadStatus.textContent=error.message;}
        finally{if(valid()){exporting=false;download.disabled=!available;}}
      };
      previous.onclick=()=>load(index-1);
      next.onclick=()=>{cursors[index+1]=following;load(index+1);};
      load(0);
    }
    const savedCurrent=()=>generation===state.generation&&box.isConnected;
    const savedBase=base+'/object-rule-sets';
    const templateFormat='openworkgraph.object-rule-set.v1';
    const transfer=document.createElement('details');transfer.id='owgObjectRuleTransfer';
    const transferStatus=el('p',null,'muted');transferStatus.setAttribute('role','status');
    const transferChecks=el('div');
    const templateFile=input('owgObjectRuleTemplateFile','file');templateFile.accept='.json,application/json';
    const previewFile=button('Preview rule set file','secondary');previewFile.id='owgObjectRulePreviewTemplate';previewFile.disabled=true;
    const applyFile=button('Load previewed object rules','secondary');applyFile.id='owgObjectRuleApplyTemplate';applyFile.disabled=true;
    const downloadDraft=button('Download object rule definitions','secondary');downloadDraft.id='owgObjectRuleDownloadTemplate';
    transfer.append(el('summary','Transfer object rule definitions'),field('Object rule set JSON',templateFile),
      previewFile,applyFile,downloadDraft,transferStatus,transferChecks);
    savedStatus.after(transfer);
    let sets=[],loaded=null,savedBusy=false,templateTurn=0,previewed=null;
    function syncSaved(){
      const selected=sets.find(entry=>entry.set_id===savedPick.value);
      savedPick.disabled=savedBusy||!sets.length;
      loadSet.disabled=deleteSet.disabled=savedBusy||!selected;
      const canSave=!savedBusy&&rules.length>0&&Boolean(savedName.value.trim());
      saveSet.disabled=downloadDraft.disabled=!canSave;
      updateSet.disabled=!canSave||!loaded||!selected||loaded.set_id!==selected.set_id;
      applyFile.disabled=savedBusy||!previewed;
    }
    function clearTemplate(){
      templateTurn++;previewed=null;applyFile.disabled=true;
      transferStatus.textContent='';transferChecks.replaceChildren();
      previewFile.disabled=!templateFile.files?.length;
    }
    templateFile.onchange=clearTemplate;
    previewFile.onclick=async()=>{
      clearTemplate();
      const file=templateFile.files?.[0],ticket=templateTurn;
      if(!file)return;
      if(file.size>128*1024){transferStatus.textContent='Choose a JSON file of at most 128 KiB.';return;}
      const active=()=>savedCurrent()&&ticket===templateTurn;
      previewFile.disabled=true;transferStatus.textContent='Checking labels in this log…';
      try{
        const result=await(await api(savedBase+'/template/preview',{
          method:'POST',headers:{'Content-Type':'application/json'},body:file
        })).json();
        if(!active())return;
        previewed=result.definition;
        const labels=values=>values.length?values.map(value=>JSON.stringify(value)).join(', '):'—';
        transferChecks.append(table(['Rule','Missing object types','Missing activities','Missing qualifiers'],
          result.label_checks.map(check=>[check.description,labels(check.missing_object_types),
            labels(check.missing_activities),labels(check.missing_qualifiers)])));
        transferStatus.textContent=result.definition.name+' · '+result.definition.rules.length+
          ' rules. Review the labels, then load the definitions into the editor.';
        syncSaved();
      }catch(error){if(active())transferStatus.textContent=error.message;}
      finally{if(active())previewFile.disabled=false;}
    };
    applyFile.onclick=()=>{
      if(!previewed)return;
      const definition=previewed;
      loaded=null;savedPick.value='';savedName.value=definition.name;
      rules.splice(0,rules.length,...definition.rules);
      templateFile.value='';clearTemplate();drawPending();
      transferStatus.textContent='Loaded into the editor. Save as a new rule set to keep it with this log.';
    };
    downloadDraft.onclick=()=>download('owg-object-rules.json',JSON.stringify({
      format:templateFormat,definition:{name:savedName.value.trim(),rules}
    },null,2),'application/json');
    async function refreshSaved(preferred=savedPick.value){
      const data=await getJSON(savedBase);
      if(!savedCurrent())return;
      sets=data.sets;
      setOptions(savedPick,[['','Choose a saved rule set'],...sets.map(s=>[s.set_id,s.name+' ('+s.rule_count+' '+(s.rule_count===1?'rule':'rules')+')'])]);
      if(sets.some(s=>s.set_id===preferred))savedPick.value=preferred;
      syncSaved();
    }
    async function manageSaved(action){
      savedBusy=true;syncSaved();
      try{await action();}
      catch(error){if(savedCurrent())savedStatus.textContent=error.message;}
      finally{if(savedCurrent()){savedBusy=false;syncSaved();}}
    }
    const sendSaved=async(url,method,spec)=>(await api(url,{method,headers:{'Content-Type':'application/json'},body:JSON.stringify(spec)})).json();
    loadSet.onclick=()=>manageSaved(async()=>{
      const key=savedPick.value,turn=requestVersion;
      const r=await getJSON(savedBase+'/'+encodeURIComponent(key));
      if(!savedCurrent())return;
      if(turn!==requestVersion){savedStatus.textContent='The rule editor changed while this set was loading. Load it again to replace the draft.';return;}
      loaded=r;savedName.value=r.name;rules.splice(0,rules.length,...r.rules);drawPending();
      savedStatus.textContent='Loaded '+r.name+'.';
    });
    function storeSaved(existing){
      return manageSaved(async()=>{
        const spec={name:savedName.value.trim(),rules};
        const url=existing?savedBase+'/'+encodeURIComponent(loaded.set_id):savedBase;
        if(existing)spec.expected_revision=loaded.revision;
        const r=await sendSaved(url,existing?'PUT':'POST',spec);
        if(!savedCurrent())return;
        loaded=r;
        savedStatus.textContent=(existing?'Updated ':'Saved ')+r.name+'.';
        await refreshSaved(r.set_id);
      });
    }
    saveSet.onclick=()=>storeSaved(false);updateSet.onclick=()=>storeSaved(true);
    deleteSet.onclick=()=>{
      const selected=sets.find(entry=>entry.set_id===savedPick.value);
      if(!selected||!window.confirm('Delete saved rule set “'+selected.name+'”?'))return;
      manageSaved(async()=>{
        await api(savedBase+'/'+encodeURIComponent(selected.set_id)+'?expected_revision='+selected.revision,{method:'DELETE'});
        if(!savedCurrent())return;
        if(loaded?.set_id===selected.set_id)loaded=null;
        savedStatus.textContent='Deleted '+selected.name+'.';
        await refreshSaved('');
      });
    };
    savedPick.onchange=syncSaved;savedName.oninput=syncSaved;
    const exports=exportButtons('owgObjectRuleExport',()=>last,r=>[
      ['Rule','Complete','Units','Activated','Violating retained shape','Satisfied retained shape','Relationship digest','Object ID/type digest','Append revision','Basis','Independently verified','Source completeness','Relationship validity','Business compliance','Execution authorized'],
      ...r.results.map(res=>[res.description,res.complete,res.units??'',res.activated??'',res.violating??'',res.satisfied??'',res.relationship_basis?r.supplied_relationship_basis?.relationships_sha256||'':'',res.relationship_basis?r.supplied_relationship_basis?.object_index_sha256||'':'',res.relationship_basis?r.supplied_relationship_basis?.revision??'':'',res.relationship_basis||'recorded_event_links',false,res.source_completeness||'unknown',res.relationship_validity||'unknown',res.business_compliance||'unknown',false])]);
    show(exports.node,false);box.append(exports.node);
    const recordedExports=exportButtons('owgObjectRuleRecordedExport',()=>last,r=>[
      ['template','activity','required_activity','via_activity','object_type','related_type','direction','qualifier_present','qualifier','min','max','complete','unknown_reason','unit','units','activated','violating','satisfied','violation_rate','activity_in_log','required_activity_in_log','object_type_in_log','related_type_in_log','basis','relationship_digest','object_index_digest','log_id','log_name','log_revision'],
      ...r.results.map(res=>[res.rule.template,res.rule.activity??'',res.rule.required_activity??'',res.rule.via_activity??'',
        res.rule.object_type,res.rule.related_type??'',res.rule.direction??'',Object.hasOwn(res.rule,'qualifier'),res.rule.qualifier??'',res.rule.min??'',res.rule.max??'',res.complete,res.unknown_reason??'',res.unit,
        res.units??'',res.activated??'',res.violating??'',res.satisfied??'',res.violation_rate??'',res.activity_in_log??'',
        res.required_activity_in_log??'',res.object_type_in_log??'',res.related_type_in_log??'',res.relationship_basis||'recorded_event_links',
        res.relationship_basis?r.supplied_relationship_basis?.relationships_sha256||'':'',res.relationship_basis?r.supplied_relationship_basis?.object_index_sha256||'':'',
        r.log.log_id,r.log.name,r.log_revision])]);
    const recordedButtons=recordedExports.node.querySelectorAll('button');
    recordedButtons[0].textContent='Download object rules JSON';recordedButtons[1].textContent='Download object rules CSV';
    show(recordedExports.node,false);box.append(recordedExports.node);
    const comparisonExports=exportButtons('owgObjectRuleComparison',()=>lastComparison,r=>[
      ['Rule','Side','Log','Log ID','Append revision','Complete','Unknown reason','Unit','Activated','Violating','Violation rate','Rate change (percentage points)','Relationship digest','Object ID/type digest'],
      ...r.baseline.results.flatMap((_,i)=>[['Baseline',r.baseline],['Comparison',r.comparison]].map(([side,report])=>{
        const result=report.results[i],change=r.violation_rate_changes[i],basis=report.supplied_relationship_basis;
        return [result.description,side,report.log.name,report.log.log_id,report.log_revision,result.complete,result.unknown_reason??'',result.unit,
          result.activated??'',result.violating??'',result.violation_rate??'',side==='Comparison'&&change!==null?change*100:'',
          result.relationship_basis?basis.relationships_sha256:'',result.relationship_basis?basis.object_index_sha256:''];
      }))]);
    show(comparisonExports.node,false);box.append(comparisonExports.node);
    const counts=r=>r.max===undefined?'at least '+r.min:r.min===r.max?'exactly '+r.min:r.min+'–'+r.max;
    const label=r=>r.template==='supplied_object_cardinality'?'supplied assertions: each '+typeLabel(r.object_type)+' has '+counts(r)+' distinct '+typeLabel(r.related_type)+' neighbors ('+r.direction+(r.qualifier!==undefined?', exact qualifier '+JSON.stringify(r.qualifier):', all qualifiers')+')':({event_cardinality:'each '+r.activity+' involves '+counts(r)+' '+r.object_type,object_cardinality:'each '+r.object_type+' is related to '+counts(r)+' '+r.related_type+(r.via_activity?' through '+r.via_activity:''),synchronization:r.activity+' events of '+r.object_type+' objects come after '+r.required_activity+' of every related '+r.related_type}[r.template]);
    function syncChecks(){
      run.disabled=busy||!rules.length;
      compare.disabled=run.disabled||!compareLog.value;
    }
    function resetResults(){
      requestVersion++;last=lastComparison=null;message.textContent='';out.replaceChildren();clearReview();
      for(const group of [exports,recordedExports,comparisonExports]){group.enable(false);show(group.node,false);}
    }
    function drawPending(){
      resetResults();busy=comparing=false;
      pending.replaceChildren(rules.length?table(['Rule',''],rules.map((r,i)=>{const del=button('Remove','secondary');del.setAttribute('aria-label','Remove object rule '+label(r));del.onclick=()=>{rules.splice(i,1);drawPending();};return [label(r),del];})):el('div','No object rules added yet.','muted'));
      syncChecks();
      syncSaved();
    }
    compareLog.onchange=()=>{
      if(comparing){resetResults();busy=comparing=false;message.textContent='';}
      syncChecks();
    };
    drawPending();
    manageSaved(()=>refreshSaved());
    add.onclick=()=>{try{
      if(rules.length>=20)throw new Error('Check at most 20 object rules at once.');
      const chosen=(entry,picker)=>{const value=entry.value||picker.value;if(value&&Array.from(value).length>200)throw new Error('Activity labels must have at most 200 characters.');return value;};
      const t=template.value;
      const a=['event_cardinality','synchronization'].includes(t)?chosen(exactActivity,activity):'';
      const b=t==='synchronization'?chosen(exactRequired,required):'';
      const link=t==='object_cardinality'?chosen(exactVia,via):'';
      rules.push(objectRule({template:t,activity:a,objectType:objectType.value,relatedType:relatedType.value,required:b,via:link,min:min.value,max:max.value,direction:direction.value,exactQualifier:exact.checked,qualifier:qualifier.value}));
      message.textContent='';drawPending();
    }catch(error){message.textContent=error.message;}};
    run.onclick=async()=>{
      resetResults();busy=true;comparing=false;syncChecks();message.textContent='Checking object rules…';
      const turn=requestVersion;
      try{
        const r=await post('/object-constraints',{rules});
        if(!current(turn))return;
        const examples=res=>{
          const exact=Array.isArray(res.violating_examples_exact)?res.violating_examples_exact:null;
          const shown=(exact||res.violating_examples).slice(0,5),text=shown.map(e=>{
            const unit=exact?[e.event_id!==null?'event '+JSON.stringify(e.event_id):'',e.object_id!==null?'object '+JSON.stringify(e.object_id):''].filter(Boolean).join(' · '):e.unit;
            return unit+' ('+e.detail+')';
          }).join(', ');
          return text+(res.violating>shown.length?'; showing '+shown.length+' of '+res.violating+' retained violations':'');
        };
        const rows=r.results.map(res=>{
          const absent=[['activity_in_log',res.rule.activity??res.rule.via_activity,'activity'],
            ['required_activity_in_log',res.rule.required_activity,'required activity'],
            ['object_type_in_log',res.rule.object_type,'object type'],['related_type_in_log',res.rule.related_type,'related object type']]
            .filter(([key])=>res[key]===false).map(([,value,name])=>name+' '+JSON.stringify(value));
          const description=el('div');description.appendChild(el('div',res.description));
          if(absent.length)description.appendChild(el('div','Absent from this log · '+absent.join(', '),'muted'));
          else if(res.complete&&res.activated===0)description.appendChild(el('div','No activated units; this does not establish compliance.','muted'));
          const open=button('Inspect violations','secondary');open.setAttribute('aria-label','Inspect violations for '+res.description);
          open.onclick=()=>inspect(turn,r,res);
          return res.complete?[description,Number(res.activated).toLocaleString()+' '+unit[res.unit],Number(res.violating).toLocaleString(),
          res.violation_rate===null?'—':pct(res.violation_rate)+(res.violation_rate_ci95?' ['+pct(res.violation_rate_ci95[0])+', '+pct(res.violation_rate_ci95[1])+']':' (retained set)'),
          examples(res),res.violating?open:'']:[description,'—',unknown(res),'—','',''];
        });
        out.replaceChildren(el('div',r.rules_with_violations+' of '+r.results.length+' object rules have violations.','muted'),
          table(['Rule','Applies to','Violating','Violation rate (95% CI)','Examples','Evidence'],rows),el('div',r.interpretation,'muted'));
        last=r;
        if(r.results.some(result=>result.rule.template!=='supplied_object_cardinality')){
          show(recordedExports.node,true);recordedExports.enable(true);
          out.appendChild(el('p','Object-rule JSON includes up to 50 violation example identifiers per rule; CSV contains rule labels and aggregate counts.','muted'));
        }
        if(r.supplied_relationship_basis){
          const basis=r.supplied_relationship_basis;show(exports.node,true);exports.enable(true);
          out.append(el('p','Supplied retained graph: '+basis.retained_relationships+' assertions; digest '+basis.relationships_sha256+'; object ID/type digest '+basis.object_index_sha256+'; append revision '+basis.revision+'. This pins the retained assertion set and object population, not source completeness or verified business compliance.','muted'));
        }
      }catch(error){if(current(turn))out.replaceChildren(el('div',error.message,'muted'));}
      finally{if(current(turn)){busy=false;syncChecks();message.textContent='';}}
    };
    compare.onclick=async()=>{
      const other_log_id=compareLog.value;
      resetResults();busy=comparing=true;syncChecks();message.textContent='Comparing object rules…';
      const turn=requestVersion;
      try{
        const data=await post('/object-constraints/compare',{rules,other_log_id});
        if(!current(turn))return;
        const {baseline,comparison,violation_rate_changes}=data;
        function sideResult(side,report,result){
          if(!result.complete)return unknown(result);
          const cell=el('div');
          cell.append(el('div',result.activated?number(result.violating)+' of '+number(result.activated)+' activated '+unit[result.unit]+' violate ('+pct(result.violation_rate)+')':'0 activated '+unit[result.unit]));
          const absent=[['activity','activity'],['object_type','object type'],['related_type','related type'],['required_activity','required activity']]
            .filter(([key])=>result[key+'_in_log']===false).map(([key,name])=>name+' '+JSON.stringify(key==='activity'?(result.rule.activity??result.rule.via_activity):result.rule[key]));
          if(absent.length)cell.append(el('div','Absent from this log · '+absent.join(', '),'muted'));
          if(result.violating){
            const open=button('Inspect violations','secondary');
            open.setAttribute('aria-label','Inspect '+side.toLowerCase()+' violations for '+result.description);
            open.onclick=()=>inspect(turn,report,result,side);cell.append(open);
          }
          return cell;
        }
        const title=(side,r)=>side+' · '+r.log.name+' (revision '+number(r.log_revision)+')';
        const rows=baseline.results.map((result,i)=>{
          const change=violation_rate_changes[i];
          const points=change===null?null:Number((change*100).toFixed(1));
          return [result.description,sideResult('Baseline',baseline,result),sideResult('Comparison',comparison,comparison.results[i]),
            points===null?'Unavailable':(points>0?'+':'')+points.toFixed(1)+' pp'];
        });
        out.replaceChildren(table(['Rule',title('Baseline',baseline),title('Comparison',comparison),'Rate change'],rows),
          el('div','Rate change is comparison minus baseline in percentage points. It requires activated units and complete results on both sides. Object rules describe recorded links across each whole log.','muted'));
        lastComparison=data;show(comparisonExports.node,true);comparisonExports.enable(true);
      }catch(error){if(current(turn))out.replaceChildren(el('div',error.message,'muted'));}
      finally{if(current(turn)){busy=false;syncChecks();message.textContent='';}}
    };
    return box;
  }

  // Discovered or edited object-centric model: arcs as Single/Variable/Removed choices.
  const ARC_CHOICES=[['single','Exactly one'],['variable','One or more'],['remove','Not involved']];
  const OBJECT_MODEL_FILE_LIMIT=256*1024;
  function objectModelArcs(arcs,choices){
    return arcs.map((a,i)=>[a,choices[i]??(a.variable?'variable':'single')]).filter(([,c])=>c!=='remove')
      .map(([a,c])=>({activity:a.activity,object_type:a.object_type,variable:c==='variable'}));
  }
  const OBJECT_ARC_ISSUES={missing_object:'No object of the type',several_objects_on_single_arc:'Several objects where one is expected',type_without_arc:'Type involved without an arc'};
  // Plain reading of an object-centric conformance result.
  function objectStateCheckSection(){
    const box=el('div');box.id='owgObjectStateCheck';
    box.append(el('h4','Event-time object state check'),el('p','Check recorded object attribute values at each event of an exact stored activity. This uses the retained object log and optional UTC date window, not the case filter or activity mappings. Value lookup searches retained history for the selected type, including values from other times. Missing, future-only and conflicting values are unknown; recorded values do not verify policy compliance or business state.','muted'));
    const activity=input('owgObjectStateActivity','text','Exact stored activity');activity.maxLength=400;
    const types=(state.objectTypes||[]).map(t=>[t.object_type,t.object_type.trim()===t.object_type?t.object_type:JSON.stringify(t.object_type)]);
    const objectType=select('owgObjectStateType',types);if(state.caseType&&types.some(([value])=>value===state.caseType))objectType.value=state.caseType;
    const attribute=input('owgObjectStateAttribute','text','Exact attribute name');attribute.maxLength=400;
    const operator=select('owgObjectStateOperator',[['eq','Equals'],['ne','Does not equal']]);
    const value=el('textarea');value.id='owgObjectStateValue';value.rows=2;value.placeholder='Exact recorded value';value.maxLength=8192;
    const valueNote=el('p','The selected value contains carriage returns. Its exact stored text is preserved until you edit it.','muted');show(valueNote,false);
    let preservedValue=null;
    const rememberValue=raw=>{preservedValue={raw,display:value.value};show(valueNote,raw!==value.value);};
    value.addEventListener('input',()=>{preservedValue=null;show(valueNote,false);});
    const quantifier=select('owgObjectStateQuantifier',[['all','All linked objects'],['any','Any linked object']]);
    const exact=input('owgObjectStateExactQualifier','checkbox'),qualifier=input('owgObjectStateQualifier','text','Exact qualifier');qualifier.maxLength=160;
    const qualifierField=field('Qualifier (empty is a valid exact label)',qualifier);show(qualifierField,false);
    function labelLookup(kind,target,subject,maxLength){
      const wrap=document.createElement('details');wrap.id='owgObjectStateLookup-'+kind;
      const find=button('Find '+subject,'secondary'),more=button('More matches','secondary'),use=button('Use selected '+subject,'secondary');
      more.setAttribute('aria-label','More '+subject+' matches');
      const choices=select('owgObjectStateLookupChoice-'+kind,[]),choiceField=field('Matching '+subject+' labels',choices);
      const status=el('div',null,'muted');status.setAttribute('role','status');
      wrap.append(el('summary','Find '+subject),find,choiceField,use,more,status);
      show(choiceField,false);show(use,false);show(more,false);
      let lookupTurn=0,nextAfter=null,lookupRevision=null,items=[],checkable=[];
      const reset=()=>{++lookupTurn;nextAfter=null;lookupRevision=null;items=[];checkable=[];choices.replaceChildren();find.disabled=more.disabled=use.disabled=false;show(choiceField,false);show(use,false);show(more,false);status.textContent='';};
      const active=t=>box.isConnected&&generation===state.generation&&logId===state.logId&&t===lookupTurn;
      const updateUse=()=>{use.disabled=choices.selectedIndex<0||!checkable[Number(choices.value)];};
      choices.onchange=updateUse;
      async function load(after){
        const text=target.value,type=objectType.value,name=attribute.value;
        if(Array.from(text).length>maxLength){status.textContent='Search text is too long for this lookup.';return;}
        if(kind!=='activity'&&!type){status.textContent='Choose an object type first.';return;}
        if(kind==='value'&&!name.trim()){status.textContent='Enter an exact attribute name first.';return;}
        const ticket=++lookupTurn;find.disabled=more.disabled=use.disabled=true;status.textContent='Searching retained data…';
        const payload={kind,search:text,...(kind!=='activity'?{object_type:type}:{}),...(kind==='value'?{attribute:name}:{}),
          ...(after!==null?{after,expected_revision:lookupRevision}:{})};
        try{
          const response=await (await api(base+'/labels',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)})).json();
          if(!active(ticket)||target.value!==text||(kind!=='activity'&&objectType.value!==type)||(kind==='value'&&attribute.value!==name))return;
          items=response.labels;checkable=response.checkable;lookupRevision=response.revision;nextAfter=response.next_after;
          setOptions(choices,items.map((label,index)=>[String(index),JSON.stringify(label)]));
          [...choices.options].forEach((option,index)=>{option.disabled=!checkable[index];});
          if(choices.selectedIndex>=0&&!checkable[Number(choices.value)])choices.selectedIndex=[...choices.options].findIndex(option=>!option.disabled);
          show(choiceField,items.length>0);show(use,items.length>0);show(more,nextAfter!==null);
          status.textContent=items.length+(items.length===1?' match':' matches')+' on this page. Matching is case-sensitive and literal.'+(checkable.some(item=>!item)?' Some stored labels cannot be used in this check.':'');
          updateUse();
        }catch(error){if(active(ticket)){items=[];checkable=[];nextAfter=null;lookupRevision=null;choices.replaceChildren();show(choiceField,false);show(use,false);show(more,false);status.textContent=error.message;}}
        finally{if(active(ticket)){find.disabled=more.disabled=false;updateUse();}}
      }
      find.onclick=()=>{reset();load(null);};more.onclick=()=>{if(nextAfter!==null)load(nextAfter);};
      use.onclick=()=>{if(choices.selectedIndex<0)return;const index=Number(choices.value);if(!checkable[index])return;const selected=items[index];target.value=selected;target.dispatchEvent(new Event('input',{bubbles:true}));if(kind==='value')rememberValue(selected);target.focus();};
      target.addEventListener('input',reset);
      wrap.addEventListener('input',event=>event.stopPropagation());wrap.addEventListener('change',event=>event.stopPropagation());
      return {wrap,reset};
    }
    const activityLookup=labelLookup('activity',activity,'stored activities',200);
    const attributeLookup=labelLookup('attribute',attribute,'attributes',200);
    const valueLookup=labelLookup('value',value,'recorded values',500);
    const qualifierLookup=labelLookup('qualifier',qualifier,'link qualifiers',80);
    objectType.addEventListener('change',()=>{attributeLookup.reset();valueLookup.reset();qualifierLookup.reset();});
    attribute.addEventListener('input',valueLookup.reset);
    qualifierField.append(qualifierLookup.wrap);
    const fromDate=input('owgObjectStateFromDate','date'),untilDate=input('owgObjectStateUntilDate','date');
    const scopeEvent=input('owgObjectStateScopeEvent','text','Exact event ID');scopeEvent.maxLength=400;
    const scopeObject=input('owgObjectStateScopeObject','text','Exact object ID');scopeObject.maxLength=400;
    const eventLookup=(()=>{
      const wrap=document.createElement('details');wrap.id='owgObjectStateEventLookup';
      const find=button('Find event IDs','secondary'),more=button('More event IDs','secondary'),use=button('Use selected event ID','secondary');
      const choices=select('owgObjectStateEventLookupChoice',[]),choiceField=field('Matching event IDs',choices),status=el('div',null,'muted');status.setAttribute('role','status');
      wrap.append(el('summary','Find an event ID'),el('p','Search the selected stored activity and UTC date window. If an object ID is set, only events linked to that object are shown. Results are ordered by exact ID.','muted'),find,choiceField,use,more,status);
      show(choiceField,false);show(use,false);show(more,false);
      let lookupTurn=0,nextAfter=null,lookupRevision=null,items=[];
      const reset=()=>{++lookupTurn;nextAfter=null;lookupRevision=null;items=[];choices.replaceChildren();find.disabled=more.disabled=use.disabled=false;show(choiceField,false);show(use,false);show(more,false);status.textContent='';};
      const active=t=>box.isConnected&&generation===state.generation&&logId===state.logId&&t===lookupTurn;
      async function load(after){
        const text=scopeEvent.value,label=activity.value,from=fromDate.value,until=untilDate.value,objectId=scopeObject.value,type=objectType.value,qualified=exact.checked,linkQualifier=qualifier.value;
        if(!label.trim()||Array.from(label).length>200){status.textContent='Enter an exact stored activity first.';return;}
        if(Array.from(text).length>200){status.textContent='Event ID search is too long.';return;}
        if(objectId&&(!objectId.trim()||Array.from(objectId).length>200||!type)){status.textContent='Enter an exact object ID and choose its type.';return;}
        if(from&&until&&from>=until){status.textContent='The exclusive end date must be after the start date.';return;}
        const ticket=++lookupTurn;find.disabled=more.disabled=use.disabled=true;status.textContent='Searching retained events…';
        const payload={activity:label,search:text,...(from?{from_date:from}:{}),...(until?{until_date:until}:{}),...(objectId?{scope_object_id:objectId,object_type:type,...(qualified?{event_qualifier:linkQualifier}:{})}:{}),...(after!==null?{after,expected_revision:lookupRevision}:{})};
        try{
          const result=await (await api(base+'/events/search',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)})).json();
          if(!active(ticket)||scopeEvent.value!==text||activity.value!==label||fromDate.value!==from||untilDate.value!==until||scopeObject.value!==objectId||objectType.value!==type||exact.checked!==qualified||qualifier.value!==linkQualifier)return;
          items=result.events;lookupRevision=result.revision;nextAfter=result.next_after;
          setOptions(choices,items.map((item,index)=>[String(index),JSON.stringify(item.event_id)+' · '+item.at]));
          show(choiceField,items.length>0);show(use,items.length>0);show(more,nextAfter!==null);
          status.textContent=items.length+(items.length===1?' match':' matches')+' on this page. Matching is case-sensitive and literal.';use.disabled=choices.selectedIndex<0;
        }catch(error){if(active(ticket)){items=[];nextAfter=null;lookupRevision=null;choices.replaceChildren();show(choiceField,false);show(use,false);show(more,false);status.textContent=error.message;}}
        finally{if(active(ticket)){find.disabled=more.disabled=false;use.disabled=choices.selectedIndex<0;}}
      }
      find.onclick=()=>{reset();load(null);};more.onclick=()=>{if(nextAfter!==null)load(nextAfter);};
      use.onclick=()=>{if(choices.selectedIndex<0)return;const selected=items[Number(choices.value)];scopeEvent.value=selected.event_id;scopeEvent.dispatchEvent(new Event('input',{bubbles:true}));scopeEvent.focus();};
      scopeEvent.addEventListener('input',reset);scopeObject.addEventListener('input',reset);objectType.addEventListener('change',reset);exact.addEventListener('change',reset);qualifier.addEventListener('input',reset);activity.addEventListener('input',reset);fromDate.addEventListener('input',reset);fromDate.addEventListener('change',reset);untilDate.addEventListener('input',reset);untilDate.addEventListener('change',reset);
      wrap.addEventListener('input',event=>event.stopPropagation());wrap.addEventListener('change',event=>event.stopPropagation());
      return {wrap,reset};
    })();
    const objectLookup=(()=>{
      const wrap=document.createElement('details');wrap.id='owgObjectStateObjectLookup';
      const find=button('Find object IDs','secondary'),more=button('More object IDs','secondary'),use=button('Use selected object ID','secondary');
      const choices=select('owgObjectStateObjectLookupChoice',[]),choiceField=field('Matching object IDs',choices),status=el('div',null,'muted');status.setAttribute('role','status');
      wrap.append(el('summary','Find an object ID'),el('p','Only objects linked to the selected activity, date window, optional event ID and exact qualifier are shown. Results are ordered by exact ID.','muted'),find,choiceField,use,more,status);
      show(choiceField,false);show(use,false);show(more,false);
      let lookupTurn=0,nextAfter=null,lookupRevision=null,items=[];
      const reset=()=>{++lookupTurn;nextAfter=null;lookupRevision=null;items=[];choices.replaceChildren();find.disabled=more.disabled=use.disabled=false;show(choiceField,false);show(use,false);show(more,false);status.textContent='';};
      const active=t=>box.isConnected&&generation===state.generation&&logId===state.logId&&t===lookupTurn;
      async function load(after){
        const text=scopeObject.value,label=activity.value,type=objectType.value,from=fromDate.value,until=untilDate.value,eventId=scopeEvent.value,qualified=exact.checked,linkQualifier=qualifier.value;
        if(!label.trim()||Array.from(label).length>200||!type){status.textContent='Enter an exact stored activity and choose an object type first.';return;}
        if(Array.from(text).length>200){status.textContent='Object ID search is too long.';return;}
        if(eventId&&(!eventId.trim()||Array.from(eventId).length>200)){status.textContent='Enter an exact event ID of at most 200 characters.';return;}
        if(from&&until&&from>=until){status.textContent='The exclusive end date must be after the start date.';return;}
        const ticket=++lookupTurn;find.disabled=more.disabled=use.disabled=true;status.textContent='Searching linked objects…';
        const payload={activity:label,object_type:type,search:text,...(eventId?{scope_event_id:eventId}:{}),...(qualified?{event_qualifier:linkQualifier}:{}),...(from?{from_date:from}:{}),...(until?{until_date:until}:{}),...(after!==null?{after,expected_revision:lookupRevision}:{})};
        try{
          const result=await (await api(base+'/objects/search',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)})).json();
          if(!active(ticket)||scopeObject.value!==text||activity.value!==label||objectType.value!==type||fromDate.value!==from||untilDate.value!==until||scopeEvent.value!==eventId||exact.checked!==qualified||qualifier.value!==linkQualifier)return;
          items=result.objects;lookupRevision=result.revision;nextAfter=result.next_after;
          setOptions(choices,items.map((item,index)=>[String(index),JSON.stringify(item)]));
          show(choiceField,items.length>0);show(use,items.length>0);show(more,nextAfter!==null);
          status.textContent=items.length+(items.length===1?' match':' matches')+' on this page. Matching is case-sensitive and literal.';use.disabled=choices.selectedIndex<0;
        }catch(error){if(active(ticket)){items=[];nextAfter=null;lookupRevision=null;choices.replaceChildren();show(choiceField,false);show(use,false);show(more,false);status.textContent=error.message;}}
        finally{if(active(ticket)){find.disabled=more.disabled=false;use.disabled=choices.selectedIndex<0;}}
      }
      find.onclick=()=>{reset();load(null);};more.onclick=()=>{if(nextAfter!==null)load(nextAfter);};
      use.onclick=()=>{if(choices.selectedIndex<0)return;const selected=items[Number(choices.value)];scopeObject.value=selected;scopeObject.dispatchEvent(new Event('input',{bubbles:true}));scopeObject.focus();};
      scopeObject.addEventListener('input',reset);scopeEvent.addEventListener('input',reset);activity.addEventListener('input',reset);objectType.addEventListener('change',reset);exact.addEventListener('change',reset);qualifier.addEventListener('input',reset);fromDate.addEventListener('input',reset);fromDate.addEventListener('change',reset);untilDate.addEventListener('input',reset);untilDate.addEventListener('change',reset);
      wrap.addEventListener('input',event=>event.stopPropagation());wrap.addEventListener('change',event=>event.stopPropagation());
      return {wrap,reset};
    })();
    const run=button('Check recorded state');run.id='owgObjectStateRun';
    const form=el('div',null,'row');form.style.alignItems='end';
    form.append(field('Stored activity',activity),activityLookup.wrap,field('Only this event ID (optional)',scopeEvent),eventLookup.wrap,field('From date (UTC, inclusive)',fromDate),field('Until date (UTC, exclusive)',untilDate),field('Object type',objectType),field('Only this object ID (optional)',scopeObject),objectLookup.wrap,field('Attribute',attribute),attributeLookup.wrap,field('Comparison',operator),field('Expected value (empty is allowed)',value),valueNote,valueLookup.wrap,field('Match',quantifier),field('Match an exact event-link qualifier',exact),qualifierField,run);
    const savedPick=select('owgObjectStateSaved',[]),savedName=input('owgObjectStateSavedName','text','Name this check');savedName.maxLength=120;
    const savedLoad=button('Load saved check','secondary'),savedRefresh=button('Refresh saved checks','secondary'),savedCreate=button('Save as new check','secondary'),savedUpdate=button('Update loaded check','secondary'),savedDelete=button('Delete loaded check','secondary');
    const savedRow=el('div',null,'row');savedRow.style.alignItems='end';savedRow.append(field('Saved state checks',savedPick),savedLoad,savedRefresh,field('Saved check name',savedName),savedCreate,savedUpdate,savedDelete);
    const savedStatus=el('div',null,'muted');savedStatus.id='owgObjectStateSavedStatus';savedStatus.setAttribute('role','status');
    const transfer=document.createElement('details');transfer.id='owgObjectStateTransfer';
    const transferFile=input('owgObjectStateTemplateFile','file');transferFile.accept='.json,application/json';
    const transferPreview=button('Preview definition file','secondary'),transferApply=button('Load previewed definition','secondary'),transferDownload=button('Download current definition','secondary');
    const transferStatus=el('div',null,'muted');transferStatus.setAttribute('role','status');const transferChecks=el('div');
    transfer.append(el('summary','Transfer a check definition'),el('p','The JSON contains the check name and settings, including its expected value. It does not include event IDs, object IDs or results. Previewing does not save or run it. Label presence covers the whole retained log, regardless of any date window.','muted'),field('Object state definition JSON',transferFile),transferPreview,transferApply,transferDownload,transferStatus,transferChecks);
    const notice=el('div',null,'muted');notice.id='owgObjectStateStatus';notice.setAttribute('role','status');notice.tabIndex=-1;
    const summary=el('div');summary.id='owgObjectStateSummary';
    const resultFilter=select('owgObjectStateResultFilter',[['','All results'],['matched','Matched'],['not_matched','Not matched'],['unknown','Unknown'],['no_linked_object','No linked object']]);
    const eventIdFilter=input('owgObjectStateEventFilter','text','Exact event ID');eventIdFilter.maxLength=400;
    const findEvent=button('Apply event ID filter','secondary'),clearEvent=button('Clear event ID filter','secondary'),clearGroup=button('Clear object value filter','secondary');
    const resultControls=el('div',null,'row'),previous=button('Previous state results','secondary'),next=button('Next state results','secondary');
    resultControls.append(field('Result status',resultFilter),field('Exact event ID filter',eventIdFilter),findEvent,clearEvent,clearGroup,previous,next);show(resultControls,false);
    const exportBar=el('div');exportBar.id='owgObjectStateExports';
    const exportEvents=button('Download event results (CSV)','secondary'),exportObjects=button('Download object evidence (CSV)','secondary');
    const exportStatus=el('div',null,'muted');exportStatus.setAttribute('role','status');
    exportBar.append(el('p','Downloads cover the applied result status and event ID filters and include event or object IDs and recorded values. Formula-like cells are escaped for spreadsheet review.','muted'),exportEvents,exportObjects,exportStatus);show(exportBar,false);
    const trend=document.createElement('details');trend.id='owgObjectStateTimeline';
    const trendBucket=select('owgObjectStateTimelineBucket',[['day','UTC day'],['week','UTC week (Monday start)'],['month','UTC month']]);
    const trendRun=button('Show state timeline','secondary'),trendDownload=button('Download timeline (CSV)','secondary'),trendPrev=button('Previous timeline periods','secondary'),trendNext=button('Next timeline periods','secondary');
    const trendStatus=el('div',null,'muted');trendStatus.setAttribute('role','status');const trendRows=el('div');
    trend.append(el('summary','Outcome timeline'),el('p','Counts cover non-empty UTC periods and the applied result filters. Inspecting a period narrows the date window while retaining the other filters. These describe retained data and do not establish compliance.','muted'),field('Timeline period',trendBucket),trendRun,trendDownload,trendPrev,trendNext,trendStatus,trendRows);show(trend,false);
    const distribution=document.createElement('details');distribution.id='owgObjectStateDistribution';
    const distRun=button('Show recorded value distribution','secondary'),distDownload=button('Download value distribution (CSV)','secondary'),distPrev=button('Previous value groups','secondary'),distNext=button('Next value groups','secondary');
    const distStatus=el('div',null,'muted');distStatus.setAttribute('role','status');const distRows=el('div');
    distribution.append(el('summary','Recorded values at events'),el('p','Counts are event-object links, not distinct objects. Missing history, future-only history and conflicting values are separate unknown groups. Events without a linked object have no link to count. Inspecting a group finds events with at least one matching object; their evidence still includes every selected object. The current result filters apply.','muted'),distRun,distDownload,distPrev,distNext,distStatus,distRows);show(distribution,false);
    const results=el('div');results.id='owgObjectStateResults';
    const witness=el('div');witness.id='owgObjectStateWitness';
    box.append(form,el('p','Optional event and object IDs narrow analysis before its event limit. Object scope includes only events linked to that object and evaluates that object alone, not all linked objects. IDs are temporary and are not saved or transferred with check definitions.','muted'),el('p','Saved checks are stored locally with this log and can include exact recorded values. Loading one does not run it.','muted'),savedRow,savedStatus,transfer,notice,summary,resultControls,trend,distribution,exportBar,results,witness);
    const generation=state.generation,logId=state.logId,base='/v1/event-logs/'+encodeURIComponent(logId)+'/object-state-check';
    let turn=0,witnessTurn=0,exportTurn=0,trendTurn=0,distTurn=0,formVersion=0,settings=null,revision=null,offset=0,following=null;
    const current=t=>generation===state.generation&&box.isConnected&&t===turn;
    const resetTrend=()=>{++trendTurn;trendRows.replaceChildren();trendStatus.textContent='';trendRun.disabled=false;trendDownload.disabled=trendPrev.disabled=trendNext.disabled=true;show(trend,false);};
    const resetDistribution=()=>{++distTurn;distRows.replaceChildren();distStatus.textContent='';distRun.disabled=false;distDownload.disabled=distPrev.disabled=distNext.disabled=true;show(distribution,false);};
    const clear=()=>{++turn;++exportTurn;++formVersion;resetTrend();resetDistribution();settings=null;revision=null;offset=0;following=null;run.disabled=false;notice.textContent='';exportStatus.textContent='';summary.replaceChildren();results.replaceChildren();witness.replaceChildren();show(resultControls,false);show(exportBar,false);};
    form.addEventListener('input',clear);form.addEventListener('change',clear);
    exact.addEventListener('change',()=>show(qualifierField,exact.checked));
    const statusLabel={matched:'Matched',not_matched:'Not matched',unknown:'Unknown',no_linked_object:'No linked object',missing_history:'No timed history',before_first_value:'Before first value',ambiguous_value:'Conflicting values'};
    const read=()=>{
      for(const [name,entry] of [['Activity',activity],['Object type',objectType],['Attribute',attribute]]){
        if(!entry.value.trim())throw new Error('Enter '+name.toLowerCase()+'.');
        if(Array.from(entry.value).length>200)throw new Error(name+' must have at most 200 characters.');
      }
      if(fromDate.value&&untilDate.value&&fromDate.value>=untilDate.value)throw new Error('The exclusive end date must be after the start date.');
      const exactValue=preservedValue&&preservedValue.display===value.value?preservedValue.raw:value.value;
      if(Array.from(exactValue).length>4096)throw new Error('Expected value must have at most 4,096 characters.');
      if(exact.checked&&Array.from(qualifier.value).length>80)throw new Error('Qualifier must have at most 80 characters.');
      return {activity:activity.value,object_type:objectType.value,attribute:attribute.value,expected_value:exactValue,
        operator:operator.value,quantifier:quantifier.value,...(fromDate.value?{from_date:fromDate.value}:{}),...(untilDate.value?{until_date:untilDate.value}:{}),...(exact.checked?{event_qualifier:qualifier.value}:{})};
    };
    let savedTurn=0,savedBusy=false,loadedSaved=null;
    const savedCurrent=t=>generation===state.generation&&logId===state.logId&&box.isConnected&&t===savedTurn;
    const syncSaved=()=>{savedPick.disabled=savedRefresh.disabled=savedBusy;savedLoad.disabled=savedBusy||!savedPick.value;savedCreate.disabled=savedBusy;
      savedUpdate.disabled=savedDelete.disabled=savedBusy||!loadedSaved||savedPick.value!==loadedSaved.check_id;};
    async function refreshSaved(ticket,preferred){
      const result=await getJSON(base+'/saved');if(!savedCurrent(ticket))return;
      setOptions(savedPick,[['','Choose a saved check'],...result.checks.map(item=>[item.check_id,item.name+' · revision '+item.revision])]);
      if(preferred&&result.checks.some(item=>item.check_id===preferred))savedPick.value=preferred;
    }
    const templateFormat='openworkgraph.object-state-check.v1';
    let transferTurn=0,transferCandidate=null;
    const transferCurrent=t=>generation===state.generation&&logId===state.logId&&box.isConnected&&t===transferTurn;
    const resetTransfer=()=>{++transferTurn;transferCandidate=null;transferPreview.disabled=!transferFile.files.length;transferApply.disabled=true;transferDownload.disabled=false;transferStatus.textContent='';transferChecks.replaceChildren();};
    transferFile.onchange=resetTransfer;form.addEventListener('input',resetTransfer);form.addEventListener('change',resetTransfer);savedName.addEventListener('input',resetTransfer);resetTransfer();
    function applyDefinition(d,name){
      clear();activityLookup.reset();attributeLookup.reset();valueLookup.reset();qualifierLookup.reset();eventLookup.reset();objectLookup.reset();
      if(![...objectType.options].some(option=>option.value===d.object_type)){const option=el('option',JSON.stringify(d.object_type)+' (not currently present)');option.value=d.object_type;objectType.appendChild(option);}
      scopeEvent.value='';scopeObject.value='';fromDate.value=d.from_date??'';untilDate.value=d.until_date??'';activity.value=d.activity;objectType.value=d.object_type;attribute.value=d.attribute;value.value=d.expected_value;rememberValue(d.expected_value);
      operator.value=d.operator;quantifier.value=d.quantifier;exact.checked=Object.hasOwn(d,'event_qualifier');qualifier.value=d.event_qualifier??'';show(qualifierField,exact.checked);
      savedName.value=name;
    }
    transferPreview.onclick=async()=>{
      const file=transferFile.files[0];if(!file)return;
      if(file.size>65536){transferStatus.textContent='Choose a definition file of at most 64 KiB.';return;}
      const ticket=++transferTurn;transferCandidate=null;transferPreview.disabled=transferApply.disabled=transferDownload.disabled=true;transferChecks.replaceChildren();transferStatus.textContent='Checking definition against this log…';
      try{
        const result=await (await api(base+'/template/preview',{method:'POST',headers:{'Content-Type':'application/json'},body:file})).json();
        if(!transferCurrent(ticket)||transferFile.files[0]!==file)return;
        transferCandidate=result;
        const labels=[['Stored activity',result.label_checks.activity_present],['Object type',result.label_checks.object_type_present],
          ['Timed attribute',result.label_checks.timed_attribute_present],['Expected value in retained history',result.label_checks.expected_value_present],
          ['Activity linked to object type',result.label_checks.activity_type_link_present],['Exact qualifier on such a link',result.label_checks.qualified_activity_type_link_present]];
        transferChecks.replaceChildren(table(['Destination check','Result'],labels.map(([label,present])=>[label,present===null?'Not restricted':present?'Present':'Not found'])));
        transferStatus.textContent='Previewed against append revision '+result.log_revision+'. Presence describes retained data and may change; it does not establish compliance.';transferApply.disabled=false;
      }catch(error){if(transferCurrent(ticket))transferStatus.textContent=error.message;}
      finally{if(transferCurrent(ticket)){transferPreview.disabled=false;transferDownload.disabled=false;}}
    };
    transferApply.onclick=()=>{
      if(!transferCandidate)return;const candidate=transferCandidate;resetTransfer();applyDefinition(candidate.definition,candidate.name);
      loadedSaved=null;savedPick.value='';syncSaved();savedStatus.textContent='Loaded the preview as a draft. Save or run it explicitly.';
    };
    transferDownload.onclick=async()=>{
      let definition;try{definition=read();if(!savedName.value.trim())throw new Error('Enter a saved check name.');}catch(error){transferStatus.textContent=error.message;return;}
      const ticket=++transferTurn,version=formVersion,name=savedName.value;transferPreview.disabled=transferApply.disabled=transferDownload.disabled=true;transferStatus.textContent='Preparing definition…';
      try{
        const response=await (await api(base+'/template/preview',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({format:templateFormat,name,definition})})).json();
        if(!transferCurrent(ticket)||formVersion!==version||savedName.value!==name)return;
        download('object-state-check.json',JSON.stringify({format:response.format,name:response.name,definition:response.definition},null,2),'application/json');
        transferStatus.textContent='Downloaded the definition only.';
      }catch(error){if(transferCurrent(ticket))transferStatus.textContent=error.message;}
      finally{if(transferCurrent(ticket)){transferPreview.disabled=!transferFile.files.length;transferDownload.disabled=false;}}
    };
    savedPick.onchange=()=>{loadedSaved=null;savedStatus.textContent='';syncSaved();};
    savedRefresh.onclick=async()=>{
      const selected=savedPick.value,ticket=++savedTurn;loadedSaved=null;savedBusy=true;syncSaved();savedStatus.textContent='Refreshing saved checks…';
      try{await refreshSaved(ticket,selected);if(savedCurrent(ticket))savedStatus.textContent='Saved checks refreshed; load a check to edit it.';}
      catch(error){if(savedCurrent(ticket))savedStatus.textContent=error.message;}
      finally{if(savedCurrent(ticket)){savedBusy=false;syncSaved();}}
    };
    savedLoad.onclick=async()=>{
      const selected=savedPick.value,startVersion=formVersion,startName=savedName.value,ticket=++savedTurn;
      if(!selected)return;savedBusy=true;syncSaved();savedStatus.textContent='Loading saved check…';
      try{
        const result=await getJSON(base+'/saved/'+encodeURIComponent(selected));if(!savedCurrent(ticket))return;
        if(formVersion!==startVersion||savedName.value!==startName){savedStatus.textContent='The form changed while loading; load the saved check again.';return;}
        resetTransfer();applyDefinition(result.definition,result.name);loadedSaved={check_id:result.check_id,revision:result.revision};
        savedStatus.textContent='Loaded revision '+result.revision+'. Run the check to review current data.';
      }catch(error){if(savedCurrent(ticket))savedStatus.textContent=error.message;}
      finally{if(savedCurrent(ticket)){savedBusy=false;syncSaved();}}
    };
    async function writeSaved(update){
      let definition;try{definition=read();if(!savedName.value.trim())throw new Error('Enter a saved check name.');}catch(error){savedStatus.textContent=error.message;return;}
      if(update&&(!loadedSaved||savedPick.value!==loadedSaved.check_id))return;
      const ticket=++savedTurn,startVersion=formVersion,startName=savedName.value,prior=loadedSaved;
      const payload={name:savedName.value,definition,...(update?{expected_revision:prior.revision}:{})};
      savedBusy=true;syncSaved();savedStatus.textContent='Saving check…';
      let completed=null;
      try{
        const endpoint=base+'/saved'+(update?'/'+encodeURIComponent(prior.check_id):'');
        const result=await (await api(endpoint,{method:update?'PUT':'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)})).json();
        if(!savedCurrent(ticket))return;completed=result;loadedSaved={check_id:result.check_id,revision:result.revision};
        await refreshSaved(ticket,result.check_id);if(!savedCurrent(ticket))return;
        savedStatus.textContent='Saved revision '+result.revision+'.'+(formVersion!==startVersion||savedName.value!==startName?' The current form changed while saving.':'');
      }catch(error){if(savedCurrent(ticket))savedStatus.textContent=completed?'Saved revision '+completed.revision+', but the list could not be refreshed: '+error.message:error.message;}
      finally{if(savedCurrent(ticket)){savedBusy=false;syncSaved();}}
    }
    savedCreate.onclick=()=>writeSaved(false);savedUpdate.onclick=()=>writeSaved(true);
    savedDelete.onclick=async()=>{
      if(!loadedSaved||savedPick.value!==loadedSaved.check_id||!window.confirm('Delete the loaded saved state check?'))return;
      const prior=loadedSaved,ticket=++savedTurn;savedBusy=true;syncSaved();savedStatus.textContent='Deleting saved check…';
      let completed=false;
      try{
        await api(base+'/saved/'+encodeURIComponent(prior.check_id)+'?expected_revision='+encodeURIComponent(prior.revision),{method:'DELETE'});
        if(!savedCurrent(ticket))return;completed=true;loadedSaved=null;await refreshSaved(ticket,'');if(savedCurrent(ticket))savedStatus.textContent='Deleted saved check.';
      }catch(error){if(savedCurrent(ticket))savedStatus.textContent=completed?'Deleted the saved check, but the list could not be refreshed: '+error.message:error.message;}
      finally{if(savedCurrent(ticket)){savedBusy=false;syncSaved();}}
    };
    {const ticket=++savedTurn;savedBusy=true;syncSaved();refreshSaved(ticket,'').catch(error=>{if(savedCurrent(ticket))savedStatus.textContent=error.message;}).finally(()=>{if(savedCurrent(ticket)){savedBusy=false;syncSaved();}});}
    function inspectWitnesses(item,spec,filter,basis,reviewTurn){
      const ticket=++witnessTurn,active=()=>current(reviewTurn)&&ticket===witnessTurn;
      const heading=el('h4','Object evidence for event '+item.event_id);heading.tabIndex=-1;
      const status=el('div',null,'muted');status.setAttribute('role','status');
      const rows=el('div'),nav=el('div',null,'row'),prev=button('Previous objects','secondary'),nextPage=button('Next objects','secondary');nav.append(prev,nextPage);
      witness.replaceChildren(heading,status,rows,nav);heading.focus();
      const cursors=[null];let index=0,following=null;
      async function page(target){
        prev.disabled=nextPage.disabled=true;rows.replaceChildren();status.textContent='Loading object evidence…';
        const payload={...spec,event_id:item.event_id,expected_revision:basis,witness_limit:50,
          ...(filter?{status:filter}:{}),...(cursors[target]!==null?{after:cursors[target]}:{})};
        try{
          const response=await (await api(base+'/witnesses',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)})).json();
          if(!active())return;
          index=target;following=response.next_after;
          const start=index*50;status.textContent=response.total_objects?'Showing '+(start+1).toLocaleString()+'–'+(start+response.witnesses.length).toLocaleString()+' of '+Number(response.total_objects).toLocaleString()+' linked objects.':'No objects of the selected type are linked to this event.';
          if(response.witnesses.length)rows.replaceChildren(table(['Object ID','Result','Recorded from (UTC)','Value'],response.witnesses.map(w=>[w.object_id,statusLabel[w.status]||w.status,w.valid_from||'—',w.recorded_value===null?'—':JSON.stringify(w.recorded_value)])));
          prev.disabled=index===0;nextPage.disabled=following===null;
        }catch(error){if(active())status.textContent=error.message;}
      }
      prev.onclick=()=>page(index-1);nextPage.onclick=()=>{cursors[index+1]=following;page(index+1);};page(0);
    }
    async function load(spec,start,filter,pin,focusResult=false){
      const request=++turn;++exportTurn;resetTrend();resetDistribution();run.disabled=true;resultFilter.disabled=findEvent.disabled=clearEvent.disabled=clearGroup.disabled=previous.disabled=next.disabled=true;show(exportBar,false);exportStatus.textContent='';
      notice.textContent='Checking recorded state…';summary.replaceChildren();results.replaceChildren();witness.replaceChildren();
      try{
        const payload={...spec,offset:start,limit:30,...(filter?{status:filter}:{}),...(pin!==null?{expected_revision:pin}:{})};
        const response=await (await api(base,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)})).json();
        if(!current(request))return;
        settings=spec;revision=response.revision;offset=start;following=response.next_offset;
        notice.textContent='Checked '+Number(response.selected_events).toLocaleString()+' recorded events; '+Number(response.matching_events).toLocaleString()+' match the result filter.';
        summary.replaceChildren(table(['Matched','Not matched','Unknown','No linked object'],[[...['matched','not_matched','unknown','no_linked_object'].map(key=>Number(response.event_counts[key]).toLocaleString())]]),
          ...(response.selected_events===0?[el('p',spec.scope_object_id?'No event matches this activity, object scope and selected restrictions. This does not establish compliance.':spec.scope_event_id?'No event matches this activity, event ID and date window. This does not establish compliance.':spec.from_date||spec.until_date?'No events have this stored activity in the selected date window. This does not establish compliance.':'No events have this stored activity. This does not establish compliance.','muted')]:[]),
          el('p','Summary counts cover all selected events before result filters. '+(spec.scope_event_id?'Analysis scoped to exact event ID: '+JSON.stringify(spec.scope_event_id)+'. ':'')+(spec.scope_object_id?'Only object '+JSON.stringify(spec.scope_object_id)+' and its linked events are analyzed; other objects are excluded. ':'')+(spec.result_event_id?'Applied exact event ID: '+JSON.stringify(spec.result_event_id)+'. ':'')+(spec.object_status_filter?'Object filter: '+(statusLabel[spec.object_status_filter]||spec.object_status_filter)+(Object.hasOwn(spec,'object_value_filter')?' '+JSON.stringify(spec.object_value_filter):'')+'. Events include all linked object evidence. ':'')+'Values at the event timestamp apply immediately. 1970-01-01 denotes an initial value without a known time. Counts describe retained data, not verified source completeness or compliance.','muted'));
        const headers=['Event','Timestamp (UTC)','Result','Linked objects','Matched','Not matched','Unknown','Evidence'];
        results.replaceChildren(response.rows.length?table(headers,response.rows.map(item=>{
          const inspect=button('View object evidence','secondary');inspect.setAttribute('aria-label','View object evidence for event '+JSON.stringify(item.event_id));
          inspect.onclick=()=>inspectWitnesses(item,spec,filter,response.revision,request);
          return [item.event_id,item.at,statusLabel[item.status]||item.status,Number(item.linked_objects).toLocaleString(),Number(item.matched_objects).toLocaleString(),Number(item.not_matched_objects).toLocaleString(),Number(item.unknown_objects).toLocaleString(),inspect];
        })):el('p','No events match this result filter.','muted'));
        show(resultControls,true);show(trend,true);show(distribution,true);resultFilter.disabled=findEvent.disabled=clearEvent.disabled=false;clearGroup.disabled=!spec.object_status_filter;previous.disabled=offset===0;next.disabled=following===null;
        exportEvents.disabled=exportObjects.disabled=false;show(exportBar,true);if(focusResult)notice.focus();
      }catch(error){if(current(request)){settings=null;revision=null;notice.textContent=error.message;show(resultControls,false);}}
      finally{if(current(request))run.disabled=false;}
    }
    run.onclick=()=>{try{const spec=read();if(scopeEvent.value){if(!scopeEvent.value.trim()||Array.from(scopeEvent.value).length>200)throw new Error('Enter an exact event ID of at most 200 characters.');spec.scope_event_id=scopeEvent.value;}if(scopeObject.value){if(!scopeObject.value.trim()||Array.from(scopeObject.value).length>200)throw new Error('Enter an exact object ID of at most 200 characters.');spec.scope_object_id=scopeObject.value;}resultFilter.value='';eventIdFilter.value='';load(spec,0,'',null);}catch(error){notice.textContent=error.message;}};
    findEvent.onclick=()=>{
      if(!settings)return;
      const id=eventIdFilter.value;
      if(!id.trim()||Array.from(id).length>200){notice.textContent='Enter an exact event ID of at most 200 characters.';return;}
      load({...settings,result_event_id:id},0,resultFilter.value,revision);
    };
    clearEvent.onclick=()=>{if(settings){const spec={...settings};delete spec.result_event_id;eventIdFilter.value='';load(spec,0,resultFilter.value,revision);}};
    clearGroup.onclick=()=>{if(settings){const spec={...settings};delete spec.object_status_filter;delete spec.object_value_filter;load(spec,0,resultFilter.value,revision,true);}};
    resultFilter.onchange=()=>{if(settings)load(settings,0,resultFilter.value,revision);};
    previous.onclick=()=>{if(settings)load(settings,Math.max(0,offset-30),resultFilter.value,revision);};
    next.onclick=()=>{if(settings&&following!==null)load(settings,following,resultFilter.value,revision);};
    let trendOffset=0,trendFollowing=null;
    async function loadTrend(start){
      if(!settings||revision===null)return;
      const review=turn,ticket=++trendTurn,bucket=trendBucket.value,active=()=>current(review)&&ticket===trendTurn;
      trendRun.disabled=trendDownload.disabled=trendPrev.disabled=trendNext.disabled=true;trendRows.replaceChildren();trendStatus.textContent='Calculating timeline…';
      const payload={...settings,expected_revision:revision,bucket,offset:start,limit:50,...(resultFilter.value?{status:resultFilter.value}:{})};
      try{
        const result=await (await api(base+'/timeline',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)})).json();
        if(!active())return;trendOffset=start;trendFollowing=result.next_offset;
        trendStatus.textContent=result.total_buckets?'Showing '+(start+1)+'–'+(start+result.rows.length)+' of '+result.total_buckets+' non-empty periods; '+result.matching_events+' events match the applied filters.':'No events match the applied filters.';
        if(result.rows.length)trendRows.replaceChildren(table(['Period start (UTC)','Events','Matched','Not matched','Unknown','No linked object','Evidence'],result.rows.map(row=>{
          const inspect=button('Inspect period','secondary');inspect.setAttribute('aria-label','Inspect period starting '+row.start_utc);
          inspect.onclick=()=>{
            if(!active()||!settings||revision===null)return;
            const end=new Date(row.start_utc+'T00:00:00Z');
            if(bucket==='month')end.setUTCMonth(end.getUTCMonth()+1);else end.setUTCDate(end.getUTCDate()+(bucket==='week'?7:1));
            const endDate=end.getUTCFullYear()>9999?null:end.toISOString().slice(0,10);
            const from=settings.from_date&&settings.from_date>row.start_utc?settings.from_date:row.start_utc;
            const until=settings.until_date&&(!endDate||settings.until_date<endDate)?settings.until_date:endDate;
            const spec={...settings,from_date:from};if(until)spec.until_date=until;else delete spec.until_date;
            const filter=resultFilter.value,pin=revision;fromDate.value=from;untilDate.value=until||'';eventLookup.reset();objectLookup.reset();resetTransfer();clear();load(spec,0,filter,pin,true);
          };
          return [row.start_utc,row.events,row.matched,row.not_matched,row.unknown,row.no_linked_object,inspect];
        })));
        trendDownload.disabled=false;trendPrev.disabled=start===0;trendNext.disabled=trendFollowing===null;
      }catch(error){if(active())trendStatus.textContent=error.message;}
      finally{if(active())trendRun.disabled=false;}
    }
    trendBucket.onchange=()=>{++trendTurn;trendRows.replaceChildren();trendStatus.textContent='Period changed; show the timeline again.';trendRun.disabled=false;trendDownload.disabled=trendPrev.disabled=trendNext.disabled=true;};
    trendRun.onclick=()=>loadTrend(0);trendPrev.onclick=()=>loadTrend(Math.max(0,trendOffset-50));trendNext.onclick=()=>{if(trendFollowing!==null)loadTrend(trendFollowing);};
    trendDownload.onclick=async()=>{
      if(!settings||revision===null)return;
      const review=turn,ticket=trendTurn,active=()=>current(review)&&ticket===trendTurn;
      const payload={...settings,expected_revision:revision,bucket:trendBucket.value,...(resultFilter.value?{status:resultFilter.value}:{})};
      trendRun.disabled=trendDownload.disabled=trendPrev.disabled=trendNext.disabled=true;trendStatus.textContent='Preparing timeline download…';
      try{
        const response=await api(base+'/timeline/export',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
        const blob=await response.blob();if(!active())return;
        downloadBlob(blob,logId+'-object-state-timeline.review.csv');trendStatus.textContent='Downloaded '+(response.headers.get('X-OWG-Rows')||'the matching')+' periods.';
      }catch(error){if(active())trendStatus.textContent=error.message;}
      finally{if(active()){trendRun.disabled=trendDownload.disabled=false;trendPrev.disabled=trendOffset===0;trendNext.disabled=trendFollowing===null;}}
    };
    let distOffset=0,distFollowing=null;
    async function loadDistribution(start){
      if(!settings||revision===null)return;
      const review=turn,ticket=++distTurn,active=()=>current(review)&&ticket===distTurn;
      distRun.disabled=distDownload.disabled=distPrev.disabled=distNext.disabled=true;distRows.replaceChildren();distStatus.textContent='Calculating recorded values…';
      const payload={...settings,expected_revision:revision,offset:start,limit:50,...(resultFilter.value?{status:resultFilter.value}:{})};
      try{
        const result=await (await api(base+'/distribution',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)})).json();
        if(!active())return;distOffset=start;distFollowing=result.next_offset;
        distStatus.textContent=result.total_groups?'Showing '+(start+1)+'–'+(start+result.rows.length)+' of '+result.total_groups+' groups across '+result.event_object_links+' event-object links.':'No event-object links match the applied filters.';
        if(result.rows.length)distRows.replaceChildren(table(['Object result','Recorded value','Event-object links','Evidence'],result.rows.map(row=>{
          const inspect=button('Inspect value group','secondary');inspect.setAttribute('aria-label','Inspect '+(statusLabel[row.status]||row.status)+(row.recorded_value===null?'': ' value '+JSON.stringify(row.recorded_value)));
          inspect.onclick=()=>{if(!active()||!settings||revision===null)return;const spec={...settings,object_status_filter:row.status};
            if(row.recorded_value===null)delete spec.object_value_filter;else spec.object_value_filter=row.recorded_value;
            load(spec,0,resultFilter.value,revision,true);};
          return [statusLabel[row.status]||row.status,row.recorded_value===null?'—':JSON.stringify(row.recorded_value),row.event_object_links,inspect];
        })));
        distDownload.disabled=false;distPrev.disabled=start===0;distNext.disabled=distFollowing===null;
      }catch(error){if(active())distStatus.textContent=error.message;}
      finally{if(active())distRun.disabled=false;}
    }
    distRun.onclick=()=>loadDistribution(0);distPrev.onclick=()=>loadDistribution(Math.max(0,distOffset-50));distNext.onclick=()=>{if(distFollowing!==null)loadDistribution(distFollowing);};
    distDownload.onclick=async()=>{
      if(!settings||revision===null)return;
      const review=turn,ticket=distTurn,active=()=>current(review)&&ticket===distTurn;
      const payload={...settings,expected_revision:revision,...(resultFilter.value?{status:resultFilter.value}:{})};
      distRun.disabled=distDownload.disabled=distPrev.disabled=distNext.disabled=true;distStatus.textContent='Preparing value distribution download…';
      try{
        const response=await api(base+'/distribution/export',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
        const blob=await response.blob();if(!active())return;
        downloadBlob(blob,logId+'-object-state-values.review.csv');distStatus.textContent='Downloaded '+(response.headers.get('X-OWG-Rows')||'the matching')+' groups.';
      }catch(error){if(active())distStatus.textContent=error.message;}
      finally{if(active()){distRun.disabled=distDownload.disabled=false;distPrev.disabled=distOffset===0;distNext.disabled=distFollowing===null;}}
    };
    async function downloadWorklist(kind){
      if(!settings||revision===null)return;
      const request=turn,ticket=++exportTurn,active=()=>current(request)&&ticket===exportTurn;
      const payload={...settings,expected_revision:revision,kind,...(resultFilter.value?{status:resultFilter.value}:{})};
      exportEvents.disabled=exportObjects.disabled=true;exportStatus.textContent='Preparing the complete worklist…';
      let success=false;
      try{
        const response=await api(base+'/export',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
        const blob=await response.blob();if(!active())return;
        downloadBlob(blob,logId+'-object-state-'+kind+'.review.csv');
        exportStatus.textContent='Downloaded '+(response.headers.get('X-OWG-Rows')||'the matching')+' evidence rows.';success=true;
      }catch(error){if(active())exportStatus.textContent=error.message+' Rerun the check to retry.';}
      finally{if(active()&&success)exportEvents.disabled=exportObjects.disabled=false;}
    }
    exportEvents.onclick=()=>downloadWorklist('events');exportObjects.onclick=()=>downloadWorklist('objects');
    return box;
  }

  function objectModelText(r){
    const s=r.summary,ratio=(n,d)=>Number(n).toLocaleString()+' of '+Number(d).toLocaleString();
    const deviating=t=>Object.entries({...t.missing_tokens_by_activity}).slice(0,3).map(([a,n])=>a+' ('+n+')').join(', ')||'—';
    return {
      summary:ratio(s.fitting_objects,s.replayed_objects)+' replayed objects fit their type’s model; '+ratio(s.fitting_events,s.events_checked)+' events match their arcs.'+(s.complete?'':' Some objects were not replayed (see Unknown).'),
      lifecycles:r.lifecycles.map(t=>[t.object_type,Number(t.objects).toLocaleString(),ratio(t.fitting_objects,t.replayed_objects),t.token_fitness===null?'—':Number(t.token_fitness).toFixed(3),Number(t.unknown_objects).toLocaleString(),deviating(t)]),
      issues:r.arcs.issues_by_arc.slice(0,20).map(i=>[i.activity,i.object_type,OBJECT_ARC_ISSUES[i.issue]||i.issue,Number(i.events).toLocaleString()]),
      examples:r.arcs.examples.slice(0,5).map(e=>e.event_id+' ('+e.activity+', '+e.object_type+': '+e.objects+')')};
  }

  function objectLifecycleReviewPanel(spec,types,post,url,valid){
    const panel=document.createElement('details');panel.id='owgObjectLifecycleReview';
    const type=select('owgLifecycleReviewType',types.map(t=>[t.object_type,t.object_type]));
    const run=button('Review lifecycle population','secondary');run.id='owgLifecycleReviewRun';
    const notice=el('p',null,'muted');notice.setAttribute('role','status');
    const summary=el('div'),pages=el('div'),trace=el('div');
    const exportSummary=button('Download lifecycle coverage JSON','secondary');exportSummary.disabled=true;
    let ticket=0,listTicket=0,traceTicket=0,review=null;
    const active=t=>valid()&&panel.isConnected&&t===ticket;
    const base=()=>({model:spec.model,object_type:type.value,max_variants:spec.max_variants||200});
    const clear=()=>{++ticket;++listTicket;++traceTicket;review=null;summary.replaceChildren();pages.replaceChildren();trace.replaceChildren();
      exportSummary.disabled=true;run.disabled=false;type.disabled=false;};
    type.onchange=()=>{clear();notice.textContent='Choose Review to inspect this object type.';};
    const page=(view,status,variant,object)=>{
      const t=ticket,identity=review;
      if(!identity)return;
      const isTrace=view==='object';
      const lane=isTrace?++traceTicket:++listTicket;
      const isLive=()=>active(t)&&(isTrace?lane===traceTicket:lane===listTicket);
      const container=isTrace?trace:pages;
      if(!isTrace){++traceTicket;trace.replaceChildren();}
      const title=el('h5',view==='variants'?'Replayed lifecycle variants':view==='objects'?'Objects in reviewed population':'Object '+object);
      title.tabIndex=-1;
      const statusText=el('p',null,'muted');statusText.setAttribute('role','status');
      const body=el('div'),prev=button('Previous page','secondary'),next=button('Next page','secondary');
      container.replaceChildren(title,statusText,body,prev,next);title.focus();
      let offset=0,following=null,sequence=0;
      async function load(start){
        if(!isLive())return;
        const request=++sequence;
        const live=()=>isLive()&&request===sequence;
        if(!isTrace){++traceTicket;trace.replaceChildren();}
        prev.disabled=next.disabled=true;statusText.textContent='Loading source-bound evidence…';
        try{
          const packet={...base(),view,status,offset:start,limit:50,expected_review_sha256:identity.review_sha256,
            ...(variant?{variant_sha256:variant}:{}),...(object?{object_id:object}:{})};
          const data=await post(url,packet);
          if(!live())return;
          offset=start;following=data.next_offset;
          if(view==='variants'){
            statusText.textContent=data.total+' replayed variants in this selection.';
            body.replaceChildren(table(['Activity sequence','Objects','Status','Token fitness','Missing','Remaining','Evidence'],
              data.variants.map(v=>{
                const inspect=button('Review objects','secondary');inspect.onclick=()=>{if(live())page('objects','all',v.variant_sha256);};
                return [v.path.join(' → '),v.objects,v.status,Number(v.fitness).toFixed(3),v.missing,v.remaining,inspect];
              })));
          }else if(view==='objects'){
            statusText.textContent=data.total+' registered objects in this selection.';
            body.replaceChildren(table(['Object','Visible events','Status','Unknown reason','Token fitness','Evidence'],
              data.objects.map(o=>{
                const inspect=button('Inspect object','secondary');inspect.setAttribute('aria-label','Inspect object '+o.object_id);
                inspect.onclick=()=>{if(live())page('object',status,variant,o.object_id);};
                return [o.object_id,o.events,o.status,o.unknown_reason||'—',o.fitness==null?'—':Number(o.fitness).toFixed(3),inspect];
              })));
          }else{
            statusText.textContent=data.total_events+' visible events · '+data.status+(data.unknown_reason?' · '+data.unknown_reason:'');
            const diag=data.token_replay;
            body.replaceChildren(...(diag?[table(['Produced','Consumed','Missing','Remaining','Fitness'],[
              [diag.produced,diag.consumed,diag.missing,diag.remaining,Number(diag.fitness).toFixed(3)]]),
              table(['Diagnostic','Activity','Tokens'],['missing_by_activity','remaining_by_activity','unmodelled_activities'].flatMap(key=>
                Object.entries(diag[key]).map(([activity,n])=>[key,activity,n]))),
              el('p','Token counts are per-activity replay diagnostics, not attribution to a particular event.','muted')]:
              [el('p','This object was not replayed in the reviewed population. Unknown is not a fitting or failing result.','muted')]),
              table(['Event','Activity','Timestamp (UTC)','Tied time'],data.events.map(e=>
                [e.event_id,e.activity,e.timestamp,e.timestamp_tied?'Yes':'No'])));
          }
        }catch(error){if(live()){statusText.textContent=error.message;body.replaceChildren();following=null;}}
        finally{if(live()){prev.disabled=offset===0;next.disabled=following===null;}}
      }
      prev.onclick=()=>load(Math.max(0,offset-50));next.onclick=()=>load(following);load(0);
    };
    run.onclick=async()=>{
      clear();const t=ticket;run.disabled=type.disabled=true;notice.textContent='Reviewing exact lifecycle population…';
      try{
        const result=await post(url,base());if(!active(t))return;
        review=result;
        const variants=button('Browse replayed variants','secondary');variants.onclick=()=>page('variants','all');
        const all=button('All objects','secondary');all.onclick=()=>page('objects','all');
        const fitting=button('Fitting objects','secondary');fitting.onclick=()=>page('objects','fitting');
        const deviations=button('Deviating objects','secondary');deviations.onclick=()=>page('objects','deviating');
        const unknown=button('Unknown objects','secondary');unknown.onclick=()=>page('objects','unknown');
        summary.replaceChildren(table(['Registered objects','Fitting','Deviating','Unknown','Replayed variants'],[
          [result.registered_objects,result.fitting_objects,result.deviating_objects,result.unknown_objects,result.replayed_variants]]),
          el('p','Fitting share across all registered objects: '+(result.fitting_share_bounds.lower==null?'—':
            pct(result.fitting_share_bounds.lower)+' – '+pct(result.fitting_share_bounds.upper)),'note'),
          el('p',result.ambiguous_order_objects+' objects have different activities at an identical timestamp. Event-ID ordering is deterministic, not verified chronology.','muted'),
          el('p','Order-sensitive fitting bounds: '+(result.order_sensitive_fitting_share_bounds.lower==null?'—':
            pct(result.order_sensitive_fitting_share_bounds.lower)+' – '+pct(result.order_sensitive_fitting_share_bounds.upper))+
            '. All ambiguous replayed objects are treated as uncertain in these bounds; alternate orders were not replayed.','note'),
          table(['Unknown reason','Objects'],Object.entries(result.unknown_reasons)),
          variants,all,fitting,deviations,unknown);
        exportSummary.disabled=false;notice.textContent='Review complete. Evidence pages require the same projected source and model.';
      }catch(error){if(active(t))notice.textContent=error.message;}
      finally{if(active(t))run.disabled=type.disabled=false;}
    };
    exportSummary.onclick=()=>{if(review)download('owg-object-lifecycle-review.json',
      JSON.stringify({review,submitted_model:spec.model},null,2),'application/json');};
    panel.append(el('summary','Exact lifecycle population and object evidence'),
      el('p','Inspect the same bounded replay population, including registered objects with no visible events. Changes to the selected projected source or model invalidate evidence pages. This is projection-based replay, not full object-binding conformance.','muted'),
      field('Object type',type),run,notice,exportSummary,summary,pages,trace);
    return panel;
  }

  function objectModelSection(){
    const box=el('div');box.id='owgObjectModel';
    box.append(el('h4','Object process model'),el('div','Discover one lifecycle model per object type and which object types each activity involves, then check every object and event of the log against it. Edit the arcs to state what you expect. This checks lifecycles and arcs separately; use object rules to check that objects move together. Results describe recorded links, not verified business relationships.','muted'));
    const discover=button('Discover object model','secondary');discover.id='owgObjectModelDiscover';
    const discoveryTypes=select('owgObjectModelDiscoveryTypes',(state.objectTypes||[]).map(t=>[t.object_type,t.object_type.trim()===t.object_type?t.object_type:JSON.stringify(t.object_type)]));
    discoveryTypes.multiple=true;discoveryTypes.size=4;discoveryTypes.selectedIndex=-1;
    const check=button('Check object model');check.id='owgObjectModelCheck';check.disabled=true;
    const save=button('Download object model','secondary');save.id='owgObjectModelDownload';save.disabled=true;
    const file=input('owgObjectModelFile','file');file.accept='.json,application/json';
    const use=button('Load previewed model','secondary');use.id='owgObjectModelLoad';use.disabled=true;
    const portability=el('div',null,'row');portability.style.alignItems='end';
    portability.append(field('Object types for discovery (optional, up to 8)',discoveryTypes),discover,field('Preview object model JSON',file),use,save);
    portability.append(el('div','Select up to eight types for the next discovery. With none selected, discovery uses the first eight retained types. Use Ctrl or Command to select multiple types.','muted'));
    const importStatus=el('div',null,'muted');importStatus.setAttribute('role','status');
    const message=el('div',null,'muted');message.id='owgObjectModelStatus';message.setAttribute('role','status');
    const arcsOut=el('div');arcsOut.id='owgObjectModelArcs';
    const out=el('div');out.id='owgObjectModelResults';
    const issueList=el('div');issueList.id='owgObjectModelArcIssues';
    const eventList=el('div');eventList.id='owgObjectModelArcEvents';
    const objectList=el('div');objectList.id='owgObjectModelEventObjects';
    const lifecycle=el('div');lifecycle.id='owgObjectModelObjectEvents';
    box.append(portability,importStatus,arcsOut,check,message,out,eventList,objectList,lifecycle);
    const generation=state.generation,logId=state.logId;
    let turn=0,previewTurn=0,model=null,selects=[],candidate=null,busy=false;
    const current=t=>generation===state.generation&&box.isConnected&&t===turn;
    const base='/v1/event-logs/'+encodeURIComponent(logId);
    const path=p=>base+'/object-process-model/'+p;
    const post=async(url,spec)=>(await api(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(spec)})).json();
    const number=n=>Number(n).toLocaleString();
    const utc=timestamp=>timestamp.replace('T',' ').replace('Z',' UTC');
    let eventTurn=0,objectTurn=0,lifecycleTurn=0;
    const clearLifecycle=()=>{++lifecycleTurn;lifecycle.replaceChildren();};
    const clearObjects=()=>{++objectTurn;objectList.replaceChildren();clearLifecycle();};
    const clearEvents=()=>{++eventTurn;eventList.replaceChildren();clearObjects();};
    function clearCheck(){out.replaceChildren();issueList.replaceChildren();clearEvents();}
    function syncModel(){
      discover.disabled=discoveryTypes.disabled=busy;check.disabled=save.disabled=busy||!model;use.disabled=busy||!candidate;
      selects.forEach(control=>{control.disabled=busy;});
    }
    const draft=()=>({...model,arcs:objectModelArcs(model.arcs,selects.map(s=>s.value))});
    function drawDraft(next,measurements){
      model=next;
      const types=document.createElement('details');
      types.append(el('summary','Lifecycle activities by object type'),table(['Object type','Activities'],model.types.map(t=>[
        t.object_type,t.process_model.activities.filter(a=>a.kind===undefined||a.kind==='activity')
          .map(a=>Object.hasOwn(t.activities,a.label)?t.activities[a.label]:a.label).join(', ')
      ])));
      selects=model.arcs.map((arc,i)=>{
        const s=select('owgObjectModelArc'+i,ARC_CHOICES);s.value=arc.variable?'variable':'single';
        s.setAttribute('aria-label',arc.activity+' involves '+arc.object_type);
        s.onchange=()=>{++turn;clearCheck();message.textContent='Arc expectations updated.';};
        return s;
      });
      arcsOut.replaceChildren(types,model.arcs.length?table(
        ['Activity','Object type',...(measurements?['Objects per event (measured)']:[]),'Expected'],model.arcs.map((arc,i)=>{
          const m=measurements?.find(x=>x.activity===arc.activity&&x.object_type===arc.object_type);
          return [arc.activity,arc.object_type,...(measurements?[m?m.objects_per_event.min+'–'+m.objects_per_event.max+' in '+number(m.events_with_type)+' events':'—']:[]),selects[i]];
        })):el('p','This model has no event–object arcs.','muted'));
      syncModel();
    }
    file.onchange=async()=>{
      const request=++previewTurn,selected=file.files[0];
      const active=()=>generation===state.generation&&box.isConnected&&request===previewTurn;
      candidate=null;importStatus.textContent='';syncModel();
      if(!selected)return;
      if(selected.size>OBJECT_MODEL_FILE_LIMIT){importStatus.textContent='Choose a model JSON file of at most 256 KiB.';return;}
      importStatus.textContent='Checking model compatibility…';
      try{
        const result=await (await api(path('preview'),{method:'POST',headers:{'Content-Type':'application/json'},body:selected})).json();
        if(!active())return;
        candidate=result.model;
        importStatus.textContent='Ready for '+result.log.name+' · '+candidate.types.map(t=>t.object_type).join(', ')+
          ' · '+number(candidate.arcs.length)+' event–object arcs.';
      }catch(error){if(active())importStatus.textContent=error.message;}
      finally{if(active())syncModel();}
    };
    use.onclick=()=>{
      ++turn;clearCheck();drawDraft(candidate);candidate=null;file.value='';syncModel();
      importStatus.textContent='Loaded the reviewed definitions. Check the object model to run conformance.';
      message.textContent='';
    };
    save.onclick=()=>{
      const value=draft(),formatted=JSON.stringify(value,null,2);
      const text=new TextEncoder().encode(formatted).length<=OBJECT_MODEL_FILE_LIMIT?formatted:JSON.stringify(value);
      download('owg-object-process-model.json',text,'application/json');
    };
    function pageReview(panel,titleText,url,spec,valid,render,reset){
      const heading=el('h4',titleText);heading.tabIndex=-1;
      const status=el('div');status.setAttribute('role','status');
      const rows=el('div'),nav=el('div',null,'row'),previous=button('Previous page','secondary'),next=button('Next page','secondary');
      nav.append(previous,next);panel.replaceChildren(heading,status,rows,nav);heading.focus();
      const cursors=[null];let index=0,following=null;
      async function load(page){
        reset();previous.disabled=next.disabled=true;status.textContent='Loading evidence…';rows.inert=true;
        try{
          const r=await post(url,{...spec,...(cursors[page]!==null?{after:cursors[page]}:{})});
          if(!valid())return;
          index=page;following=r.next_after;
          const content=render(r);status.textContent=content.text;rows.replaceChildren(content.table);
        }catch(error){if(valid())status.textContent=error.message;}
        finally{if(valid()){rows.inert=false;previous.disabled=index===0;next.disabled=following===null;}}
      }
      previous.onclick=()=>load(index-1);
      next.onclick=()=>{cursors[index+1]=following;load(index+1);};
      load(0);
    }
    function showLifecycle(t,item){
      const ticket=++lifecycleTurn,valid=()=>current(t)&&ticket===lifecycleTurn;
      const heading=el('h4','Event history for '+item.object_id);heading.tabIndex=-1;
      const status=el('div');status.setAttribute('role','status');
      const rows=el('div'),more=button('More events','secondary');
      lifecycle.replaceChildren(heading,status,rows,more);heading.focus();
      let offset=0,shown=0;
      async function load(){
        more.disabled=true;
        try{
          const r=await post(base+'/case-events/query?case_type='+encodeURIComponent(item.object_type),{case_id:item.object_id,offset,limit:50});
          if(!valid())return;
          offset=r.next_offset;shown+=r.events.length;
          status.textContent='Showing '+number(shown)+' of '+number(r.total_events)+' events.';
          rows.appendChild(table(['Activity','Timestamp (UTC)','Event'],r.events.map(e=>[e.activity,utc(e.timestamp),e.event_id])));
          show(more,offset!==null);
        }catch(error){if(valid())status.textContent=error.message;}
        finally{if(valid())more.disabled=offset===null;}
      }
      more.onclick=load;load();
    }
    function showObjects(t,selection,event){
      const ticket=++objectTurn,valid=()=>current(t)&&ticket===objectTurn;
      pageReview(objectList,'Linked objects for '+event.event_id,path('conformance/arc-evidence'),
        {...selection,event_id:event.event_id},valid,r=>({
          text:number(r.total)+(r.total===1?' linked object.':' linked objects.')+' '+number(r.objects_of_type)+' of type '+selection.object_type+'. Showing '+number(r.objects.length)+' on this page.',
          table:r.objects.length?table(['Object','Type','Distinct link labels','Evidence'],r.objects.map(item=>{
            const open=button('Open event history','secondary');open.setAttribute('aria-label','Open event history for '+item.object_id);
            open.onclick=()=>showLifecycle(t,item);
            return [item.object_id,item.object_type,number(item.links),open];
          })):el('div','No retained objects linked to this event.','muted')
        }),clearLifecycle);
    }
    function showIssue(t,spec,issue){
      const ticket=++eventTurn,valid=()=>current(t)&&ticket===eventTurn;
      const selection={model:spec.model,activity:issue.activity,object_type:issue.object_type,issue:issue.issue};
      pageReview(eventList,issue.activity+' · '+issue.object_type+' · '+OBJECT_ARC_ISSUES[issue.issue],
        path('conformance/arc-evidence'),selection,valid,r=>({
          text:number(r.total)+(r.total===1?' matching event.':' matching events.')+' Showing '+number(r.events.length)+' on this page.',
          table:r.events.length?table(['Event','Timestamp','Objects of this type','Evidence'],r.events.map(e=>{
            const open=button('View linked objects','secondary');open.setAttribute('aria-label','View linked objects for '+e.event_id);
            open.onclick=()=>showObjects(t,selection,e);
            return [e.event_id,utc(e.timestamp),number(e.objects),open];
          })):el('div','No matching events.','muted')
        }),clearObjects);
    }
    function showIssues(t,spec,issues){
      issueList.replaceChildren();clearEvents();
      if(!issues.length)return;
      const rows=el('div'),notice=el('div');notice.setAttribute('role','status');
      const nav=el('div',null,'row'),previous=button('Previous issue page','secondary'),next=button('Next issue page','secondary');
      nav.append(previous,next);show(nav,issues.length>20);
      issueList.append(el('h4','Object arc issues'),notice,rows,nav);
      let offset=0;
      function render(){
        clearEvents();
        const page=issues.slice(offset,offset+20);
        notice.textContent='Showing issue groups '+number(offset+1)+'–'+number(offset+page.length)+' of '+number(issues.length)+'.';
        rows.replaceChildren(table(['Activity','Object type','Arc issue','Events','Evidence'],page.map(item=>{
          const label=OBJECT_ARC_ISSUES[item.issue];
          const inspect=button('Inspect events','secondary');
          inspect.setAttribute('aria-label','Inspect events for '+item.activity+' · '+item.object_type+' · '+label);
          inspect.onclick=()=>showIssue(t,spec,item);
          return [item.activity,item.object_type,label,number(item.events),inspect];
        })));
        previous.disabled=offset===0;next.disabled=offset+20>=issues.length;
      }
      previous.onclick=()=>{offset-=20;render();};
      next.onclick=()=>{offset+=20;render();};
      render();
    }
    discover.onclick=async()=>{
      const chosen=[...discoveryTypes.selectedOptions].map(option=>option.value);
      if(chosen.length>8){message.textContent='Choose at most eight object types for discovery.';return;}
      const t=++turn;busy=true;syncModel();clearCheck();message.textContent='Discovering…';
      try{
        const r=await (await api(path('discovery'),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(chosen.length?{object_types:chosen}:{})})).json();
        if(!current(t))return;
        drawDraft(r.model,r.arc_measurements);
        const skipped=r.types_not_discovered.map(x=>x.object_type+': '+x.reason);
        const omitted=r.types_omitted_over_limit||[];
        message.textContent='Discovered '+model.types.length+' object type models with '+model.arcs.length+' arcs.'+(skipped.length?' Not discovered: '+skipped.join('; '):'')+(omitted.length?' '+number(omitted.length)+' other retained object types were omitted by the discovery limit; select types to discover them.':'');
      }catch(error){if(current(t))message.textContent=error.message;}
      finally{if(current(t)){busy=false;syncModel();}}
    };
    check.onclick=async()=>{
      const t=++turn;busy=true;syncModel();clearCheck();out.append(el('div','Checking…','muted'));
      try{
        const spec={model:draft()};
        const r=await post(path('conformance'),spec);
        if(!current(t))return;
        const v=objectModelText(r);
        out.replaceChildren(el('div',v.summary,'note'),table(['Object type','Objects','Fitting','Token fitness','Unknown','Missing tokens at'],v.lifecycles),
          ...(v.issues.length?[]:[el('div','Every checked event matches its arcs.','muted')]),
          el('div',r.interpretation,'muted'),objectLifecycleReviewPanel(spec,spec.model.types,post,path('conformance/lifecycle-review'),()=>current(t)),issueList);
        showIssues(t,spec,r.arcs.issues_by_arc);
      }catch(error){if(current(t))out.replaceChildren(el('div',error.message,'muted'));}
      finally{if(current(t)){busy=false;syncModel();}}
    };
    return box;
  }

  function objectMapSection(){
    const box=section('Object-centric map');box.id='owgObjectCentricMap';
    const generation=state.generation;
    const current=()=>box.isConnected&&generation===state.generation;
    box.appendChild(el('div','Each object type has its own map: every object (an order, an item, a ticket…) is one lifecycle. Links count objects that share events; they are not verified relationships.','muted'));
    const pick=select('owgEventLogObjectType',[]);
    const showMap=button('Show map','secondary');showMap.id='owgEventLogObjectShow';
    const row=el('div',null,'row');row.style.alignItems='end';row.append(field('Object type',pick),showMap);
    const out=el('div');out.id='owgEventLogObjectMap';
    const shared=el('div');
    const flatOut=el('div');flatOut.id='owgEventLogFlatteningBox';
    const attrOut=el('div');attrOut.id='owgEventLogObjectAttributesBox';
    const history=el('div');history.id='owgObjectAttributeHistory';
    const historyId=input('owgObjectAttributeHistoryId','text','Exact object ID');historyId.maxLength=400;
    const historyAttribute=input('owgObjectAttributeHistoryName','text','All attributes');historyAttribute.maxLength=400;
    const historyOpen=button('Review attribute history','secondary');
    const eventOpen=button('Review recorded events','secondary');
    historyOpen.disabled=eventOpen.disabled=true;
    const historyStatus=el('div',null,'muted');historyStatus.setAttribute('role','status');
    const historyRows=el('div'),historyPrevious=button('Previous attribute values','secondary'),historyNext=button('Next attribute values','secondary');
    historyRows.id='owgObjectAttributeHistoryRows';
    const historyControls=el('div',null,'row');historyControls.append(historyPrevious,historyNext);
    const browser=document.createElement('details');browser.id='owgObjectBrowser';
    const browserSearch=input('owgObjectBrowserSearch','search');browserSearch.maxLength=400;
    const browserRun=button('Find objects','secondary'),browserPrevious=button('Previous objects','secondary'),browserNext=button('Next objects','secondary');
    browserRun.disabled=true;
    const browserStatus=el('div',null,'muted');browserStatus.setAttribute('role','status');
    const browserRows=el('div'),browserNav=el('div',null,'row');browserNav.append(browserPrevious,browserNext);
    browser.append(el('summary','Find an object'),el('p','Search literal object IDs in the selected type. Matching is case-sensitive; leave the search empty to browse all objects, including those with no events.','muted'),field('Object ID contains',browserSearch),browserRun,browserStatus,browserRows,browserNav);
    history.append(el('h4','Object history'),el('p','Enter an exact object ID from the selected type. Values are recorded observations; 1970-01-01 denotes an initial value without a known time.','muted'),browser,field('Exact object ID',historyId),field('Exact attribute name (optional)',historyAttribute),historyOpen,eventOpen,historyStatus,historyRows,historyControls);
    const eventPanel=el('div');eventPanel.id='owgObjectEventHistory';
    const eventStatus=el('div',null,'muted');eventStatus.setAttribute('role','status');
    const eventRows=el('div'),eventPrevious=button('Previous recorded events','secondary'),eventNext=button('Next recorded events','secondary');
    const eventNav=el('div',null,'row');eventNav.append(eventPrevious,eventNext);
    const eventDetail=el('div');eventDetail.id='owgObjectEventDetail';
    const eventDetailTitle=el('h4'),eventDetailStatus=el('div',null,'muted'),eventDetailRows=el('div');eventDetailStatus.setAttribute('role','status');
    const evidenceJson=button('Download event evidence (JSON)','secondary'),evidenceCsv=button('Download event evidence (CSV)','secondary');
    evidenceJson.disabled=evidenceCsv.disabled=true;
    const evidenceStatus=el('div',null,'muted');evidenceStatus.setAttribute('role','status');
    eventDetail.append(eventDetailTitle,el('p','Object values use the latest retained timestamp at or before the event. Equal-time conflicting values are ambiguous; 1970-01-01 denotes an initial value without a known time. These observations do not verify business state.','muted'),eventDetailStatus,eventDetailRows,evidenceJson,evidenceCsv,el('p','Evidence downloads include event and object IDs, resource, retained attributes and linked objects. JSON keeps exact values; CSV escapes formula-like cells for spreadsheet review.','muted'),evidenceStatus);
    const participants=el('div');participants.id='owgObjectEventParticipants';
    const participantTitle=el('h4'),participantStatus=el('div',null,'muted'),participantRows=el('div');participantStatus.setAttribute('role','status');
    const participantPrevious=button('Previous linked objects','secondary'),participantNext=button('Next linked objects','secondary'),participantNav=el('div',null,'row');participantNav.append(participantPrevious,participantNext);
    participants.append(participantTitle,el('p','These objects share this recorded event; this does not establish a verified business relationship.','muted'),participantStatus,participantRows,participantNav);
    eventPanel.append(el('h4','Recorded events for this object'),el('p','These are stored event labels before activity mappings or hidden-activity filters. Equal timestamps do not establish business order; the event ID breaks ties. Qualifiers are supplied link labels.','muted'),eventStatus,eventRows,eventNav,eventDetail,participants);
    box.append(row,out,flatOut,attrOut,history,eventPanel,shared);
    let graph=null,flat=null,attrs=null,mapTurn=0;
    const flatCache=new Map(),attrCache=new Map();
    let historyTurn=0,historyRevision=null,historyOffset=0,historyFollowing=null;
    let eventTurn=0,eventRevision=null,eventOffset=0,eventFollowing=null;
    let eventDetailTurn=0;
    const clearEventDetail=()=>{++eventDetailTurn;eventDetailStatus.textContent='';eventDetailRows.replaceChildren();evidenceStatus.textContent='';evidenceJson.disabled=evidenceCsv.disabled=true;show(eventDetail,false);};
    let participantTurn=0,participantEvent='',participantRevision=null,participantIndex=0,participantFollowing=null,participantCursors=[null];
    const clearParticipants=()=>{++participantTurn;participantEvent='';participantRevision=null;participantIndex=0;participantFollowing=null;participantCursors=[null];participantRows.replaceChildren();participantStatus.textContent='';participantPrevious.disabled=participantNext.disabled=true;show(participants,false);};
    const clearObjectEvents=()=>{++eventTurn;eventRevision=null;eventOffset=0;eventFollowing=null;eventStatus.textContent='';eventRows.replaceChildren();eventPrevious.disabled=eventNext.disabled=true;clearParticipants();clearEventDetail();show(eventPanel,false);};
    const clearAttributeHistory=()=>{++historyTurn;historyRevision=null;historyOffset=0;historyFollowing=null;historyStatus.textContent='';historyRows.replaceChildren();historyPrevious.disabled=historyNext.disabled=true;};
    const clearObjectHistory=()=>{clearAttributeHistory();historyAttribute.value='';clearObjectEvents();};
    clearObjectHistory();historyId.oninput=clearObjectHistory;
    historyAttribute.oninput=clearAttributeHistory;
    async function loadObjectHistory(offset){
      const ticket=++historyTurn,selected=pick.value,object=historyId.value,attribute=historyAttribute.value;
      const active=()=>current()&&ticket===historyTurn&&pick.value===selected&&historyId.value===object&&historyAttribute.value===attribute;
      historyPrevious.disabled=historyNext.disabled=true;historyStatus.textContent='Loading attribute values…';historyRows.replaceChildren();
      if(!object){historyStatus.textContent='Enter an exact object ID.';return;}
      if(Array.from(attribute).length>200){historyStatus.textContent='Use at most 200 characters for the attribute name.';return;}
      const query=new URLSearchParams({object_type:selected,object_id:object,offset:String(offset),limit:'50'});
      if(attribute)query.set('attribute',attribute);
      if(historyRevision!==null)query.set('revision',String(historyRevision));
      try{
        const result=await getJSON(logPath('object-attribute-history').replace(/\?.*$/,'')+'?'+query);
        if(!active())return;
        historyRevision=result.log_revision;historyOffset=offset;historyFollowing=result.next_offset;
        historyStatus.textContent=result.total_values?'Showing '+(offset+1).toLocaleString()+'–'+(offset+result.values.length).toLocaleString()+' of '+Number(result.total_values).toLocaleString()+' retained attribute values.':attribute?'No retained timed values for this attribute.':'No retained timed values for this object.';
        if(result.values.length)historyRows.replaceChildren(table(['Attribute','Recorded from (UTC)','Value'],result.values.map(v=>[v.name,v.valid_from,v.value])));
        historyPrevious.disabled=offset===0;historyNext.disabled=historyFollowing===null;
      }catch(error){if(active()){historyRevision=null;historyStatus.textContent=error.message;}}
    }
    historyOpen.onclick=()=>{historyRevision=null;loadObjectHistory(0);};
    historyPrevious.onclick=()=>loadObjectHistory(Math.max(0,historyOffset-50));
    historyNext.onclick=()=>loadObjectHistory(historyFollowing);
    async function loadObjectEvents(offset){
      const ticket=++eventTurn,selected=pick.value,object=historyId.value;
      const active=()=>current()&&ticket===eventTurn&&pick.value===selected&&historyId.value===object;
      clearParticipants();clearEventDetail();
      show(eventPanel,true);
      eventPrevious.disabled=eventNext.disabled=true;eventStatus.textContent='Loading recorded events…';eventRows.replaceChildren();
      if(!object){eventStatus.textContent='Enter an exact object ID.';return;}
      const query=new URLSearchParams({object_type:selected,object_id:object,offset:String(offset),limit:'50'});
      if(eventRevision!==null)query.set('revision',String(eventRevision));
      try{
        const result=await getJSON(logPath('object-event-history').replace(/\?.*$/,'')+'?'+query);
        if(!active())return;
        eventRevision=result.log_revision;eventOffset=offset;eventFollowing=result.next_offset;
        eventStatus.textContent=result.total_events?'Showing '+(offset+1).toLocaleString()+'–'+(offset+result.events.length).toLocaleString()+' of '+Number(result.total_events).toLocaleString()+' recorded events.':'No retained events are linked to this object.';
        if(result.events.length)eventRows.replaceChildren(table(['Event ID','Activity','Timestamp (UTC)','Link qualifiers','Review'],result.events.map(e=>{
          const inspect=button('Inspect linked objects','secondary');inspect.setAttribute('aria-label','Inspect objects linked to event '+JSON.stringify(e.event_id));
          inspect.onclick=()=>{clearEventDetail();clearParticipants();participantEvent=e.event_id;participantRevision=result.log_revision;participantTitle.textContent='Objects linked to event '+e.event_id;show(participants,true);loadParticipants(0);};
          const detail=button('Review event details','secondary');detail.setAttribute('aria-label','Review details for event '+JSON.stringify(e.event_id));
          detail.onclick=()=>{clearParticipants();loadEventDetail(e.event_id,result.log_revision);};
          const actions=el('div',null,'row');actions.append(detail,inspect);
          return [e.event_id,e.activity,e.timestamp,JSON.stringify(e.qualifiers),actions];
        })));
        eventPrevious.disabled=offset===0;eventNext.disabled=eventFollowing===null;
      }catch(error){if(active()){eventRevision=null;eventStatus.textContent=error.message;}}
    }
    eventOpen.onclick=()=>{eventRevision=null;loadObjectEvents(0);};
    eventPrevious.onclick=()=>loadObjectEvents(Math.max(0,eventOffset-50));
    eventNext.onclick=()=>loadObjectEvents(eventFollowing);
    async function loadEventDetail(event,basis){
      const ticket=++eventDetailTurn,selected=pick.value,object=historyId.value;
      const active=()=>current()&&ticket===eventDetailTurn&&pick.value===selected&&historyId.value===object;
      evidenceJson.disabled=evidenceCsv.disabled=true;evidenceStatus.textContent='';
      eventDetailTitle.textContent='Event details · '+event;eventDetailRows.replaceChildren();eventDetailStatus.textContent='Loading event details…';show(eventDetail,true);
      const query=new URLSearchParams({object_type:selected,object_id:object,event_id:event,revision:String(basis)});
      try{
        const result=await getJSON(logPath('object-event-detail').replace(/\?.*$/,'')+'?'+query);
        if(!active())return;
        eventDetailStatus.textContent='Recorded event details for '+object+'.';
        const labels={known:'Recorded',ambiguous:'Conflicting values',before_first_value:'Before first recorded value',missing_history:'No timed history'};
        eventDetailRows.replaceChildren(el('p','Resource: '+(result.resource||'Not recorded'),'muted'),el('h4','Event attributes'),
          result.event_attributes.length?table(['Attribute','Value'],result.event_attributes.map(a=>[a.name,a.value])):el('p','No retained event attributes.','muted'),
          el('h4','Object attribute values at this event'),
          result.object_attribute_states.length?table(['Attribute','Status','Recorded from (UTC)','Value or conflicting evidence','Next recorded (UTC)','History'],result.object_attribute_states.map(a=>{
            const evidence=a.status==='ambiguous'?JSON.stringify(a.evidence_values)+(a.evidence_values_truncated?' (showing '+a.evidence_values.length+' of '+a.evidence_value_count+' values)':''):(a.value===null?'—':a.value);
            const review=button('Review attribute history','secondary');review.setAttribute('aria-label','Review history for attribute '+JSON.stringify(a.name));
            review.onclick=()=>{historyAttribute.value=a.name;clearAttributeHistory();historyRevision=basis;loadObjectHistory(0);historyStatus.tabIndex=-1;historyStatus.focus();};
            return [a.name,labels[a.status]||a.status,a.valid_from||'—',evidence,a.next_recorded_at||'—',review];
          })):el('p','No retained object attributes.','muted'));
        const downloadEvidence=async format=>{
          if(!active())return;
          evidenceJson.disabled=evidenceCsv.disabled=true;evidenceStatus.textContent='Preparing event evidence…';
          const params=new URLSearchParams({object_type:selected,object_id:object,event_id:event,revision:String(basis),format});
          try{
            const response=await api(logPath('object-event-evidence').replace(/\?.*$/,'')+'?'+params);
            const blob=await response.blob();if(!active())return;
            downloadBlob(blob,format==='json'?'object-event-evidence.json':'object-event-evidence.review.csv');
            evidenceStatus.textContent='Downloaded event evidence.';
          }catch(error){if(active())evidenceStatus.textContent=error.message;}
          finally{if(active())evidenceJson.disabled=evidenceCsv.disabled=false;}
        };
        evidenceJson.onclick=()=>downloadEvidence('json');evidenceCsv.onclick=()=>downloadEvidence('csv-review');
        evidenceJson.disabled=evidenceCsv.disabled=false;
      }catch(error){if(active())eventDetailStatus.textContent=error.message;}
    }
    async function loadParticipants(index){
      const ticket=++participantTurn,selected=pick.value,object=historyId.value,event=participantEvent,basis=participantRevision;
      const active=()=>current()&&ticket===participantTurn&&pick.value===selected&&historyId.value===object&&participantEvent===event;
      participantPrevious.disabled=participantNext.disabled=true;participantRows.replaceChildren();participantStatus.textContent='Loading linked objects…';
      const query=new URLSearchParams({object_type:selected,object_id:object,event_id:event,revision:String(basis),limit:'50'});
      if(participantCursors[index]!==null)query.set('after',participantCursors[index]);
      try{
        const result=await getJSON(logPath('object-event-participants').replace(/\?.*$/,'')+'?'+query);
        if(!active())return;
        participantIndex=index;participantFollowing=result.next_after;
        const start=index*50;participantStatus.textContent='Showing '+(start+1).toLocaleString()+'–'+(start+result.objects.length).toLocaleString()+' of '+Number(result.total_objects).toLocaleString()+' linked objects.';
        participantRows.replaceChildren(table(['Object ID','Object type','Link qualifiers','History'],result.objects.map(item=>{
          const open=button('Review object events','secondary');open.setAttribute('aria-label','Review recorded events for '+JSON.stringify(item.object_id));
          open.onclick=()=>{
            if(![...pick.options].some(option=>option.value===item.object_type)){participantStatus.textContent='The linked object type is no longer available; reload the log.';return;}
            if(pick.value!==item.object_type){pick.value=item.object_type;pick.dispatchEvent(new Event('change'));}else clearObjectHistory();
            historyId.value=item.object_id;eventRevision=basis;loadObjectEvents(0);
          };
          return [item.object_id,item.object_type,JSON.stringify(item.qualifiers),open];
        })));
        participantPrevious.disabled=index===0;participantNext.disabled=participantFollowing===null;
      }catch(error){if(active())participantStatus.textContent=error.message;}
    }
    participantPrevious.onclick=()=>loadParticipants(participantIndex-1);
    participantNext.onclick=()=>{participantCursors[participantIndex+1]=participantFollowing;loadParticipants(participantIndex+1);};
    let browserTurn=0,browserRevision=null,browserIndex=0,browserFollowing=null,browserCursors=[null];
    const clearObjectBrowser=()=>{++browserTurn;browserRevision=null;browserIndex=0;browserFollowing=null;browserCursors=[null];browserStatus.textContent='';browserRows.replaceChildren();browserPrevious.disabled=browserNext.disabled=true;};
    clearObjectBrowser();browserSearch.oninput=clearObjectBrowser;
    async function loadObjects(index){
      const ticket=++browserTurn,selected=pick.value,search=browserSearch.value;
      const active=()=>current()&&ticket===browserTurn&&pick.value===selected&&browserSearch.value===search;
      browserPrevious.disabled=browserNext.disabled=true;browserRows.replaceChildren();
      if(Array.from(search).length>200){browserStatus.textContent='Use at most 200 characters for the object ID search.';return;}
      browserStatus.textContent='Loading objects…';
      const query=new URLSearchParams({object_type:selected,search,limit:'25'});
      if(browserCursors[index]!==null)query.set('after',browserCursors[index]);
      if(browserRevision!==null)query.set('revision',String(browserRevision));
      try{
        const result=await getJSON(logPath('object-browser').replace(/\?.*$/,'')+'?'+query);
        if(!active())return;
        browserRevision=result.log_revision;browserIndex=index;browserFollowing=result.next_after;
        const start=index*25;browserStatus.textContent=result.total_objects?'Showing '+(start+1).toLocaleString()+'–'+(start+result.objects.length).toLocaleString()+' of '+Number(result.total_objects).toLocaleString()+' matching objects.':'No matching objects.';
        if(result.objects.length)browserRows.replaceChildren(table(['Object ID','Linked events','Timed values','History'],result.objects.map(item=>{
          const open=button('Review history','secondary');open.setAttribute('aria-label','Review attribute history for '+JSON.stringify(item.object_id));
          open.onclick=()=>{historyId.value=item.object_id;clearObjectHistory();historyRevision=browserRevision;loadObjectHistory(0);};
          const events=button('Review events','secondary');events.setAttribute('aria-label','Review recorded events for '+JSON.stringify(item.object_id));
          events.onclick=()=>{historyId.value=item.object_id;clearObjectHistory();eventRevision=browserRevision;loadObjectEvents(0);};
          const actions=el('div',null,'row');actions.append(open,events);
          return [item.object_id,Number(item.linked_events).toLocaleString(),Number(item.timed_values).toLocaleString(),actions];
        })));
        browserPrevious.disabled=index===0;browserNext.disabled=browserFollowing===null;
      }catch(error){if(active()){browserRevision=null;browserStatus.textContent=error.message;}}
    }
    browserRun.onclick=()=>{clearObjectBrowser();loadObjects(0);};
    browserPrevious.onclick=()=>loadObjects(browserIndex-1);
    browserNext.onclick=()=>{browserCursors[browserIndex+1]=browserFollowing;loadObjects(browserIndex+1);};
    const renderAttrs=()=>{
      const type=attrs&&(attrs.object_types||[]).find(t=>t.object_type===pick.value);
      if(!type){attrOut.replaceChildren(...(attrs?[el('p','No timed object attributes are recorded for this type.','muted')]:[]));return;}
      const list=el('ul');list.id='owgEventLogObjectAttributes';attributeChangeSummary(type).forEach(x=>list.appendChild(el('li',x)));
      attrOut.replaceChildren(el('h4','Attributes of '+type.object_type+' over time'),list,
        ...(attrs.stored_value_comparison_complete===false?[el('p','How many events see another value than the stored one is unknown within the analysis limits for this log.','muted')]:[]),
        el('p',attrs.interpretation,'muted'));
    };
    // Filled on its own so late diagnostics never reset an open map selection or case browser.
    const renderFlat=()=>{
      const flatType=flat&&(flat.object_types||[]).find(t=>t.object_type===pick.value);
      if(!flatType){flatOut.replaceChildren();return;}
      const list=el('ul');list.id='owgEventLogFlattening';flatteningSummary(flatType).forEach(x=>list.appendChild(el('li',x)));
      flatOut.replaceChildren(el('h4','Analysing '+flatType.object_type+' as the case'),list,
        ...(flat.divergence_explanation_complete===false?[el('p','Which other objects explain repeated activities is unknown within the analysis limits for this log.','muted')]:[]),
        el('p',flat.interpretation,'muted'));
    };
    const render=()=>{
      if(!graph)return;
      const type=(graph.object_types||[]).find(t=>t.object_type===pick.value);if(!type)return;
      const inspection=caseInspector(type.activities.map(a=>a.activity),{prefix:'owgEventLogObjectCases',caseType:type.object_type});
      inspection.node.querySelector('h3').textContent='Map case evidence · '+type.object_type;
      show(inspection.node,false);
      const selection=el('div');selection.id='owgEventLogObjectSelection';selection.tabIndex=-1;
      const chooseActivity=activity=>{
        const item=type.activities.find(a=>a.activity===activity.label);if(!item)return;
        const browse=button('Browse cases containing '+item.activity,'secondary');browse.onclick=()=>{show(inspection.node,true);inspection.activity(item.activity);};
        selection.replaceChildren(el('h4',item.activity),el('p',item.event_count+' recorded events across '+item.case_count+' '+type.object_type+' objects in the complete log.'),browse);selection.focus();
      };
      const chooseEdge=edge=>{
        const item=type.transitions.find(t=>t.from===edge.from&&t.to===edge.to);if(!item)return;
        const browse=button('Browse cases for adjacent transition','secondary');browse.onclick=()=>{show(inspection.node,true);inspection.transition([item.from,item.to]);};
        selection.replaceChildren(el('h4',item.from+' → '+item.to),el('p',item.transition_count+' recorded adjacent transitions across '+item.case_count+' '+type.object_type+' objects. Median elapsed gap '+duration(item.median_elapsed_gap_seconds)+'. Gaps are not measured labor or verified waiting.'),el('p',graph.ordering,'muted'),browse);selection.focus();
      };
      const parts=[table(['Objects','Events','Median events per object','Starts with','Ends with'],[[Number(type.objects).toLocaleString(),Number(type.events).toLocaleString(),type.median_events_per_object,
        Object.entries(type.start_activities).slice(0,3).map(([a,n])=>a+' ('+n+')').join(', '),Object.entries(type.end_activities).slice(0,3).map(([a,n])=>a+' ('+n+')').join(', ')]])];
      parts.push(el('p','Showing '+type.activities.length+' of '+type.activity_types+' activity types and '+type.transitions.length+' of '+type.transition_types+' transition types. Counts use the complete log for this object type; the map is bounded. A combined route may never occur in one case. '+graph.ordering,'muted'));
      const draw=graphContract()&&graphContract().drawObserved;
      if(draw&&type.activities.length){
        try{
          const start=Object.keys(type.start_activities)[0];
          const drawing=draw({activities:type.activities,transitions:type.transitions,cases:start?[{path:[start]}]:[]},chooseActivity,chooseEdge);
          drawing.id='owgEventLogObjectGraph';parts.push(drawing);
        }catch(_){parts.push(el('div','Map unavailable for this object type; transitions are listed below.','muted'));}
      }
      const transitionSearch=input('owgObjectMapTransitionSearch','search');
      const transitionPage=el('div');transitionPage.id='owgObjectMapTransitions';
      const transitionStatus=el('div',null,'muted');transitionStatus.id='owgObjectMapTransitionStatus';transitionStatus.setAttribute('role','status');
      const previous=button('Previous transitions','secondary'),next=button('Next transitions','secondary');
      const transitionNav=el('div',null,'row');transitionNav.append(previous,next);
      let transitionOffset=0;
      function renderTransitions(){
        const query=transitionSearch.value.toLocaleLowerCase();
        const matches=type.transitions.filter(t=>t.from.toLocaleLowerCase().includes(query)||t.to.toLocaleLowerCase().includes(query));
        const page=matches.slice(transitionOffset,transitionOffset+25);
        transitionStatus.textContent=(matches.length?'Showing '+(transitionOffset+1).toLocaleString()+'–'+(transitionOffset+page.length).toLocaleString()+' of ':'Showing 0 of ')+matches.length.toLocaleString()+' matching retained transitions. '+type.transitions.length.toLocaleString()+' of '+type.transition_types.toLocaleString()+' total transition types are retained in this bounded map.';
        transitionPage.replaceChildren(page.length?table(['From','To','Transitions','Objects','Median gap','Evidence'],page.map(t=>{
          const inspect=button('Inspect transition','secondary');inspect.setAttribute('aria-label','Inspect transition from '+JSON.stringify(t.from)+' to '+JSON.stringify(t.to));inspect.onclick=()=>chooseEdge(t);
          return [t.from,t.to,Number(t.transition_count).toLocaleString(),Number(t.case_count).toLocaleString(),duration(t.median_elapsed_gap_seconds),inspect];
        })):el('p','No matching retained transitions.','muted'));
        previous.disabled=transitionOffset===0;next.disabled=transitionOffset+25>=matches.length;
      }
      transitionSearch.oninput=()=>{transitionOffset=0;renderTransitions();};
      previous.onclick=()=>{transitionOffset=Math.max(0,transitionOffset-25);renderTransitions();};
      next.onclick=()=>{transitionOffset+=25;renderTransitions();};
      renderTransitions();
      parts.push(selection,field('Search retained transitions by activity',transitionSearch),transitionStatus,transitionPage,transitionNav);
      const links=(graph.relations||[]).filter(r=>r.from_type===type.object_type);
      if(graph.relations_calculation_complete===false)parts.push(el('p','Inter-object link counts are unknown within the analysis limits for this log. Lifecycle maps and case evidence remain available.','muted'));
      if(links.length)parts.push(table(['Linked to','Share of observed '+type.object_type+' objects','Mean links per linked object','Most linked'],links.map(r=>[r.to_type,pct(r.share_of_from_objects),r.mean_linked_per_object,r.max_linked_per_object])));
      parts.push(inspection.node);out.replaceChildren(...parts);
    };
    const loadDetails=(selected,ticket,type)=>{
      const active=()=>current()&&ticket===mapTurn&&pick.value===selected;
      const query='?'+new URLSearchParams({object_type:selected});
      flat=flatCache.get(selected)||null;attrs=attrCache.get(selected)||null;
      if(type&&Number(type.event_links)===0){flatOut.replaceChildren();}
      else if(flat){renderFlat();}
      else{
        flatOut.replaceChildren(el('p','Loading flattening context…','muted'));
        getJSON(logPath('object-flattening').replace(/\?.*$/,'')+query).then(result=>{
          if(!active())return;flatCache.set(selected,result);flat=result;renderFlat();
        }).catch(error=>{if(active())flatOut.replaceChildren(el('p',error.message,'muted'));});
      }
      if(attrs){renderAttrs();}
      else{
        attrOut.replaceChildren(el('p','Loading object attribute context…','muted'));
        getJSON(logPath('object-attributes').replace(/\?.*$/,'')+query).then(result=>{
          if(!active())return;attrCache.set(selected,result);attrs=result;renderAttrs();
        }).catch(error=>{if(active())attrOut.replaceChildren(el('p',error.message,'muted'));});
      }
    };
    const selectMap=async()=>{
      const ticket=++mapTurn,selected=pick.value;
      if(!graph||!current())return;
      const type=(state.objectTypes||[]).find(t=>t.object_type===selected);
      loadDetails(selected,ticket,type);
      if(type&&Number(type.event_links)===0){
        out.replaceChildren(el('p','This object type has no retained events, so there is no lifecycle map.','muted'));
        return;
      }
      if((graph.object_types||[]).some(t=>t.object_type===selected)){render();return;}
      out.replaceChildren(el('p','Loading the selected object type map…','muted'));
      try{
        const query=new URLSearchParams({object_type:selected});
        const selectedGraph=await getJSON(logPath('object-map').replace(/\?.*$/,'')+'?'+query);
        if(!current()||ticket!==mapTurn||pick.value!==selected)return;
        graph=selectedGraph;render();
      }catch(error){if(current()&&ticket===mapTurn&&pick.value===selected)out.replaceChildren(el('div',error.message,'muted'));}
    };
    showMap.onclick=selectMap;pick.onchange=()=>{clearObjectHistory();clearObjectBrowser();selectMap();};
    getJSON(logPath('object-map').replace(/\?.*$/,'')).then(async g=>{
      if(!current())return;
      if(!state.objectTypes.length){
        const types=await getJSON(logPath('object-types').replace(/\?.*$/,''));
        if(!current())return;
        state.objectTypes=types.object_types||[];
      }
      graph=g;setOptions(pick,(state.objectTypes||[]).map(t=>[t.object_type,(t.object_type.trim()===t.object_type?t.object_type:JSON.stringify(t.object_type))+' ('+Number(t.objects).toLocaleString()+')']));
      if(state.caseType)pick.value=state.caseType;
      browserRun.disabled=historyOpen.disabled=eventOpen.disabled=!pick.value;
      const touching=g.activities_touching_several_types||[];
      const sharedRows=el('div');sharedRows.id='owgObjectMapSharedActivities';
      const sharedStatus=el('div',null,'muted');sharedStatus.setAttribute('role','status');
      const sharedPrevious=button('Previous shared activities','secondary'),sharedNext=button('Next shared activities','secondary');
      const sharedNav=el('div',null,'row');sharedNav.append(sharedPrevious,sharedNext);
      let sharedOffset=0;
      const renderShared=()=>{
        const page=touching.slice(sharedOffset,sharedOffset+15),total=g.shared_activity_count??touching.length;
        sharedStatus.textContent='Showing '+(sharedOffset+1).toLocaleString()+'–'+(sharedOffset+page.length).toLocaleString()+' of '+touching.length.toLocaleString()+' retained shared activities. '+touching.length.toLocaleString()+' of '+total.toLocaleString()+' total shared activities are included.';
        sharedRows.replaceChildren(table(['Activity','Object types','Events'],page.map(a=>[a.activity,a.object_types.join(', '),Number(a.events).toLocaleString()])));
        sharedPrevious.disabled=sharedOffset===0;sharedNext.disabled=sharedOffset+15>=touching.length;
      };
      sharedPrevious.onclick=()=>{sharedOffset=Math.max(0,sharedOffset-15);renderShared();};
      sharedNext.onclick=()=>{sharedOffset+=15;renderShared();};
      if(touching.length)renderShared();
      shared.replaceChildren(el('p','Showing '+g.object_types.length+' of '+g.object_type_count+' object types.','muted'),...(touching.length?[el('h4','Activities shared by several object types'),sharedStatus,sharedRows,sharedNav]:[]),
        ...((g.object_types||[]).length>1||state.objectTypes.length>1||g.log&&(g.log.object_relationships||['ocel','ocelxml'].includes(g.log.source_format))?[objectRuleSection(g),objectModelSection()]:[]),
        ...(g.log&&['ocel','ocelxml'].includes(g.log.source_format)?[objectStateCheckSection()]:[]));
      selectMap();
    }).catch(error=>{if(current())out.replaceChildren(el('div',error.message,'muted'));});
    return box;
  }

  function objectRelationshipSection(){
    const box=section('Supplied object relationships');box.id='owgObjectRelationships';box.style.minWidth='0';
    const generation=state.generation,logId=state.logId,current=()=>box.isConnected&&generation===state.generation;
    box.append(el('p','These directed links were supplied in the log. They are separate from shared-event associations, do not merge case histories, and do not establish causality or when a relationship was valid. Counts describe retained assertions, not executions.'));
    const object=input('owgObjectRelationObject','text','All objects'),sourceType=input('owgObjectRelationSourceType','text','All source types'),targetType=input('owgObjectRelationTargetType','text','All target types');
    for(const control of [object,sourceType,targetType]){control.maxLength=200;control.style.maxWidth='100%';}
    const direction=select('owgObjectRelationDirection',[['both','Incoming and outgoing'],['outgoing','Outgoing'],['incoming','Incoming']]);direction.disabled=true;
    const exact=input('owgObjectRelationExactQualifier','checkbox'),qualifier=input('owgObjectRelationQualifier','text','Exact relationship label');qualifier.maxLength=160;qualifier.style.maxWidth='100%';
    const limit=select('owgObjectRelationLimit',[['25','25'],['50','50'],['100','100'],['200','200']]);limit.value='50';
    const showRows=button('Show relationships','secondary');showRows.id='owgObjectRelationRun';
    const previous=button('Previous page','secondary'),next=button('Next page','secondary');previous.id='owgObjectRelationPrevious';next.id='owgObjectRelationNext';previous.disabled=next.disabled=true;
    const controls=el('div',null,'row');controls.style.alignItems='end';controls.append(field('Object ID (optional)',object),field('Direction for selected object',direction),field('Source type (optional)',sourceType),field('Target type (optional)',targetType),field('Match exact relationship label',exact),field('Relationship label (empty is a valid exact label)',qualifier),field('Rows per page',limit),showRows,previous,next);
    const statusLine=el('p');statusLine.id='owgObjectRelationStatus';statusLine.setAttribute('role','status');statusLine.setAttribute('aria-live','polite');
    const groups=el('details');groups.id='owgObjectRelationGroups';groups.append(el('summary','Supplied relationship groups'));
    const groupRows=el('div');groupRows.style.overflowX='auto';groups.append(groupRows);
    const drawing=el('div');drawing.id='owgObjectRelationDrawing';drawing.style.maxWidth='100%';
    const rowsOut=el('div');rowsOut.id='owgObjectRelationRows';rowsOut.style.cssText='overflow-x:auto;max-width:100%';
    const evidence=el('div');evidence.id='owgObjectRelationEvidence';evidence.setAttribute('aria-live','polite');
    const traceHeading=el('h4','Follow related objects (up to three hops)');
    const traceNote=el('p','Trace links in the retained OCEL relationship graph. This is a bounded navigation view, not a reconstructed case or validated handoff. Select one literal object ID above first. The direction and optional exact qualifier filter above also apply here.','muted');
    const traceHops=select('owgObjectRelationTraceHops',[['1','1 hop'],['2','2 hops'],['3','3 hops']]);traceHops.value='2';
    const traceTarget=input('owgObjectRelationTraceTarget','text','Optional exact destination object');traceTarget.maxLength=200;traceTarget.style.maxWidth='100%';
    const traceRun=button('Trace related objects','secondary');traceRun.id='owgObjectRelationTraceRun';traceRun.disabled=true;
    const traceStatus=el('p');traceStatus.id='owgObjectRelationTraceStatus';traceStatus.setAttribute('role','status');traceStatus.setAttribute('aria-live','polite');
    const traceView=el('div');traceView.id='owgObjectRelationTraceResult';traceView.style.cssText='overflow-x:auto;max-width:100%';
    const traceControls=el('div',null,'row');traceControls.style.alignItems='end';traceControls.append(field('Traversal depth',traceHops),field('Target object ID (optional)',traceTarget),traceRun);
    box.append(controls,statusLine,groups,drawing,rowsOut,evidence,
      traceHeading,traceNote,traceControls,traceStatus,traceView);
    let requestVersion=0,nextCursor=null,bookmarks=[null];
    const base='/v1/event-logs/'+encodeURIComponent(logId);
    const literal=value=>value===''?'(unqualified)':value.trim()!==value?JSON.stringify(value):value;
    let traceVersion=0;
    function scopeChanged(){requestVersion++;traceVersion++;nextCursor=null;bookmarks=[null];previous.disabled=next.disabled=true;showRows.disabled=false;direction.disabled=object.value==='';traceRun.disabled=object.value==='';rowsOut.replaceChildren();drawing.replaceChildren();evidence.replaceChildren();traceView.replaceChildren();traceStatus.textContent=object.value?'Select Trace related objects to inspect more than one hop.':'Select an object for multi-hop tracing.';statusLine.textContent='Filters changed. Show relationships to refresh.';}
    for(const control of [object,sourceType,targetType,direction,exact,qualifier,limit]){
      control.addEventListener(control.tagName==='INPUT'&&control.type==='text'?'input':'change',scopeChanged);
    }
    traceTarget.addEventListener('input',()=>{traceVersion++;traceRun.disabled=object.value==='';traceView.replaceChildren();traceStatus.textContent='Target changed. Trace again.';});
    traceHops.addEventListener('change',()=>{
      traceVersion++;traceRun.disabled=object.value==='';traceView.replaceChildren();
      traceStatus.textContent='Traversal depth changed. Trace again for the selected object.';
    });
    async function inspect(selected,turn){
      evidence.replaceChildren(el('h4','Current linked log events for '+literal(selected.object_id)));
      if(!selected.observed_events){evidence.append(el('p','No retained events are linked to this object. Its supplied object relationships remain visible; no lifecycle steps are inferred.'));return;}
      try{
        const response=await(await api(base+'/case-events/query?case_type='+encodeURIComponent(selected.object_type),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({case_id:selected.object_id,limit:20})})).json();
        if(!current()||turn!==requestVersion)return;
        evidence.append(table(['Activity','Timestamp','Resource'],response.events.map(event=>[event.activity,event.timestamp,event.resource||'—'])),el('p','Showing '+response.events.length+' linked events. '+(response.ordering||'Timestamp order is not proof of causality.'),'muted'));
      }catch(error){if(current()&&turn===requestVersion)evidence.append(el('p',error.message,'muted'));}
    }
    function choose(id){if(!current())return;object.value=id;direction.value='both';scopeChanged();load().catch(()=>{});}
    function objectButton(id){const node=button(literal(id),'secondary');node.style.cssText='white-space:pre-wrap;overflow-wrap:anywhere;max-width:16rem';node.setAttribute('aria-label','Inspect object '+id);node.onclick=()=>choose(id);return node;}
    function draw(response){
      drawing.replaceChildren();const selected=response.selected_object;
      if(!selected){drawing.append(el('p','Choose an object in the table to inspect its direct neighbors and linked log events.','muted'));return;}
      const all=[...new Set(response.rows.flatMap(row=>[row.source_id,row.target_id]))].filter(id=>id!==selected.object_id),neighbors=all.slice(0,12);
      const positions=new Map([[selected.object_id,[410,220]]]);neighbors.forEach((id,index)=>{const angle=2*Math.PI*index/Math.max(1,neighbors.length);positions.set(id,[410+300*Math.cos(angle),220+165*Math.sin(angle)]);});
      const shown=response.rows.filter(row=>positions.has(row.source_id)&&positions.has(row.target_id)).slice(0,24);
      const note=el('p','Direct assertions on this page: diagram shows '+shown.length+' of '+response.rows.length+' links and '+neighbors.length+' of '+all.length+' neighbor objects. The table retains every row on this page. Arrows follow supplied direction.','muted');drawing.append(note);
      const ns='http://www.w3.org/2000/svg',svg=(name,attrs={},text)=>{const node=document.createElementNS(ns,name);Object.entries(attrs).forEach(([key,value])=>node.setAttribute(key,String(value)));if(text!==undefined)node.textContent=text;return node;};
      const graph=svg('svg',{viewBox:'0 0 820 440',role:'group','aria-label':'Direct supplied object relationships for '+selected.object_id});graph.style.cssText='width:100%;height:auto;display:block';
      const markerId='owgO2OArrow'+generation,defs=svg('defs'),marker=svg('marker',{id:markerId,viewBox:'0 0 10 10',refX:9,refY:5,markerWidth:6,markerHeight:6,orient:'auto-start-reverse'});marker.append(svg('path',{d:'M 0 0 L 10 5 L 0 10 z',fill:'#44516b'}));defs.append(marker);graph.append(defs);
      shown.forEach((row,index)=>{
        const [sx,sy]=positions.get(row.source_id),[tx,ty]=positions.get(row.target_id),self=row.source_id===row.target_id;
        const distance=Math.hypot(tx-sx,ty-sy)||1,ux=(tx-sx)/distance,uy=(ty-sy)/distance,bend=(index%3-1)*16;
        const path=self?'M '+(sx+35)+' '+(sy-22)+' C '+(sx+100)+' '+(sy-95)+' '+(sx-100)+' '+(sy-95)+' '+(sx-35)+' '+(sy-22):'M '+(sx+ux*65)+' '+(sy+uy*24)+' Q '+((sx+tx)/2-uy*bend)+' '+((sy+ty)/2+ux*bend)+' '+(tx-ux*65)+' '+(ty-uy*24);
        const line=svg('path',{d:path,fill:'none',stroke:'#44516b','stroke-width':1.5,'marker-end':'url(#'+markerId+')','aria-hidden':'true'});line.append(svg('title',{},row.source_id+' → '+row.target_id+' · '+literal(row.qualifier)));graph.append(line);
        const text=svg('text',{x:self?sx:(sx+tx)/2-uy*bend,y:self?sy-75:(sy+ty)/2+ux*bend-5,'text-anchor':'middle','font-size':11,fill:'#26344d','aria-hidden':'true'},literal(row.qualifier).slice(0,30));graph.append(text);
      });
      for(const [id,[x,y]] of positions){
        const group=svg('g',{role:'button',tabindex:0,'aria-label':'Inspect object '+id,'data-owg-object':id});group.style.cursor='pointer';
        const rectangle=svg('rect',{x:x-70,y:y-22,width:140,height:44,rx:7,fill:id===selected.object_id?'#e5edff':'#f3f6fb',stroke:'#44516b','stroke-width':1.5});
        group.append(rectangle,svg('title',{},id),svg('text',{x,y:y+4,'text-anchor':'middle','font-size':12,fill:'#172841'},literal(id).length>23?literal(id).slice(0,22)+'…':literal(id)));
        group.onclick=()=>choose(id);group.onkeydown=event=>{if(event.key==='Enter'||event.key===' '){event.preventDefault();choose(id);}};
        group.onfocus=()=>rectangle.setAttribute('stroke-width','4');group.onblur=()=>rectangle.setAttribute('stroke-width','1.5');graph.append(group);
      }
      drawing.append(graph);
    }
    async function load(cursor=null){
      const turn=++requestVersion;showRows.disabled=true;previous.disabled=next.disabled=true;
      const spec={direction:object.value===''?'both':direction.value,limit:Number(limit.value)};
      for(const [key,control] of [['object_id',object],['source_type',sourceType],['target_type',targetType]])if(control.value!=='')spec[key]=control.value;
      if(exact.checked)spec.qualifier=qualifier.value;if(cursor)spec.cursor=cursor;
      try{
        const response=await(await api(base+'/object-relationships/query',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(spec)})).json();
        if(!current()||turn!==requestVersion)return;
        nextCursor=response.next_cursor;next.disabled=!nextCursor;previous.disabled=bookmarks.length<=1;
        statusLine.textContent='Page '+bookmarks.length+': '+response.rows.length+' of '+Number(response.matching_relationships).toLocaleString()+' matching retained assertions. Static supplied links; no case joins or causal order inferred.';
        rowsOut.replaceChildren(table(['Source object','Source type','Relationship label','Target object','Target type','Source log events','Target log events'],response.rows.map(row=>[objectButton(row.source_id),row.source_type,literal(row.qualifier),objectButton(row.target_id),row.target_type,row.source_observed_events,row.target_observed_events])));
        draw(response);evidence.replaceChildren();if(response.selected_object)await inspect(response.selected_object,turn);
      }catch(error){if(current()&&turn===requestVersion){rowsOut.replaceChildren();drawing.replaceChildren();evidence.replaceChildren();nextCursor=null;bookmarks=[null];statusLine.textContent=error.message;}}
      finally{if(current()&&turn===requestVersion)showRows.disabled=false;}
    }
    traceRun.onclick=async()=>{
      if(!object.value||!current())return;
      const turn=++traceVersion;
      traceRun.disabled=true;traceView.replaceChildren();
      traceStatus.textContent='Tracing bounded retained relationships locally…';
      const spec={object_id:object.value,direction:direction.value,
        max_hops:Number(traceHops.value),max_nodes:60,max_edges:100};
      if(traceTarget.value!=='')spec.target_object_id=traceTarget.value;
      if(exact.checked)spec.qualifier=qualifier.value;
      try{
        const response=await(await api(base+'/object-relationships/trace',{method:'POST',
          headers:{'Content-Type':'application/json'},body:JSON.stringify(spec)})).json();
        if(!current()||turn!==traceVersion)return;
        traceStatus.textContent=Number(response.shown_nodes)+' objects and '+
          Number(response.shown_edges)+' original relationship assertions through '+
          Number(response.hops_visited)+' hop(s)'+
          (response.truncated?' — limited: '+String(response.truncation_reason).replaceAll('_',' '):' — selected depth fully traversed within the retained graph')+
          '. This does not verify case membership or causality.';
        const route=response.target_route,routeSection=el('section');routeSection.id='owgObjectRelationTargetRoute';
        if(route){
          routeSection.append(el('h5','Route to selected target'));
          if(route.status==='reached'){
            routeSection.append(el('p',route.shortest_hops+' hops · '+(route.route_count_complete?'':'at least ')+
              route.shortest_assertion_routes+' shortest assertion route(s). One deterministic example is shown.'));
            if(route.example_route.length)routeSection.append(table(['From','Traversal','Original source','Qualifier','Original target','To'],
              route.example_route.map(e=>[objectButton(e.from_id),e.traversal,objectButton(e.source_id),literal(e.qualifier),objectButton(e.target_id),objectButton(e.to_id)])));
            else routeSection.append(el('p','The target is the selected starting object.'));
          }else routeSection.append(el('p',route.status==='unknown_due_to_limit'?
            'Target not reached in the bounded trace; limits prevent a conclusion.':'Target not reached within the selected depth and direction in the retained graph.'));
          routeSection.append(el('p','Assertion paths are not evidence of a causal handoff, temporal validity or a shared business case.','muted'));
        }
        traceView.replaceChildren(...(route?[routeSection]:[]),
          el('p','Objects: source IDs and types as imported, with the shortest displayed hop distance.','muted'),
          table(['Distance','Object ID','Object type'],(response.nodes||[]).map(n=>[
            n.hop,objectButton(n.object_id),n.object_type
          ])),
          el('p','Links: their original direction and literal qualifier are preserved; no new links or event connections are inferred.','muted'),
          table(['First seen hop','Source','Relationship label','Target'],(response.edges||[]).map(e=>[
            e.encountered_at_hop,objectButton(e.source_id),literal(e.qualifier),objectButton(e.target_id)
          ]))
        );
      }catch(error){
        if(current()&&turn===traceVersion){traceView.replaceChildren();traceStatus.textContent=error.message||'Relationship trace unavailable.';}
      }finally{
        if(current()&&turn===traceVersion)traceRun.disabled=object.value==='';
      }
    };
    showRows.onclick=()=>{bookmarks=[null];load().catch(()=>{});};
    next.onclick=()=>{if(nextCursor){bookmarks.push(nextCursor);load(nextCursor).catch(()=>{});}};
    previous.onclick=()=>{if(bookmarks.length>1){bookmarks.pop();load(bookmarks[bookmarks.length-1]).catch(()=>{});}};
    let groupVersion=0,groupRevision=null,groupOffset=0;
    async function loadGroups(offset=0){
      const turn=++groupVersion;
      groupRows.replaceChildren(el('p','Loading relationship groups…','muted'));
      try{
        const query=offset?'?offset='+offset+'&revision='+groupRevision:'';
        const profile=await getJSON(base+'/object-relationships'+query);
        if(!current()||turn!==groupVersion)return;
        groupRevision=profile.revision;groupOffset=offset;
        const previousGroups=button('Previous groups','secondary'),nextGroups=button('Next groups','secondary');
        previousGroups.id='owgObjectRelationGroupsPrevious';nextGroups.id='owgObjectRelationGroupsNext';
        previousGroups.disabled=offset===0;nextGroups.disabled=profile.groups_next_offset==null;
        previousGroups.onclick=()=>loadGroups(Math.max(0,groupOffset-200));
        nextGroups.onclick=()=>loadGroups(profile.groups_next_offset);
        groupRows.replaceChildren(el('p','Retained assertions: '+Number(profile.retained_relationships).toLocaleString()+'. Showing '+(profile.groups.length?offset+1:0)+'–'+(offset+profile.groups.length)+' of '+profile.groups_total+' relationship groups.','muted'),table(['Source type','Relationship label','Target type','Assertions','Inspect'],profile.groups.map(group=>{
          const inspect=button('Inspect group','secondary');inspect.onclick=()=>{object.value='';sourceType.value=group.source_type;targetType.value=group.target_type;exact.checked=true;qualifier.value=group.qualifier;scopeChanged();load().catch(()=>{});};
          return [group.source_type,literal(group.qualifier),group.target_type,group.relationships,inspect];
        })),previousGroups,nextGroups);
        if(requestVersion===0)load().catch(()=>{});
      }catch(error){
        if(!current()||turn!==groupVersion)return;
        const restart=button('Reload relationship groups','secondary');restart.onclick=()=>loadGroups();
        groupRows.replaceChildren(el('p',error.message,'muted'),restart);
      }
    }
    loadGroups();
    return box;
  }
  const sections=Object.freeze({objectMapSection,objectRelationshipSection});
  window.__owgEventLogObjectModel=Object.freeze({objectRule,objectModelArcs,objectModelText});
  window.owgEventLogObjectReview={bind};
  window.owgDashboardModules?.publishContract?.('event-log','event-log-object-review-v1',window.owgEventLogObjectReview);
})();
