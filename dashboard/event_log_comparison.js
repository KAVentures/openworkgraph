/* Event-log cohort comparison: before/after impact, breakdowns, trace
 * clusters and root-cause analysis. Split from event_log_workspace.js
 * without behavior change. The workspace binds its shared helpers through
 * the versioned event-log-comparison-v1 contract; this file has no other
 * access to workspace state. */
(function(){
  'use strict';
  // Workspace helpers, bound by the event-log workspace before rendering.
  let activityLabelLookup,analyse,api,button,downloadBlob,duration,el,exportButtons,field,filterOn,getJSON,globalCohort,input,logPath,pct,section,select,setOptions,show,state,status,table;
  const KIT=["activityLabelLookup","analyse","api","button","downloadBlob","duration","el","exportButtons","field","filterOn","getJSON","globalCohort","input","logPath","pct","section","select","setOptions","show","state","status","table"];
  function bind(kit){
    const missing=KIT.filter(name=>!kit||kit[name]===undefined);
    if(missing.length)throw new Error('Event-log workspace helpers missing: '+missing.join(', '));
    ({activityLabelLookup,analyse,api,button,downloadBlob,duration,el,exportButtons,field,filterOn,getJSON,globalCohort,input,logPath,pct,section,select,setOptions,show,state,status,table}=kit);
    return sections;
  }
  // Impact request from the form: a local date becomes midnight UTC; empty optional fields are left out.
  function impactSpec(v){
    if(!/^\d{4}-\d{2}-\d{2}$/.test(v.date||''))throw new Error('Enter the date the change went live.');
    const spec={intervention_at:v.date+'T00:00:00Z',metric:v.metric};
    if(v.metric==='sla_breach'){const h=Number(v.slaHours);if(!(h>0))throw new Error('Enter the SLA in hours.');spec.sla_seconds=Math.round(h*3600);}
    if(v.metric==='activity_count'){if(!v.activity)throw new Error('Choose the activity to count.');spec.activity=v.activity;}
    if(String(v.window||'').trim()){const w=Number(v.window);if(!Number.isInteger(w)||w<1)throw new Error('The window is a whole number of days.');spec.window_days=w;}
    if(String(v.recent||'').trim()){const r=Number(v.recent);if(!Number.isInteger(r)||r<0)throw new Error('Recent days is a whole number.');spec.exclude_recent_days=r;}
    const treated={};if(v.treatedActivity)treated.activity=v.treatedActivity;if(v.treatedResource)treated.resource=v.treatedResource;
    if(Object.keys(treated).length)spec.treated=treated;
    return spec;
  }

  // Plain rows for an impact result.
  function impactRows(r){
    const shown=x=>x===null||x===undefined?'—':r.unit==='seconds'?duration(Math.abs(x)):r.unit==='share of cases'?pct(Math.abs(x)):Number(Math.abs(x)).toFixed(2);
    const signed=x=>x===null||x===undefined?'—':(x<0?'−':x>0?'+':'')+shown(x);
    const range=ci=>ci?signed(ci[0])+' to '+signed(ci[1]):'—';
    const rows=Object.entries(r.groups).map(([name,g])=>[name==='all'?'All cases':name==='treated'?'Treated':'Control',Number(g.baseline.cases).toLocaleString(),shown(g.baseline.mean),Number(g.follow_up.cases).toLocaleString(),shown(g.follow_up.mean)]);
    const c=r.change,d=r.control_adjusted;
    return {rows,
      change:c.estimated?'Mean change '+signed(c.mean_change)+' (95% '+range(c.mean_change_ci95)+'); median change '+signed(c.median_change)+' (95% '+range(c.median_change_ci95)+').':c.reason,
      control:d?(d.estimated?'Against the control cohort: '+signed(d.difference_in_differences)+' (95% '+range(d.ci95)+').':d.reason):null,
      placebo:r.placebo.estimated?'Placebo check at '+String(r.placebo.placebo_at).slice(0,10)+': '+signed(r.placebo.mean_change)+' (95% '+range(r.placebo.mean_change_ci95)+')'+(r.placebo.pre_trend_detected?', already changing before the intervention.':', no earlier change.'):'Placebo check: '+r.placebo.reason+'.'};
  }

  function impactSection(activityNames,inspection){
    const box=section('Intervention impact');box.id='owgImpact';
    box.appendChild(el('div','Compare cases that started before and after a change went live, such as an automation or a new rule. Optionally compare with cases the change did not apply to. Results show what changed between the periods, not proof that the change caused it.','muted'));
    const date=input('owgImpactDate','date'),metric=select('owgImpactMetric',[['cycle_time','Cycle time'],['rework','Rework (an activity repeated)'],['sla_breach','SLA breaches'],['activity_count','Count of one activity']]);
    const sla=input('owgImpactSla','number');sla.min='0';sla.step='any';sla.placeholder='hours';
    const activity=select('owgImpactActivity',activityNames.map(a=>[a,a]));
    const windowDays=input('owgImpactWindow','number');windowDays.min='1';windowDays.placeholder='all';
    const recent=input('owgImpactRecent','number');recent.min='0';recent.placeholder='0';
    const treatedActivity=select('owgImpactTreatedActivity',[['','Every case'],...activityNames.map(a=>[a,'Cases with '+a])]);
    const treatedResource=input('owgImpactTreatedResource','text','Resource');treatedResource.maxLength=200;
    const run=button('Measure impact');run.id='owgImpactRun';
    const f={sla:field('SLA (hours)',sla),activity:field('Activity',activity)};
    const sync=()=>{show(f.sla,metric.value==='sla_breach');show(f.activity,metric.value==='activity_count');};metric.onchange=sync;sync();
    const row=el('div',null,'row');row.style.alignItems='end';
    row.append(field('Change went live (UTC)',date),field('Measure',metric),...Object.values(f),field('Days on each side',windowDays),field('Leave out the last … days',recent),field('Change applies to',treatedActivity),field('…or to resource',treatedResource),run);
    const profileOn=input('owgImpactProfileOn','checkbox');
    const binDays=input('owgImpactBinDays','number'),beforeBins=input('owgImpactBeforeBins','number'),afterBins=input('owgImpactAfterBins','number');
    const refBin=input('owgImpactReferenceBin','number'),minCases=input('owgImpactProfileMinCases','number');
    for(const [c,min,max,value] of [[binDays,1,90,7],[beforeBins,1,12,4],[afterBins,1,12,4],[refBin,-12,-1,-1],[minCases,1,10000,10]]){
      c.min=String(min);c.max=String(max);c.step='1';c.value=String(value);}
    const profileFields=el('div',null,'row');
    profileFields.append(field('Days per bin',binDays),field('Baseline bins',beforeBins),field('Follow-up bins',afterBins),
      field('Baseline reference bin',refBin),field('Minimum cases per bin',minCases));
    profileFields.hidden=true;
    const profilePanel=el('div');profilePanel.append(field('Include time-resolved impact profile',profileOn),profileFields,
      el('p','Equal-width case-start bins around the intervention; no bin-specific confidence intervals or causal inference.','muted'));
    profileOn.onchange=()=>{profileFields.hidden=!profileOn.checked;};
    const profileOut=el('div');
    const out=el('div');out.id='owgImpactResults';out.setAttribute('role','status');
    // Change markers: pick a saved date, or save this one with a label, so the change is recorded once.
    const markerPick=select('owgImpactMarker',[['','Pick a saved change']]);
    const markerLabel=input('owgImpactMarkerLabel','text','e.g. Automation went live');markerLabel.maxLength=120;
    const markerSave=button('Save this date as a change','secondary');markerSave.id='owgImpactMarkerSave';
    const markerRemove=button('Remove saved change','secondary');markerRemove.id='owgImpactMarkerRemove';markerRemove.disabled=true;
    const markerStatus=el('div',null,'muted');markerStatus.id='owgImpactMarkerStatus';markerStatus.setAttribute('role','status');
    const markerRow=el('div',null,'row');markerRow.style.alignItems='end';
    markerRow.append(field('Saved changes',markerPick),markerRemove,field('Label for this date',markerLabel),markerSave);
    const evidence=el('div');evidence.id='owgImpactCaseReview';
    let lastReport=null;
    const exports=exportButtons('owgImpactReport',()=>lastReport,packet=>[
      ['group','period','cases','mean','median','unit'],
      ...Object.entries(packet.report.groups).flatMap(([group,values])=>
        ['baseline','follow_up'].map(period=>[
          group,period,values[period].cases,values[period].mean,values[period].median,packet.report.unit
        ])),
      ...(packet.report.time_profile?[
        [],['relative_bin','from_utc','before_utc','group','cases','mean','median','change_from_reference_mean','treated_minus_control_mean','control_adjusted_change_from_reference','profile_sha256'],
        ...packet.report.time_profile.bins.flatMap(b=>Object.entries(b.groups).map(([g,s])=>[b.relative_bin,b.from_utc,b.before_utc,g,s.cases,s.mean,s.median,s.change_from_reference_mean,b.treated_minus_control_mean,b.control_adjusted_change_from_reference,packet.report.time_profile.profile_sha256]))
      ]:[])
    ]);
    box.append(markerRow,markerStatus,row,profilePanel,out,profileOut,evidence,exports.node);
    const markersBase='/v1/event-logs/'+encodeURIComponent(state.logId)+'/change-markers';let markerList=[];
    const showMarkers=r=>{markerList=r.markers;
      setOptions(markerPick,[['',r.markers.length?'Pick a saved change':'No saved changes yet'],...r.markers.map(m=>[m.marker_id,m.marked_at.slice(0,10)+' — '+m.label+(m.within_log?'':' (outside this log)')])]);
      markerRemove.disabled=true;};
    markerPick.onchange=()=>{const m=markerList.find(x=>x.marker_id===markerPick.value);markerRemove.disabled=!m;
      if(m){date.value=m.marked_at.slice(0,10);markerStatus.textContent='Using the change "'+m.label+'" on '+m.marked_at.slice(0,10)+'.'+(m.note?' '+m.note:'');}};
    markerSave.onclick=async()=>{
      if(!date.value){markerStatus.textContent='Choose the date the change went live first.';return;}
      if(!markerLabel.value.trim()){markerStatus.textContent='Give the change a label.';return;}
      try{const r=await (await api(markersBase,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({marked_at:date.value+'T00:00:00Z',label:markerLabel.value})})).json();
        showMarkers(r);markerPick.value=r.added;markerRemove.disabled=false;markerLabel.value='';
        markerStatus.textContent='Saved the change on '+date.value+'.';}
      catch(error){markerStatus.textContent=error.message;}};
    markerRemove.onclick=async()=>{const m=markerList.find(x=>x.marker_id===markerPick.value);if(!m)return;
      try{showMarkers(await (await api(markersBase+'/'+encodeURIComponent(m.marker_id)+'/delete',{method:'POST'})).json());
        markerStatus.textContent='Removed the saved change "'+m.label+'".';}
      catch(error){markerStatus.textContent=error.message;}};
    const markersGeneration=state.generation;
    getJSON(markersBase).then(r=>{if(markersGeneration===state.generation)showMarkers(r);}).catch(error=>{markerStatus.textContent=error.message;});
    const generation=state.generation,logId=state.logId;let turn=0;
    const invalidate=()=>{turn++;lastReport=null;exports.enable(false);run.disabled=false;out.replaceChildren();profileOut.replaceChildren();evidence.replaceChildren();};
    for(const control of [date,metric,sla,activity,windowDays,recent,treatedActivity,treatedResource,profileOn,binDays,beforeBins,afterBins,refBin,minCases]){
      control.addEventListener('input',invalidate);control.addEventListener('change',invalidate);
    }
    markerPick.addEventListener('change',invalidate);
    function showTimeProfile(profile,spec,t,unit){
      const metricValue=v=>v==null?'—':unit==='seconds'?(v<0?'−':'')+duration(Math.abs(v)):Number(v).toLocaleString(undefined,{maximumFractionDigits:4});
      function reviewBin(bin,group){
        const panel=el('div'),status=el('p','Loading reviewed cases…','muted'),list=el('div'),next=button('Next bin case page','secondary');
        panel.append(el('h4',group+' · relative bin '+bin.relative_bin),status,list,next);evidence.replaceChildren(panel);
        let cursor=null;
        async function load(after){
          next.disabled=true;
          try{
            const data=await (await api('/v1/event-logs/'+encodeURIComponent(logId)+'/impact/cases',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({analysis:spec,group,period:bin.period,relative_bin:bin.relative_bin,expected_profile_sha256:profile.profile_sha256,after})})).json();
            if(t!==turn||generation!==state.generation||!panel.isConnected)return;
            if(data.profile_sha256!==profile.profile_sha256)throw Error('Profile changed; rerun impact analysis.');
            cursor=data.next_after;status.textContent=data.selected_cases+' matching cases.';
            list.replaceChildren(table(['Case','Started','Ended','Value'],data.cases.map(c=>{
              const open=button(c.case_id,'secondary');open.onclick=()=>inspection.open(c.case_id);
              return [open,c.started_at,c.ended_at,metricValue(c.value)];
            })));next.disabled=cursor===null;
          }catch(error){if(t===turn&&panel.isConnected){list.replaceChildren();status.textContent=error.message;}}
        }
        next.onclick=()=>load(cursor);load(null);
      }
      const names=Object.keys(profile.reference_group_cells);
      const rows=profile.bins.flatMap(bin=>names.map(g=>{
        const s=bin.groups[g],open=button(String(s.cases),'secondary');
        open.disabled=!s.cases;open.setAttribute('aria-label','Review '+g+' bin '+bin.relative_bin+' cases');open.onclick=()=>reviewBin(bin,g);
        return [bin.relative_bin+(bin.reference_bin?' (reference)':''),bin.from_utc,bin.before_utc,g,open,
          metricValue(s.mean),metricValue(s.median),metricValue(s.change_from_reference_mean),
          bin.inside_visible_event_span?'Inside visible span':'Boundary / outside span',
          bin.recent_follow_up_exclusion_overlaps_bin?'Recent exclusion overlaps':'—',
          s.baseline_spanning_intervention_cases_before_exclusion,s.minimum_support_met?'Supported':'Below minimum'];
      }));
      profileOut.replaceChildren(el('h4','Time-resolved intervention profile'),
        el('p',profile.population.all_projected_cases+' projected cases · '+profile.population.selected_group_cases+' in selected groups · '+profile.population.outside_selected_groups+' outside selected groups · '+profile.population.included_profile_cases+' included in profile.','muted'),
        el('p','Reference bin '+profile.reference_bin+' · minimum '+profile.minimum_cases_per_cell+' cases per cell · '+unit,'muted'),
        table(['Relative bin','From UTC','Before UTC','Group','Cases','Mean','Median','Change vs reference','Visible span','Recent exclusion','Spanning before exclusion','Support'],rows),
        ...(names.includes('control')?[table(['Relative bin','Treated minus control','Gap change vs reference'],profile.bins.map(b=>[b.relative_bin,metricValue(b.treated_minus_control_mean),metricValue(b.control_adjusted_change_from_reference)]))]:[]),
        table(['Group','Selected','Included','Outside profile','Outside main window','Recent','Spanning excluded'],
          Object.entries(profile.accounting).map(([g,a])=>[g,a.selected_group_cases,a.included_cases,a.excluded.outside_profile,a.excluded.outside_window,a.excluded.recent_possibly_running,a.excluded.spanning_intervention])),
        ...profile.interpretation.map(x=>el('p',x,'muted')));
    }
    run.onclick=async()=>{
      const t=++turn;
      lastReport=null;exports.enable(false);evidence.replaceChildren();profileOut.replaceChildren();
      let spec;try{spec=impactSpec({date:date.value,metric:metric.value,slaHours:sla.value,activity:activity.value,window:windowDays.value,recent:recent.value,treatedActivity:treatedActivity.value,treatedResource:treatedResource.value.trim()});}
      catch(error){out.replaceChildren(el('div',error.message,'muted'));return;}
      if(state.caseType)spec.case_type=state.caseType;
      if(profileOn.checked)spec.time_profile={bin_days:Number(binDays.value),baseline_bins:Number(beforeBins.value),follow_up_bins:Number(afterBins.value),reference_bin:Number(refBin.value),minimum_cases:Number(minCases.value)};
      run.disabled=true;out.replaceChildren(el('div','Measuring…','muted'));
      try{
        const r=await (await api('/v1/event-logs/'+encodeURIComponent(logId)+'/impact',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(spec)})).json();
        if(generation!==state.generation||!box.isConnected||t!==turn)return;
        lastReport={format:'openworkgraph.intervention-impact-report.v1',settings:spec,report:r};
        exports.enable(true);
        const v=impactRows(r);
        if(r.time_profile)showTimeProfile(r.time_profile,spec,t,r.unit);
        const rows=Object.entries(r.groups).map(([group,values],index)=>{
          const open=(period,count)=>{
            if(!count)return '0';
            const b=button(Number(count).toLocaleString(),'secondary');
            b.setAttribute('aria-label','Review '+group+' '+period+' cases');
            b.onclick=()=>{
              const panel=el('div'),heading=el('h4',group+' · '+period),message=el('div'),list=el('div');
              const next=button('Next case page','secondary');let cursor=null;
              panel.append(heading,message,list,next);evidence.replaceChildren(panel);
              async function load(after){
                next.disabled=true;message.textContent='Loading cases…';
                try{
                  const data=await (await api('/v1/event-logs/'+encodeURIComponent(logId)+'/impact/cases',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({analysis:spec,group,period,after})})).json();
                  if(t!==turn||!panel.isConnected)return;
                  cursor=data.next_after;message.textContent=Number(data.selected_cases).toLocaleString()+' matching cases.';
                  list.replaceChildren(table(['Case','Started','Ended','Value'],data.cases.map(c=>{
                    const link=button(c.case_id,'secondary');link.setAttribute('aria-label','Open case '+c.case_id);link.onclick=()=>inspection.open(c.case_id);
                    return [link,c.started_at,c.ended_at,c.value];
                  })));
                  next.disabled=cursor===null;
                }catch(error){if(t===turn&&panel.isConnected)message.textContent=error.message;}
              }
              next.onclick=()=>load(cursor);load(null);
            };
            return b;
          };
          return [v.rows[index][0],open('baseline',values.baseline.cases),v.rows[index][2],open('follow_up',values.follow_up.cases),v.rows[index][4]];
        });
        out.replaceChildren(el('div',r.reading,'note'),table(['Cases','Before','Mean before','After','Mean after'],rows),el('div',v.change,'muted'),
          ...(v.control?[el('div',v.control,'muted')]:[]),el('div',v.placebo,'muted'),el('div',r.interpretation,'muted'));
      }catch(error){if(t===turn)out.replaceChildren(el('div',error.message,'muted'));}
      finally{if(t===turn)run.disabled=false;}
    };
    return box;
  }

  function rootCauseSection(activityNames,inspection){
    const box=section('What is associated with an outcome');
    const outcome=select('owgEventLogOutcome',[['duration_over','Case takes longer than'],['rework','Case has rework'],['contains_activity','Case contains activity'],['ends_with','Case ends with activity'],['tagged','Case has tag']]);
    const outcomeTag=input('owgEventLogOutcomeTag','text','for example off-model');outcomeTag.maxLength=60;outcomeTag.autocomplete='off';
    const hours=input('owgEventLogOutcomeHours','number','hours');hours.min='0';hours.step='any';
    const activity=select('owgEventLogOutcomeActivity',activityNames.slice(0,500).map(a=>[a,a]));
    const exact=input('owgEventLogOutcomeActivityExact','text','Exact activity label (optional)');exact.maxLength=400;
    const lookup=activityLabelLookup(exact,{id:part=>'owgEventLogOutcomeActivity'+part,subject:'outcome activity'});
    exact.addEventListener('input',lookup.reset);activity.onchange=()=>{exact.value='';lookup.reset();};
    const run=button('Find associations','secondary');run.id='owgEventLogRootCauseRun';
    const hoursField=field('Hours',hours),activityField=field('Activity',activity),exactField=field('Exact outcome activity',exact),tagField=field('Tag',outcomeTag);
    const activityNote=el('div','An exact label overrides the suggestion. Matching is literal; an unknown label may match no cases.','muted');
    const sync=()=>{const needsActivity=['contains_activity','ends_with'].includes(outcome.value);
      show(hoursField,outcome.value==='duration_over');show(tagField,outcome.value==='tagged');show(activityField,needsActivity);show(exactField,needsActivity);show(lookup.wrap,needsActivity);show(activityNote,needsActivity);};
    outcome.onchange=sync;sync();
    const row=el('div',null,'row');row.style.alignItems='end';row.append(field('Outcome',outcome),hoursField,tagField,activityField,exactField,lookup.wrap,run);
    const out=el('div');out.id='owgEventLogRootCauseResults';box.append(row,activityNote,out);
    // Each association carries the case filter that selects exactly its cases: look at them, tag them or save them.
    const casePanel=el('div');casePanel.id='owgEventLogRootCauseCases';casePanel.setAttribute('role','status');
    const caseGeneration=state.generation,casesBase='/v1/event-logs/'+encodeURIComponent(state.logId);
    const postJSON=(path,body)=>api(casesBase+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}).then(x=>x.json());
    const withType=body=>{if(state.caseType)body.case_type=state.caseType;return body;};
    let resultTurn=0,caseTurn=0;
    const invalidate=()=>{++resultTurn;++caseTurn;run.disabled=false;casePanel.replaceChildren();out.replaceChildren();};
    for(const control of [outcome,outcomeTag,hours,activity,exact])control.addEventListener('input',invalidate);
    function caseActions(a,current){
      const label=a.feature.kind+': '+a.feature.value;
      const wrap=el('div',null,'row');
      const inspect=button('Inspect cases','secondary');inspect.setAttribute('aria-label','Inspect cases with '+label);
      inspect.onclick=()=>{if(current()){++caseTurn;inspection.cohort(a.cohort);}};
      const slowest=button('Slowest cases','secondary');slowest.setAttribute('aria-label','Slowest cases with '+label);
      const tag=button('Tag cases','secondary');tag.setAttribute('aria-label','Tag the cases with '+label);
      const save=button('Save as log','secondary');save.setAttribute('aria-label','Save the cases with '+label+' as a new log');
      slowest.onclick=async()=>{
        if(!current())return;
        const ticket=++caseTurn,active=()=>current()&&ticket===caseTurn;
        try{
          const r=await postJSON('/cases/slowest',withType({cohort:a.cohort,limit:10}));
          if(!active())return;
          const list=el('div',null,'row');
          r.cases.forEach(c=>{const b=button(c.case_id+' ('+duration(c.duration_seconds)+')','secondary');b.setAttribute('aria-label','Explain case '+c.case_id);
            b.onclick=()=>{if(!active())return;const id=document.getElementById('owgCaseExplainId'),run=document.getElementById('owgCaseExplainRun');
              if(!id||!run)return;id.value=c.case_id;run.click();document.getElementById('owgCaseExplain').scrollIntoView({block:'start'});};
            list.appendChild(b);});
          casePanel.replaceChildren(el('h4','Slowest of the '+Number(a.cases_with_feature).toLocaleString()+' cases with '+label),
            r.cases.length?list:el('div','No cases.','muted'),el('div','Choose a case to explain where its time went.','muted'));
        }catch(error){if(active())casePanel.replaceChildren(el('div',error.message,'muted'));}
      };
      tag.onclick=async()=>{
        if(!current())return;
        const name=(window.prompt('Tag for the '+a.cases_with_feature+' cases with '+label,'')||'').trim();
        if(!name||!current())return;
        const ticket=++caseTurn,active=()=>current()&&ticket===caseTurn;
        try{const r=await postJSON('/case-tags',withType({tag:name.slice(0,60),cohort:a.cohort,note:('root cause: '+label).slice(0,500)}));
          if(active())casePanel.replaceChildren(el('div','Tagged '+Number(r.tagged).toLocaleString()+' cases “'+name.slice(0,60)+'”. Choose the tag under Tagged in any filter.'));}
        catch(error){if(active())casePanel.replaceChildren(el('div',error.message,'muted'));}
      };
      save.onclick=async()=>{
        if(!current())return;
        const name=(window.prompt('Name for a new log with the '+a.cases_with_feature+' cases with '+label,label.slice(0,120))||'').trim();
        if(!name||!current())return;
        const ticket=++caseTurn,active=()=>current()&&ticket===caseTurn;
        try{const r=await postJSON('/derive',withType({name:name.slice(0,120),cohort:a.cohort}));
          if(active())casePanel.replaceChildren(el('div','Saved '+Number(r.copied.events).toLocaleString()+' events of '+Number(r.derived_from.cases_matched).toLocaleString()+' cases as “'+r.log.name+'”. This log is unchanged.'));}
        catch(error){if(active())casePanel.replaceChildren(el('div',error.message,'muted'));}
      };
      if(a.cohort.attribute&&!filterOn()){
        const go=button('Filter','secondary');go.setAttribute('aria-label','Filter every view to the cases with '+label);
        go.onclick=()=>{if(!current())return;state.attr={attribute:a.cohort.attribute};analyse().catch(error=>status(error.message));};
        wrap.appendChild(go);
      }
      if(a.cohort.attribute_range||a.cohort.activity){
        const go=button('Filter views','secondary');
        go.setAttribute('aria-label','Filter views to '+a.feature.value+'; replace the case filter');
        go.onclick=async()=>{
          if(!current())return;
          // Association counts are for the full case notion: explicitly replace,
          // rather than silently intersect with, the old workspace filter.
          state.follows=[];state.attr=a.cohort.attribute_range?{attribute_range:{...a.cohort.attribute_range}}:{};state.caseActivity=a.cohort.activity||'';
          const expected=state.generation+1;
          try{
            await analyse();
            if(state.generation===expected){
              const target=document.getElementById('owgCaseFilterStatus');
              if(target){target.scrollIntoView({block:'nearest'});target.focus();}
            }
          }catch(error){status(error.message);}
        };
        wrap.appendChild(go);
      }
      wrap.append(inspect,slowest,tag,save);return wrap;
    }
    run.onclick=async()=>{
      ++caseTurn;const ticket=++resultTurn,current=()=>caseGeneration===state.generation&&box.isConnected&&ticket===resultTurn;
      run.disabled=true;casePanel.replaceChildren();out.replaceChildren(el('div','Finding associations…','muted'));
      try{
        const params={outcome:outcome.value};
        if(outcome.value==='duration_over'){const h=Number(hours.value);if(!(h>0))throw new Error('Enter the number of hours.');params.threshold_seconds=String(Math.round(h*3600));}
        if(outcome.value==='tagged'){const t=outcomeTag.value.trim();if(!t)throw new Error('Enter the tag of the cases to explain.');params.outcome_tag=t;}
        if(!activityField.hidden){const label=exact.value||activity.value;
          if(!label||Array.from(label).length>200)throw new Error('Choose an activity label of at most 200 characters.');params.activity=label;}
        const r=await getJSON(logPath('root-cause',params));
        if(!current())return;
        const rows=(r.associations||[]).map(a=>[a.feature.kind+': '+a.feature.value,Number(a.cases_with_feature).toLocaleString(),pct(a.outcome_rate_with),pct(a.outcome_rate_without),(a.risk_difference>0?'+':'')+(a.risk_difference*100).toFixed(1)+' pts ['+(a.ci95[0]*100).toFixed(1)+', '+(a.ci95[1]*100).toFixed(1)+']',a.holds_after_bonferroni?'yes':'no',a.cohort?caseActions(a,current):'—']);
        casePanel.replaceChildren();
        out.replaceChildren(
          el('div','Outcome in '+pct(r.outcome_rate)+' of '+Number(r.cases).toLocaleString()+' cases; '+Number(r.features_tested)+' features tested.','muted'),
          table(['Feature','Cases with it','Outcome with','Outcome without','Difference (95% CI)','Holds after correction','Its cases'],rows),
          ...((r.associations||[]).some(a=>a.cohort?.attribute_range||a.cohort?.activity)?[el('div','Filter views replaces the current case filter with the selected exact activity or numeric range. Save the current filter first to restore it afterward.','muted')]:[]),
          el('div',r.note||'These are associations in this log, not causes. A step can be a consequence of the outcome rather than its reason.','muted'),casePanel);
      }catch(error){if(current())out.replaceChildren(el('div',error.message,'muted'));}
      finally{if(current())run.disabled=false;}
    };
    return box;
  }

  function breakdownSection(activityNames,inspection){
    const box=section('Breakdown table');box.id='owgBreakdown';
    box.appendChild(el('div','Case figures by one or two dimensions, like a pivot table: choose what goes in the rows and, optionally, the columns. Less common values are grouped as (other); cells with fewer than 5 cases are marked *.','muted'));
    const builtIn=[['start_month','Month the case started'],['start_weekday','Weekday the case started'],['start_activity','First activity'],['end_activity','Last activity'],['duration_band','Case duration (bands)'],['rework','Rework (repeats an activity or not)']];
    const rowsPick=select('owgBreakdownRows',builtIn),colsPick=select('owgBreakdownColumns',[['','(none)'],...builtIn]);colsPick.value='end_activity';
    const measures=[['cases','Cases'],['share','Share of cases'],['median_hours','Median duration'],['p90_hours','90th percentile duration'],['rework_rate','Share of cases with rework'],['events_per_case','Events per case'],['with_activity_share','Share doing an activity']];
    const measurePick=select('owgBreakdownMeasure',measures);
    const activityPick=select('owgBreakdownActivity',activityNames.slice(0,500).map(a=>[a,a]));
    const exact=input('owgBreakdownActivityExact','text','Exact activity label (optional)');exact.maxLength=400;
    const lookup=activityLabelLookup(exact,{id:part=>'owgBreakdownActivity'+part,subject:'breakdown activity'});
    exact.addEventListener('input',lookup.reset);activityPick.addEventListener('change',()=>{exact.value='';lookup.reset();});
    const selectedActivity=()=>exact.value||activityPick.value;
    const activityField=field('Activity',activityPick);activityField.append(field('Exact activity',exact),lookup.wrap);activityField.hidden=true;
    measurePick.onchange=()=>{activityField.hidden=measurePick.value!=='with_activity_share';};
    const run=button('Show breakdown','secondary');run.id='owgBreakdownRun';
    const csv=button('Download as CSV','secondary');csv.id='owgBreakdownCsv';
    const row=el('div',null,'row');row.style.alignItems='end';
    row.append(field('Rows',rowsPick),field('Columns',colsPick),field('Figure',measurePick),activityField,run,csv);
    const statusLine=el('div',null,'muted');statusLine.id='owgBreakdownStatus';statusLine.setAttribute('role','status');statusLine.setAttribute('aria-live','polite');
    const out=el('div');out.id='owgBreakdownResults';
    const review=el('div');review.id='owgBreakdownCaseReview';
    box.append(row,statusLine,out,review);
    // Attribute dimensions are listed once the section exists; the built-in ones work without them.
    const generation=state.generation;
    getJSON(logPath('breakdown/dimensions',{})).then(r=>{
      if(generation!==state.generation)return;
      const extra=(r.dimensions||[]).filter(d=>d.dimension.includes(':')).map(d=>[d.dimension,d.label.charAt(0).toUpperCase()+d.label.slice(1)]);
      if(!extra.length)return;
      const keep=[rowsPick.value,colsPick.value];
      setOptions(rowsPick,[...builtIn,...extra]);setOptions(colsPick,[['','(none)'],...builtIn,...extra]);
      rowsPick.value=keep[0];colsPick.value=keep[1];
    }).catch(()=>{});
    const pct=x=>x===null||x===undefined?'—':Math.round(x*1000)/10+'%';
    const hrs=x=>x===null||x===undefined?'—':(x<48?(Math.round(x*10)/10)+' h':(Math.round(x/24*10)/10)+' d');
    const show={cases:x=>Number(x).toLocaleString(),share:pct,median_hours:hrs,p90_hours:hrs,rework_rate:pct,events_per_case:x=>String(Math.round(x*10)/10),with_activity_share:pct};
    let reviewTurn=0,reportTurn=0;
    for(const control of [rowsPick,colsPick,measurePick,activityPick,exact])control.addEventListener('input',()=>{
      ++reviewTurn;++reportTurn;run.disabled=false;out.replaceChildren();review.replaceChildren();
      statusLine.textContent='Settings changed. Show the breakdown again.';
    });
    function inspect(url,cell,label,withActivity){
      const turn=++reviewTurn,current=()=>generation===state.generation&&turn===reviewTurn;
      const title=el('h4',label);title.tabIndex=-1;
      const status=el('div');status.setAttribute('role','status');
      const rows=el('div'),nav=el('div',null,'row');
      const previous=button('Previous case page','secondary'),next=button('Next case page','secondary');
      nav.append(previous,next);review.replaceChildren(title,status,rows,nav);title.focus();
      const selection={row_key:cell.row_key??null,column_key:cell.column_key??null};
      const cursors=[null];let index=0,following=null;
      async function load(page){
        previous.disabled=next.disabled=true;status.textContent='Loading cases…';
        try{
          const spec={...selection,...(cursors[page]!==null?{after:cursors[page]}:{})};
          const r=await (await api(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(spec)})).json();
          if(!current())return;
          index=page;following=r.next_after;
          status.textContent=Number(r.total).toLocaleString()+(r.total===1?' case.':' cases.')+' Showing '+r.cases.length+' on this page.';
          const headers=['Case','Duration','Events','Repeated an activity',...(withActivity?['Did '+withActivity]:[]),'Evidence'];
          rows.replaceChildren(r.cases.length?table(headers,r.cases.map(c=>{
            const open=button('Open case','secondary');open.setAttribute('aria-label','Open case '+c.case_id);
            open.onclick=()=>inspection.open(c.case_id);
            return [c.case_id,duration(c.duration_seconds),Number(c.events).toLocaleString(),c.rework?'Yes':'No',
              ...(withActivity?[c.did_activity?'Yes':'No']:[]),open];
          })):el('div','No matching cases.','muted'));
        }catch(error){if(current())status.textContent=error.message;}
        finally{if(current()){previous.disabled=index===0;next.disabled=following===null;}}
      }
      previous.onclick=()=>load(index-1);
      next.onclick=()=>{cursors[index+1]=following;load(index+1);};
      load(0);
    }
    csv.onclick=async()=>{
      if(colsPick.value&&colsPick.value===rowsPick.value){statusLine.textContent='Choose two different dimensions.';return;}
      const params={rows:rowsPick.value};if(colsPick.value)params.columns=colsPick.value;
      if(measurePick.value==='with_activity_share'){const chosen=selectedActivity();if(!chosen||Array.from(chosen).length>200){statusLine.textContent='Choose an activity label of 1 to 200 characters.';return;}params.with_activity=chosen;}
      csv.disabled=true;
      try{const response=await api(logPath('breakdown.csv',params));const blob=await response.blob();
        const link=document.createElement('a');link.href=URL.createObjectURL(blob);link.download=(state.logId||'log')+'-breakdown.csv';
        document.body.appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(link.href),1000);
        statusLine.textContent='Downloaded the breakdown with one line per cell followed by the totals.';}
      catch(error){statusLine.textContent=error.message;}
      finally{csv.disabled=false;}};
    run.onclick=async()=>{
      ++reviewTurn;review.replaceChildren();
      const ticket=++reportTurn,current=()=>generation===state.generation&&box.isConnected&&ticket===reportTurn;
      if(colsPick.value&&colsPick.value===rowsPick.value){statusLine.textContent='Choose two different dimensions.';out.replaceChildren();return;}
      const measure=measurePick.value;
      const params={rows:rowsPick.value};if(colsPick.value)params.columns=colsPick.value;
      if(measure==='with_activity_share'){const chosen=selectedActivity();if(!chosen||Array.from(chosen).length>200){statusLine.textContent='Choose an activity label of 1 to 200 characters.';return;}params.with_activity=chosen;}
      run.disabled=true;statusLine.textContent='Grouping cases…';out.replaceChildren();
      try{
        const url=logPath('breakdown',params),r=await getJSON(url);
        if(!current())return;
        const endpoint=new URL(url,window.location.origin);endpoint.pathname+='/cases';
        const evidenceURL=endpoint.pathname+endpoint.search;
        const fmt=show[measure],cols=r.columns?r.column_values:['All cases'];
        const cells=new Map();
        r.cells.forEach(c=>{if(!cells.has(c.row))cells.set(c.row,new Map());cells.get(c.row).set(c.column,c);});
        const values=r.cells.map(c=>c[measure]).filter(v=>v!==null&&v!==undefined),top=Math.max(...values,0);
        const shown=c=>{
          if(!c)return '';
          const wrap=el('div'),value=fmt(c[measure])+(c.small?' *':'');
          const label=[c.row,c.column].filter(v=>v!==undefined).join(' · ')||r.total_label;
          const open=button(value,'secondary');
          open.setAttribute('aria-label','Inspect cases for '+label+' ('+value+')');
          open.onclick=()=>inspect(evidenceURL,c,label,r.with_activity);wrap.appendChild(open);
          if(top>0&&c[measure]!==null){const bar=el('div');bar.setAttribute('aria-hidden','true');bar.style.cssText='height:4px;background:currentColor;opacity:.35;margin-top:4px;width:'+Math.round(c[measure]/top*100)+'%';wrap.appendChild(bar);}
          return wrap;};
        const totals=new Map(r.row_totals.map(t=>[t.row,t]));
        const header=[r.rows.label.charAt(0).toUpperCase()+r.rows.label.slice(1),...(r.columns?cols:[]),r.total_label];
        const body=r.row_values.map(v=>[v,...(r.columns?cols.map(c=>shown(cells.get(v)?.get(c))):[]),shown(totals.get(v))]);
        const colTotals=new Map(r.column_totals.map(t=>[t.column,t]));
        body.push([r.total_label,...(r.columns?cols.map(c=>shown(colTotals.get(c))):[]),shown(r.overall)]);
        statusLine.textContent=measures.find(m=>m[0]===measure)[1]+' by '+r.rows.label+(r.columns?' and '+r.columns.label:'')+', over '+Number(r.cases).toLocaleString()+' cases. Overall: '+fmt(r.overall[measure])+'.';
        out.append(table(header,body),el('div',r.caveat,'muted'));
      }catch(error){if(current())statusLine.textContent=error.message;}
      finally{if(current())run.disabled=false;}};
    return box;
  }

  function clusterSection(inspection){
    const box=section('Trace clusters');box.id='owgEventLogClusters';
    box.appendChild(el('div','Group cases whose activities and orderings are similar, so a tangled map splits into a few ways of working. Clusters describe this log; they are not process types or causes.','muted'));
    const k=select('owgClusterK',[['','Choose automatically'],...[2,3,4,5,6,7,8].map(n=>[String(n),n+' clusters'])]);
    const run=button('Find clusters');run.id='owgClusterRun';
    const message=el('div',null,'muted');message.id='owgClusterStatus';message.setAttribute('role','status');
    const out=el('div');out.id='owgClusterResults';
    const review=el('div');review.id='owgClusterCaseReview';
    let lastReport=null;
    const exports=exportButtons('owgClusterReport',()=>lastReport,value=>{
      const report=value.report,scope=JSON.stringify(value.request.cohort||{});
      const headers=['log_id','case_notion','case_scope_json','cluster','cluster_key','cluster_cases','cluster_share',
        'cluster_variants','median_throughput_seconds','mean_throughput_seconds','mean_events_per_case',
        'top_variants_json','more_common_activities_json','less_common_activities_json',
        'cases_in_scope','variants_in_scope','variants_clustered','variants_assigned_to_nearest',
        'activities_in_log','activities_in_features','cluster_method','choice','silhouette'];
      const rows=report.clusters.map(cluster=>[report.log.log_id,report.case_notion,scope,cluster.cluster,cluster.cluster_key,
        cluster.cases,cluster.share,cluster.variants,cluster.median_throughput_seconds,cluster.mean_throughput_seconds,
        cluster.mean_events_per_case,JSON.stringify(cluster.top_variants),JSON.stringify(cluster.more_common_activities),
        JSON.stringify(cluster.less_common_activities),report.cases,report.variants,report.variants_clustered,
        report.variants_assigned_to_nearest,report.activities_in_log,report.activities_in_features,report.method,report.k_chosen_by,report.silhouette]);
      return [headers,...rows];
    });
    exports.node.querySelector('#owgClusterReportJson').setAttribute('aria-label','Download cluster report JSON');
    exports.node.querySelector('#owgClusterReportCsv').setAttribute('aria-label','Download cluster report CSV');
    const row=el('div',null,'row');row.style.alignItems='end';row.append(field('Number of clusters',k),run);
    box.append(row,message,out,exports.node,review);
    const generation=state.generation,endpoint='/v1/event-logs/'+encodeURIComponent(state.logId)+'/trace-clusters';
    const number=n=>Number(n).toLocaleString();
    let reviewTurn=0,reportTurn=0;
    k.addEventListener('input',()=>{
      ++reportTurn;++reviewTurn;lastReport=null;exports.enable(false);run.disabled=false;out.replaceChildren();review.replaceChildren();
      message.textContent='Settings changed. Find clusters again.';
    });
    const request=async(suffix,spec)=>(await api(endpoint+suffix,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(spec)})).json();
    function inspect(settings,cluster,caseNotion){
      const turn=++reviewTurn,current=()=>generation===state.generation&&turn===reviewTurn;
      const title=el('h4','Cases in cluster '+cluster.cluster);title.tabIndex=-1;
      const status=el('div');status.setAttribute('role','status');
      const rows=el('div'),nav=el('div',null,'row');
      const previous=button('Previous case page','secondary'),next=button('Next case page','secondary');
      const download=button('Download cluster cases (CSV)','secondary');
      download.setAttribute('aria-label','Download cases in cluster '+cluster.cluster+' as CSV');
      const downloadNext=button('Download next case file','secondary');downloadNext.disabled=true;
      downloadNext.setAttribute('aria-label','Download next cases in cluster '+cluster.cluster+' as CSV');
      const exportStatus=el('div',null,'muted');exportStatus.setAttribute('role','status');
      nav.append(previous,next,download,downloadNext);
      const tagging=document.createElement('details');tagging.id='owgClusterTagging';tagging.appendChild(el('summary','Tag cases in this cluster'));
      if(cluster.cases>100000){
        tagging.appendChild(el('p','Tagging is limited to 100,000 cases at a time. Use the case list instead.','muted'));
      }else{
        const tag=input('owgClusterTagName','text','Tag name');tag.maxLength=60;
        const note=input('owgClusterTagNote','text','Optional tag note');note.maxLength=500;
        const preview=button('Preview cluster tag','secondary'),apply=button('Apply cluster tag','secondary');apply.disabled=true;
        const tagStatus=el('div',null,'muted');tagStatus.id='owgClusterTagStatus';tagStatus.setAttribute('role','status');
        const examples=el('div');examples.id='owgClusterTagPreview';
        const tagRow=el('div',null,'row');tagRow.style.alignItems='end';tagRow.append(field('Tag',tag),field('Tag note',note),preview,apply);
        tagging.append(el('p','The cluster is recomputed in the original case scope; cases may have changed since clustering. Preview the selection. Applying an existing tag replaces its notes for matching cases.','muted'),tagRow,tagStatus,examples);
        let selection=null,tagTurn=0;
        const reset=()=>{++tagTurn;selection=null;apply.disabled=true;preview.disabled=false;tagStatus.textContent='';examples.replaceChildren();};
        tag.addEventListener('input',reset);note.addEventListener('input',reset);
        const postTag=async(suffix,spec)=>(await api(endpoint+'/tag'+suffix,
          {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(spec)})).json();
        preview.onclick=async()=>{
          const ticket=++tagTurn,active=()=>current()&&ticket===tagTurn;
          selection=null;apply.disabled=true;examples.replaceChildren();
          const name=tag.value.trim();if(!name){tagStatus.textContent='Enter a tag.';return;}
          const spec={...settings,cluster_key:cluster.cluster_key,tag:name,note:note.value.trim(),case_type:caseNotion};
          preview.disabled=true;tagStatus.textContent='Checking matching cases…';
          try{
            const result=await postTag('/preview',spec);if(!active())return;
            selection={spec,digest:result.selection_sha256};apply.disabled=!result.matched_cases;
            tagStatus.textContent=number(result.matched_cases)+' matching cases. '+number(result.already_tagged)+' already have this tag.'+
              (result.already_tagged?' Applying it will replace their tag notes.':'');
            examples.replaceChildren(result.examples.length?table(['Sample case','Current tag','Current note'],result.examples.map(item=>[
              item.case_id,item.already_tagged?'Already tagged':'New assignment',item.note||'—'
            ])):el('div','No matching cases.','muted'));
          }catch(error){if(active())tagStatus.textContent=error.message;}
          finally{if(active())preview.disabled=false;}
        };
        apply.onclick=async()=>{
          if(!selection||!current())return;
          const chosen=selection,ticket=++tagTurn,active=()=>current()&&ticket===tagTurn;
          selection=null;preview.disabled=apply.disabled=tag.disabled=note.disabled=true;tagStatus.textContent='Applying tag…';
          try{
            const result=await postTag('',{...chosen.spec,expected_selection_sha256:chosen.digest});
            if(!active())return;
            document.querySelectorAll('#owgCaseTags').forEach(node=>node.dispatchEvent(new CustomEvent('owg-tags-changed')));
            ++reportTurn;++reviewTurn;lastReport=null;exports.enable(false);out.replaceChildren();review.replaceChildren();run.disabled=false;
            message.textContent='Tagged '+number(result.tagged)+' cases “'+result.tag+'”. Find clusters again; reanalyse other views if their filters use this tag.';
          }catch(error){if(active())tagStatus.textContent=error.message;}
          finally{if(active()){preview.disabled=tag.disabled=note.disabled=false;}}
        };
      }
      review.replaceChildren(title,status,rows,nav,exportStatus,tagging);title.focus();
      let exportAfter=null,exportPage=0,exportWritten=0;
      async function downloadPage(cursor){
        if(!current())return;download.disabled=downloadNext.disabled=true;exportStatus.textContent='Preparing cluster cases…';
        try{
          const response=await api(endpoint+'/cases.csv',{method:'POST',headers:{'Content-Type':'application/json'},
            body:JSON.stringify({...settings,cluster_key:cluster.cluster_key,...(cursor?{after:cursor}:{})})});
          const blob=await response.blob();if(!current())return;
          const page=cursor?exportPage+1:1;
          downloadBlob(blob,'cluster-'+cluster.cluster+'-cases-'+page+'.csv');
          const info=response.headers.get('X-OWG-Cluster-Cases')||'';
          const written=/written=(\d+)/.exec(info),total=/total=(\d+)/.exec(info);
          exportPage=page;exportWritten=(cursor?exportWritten:0)+(written?Number(written[1]):0);
          exportAfter=response.headers.get('X-OWG-Next-Cursor');
          exportStatus.textContent='Downloaded '+exportWritten.toLocaleString()+' of '+(total?Number(total[1]).toLocaleString():'the matching')+' cases'+
            (exportAfter?'. Download the next file for more.':'.')+' Formula-like values are protected for spreadsheets.';
        }catch(error){if(current())exportStatus.textContent=error.message;}
        finally{if(current()){download.disabled=false;downloadNext.disabled=exportAfter===null;}}
      }
      download.onclick=()=>downloadPage(null);
      downloadNext.onclick=()=>{if(exportAfter!==null)downloadPage(exportAfter);};
      const cursors=[null];let index=0,following=null;
      async function load(page){
        previous.disabled=next.disabled=true;status.textContent='Loading cases…';
        try{
          const spec={...settings,cluster_key:cluster.cluster_key,...(cursors[page]!==null?{after:cursors[page]}:{})};
          const r=await request('/cases',spec);
          if(!current())return;
          index=page;following=r.next_after;
          status.textContent=number(r.total)+(r.total===1?' case.':' cases.')+' Showing '+number(r.cases.length)+' on this page.';
          rows.replaceChildren(r.cases.length?table(['Case','First activity','Last activity','Duration','Events','Evidence'],r.cases.map(c=>{
            const open=button('Open case','secondary');open.setAttribute('aria-label','Open case '+c.case_id);
            open.onclick=()=>inspection.open(c.case_id);
            return [c.case_id,c.first_activity,c.last_activity,duration(c.duration_seconds),number(c.events),open];
          })):el('div','No cases on this page.','muted'));
        }catch(error){if(current())status.textContent=error.message;}
        finally{if(current()){previous.disabled=index===0;next.disabled=following===null;}}
      }
      previous.onclick=()=>load(index-1);
      next.onclick=()=>{cursors[index+1]=following;load(index+1);};
      load(0);
    }
    const shares=list=>list.map(a=>a.activity+' ('+pct(a.case_share_in_cluster)+' vs '+pct(a.case_share_in_log)+')').join('; ')||'—';
    run.onclick=async()=>{
      const ticket=++reportTurn,current=()=>generation===state.generation&&box.isConnected&&ticket===reportTurn;
      ++reviewTurn;lastReport=null;exports.enable(false);review.replaceChildren();out.replaceChildren();
      try{
        message.textContent='Clustering…';run.disabled=true;
        const body={};if(k.value)body.k=Number(k.value);if(state.caseType)body.case_type=state.caseType;
        if(filterOn())body.cohort=globalCohort();
        const r=await request('',body);
        if(!current())return;
        if(!r.cases){message.textContent='No cases match this selection.';return;}
        lastReport={format:'openworkgraph.trace-cluster-report.v1',request:body,report:r};exports.enable(true);
        const rows=r.clusters.map(c=>{
          const open=button('Inspect cases','secondary');open.setAttribute('aria-label','Inspect cases in cluster '+c.cluster);
          open.onclick=()=>{if(current())inspect(body,c,r.case_notion);};
          return ['Cluster '+c.cluster,number(c.cases)+' ('+pct(c.share)+')',number(c.variants),
          c.median_throughput_seconds===null?'—':duration(c.median_throughput_seconds),c.mean_events_per_case===null?'—':c.mean_events_per_case.toFixed(1),
          (c.top_variants[0]||{activities:[]}).activities.join(' → '),shares(c.more_common_activities),shares(c.less_common_activities),open];
        });
        const how=r.k_chosen_by==='silhouette'?r.k+' clusters chosen by silhouette ('+(r.silhouette===null?'—':r.silhouette.toFixed(2))+')':r.k+' clusters as requested';
        out.replaceChildren(el('div',Number(r.cases).toLocaleString()+' cases, '+Number(r.variants).toLocaleString()+' variants; '+how+'.'+(r.variants_assigned_to_nearest?' '+Number(r.variants_assigned_to_nearest).toLocaleString()+' rare variants joined their nearest cluster.':''),'muted'),
          table(['Cluster','Cases','Variants','Median throughput','Events per case','Most common variant','More common than in the log','Less common than in the log','Evidence'],rows),
          el('div','Features use '+number(r.activities_in_features)+' of '+number(r.activities_in_log)+' activities. '+number(r.variants_clustered)+' variants were clustered; '+number(r.variants_assigned_to_nearest)+' were assigned to their nearest cluster. The report lists up to five top variants and six contrasting activities per side.','muted'),
          el('div',r.interpretation,'muted'));
        message.textContent='';
      }catch(error){if(current())message.textContent=error.message;}finally{if(current())run.disabled=false;}
    };
    return box;
  }

  const sections=Object.freeze({impactSection,breakdownSection,clusterSection,rootCauseSection});
  window.owgEventLogComparison={bind};
  // Pure request and result builders, for direct checks (impactRows formats
  // with the bound duration and pct helpers).
  window.__owgEventLogComparisonModel=Object.freeze({impactSpec,impactRows});
  window.owgDashboardModules?.publishContract?.('event-log','event-log-comparison-v1',window.owgEventLogComparison);
})();
