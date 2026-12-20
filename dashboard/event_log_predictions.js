/* Event-log predictions: remaining-time, outcome and next-activity predictions and their monitoring.
 * Split from event_log_workspace.js without behavior change. The workspace
 * binds its shared helpers through the versioned event-log-predictions-v1 contract;
 * this file has no other access to workspace state. */
(function(){
  'use strict';
  // Workspace helpers, bound by the event-log workspace before rendering.
  let el,pct,duration,state,table,button,field,input,select,api,show,section,globalCohort,filterOn,exportButtons,monitoringRows,activityLabelLookup;
  const KIT=["el","pct","duration","state","table","button","field","input","select","api","show","section","globalCohort","filterOn","exportButtons","monitoringRows","activityLabelLookup"];
  function bind(kit){
    const missing=KIT.filter(name=>!kit||kit[name]===undefined);
    if(missing.length)throw new Error('Event-log workspace helpers missing: '+missing.join(', '));
    ({el,pct,duration,state,table,button,field,input,select,api,show,section,globalCohort,filterOn,exportButtons,monitoringRows,activityLabelLookup}=kit);
    return sections;
  }
  function predictionSpec(values){
    const ends=values.ends;
    if(!Array.isArray(ends)||!ends.length||ends.length>20||ends.some(label=>typeof label!=='string'||!label.length||label.length>200))throw new Error('List the activities that end a case.');
    const spec={end_activities:ends,limit:50};
    if(values.outcome==='duration_over'){const h=Number(values.hours);if(!(h>0))throw new Error('Enter the hours for the outcome.');spec.outcome={kind:'duration_over',seconds:Math.round(h*3600)};}
    if(values.outcome==='contains_activity'){if(!values.activity)throw new Error('Choose the outcome activity.');spec.outcome={kind:'contains_activity',activity:values.activity};}
    if(values.estimator==='survival')spec.estimator='survival';
    else if(values.estimator&&values.estimator!=='completed_cases')throw new Error('Choose what to learn from.');
    return spec;
  }

  function predictionCaseButton(inspection,caseId){
    const open=button('Open case','secondary');open.setAttribute('aria-label','Open case '+caseId);
    open.onclick=()=>inspection.open(caseId);
    return open;
  }

  function predictionCaseStatus(result){
    return {
      not_in_selection:'This case key does not match any case in the current selection.',
      completed:'This case has reached one of the selected end activities.',
      unsupported:'This open case has too little comparable history for an estimate.'
    }[result.case_selection];
  }

  // What usually happens next in open cases, learned from completed cases and checked by a temporal backtest.
  function nextActivityLandmarksPanel(post,getSettings,valid,inspection){
    const panel=document.createElement('details');panel.id='owgNextLandmarks';
    const dates=input('owgNextLandmarkDates','text','2026-01-01, 2026-02-01');
    const days=input('owgNextLandmarkDays','number');days.min='1';days.max='365';days.value='30';
    const support=input('owgNextLandmarkSupport','number');support.min='1';support.max='10000';support.value='5';
    const training=input('owgNextLandmarkTraining','number');training.min='1';training.max='10000';training.value='10';
    const run=button('Evaluate historical cutoffs','secondary');run.id='owgNextLandmarkRun';
    const notice=el('p',null,'muted');notice.setAttribute('role','status');
    const summary=el('div'),detail=el('div'),evidence=el('div');
    let report=null,turn=0,pageTurn=0;
    const active=t=>valid()&&panel.isConnected&&t===turn;
    const share=v=>v==null?'—':pct(v);
    const bounds=b=>b?share(b.lower)+' – '+share(b.upper):'—';
    const pp=v=>v==null?'—':(v>0?'+':'')+(100*v).toFixed(1)+' pp';
    const delta=b=>pp(b.lower)+' – '+pp(b.upper);
    const name=x=>x.case_ends?'(case ends)':x.activity;
    const predicted=list=>list.length?list.map(x=>name(x)+' '+share(x.probability)).join(', '):'Abstained';
    const downloads=exportButtons('owg-next-activity-landmarks',()=>report,r=>[
      ['cutoff','observed_until','training_cases','open_at_cutoff','ambiguous_open_membership','membership_sensitive_top1_lower','membership_sensitive_top1_upper','predicted','resolved_predictions','top1_hits','top1_lower','top1_upper','top3_lower','top3_upper','paired_last_lower','paired_last_upper','review_sha256'],
      ...r.landmarks.map(l=>[l.cutoff,l.observed_until,l.training_cases,l.open_at_cutoff,l.ambiguous_open_membership,l.top1.membership_sensitive_hit_share_bounds.lower,l.top1.membership_sensitive_hit_share_bounds.upper,l.top1.predicted,l.top1.resolved_predictions,l.top1.hits,
        l.top1.whole_population_hit_share_bounds.lower,l.top1.whole_population_hit_share_bounds.upper,
        l.top3.whole_population_hit_share_bounds.lower,l.top3.whole_population_hit_share_bounds.upper,
        l.paired_vs_last_activity.paired_hit_share_change_bounds.lower,l.paired_vs_last_activity.paired_hit_share_change_bounds.upper,r.review_sha256])]);
    function clear(){++turn;++pageTurn;report=null;summary.replaceChildren();detail.replaceChildren();evidence.replaceChildren();downloads.enable(false);run.disabled=false;}
    for(const c of [dates,days,support,training])c.addEventListener('input',()=>{clear();notice.textContent='Settings changed; evaluate again.';});
    function browse(landmark,status){
      const t=turn,p=++pageTurn,identity=report;
      if(!identity)return;
      const heading=el('h5','Open cases at '+landmark.cutoff);heading.tabIndex=-1;
      const progress=el('p',null,'muted');progress.setAttribute('role','status');
      const rows=el('div'),prev=button('Previous page','secondary'),next=button('Next page','secondary');
      evidence.replaceChildren(heading,progress,rows,prev,next);heading.focus();
      let offset=0,following=null,seq=0;
      async function load(start){
        const n=++seq,live=()=>active(t)&&p===pageTurn&&n===seq;
        prev.disabled=next.disabled=true;progress.textContent='Loading reviewed cases…';
        try{
          const result=await post('/landmarks/evidence',{settings:identity.inputs,expected_review_sha256:identity.review_sha256,
            cutoff:landmark.cutoff,status,offset:start,limit:50});
          if(!live())return;
          offset=start;following=result.next_offset;
          progress.textContent=result.total+' cases in this selection.';
          rows.replaceChildren(table(['Case','Last known activity','Model top 3','Current-activity baseline','Recorded next activity','Outcome / abstention','Evidence'],
            result.cases.map(c=>[c.case_id,c.last_activity,predicted(c.model)+(c.distribution_scores?.model?' · Brier '+c.distribution_scores.model.brier.map(v=>v.toFixed(3)).join(' – '):''),predicted(c.last_activity_baseline),
              c.actual_next_activity??'Unresolved', [c.outcome_reason,c.abstention_reason].filter(Boolean).join(' · ')||'Resolved',
              predictionCaseButton(inspection,c.case_id)])));
        }catch(error){if(live()){progress.textContent=error.message;rows.replaceChildren();following=null;}}
        finally{if(live()){prev.disabled=offset===0;next.disabled=following===null;}}
      }
      prev.onclick=()=>load(Math.max(0,offset-50));next.onclick=()=>load(following);load(0);
    }
    function show(l){
      ++pageTurn;evidence.replaceChildren();
      const scoreRows=[['History model top 1',l.top1],['History model top 3',l.top3],
        ['Overall top 1',l.overall_baseline],['Current activity top 1',l.last_activity_baseline]];
      const actions=el('div',null,'row');
      for(const status of ['all','resolved','unresolved','abstained']){
        const b=button('Review '+status+' cases','secondary');b.onclick=()=>browse(l,status);actions.append(b);
      }
      detail.replaceChildren(el('h4','Landmark '+l.cutoff),
        el('p','Training: '+l.training_cases+' cases; '+l.training_cases_excluded_ambiguous_timestamps+' excluded for ambiguous timestamps. Observed through '+l.observed_until+
          (l.observation_window_shortened_by_log_end?' (shortened at log end).':'.'),'muted'),
        el('p','Open population: '+l.open_population_size_bounds.lower+' – '+l.open_population_size_bounds.upper+
          ' cases. '+l.ambiguous_open_membership+' mixed completion ties are excluded from prediction.','muted'),
        table(['Estimator','Predicted','Resolved','Hits','Resolved accuracy','Definitely-open bounds','Membership-sensitive bounds'],
          scoreRows.map(([label,s])=>[label,s.predicted,s.resolved_predictions,s.hits,share(s.resolved_accuracy),bounds(s.whole_population_hit_share_bounds),bounds(s.membership_sensitive_hit_share_bounds)])),
        ...(l.ambiguous_open_membership?[el('h5','Uncertain membership examples'),
          table(['Case','Last visible timestamp','Tied activities'],l.ambiguous_membership_examples.map(r=>[
            r.case_id,r.last_event_at,r.last_timestamp_activities.join(' · ')])),
          el('p',l.ambiguous_membership_examples_truncated?'Showing the first 100 examples; the full count is included in the bounds.':'All uncertain membership cases shown.','muted')]:[]),
        table(['Paired comparison','Common predictions','Resolved pairs','Hit-share difference bounds'],
          [['Overall',l.paired_vs_overall],['Current activity',l.paired_vs_last_activity]].map(([label,s])=>
            [label,s.paired_predictions,s.paired_resolved,delta(s.paired_hit_share_change_bounds)])),
        el('h5','Top prediction calibration'),table(['Probability bin','Predicted','Resolved','Mean probability','Observed hit-share bounds'],
          l.calibration.bins.map(b=>[share(b.lower)+' – '+share(b.upper),b.predicted,b.resolved,share(b.mean_top1_probability),bounds(b.observed_hit_share_bounds)])),
        ...(l.distribution_validation?[
          el('h5','Full next-activity probability distribution validation'),
          el('p','Lower loss is better. The full empirical distribution is scored, including probability on synthetic case end; unresolved observations are not scored as case end.','muted'),
          table(['Estimator','Predicted / open','Resolved','Zero actual probability','Mean END mass','Resolved Brier','Brier bounds','Resolved clipped log loss','Log-loss bounds'],
            Object.entries(l.distribution_validation.estimators).map(([key,s])=>{
              const n=v=>v==null?'—':Number(v).toFixed(4);
              const b=v=>n(v.lower)+' – '+n(v.upper);
              return [key.replaceAll('_',' '),s.predicted+' / '+s.population,s.resolved,s.resolved_zero_actual_probability,share(s.mean_synthetic_end_mass),
                n(s.brier.resolved_mean),b(s.brier.predicted_population_mean_bounds),n(s.clipped_log_loss.resolved_mean),b(s.clipped_log_loss.predicted_population_mean_bounds)];})),
          table(['Paired history minus baseline','Common predictions','Resolved pairs','Brier difference bounds','Log-loss difference bounds'],
            Object.entries(l.distribution_validation.paired_comparisons).map(([k,s])=>{
              const b=v=>v.lower==null?'—':v.lower.toFixed(4)+' – '+v.upper.toFixed(4);
              return [k.replaceAll('_',' '),s.paired_predictions,s.paired_resolved,b(s.brier.paired_population_mean_difference_bounds),b(s.clipped_log_loss.paired_population_mean_difference_bounds)];})),
          ...l.distribution_validation.interpretation.map(t=>el('p',t,'muted'))
        ]:[]),
        el('h5','Outcome and abstention accounting'),table(['Outcome','Cases'],Object.entries(l.outcomes)),
        table(['Abstention','Cases'],Object.entries(l.abstentions)),actions);
    }
    run.onclick=async()=>{
      clear();const t=turn;run.disabled=true;notice.textContent='Evaluating historical landmarks…';
      try{
        const settings=getSettings();
        if(!settings.end_activities.length)throw Error('Set completion labels in the next-activity controls first.');
        const cutoffs=dates.value.split(',').map(x=>x.trim()).filter(Boolean).map(x=>/^\d{4}-\d{2}-\d{2}$/.test(x)?x+'T00:00:00Z':x);
        const packet={format:'openworkgraph.next-activity-landmarks.v1',cutoffs,horizon_days:Number(days.value),
          min_support:Number(support.value),minimum_training_cases:Number(training.value),...settings};
        const r=await post('/landmarks',packet);if(!active(t))return;
        report=r;
        const picker=select('owgNextLandmarkPicker',r.landmarks.map((l,i)=>[String(i),l.cutoff]));
        picker.onchange=()=>show(r.landmarks[Number(picker.value)]);
        const assumptions=el('ul');r.assumptions.forEach(a=>assumptions.append(el('li',a)));
        summary.replaceChildren(table(['Cutoff','Open cases','Training cases','Prediction coverage','Top 1 hit-share bounds','Top 3 hit-share bounds'],
          r.landmarks.map(l=>[l.cutoff,l.open_at_cutoff+(l.ambiguous_open_membership?' (+ '+l.ambiguous_open_membership+' uncertain)':''),l.training_cases,share(l.top1.prediction_coverage),
            bounds(l.top1.whole_population_hit_share_bounds),bounds(l.top3.whole_population_hit_share_bounds)])),
          el('p',r.distinct_open_cases_across_landmarks+' distinct open cases; '+r.repeated_open_cases_across_landmarks+
            ' appear at multiple landmarks. No pooled independent accuracy is reported.','muted'),
          field('Inspect landmark',picker),assumptions);
        show(r.landmarks[0]);downloads.enable(true);notice.textContent='Historical evaluation complete. This is not prospective validation.';
      }catch(error){if(active(t))notice.textContent=error.message;}
      finally{if(active(t))run.disabled=false;}
    };
    panel.append(el('summary','Historical as-of next-activity validation'),
      el('p','Evaluate open cases at explicit historical cutoffs. Learn only from earlier visible completions; score the first subsequent event. Uses the entire selected case notion, not the global filter.','muted'),
      field('UTC dates or timestamps (comma-separated)',dates),field('Observation horizon (days)',days),
      field('Minimum matching steps',support),field('Minimum training cases',training),run,notice,downloads.node,summary,detail,evidence);
    return {panel,clear};
  }

  function nextActivitySection(activityNames,inspection){
    const box=section('Next activity in open cases');box.id='owgNextActivity';
    box.appendChild(el('div','Estimate what usually comes next in each open case, from completed cases that had the same recent activities. Check the backtest before relying on it.','muted'));
    const ends=input('owgNextEnds','text','Choose or enter one exact activity');ends.maxLength=200;
    const endLabels=[];const endListView=el('ul');endListView.id='owgNextEndLabels';
    const addEnd=button('Add end activity','secondary');addEnd.id='owgNextAddEnd';
    const endStatus=el('div',null,'muted');endStatus.setAttribute('role','status');
    const listId='owgNextEndsList';const list=document.createElement('datalist');list.id=listId;activityNames.slice(0,500).forEach(a=>{const o=document.createElement('option');o.value=a;list.appendChild(o);});ends.setAttribute('list',listId);
    const history=select('owgNextHistory',[['1','1 activity'],['2','2 activities'],['3','3 activities'],['4','4 activities']]);history.value='2';
    const exact=input('owgNextCaseKey','text');exact.maxLength=200;
    const run=button('Predict next activities','secondary');run.id='owgNextRun';
    const out=el('div');out.id='owgNextResults';out.setAttribute('role','status');
    const evidence=el('div');evidence.id='owgNextTrainingEvidence';
    const row=el('div',null,'row');row.style.alignItems='end';row.append(field('Activity that ends a case',ends),addEnd,field('Recent history to match',history),field('Exact case key (optional)',exact),run);
    box.append(row,list,endListView,endStatus,out,evidence);
    const generation=state.generation;
    const base='/v1/event-logs/'+encodeURIComponent(state.logId)+'/next-activity';
    const post=async(path,spec)=>(await api(base+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(spec)})).json();
    const name=n=>n.case_ends?'(case ends)':n.activity;
    const historyText=list=>list.length?list.map(value=>JSON.stringify(value)).join(' → '):'All completed-case steps';
    let turn=0,selection=0;
    const current=t=>generation===state.generation&&box.isConnected&&t===turn;
    const exactEndSelection=()=>{
      if(ends.value.length)throw new Error('Add the entered end activity before predicting.');
      if(!endLabels.length)throw new Error('Add the activities that end a case.');
      return [...endLabels];
    };
    const landmarks=nextActivityLandmarksPanel(post,()=>({
      end_activities:exactEndSelection(),history:Number(history.value),
      ...(state.caseType?{case_type:state.caseType}:{})}),()=>generation===state.generation&&box.isConnected,inspection);
    box.append(landmarks.panel);
    for(const control of [ends,history,exact])control.addEventListener('input',()=>{
      ++turn;run.disabled=false;out.replaceChildren();evidence.replaceChildren();landmarks.clear();
    });
    const invalidate=()=>{++turn;run.disabled=false;out.replaceChildren();evidence.replaceChildren();landmarks.clear();};
    const drawEnds=()=>endListView.replaceChildren(...endLabels.map((label,index)=>{
      const item=el('li',JSON.stringify(label)+' '),remove=button('Remove','secondary');
      remove.setAttribute('aria-label','Remove end activity '+label);
      remove.onclick=()=>{endLabels.splice(index,1);drawEnds();invalidate();};item.appendChild(remove);return item;
    }));
    addEnd.onclick=()=>{
      const value=ends.value;
      if(!value.length){endStatus.textContent='Enter an activity label.';return;}
      if(endLabels.includes(value)){endStatus.textContent='This activity is already selected.';return;}
      if(endLabels.length>=20){endStatus.textContent='Select at most 20 end activities.';return;}
      endLabels.push(value);ends.value='';endStatus.textContent='';drawEnds();invalidate();
    };
    function inspect(t,settings,snapshot,prediction){
      const selected=++selection,active=()=>current(t)&&selected===selection;
      const title=el('h4','Training observations for '+prediction.case_id);title.tabIndex=-1;
      const status=el('div');status.setAttribute('role','status');
      const rows=el('div'),nav=el('div',null,'row'),previous=button('Previous page','secondary'),next=button('Next page','secondary');
      nav.append(previous,next);evidence.replaceChildren(title,el('p',historyText(prediction.matched_history),'muted'),status,rows,nav);title.focus();
      const cursors=[null];let page=0,more=null;
      async function load(index){
        status.textContent='Loading completed-case steps…';rows.replaceChildren();previous.disabled=next.disabled=true;
        try{
          const result=await post('/training-evidence',{settings,case_id:prediction.case_id,expected_snapshot:snapshot,after:cursors[index]});
          if(!active())return;
          page=index;more=result.next_after;
          status.textContent=Number(result.support).toLocaleString()+' matching completed-case steps. Showing '+result.occurrences.length+'.';
          rows.replaceChildren(table(['Completed case','Step','Activity','Recorded next step','Evidence'],result.occurrences.map(item=>[
            item.case_id,item.step,item.activity,item.case_ends?'Case ended':item.next_activity,predictionCaseButton(inspection,item.case_id)
          ])));
          previous.disabled=page===0;next.disabled=more===null;
        }catch(error){if(active())status.textContent=error.message;}
      }
      previous.onclick=()=>load(page-1);next.onclick=()=>{cursors[page+1]=more;load(page+1);};
      load(0);
    }
    run.onclick=async()=>{
      const t=++turn;
      run.disabled=true;out.replaceChildren(el('div','Estimating next activities…','muted'));evidence.replaceChildren();
      try{
        const spec={end_activities:exactEndSelection(),history:Number(history.value),limit:50};
        if(state.caseType)spec.case_type=state.caseType;
        if(filterOn())spec.cohort=globalCohort();
        const caseId=exact.value;
        const r=await post('',{...spec,...(caseId?{case_id:caseId}:{})});
        if(!current(t))return;
        const b=r.backtest;
        const quality=b.available?'Backtest on '+Number(b.test_cases).toLocaleString()+' cases that ended after '+String(b.cutoff_case_ended_at).slice(0,10)+': the first guess was right '+pct(b.top1_accuracy)+' of the time and one of the top three '+pct(b.top3_accuracy)+', against '+pct(b.baseline_current_activity_only)+' when looking at the current activity only and '+pct(b.baseline_most_frequent_next)+' when always guessing the most common step.':'No backtest: '+b.reason+'.';
        const rows=r.predictions.map(p=>{
          const actions=el('div',null,'row');actions.append(predictionCaseButton(inspection,p.case_id));
          const training=button('Inspect training observations','secondary');training.setAttribute('aria-label','Inspect training observations for '+p.case_id);
          training.onclick=()=>inspect(t,spec,r.evidence_snapshot,p);actions.append(training);
          return [p.case_id,p.last_activity,p.next.map(n=>name(n)+' '+pct(n.probability)).join(', '),historyText(p.matched_history),Number(p.support).toLocaleString(),actions];
        });
        const expected=r.expected_next_across_open_cases.map(e=>[name(e),e.expected_cases.toLocaleString()]);
        const heading=caseId?'Selected case':rows.length<r.open_cases?'Most recently active open cases (showing '+rows.length+' of '+Number(r.open_cases).toLocaleString()+')':'Most recently active open cases';
        out.replaceChildren(
          el('div',Number(r.open_cases).toLocaleString()+' open and '+Number(r.completed_cases).toLocaleString()+' completed cases. '+quality),
          el('h4','Expected next steps across open cases'),table(['Next step','Expected cases'],expected),
          el('h4',heading),
          rows.length?table(['Case','Last activity','Likely next','Matched on','Completed-case steps behind it','Evidence'],rows):el('div',predictionCaseStatus(r)||'No open cases.','muted'),
          el('div',r.interpretation,'muted'));
      }catch(error){if(current(t))out.replaceChildren(el('div',error.message,'muted'));}
      finally{if(current(t))run.disabled=false;}
    };
    return box;
  }

  // Remaining-time cell: from the last event, or (censoring-aware) from the end of the log; a withheld estimate shows its lower bound.
  const remainingText=p=>p.estimate_withheld?'more than '+duration(p.remaining_at_least_seconds)+' (withheld)':duration(p.median_remaining_seconds)+(p.remaining_measured_from==='end_of_log'?' from now':'');
  const asOfBacktestText=b=>{
    const head='As-of backtest at '+String(b.cutoff).slice(0,10)+': '+Number(b.cases_in_progress_at_cutoff).toLocaleString()+' cases were in progress';
    if(!b.available)return head+'. No score: '+b.reason+'.';
    const c=b.completed_cases_estimator;
    return head+'; '+Number(b.scored_cases).toLocaleString()+' have finished since. Typical error '+duration(b.mean_absolute_error_seconds)+' vs '+duration(c.mean_absolute_error_seconds)+
      ' learning from completed cases only; the range held the actual time '+pct(b.p10_p90_coverage)+' of the time vs '+pct(c.p10_p90_coverage)+' (target 80%). '+
      Number(b.still_open_unscored_cases).toLocaleString()+' are still open and not scored'+(b.still_open_already_beyond_p90?', '+Number(b.still_open_already_beyond_p90).toLocaleString()+' already past their 90th percentile':'')+'. '+b.scoring_note;
  };

  function predictionSection(activityNames,inspection){
    const box=section('Predict open cases');box.id='owgEventLogPredictions';
    box.appendChild(el('div','Estimate how much longer open cases will take, and how likely an outcome is, from cases that were at the same point. Learning from completed cases only is biased toward short times when long cases are still open; including still-open cases corrects for that and takes into account how long each case has already waited. A backtest shows how accurate these estimates have been. Estimates are not commitments, and nobody is rated.','muted'));
    const ends=input('owgPredictEnds','text','Choose or enter one exact activity');ends.maxLength=200;
    const endLabels=[];const endListView=el('ul');endListView.id='owgPredictEndLabels';
    const addEnd=button('Add end activity','secondary');addEnd.id='owgPredictAddEnd';
    const endStatus=el('div',null,'muted');endStatus.setAttribute('role','status');
    const listId='owgPredictEndsList';const list=document.createElement('datalist');list.id=listId;
    activityNames.slice(0,500).forEach(a=>{const o=document.createElement('option');o.value=a;list.appendChild(o);});ends.setAttribute('list',listId);
    const selectedEnds=()=>{
      if(ends.value.length)throw new Error('Add the entered end activity before predicting.');
      return [...endLabels];
    };
    const outcome=select('owgPredictOutcome',[['','Remaining time only'],['duration_over','Case takes longer than…'],['contains_activity','Case will include activity…']]);
    const hours=input('owgPredictHours','number');hours.min='0';hours.step='any';
    const activity=select('owgPredictActivity',activityNames.slice(0,500).map(x=>[x,x]));
    const estimator=select('owgPredictEstimator',[['completed_cases','Completed cases only'],['survival','Completed and still-open cases']]);
    const exact=input('owgPredictCaseKey','text');exact.maxLength=200;
    const rankLabels={age:'Longest open',idle:'Longest idle',remaining:'Longest estimated remaining time',outcome:'Highest estimated outcome likelihood'};
    const rankBy=select('owgPredictRank',[['automatic','Automatic'],...Object.entries(rankLabels)]);
    const limit=select('owgPredictResultsLimit',[25,50,100,200].map(n=>[String(n),String(n)]));limit.value='50';
    const run=button('Predict');run.id='owgPredictRun';
    const watch=button('Monitor quality over time','secondary');watch.id='owgPredictMonitor';
    const f={hours:field('Hours',hours),activity:field('Activity',activity)};
    const outcomeExact=input('owgPredictOutcomeExact','text','Exact activity label (optional)');outcomeExact.maxLength=400;
    const outcomeLookup=activityLabelLookup(outcomeExact,{id:part=>'owgPredictOutcomeActivity'+part,subject:'prediction outcome activity'});
    const outcomeNote=el('div','An exact label overrides the suggestion; matching is literal.','muted');
    f.activity.append(field('Exact outcome activity',outcomeExact),outcomeLookup.wrap,outcomeNote);
    let suggestion=activity.value,addedOutcome=null;
    outcomeExact.addEventListener('input',()=>{
      outcomeLookup.reset();
      if(addedOutcome){addedOutcome.remove();addedOutcome=null;}
      const value=outcomeExact.value;
      if(value&&Array.from(value).length<=200){
        if(!Array.from(activity.options).some(option=>option.value===value)){
          addedOutcome=document.createElement('option');addedOutcome.value=value;addedOutcome.textContent=value;activity.appendChild(addedOutcome);
        }
        activity.value=value;outcomeNote.textContent='An exact label overrides the suggestion; matching is literal.';
      }else{
        activity.value=value?'':suggestion;
        outcomeNote.textContent=value?'Activity labels must have at most 200 characters.':'An exact label overrides the suggestion; matching is literal.';
      }
      activity.dispatchEvent(new Event('input',{bubbles:true}));
      ++watchTurn;monitorOut.replaceChildren();watch.disabled=false;
    });
    activity.addEventListener('change',()=>{
      const selected=activity.value;
      if(addedOutcome){addedOutcome.remove();addedOutcome=null;}
      if(Array.from(activity.options).some(option=>option.value===selected))suggestion=selected;
      activity.value=suggestion;outcomeExact.value='';outcomeLookup.reset();
      outcomeNote.textContent='An exact label overrides the suggestion; matching is literal.';
      ++watchTurn;monitorOut.replaceChildren();watch.disabled=false;
    });
    const sync=()=>{
      show(f.hours,outcome.value==='duration_over');show(f.activity,outcome.value==='contains_activity');
      rankBy.querySelector('option[value="outcome"]').disabled=!outcome.value;
      if(!outcome.value&&rankBy.value==='outcome')rankBy.value='automatic';
      rankBy.disabled=limit.disabled=Boolean(exact.value);
    };
    const row=el('div',null,'row');row.style.alignItems='end';row.append(field('Activity that ends a case',ends),addEnd,field('Also predict',outcome),f.hours,f.activity,field('Learn from',estimator),field('Exact case key (optional)',exact),
      field('Rank estimates by',rankBy),field('Maximum estimates shown',limit),run,watch);
    const out=el('div');out.id='owgPredictResults';out.setAttribute('role','status');
    const monitorOut=el('div');monitorOut.id='owgPredictMonitoring';monitorOut.setAttribute('role','status');
    const snapButton=button('Save a snapshot to score later','secondary');snapButton.id='owgPredictSnapshot';
    const snapOut=el('div');snapOut.id='owgPredictSnapshots';
    const snapStatus=el('div',null,'muted');snapStatus.id='owgPredictSnapshotStatus';snapStatus.setAttribute('role','status');snapStatus.setAttribute('aria-live','polite');
    box.append(row,list,endListView,endStatus,out,monitorOut,el('h4','Prediction snapshots'),
      el('div','A snapshot freezes today\u2019s estimates for every open case (completed-cases learning). After you append newer events, score it to see how the estimates held up against what actually happened.','muted'),
      snapButton,snapStatus,snapOut);
    const generation=state.generation;
    const snapBase=()=>'/v1/event-logs/'+encodeURIComponent(state.logId)+'/prediction-snapshots';
    const listSnapshots=async()=>{
      const r=await (await api(snapBase())).json();
      if(generation!==state.generation)return;
      if(!r.snapshots.length){snapOut.replaceChildren(el('div','No snapshots yet.','muted'));return;}
      const list=el('ul');
      r.snapshots.forEach(sn=>{
        const li=el('li',(sn.as_of||'').slice(0,16).replace('T',' ')+' · '+Number(sn.predicted_cases).toLocaleString()+' open cases frozen ');
        const score=button('Score now','secondary');score.setAttribute('aria-label','Score snapshot from '+(sn.as_of||''));
        const remove=button('Delete','secondary');remove.setAttribute('aria-label','Delete snapshot from '+(sn.as_of||''));
        const result=el('div');result.className='owgSnapshotScore';
        score.onclick=async()=>{
          try{
            const e=await (await api(snapBase()+'/'+encodeURIComponent(sn.snapshot_id)+'/evaluation')).json();
            const parts=[el('div',Number(e.finished_cases).toLocaleString()+' finished, '+Number(e.still_open_cases).toLocaleString()+' still open'+(e.cases_no_longer_in_log?', '+e.cases_no_longer_in_log+' no longer in the log':'')+'; '+duration(e.seconds_since_snapshot)+' of newer events.')];
            const t=e.remaining_time;
            if(t)parts.push(el('div','Typical error '+duration(t.mean_absolute_error_seconds)+' (median '+duration(t.median_absolute_error_seconds)+') vs '+(t.naive_mean_absolute_error_seconds===null?'—':duration(t.naive_mean_absolute_error_seconds))+' for one estimate for every case. Range covered '+pct(t.coverage_10_90)+' ['+pct(t.coverage_10_90_ci95[0])+', '+pct(t.coverage_10_90_ci95[1])+'] against 80% nominal. '+t.still_open_known_misses+' still-open cases are already past their range.'));
            else parts.push(el('div','No frozen case has finished yet; append newer events and score again.','muted'));
            if(e.outcome)parts.push(el('div','Outcome: Brier '+Number(e.outcome.brier_score).toFixed(3)+(e.outcome.base_rate_brier_score===null?'':' vs '+Number(e.outcome.base_rate_brier_score).toFixed(3)+' for the base rate')+'; happened in '+pct(e.outcome.observed_rate)+' against '+pct(e.outcome.mean_predicted)+' predicted.'));
            if(e.cases_with_inconsistent_observation)parts.push(el('div',
              e.cases_with_inconsistent_observation+' frozen cases have inconsistent observation timing and are not scored as completed.','muted'));
            const bounds=e.frozen_population_bounds;
            if(bounds&&bounds.frozen_cases){
              parts.push(el('div','Whole frozen population: '+bounds.known_inside_range+' known inside the range, '+
                bounds.known_outside_range+' known outside, '+bounds.range_membership_unknown+
                ' unknown. Eventual range coverage between '+pct(bounds.eventual_range_coverage_lower)+' and '+
                pct(bounds.eventual_range_coverage_upper)+'; at least '+duration(bounds.eventual_mae_lower_bound_seconds)+
                ' mean absolute error. Bounds assume complete observation, not confidence intervals.'));
            }
            const paired=e.paired_remaining_time;
            if(paired)parts.push(el('div','Paired time comparison: '+paired.paired_cases+' finished cases with both estimates · '+
              duration(paired.model_mae_seconds)+' OWG vs '+duration(paired.baseline_mae_seconds)+' naive error · '+
              paired.model_better_cases+' better, '+paired.baseline_better_cases+' worse, '+paired.tied_cases+' tied.'));
            const pop=e.paired_remaining_time_population;
            if(pop&&pop.paired_cases){
              const signed=v=>v===null?'—':(v<0?'−':v>0?'+':'')+duration(Math.abs(v));
              parts.push(el('div','Whole paired population: '+pop.paired_cases+' valid pairs, '+pop.cases_without_valid_pair+
                ' without a valid pair. Eventual OWG minus naive mean absolute error: '+
                signed(pop.eventual_mean_absolute_error_difference_lower_seconds)+' to '+
                signed(pop.eventual_mean_absolute_error_difference_upper_seconds)+
                ' (negative favors OWG). Model better in '+pop.model_better_cases_lower+'–'+pop.model_better_cases_upper+
                ' cases; baseline better in '+pop.baseline_better_cases_lower+'–'+pop.baseline_better_cases_upper+
                '. These are identification bounds, not confidence intervals.'));
            }
            const proper=e.proper_remaining_time_scores;
            if(proper&&proper.interval_80.eligible_cases){
              const it=proper.interval_80;
              parts.push(el('div','80% interval score (lower is better): '+(it.finished_mean_interval_score_seconds===null?'no finished scores':duration(it.finished_mean_interval_score_seconds))+
                '; population minimum '+duration(it.eventual_mean_interval_score_lower_seconds)+
                (it.eventual_mean_interval_score_upper_seconds===null?', upper bound unknown':' (all eligible cases finished)')+
                '. Mean frozen range width '+duration(it.mean_frozen_width_seconds)+
                '; '+it.finished_early_misses+' early misses, '+it.finished_late_misses+' late misses, '+it.censored_known_late_misses+' open known late misses. '+it.ineligible_cases+' ineligible cases.'));
              const quantiles=el('ul');
              for(const q of proper.quantiles)quantiles.appendChild(el('li','P'+Math.round(q.quantile*100)+
                ' pinball loss: '+(q.finished_mean_pinball_seconds===null?'—':duration(q.finished_mean_pinball_seconds))+
                ' finished; population minimum '+(q.eventual_mean_pinball_lower_seconds===null?'—':duration(q.eventual_mean_pinball_lower_seconds))+
                ' ('+q.eligible_cases+' eligible, '+q.ineligible_cases+' ineligible).'));
              parts.push(quantiles);
            }
            const ob=e.paired_outcome_bounds;
            if(ob)parts.push(el('div','Paired outcome risk: '+ob.known_outcome_cases+' known and '+ob.unknown_outcome_cases+
              ' unknown outcomes. Eventual OWG minus base-rate Brier difference between '+
              ob.eventual_model_minus_baseline_brier_lower.toFixed(3)+' and '+ob.eventual_model_minus_baseline_brier_upper.toFixed(3)+
              ' (negative favors OWG). '+ob.frozen_cases_without_paired_risk+' frozen cases lack paired risks.'));
            parts.push(el('div',e.interpretation,'muted'));result.replaceChildren(...parts);
          }catch(error){result.replaceChildren(el('div',error.message,'muted'));}
        };
        remove.onclick=async()=>{try{await api(snapBase()+'/'+encodeURIComponent(sn.snapshot_id)+'/delete',{method:'POST'});await listSnapshots();}catch(error){snapStatus.textContent=error.message;}};
        li.append(score,remove,result);list.appendChild(li);
      });
      snapOut.replaceChildren(list);
    };
    snapButton.onclick=async()=>{
      try{
        const spec={...predictionSpec({ends:selectedEnds(),outcome:outcome.value,hours:hours.value,activity:activity.value,estimator:'completed_cases'})};
        delete spec.limit;if(state.caseType)spec.case_type=state.caseType;
        const sn=await (await api(snapBase(),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(spec)})).json();
        snapStatus.textContent='Saved a snapshot of '+Number(sn.predicted_cases).toLocaleString()+' open cases'+(sn.unsupported_open_cases?' ('+sn.unsupported_open_cases+' without enough comparable history)':'')+'.';
        await listSnapshots();
      }catch(error){snapStatus.textContent=error.message;}
    };
    listSnapshots().catch(()=>{});
    let predictTurn=0,watchTurn=0;
    const invalidate=()=>{
      ++predictTurn;++watchTurn;out.replaceChildren();monitorOut.replaceChildren();run.disabled=false;watch.disabled=false;sync();
    };
    const drawEnds=()=>endListView.replaceChildren(...endLabels.map((label,index)=>{
      const item=el('li',JSON.stringify(label)+' '),remove=button('Remove','secondary');
      remove.setAttribute('aria-label','Remove end activity '+label);
      remove.onclick=()=>{endLabels.splice(index,1);drawEnds();invalidate();};item.appendChild(remove);return item;
    }));
    addEnd.onclick=()=>{
      const value=ends.value;
      if(!value.length){endStatus.textContent='Enter an activity label.';return;}
      if(endLabels.includes(value)){endStatus.textContent='This activity is already selected.';return;}
      if(endLabels.length>=20){endStatus.textContent='Select at most 20 end activities.';return;}
      endLabels.push(value);ends.value='';endStatus.textContent='';drawEnds();invalidate();
    };
    for(const control of [ends,outcome,hours,activity,estimator,exact,rankBy,limit])control.addEventListener('input',invalidate);
    sync();
    run.onclick=async()=>{
      const t=++predictTurn;
      const current=()=>generation===state.generation&&box.isConnected&&t===predictTurn;
      run.disabled=true;out.replaceChildren(el('div','Estimating open cases…','muted'));
      try{
        const spec=predictionSpec({ends:selectedEnds(),outcome:outcome.value,hours:hours.value,activity:activity.value,estimator:estimator.value});
        if(exact.value){spec.case_id=exact.value;spec.limit=1;}else spec.limit=Number(limit.value);
        const rank=spec.case_id?'automatic':rankBy.value;
        if(state.caseType)spec.case_type=state.caseType;
        if(filterOn())spec.cohort=globalCohort();
        const path='/v1/event-logs/'+encodeURIComponent(state.logId)+'/predictions';
        const r=await (await api(path+(rank==='automatic'?'':'?rank_by='+encodeURIComponent(rank)),
          {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(spec)})).json();
        if(!current())return;
        const b=r.backtest;
        const quality=b.design==='as_of_replay'?asOfBacktestText(b):b.available?'Backtest on '+Number(b.scored_prefixes).toLocaleString()+' later steps: typical error '+duration(b.mean_absolute_error_seconds)+' vs '+duration(b.naive_mean_absolute_error_seconds)+' for a naive guess; the range held the actual time '+pct(b.p10_p90_coverage)+' of the time (target 80%).'+(b.brier_score!==undefined?' Outcome Brier score '+b.brier_score.toFixed(3)+' vs '+b.base_rate_brier_score.toFixed(3)+' for the base rate.':''):'No backtest: '+b.reason+'.';
        const headers=['Case','Latest activity','Open for','Idle for','Expected remaining','Likely range',...(spec.outcome?['Outcome likelihood']:[]),'Based on','Evidence'];
        const rows=r.predictions.map(p=>[p.case_id,p.last_activity,duration(p.age_seconds),duration(p.idle_seconds),remainingText(p),
          (p.remaining_p10_seconds===null?'unknown':duration(p.remaining_p10_seconds))+' – '+(p.remaining_p90_seconds===null?'unknown':duration(p.remaining_p90_seconds)),
          ...(spec.outcome?[p.outcome_probability_ci95?pct(p.outcome_probability)+' ['+pct(p.outcome_probability_ci95[0])+', '+pct(p.outcome_probability_ci95[1])+']':'—']:[]),
          Number(p.comparable_cases).toLocaleString()+' cases ('+({same_activity_and_step:'same step',same_activity:'same activity',all_completed_cases:'all cases',all_cases:'all cases'})[p.basis]+')'+
            (p.comparable_cases_still_open?', '+Number(p.comparable_cases_still_open).toLocaleString()+' still open':''),
          predictionCaseButton(inspection,p.case_id)]);
        const selection=predictionCaseStatus(r);
        const report={...r,selected_case_id:spec.case_id??null};
        const exports=exportButtons('owgPredictExport',()=>report,value=>{
          const coverage=[value.log.log_id,value.case_notion,value.as_of,value.settings.estimator,value.selected_case_id?'':value.ranked_by,value.selected_case_id,
            value.open_cases,value.predicted_open_cases,value.predictions.length,value.predictions_truncated];
          const columns=['Log ID','Case notion','As of (UTC)','Estimator','Ranked by','Selected case key','Open cases','Cases with comparable history','Estimates shown','Truncated',
            'Case','Latest activity','Open seconds','Idle seconds','Median remaining seconds','Low remaining seconds','High remaining seconds','At least remaining seconds','Estimate withheld',
            'Outcome probability','Outcome CI low','Outcome CI high','Comparable cases','Comparable still open','Basis'];
          const data=value.predictions.map(p=>[...coverage,p.case_id,p.last_activity,p.age_seconds,p.idle_seconds,
            p.median_remaining_seconds,p.remaining_p10_seconds,p.remaining_p90_seconds,p.remaining_at_least_seconds,p.estimate_withheld??false,
            p.outcome_probability,p.outcome_probability_ci95?.[0],p.outcome_probability_ci95?.[1],p.comparable_cases,p.comparable_cases_still_open,p.basis]);
          return [columns,...(data.length?data:[[...coverage,...Array(columns.length-coverage.length).fill('')]])];
        });
        exports.enable(true);
        out.replaceChildren(el('div',Number(r.open_cases).toLocaleString()+' open cases; '+Number(r.predicted_open_cases).toLocaleString()+' have enough comparable history'+
            (r.withheld_estimates?'; '+Number(r.withheld_estimates).toLocaleString()+' estimates withheld because too many comparable cases are still open':'')+'.','muted'),
          el('div',r.log.name+' · '+r.case_notion+(r.as_of?' · As of '+r.as_of.replace('T',' ').replace('Z',' UTC'):''),'muted'),
          el('div',quality,'muted'),
          ...(!spec.case_id&&rows.length?[el('div','Showing '+rows.length+' of '+Number(r.predicted_open_cases).toLocaleString()+' estimates · '+rankLabels[r.ranked_by]+'.'+
            (r.ranked_by==='remaining'&&r.withheld_estimates?' Withheld medians appear first.':'')+
            (r.predictions_truncated?' Use an exact case key to look up another open case.':''),'muted')]:[]),
          rows.length?table(headers,rows):el('div',selection||'No estimates are available for the selected open cases.','muted'),
          el('div',r.interpretation,'muted'),exports.node);
      }catch(error){if(current())out.replaceChildren(el('div',error.message,'muted'));}
      finally{if(current())run.disabled=false;}
    };
    watch.onclick=async()=>{
      const t=++watchTurn;watch.disabled=true;monitorOut.replaceChildren(el('div','Replaying past windows…','muted'));
      try{
        // Monitoring scores the completed-cases estimator, whatever the live setting.
        const spec={...predictionSpec({ends:selectedEnds(),outcome:outcome.value,hours:hours.value,activity:activity.value,estimator:'completed_cases'}),windows:6};
        delete spec.estimator;if(state.caseType)spec.case_type=state.caseType;
        const r=await (await api('/v1/event-logs/'+encodeURIComponent(state.logId)+'/predictions/monitoring',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(spec)})).json();
        if(generation!==state.generation||t!==watchTurn)return;
        const v=monitoringRows(r);
        const caseQuality=r.outcome_case_reliability;
        const caseDetail=!spec.outcome?[]:caseQuality?[
          el('h4','Outcome calibration by independent completed cases'),
          el('p','Latest supported window #'+caseQuality.window+'. Each completed case is counted once, with its scored probabilities averaged before assigning a risk band. '+
            caseQuality.total_distinct_scored_cases+' independent completed cases, compared with '+
            caseQuality.total_scored_prediction_points+' prediction points. At least '+
            caseQuality.minimum_distinct_completed_cases_per_displayed_bin+' independent cases are needed per displayed band; '+
            caseQuality.withheld_low_support_bins+' low-support band(s) withheld. No case or resource identities are shown.','muted'),
          caseQuality.bins.length?table(
            ['Predicted risk band','Completed cases','Prediction points','Predicted risk','Outcome observed (95% case interval)','Brier loss per case'],
            caseQuality.bins.map(b=>[
              pct(b.predicted_from)+'–'+pct(b.predicted_to_exclusive===null?b.predicted_to_inclusive:b.predicted_to_exclusive),
              Number(b.completed_cases).toLocaleString(),Number(b.scored_prediction_points).toLocaleString(),
              pct(b.mean_case_averaged_predicted_risk),
              pct(b.observed_outcome_share)+' ['+pct(b.observed_outcome_ci95[0])+', '+pct(b.observed_outcome_ci95[1])+']',
              Number(b.case_averaged_brier_score).toFixed(3)
            ]))
          :el('p','Every nonempty risk band has fewer than the minimum independent completed cases. No case-level calibration table is shown.','muted'),
          el('p',caseQuality.interpretation+' Outcomes come from the selected event log, not independently verified source receipts. No risk model is recalibrated automatically.','muted')
        ]:[el('p','No window has enough labeled completed cases for outcome calibration.','muted')];
        const openCoverage=r.open_case_coverage;
        const openCoverageDetail=openCoverage?[
          el('h4','Still-open cases excluded from monitoring'),
          el('p',Number(openCoverage.still_open_cases_not_scored).toLocaleString()+
            ' of '+Number(openCoverage.selected_cases_total).toLocaleString()+
            ' cases ('+pct(openCoverage.still_open_share)+') in this selected cohort have not reached a selected end activity. '+
            'They were not scored as completed cases. '+
            Number(openCoverage.open_cases_with_exact_state_support).toLocaleString()+
            ' have at least '+Number(openCoverage.minimum_completed_examples_for_exact_state).toLocaleString()+
            ' completed examples matching their latest activity and step; '+
            Number(openCoverage.open_cases_without_exact_state_support).toLocaleString()+
            ' do not and require broader fallback or abstention. '+
            Number(openCoverage.open_cases_with_no_exact_completed_prefix).toLocaleString()+
            ' have no exact completed example.','muted'),
          openCoverage.open_states.length?table(
            ['Latest activity','Step','Still-open cases','Matching completed cases','Exact state supported'],
            openCoverage.open_states.map(s=>[
              s.latest_activity,String(s.step),Number(s.open_cases).toLocaleString(),
              Number(s.exact_completed_prefix_cases).toLocaleString(),
              s.exact_state_supported?'Yes':'No'
            ]))
            :el('p','No unfinished cases in this selected cohort.','muted'),
          ...(openCoverage.states_truncated?[el('p','Showing only the eight largest open-case states; counts above include every state.','muted')]:[]),
          el('p',openCoverage.interpretation,'muted')
        ]:[];
        const activityQuality=r.activity_quality;
        const activityDetail=activityQuality?[
          el('h4','Where prediction errors occur'),
          el('p','Latest supported window #'+activityQuality.window+'. The table averages repeated predictions within each completed case first, then across cases. At least '+activityQuality.minimum_distinct_completed_cases+' completed cases per activity; '+activityQuality.withheld_low_support_states+' states withheld for low support and '+activityQuality.withheld_over_limit_states+' beyond the display limit. A case can contribute to several states. No employee rankings or causal claims.','muted'),
          activityQuality.activities.length?table(
            ['Activity state','Completed cases','Prediction points','Typical error','Naive error','Range covered (case-level)',...(spec.outcome?['Outcome Brier','Base-rate Brier']:[])],
            activityQuality.activities.map(a=>[
              a.activity,Number(a.scored_cases).toLocaleString(),Number(a.scored_prefixes).toLocaleString(),
              duration(a.mean_absolute_error_seconds),duration(a.naive_mean_absolute_error_seconds),
              pct(a.p10_p90_case_averaged_coverage)+' ['+pct(a.p10_p90_coverage_ci95[0])+', '+pct(a.p10_p90_coverage_ci95[1])+']',
              ...(spec.outcome?[
                a.case_averaged_brier_score===null?'—':Number(a.case_averaged_brier_score).toFixed(3),
                a.case_averaged_base_rate_brier_score===null?'—':Number(a.case_averaged_base_rate_brier_score).toFixed(3)]:[])]))
            :el('p','No activity states have the minimum completed-case support.','muted'),
          el('p',activityQuality.interpretation,'muted')
        ]:[el('p','No historical prediction window has enough comparable completed cases for an activity breakdown.','muted')];
        monitorOut.replaceChildren(el('h4','Prediction quality over time'),el('div',v.summary,'note'),
          table(['Window','Cases scored','Typical error','Naive error','Range held the time',...(spec.outcome?['Brier score']:[])],v.rows.map(row=>spec.outcome?row:row.slice(0,5))),
          ...activityDetail,
          ...openCoverageDetail,
          ...caseDetail,
          ...(v.proposal?[el('div',v.proposal,'muted')]:[]),el('div',r.interpretation,'muted'));
      }catch(error){if(t===watchTurn)monitorOut.replaceChildren(el('div',error.message,'muted'));}
      finally{if(t===watchTurn)watch.disabled=false;}
    };
    return box;
  }
  const sections=Object.freeze({predictionSection,nextActivitySection});
  window.__owgEventLogPredictionModel=Object.freeze({predictionSpec});
  window.owgEventLogPredictions={bind};
  window.owgDashboardModules?.publishContract?.('event-log','event-log-predictions-v1',window.owgEventLogPredictions);
})();
