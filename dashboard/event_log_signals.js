/* Event-log signals: saved signal rules, signal packs, evaluation and review.
 * Split from event_log_workspace.js without behavior change. The workspace
 * binds its shared helpers through the versioned event-log-signals-v1 contract;
 * this file has no other access to workspace state. */
(function(){
  'use strict';
  // Workspace helpers, bound by the event-log workspace before rendering.
  let el,state,button,field,input,api,table,show,select,getJSON,duration,refreshLogs,pct,status,analyse,section,globalCohort,filterOn,exportButtons,activityLabelLookup;
  const KIT=["el","state","button","field","input","api","table","show","select","getJSON","duration","refreshLogs","pct","status","analyse","section","globalCohort","filterOn","exportButtons","activityLabelLookup"];
  function bind(kit){
    const missing=KIT.filter(name=>!kit||kit[name]===undefined);
    if(missing.length)throw new Error('Event-log workspace helpers missing: '+missing.join(', '));
    ({el,state,button,field,input,api,table,show,select,getJSON,duration,refreshLogs,pct,status,analyse,section,globalCohort,filterOn,exportButtons,activityLabelLookup}=kit);
    return sections;
  }
  function newCaseChange(signal){
    if(signal.new_cases_since_last_evaluation!==null&&signal.new_cases_since_last_evaluation!==undefined)
      return Number(signal.new_cases_since_last_evaluation).toLocaleString();
    const c=signal.new_cases_comparison;
    if(!c||c.reason==='first_check')return 'first check';
    if(c.lower_bound!==null&&c.upper_bound!==null)
      return Number(c.lower_bound).toLocaleString()+'–'+Number(c.upper_bound).toLocaleString()+' (bounded history)';
    return 'unknown (bounded history)';
  }
  function signalValueText(signal){
    const {when,value}=signal;
    if(when.kind==='due_date')return value===null?'—':when.metric==='late_share'?pct(value)+' late':Number(value).toLocaleString()+' overdue';
    if(when.kind==='conformance')return value===null?'—':pct(value)+' of '+Number(signal.conformance.cases).toLocaleString()+' cases';
    if(when.kind==='kpi'){
      if(value===null)return '—';
      if(when.metric.endsWith('_rate'))return pct(value);
      return when.metric==='case_count'?Number(value).toLocaleString():duration(value);
    }
    return Number(signal.matching_cases).toLocaleString()+(signal.matching_cases===1?' case':' cases');
  }
  function signalEvidenceLinks(signal,inspection){
    const node=el('div');
    const cases=signal.evidence_cases||[];
    const caseList=entries=>{
      const list=el('ul');
      for(const item of entries){
        const row=el('li');
        const open=button('Open case '+item.case_id,'secondary');
        open.onclick=()=>inspection.open(item.case_id,signal.case_notion);
        row.appendChild(open);
        if(signal.when.condition==='open_longer_than'&&item.age_since_first_event_seconds!==undefined){
          row.append(' Age '+duration(item.age_since_first_event_seconds)+', idle '+duration(item.idle_since_last_event_seconds)+'.');
        }
        list.appendChild(row);
      }
      return list;
    };
    if(cases.length)node.appendChild(caseList(cases.slice(0,5)));
    if(cases.length>5){
      const remaining=cases.length-5;
      const more=document.createElement('details');
      more.append(el('summary','Show '+remaining+' more '+(remaining===1?'case':'cases')),caseList(cases.slice(5)));
      node.appendChild(more);
    }
    if(signal.evidence_truncated){
      node.appendChild(el('div',Number(cases.length).toLocaleString()+' of '+Number(signal.matching_cases).toLocaleString()+
        ' matching cases are available as evidence here.','muted'));
    }
    return node;
  }
  function signalRule(values){
    const name=String(values.name||'').trim();if(!name)throw new Error('Name the signal.');
    const hours=Number(values.hours);
    if(values.kind==='kpi'){
      const rate=values.metric.endsWith('_rate');const raw=Number(values.threshold);
      if(String(values.threshold??'').trim()===''||!Number.isFinite(raw)||raw<0)throw new Error('Enter a threshold.');
      const when={kind:'kpi',metric:values.metric,operator:values.operator,threshold:rate?raw/100:values.metric==='case_count'?raw:Math.round(raw*3600)};
      if(values.metric==='sla_breach_rate'){if(!(hours>0))throw new Error('Enter the SLA in hours.');when.sla_seconds=Math.round(hours*3600);}
      return {name,when};
    }
    if(['contains_activity','lacks_activity'].includes(values.condition)&&
       (!values.activity||Array.from(values.activity).length>200))throw new Error('Choose an activity label of 1 to 200 characters.');
    const when={kind:'cases',condition:values.condition};
    const minimum=Number(values.minimumCases??1);
    if(!Number.isInteger(minimum)||minimum<1||minimum>1000000000)throw new Error('Enter a whole number of matching cases from 1 to 1,000,000,000.');
    if(minimum>1)when.minimum_cases=minimum;
    if(['duration_over','open_longer_than'].includes(values.condition)){if(!(hours>0))throw new Error('Enter the number of hours.');when.seconds=Math.round(hours*3600);}
    if(['contains_activity','lacks_activity'].includes(values.condition))when.activity=values.activity;
    if(values.condition==='open_longer_than'){if(values.pendingEnd)throw new Error('Add the entered end activity before continuing.');when.end_activities=values.ends;if(!when.end_activities.length)throw new Error('Add the activities that end a case.');}
    return {name,when};
  }

  function signalPackControls(logId,onImported){
    const node=document.createElement('details');node.id='owgSignalPack';
    node.appendChild(el('summary','Move signal rules between logs'));
    const generation=state.generation;
    const endpoint='/v1/event-logs/'+encodeURIComponent(logId)+'/signals/pack';
    const download=button('Download rule definitions','secondary');
    const file=input('owgSignalPackFile','file');file.accept='.json,application/json';
    const save=button('Import signal rules','secondary');save.disabled=true;
    const message=el('div',null,'muted');message.id='owgSignalPackStatus';message.setAttribute('role','status');
    const details=el('div');details.id='owgSignalPackPreview';
    const row=el('div',null,'row');row.append(download,field('Signal rules file',file),save);
    node.append(el('p','Download the rules for this log, including their case scopes. Importing a file adds rules without running checks or enabling alerts.','muted'),row,message,details);

    let revision=0,previewedBody=null;
    const current=ticket=>ticket===revision&&generation===state.generation&&node.isConnected;
    const send=async(path,body)=>(await api(endpoint+path,{method:'POST',
      headers:{'Content-Type':'application/json'},body})).json();
    download.onclick=async()=>{
      download.disabled=true;
      try{
        const blob=await (await api(endpoint)).blob();
        if(generation!==state.generation||!node.isConnected)return;
        const link=el('a');link.href=URL.createObjectURL(blob);link.download=logId+'-signals.json';
        document.body.appendChild(link);link.click();link.remove();
        setTimeout(()=>URL.revokeObjectURL(link.href),1000);
      }catch(error){if(generation===state.generation)message.textContent=error.message;}
      finally{download.disabled=false;}
    };
    file.onchange=async()=>{
      const ticket=++revision;
      previewedBody=null;save.disabled=true;details.replaceChildren();message.textContent='';
      const selected=file.files[0];
      if(!selected)return;
      if(selected.size>4*1024*1024){message.textContent='Choose a signal rules file no larger than 4 MiB.';return;}
      message.textContent='Checking signal rules…';
      try{
        const body=await selected.text();
        if(!current(ticket))return;
        const plan=await send('/preview',body);
        if(!current(ticket))return;
        message.textContent=plan.new_rules+' to add. '+plan.duplicates+' already present or repeated in the file.'+
          (plan.fits?'':' This log has room for '+plan.available_slots+' more rules.');
        if(plan.rules.length)details.replaceChildren(table(['Signal','Rule type','Case notion','Status'],plan.rules.map(rule=>[
          rule.name,rule.kind.replace(/_/g,' '),rule.case_type,rule.status==='new'?'Ready to add':'Duplicate'
        ])));
        if(plan.fits&&plan.new_rules){previewedBody=body;save.disabled=false;}
      }catch(error){if(current(ticket))message.textContent=error.message;}
    };
    save.onclick=async()=>{
      if(!previewedBody||generation!==state.generation)return;
      const ticket=++revision,body=previewedBody;
      previewedBody=null;file.disabled=true;save.disabled=true;
      message.textContent='Importing signal rules…';
      try{
        const result=await send('/import',body);
        if(!current(ticket))return;
        file.value='';details.replaceChildren();
        message.textContent=result.added+' rules added. '+result.duplicates+' duplicates skipped.';
        await onImported();
      }catch(error){
        if(current(ticket)){file.value='';details.replaceChildren();message.textContent=error.message;}
      }finally{if(current(ticket))file.disabled=false;}
    };
    return node;
  }

  function signalSection(activityNames,inspection){
    const box=section('Signals');box.id='owgEventLogSignals';
    box.appendChild(el('div','Save conditions to check this log against, such as a slow median or cases left open. Checking shows which signals hold now and which cases are new since the last check. Signals never execute business actions. Optional outbound counts-only alerts require separate opt-in below.','muted'));
    const name=input('owgSignalName','text','Signal name');name.maxLength=120;
    const kind=select('owgSignalKind',[['cases','Cases that…'],['kpi','A KPI that…']]);
    const condition=select('owgSignalCondition',[['open_longer_than','are open longer than'],['duration_over','take longer than'],['lacks_activity','never reach activity'],['contains_activity','contain activity'],['has_rework','have rework']]);
    const metric=select('owgSignalMetric',[['median_throughput_seconds','Median case time (hours)'],['p90_throughput_seconds','90th percentile case time (hours)'],['rework_rate','Share of cases with rework (%)'],['sla_breach_rate','Share of cases over an SLA (%)'],['case_count','Number of cases']]);
    const operator=select('owgSignalOperator',[['above','is above'],['below','is below']]);
    const threshold=input('owgSignalThreshold','number');threshold.min='0';threshold.step='any';
    const hours=input('owgSignalHours','number');hours.min='0';hours.step='any';
    const activity=select('owgSignalActivity',activityNames.slice(0,500).map(a=>[a,a]));
    const ends=input('owgSignalEnds','text','Choose or enter one exact activity');ends.maxLength=200;
    const endLabels=[],endList=el('ul');endList.id='owgSignalEndLabels';
    const addEnd=button('Add end activity','secondary');addEnd.id='owgSignalAddEnd';
    const endStatus=el('div',null,'muted');endStatus.setAttribute('role','status');
    const endOptions=document.createElement('datalist');endOptions.id='owgSignalEndsList';
    activityNames.slice(0,500).forEach(a=>{const option=document.createElement('option');option.value=a;endOptions.appendChild(option);});
    ends.setAttribute('list',endOptions.id);
    const minimum=input('owgSignalMinimumCases','number');minimum.min='1';minimum.max='1000000000';minimum.step='1';minimum.value='1';
    const activeSignalCohort=filterOn()?globalCohort():null;
    const signalScope=select('owgSignalScope',[['all','All cases'],['active','Current case filter']]);
    const scopeField=field('Cases to check',signalScope);show(scopeField,activeSignalCohort!==null);
    const add=button('Save signal','secondary');add.id='owgSignalAdd';
    const preview=button('Preview signal','secondary');preview.id='owgSignalPreview';
    const previewStatus=el('div',null,'muted');previewStatus.id='owgSignalPreviewStatus';previewStatus.setAttribute('role','status');
    const previewEvidence=el('div');previewEvidence.id='owgSignalPreviewEvidence';
    const evaluate=button('Check signals');evaluate.id='owgSignalEvaluate';
    const fields={condition:field('Condition',condition),metric:field('KPI',metric),operator:field('Comparison',operator),threshold:field('Threshold',threshold),hours:field('Hours',hours),activity:field('Activity',activity),ends:field('Activity that ends a case',ends),minimum:field('Minimum matching cases',minimum)};
    fields.ends.append(addEnd,endOptions,endList,endStatus);
    const sync=()=>{const k=kind.value==='kpi';show(fields.minimum,!k);show(fields.condition,!k);show(fields.metric,k);show(fields.operator,k);show(fields.threshold,k);
      show(fields.hours,k?metric.value==='sla_breach_rate':['duration_over','open_longer_than'].includes(condition.value));
      show(fields.activity,!k&&['contains_activity','lacks_activity'].includes(condition.value));show(fields.ends,!k&&condition.value==='open_longer_than');};
    kind.onchange=condition.onchange=metric.onchange=sync;sync();
    const activityExact=input('owgSignalActivityExact','text','Exact activity label (optional)');activityExact.maxLength=400;
    const activityLookup=activityLabelLookup(activityExact,{id:part=>'owgSignalActivity'+part,subject:'signal activity'});
    const activityNote=el('div','An exact label overrides the suggestion; matching is literal.','muted');
    fields.activity.append(field('Exact signal activity',activityExact),activityLookup.wrap,activityNote);
    let activitySuggestion=activity.value,addedActivity=null;
    activityExact.addEventListener('input',()=>{
      activityLookup.reset();
      if(addedActivity){addedActivity.remove();addedActivity=null;}
      const value=activityExact.value;
      if(value&&Array.from(value).length<=200){
        if(!Array.from(activity.options).some(option=>option.value===value)){
          addedActivity=document.createElement('option');addedActivity.value=value;addedActivity.textContent=value;activity.appendChild(addedActivity);
        }
        activity.value=value;activityNote.textContent='An exact label overrides the suggestion; matching is literal.';
      }else{
        activity.value=value?'':activitySuggestion;
        activityNote.textContent=value?'Activity labels must have at most 200 characters.':'An exact label overrides the suggestion; matching is literal.';
      }
      activity.dispatchEvent(new Event('input',{bubbles:true}));
    });
    activity.addEventListener('change',()=>{
      const selected=activity.value;
      if(addedActivity){addedActivity.remove();addedActivity=null;}
      if(Array.from(activity.options).some(option=>option.value===selected))activitySuggestion=selected;
      activity.value=activitySuggestion;activityExact.value='';activityLookup.reset();
      activityNote.textContent='An exact label overrides the suggestion; matching is literal.';
    });
    const row=el('div',null,'row');row.style.alignItems='end';row.append(field('Name',name),scopeField,field('Watch',kind),...Object.values(fields),preview,add);
    const rules=el('div');rules.id='owgSignalRules';
    const message=el('div',null,'muted');message.id='owgSignalStatus';message.setAttribute('role','status');
    const out=el('div');out.id='owgSignalResults';out.setAttribute('aria-live','polite');
    const reviewHeading=el('h4','Review evaluated signals');
    const reviewNote=el('p','Acknowledge a specific triggered result locally, or reopen it. Snooze a result for one hour or one day; it returns on refresh after expiry. Reviews never send notifications, approve actions, or imply business outcomes. Stale results require a fresh Check signals.','muted');
    const inbox=el('div');inbox.id='owgSignalInbox';
    const reviewRefresh=button('Refresh review inbox','secondary');reviewRefresh.id='owgSignalReviewRefresh';
    const deliveryHeading=el('h4','Optional external signal alerts');
    const deliveryNote=el('p','Only after you schedule saved signal checks and explicitly opt in, OWG can POST the NUMBER of newly unreviewed signal states to your HTTPS webhook. No log names, rule names, case IDs, source identifiers, metric values or evidence leave this computer. Alerts cannot authorize business actions. The receiver controls delivery and retention after receipt.','muted');
    const deliveryUrl=input('owgSignalDeliveryUrl','url','https://your-https-webhook.example/alerts');
    deliveryUrl.maxLength=700;
    const deliveryConsent=input('owgSignalDeliveryConsent','checkbox');
    const countsConsent=input('owgSignalCountsConsent','checkbox');
    const deliveryEnable=button('Enable counts-only webhook','secondary');deliveryEnable.id='owgSignalDeliveryEnable';deliveryEnable.disabled=true;
    const deliveryRefresh=button('Refresh delivery status','secondary');deliveryRefresh.id='owgSignalDeliveryRefresh';
    const deliveryRemove=button('Remove webhook and erase queued alerts','secondary');deliveryRemove.id='owgSignalDeliveryRemove';deliveryRemove.disabled=true;
    const deliveryResume=button('Resume paused webhook','secondary');deliveryResume.id='owgSignalDeliveryResume';deliveryResume.disabled=true;
    const deliveryPause=button('Pause webhook without deleting queue','secondary');deliveryPause.id='owgSignalDeliveryPause';deliveryPause.disabled=true;
    const deliveryQueue=el('div');deliveryQueue.id='owgSignalDeliveryQueue';
    const deliveryStatus=el('p','No external delivery is enabled by default.','muted');
    deliveryStatus.id='owgSignalDeliveryStatus';deliveryStatus.setAttribute('role','status');
    const deliverySecret=input('owgSignalDeliverySecret','password');deliverySecret.readOnly=true;deliverySecret.autocomplete='off';
    const revealSecret=button('Reveal one-time signing secret','secondary');
    const secretPane=el('div');secretPane.hidden=true;
    secretPane.append(el('p','This HMAC secret is shown only when the channel is created. Store it with your receiving webhook, not in source control. It cannot be recovered from this page.','muted'),
      field('One-time HMAC signing secret',deliverySecret),revealSecret);
    revealSecret.onclick=()=>{deliverySecret.type=deliverySecret.type==='password'?'text':'password';};
    const deliveryPanel=el('div');deliveryPanel.id='owgSignalDeliveryPanel';
    deliveryPanel.append(deliveryHeading,deliveryNote,field('HTTPS webhook receiver',deliveryUrl),
      field('I authorize OWG to send external signal attention notifications',deliveryConsent),
      field('I reviewed the outbound disclosure: only counts and opaque notification IDs, no saved work or case evidence',countsConsent),
      deliveryEnable,deliveryRefresh,deliveryPause,deliveryResume,deliveryRemove,deliveryStatus,deliveryQueue,secretPane);
    const transitionHeading=el('h4','Signal state changes');
    const transitionNote=el('p','Locally recorded triggered and cleared transitions from explicit or scheduled evaluations. Repeated unchanged results do not create alerts. This is not live source monitoring or a notification feed. Up to 5,000 transitions are retained per log.','muted');
    const transitionRefresh=button('Refresh signal changes','secondary');transitionRefresh.id='owgSignalTransitionRefresh';
    const transitionPrevious=button('Newer signal changes','secondary');transitionPrevious.id='owgSignalTransitionPrevious';transitionPrevious.disabled=true;
    const transitionNext=button('Older signal changes','secondary');transitionNext.id='owgSignalTransitionNext';transitionNext.disabled=true;
    const transitionStatus=el('div','Refresh to inspect saved signal changes.','muted');
    transitionStatus.id='owgSignalTransitionStatus';transitionStatus.setAttribute('role','status');transitionStatus.setAttribute('aria-live','polite');
    const transitionResults=el('div');transitionResults.id='owgSignalTransitions';
    const allHeading=el('h4','Across all saved logs');
    const allNote=el('p','One local overview of saved signal review states across every imported dataset. This does not re-evaluate rules, read source accounts, send alerts or execute work. Open the corresponding log for the existing state-pinned review controls.','muted');
    const allFilter=select('owgSignalAllFilter',[
      ['attention','Needs attention'],['all','All states'],['unreviewed','Unreviewed'],
      ['stale','Stale'],['not_evaluated','Not yet evaluated'],['snoozed','Snoozed'],
      ['acknowledged','Acknowledged'],['cleared','Cleared'],['unavailable','Unavailable']]);
    allFilter.setAttribute('aria-label','Across-log signal status filter');
    const allRefresh=button('Refresh all-log signals','secondary');allRefresh.id='owgSignalAllRefresh';
    const allPrevious=button('Previous signals','secondary');allPrevious.id='owgSignalAllPrevious';allPrevious.disabled=true;
    const allNext=button('Next signals','secondary');allNext.id='owgSignalAllNext';allNext.disabled=true;
    const allStatus=el('div','Load saved signals across logs to review them here.','muted');
    allStatus.id='owgSignalAllStatus';allStatus.setAttribute('role','status');allStatus.setAttribute('aria-live','polite');
    const allResults=el('div');allResults.id='owgSignalAllResults';
    const timelineHeading=el('h4','Across-log signal change timeline');
    const timelineNote=el('p','Recent triggered and cleared changes from saved local evaluations, across every imported dataset. This is historical evidence, not current alert status. Reading it never contacts providers, sends notifications or authorizes actions.','muted');
    const timelineFilter=select('owgSignalTimelineFilter',[
      ['all','All changes'],['triggered','Triggered only'],['cleared','Cleared only']]);
    timelineFilter.setAttribute('aria-label','Across-log signal change filter');
    const timelineRefresh=button('Refresh all-log changes','secondary');timelineRefresh.id='owgSignalTimelineRefresh';
    const timelinePrevious=button('Newer changes','secondary');timelinePrevious.id='owgSignalTimelinePrevious';timelinePrevious.disabled=true;
    const timelineNext=button('Older changes','secondary');timelineNext.id='owgSignalTimelineNext';timelineNext.disabled=true;
    const timelineStatus=el('div','Load locally recorded changes across saved logs.','muted');
    timelineStatus.id='owgSignalTimelineStatus';timelineStatus.setAttribute('role','status');timelineStatus.setAttribute('aria-live','polite');
    const timelineResults=el('div');timelineResults.id='owgSignalTimelineResults';
    const timelineControls=el('div',null,'actions');timelineControls.append(timelineFilter,timelineRefresh,timelinePrevious,timelineNext);
    const episodePanel=el('details');episodePanel.append(el('summary','Historical signal episode review'));
    const episodeStart=input('owgSignalEpisodeStart','date'),episodeEnd=input('owgSignalEpisodeEnd','date');
    const episodeFilter=select('owgSignalEpisodeFilter',[
      ['all','All evidence'],['cleared','Observed trigger to clearance'],['unresolved_at_window_end','Unresolved trigger'],
      ['interrupted_by_repeated_trigger','Repeated trigger boundary'],['interrupted_by_ambiguous_timestamp','Interrupted by timestamp tie'],
      ['clearance_without_retained_trigger','Clearance without retained trigger'],['ambiguous_timestamp','Ambiguous timestamp group']]);
    episodeFilter.setAttribute('aria-label','Episode evidence status');
    const episodeLog=input('owgSignalEpisodeLog','text','Exact log ID'),episodeRule=input('owgSignalEpisodeRule','text','Exact rule ID');
    episodeLog.maxLength=128;episodeRule.maxLength=128;
    const episodeClearScope=button('Clear log and rule filters','secondary');
    const episodeRun=button('Review retained episodes','secondary'),episodeOutput=el('div');
    episodeOutput.setAttribute('role','status');episodeOutput.setAttribute('aria-live','polite');
    let episodeTurn=0,episodeReport=null;
    const episodeDownload=exportButtons('owg-signal-episode-review',()=>episodeReport,r=>[
      ['log_id','rule_id','status','trigger_at','clear_at','elapsed_seconds','ambiguous_at','ambiguous_trigger_count','ambiguous_clear_count','review_sha256'],
      ...r.page.rows.map(x=>[x.log_id,x.rule_id,x.status,x.trigger_at,x.clear_at,x.elapsed_seconds,x.ambiguous_at,x.ambiguous_trigger_count,x.ambiguous_clear_count,r.review_sha256])]);
    function clearEpisodes(){episodeTurn++;episodeReport=null;episodeOutput.replaceChildren();episodeDownload.enable(false);episodeRun.disabled=false;}
    for(const c of [episodeStart,episodeEnd])c.addEventListener('input',clearEpisodes);
    async function loadEpisodes(offset=0,pinned=false,sourcePin=null){
      const old=episodeReport,t=++episodeTurn;
      const live=()=>generation===state.generation&&t===episodeTurn;
      episodeReport=null;episodeDownload.enable(false);episodeRun.disabled=true;
      episodeOutput.replaceChildren(el('p','Reading retained signal journal…','muted'));
      try{
        if(!episodeStart.value||!episodeEnd.value)throw Error('Choose UTC start and exclusive end dates.');
        const params=new URLSearchParams({start_date:episodeStart.value,end_date:episodeEnd.value,status:episodeFilter.value,offset:String(offset),limit:'50'});
        if(episodeLog.value)params.set('log_id',episodeLog.value);
        if(episodeRule.value)params.set('rule_id',episodeRule.value);
        if(sourcePin)params.set('expected_review_sha256',sourcePin);else if(pinned&&old)params.set('expected_review_sha256',old.review_sha256);
        const r=await getJSON('/v1/event-logs/signal-episode-review?'+params);
        if(!live())return;
        episodeReport=r;
        const p=r.page,d=r.observed_trigger_to_clear_seconds;
        const format=v=>v==null?'—':duration(v);
        const prev=button('Previous episode page','secondary'),next=button('Next episode page','secondary');
        prev.disabled=p.offset===0;next.disabled=p.next_offset===null;
        prev.onclick=()=>loadEpisodes(Math.max(0,p.offset-50),true);
        next.onclick=()=>loadEpisodes(p.next_offset,true);
        episodeOutput.replaceChildren(el('p',r.retained_transition_count+' retained changes across '+r.retained_rule_count+
          ' rules and '+r.retained_log_count+' logs; '+r.accounted_transitions+' accounted for. Summary covers the whole selected date window; filters affect evidence rows only.'),
          table(['Evidence status','Rows'],Object.entries(r.status_counts).map(([k,v])=>[k.replaceAll('_',' '),v])),
          table(['Observed trigger-to-clear pairs','Minimum','Median','Maximum','Mean'],[[d.count,format(d.minimum),format(d.p50),format(d.maximum),format(d.mean)]]),
          el('p',p.matching_rows+' matching evidence rows; offset '+p.offset+' · exact review '+r.review_sha256,'muted'),
          table(['Dataset','Signal','Status','Trigger (UTC)','Clear (UTC)','Observed elapsed','Ambiguous timestamp','Ambiguous changes','Evidence'],
            p.rows.map(x=>{const open=button('Open log','secondary');open.onclick=async()=>{await refreshLogs(x.log_id);};
              const focus=button('Filter this rule','secondary');focus.onclick=()=>{episodeLog.value=x.log_id;episodeRule.value=x.rule_id;loadEpisodes(0,true);};
              const actions=el('div');actions.append(open,focus);
              return [x.log_name,x.rule_name,x.status.replaceAll('_',' '),x.trigger_at||'—',x.clear_at||'—',format(x.elapsed_seconds),
                x.ambiguous_at||'—',x.ambiguous_trigger_count+x.ambiguous_clear_count,actions];})),
          prev,next,...r.interpretation.map(x=>el('p',x,'muted')));
        episodeDownload.enable(true);
      }catch(error){if(live())episodeOutput.replaceChildren(el('p',error.message,'note'));}
      finally{if(live())episodeRun.disabled=false;}
    }
    episodeRun.onclick=()=>loadEpisodes();
    for(const c of [episodeLog,episodeRule])c.addEventListener('input',clearEpisodes);
    episodeClearScope.onclick=()=>{episodeLog.value=episodeRule.value='';if(episodeReport)loadEpisodes(0,true);else clearEpisodes();};
    episodeFilter.onchange=()=>{if(episodeReport)loadEpisodes(0,true);else clearEpisodes();};
    episodePanel.append(el('p','Read only retained evaluated changes in a UTC window (end exclusive). Elapsed time is not outage duration. JSON/CSV downloads contain the current evidence page.','muted'),
      field('UTC start date',episodeStart),field('UTC end date (exclusive)',episodeEnd),field('Evidence status',episodeFilter),field('Filter by exact log ID (optional)',episodeLog),field('Filter by exact rule ID (optional)',episodeRule),episodeClearScope,episodeRun,episodeOutput,episodeDownload.node);
    const ruleHistoryHost=el('div');episodePanel.append(ruleHistoryHost);
    import('/signal-rule-history.js').then(m=>{if(ruleHistoryHost.isConnected&&generation===state.generation)m.mount(ruleHistoryHost,{getJSON,isCurrent:()=>generation===state.generation,focusRule:(row,report)=>{episodeStart.value=report.start_date_utc;episodeEnd.value=report.end_date_utc_exclusive;episodeFilter.value='all';episodeLog.value=row.log_id;episodeRule.value=row.rule_id;clearEpisodes();loadEpisodes(0,false,report.source_episode_review_sha256);episodeOutput.scrollIntoView({block:'nearest'});}});}).catch(()=>{if(ruleHistoryHost.isConnected)ruleHistoryHost.textContent='Rule history unavailable; existing episode review remains available.';});
    const allControls=el('div',null,'actions');allControls.append(allFilter,allRefresh,allPrevious,allNext);
    box.append(row,previewStatus,previewEvidence,message,rules,evaluate,out,reviewHeading,reviewNote,reviewRefresh,inbox,
      deliveryPanel,transitionHeading,transitionNote,transitionRefresh,transitionPrevious,transitionNext,transitionStatus,transitionResults,
      allHeading,allNote,allControls,allStatus,allResults,
      timelineHeading,timelineNote,timelineControls,timelineStatus,timelineResults,episodePanel);
    const selectedLogId=state.logId;
    const base=()=>'/v1/event-logs/'+encodeURIComponent(selectedLogId)+'/signals';
    let checkingSaved=false,savedCount=0;
    const syncCheckActions=()=>{
      evaluate.disabled=checkingSaved||savedCount===0;
      rules.querySelectorAll('[data-signal-check]').forEach(control=>{control.disabled=checkingSaved;});
    };
    rules.after(signalPackControls(selectedLogId,refresh));
    const inboxBase=()=>'/v1/event-logs/'+encodeURIComponent(selectedLogId)+'/signal-inbox';
    const deliveryBase=()=>'/v1/schedules/signal-delivery/'+encodeURIComponent(selectedLogId);
    let deliveryRequestId=0,hasDelivery=false,deliveryChannel=null,deliveryMutation=false;
    const deliverySync=()=>{
      deliveryEnable.disabled=hasDelivery||!deliveryConsent.checked||!countsConsent.checked||!deliveryUrl.value.trim();
      deliveryRemove.disabled=!hasDelivery||deliveryMutation;
      deliveryPause.disabled=deliveryMutation||!deliveryChannel?.enabled;
      deliveryResume.disabled=deliveryMutation||!deliveryChannel||deliveryChannel.enabled!==false;
    };
    deliveryConsent.onchange=countsConsent.onchange=deliveryUrl.oninput=deliverySync;
    const refreshDelivery=async()=>{
      const requestId=++deliveryRequestId;
      const value=await getJSON(deliveryBase());
      if(generation!==state.generation||requestId!==deliveryRequestId)return;
      hasDelivery=value.configured===true;
      deliveryChannel=hasDelivery?value:null;
      renderDeliveryQueue(value);
      deliveryStatus.textContent=hasDelivery
        ?'Counts-only webhook: '+(value.enabled?'enabled':'paused')+' for '+value.recipient_host+
          '; '+value.pending_notifications+' pending, '+value.delivered_notifications+
          ' acknowledged by receiver.'+(value.paused_reason?' Paused: '+value.paused_reason+'.':'')+
          ' No source facts or identities are included.'
        :'External alerts are disabled. Create an explicit saved-signal schedule first, then review the two delivery acknowledgements.';
      deliverySync();
    };
    const renderDeliveryQueue=value=>{
      deliveryQueue.replaceChildren();
      if(!value.configured)return;
      deliveryQueue.append(el('h4','Pending external notifications'),
        el('p','These are queued counts, not current signal evaluations. Delivery may already have reached a receiver after an unacknowledged attempt. Pause before dismissing a group. Dismissal does not acknowledge or clear signals.','muted'),
        el('p',(value.dismissed_state_keys||0)+' exact states dismissed in this channel (limit '+(value.max_dismissed_state_keys||2000)+').'));
      const groups=value.pending_groups||[];
      if(!groups.length)deliveryQueue.append(el('p','No queued notification groups.'));
      for(const group of groups){
        const item=el('div');item.append(el('p',group.notification_id+' · '+group.unreviewed_signal_states_at_queue+
          ' states at queue time · '+group.attempts+' attempts · queued '+group.created_at+' · next eligible retry '+group.next_attempt_at+
          (group.previous_delivery_may_have_arrived?' · previous receipt possible':'')));
        const discard=button('Dismiss this pending notification','secondary');
        discard.setAttribute('aria-label','Dismiss '+group.notification_id);
        discard.disabled=value.enabled||deliveryMutation;
        discard.onclick=async()=>{
          if(generation!==state.generation||deliveryMutation||deliveryChannel?.channel_id!==value.channel_id||deliveryChannel.enabled)return;
          if(!window.confirm('Dismiss this exact pending group? These exact states will not be queued again in this channel. Their local review status is unchanged; earlier deliveries cannot be recalled.'))return;
          await deliveryControl('/dismiss',{expected_channel_id:value.channel_id,notification_id:group.notification_id,
            expected_queue_sha256:group.expected_queue_sha256,confirm_dismiss:true});
        };
        item.append(discard);deliveryQueue.append(item);
      }
    };
    async function deliveryControl(suffix,body){
      if(deliveryMutation||generation!==state.generation)return;
      deliveryMutation=true;deliverySync();deliveryQueue.querySelectorAll('button').forEach(b=>b.disabled=true);
      try{
        await api(deliveryBase()+suffix,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
        if(generation===state.generation)await refreshDelivery();
      }catch(error){
        if(generation===state.generation){deliveryStatus.textContent=error.message;deliveryQueue.replaceChildren(el('p','Refresh delivery status before another queue action.','muted'));deliveryChannel=null;}
      }finally{
        deliveryMutation=false;
        if(generation===state.generation){deliverySync();if(deliveryChannel)renderDeliveryQueue(deliveryChannel);}
      }
    }
    deliveryPause.onclick=async()=>{
      if(!deliveryChannel?.enabled||deliveryMutation)return;
      await deliveryControl('/pause',{expected_channel_id:deliveryChannel.channel_id});
    };
    deliveryEnable.onclick=async()=>{
      if(!deliveryConsent.checked||!countsConsent.checked||hasDelivery||generation!==state.generation)return;
      deliveryEnable.disabled=true;secretPane.hidden=true;deliverySecret.value='';
      try{
        const response=await (await api(deliveryBase(),{method:'POST',headers:{'Content-Type':'application/json'},
          body:JSON.stringify({receiver_url:deliveryUrl.value.trim(),
            confirm_external_delivery:true,confirm_counts_only:true})})).json();
        if(generation!==state.generation)return;
        deliverySecret.value=response.notification_secret||'';
        secretPane.hidden=!deliverySecret.value;
        deliveryConsent.checked=false;countsConsent.checked=false;
        await refreshDelivery();
      }catch(error){deliveryStatus.textContent=error.message;}
      finally{if(generation===state.generation)deliverySync();}
    };
    deliveryRemove.onclick=async()=>{
      if(generation!==state.generation||!hasDelivery)return;
      if(!window.confirm('Remove this webhook, its signing key and all queued alerts? Previously delivered messages cannot be recalled.'))return;
      deliveryRemove.disabled=true;
      try{
        await api(deliveryBase()+'/remove',{method:'POST',headers:{'Content-Type':'application/json'},
          body:JSON.stringify({confirm_remove:true})});
        if(generation!==state.generation)return;
        secretPane.hidden=true;deliverySecret.value='';deliveryConsent.checked=false;countsConsent.checked=false;
        await refreshDelivery();
      }catch(error){deliveryStatus.textContent=error.message;}
      finally{if(generation===state.generation)deliverySync();}
    };
    deliveryResume.onclick=async()=>{
      if(generation!==state.generation||!deliveryChannel||deliveryChannel.enabled||deliveryMutation)return;
      if(!window.confirm('Resume outbound counts-only notification delivery to the previously approved webhook?'))return;
      await deliveryControl('/resume',{confirm_external_delivery:true,expected_channel_id:deliveryChannel.channel_id});
    };
    deliveryRefresh.onclick=()=>refreshDelivery().catch(error=>{deliveryStatus.textContent=error.message;});
    const transitionBase=()=>'/v1/event-logs/'+encodeURIComponent(selectedLogId)+'/signal-history';
    const generation=state.generation;
    let transitionRequestId=0,transitionCursor='',transitionHistory=[],transitionNextCursor=null;
    async function refreshHistory(before='',history=[]){
      const requestId=++transitionRequestId;
      transitionRefresh.disabled=true;transitionPrevious.disabled=true;transitionNext.disabled=true;transitionResults.replaceChildren();
      transitionStatus.textContent='Loading locally recorded signal changes…';
      try{
        const params=new URLSearchParams({limit:'100'});if(before)params.set('before',before);
        const r=await getJSON(transitionBase()+'?'+params);
        if(generation!==state.generation||requestId!==transitionRequestId)return;
        transitionCursor=before;transitionHistory=history;transitionNextCursor=r.next_before??null;
        const events=r.items||[];
        transitionStatus.textContent=Number(r.retained_total||0)+' saved transitions in this log; showing '+
          events.length+(before?' (older page)':'')+
          '. Results can change between pages. Evaluations only; no notifications or automated actions.';
        transitionResults.replaceChildren(events.length
          ?table(['Evaluated (UTC)','Signal','Change'],events.map(x=>[
            x.evaluated_at||'—',x.name,x.transition==='triggered'?'Triggered':'Cleared']))
          :el('div','No triggered/cleared changes recorded for this dataset yet.','muted'));
      }catch(error){
        if(generation===state.generation&&requestId===transitionRequestId){
          transitionCursor='';transitionHistory=[];transitionNextCursor=null;
          transitionStatus.textContent=error.message||'Signal change history unavailable.';
          transitionResults.replaceChildren();
        }
      }finally{
        if(generation===state.generation&&requestId===transitionRequestId){transitionRefresh.disabled=false;transitionPrevious.disabled=!transitionHistory.length;transitionNext.disabled=transitionNextCursor===null;}
      }
    }
    transitionRefresh.onclick=()=>refreshHistory();
    transitionPrevious.onclick=()=>{if(transitionHistory.length)refreshHistory(transitionHistory[transitionHistory.length-1],transitionHistory.slice(0,-1));};
    transitionNext.onclick=()=>{if(transitionNextCursor!==null)refreshHistory(transitionNextCursor,[...transitionHistory,transitionCursor]);};
    let inboxRefreshId=0;
    async function refreshInbox(){
      const requestId=++inboxRefreshId;
      const r=await getJSON(inboxBase());
      if(generation!==state.generation||requestId!==inboxRefreshId)return;
      const selected=new Map();
      const bulk=button('Acknowledge selected (0)','secondary');
      bulk.id='owgSignalBulkAcknowledge';
      bulk.disabled=true;
      const updateBulk=()=>{
        bulk.textContent='Acknowledge selected ('+selected.size+')';
        bulk.disabled=selected.size===0||selected.size>20;
      };
      const rows=(r.items||[]).map(item=>{
        const action=el('div');
        let selection='—';
        if(item.status==='unreviewed'&&item.state_fingerprint){
          const check=el('input');check.type='checkbox';
          check.setAttribute('aria-label','Select signal '+item.name+' for acknowledgement');
          check.onchange=()=>{
            if(check.checked)selected.set(item.rule_id,{rule_id:item.rule_id,state_fingerprint:item.state_fingerprint});
            else selected.delete(item.rule_id);
            updateBulk();
          };
          selection=check;
        }
        if(item.state_fingerprint&&item.triggered===true){
          const acknowledged=item.status==='acknowledged';
          const click=button(acknowledged?'Reopen':'Acknowledge','secondary');
          click.setAttribute('aria-label',(acknowledged?'Reopen':'Acknowledge')+' signal '+item.name);
          click.onclick=async()=>{
            if(generation!==state.generation||state.logId!==selectedLogId)return;
            click.disabled=true;
            try{
              await api(inboxBase()+'/'+encodeURIComponent(item.rule_id)+'/'+(acknowledged?'reopen':'acknowledge'),{
                method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({state_fingerprint:item.state_fingerprint})});
              message.textContent=acknowledged?'Signal reopened.':'Signal acknowledged locally.';
            }catch(error){message.textContent=error.message;}
            finally{await refreshInbox().catch(error=>{message.textContent=error.message;});}
          };
          action.appendChild(click);
          if(!acknowledged)for(const [label,minutes] of (item.status==='snoozed'?[['Resume review',0]]:[['Snooze 1 hour',60],['Snooze 1 day',1440]])){
            const defer=button(label,'secondary');defer.setAttribute('aria-label',label+' for signal '+item.name);
            defer.onclick=async()=>{
              if(generation!==state.generation||state.logId!==selectedLogId)return;
              defer.disabled=true;
              try{await api(inboxBase()+'/'+encodeURIComponent(item.rule_id)+'/snooze',{
                method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({state_fingerprint:item.state_fingerprint,minutes})});
                message.textContent=minutes?'Signal snoozed locally.':'Signal returned to review.';
              }catch(error){message.textContent=error.message;}
              finally{await refreshInbox().catch(error=>{message.textContent=error.message;});}
            };action.appendChild(defer);
          }
        }
        return [selection,item.name,item.status.replace(/_/g,' '),item.evaluated_at||'not checked',
          item.acknowledged_at||'—',item.snoozed_until||'—',action];
      });
      bulk.onclick=async()=>{
        if(generation!==state.generation||state.logId!==selectedLogId||bulk.disabled)return;
        const reviews=[...selected.values()];
        if(!reviews.length||reviews.length>20)return;
        if(!window.confirm('Acknowledge '+reviews.length+' selected signal(s)? This records local review only, never an approval for actions.'))return;
        bulk.disabled=true;
        try{
          await api(inboxBase()+'/acknowledge-batch',{
            method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({reviews})});
          message.textContent=reviews.length+' signal(s) acknowledged locally.';
        }catch(error){message.textContent=error.message;}
        finally{await refreshInbox().catch(error=>{message.textContent=error.message;});}
      };
      inbox.replaceChildren(
        el('div',r.unreviewed+' signals currently require review. No business actions. Outbound counts-only alerts are available only with a separate explicit webhook opt-in.','muted'),
        el('div','Select up to 20 unreviewed signals for one atomic acknowledgement. Snoozed and stale results cannot be bulk-reviewed.','muted'),
        bulk,
        rows.length?table(['Select','Signal','Review status','Evaluated','Acknowledged','Snoozed until',''],rows):el('div','No saved signals to review.','muted'));
    }
    // Cross-log overview is read-only. Counts cover every saved rule before
    // bounded display, and the source-log selection is refreshed before opening.
    // An old response cannot replace the current view after switching datasets.
    let allRequestId=0,allPreviousOffset=null,allNextOffset=null,allFingerprint=null;
    async function refreshAllSignals(offset=0,pinned=false){
      const requestId=++allRequestId;
      allRefresh.disabled=true;allPrevious.disabled=true;allNext.disabled=true;
      allResults.replaceChildren();
      allStatus.textContent='Inspecting saved signal states across local logs…';
      try{
        const params=new URLSearchParams({status:allFilter.value,limit:'100',offset:String(offset)});
        if(pinned&&allFingerprint)params.set('expected_fingerprint',allFingerprint);
        const r=await getJSON('/v1/event-logs/signal-overview?'+params);
        if(generation!==state.generation||requestId!==allRequestId)return;
        allFingerprint=r.fingerprint;
        const counts=r.counts||{};
        allPreviousOffset=r.previous_offset??null;allNextOffset=r.next_offset??null;
        const returned=Number(r.returned_rules||0),matched=Number(r.matched_rules||0),start=Number(r.offset||0);
        const pageText=returned&&(start||allNextOffset!==null)?(start+1)+'–'+(start+returned):String(returned);
        allStatus.textContent=Number(r.attention||0)+' signal states need attention across '+
          Number(r.datasets_scanned||0)+' saved logs ('+Number(r.datasets_with_rules||0)+
          ' with rules). '+Number(counts.unreviewed||0)+' unreviewed, '+
          Number(counts.stale||0)+' stale, '+Number(counts.not_evaluated||0)+
          ' unevaluated, '+Number(counts.unavailable||0)+' unavailable; '+
          Number(counts.snoozed||0)+' snoozed. Showing '+pageText+' of '+matched+' matching rules.'+
          (start&&!returned?' The list changed; use Previous or Refresh.':'')+
          ' Refresh to check current signal states.';
        const rows=(r.items||[]).map(item=>{
          const open=button('Open log','secondary');
          open.setAttribute('aria-label','Open dataset '+item.log_name+' to review signal '+item.name);
          open.onclick=async()=>{
            if(generation!==state.generation)return;
            if(!state.logs.some(log=>log.log_id===item.log_id)){
              allStatus.textContent='Dataset selection is stale; refresh the saved logs list.';
              return;
            }
            open.disabled=true;
            try{
              await refreshLogs(item.log_id);
              if(state.logId!==item.log_id)return;
              await analyse();
              document.getElementById('owgEventLogSignals')?.scrollIntoView({block:'start'});
            }catch(error){status(error.message||'Could not open that local dataset.');}
          };
          return [item.log_name,item.name,item.status.replace(/_/g,' '),
            item.evaluated_at||'Not checked',
            item.scheduled_check?'Scheduled':'On demand',
            open];
        });
        allResults.replaceChildren(rows.length
          ? table(['Saved log','Signal','Review status','Evaluated','Check mode',''],rows)
          : el('div','No saved signals match this filter.','muted'));
      }catch(error){
        if(generation===state.generation&&requestId===allRequestId){
          allPreviousOffset=null;allNextOffset=null;
          allResults.replaceChildren();
          allStatus.textContent=error.message||'Cannot inspect local saved signals.';
        }
      }finally{
        if(generation===state.generation&&requestId===allRequestId){allRefresh.disabled=false;allPrevious.disabled=allPreviousOffset===null;allNext.disabled=allNextOffset===null;}
      }
    }
    allFilter.onchange=()=>{allFingerprint=null;refreshAllSignals();};
    allRefresh.onclick=()=>{allFingerprint=null;refreshAllSignals();};
    allPrevious.onclick=()=>{if(allPreviousOffset!==null)refreshAllSignals(allPreviousOffset,true);};
    allNext.onclick=()=>{if(allNextOffset!==null)refreshAllSignals(allNextOffset,true);};
    // This journal describes state *changes*, not the current signal inbox.
    // An old request cannot repaint a different dataset after navigation.
    let timelineRequestId=0,timelineCursor='',timelineHistory=[],timelineNextCursor=null;
    async function refreshTimeline(before='',history=[]){
      const requestId=++timelineRequestId;
      timelineRefresh.disabled=true;timelinePrevious.disabled=true;timelineNext.disabled=true;timelineResults.replaceChildren();
      timelineStatus.textContent='Loading recorded signal changes across local logs…';
      try{
        const params=new URLSearchParams({transition:timelineFilter.value,limit:'100'});
        if(before)params.set('before',before);
        const r=await getJSON('/v1/event-logs/signal-timeline?'+params);
        if(generation!==state.generation||requestId!==timelineRequestId)return;
        timelineCursor=before;timelineHistory=history;timelineNextCursor=r.next_before??null;
        timelineStatus.textContent=Number(r.retained_total||0)+' retained changes ('+
          Number(r.counts?.triggered||0)+' triggered, '+Number(r.counts?.cleared||0)+
          ' cleared); showing '+Number(r.returned_transitions||0)+' of '+
          Number(r.matched_transitions||0)+' matching'+
          (before?' (older page)':'')+
          '. Results can change between pages. This is not a live notification feed.';
        const rows=(r.items||[]).map(item=>{
          const open=button('Open log','secondary');
          open.setAttribute('aria-label','Open dataset '+item.log_name+' for signal '+item.name);
          open.onclick=async()=>{
            if(generation!==state.generation)return;
            if(!state.logs.some(log=>log.log_id===item.log_id)){
              timelineStatus.textContent='Dataset selection is stale; refresh the saved logs list.';
              return;
            }
            open.disabled=true;
            try{
              await refreshLogs(item.log_id);
              if(state.logId!==item.log_id)return;
              await analyse();
              document.getElementById('owgEventLogSignals')?.scrollIntoView({block:'start'});
            }catch(error){status(error.message||'Could not open the source dataset.');}
          };
          return [item.evaluated_at||'—',item.log_name,item.name,
            item.transition==='triggered'?'Triggered':'Cleared',open];
        });
        timelineResults.replaceChildren(rows.length
          ?table(['Evaluated (UTC)','Saved log','Signal','Change',''],rows)
          :el('div','No saved signal changes match this filter.','muted'));
      }catch(error){
        if(generation===state.generation&&requestId===timelineRequestId){
          timelineCursor='';timelineHistory=[];timelineNextCursor=null;
          timelineResults.replaceChildren();
          timelineStatus.textContent=error.message||'Signal change timeline unavailable.';
        }
      }finally{
        if(generation===state.generation&&requestId===timelineRequestId){timelineRefresh.disabled=false;timelinePrevious.disabled=!timelineHistory.length;timelineNext.disabled=timelineNextCursor===null;}
      }
    }
    timelineFilter.onchange=()=>refreshTimeline();
    timelineRefresh.onclick=()=>refreshTimeline();
    timelinePrevious.onclick=()=>{if(timelineHistory.length)refreshTimeline(timelineHistory[timelineHistory.length-1],timelineHistory.slice(0,-1));};
    timelineNext.onclick=()=>{if(timelineNextCursor!==null)refreshTimeline(timelineNextCursor,[...timelineHistory,timelineCursor]);};
    reviewRefresh.onclick=()=>refreshInbox().catch(error=>{message.textContent=error.message;});
    async function refresh(){
      const r=await getJSON(base());if(generation!==state.generation)return;
      savedCount=r.rules.length;
      rules.replaceChildren(savedCount?table(['Signal','Case scope','Rule','Actions'],r.rules.map(rule=>{
        const check=button('Check','secondary');check.dataset.signalCheck='';
        check.setAttribute('aria-label','Check signal '+rule.name);
        check.onclick=()=>checkSaved(rule.rule_id);
        const del=button('Delete','secondary');del.setAttribute('aria-label','Delete signal '+rule.name);
        const actions=el('div',null,'actions');actions.append(check,del);
        del.onclick=async()=>{try{await api(base()+'/'+encodeURIComponent(rule.rule_id)+'/delete',{method:'POST'});message.textContent='Signal deleted.';await refresh();}catch(error){message.textContent=error.message;}};
        const w=rule.when;const text=w.kind==='kpi'?w.metric.replace(/_/g,' ')+' '+w.operator+' '+w.threshold
          :w.kind==='conformance'?w.metric.replace(/_/g,' ')+' on '+w.net_name+' '+w.operator+' '+w.threshold+(w.recent_days?' (cases started in the last '+w.recent_days+' days)':'')
          :w.kind==='due_date'?(w.metric==='open_overdue_cases'?'open cases overdue for '+w.activity:'late share of '+w.activity)+' '+w.operator+' '+w.threshold+(w.due_attribute?' (due: '+w.due_attribute+')':' (due '+w.due_days+' days after start)')
          :w.kind==='compliance'?'compliance rule'+(w.rule&&w.rule.kind?': '+String(w.rule.kind).replace(/_/g,' '):'')
          :w.condition.replace(/_/g,' ')+(w.activity?' '+w.activity:'')+(w.seconds?' '+duration(w.seconds):'')+(w.end_activities?.length?' · ends: '+w.end_activities.map(value=>JSON.stringify(value)).join(', '):'');
        const scoped=Object.keys(rule.cohort||{}).some(key=>key!=='label');
        const scope=(scoped?'Saved case filter':'All cases')+(rule.case_type?' · '+rule.case_type:'');
        const minimumText=w.minimum_cases>1?' · minimum '+Number(w.minimum_cases).toLocaleString()+' cases':'';
        return [rule.name,scope,text+minimumText,actions];})):el('div','No saved signals yet.','muted'));
      syncCheckActions();
      await refreshInbox();
      await refreshAllSignals();
      await refreshTimeline();
      await refreshHistory();
      await refreshDelivery().catch(error=>{deliveryStatus.textContent=error.message;});
    }
    const draftRule=()=>{
      const values={name:name.value,kind:kind.value,condition:condition.value,metric:metric.value,operator:operator.value,threshold:threshold.value,hours:hours.value,activity:activity.value,ends:[...endLabels],pendingEnd:ends.value.length>0,minimumCases:minimum.value};
      const body=signalRule(values);if(state.caseType)body.case_type=state.caseType;
      if(activeSignalCohort&&signalScope.value==='active')body.cohort=activeSignalCohort;
      return body;
    };
    let previewTurn=0;
    const clearPreview=()=>{++previewTurn;previewStatus.textContent='';previewEvidence.replaceChildren();preview.disabled=false;};
    const drawEnds=()=>endList.replaceChildren(...endLabels.map((label,index)=>{
      const item=el('li',JSON.stringify(label)+' '),remove=button('Remove','secondary');
      remove.setAttribute('aria-label','Remove signal end activity '+label);
      remove.onclick=()=>{endLabels.splice(index,1);drawEnds();clearPreview();};item.appendChild(remove);return item;
    }));
    addEnd.onclick=()=>{
      const value=ends.value;
      if(!value.length){endStatus.textContent='Enter an activity label.';return;}
      if(endLabels.includes(value)){endStatus.textContent='This activity is already selected.';return;}
      if(endLabels.length>=20){endStatus.textContent='Select at most 20 end activities.';return;}
      endLabels.push(value);ends.value='';endStatus.textContent='';drawEnds();clearPreview();
    };
    row.addEventListener('input',clearPreview);row.addEventListener('change',clearPreview);
    preview.onclick=async()=>{
      const ticket=++previewTurn;
      const current=()=>ticket===previewTurn&&generation===state.generation&&box.isConnected;
      preview.disabled=true;previewStatus.textContent='Checking draft signal…';previewEvidence.replaceChildren();
      try{
        const r=await (await api(base()+'/preview',{method:'POST',headers:{'Content-Type':'application/json'},
          body:JSON.stringify(draftRule())})).json();
        if(!current())return;
        const cases=Number(r.cohort_cases).toLocaleString()+(r.cohort_cases===1?' case.':' cases.');
        previewStatus.textContent=(r.signal.triggered?'Would trigger. ':'Would stay clear. ')+
          'Result: '+signalValueText(r.signal)+'. Checked '+cases;
        previewEvidence.replaceChildren(signalEvidenceLinks(r.signal,inspection));
      }catch(error){if(current())previewStatus.textContent=error.message;}
      finally{if(current())preview.disabled=false;}
    };
    add.onclick=async()=>{
      try{
        const body=draftRule();
        await api(base(),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
        message.textContent='Signal saved.';name.value='';clearPreview();await refresh();
      }catch(error){message.textContent=error.message;}
    };
    async function checkSaved(ruleId){
      const current=()=>generation===state.generation&&box.isConnected;
      if(checkingSaved||!current())return;
      checkingSaved=true;syncCheckActions();
      try{
        const path=ruleId?'/'+encodeURIComponent(ruleId)+'/evaluate':'/evaluate';
        const r=await (await api(base()+path,{method:'POST'})).json();
        if(!current())return;
        out.replaceChildren(
          el('div',ruleId?'Checked '+r.signals[0].name+'.':r.triggered+' of '+r.signals.length+' signals hold now.','muted'),
          table(['Signal','Holds','Value or matching cases','New since last check','Evidence cases'],r.signals.map(sig=>[
            sig.name,sig.triggered?'yes':'no',
            signalValueText(sig),
            (sig.when.kind==='kpi'||sig.when.kind==='conformance'||sig.when.kind==='due_date')?(sig.changed_since_last_evaluation?'changed':'—'):newCaseChange(sig),
            signalEvidenceLinks(sig,inspection)])),
          el('div',r.interpretation,'muted'));
        await refresh();
      }catch(error){if(current())out.replaceChildren(el('div',error.message,'muted'));}
      finally{checkingSaved=false;if(current())syncCheckActions();}
    }
    evaluate.onclick=()=>checkSaved(null);
    refresh().catch(error=>{message.textContent=error.message;});
    // Signals saved from other sections (e.g. a Petri net conformance alert) appear without a reload.
    box.addEventListener('owg-signals-changed',()=>{refresh().catch(error=>{message.textContent=error.message;});});
    // Month-by-month scorecard of the value-based signals (read-only).
    const scoreRun=button('Scorecard by month','secondary');scoreRun.id='owgSignalScorecardRun';
    const scoreOut=el('div');scoreOut.id='owgSignalScorecard';scoreOut.setAttribute('role','status');scoreOut.setAttribute('aria-live','polite');
    box.append(scoreRun,scoreOut);
    scoreRun.onclick=async()=>{
      scoreRun.disabled=true;scoreOut.replaceChildren(el('div','Computing each month…','muted'));
      try{
        const r=await getJSON(base()+'/scorecard?months=6');if(generation!==state.generation)return;
        if(!r.rows.length){scoreOut.replaceChildren(el('div','No KPI, conformance or due-date signals to show by month.','muted'));return;}
        const fmt=(row,v)=>{if(v===null||v===undefined)return '—';const m=row.when.metric||'';
          return (m.endsWith('_rate')||m.endsWith('_share')||m==='alignment_fitness')?Math.round(v*1000)/10+'%':m.endsWith('_seconds')?duration(v):Number(v).toLocaleString();};
        scoreOut.replaceChildren(table(['Signal',...r.months],r.rows.map(row=>[row.name,...r.months.map(m=>{const cell=row.months.find(x=>x.month===m);
          return cell?fmt(row,cell.value)+(cell.holds===true?' (holds)':''):'—';})])),el('div',r.interpretation,'muted'));
      }catch(error){scoreOut.replaceChildren(el('div',error.message,'muted'));}
      finally{scoreRun.disabled=false;}};
    return box;
  }
  const sections=Object.freeze({signalSection});
  window.__owgEventLogSignalModel=Object.freeze({newCaseChange,signalRule});
  window.owgEventLogSignals={bind};
  window.owgDashboardModules?.publishContract?.('event-log','event-log-signals-v1',window.owgEventLogSignals);
})();
