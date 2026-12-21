/* Event-log model conformance: Petri-net token replay, model quality and
 * temporal model quality, model change, footprints and temporal profiles.
 * Split from event_log_workspace.js without behavior change. The workspace
 * binds its shared helpers through the versioned event-log-conformance-v1
 * contract; this file has no other access to workspace state. */
(function(){
  'use strict';
  // Workspace helpers, bound by the event-log workspace before rendering.
  let el,button,state,field,table,api,input,select,logPath,duration,show,getJSON,section,exportButtons,download,pct,globalCohort;
  const KIT=["el","button","state","field","table","api","input","select","logPath","duration","show","getJSON","section","exportButtons","download","pct","globalCohort"];
  function bind(kit){
    const missing=KIT.filter(name=>!kit||kit[name]===undefined);
    if(missing.length)throw new Error('Event-log workspace helpers missing: '+missing.join(', '));
    ({el,button,state,field,table,api,input,select,logPath,duration,show,getJSON,section,exportButtons,download,pct,globalCohort}=kit);
    return sections;
  }
  function modelChangeSection(inspection){
    const box=section('Model change');box.id='owgModelChange';
    box.appendChild(el('div','How the discovered model differs before and after a date: which activities now follow each other differently, which activities are new or gone, and how well each period\'s cases fit the other period\'s model.','muted'));
    const mode=select('owgModelChangeMode',[['periods','Before and after a date'],['groups','Two groups of cases']]);
    const groupA=input('owgModelChangeCohortAAttribute','text','e.g. region=EU');groupA.maxLength=400;groupA.autocomplete='off';
    const groupB=input('owgModelChangeCohortBAttribute','text','e.g. region=US');groupB.maxLength=400;groupB.autocomplete='off';
    const split=input('owgModelChangeSplit','date');
    const noise=select('owgModelChangeNoise',[['0.2','Leave out paths under 20% (default)'],['0','Keep every path'],['0.4','Leave out paths under 40%']]);
    const shown=select('owgModelChangeCoverage',[['1','All activities'],['0.9','90% of events'],['0.75','75% of events'],['0.5','50% of events']]);
    const run=button('Compare periods','secondary');run.id='owgModelChangeRun';
    const splitField=field('Split at (empty: median case start)',split),aField=field('Group A (attribute=value)',groupA),bField=field('Group B (attribute=value)',groupB);
    const sync=()=>{splitField.hidden=mode.value!=='periods';aField.hidden=bField.hidden=mode.value!=='groups';};sync();
    const row=el('div',null,'row');row.style.alignItems='end';row.append(field('Compare',mode),splitField,aField,bField,field('Models',noise),field('Activities shown',shown),run);
    const statusLine=el('div',null,'muted');statusLine.id='owgModelChangeStatus';statusLine.setAttribute('role','status');statusLine.setAttribute('aria-live','polite');
    const out=el('div');out.id='owgModelChangeResults';
    box.append(row,statusLine,out);
    const pct=x=>x===null||x===undefined?'—':Math.round(x*1000)/10+'%';
    const generation=state.generation;
    let revision=0;
    const reset=()=>{revision++;out.replaceChildren();run.disabled=false;statusLine.textContent='';};
    mode.onchange=()=>{sync();reset();};
    split.oninput=groupA.oninput=groupB.oninput=noise.onchange=shown.onchange=reset;
    function showCrossFit(report,names){
      const number=value=>value.toLocaleString();
      const ids=Object.keys(names);
      const [first,second]=ids;
      const pairs=[[first,first],[second,first],[second,second],[first,second]];
      const details=[];
      const rows=pairs.map(([source,target])=>{
        const fit=report.cross_fit[source+'_cases_on_'+target+'_model'];
        const label=names[source]+' cases on the '+names[target]+' model';
        const open=button(number(fit.cases_total)+' cases','secondary');
        open.setAttribute('aria-label','Review cases from '+names[source]+' against the '+names[target]+' model');
        open.onclick=()=>inspection.cohort(report.case_selections[source],names[source]+' model comparison cases.');
        if(fit.non_fitting_variants.length){
          const variants=document.createElement('details');
          variants.append(el('summary','Non-fitting variants · '+label),
            el('div','Showing '+fit.non_fitting_variants.length+' of '+number(fit.non_fitting_variants_total)+' non-fitting variants in the aligned cases.','muted'),
            table(['Recorded path','Alignment cost','Fitness','Cases'],fit.non_fitting_variants.map(variant=>{
              const path=variant.path.slice(0,20).join(' → ')+(variant.path.length>20?' … ('+variant.path.length+' steps)':'');
              const inspect=button(number(variant.cases)+' cases','secondary');
              inspect.setAttribute('aria-label','Review '+path+' in '+label);
              inspect.onclick=()=>inspection.path(variant.path,report.case_selections[source],label);
              return [path,variant.cost,pct(variant.fitness),inspect];
            })));
          details.push(variants);
        }
        return [names[source],names[target],pct(fit.fitness),pct(fit.fitting_case_share),open,
          number(fit.cases),number(fit.cases_excluded),number(fit.cases_unaligned)];
      });
      out.append(el('h4','Cross-fit'),table(['Cases','Model','Alignment fitness','Follow it exactly',
        'Selected cases','Aligned','Excluded by limits','Unable to align'],rows),...details);
    }
    run.onclick=async()=>{
      const ticket=++revision;
      const current=()=>ticket===revision&&generation===state.generation&&box.isConnected;
      if(mode.value==='groups'){
        if(!groupA.value.includes('=')||!groupB.value.includes('=')){statusLine.textContent='Enter both groups as attribute=value.';out.replaceChildren();return;}
        run.disabled=true;statusLine.textContent='Discovering both groups…';out.replaceChildren();
        try{
          const r=await getJSON(logPath('model-comparison',{group_a:groupA.value.trim(),group_b:groupB.value.trim(),noise:noise.value,activities:shown.value}));
          if(!current())return;
          const c=r.cross_fit,A=r.groups.a,B=r.groups.b;
          statusLine.textContent=A.filter+' ('+Number(A.cases).toLocaleString()+' cases) against '+B.filter+' ('+Number(B.cases).toLocaleString()+'): '+r.orderings.changed+' of '+r.orderings.pairs_compared+' activity orderings differ. '+B.filter+' cases fit the '+A.filter+' model '+pct(c.b_cases_on_a_model.fitness)+', against '+pct(c.a_cases_on_a_model.fitness)+' for its own cases.';
          const a=r.activities;
          if(a.only_a.length||a.only_b.length)out.appendChild(el('div',(a.only_a.length?'Only in '+A.filter+': '+a.only_a.join(', ')+'. ':'')+(a.only_b.length?'Only in '+B.filter+': '+a.only_b.join(', ')+'.':'')));
          if(r.differences.length){out.appendChild(el('h4','Orderings that differ'));
            out.appendChild(table(['Activity','Activity',A.filter,B.filter],r.differences.map(x=>[x.from,x.to,x.a,x.b])));}
          showCrossFit(r,{a:A.filter,b:B.filter});
          out.appendChild(el('div',r.caveat,'muted'));
        }catch(error){if(current())statusLine.textContent=error.message;}
        finally{if(current())run.disabled=false;}
        return;
      }
      run.disabled=true;statusLine.textContent='Discovering both periods…';out.replaceChildren();
      try{
        const params={noise:noise.value,activities:shown.value};if(split.value)params.split=split.value+'T00:00:00Z';
        const r=await getJSON(logPath('model-change',params));
        if(!current())return;
        const c=r.cross_fit,drop=r.fitness_drop_on_earlier_model;
        statusLine.textContent='Split at '+r.split.slice(0,10)+(r.split_chosen==='given'?'':' (median case start)')+': '+Number(r.periods.before.cases).toLocaleString()+' cases before, '+Number(r.periods.after.cases).toLocaleString()+' after. '+r.orderings.changed+' of '+r.orderings.pairs_compared+' activity orderings changed. Later cases fit the earlier model '+pct(c.after_cases_on_before_model.fitness)+', against '+pct(c.before_cases_on_before_model.fitness)+' for the earlier cases'+(drop!==null?(drop>0.02?' — the way the work runs changed.':' — little change in how the work runs.'):'.');
        const a=r.activities;
        if(a.only_before.length||a.only_after.length)out.appendChild(el('div',(a.only_after.length?'New after the split: '+a.only_after.join(', ')+'. ':'')+(a.only_before.length?'Gone after the split: '+a.only_before.join(', ')+'.':'')));
        if(r.changes.length){out.appendChild(el('h4','Orderings that changed'));
          out.appendChild(table(['Activity','Activity','Before','After'],r.changes.map(x=>[x.from,x.to,x.before,x.after])));}
        showCrossFit(r,{before:'Before',after:'After'});
        out.appendChild(el('div','→: the first is followed by the second; ←: the reverse; ||: both orders or in parallel; #: not directly related. '+r.caveat,'muted'));
      }catch(error){if(current())statusLine.textContent=error.message;}
      finally{if(current())run.disabled=false;}};
    return box;
  }

  function temporalModelQualityPanel(replayScored,valid){
    const panel=document.createElement('details');panel.id='owgTemporalModelQuality';
    const dates=input('owgTemporalModelDates','text','2026-01-01, 2026-02-01, 2026-03-01, 2026-04-01');
    const ends=input('owgTemporalModelEnds','text','["Done"]');
    const levels=input('owgTemporalModelLevels','text','0, 0.1, 0.2, 0.4');levels.value='0, 0.1, 0.2, 0.4';
    const minimum=input('owgTemporalModelMinimum','number');minimum.min='1';minimum.max='50000';minimum.value='10';
    const run=button('Evaluate temporal model quality','secondary');run.id='owgTemporalModelRun';
    const notice=el('p',null,'muted');notice.setAttribute('role','status');
    const results=el('div'),evidence=el('div');
    let report=null,turn=0,pageTurn=0;
    const active=t=>valid()&&panel.isConnected&&t===turn;
    const share=x=>x==null?'—':pct(x);
    const base='/v1/event-logs/'+encodeURIComponent(state.logId)+'/model-quality/temporal';
    const post=async(path,spec)=>(await api(base+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(spec)})).json();
    const downloads=exportButtons('owg-temporal-model-quality',()=>report,r=>[
      ['noise','population','eligible_cases','fitness','precision','f_score','label_event_coverage','coverage_adjusted_fitness','coverage_adjusted_f_score','simplicity','fitting_share','pnml_sha256'],
      ...r.candidates.flatMap(c=>[['train',c.training],['validation',c.validation]].map(([k,s])=>
        [c.noise,k,r.windows.find(w=>w.name===k).eligible_cases,s.fitness,s.precision,s.f_score,s.activity_event_label_coverage,s.coverage_adjusted_fitness,s.coverage_adjusted_f_score,s.simplicity,s.fitting_case_share,c.pnml_sha256])),
      [r.selection.noise,'test',r.windows[2].eligible_cases,r.test.fitness,r.test.precision,r.test.f_score,r.test.activity_event_label_coverage,r.test.coverage_adjusted_fitness,r.test.coverage_adjusted_f_score,r.test.simplicity,r.test.fitting_case_share,r.selection.pnml_sha256]]);
    function clear(){++turn;++pageTurn;report=null;results.replaceChildren();evidence.replaceChildren();downloads.enable(false);run.disabled=false;}
    for(const c of [dates,ends,levels,minimum])c.addEventListener('input',()=>{clear();notice.textContent='Settings changed; evaluate again.';});
    function browse(status){
      const t=turn,p=++pageTurn,r=report;if(!r)return;
      const heading=el('h5','Test cases: '+status);heading.tabIndex=-1;
      const progress=el('p',null,'muted');progress.setAttribute('role','status');
      const rows=el('div'),prev=button('Previous page','secondary'),next=button('Next page','secondary');
      evidence.replaceChildren(heading,progress,rows,prev,next);heading.focus();
      let offset=0,following=null,seq=0;
      async function load(start){
        const n=++seq,live=()=>active(t)&&p===pageTurn&&n===seq;
        prev.disabled=next.disabled=true;progress.textContent='Loading exact test population…';
        try{
          const page=await post('/evidence',{settings:r.inputs,expected_review_sha256:r.review_sha256,status,offset:start,limit:50});
          if(!live())return;
          offset=start;following=page.next_offset;progress.textContent=page.total+' test cases in this selection.';
          rows.replaceChildren(table(['Case','First event','Last visible event','Events','Fit','Exclusion','Visible path'],
            page.cases.map(c=>[c.case_id,c.first_at,c.last_at,c.events,c.fits_selected_net==null?'Unknown':c.fits_selected_net?'Fitting':'Deviating',
              c.exclusion_reason||'—',c.path?c.path.join(' → '):'Not scored'])));
        }catch(error){if(live()){progress.textContent=error.message;rows.replaceChildren();following=null;}}
        finally{if(live()){prev.disabled=offset===0;next.disabled=following===null;}}
      }
      prev.onclick=()=>load(Math.max(0,offset-50));next.onclick=()=>load(following);load(0);
    }
    run.onclick=async()=>{
      clear();const t=turn;run.disabled=true;notice.textContent='Discovering training models and evaluating held-out windows…';
      try{
        const boundaries=dates.value.split(',').map(x=>x.trim()).filter(Boolean).map(x=>/^\d{4}-\d{2}-\d{2}$/.test(x)?x+'T00:00:00Z':x);
        const endLabels=JSON.parse(ends.value);
        const noise=levels.value.split(',').map(x=>x.trim()).filter(Boolean).map(Number);
        const r=await post('',{format:'openworkgraph.temporal-model-quality.v1',boundaries,end_activities:endLabels,
          noise_levels:noise,minimum_cases:Number(minimum.value),...(state.caseType?{case_type:state.caseType}:{})});
        if(!active(t))return;
        report=r;
        const score=r.test,b=score.whole_assigned_case_fitting_share_bounds;
        const save=button('Download selected training PNML','secondary');save.onclick=()=>{if(active(t))download('owg-temporal-selected.pnml',r.selection.pnml,'application/xml');};
        const replay=button('Open selected net in replay','secondary');replay.onclick=async()=>{try{
          if(active(t))await replayScored(r.selection.pnml,'temporal training net at noise '+r.selection.noise);
        }catch(error){if(active(t))notice.textContent=error.message;}};
        const actions=el('div',null,'row');for(const status of ['all','fitting','deviating','unknown']){
          const inspect=button('Inspect '+status+' test cases','secondary');inspect.onclick=()=>browse(status);actions.append(inspect);}
        const assumptions=el('ul');r.assumptions.forEach(a=>assumptions.append(el('li',a)));
        results.replaceChildren(
          table(['Window','Start UTC','End UTC (exclusive)','Assigned','Eligible','Excluded','Reasons'],
            r.windows.map(w=>[w.name,w.start,w.end_exclusive,w.assigned_cases,w.eligible_cases,w.excluded_cases,
              Object.entries(w.exclusion_reasons).map(([k,n])=>k+': '+n).join(', ')||'—'])),
          el('p',r.cases_outside_windows+' cases started outside the requested windows.','muted'),
          el('h4','Candidate selection on validation only'),
          el('p','Unknown labels reduce the selection score: token fitness × event label coverage, harmonically combined with precision. Original token metrics remain visible. This is a selection heuristic, not an alignment score.','muted'),
          table(['Noise','Training fitness','Validation token fitness','Validation precision','Validation F-score','Validation label coverage','Adjusted selection score','Validation simplicity'],
            r.candidates.map(c=>[share(c.noise)+(c.noise===r.selection.noise?' (selected)':''),share(c.training.fitness),
              share(c.validation.fitness),share(c.validation.precision),share(c.validation.f_score),share(c.validation.activity_event_label_coverage),share(c.validation.coverage_adjusted_f_score),share(c.validation.simplicity)])),
          el('h4','Final test: selected training net only'),
          table(['Token fitness','Precision','F-score','Label coverage','Adjusted F-score','Fitting cases','All-assigned fitting share bounds'],[
            [share(score.fitness),share(score.precision),share(score.f_score),share(score.activity_event_label_coverage),share(score.coverage_adjusted_f_score),score.fitting_cases_exact,share(b.lower)+' – '+share(b.upper)]]),
          el('p','Do not tune settings against this test period after inspecting it. Repeated reviews are not a sealed holdout.','note'),
          save,replay,actions,assumptions);
        downloads.enable(true);notice.textContent='Temporal evaluation complete.';
      }catch(error){if(active(t))notice.textContent=error.message;}
      finally{if(active(t))run.disabled=false;}
    };
    panel.append(el('summary','Temporal train / validation / test model quality'),
      el('p','Discover on earlier cases, choose noise on validation, and evaluate only the chosen model on later cases. Entire selected case notion; no retrospective cohort filter.','muted'),
      field('Four UTC boundaries (comma-separated)',dates),field('Exact completion labels (JSON array)',ends),
      field('Noise levels (comma-separated)',levels),field('Minimum eligible cases in each window',minimum),
      run,notice,downloads.node,results,evidence);
    return panel;
  }

  function modelQualitySection(replayScored){
    const box=section('Model quality');box.id='owgModelQuality';
    box.appendChild(el('div','How good the discovered model is at several noise levels: fitness (can it replay the cases), precision (does it allow little that no case did), their balance (F-score), generalization (is each part backed by many cases) and simplicity (how tangled it is). Use it to choose the noise setting of model discovery.','muted'));
    const levels=select('owgModelQualityLevels',[['0,0.1,0.2,0.3,0.5','0, 10%, 20%, 30% and 50% (default)'],['0,0.05,0.1,0.15,0.2','Fine steps up to 20%'],['0,0.2,0.4,0.6,0.8','Coarse steps up to 80%']]);
    const run=button('Score models','secondary');run.id='owgModelQualityRun';
    const coverage=select('owgModelQualityCoverage',[['1','All activities'],['0.9','90% of events'],['0.75','75% of events'],['0.5','50% of events']]);
    const row=el('div',null,'row');row.style.alignItems='end';row.append(field('Noise levels',levels),field('Activity coverage',coverage),run);
    const statusLine=el('div',null,'muted');statusLine.id='owgModelQualityStatus';statusLine.setAttribute('role','status');statusLine.setAttribute('aria-live','polite');
    const out=el('div');out.id='owgModelQualityResults';
    box.append(row,statusLine,out);
    const pct=x=>x===null||x===undefined?'—':Math.round(x*1000)/10+'%';
    const generation=state.generation;let revision=0;
    box.append(temporalModelQualityPanel(replayScored,()=>generation===state.generation&&box.isConnected));
    const current=t=>generation===state.generation&&box.isConnected&&t===revision;
    levels.onchange=coverage.onchange=()=>{revision++;run.disabled=false;out.replaceChildren();statusLine.textContent='Settings changed. Score the models again.';};
    run.onclick=async()=>{
      const turn=++revision;run.disabled=true;statusLine.textContent='Discovering and scoring…';out.replaceChildren();
      try{
        const r=await getJSON(logPath('model-quality',{levels:levels.value,activities:coverage.value,include_nets:true}));
        if(!current(turn))return;
        const best=r.levels.find(l=>l.noise===r.best_f_score_noise);
        statusLine.textContent='Scored '+r.levels.length+' models on '+Number(r.cases).toLocaleString()+' cases.'+(best?' The best balance of fitness and precision is at noise '+pct(best.noise)+' (F-score '+pct(best.f_score)+', fitness '+pct(best.fitness)+', precision '+pct(best.precision)+').':'')+(r.cases_excluded?' '+Number(r.cases_excluded).toLocaleString()+' cases beyond the length or variant limit were left out.':'');
        const report={...r,levels:r.levels.map(({pnml,...score})=>score)};
        const exports=exportButtons('owgModelQualityExport',()=>report,value=>[
          ['Log ID','Case notion','Activity coverage','Scored cases','Excluded cases','Noise','Fitness','Precision','F-score','Generalization','Simplicity','Places','Transitions','PNML digest'],
          ...value.levels.map(l=>[value.log_id,value.case_notion,value.activities_share,value.cases,value.cases_excluded,l.noise,l.fitness,l.precision,
            l.f_score,l.generalization,l.simplicity,l.places,l.transitions,l.pnml_sha256])]);
        exports.enable(true);
        out.append(table(['Noise','Fitness','Precision','F-score','Generalization','Simplicity','Places / transitions','Scored net'],r.levels.map(l=>{
          const label='scored net at '+pct(l.noise)+' noise';
          const actions=el('div',null,'row');
          const save=button('Download PNML','secondary');save.setAttribute('aria-label','Download '+label+' as PNML');
          save.onclick=()=>{if(current(turn))download('scored-model-noise-'+l.noise+'.pnml',l.pnml,'application/xml');};
          const replay=button('Replay scored net','secondary');replay.setAttribute('aria-label','Replay '+label);
          replay.onclick=async()=>{try{if(current(turn))await replayScored(l.pnml,label);}catch(error){if(current(turn))statusLine.textContent=error.message;}};
          actions.append(save,replay);
          return [pct(l.noise)+(l.noise===r.best_f_score_noise?' (best F-score)':''),pct(l.fitness),pct(l.precision),pct(l.f_score),pct(l.generalization),pct(l.simplicity),l.places+' / '+l.transitions,actions];
        })),exports.node,el('div',r.caveat,'muted'));
      }catch(error){if(current(turn))statusLine.textContent=error.message;}
      finally{if(current(turn))run.disabled=false;}};
    return box;
  }

  function footprintsSection(inspection){
    const box=section('Footprints');box.id='owgFootprints';
    box.appendChild(el('div','For every pair of activities, whether one directly follows the other (→), both orders occur (||) or neither (#): once from the recorded cases and once from the discovered model draft. Cells where they differ show orderings the model leaves out or allows without any case taking them.','muted'));
    const noise=select('owgFootprintsNoise',[['0.2','Model drops orderings under 20% (default)'],['0','Model keeps every ordering'],['0.4','Model drops orderings under 40%']]);
    const coverage=select('owgFootprintsActivityShare',[['1','All activities'],['0.9','90% of events'],['0.75','75% of events'],['0.5','50% of events'],['0.25','25% of events']]);
    const run=button('Compare footprints','secondary');run.id='owgFootprintsRun';
    const row=el('div',null,'row');row.style.alignItems='end';row.append(field('Model',noise),field('Activity coverage',coverage),run);
    const statusLine=el('div',null,'muted');statusLine.id='owgFootprintsStatus';statusLine.setAttribute('role','status');statusLine.setAttribute('aria-live','polite');
    const out=el('div');out.id='owgFootprintsResults';
    const review=el('div');review.id='owgFootprintsCaseReview';
    // Every cell of the matrix as one row: the log's and the model's relation and whether they agree.
    let lastFootprints=null;
    const exports=exportButtons('owgFootprintsReport',()=>lastFootprints,r=>[
      ['from','to','log_relation','model_relation','agrees'],
      ...r.matrix.flatMap(row=>row.cells.map((x,j)=>[row.activity,r.activities[j],x.log,x.model,x.log===x.model]))]);
    box.append(row,statusLine,out,review,exports.node);
    // Different settings give a different matrix; the old one is no longer downloadable.
    const staleFootprints=()=>{lastFootprints=null;exports.enable(false);};
    noise.addEventListener('change',staleFootprints);coverage.addEventListener('change',staleFootprints);
    const number=n=>Number(n).toLocaleString();
    let reviewTurn=0;
    function evidenceButton(url,retained,group,activities,label){
      const open=button('Inspect cases','secondary');
      open.setAttribute('aria-label','Inspect cases for '+label);
      open.onclick=()=>{
        const generation=state.generation,turn=++reviewTurn;
        const current=()=>generation===state.generation&&turn===reviewTurn;
        const heading=el('h4',label);heading.tabIndex=-1;
        const status=el('div');status.setAttribute('role','status');
        const rows=el('div'),nav=el('div',null,'row');
        const previous=button('Previous case page','secondary'),next=button('Next case page','secondary');
        nav.append(previous,next);review.replaceChildren(heading,status,rows,nav);heading.focus();
        const cursors=[null];let index=0,following=null;
        async function load(page){
          previous.disabled=next.disabled=true;status.textContent='Loading cases…';
          try{
            const body={retained_activities:retained,group,activities,...(cursors[page]!==null?{after:cursors[page]}:{})};
            const r=await (await api(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})).json();
            if(!current())return;
            index=page;following=r.next_after;
            status.textContent=number(r.occurrences)+(r.occurrences===1?' occurrence in ':' occurrences in ')+
              number(r.total)+(r.total===1?' case.':' cases.');
            if(r.projected_occurrences)status.append(' Excluding activities from the model changes '+number(r.projected_occurrences)+(r.projected_occurrences===1?' occurrence.':' occurrences.'));
            rows.replaceChildren(r.cases.length?table(['Case','Occurrences','Occurrences affected by excluded activities','Events','Evidence'],r.cases.map(c=>{
              const inspect=button('Open case','secondary');inspect.setAttribute('aria-label','Open case '+c.case_id);
              inspect.onclick=()=>inspection.open(c.case_id);
              return [c.case_id,number(c.occurrences),number(c.projected_occurrences),number(c.events),inspect];
            })):el('div','No matching cases.','muted'));
          }catch(error){if(current())status.textContent=error.message;}
          finally{if(current()){previous.disabled=index===0;next.disabled=following===null;}}
        }
        previous.onclick=()=>load(index-1);
        next.onclick=()=>{cursors[index+1]=following;load(index+1);};
        load(0);
      };
      return open;
    }
    run.onclick=async()=>{
      const generation=state.generation;run.disabled=true;statusLine.textContent='Comparing…';out.replaceChildren();
      ++reviewTurn;review.replaceChildren();staleFootprints();
      try{
        const url=logPath('footprints',{noise:noise.value,activities:coverage.value}),r=await getJSON(url);
        if(generation!==state.generation)return;
        const endpoint=new URL(url,window.location.origin);endpoint.pathname+='/cases';
        endpoint.searchParams.delete('noise');endpoint.searchParams.delete('activities');
        const evidenceURL=endpoint.pathname+endpoint.search;
        const c=r.conformance;
        statusLine.textContent=Math.round((c.footprint_fitness||0)*100)+'% of '+c.cells+' cells agree across '+r.activities.length+' activities in '+Number(r.cases).toLocaleString()+' cases; '+c.log_pairs_not_in_model+' orderings only in the log, '+c.model_pairs_not_in_log+' only in the model.'+(r.cases_before_filter?' Filtered from '+Number(r.cases_before_filter).toLocaleString()+' cases.':'');
        if(r.differences.length){out.appendChild(el('h4','Where log and model differ'));
          out.appendChild(table(['From','To','Seen in','Cases','Log','Model','Evidence'],r.differences.map(d=>[
            d.from,d.to,d.kind==='in_log_not_in_model'?'Log only':'Model only',number(d.cases),d.log,d.model,
            d.cases?evidenceButton(evidenceURL,r.activities,'transition',[d.from,d.to],d.from+' → '+d.to):''
          ])));
          if(r.differences_total>r.differences.length)out.appendChild(el('div','Showing '+number(r.differences.length)+' of '+number(r.differences_total)+' differences.','muted'));}
        const boundaries=[['start',r.start_activities],['end',r.end_activities]].flatMap(([group,boundary])=>boundary.log_only.map(activity=>[
          group==='start'?'Start':'End',activity,number(boundary.log_only_counts[activity]),evidenceButton(evidenceURL,r.activities,group,[activity],(group==='start'?'Start: ':'End: ')+activity)
        ]));
        if(boundaries.length)out.append(el('h4','Start and end activities only in the log'),table(['Position','Activity','Cases','Evidence'],boundaries));
        const grid=document.createElement('details');grid.appendChild(el('summary','Footprint matrix (log / model)'));
        const t=table(['',...r.activities],r.matrix.map(row=>[row.activity,...row.cells.map(x=>x.log===x.model?x.log:x.log+' / '+x.model)]));
        t.id='owgFootprintsMatrix';
        r.matrix.forEach((row,i)=>row.cells.forEach((x,j)=>{if(x.log!==x.model){const cell=t.querySelector('tbody').rows[i].cells[j+1];cell.style.fontWeight='600';cell.setAttribute('aria-label',row.activity+' to '+r.activities[j]+': log '+x.log+', model '+x.model+' (differs)');}}));
        grid.appendChild(t);
        out.append(grid,el('div',r.caveat,'muted'));
        lastFootprints=r;exports.enable(true);
      }catch(error){if(generation===state.generation)statusLine.textContent=error.message;}
      finally{run.disabled=false;}};
    return box;
  }

  function petriReplaySection(inspection){
    const box=section('Check against a Petri net');box.id='owgPetri';
    const netsBase=()=>'/v1/event-logs/'+encodeURIComponent(state.logId)+'/reference-nets';
    box.appendChild(el('div','Replay the recorded cases on a Petri net from ProM, PM4Py, Apromore or another tool (a .pnml file), or on the net discovered here. Tokens that are missing or left behind show where the cases and the net disagree. The file is read for this check and not stored.','muted'));
    const file=input('owgPetriFile','file');file.accept='.pnml,.ptml,.bpmn,application/xml,text/xml';
    const bpmnConversion=el('div');bpmnConversion.id='owgPetriBpmnConversion';
    let conversionEpoch=0;
    const clearBpmnConversion=()=>{conversionEpoch++;bpmnConversion.replaceChildren();};
    const bpmnProcess=select('owgPetriBpmnProcess',[['','Automatic (single process only)']]);
    const bpmnInspect=button('List BPMN processes','secondary');bpmnInspect.id='owgPetriBpmnInspect';
    const bpmnPicker=el('div',null,'row');bpmnPicker.append(field('BPMN process ID',bpmnProcess),bpmnInspect);show(bpmnPicker,false);
    const resetBpmnPicker=()=>{clearBpmnConversion();bpmnProcess.replaceChildren(new Option('Automatic (single process only)',''));show(bpmnPicker,/\.bpmn$/i.test(file.files?.[0]?.name||''));};
    file.addEventListener('change',resetBpmnPicker);bpmnProcess.onchange=clearBpmnConversion;
    bpmnInspect.onclick=async()=>{
      const chosen=file.files?.[0],epoch=++conversionEpoch;
      if(!chosen||!/\.bpmn$/i.test(chosen.name))return;
      bpmnConversion.replaceChildren();bpmnInspect.disabled=true;
      try{
        if(chosen.size>2*1024*1024)throw new Error('The BPMN file is larger than 2 MB.');
        const r=await (await api('/v1/event-logs/bpmn-processes',{method:'POST',headers:{'Content-Type':'application/xml'},body:await chosen.arrayBuffer()})).json();
        if(epoch!==conversionEpoch||sectionGeneration!==state.generation||file.files?.[0]!==chosen)return;
        bpmnProcess.replaceChildren(new Option('Automatic (single process only)',''),...r.processes.map(p=>new Option(p.name+' ['+p.id+']',p.id)));
        statusLine.textContent=r.processes.length+' process definitions found. '+(r.processes.length>1?'Select the exact process to replay.':'Select the process or use automatic selection.');
      }catch(error){if(epoch===conversionEpoch&&sectionGeneration===state.generation)statusLine.textContent=error.message;}
      finally{bpmnInspect.disabled=false;}
    };
    const run=button('Replay on this net','secondary');run.id='owgPetriRun';
    const own=button('Replay on the discovered net','secondary');own.id='owgPetriDiscovered';
    const happy=button('Check against the most common path','secondary');happy.id='owgPetriHappy';
    const align=button('Explain each case step by step','secondary');align.id='owgPetriAlign';align.disabled=true;
    const row=el('div',null,'row');row.style.alignItems='end';row.append(field('Petri net (.pnml), process tree (.ptml) or supported BPMN (.bpmn)',file),run,own,happy,align);
    const statusLine=el('div',null,'muted');statusLine.id='owgPetriStatus';statusLine.setAttribute('role','status');statusLine.setAttribute('aria-live','polite');
    const out=el('div');out.id='owgPetriResults';
    const aligned=el('div');aligned.id='owgPetriAlignResults';
    const alertShare=select('owgPetriAlertShare',[['0.1','more than 10%'],['0.2','more than 20%'],['0.05','more than 5%'],['0.3','more than 30%']]);
    const alertWindow=select('owgPetriAlertWindow',[['30','started in the last 30 days'],['7','started in the last 7 days'],['','in the whole log']]);
    const alertSave=button('Alert me','secondary');alertSave.id='owgPetriAlertSave';alertSave.disabled=true;
    const alertMessage=el('div',null,'muted');alertMessage.id='owgPetriAlertMessage';alertMessage.setAttribute('role','status');alertMessage.setAttribute('aria-live','polite');
    const alertRow=el('div',null,'row');alertRow.style.alignItems='end';alertRow.append(field('Signal when cases not fitting this net are',alertShare),field('Among cases',alertWindow),alertSave);
    // A tree printed by PM4Py (print(tree)) can be pasted instead of saved as a file.
    const treeText=document.createElement('textarea');treeText.id='owgPetriTreeText';treeText.rows=2;treeText.maxLength=200000;
    treeText.placeholder="->( 'Register', X( 'Check', tau ), 'Pay' )";treeText.style.cssText='width:100%;font-family:monospace';
    const treeRun=button('Replay on pasted process tree','secondary');treeRun.id='owgPetriTreeRun';
    const treeRow=el('div',null,'row');treeRow.style.alignItems='end';treeRow.append(field('Or paste a PM4Py process tree',treeText),treeRun);
    treeRun.onclick=async()=>{
      if(!treeText.value.trim()){statusLine.textContent='Paste a process tree first.';return;}
      try{
        statusLine.textContent='Converting the process tree…';
        const converted=await (await api('/v1/event-logs/process-tree-to-pnml',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({notation:treeText.value})})).json();
        await replay(converted.pnml,'the pasted process tree');
      }catch(error){statusLine.textContent=error.message;}
    };
    box.append(row,bpmnPicker,treeRow,statusLine,bpmnConversion,out,aligned,alertRow,alertMessage);
    // Reference nets saved with this log: keep the net just checked, or check again against a saved one.
    const savedPick=select('owgPetriSaved',[]);const savedRun=button('Replay on saved net','secondary');savedRun.id='owgPetriSavedRun';
    const savedDelete=button('Delete saved net','secondary');savedDelete.id='owgPetriSavedDelete';
    const saveName=input('owgPetriSaveName','text','e.g. Target process 2025');saveName.maxLength=120;saveName.autocomplete='off';
    const saveRun=button('Save this net','secondary');saveRun.id='owgPetriSave';saveRun.disabled=true;
    const savedMessage=el('div',null,'muted');savedMessage.id='owgPetriSavedMessage';savedMessage.setAttribute('role','status');savedMessage.setAttribute('aria-live','polite');
    const savedRow=el('div',null,'row');savedRow.style.alignItems='end';savedRow.append(field('Saved reference nets',savedPick),savedRun,savedDelete,field('Save the net just checked as',saveName),saveRun);
    box.append(savedRow,savedMessage);
    const refreshSaved=async()=>{try{const r=await getJSON(netsBase());
        savedPick.replaceChildren(...r.nets.map(n=>{const o=document.createElement('option');o.value=n.net_id;o.textContent=n.name+' ('+n.transitions+' transitions)';return o;}));
        savedRun.disabled=savedDelete.disabled=!r.nets.length;if(!r.nets.length){const o=document.createElement('option');o.value='';o.textContent='(none saved yet)';savedPick.appendChild(o);}}
      catch(error){savedMessage.textContent=error.message;}};
    refreshSaved();
    savedRun.onclick=async()=>{if(!savedPick.value)return;
      try{const response=await api(netsBase()+'/'+encodeURIComponent(savedPick.value)+'.pnml');await replay(await response.text(),savedPick.selectedOptions[0].textContent.replace(/ \(\d+ transitions\)$/,''));}
      catch(error){statusLine.textContent=error.message;}};
    savedDelete.onclick=async()=>{if(!savedPick.value||!window.confirm('Delete the saved net “'+savedPick.selectedOptions[0].textContent+'”?'))return;
      try{await api(netsBase()+'/'+encodeURIComponent(savedPick.value)+'/delete',{method:'POST'});savedMessage.textContent='Saved net deleted.';await refreshSaved();}
      catch(error){savedMessage.textContent=error.message;}};
    saveRun.onclick=async()=>{if(!lastNet)return;
      if(!saveName.value.trim()){savedMessage.textContent='Enter a name for the net.';return;}
      saveRun.disabled=true;
      try{await api(netsBase(),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:saveName.value.trim(),pnml:lastNet.body})});
        savedMessage.textContent='Saved “'+saveName.value.trim()+'” with this log.';saveName.value='';await refreshSaved();}
      catch(error){savedMessage.textContent=error.message;}
      finally{saveRun.disabled=!lastNet;}};
    const pct=x=>Math.round((x||0)*1000)/10+'%';
    const sectionGeneration=state.generation;
    const inspectVariant=(variant,net,report)=>{
      const inspect=button('Inspect cases','secondary');
      const preview=variant.path.slice(0,5).join(' → ')+(variant.path.length>5?' … ('+variant.path.length+' events)':'');
      inspect.setAttribute('aria-label','Inspect cases on '+preview);
      inspect.onclick=()=>inspection.variant(variant.variant_id,null,net.cohort,report+' on '+net.label+'. Exact path for '+preview+'.');
      return inspect;
    };
    let lastNet=null;
    const soundRun=button('Validate net soundness','secondary');soundRun.id='owgPetriSoundnessRun';soundRun.disabled=true;
    const soundStatus=el('div',null,'muted');soundStatus.id='owgPetriSoundnessStatus';soundStatus.setAttribute('role','status');soundStatus.setAttribute('aria-live','polite');
    const soundOut=el('div');soundOut.id='owgPetriSoundnessResults';
    const soundBox=document.createElement('details');soundBox.append(el('summary','Structural and behavioral net validation'),
      el('div','Check whether the model itself can reach completion, deadlock, leave tokens behind, loop indefinitely or contain transitions that can never fire. This check is independent of recorded cases.','muted'),
      soundRun,soundStatus,soundOut);box.appendChild(soundBox);
    const compareFile=input('owgPetriCompareFile','file');compareFile.accept='.pnml,application/xml,text/xml';
    const compareRun=button('Compare completed behavior','secondary');compareRun.id='owgPetriCompareRun';compareRun.disabled=true;
    const compareStatus=el('div',null,'muted');compareStatus.id='owgPetriCompareStatus';compareStatus.setAttribute('role','status');compareStatus.setAttribute('aria-live','polite');
    const compareOut=el('div');compareOut.id='owgPetriCompareResults';
    const compareBox=document.createElement('details');compareBox.append(el('summary','Compare two model revisions'),
      el('div','Use the net just replayed as the baseline. Select a candidate PNML file to check whether completed visible activity sequences are added or removed. This does not compare timing, costs or business outcomes.','muted'),
      field('Candidate Petri net (.pnml)',compareFile),compareRun,compareStatus,compareOut);
    soundBox.appendChild(compareBox);
    let compareBusy=false,compareRevision=0;
    const clearCompare=()=>{compareRevision++;compareStatus.textContent='';compareOut.replaceChildren();compareRun.disabled=compareBusy||!lastNet||!compareFile.files?.length;};
    compareFile.onchange=clearCompare;
    compareRun.onclick=async()=>{
      const net=lastNet,chosen=compareFile.files?.[0],revision=compareRevision;
      if(!net||!chosen||compareBusy||net.generation!==state.generation)return;
      const stillCurrent=()=>lastNet===net&&state.generation===net.generation&&compareRevision===revision;
      compareBusy=true;compareRun.disabled=true;compareOut.replaceChildren();compareStatus.textContent='Exploring both model languages…';
      try{
        const baseline=new TextEncoder().encode(net.body);
        if(baseline.byteLength>2*1024*1024||chosen.size>2*1024*1024)throw new Error('Each model must be at most 2 MB.');
        const head=new Uint8Array(4);new DataView(head.buffer).setUint32(0,baseline.byteLength);
        const body=new Blob([head,baseline,chosen],{type:'application/octet-stream'});
        const r=await (await api('/v1/event-logs/petri-language-comparison',{method:'POST',headers:{'Content-Type':'application/octet-stream'},body})).json();
        if(!stillCurrent())return;
        const verdict=v=>v===true?'Verified':v===false?'Failed':'Inconclusive';
        compareStatus.textContent='Completed behavior equivalence: '+verdict(r.equivalent)+'. '+Number(r.product_states).toLocaleString()+' paired states examined.'+(r.complete?' Complete comparison.':' Stopped: '+r.limit.replaceAll('_',' ')+'.');
        compareOut.appendChild(table(['Property','Result'],[
          ['Candidate preserves baseline traces',verdict(r.candidate_preserves_baseline_language)],
          ['Candidate introduces no new traces',verdict(r.candidate_introduces_no_new_language)],
          ['Baseline marking graph',r.baseline.complete?'Complete':'Incomplete: '+r.baseline.limit],
          ['Candidate marking graph',r.candidate.complete?'Complete':'Incomplete: '+r.candidate.limit]
        ]));
        const examples=[['Removed from candidate',r.removed_trace],['Added by candidate',r.added_trace]].filter(([,w])=>w!==null);
        if(examples.length){
          compareOut.appendChild(el('h4','Shortest discovered distinguishing traces'));
          compareOut.appendChild(table(['Difference','Visible activities','Length'],examples.map(([kind,w])=>[
            kind,(w.activities.join(' → ')||'(empty trace)')+(w.truncated?' … (prefix only)':''),String(w.length)
          ])));
        }
        compareOut.appendChild(el('div',r.caveat,'muted'));
        const download=button('Download model comparison (JSON)','secondary');download.onclick=()=>{
          if(!stillCurrent())return;
          const url=URL.createObjectURL(new Blob([JSON.stringify(r,null,2)],{type:'application/json'}));
          const link=document.createElement('a');link.href=url;link.download='petri-language-'+r.candidate.pnml_sha256.slice(0,12)+'.json';
          document.body.appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
        };compareOut.appendChild(download);
      }catch(error){if(stillCurrent())compareStatus.textContent=error.message;}
      finally{compareBusy=false;compareRun.disabled=!lastNet||lastNet.generation!==state.generation||!compareFile.files?.length;}
    };
    const policyBox=document.createElement('details');policyBox.append(el('summary','Verify declared compliance rules on the model'),
      el('div','Check all reachable completed traces, not just recorded cases. Use exact visible activity names. Untimed activity rules only; resource and time constraints cannot be proved from this net.','muted'));
    const policyTemplate=select('owgPetriPolicyTemplate',[
      ['response','Every A is eventually followed by B'],['chain_response','Every A is immediately followed by B'],
      ['precedence','Every B has an earlier A'],['not_coexistence','A and B never both occur'],['existence','Occurrence count of A']]);
    const policyA=input('owgPetriPolicyA','text');policyA.maxLength=200;
    const policyB=input('owgPetriPolicyB','text');policyB.maxLength=200;
    const policyMin=input('owgPetriPolicyMin','number');policyMin.min='0';policyMin.max='1000000';policyMin.step='1';policyMin.value='1';
    const policyMax=input('owgPetriPolicyMax','number');policyMax.min='0';policyMax.max='1000000';policyMax.step='1';
    const policyBField=field('Activity B',policyB),policyMinField=field('Minimum count',policyMin),policyMaxField=field('Maximum count (optional)',policyMax);
    const policyAdd=button('Add model rule','secondary');policyAdd.id='owgPetriPolicyAdd';
    const policyRow=el('div',null,'row');policyRow.style.alignItems='end';
    policyRow.append(field('Rule template',policyTemplate),field('Exact activity A',policyA),policyBField,policyMinField,policyMaxField,policyAdd);
    const syncPolicyTemplate=()=>{const exists=policyTemplate.value==='existence';show(policyBField,!exists);show(policyMinField,exists);show(policyMaxField,exists);};
    policyTemplate.onchange=syncPolicyTemplate;syncPolicyTemplate();
    const policyText=document.createElement('textarea');policyText.id='owgPetriPolicyRules';policyText.rows=6;policyText.maxLength=65536;
    policyText.style.cssText='width:100%;font-family:monospace';policyText.value=JSON.stringify({rules:[]},null,2);
    const policyCandidate=input('owgPetriPolicyCandidate','file');policyCandidate.accept='.pnml,application/xml,text/xml';
    const policyRun=button('Verify model rules','secondary');policyRun.id='owgPetriPolicyRun';policyRun.disabled=true;
    const policyStatus=el('div',null,'muted');policyStatus.id='owgPetriPolicyStatus';policyStatus.setAttribute('role','status');policyStatus.setAttribute('aria-live','polite');
    const policyOut=el('div');policyOut.id='owgPetriPolicyResults';
    policyBox.append(policyRow,field('Rule suite JSON (editable; same untimed rule format as Compliance rules)',policyText),
      field('Optional candidate revision (.pnml)',policyCandidate),policyRun,policyStatus,policyOut);
    soundBox.appendChild(policyBox);
    let policyBusy=false,policyRevision=0;
    const clearPolicy=()=>{policyRevision++;policyStatus.textContent='';policyOut.replaceChildren();policyRun.disabled=policyBusy||!lastNet;};
    policyText.oninput=clearPolicy;policyCandidate.onchange=clearPolicy;
    policyAdd.onclick=()=>{
      try{
        const spec=JSON.parse(policyText.value);if(!spec||!Array.isArray(spec.rules)||Object.keys(spec).length!==1)throw new Error('Enter a JSON object with a rules array.');
        if(spec.rules.length>=20)throw new Error('At most 20 rules are supported.');
        const a=policyA.value,b=policyB.value,template=policyTemplate.value;
        if(!a.trim())throw new Error('Enter exact activity A.');
        let rule={template,a};
        if(template==='existence'){
          if(!policyMin.validity.valid||!policyMax.validity.valid||!policyMin.value)throw new Error('Enter valid whole-number count limits.');
          rule.min=Number(policyMin.value);if(policyMax.value!=='')rule.max=Number(policyMax.value);
          if(rule.max!==undefined&&rule.max<rule.min||rule.min===0&&rule.max===undefined)throw new Error('Specify a nontrivial count range.');
        }else{
          if(!b.trim()||a===b)throw new Error('Enter two different exact activity names.');
          rule.b=b;
        }
        spec.rules.push(rule);policyText.value=JSON.stringify(spec,null,2);clearPolicy();
      }catch(error){policyStatus.textContent=error.message;}
    };
    policyRun.onclick=async()=>{
      const net=lastNet,revision=policyRevision,chosen=policyCandidate.files?.[0];
      if(!net||policyBusy||net.generation!==state.generation)return;
      const stillCurrent=()=>lastNet===net&&state.generation===net.generation&&policyRevision===revision;
      policyBusy=true;policyRun.disabled=true;policyOut.replaceChildren();policyStatus.textContent='Exploring model and policy states…';
      try{
        const spec=JSON.parse(policyText.value),encoder=new TextEncoder();
        const rules=encoder.encode(JSON.stringify(spec)),baseline=encoder.encode(net.body);
        if(rules.byteLength>65536||baseline.byteLength>2*1024*1024||chosen&&chosen.size>2*1024*1024)throw new Error('Rule suite or model exceeds the review limit.');
        const size=n=>{const bytes=new Uint8Array(4);new DataView(bytes.buffer).setUint32(0,n);return bytes;};
        const body=new Blob([size(rules.byteLength),rules,size(baseline.byteLength),baseline,...(chosen?[chosen]:[])],{type:'application/octet-stream'});
        const r=await (await api('/v1/event-logs/petri-policy-review',{method:'POST',headers:{'Content-Type':'application/octet-stream'},body})).json();
        if(!stillCurrent())return;
        const pretty=s=>({verified:'Verified',counterexample:'Counterexample found',vacuous_only:'Only vacuous satisfaction',no_completed_trace:'No completed trace',inconclusive:'Inconclusive'}[s]||s);
        const possible=v=>v===true?'Possible':v===false?'Impossible':'Inconclusive';
        const trace=w=>w?((w.activities.join(' → ')||'(empty trace)')+(w.truncated?' … (prefix only)':'')):'—';
        const render=(label,model)=>{
          policyOut.appendChild(el('h4',label));
          policyOut.appendChild(table(['Check','Verdict','Satisfying trace','Violating trace','Counterexample'],[
            ['All rules together',pretty(model.joint.status),possible(model.joint.satisfying_trace_possible),possible(model.joint.violating_trace_possible),trace(model.joint.witnesses.violating)],
            ...model.rules.map(x=>[JSON.stringify(x.rule),pretty(x.status),possible(x.satisfying_trace_possible),possible(x.violating_trace_possible),trace(x.witnesses.violating)])
          ]));
          policyOut.appendChild(el('div','Joint satisfying example: '+trace(model.joint.witnesses.activated_satisfying||model.joint.witnesses.vacuous)+(model.joint.limit?' · Search stopped: '+model.joint.limit.replaceAll('_',' '):''),'muted'));
        };
        render('Baseline model',r.baseline);
        if(r.candidate){
          render('Candidate model',r.candidate);
          policyOut.appendChild(el('h4','Change in possibility of violations'));
          policyOut.appendChild(table(['Check','Violation possibility','Satisfaction possibility'],[
            ['All rules together',r.changes.joint.violating_trace_possibility.replaceAll('_',' '),r.changes.joint.satisfying_trace_possibility.replaceAll('_',' ')],
            ...r.changes.rules.map(x=>['Rule '+(x.rule_index+1),x.violating_trace_possibility.replaceAll('_',' '),x.satisfying_trace_possibility.replaceAll('_',' ')])
          ]));
          policyOut.appendChild(el('div','Unchanged possibility does not prove the same violating or satisfying trace language.','muted'));
        }
        policyStatus.textContent='Model policy review: '+pretty(r.baseline.joint.status)+(r.candidate?' · Candidate: '+pretty(r.candidate.joint.status):'')+'.';
        policyOut.appendChild(el('div',r.caveat,'muted'));
        const download=button('Download policy review (JSON)','secondary');download.onclick=()=>{
          if(!stillCurrent())return;
          const url=URL.createObjectURL(new Blob([JSON.stringify(r,null,2)],{type:'application/json'}));
          const link=document.createElement('a');link.href=url;link.download='petri-policy-'+r.rules_sha256.slice(0,12)+'.json';
          document.body.appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
        };policyOut.appendChild(download);
      }catch(error){if(stillCurrent())policyStatus.textContent=error.message;}
      finally{policyBusy=false;policyRun.disabled=!lastNet||lastNet.generation!==state.generation;}
    };
    const acceptanceBox=document.createElement('details');
    acceptanceBox.append(el('summary','Run workflow acceptance scenarios'),
      el('div','Test exact visible activity sequences, whether a prefix can finish, and which next activities can still lead to completion. These are declared test expectations, not automatically learned policy.','muted'));
    const acceptanceId=input('owgPetriAcceptanceId','text');acceptanceId.maxLength=80;
    const acceptanceTrace=document.createElement('textarea');acceptanceTrace.id='owgPetriAcceptanceTrace';acceptanceTrace.rows=2;acceptanceTrace.value='[]';acceptanceTrace.maxLength=25000;
    const acceptanceExpected=select('owgPetriAcceptanceExpected',[
      ['completed_true','Trace can complete'],['completed_false','Trace cannot complete'],
      ['fireable_true','Prefix can execute'],['fireable_false','Prefix cannot execute'],
      ['finishable_true','Prefix can still finish'],['finishable_false','Prefix cannot finish'],
      ['all_prefix_states_finishable_true','Every matching prefix state can finish'],['all_prefix_states_finishable_false','Not every matching prefix state can finish'],
      ['required_next','Required next activities'],['forbidden_next','Forbidden next activities'],['exact_next','Exact set of next activities']]);
    const acceptanceNext=document.createElement('textarea');acceptanceNext.id='owgPetriAcceptanceNext';acceptanceNext.rows=2;acceptanceNext.value='[]';acceptanceNext.maxLength=25000;
    const acceptanceNextField=field('Next activities (JSON array)',acceptanceNext);
    const syncAcceptance=()=>show(acceptanceNextField,acceptanceExpected.value.endsWith('_next'));
    acceptanceExpected.onchange=syncAcceptance;syncAcceptance();
    const acceptanceAdd=button('Add acceptance scenario','secondary');acceptanceAdd.id='owgPetriAcceptanceAdd';
    const acceptanceText=document.createElement('textarea');acceptanceText.id='owgPetriAcceptanceSuite';acceptanceText.rows=8;acceptanceText.maxLength=262144;
    acceptanceText.value=JSON.stringify({format:'openworkgraph.petri_acceptance_suite.v1',cases:[]},null,2);
    acceptanceText.style.cssText='width:100%;font-family:monospace';
    const acceptanceCandidate=input('owgPetriAcceptanceCandidate','file');acceptanceCandidate.accept='.pnml,application/xml,text/xml';
    const acceptanceRun=button('Run acceptance suite','secondary');acceptanceRun.id='owgPetriAcceptanceRun';acceptanceRun.disabled=true;
    const acceptanceStatus=el('div',null,'muted');acceptanceStatus.id='owgPetriAcceptanceStatus';acceptanceStatus.setAttribute('role','status');acceptanceStatus.setAttribute('aria-live','polite');
    const acceptanceOut=el('div');acceptanceOut.id='owgPetriAcceptanceResults';
    const generatedBox=document.createElement('details');generatedBox.append(el('summary','Generate characterization scenarios from the baseline'),
      el('div','Generated expectations describe the current model, not independently approved business policy. Review them before adding them to your suite.','muted'));
    const genCases=input('owgPetriGenCases','number');genCases.min='1';genCases.max='40';genCases.step='1';genCases.value='20';
    const genDepth=input('owgPetriGenDepth','number');genDepth.min='1';genDepth.max='99';genDepth.step='1';genDepth.value='20';
    const genRun=button('Generate proposed suite','secondary');genRun.id='owgPetriGenRun';genRun.disabled=true;
    const genApply=button('Replace editor with proposed suite','secondary');genApply.id='owgPetriGenApply';genApply.disabled=true;
    const genStatus=el('div',null,'muted');genStatus.id='owgPetriGenStatus';genStatus.setAttribute('role','status');genStatus.setAttribute('aria-live','polite');
    const genOut=el('div');genOut.id='owgPetriGenResults';
    generatedBox.append(field('Maximum scenarios',genCases),field('Maximum prefix depth',genDepth),genRun,genApply,genStatus,genOut);
    let genBusy=false,genRevision=0,generated=null;
    const clearGenerated=()=>{genRevision++;generated=null;genStatus.textContent='';genOut.replaceChildren();genApply.disabled=true;genRun.disabled=genBusy||!lastNet;};
    genCases.oninput=clearGenerated;genDepth.oninput=clearGenerated;
    genRun.onclick=async()=>{
      const net=lastNet;if(!net||genBusy||net.generation!==state.generation)return;
      clearGenerated();const revision=genRevision;const current=()=>lastNet===net&&state.generation===net.generation&&revision===genRevision;
      genBusy=true;genRun.disabled=true;genStatus.textContent='Exploring reference model…';
      try{
        if(!genCases.value||!genDepth.value||!genCases.validity.valid||!genDepth.validity.valid)throw new Error('Enter valid whole-number limits.');
        const q=new URLSearchParams({max_cases:genCases.value,max_depth:genDepth.value});
        const r=await (await api('/v1/event-logs/petri-test-generation?'+q,{method:'POST',headers:{'Content-Type':'application/xml'},body:net.body})).json();
        if(!current())return;
        generated=r;genApply.disabled=!r.suite;
        genStatus.textContent=r.suite?r.suite.cases.length+' proposed scenarios. '+(r.prefix_exploration_complete?'Complete prefix-state exploration.':'Exploration limited: '+r.limit+'.'):'No suite generated: '+(r.limit||'insufficient coverage')+'.';
        if(r.suite){
          genOut.appendChild(el('div','Selected categories: '+r.categories_selected.join(', ')+(r.categories_omitted.length?' · Omitted: '+r.categories_omitted.join(', '):''),'muted'));
          if(r.selection_limited||r.suite_byte_limited)genOut.appendChild(el('div','Suite selection was limited; review omitted coverage.','muted'));
          genOut.appendChild(table(['Scenario','Trace','Expectation'],r.suite.cases.map(c=>[c.id,JSON.stringify(c.trace),JSON.stringify(c.expect)])));
          genOut.appendChild(el('div',r.coverage_caveat,'muted'));
          const download=button('Download generation evidence (JSON)','secondary');download.onclick=()=>{
            if(!current()||generated!==r)return;
            const url=URL.createObjectURL(new Blob([JSON.stringify(r,null,2)],{type:'application/json'}));
            const link=document.createElement('a');link.href=url;link.download='petri-generation-'+r.suite_sha256.slice(0,12)+'.json';
            document.body.appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
          };genOut.appendChild(download);
        }
        genOut.appendChild(el('div',r.caveat,'muted'));
      }catch(error){if(current())genStatus.textContent=error.message;}
      finally{genBusy=false;genRun.disabled=!lastNet||lastNet.generation!==state.generation;}
    };
    genApply.onclick=()=>{
      if(!generated?.suite||!lastNet||lastNet.generation!==state.generation)return;
      acceptanceText.value=JSON.stringify(generated.suite,null,2);clearAcceptance();
      genStatus.textContent='Proposed suite copied to the editor. Review it before use.';
    };
    acceptanceBox.append(generatedBox);
    acceptanceBox.append(field('Scenario ID',acceptanceId),field('Visible trace or prefix (JSON array)',acceptanceTrace),
      field('Expectation',acceptanceExpected),acceptanceNextField,acceptanceAdd,field('Editable acceptance suite JSON',acceptanceText),
      field('Optional candidate model (.pnml)',acceptanceCandidate),acceptanceRun,acceptanceStatus,acceptanceOut);
    soundBox.appendChild(acceptanceBox);
    const mutationBox=document.createElement('details');
    mutationBox.append(el('summary','Challenge acceptance suite with synthetic faults'),
      el('div','Evaluate the current suite against independently perturbed copies of the baseline model. No saved model is changed. Surviving faults with a completed-trace difference can suggest additional regression scenarios.','muted'));
    const mutationCount=input('owgPetriMutationCount','number');mutationCount.min='1';mutationCount.max='8';mutationCount.step='1';mutationCount.value='4';
    const mutationOps=[['hide_activity','Hide an activity'],['rename_activity','Rename an activity'],
      ['remove_transition','Remove a transition'],['increase_input_weight','Increase an input-arc weight']].map(([value,label])=>{
        const control=document.createElement('input');control.type='checkbox';control.checked=true;control.value=value;
        const wrapper=el('label');wrapper.append(control,document.createTextNode(' '+label));return {control,wrapper};
      });
    const mutationRun=button('Challenge acceptance suite','secondary');mutationRun.id='owgPetriMutationRun';mutationRun.disabled=true;
    const mutationStatus=el('div',null,'muted');mutationStatus.id='owgPetriMutationStatus';mutationStatus.setAttribute('role','status');mutationStatus.setAttribute('aria-live','polite');
    const mutationOut=el('div');mutationOut.id='owgPetriMutationResults';
    mutationBox.append(field('Maximum synthetic faults',mutationCount),...mutationOps.map(x=>x.wrapper),mutationRun,mutationStatus,mutationOut);
    acceptanceBox.appendChild(mutationBox);
    let mutationBusy=false,mutationRevision=0;
    const clearMutation=()=>{mutationRevision++;mutationStatus.textContent='';mutationOut.replaceChildren();mutationRun.disabled=mutationBusy||!lastNet;};
    mutationCount.oninput=clearMutation;mutationOps.forEach(x=>x.control.onchange=clearMutation);
    mutationRun.onclick=async()=>{
      const net=lastNet,revision=mutationRevision;
      if(!net||mutationBusy||net.generation!==state.generation)return;
      const current=()=>lastNet===net&&state.generation===net.generation&&mutationRevision===revision;
      mutationBusy=true;mutationRun.disabled=true;mutationOut.replaceChildren();mutationStatus.textContent='Challenging the declared suite…';
      try{
        if(!mutationCount.validity.valid||!mutationCount.value)throw new Error('Choose 1–8 synthetic faults.');
        const spec={suite:JSON.parse(acceptanceText.value),settings:{max_mutants:Number(mutationCount.value),operators:mutationOps.filter(x=>x.control.checked).map(x=>x.control.value)}};
        if(!spec.settings.operators.length)throw new Error('Choose at least one fault operator.');
        const encoder=new TextEncoder(),settings=encoder.encode(JSON.stringify(spec)),baseline=encoder.encode(net.body);
        if(settings.byteLength>266240||baseline.byteLength>2*1024*1024)throw new Error('Suite or model exceeds the review limit.');
        const header=new Uint8Array(4);new DataView(header.buffer).setUint32(0,settings.byteLength);
        const body=new Blob([header,settings,baseline],{type:'application/octet-stream'});
        const r=await (await api('/v1/event-logs/petri-mutation-review',{method:'POST',headers:{'Content-Type':'application/octet-stream'},body})).json();
        if(!current())return;
        if(r.status==='baseline_not_passed'){
          mutationStatus.textContent='Baseline suite must pass before mutation testing.';
          mutationOut.appendChild(table(['Baseline scenario','Status'],r.baseline.cases.map(c=>[c.id,c.status])));
        }else if(r.status==='no_applicable_mutations'){
          mutationStatus.textContent='No applicable synthetic faults for these operators.';
        }else{
          const c=r.counts,bounds=r.detected_fraction_bounds;
          mutationStatus.textContent=c.detected+' detected · '+c.survived+' survived · '+c.inconclusive+' inconclusive';
          mutationOut.appendChild(el('div','Selected '+r.selected_mutants+' of '+r.available_mutants+' possible individual faults. Detection fraction: '+pct(bounds.lower)+'–'+pct(bounds.upper)+'. '+r.survivors_with_proven_language_difference+' surviving faults have a proven completed-trace difference.','muted'));
          mutationOut.appendChild(table(['Fault','Operator','Status','Failed scenarios','Completed-trace equivalence'],r.mutants.map(m=>[
            m.id,m.recipe.operator.replaceAll('_',' '),m.status,m.failed_case_ids.join(', ')||'—',
            m.language_comparison?(m.language_comparison.equivalent===true?'Verified equivalent':m.language_comparison.equivalent===false?'Different':'Inconclusive'):'Not checked'
          ])));
          for(const m of r.mutants){
            const details=document.createElement('details');details.append(el('summary',m.id+' · '+m.status),el('div',JSON.stringify(m.recipe),'muted'));
            if(m.reason)details.appendChild(el('div',m.reason,'muted'));
            for(const scenario of m.suggested_cases||[]){
              details.appendChild(el('div',JSON.stringify(scenario)));
              const adopt=button('Add suggested regression scenario','secondary');adopt.onclick=()=>{
                if(!current())return;
                try{
                  const suite=JSON.parse(acceptanceText.value);
                  if(!Array.isArray(suite.cases)||suite.cases.length>=40)throw new Error('Suite must have room for another scenario.');
                  if(suite.cases.some(c=>c.id===scenario.id))throw new Error('Scenario ID already exists.');
                  suite.cases.push(scenario);acceptanceText.value=JSON.stringify(suite,null,2);clearAcceptance();
                  mutationStatus.textContent='Suggested scenario added to editor. Review before running the suite.';
                }catch(error){mutationStatus.textContent=error.message;}
              };details.appendChild(adopt);
            }
            mutationOut.appendChild(details);
          }
        }
        mutationOut.appendChild(el('div',r.caveat,'muted'));
        const download=button('Download mutation review (JSON)','secondary');download.onclick=()=>{
          if(!current())return;
          const url=URL.createObjectURL(new Blob([JSON.stringify(r,null,2)],{type:'application/json'}));
          const link=document.createElement('a');link.href=url;link.download='petri-mutation-'+r.suite_sha256.slice(0,12)+'.json';
          document.body.appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
        };mutationOut.appendChild(download);
      }catch(error){if(current())mutationStatus.textContent=error.message;}
      finally{mutationBusy=false;mutationRun.disabled=!lastNet||lastNet.generation!==state.generation;}
    };
    let acceptanceBusy=false,acceptanceRevision=0;
    const clearAcceptance=()=>{acceptanceRevision++;acceptanceStatus.textContent='';acceptanceOut.replaceChildren();acceptanceRun.disabled=acceptanceBusy||!lastNet;clearMutation();};
    acceptanceText.oninput=clearAcceptance;acceptanceCandidate.onchange=clearAcceptance;
    acceptanceAdd.onclick=()=>{
      try{
        const suite=JSON.parse(acceptanceText.value),trace=JSON.parse(acceptanceTrace.value);
        const id=acceptanceId.value,kind=acceptanceExpected.value;
        if(suite?.format!=='openworkgraph.petri_acceptance_suite.v1'||!Array.isArray(suite.cases))throw new Error('Enter a valid acceptance suite.');
        if(!/^[A-Za-z0-9._-]{1,80}$/.test(id)||suite.cases.some(c=>c.id===id))throw new Error('Use a distinct ASCII scenario ID.');
        if(suite.cases.length>=40||!Array.isArray(trace)||trace.length>100||trace.some(x=>typeof x!=='string'))throw new Error('At most 40 scenarios and 100 activities per trace.');
        let expect;
        if(kind.endsWith('_next')){
          const next=JSON.parse(acceptanceNext.value);
          if(!Array.isArray(next)||next.length>100||next.some(x=>typeof x!=='string'))throw new Error('Next activities must be a JSON array of activity names.');
          expect={[kind]:next};
        }else{const split=kind.lastIndexOf('_');expect={[kind.slice(0,split)]:kind.slice(split+1)==='true'};}
        suite.cases.push({id,trace,expect});acceptanceText.value=JSON.stringify(suite,null,2);clearAcceptance();
      }catch(error){acceptanceStatus.textContent=error.message;}
    };
    acceptanceRun.onclick=async()=>{
      const net=lastNet,revision=acceptanceRevision,chosen=acceptanceCandidate.files?.[0];
      if(!net||acceptanceBusy||net.generation!==state.generation)return;
      const stillCurrent=()=>lastNet===net&&state.generation===net.generation&&acceptanceRevision===revision;
      acceptanceBusy=true;acceptanceRun.disabled=true;acceptanceOut.replaceChildren();acceptanceStatus.textContent='Running declared scenarios…';
      try{
        const spec=JSON.parse(acceptanceText.value),encoder=new TextEncoder(),suite=encoder.encode(JSON.stringify(spec)),baseline=encoder.encode(net.body);
        if(suite.byteLength>262144||baseline.byteLength>2*1024*1024||chosen&&chosen.size>2*1024*1024)throw new Error('Suite or model exceeds the review limit.');
        const size=n=>{const bytes=new Uint8Array(4);new DataView(bytes.buffer).setUint32(0,n);return bytes;};
        const body=new Blob([size(suite.byteLength),suite,size(baseline.byteLength),baseline,...(chosen?[chosen]:[])],{type:'application/octet-stream'});
        const r=await (await api('/v1/event-logs/petri-acceptance',{method:'POST',headers:{'Content-Type':'application/octet-stream'},body})).json();
        if(!stillCurrent())return;
        const verdict=v=>v===true?'Yes':v===false?'No':'Inconclusive';
        const render=(label,model)=>{
          acceptanceOut.appendChild(el('h4',label));
          acceptanceOut.appendChild(el('div',model.counts.passed+' passed · '+model.counts.failed+' failed · '+model.counts.inconclusive+' inconclusive'+(model.work_limit_reached?' · Work limit reached':'')));
          acceptanceOut.appendChild(table(['Scenario','Status','Can complete','Can execute prefix','Can still finish','Viable next activities'],model.cases.map(c=>[
            c.id,c.status,verdict(c.observed.completed),verdict(c.observed.fireable),verdict(c.observed.finishable),
            JSON.stringify(c.observed.viable_next_activities)+(c.observed.next_activities_complete?'':' (incomplete)')
          ])));
          for(const c of model.cases){
            const details=document.createElement('details');details.append(el('summary',c.id+' · assertion details'),
              el('div','Supplied trace: '+JSON.stringify(c.trace),'muted'),
              table(['Property','Expected','Observed','Passed'],c.assertions.map(a=>[a.property,JSON.stringify(a.expected),JSON.stringify(a.observed),verdict(a.passed)])));
            details.appendChild(el('div','Matching markings: '+(c.observed.matched_markings??'unknown')+' · Known completable: '+(c.observed.known_completable_markings??'unknown')+' · Noncompletable: '+(c.observed.noncompletable_markings??'unknown')+' · Every matching marking can finish: '+verdict(c.observed.all_prefix_states_finishable),'muted'));
            const suffix=c.observed.completion_suffix;
            if(suffix)details.appendChild(el('div','Completion suffix: '+JSON.stringify(suffix.activities)+(suffix.truncated?' (prefix only)':'')+(suffix.shortest_proven?' · shortest proven':' · shortest not established')));
            acceptanceOut.appendChild(details);
          }
        };
        render('Baseline acceptance',r.baseline);
        if(r.candidate){
          render('Candidate acceptance',r.candidate);
          acceptanceOut.appendChild(el('h4','Scenario regression review'));
          acceptanceOut.appendChild(table(['Scenario','Baseline','Candidate','Change'],r.changes.cases.map(c=>[c.id,c.baseline,c.candidate,c.change.replaceAll('_',' ')])));
        }
        acceptanceStatus.textContent='Acceptance suite: '+(r.baseline.suite_passed===true?'Passed':r.baseline.suite_passed===false?'Failed':'Inconclusive')+(r.candidate?' · Candidate: '+(r.candidate.suite_passed===true?'Passed':r.candidate.suite_passed===false?'Failed':'Inconclusive'):'')+'.';
        acceptanceOut.appendChild(el('div',r.caveat,'muted'));
        const download=button('Download acceptance report (JSON)','secondary');download.onclick=()=>{
          if(!stillCurrent())return;
          const url=URL.createObjectURL(new Blob([JSON.stringify(r,null,2)],{type:'application/json'}));
          const link=document.createElement('a');link.href=url;link.download='petri-acceptance-'+r.suite_sha256.slice(0,12)+'.json';
          document.body.appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
        };acceptanceOut.appendChild(download);
      }catch(error){if(stillCurrent())acceptanceStatus.textContent=error.message;}
      finally{acceptanceBusy=false;acceptanceRun.disabled=!lastNet||lastNet.generation!==state.generation;}
    };
    const releaseBox=document.createElement('details');
    releaseBox.append(el('summary','Review a model release against pinned criteria'),
      el('div','Freeze the exact baseline, candidate, acceptance suite and declared criteria before recomputing model checks. Meeting these criteria does not authorize deployment or certify real agent behavior.','muted'));
    const releaseCandidate=input('owgPetriReleaseCandidate','file');releaseCandidate.accept='.pnml,application/xml,text/xml';
    const releaseSpec=document.createElement('textarea');releaseSpec.id='owgPetriReleaseSpec';releaseSpec.rows=12;releaseSpec.maxLength=393216;releaseSpec.style.cssText='width:100%;font-family:monospace';
    releaseSpec.value=JSON.stringify({format:'openworkgraph.petri_release_spec.v1',suite:{format:'openworkgraph.petri_acceptance_suite.v1',cases:[]},rules:[],criteria:{language:'equivalent',require_baseline_acceptance:true,require_candidate_termination:false,require_candidate_one_safe:false,require_rule_activation:true}},null,2);
    const releaseCopy=button('Copy current acceptance suite and rules','secondary');releaseCopy.id='owgPetriReleaseCopy';
    const releasePin=button('Freeze model release specification','secondary');releasePin.id='owgPetriReleasePin';releasePin.disabled=true;
    const releaseRun=button('Review frozen release','secondary');releaseRun.id='owgPetriReleaseRun';releaseRun.disabled=true;
    const releaseStatus=el('div',null,'muted');releaseStatus.id='owgPetriReleaseStatus';releaseStatus.setAttribute('role','status');releaseStatus.setAttribute('aria-live','polite');
    const releaseOut=el('div');releaseOut.id='owgPetriReleaseResults';
    releaseBox.append(field('Candidate model (.pnml)',releaseCandidate),releaseCopy,field('Release specification JSON (editable before freezing)',releaseSpec),releasePin,releaseRun,releaseStatus,releaseOut);
    soundBox.appendChild(releaseBox);
    let releaseBusy=false,releaseRevision=0,releaseFrozen=null;
    const releaseSync=()=>{releasePin.disabled=releaseBusy||!lastNet||!releaseCandidate.files?.length;releaseRun.disabled=releaseBusy||!releaseFrozen||!lastNet||!releaseCandidate.files?.length;};
    const clearRelease=()=>{releaseRevision++;releaseFrozen=null;releaseStatus.textContent='';releaseOut.replaceChildren();releaseSync();};
    releaseSpec.oninput=clearRelease;releaseCandidate.onchange=clearRelease;
    releaseCopy.onclick=()=>{
      try{
        const current=JSON.parse(releaseSpec.value),rules=JSON.parse(policyText.value);
        if(!Array.isArray(rules.rules))throw new Error('Expected a rules array.');
        const spec={format:'openworkgraph.petri_release_spec.v1',suite:JSON.parse(acceptanceText.value),rules:rules.rules,criteria:current.criteria||{}};
        releaseSpec.value=JSON.stringify(spec,null,2);clearRelease();
      }catch(error){releaseStatus.textContent=error.message;}
    };
    const releaseDownload=(name,data)=>{
      const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));
      const link=document.createElement('a');link.href=url;link.download=name;document.body.appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
    };
    const releaseSubmit=async(action)=>{
      const net=lastNet,chosen=releaseCandidate.files?.[0],revision=releaseRevision,frozen=releaseFrozen;
      if(!net||!chosen||releaseBusy||net.generation!==state.generation||action==='review'&&!frozen)return;
      const current=()=>lastNet===net&&state.generation===net.generation&&releaseRevision===revision;
      releaseBusy=true;releaseSync();releaseOut.replaceChildren();releaseStatus.textContent=action==='pin'?'Freezing exact inputs…':'Recomputing all enabled model criteria…';
      try{
        const spec=action==='pin'?JSON.parse(releaseSpec.value):frozen.spec;
        const encoder=new TextEncoder(),specBytes=encoder.encode(JSON.stringify(spec)),baseline=encoder.encode(net.body);
        if(specBytes.byteLength>393216||baseline.byteLength>2*1024*1024||chosen.size>2*1024*1024)throw new Error('Release specification or model exceeds the review limit.');
        const size=n=>{const bytes=new Uint8Array(4);new DataView(bytes.buffer).setUint32(0,n);return bytes;};
        const body=new Blob([size(specBytes.byteLength),specBytes,size(baseline.byteLength),baseline,chosen],{type:'application/octet-stream'});
        const r=await (await api('/v1/event-logs/petri-release/'+action,{method:'POST',headers:{'Content-Type':'application/octet-stream'},body})).json();
        if(!current())return;
        if(action==='pin'){
          releaseFrozen=r;releaseStatus.textContent='Specification frozen. Review the exact model criteria.';
          releaseOut.appendChild(table(['Pinned input','SHA-256'],[['Baseline',r.spec.baseline_sha256],['Candidate',r.spec.candidate_sha256],['Specification',r.spec_sha256]]));
          const dl=button('Download frozen release specification (JSON)','secondary');dl.onclick=()=>{if(current())releaseDownload('petri-release-spec-'+r.spec_sha256.slice(0,12)+'.json',r.spec);};releaseOut.appendChild(dl);
        }else{
          if(r.spec_sha256!==frozen.spec_sha256)throw new Error('Returned specification does not match the frozen specification.');
          const status={model_criteria_met:'Model criteria met',blocked:'Blocked',inconclusive:'Inconclusive'}[r.status]||r.status;
          releaseStatus.textContent='Release review: '+status+'.';
          releaseOut.appendChild(el('div',r.counts.passed+' passed · '+r.counts.failed+' failed · '+r.counts.inconclusive+' inconclusive'));
          releaseOut.appendChild(table(['Gate','Status','Detail'],r.gates.map(g=>[g.id.replaceAll('_',' '),g.status,JSON.stringify(g.detail)])));
          releaseOut.appendChild(el('div','Report SHA-256: '+r.report_sha256,'muted'));
          releaseOut.appendChild(el('div',r.caveat,'muted'));
          const dl=button('Download release review (JSON)','secondary');dl.onclick=()=>{if(current())releaseDownload('petri-release-'+r.report_sha256.slice(0,12)+'.json',r);};releaseOut.appendChild(dl);
        }
      }catch(error){if(current()){releaseStatus.textContent=error.message;if(action==='pin')releaseFrozen=null;}}
      finally{releaseBusy=false;releaseSync();}
    };
    releasePin.onclick=()=>releaseSubmit('pin');releaseRun.onclick=()=>releaseSubmit('review');
    let soundBusy=false;
    const clearSound=()=>{soundStatus.textContent='';soundOut.replaceChildren();soundRun.disabled=true;clearCompare();clearPolicy();clearAcceptance();clearGenerated();clearRelease();};
    soundRun.onclick=async()=>{
      const net=lastNet;if(!net||soundBusy||net.generation!==state.generation)return;
      soundBusy=true;soundRun.disabled=true;soundOut.replaceChildren();soundStatus.textContent='Exploring reachable markings…';
      try{
        const r=await (await api('/v1/event-logs/petri-soundness',{method:'POST',headers:{'Content-Type':'application/xml'},body:net.body})).json();
        if(lastNet!==net||state.generation!==net.generation)return;
        const verdict=v=>v===true?'Verified':v===false?'Failed':'Inconclusive';
        soundStatus.textContent='Soundness: '+verdict(r.sound)+'. '+Number(r.reachable_markings).toLocaleString()+' reachable markings found. '+(r.complete?'Complete exploration.':'Exploration stopped at '+r.limit.replaceAll('_',' ')+'.');
        soundOut.appendChild(table(['Property','Result'],[
          ['Workflow-net structure',verdict(r.workflow_net_structure)],
          ['Final marking reachable',verdict(r.final_reachable)],
          ['Completion possible from every marking',verdict(r.option_to_complete)],
          ['Proper completion',verdict(r.proper_completion)],
          ['No dead transitions',verdict(r.no_dead_transitions)],
          ['At most one token per place',verdict(r.one_safe)],
          ['Every maximal execution completes',verdict(r.all_maximal_executions_complete)]
        ]));
        const steps=n=>n==null?'Not established':Number(n).toLocaleString();
        soundOut.appendChild(table(['Execution property','Result'],[
          ['Repeatable execution cycle possible',r.infinite_execution_possible===true?'Yes':r.infinite_execution_possible===false?'No':'Inconclusive'],
          ['Shortest completion (transition firings)',steps(r.shortest_completion_steps)],
          ['Longest execution when completion is guaranteed (transition firings)',steps(r.longest_execution_steps)]
        ]));
        const cycle=r.infinite_execution_witness;
        if(cycle){
          soundOut.appendChild(el('h4','Repeatable cycle witness'));
          soundOut.appendChild(table(['Reach the cycle','Repeat these transitions'],[[
            (cycle.entry.transition_ids.join(' → ')||'(initial marking)')+(cycle.entry.truncated?' … (prefix only)':''),
            cycle.cycle_transition_ids.join(' → ')+(cycle.cycle_truncated?' … (prefix only)':'')
          ]]));
          soundOut.appendChild(el('div','A repeatable cycle proves that an infinite execution is possible, not that it is inevitable. A model can remain sound when the cycle has an exit.','muted'));
        }
        if(r.dead_transition_ids?.length)soundOut.appendChild(el('div','Unreachable transition IDs: '+r.dead_transition_ids.join(', ')));
        const witnesses=Object.entries(r.witnesses).filter(([,w])=>w!==null);
        if(witnesses.length){soundOut.appendChild(el('h4','Counterexamples'));
          soundOut.appendChild(table(['Property','Transition ID sequence','Reached marking'],witnesses.map(([kind,w])=>[
            kind.replaceAll('_',' '),(w.transition_ids.join(' → ')||'(initial marking)')+(w.truncated?' … (prefix of '+w.steps+' steps)':''),
            w.marking.map(p=>p.place_id+': '+p.tokens).join(', ')||'(empty)'
          ])));}
        soundOut.appendChild(el('div',r.caveat,'muted'));
        const download=button('Download validation report (JSON)','secondary');download.onclick=()=>{
          if(lastNet!==net||state.generation!==net.generation)return;
          const url=URL.createObjectURL(new Blob([JSON.stringify(r,null,2)],{type:'application/json'}));
          const link=document.createElement('a');link.href=url;link.download='petri-soundness-'+r.pnml_sha256.slice(0,12)+'.json';
          document.body.appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
        };soundOut.appendChild(download);
      }catch(error){if(lastNet===net&&state.generation===net.generation)soundStatus.textContent=error.message;}
      finally{soundBusy=false;soundRun.disabled=!lastNet||lastNet.generation!==state.generation;}
    };

    const auditBox=document.createElement('details');auditBox.append(el('summary','Exact completed-trace membership audit'),el('div','Unlike token fitness, this check explores every reachable marking consistent with each selected trace until it proves membership, proves nonmembership, or reaches a limit.','muted'));
    const auditRun=button('Audit exact trace membership','secondary');auditRun.id='owgPetriAuditRun';auditRun.disabled=true;
    const auditStatus=el('div',null,'muted');auditStatus.id='owgPetriAuditStatus';auditStatus.setAttribute('role','status');auditStatus.setAttribute('aria-live','polite');
    const auditOut=el('div');auditOut.id='owgPetriAuditResults';auditBox.append(auditRun,auditStatus,auditOut);box.appendChild(auditBox);
    let auditBusy=false;
    const syncAudit=()=>{auditRun.disabled=auditBusy||!lastNet||lastNet.generation!==state.generation;};
    const clearAudit=()=>{auditStatus.textContent='';auditOut.replaceChildren();auditRun.disabled=true;};
    auditRun.onclick=async()=>{
      const net=lastNet;if(!net||auditBusy||net.generation!==state.generation)return;
      const current=()=>lastNet===net&&state.generation===net.generation;
      auditBusy=true;syncAudit();auditOut.replaceChildren();auditStatus.textContent='Exploring trace membership…';
      try{
        const r=await (await api(logPath('petri-trace-audit',{}),{method:'POST',headers:{'Content-Type':'application/xml'},body:net.body})).json();
        if(!current())return;
        const c=r.counts;
        auditStatus.textContent=c.accepted+' accepted · '+c.rejected+' rejected · '+c.inconclusive+' inconclusive · '+r.cases_excluded+' excluded';
        if(r.accepted_fraction_bounds) auditOut.appendChild(el('div','Accepted share of all selected cases: '+pct(r.accepted_fraction_bounds.lower)+'–'+pct(r.accepted_fraction_bounds.upper)+'.','muted'));
        const tbl=table(['Trace','Cases','Status','Observed prefix length'],r.variants.map(v=>[v.path.join(' → '),String(v.cases),v.status,v.longest_prefix===null?'—':String(v.longest_prefix)]));auditOut.appendChild(tbl);
        for(const v of r.variants.filter(v=>v.status!=='accepted').slice(0,20)){
          const inspect=button('Inspect '+v.status+' cases on '+v.path.join(' → '),'secondary');
          inspect.onclick=()=>{if(current())inspection.variant(v.variant_id,null,net.cohort,'Exact trace audit: '+v.status);};auditOut.appendChild(inspect);
        }
        auditOut.appendChild(el('div',r.caveat,'muted'));
        const dl=button('Download exact trace audit (JSON)','secondary');dl.onclick=()=>{
          if(!current())return;
          const url=URL.createObjectURL(new Blob([JSON.stringify(r,null,2)],{type:'application/json'}));const link=document.createElement('a');link.href=url;link.download='petri-trace-audit-'+r.pnml_sha256.slice(0,12)+'.json';document.body.appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
        };auditOut.appendChild(dl);
      }catch(error){if(current())auditStatus.textContent=error.message;}
      finally{auditBusy=false;syncAudit();}
    };
    const replay=async(body,label)=>{
      if(sectionGeneration!==state.generation||run.disabled)return;
      const generation=sectionGeneration,cohort=globalCohort();
      clearBpmnConversion();clearAudit();
      run.disabled=own.disabled=happy.disabled=align.disabled=alertSave.disabled=true;aligned.replaceChildren();alertMessage.textContent='';lastNet=null;clearSound();statusLine.textContent='Replaying on '+label+'…';out.replaceChildren();
      try{
        const r=await (await api(logPath('petri-net-replay',{}),{method:'POST',headers:{'Content-Type':'application/xml'},body})).json();
        if(generation!==state.generation)return;
        lastNet={body,label,generation,cohort};
        compareRun.disabled=compareBusy||!compareFile.files?.length;
        policyRun.disabled=policyBusy;
        acceptanceRun.disabled=acceptanceBusy;
        mutationRun.disabled=mutationBusy;
        releaseSync();
        genRun.disabled=genBusy;
        const f=r.fitness;
        statusLine.textContent='Fitness '+pct(f.log)+' on '+label+': '+Number(f.fitting_cases).toLocaleString()+' of '+Number(r.cases).toLocaleString()+' cases ('+pct(f.fitting_case_share)+') replay without missing or remaining tokens.'+(r.precision.precision!==null?' Precision '+pct(r.precision.precision)+'.':'')+' The net has '+r.net.places+' places and '+r.net.transitions+' transitions ('+r.net.silent_transitions+' silent).'+(r.cases_excluded?' '+Number(r.cases_excluded).toLocaleString()+' cases beyond the length or variant limit were left out.':'');
        if(!r.net.final_marking_declared)out.appendChild(el('div','The file declares no final marking, so cases are expected to end with one token on each place nothing consumes from.','muted'));
        if(r.places.length){out.appendChild(el('h4','Places where tokens went missing or were left behind'));
          out.appendChild(table(['Place','Missing tokens','Remaining tokens'],r.places.map(p=>[p.place,Number(p.missing).toLocaleString(),Number(p.remaining).toLocaleString()])));}
        if(r.transitions_fired_without_tokens.length){out.appendChild(el('h4','Steps taken when the net did not allow them'));
          out.appendChild(table(['Transition','Times'],r.transitions_fired_without_tokens.map(t=>[t.transition,Number(t.times).toLocaleString()])));}
        if(r.precision.escaping_edges.length){out.appendChild(el('h4','Steps the net allows that no case took'));
          out.appendChild(table(['After','Net also allows','Cases at that point'],r.precision.escaping_edges.map(e=>[e.after===null?'(case start)':e.after,e.net_also_allows,Number(e.cases).toLocaleString()])));}
        if(r.activities_not_in_net.length)out.appendChild(el('div','Activities the net does not have (skipped): '+r.activities_not_in_net.map(a=>a.activity+' ('+a.cases+' cases)').join(', ')+'.','muted'));
        if(r.net_labels_never_seen.length)out.appendChild(el('div','Net transitions no case took: '+r.net_labels_never_seen.join(', ')+'.','muted'));
        if(r.non_fitting_variants.length){const more=document.createElement('details');more.appendChild(el('summary','Variants that do not fit ('+r.non_fitting_variants.length+')'));
          more.appendChild(table(['Variant','Cases','Fitness','Missing','Remaining','Evidence'],r.non_fitting_variants.map(v=>[
            v.path.join(' → '),Number(v.cases).toLocaleString(),pct(v.fitness),String(v.missing_tokens),String(v.remaining_tokens),inspectVariant(v,lastNet,'Token replay')
          ])));out.appendChild(more);}
        out.appendChild(el('div',r.caveat,'muted'));
      }catch(error){statusLine.textContent=error.message;}
      finally{run.disabled=own.disabled=happy.disabled=false;align.disabled=alertSave.disabled=saveRun.disabled=!lastNet;soundRun.disabled=!lastNet||soundBusy;syncAudit();}};
    alertSave.onclick=async()=>{
      if(!lastNet)return;
      if(lastNet.body.length>60000){alertMessage.textContent='This net is too large to keep with a signal (over 60,000 characters).';return;}
      const when={kind:'conformance',net_name:lastNet.label.slice(0,200),pnml:lastNet.body,metric:'non_fitting_share',operator:'above',threshold:Number(alertShare.value)};
      if(alertWindow.value)when.recent_days=Number(alertWindow.value);
      const sig={name:('Cases not fitting '+lastNet.label).slice(0,120),when};if(state.caseType)sig.case_type=state.caseType;
      alertSave.disabled=true;
      try{await api('/v1/event-logs/'+encodeURIComponent(state.logId)+'/signals',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(sig)});
        document.querySelectorAll('#owgEventLogSignals').forEach(node=>node.dispatchEvent(new CustomEvent('owg-signals-changed')));
        alertMessage.textContent='Saved as a signal with a copy of this net. Use Check signals to evaluate it now; it keeps checking the same net as the log grows.';}
      catch(error){alertMessage.textContent=error.message;}
      finally{alertSave.disabled=!lastNet;}};
    const step=s=>s.move==='sync'?s.log:s.move==='log'?'+'+s.log+' (not in the net here)':'−'+s.model+' (skipped)';
    align.onclick=async()=>{
      if(!lastNet||lastNet.generation!==state.generation){align.disabled=true;return;}
      const generation=state.generation,net=lastNet;run.disabled=own.disabled=align.disabled=true;
      const status=el('div','Aligning each variant on '+net.label+'…','muted');status.id='owgPetriAlignStatus';status.setAttribute('role','status');status.setAttribute('aria-live','polite');
      aligned.replaceChildren(el('h4','Step-by-step explanation (alignments)'),status);
      try{
        const r=await (await api(logPath('petri-net-alignments',{}),{method:'POST',headers:{'Content-Type':'application/xml'},body:net.body})).json();
        if(generation!==state.generation)return;
        const f=r.fitness;
        status.textContent=(r.cases?'Alignment fitness '+pct(f.log)+': '+Number(f.fitting_cases).toLocaleString()+' of '+Number(r.cases).toLocaleString()+' cases follow the net exactly. On average a case needs '+r.deviation_cost.per_case+' extra or skipped steps to fit.':'No cases could be aligned.')+
          (r.unaligned.variants?' Alignment did not finish for '+Number(r.unaligned.variants).toLocaleString()+' variants covering '+Number(r.unaligned.cases).toLocaleString()+' cases.':'')+
          (r.cases_excluded?' '+Number(r.cases_excluded).toLocaleString()+' cases were outside the trace length or variant limits.':'');
        if(r.by_month.length>1){aligned.appendChild(el('h4','Fitness by month the cases started'));
          const t=table(['Month','Cases','Follow the net exactly','Alignment fitness'],r.by_month.map(m=>[m.month,Number(m.cases).toLocaleString(),pct(m.fitting_case_share),pct(m.fitness)]));t.id='owgPetriAlignMonths';aligned.appendChild(t);}
        if(r.log_moves.length){aligned.appendChild(el('h4','Steps the cases took that the net does not allow there'));
          aligned.appendChild(table(['Activity','Cases','Times'],r.log_moves.map(m=>[m.activity,Number(m.cases).toLocaleString(),Number(m.times).toLocaleString()])));}
        if(r.model_moves.length){aligned.appendChild(el('h4','Steps the net requires that the cases skipped'));
          aligned.appendChild(table(['Activity','Cases','Times'],r.model_moves.map(m=>[m.activity,Number(m.cases).toLocaleString(),Number(m.times).toLocaleString()])));}
        if(r.non_fitting_variants.length){const more=document.createElement('details');more.open=true;more.appendChild(el('summary','How each non-fitting variant is explained ('+r.non_fitting_variants.length+' of '+r.non_fitting_variants_total+')'));
          more.appendChild(table(['Variant','Cases','Fitness','Explanation','Evidence'],r.non_fitting_variants.map(v=>[
            v.path.join(' → '),Number(v.cases).toLocaleString(),pct(v.fitness),v.alignment.map(step).join(' → '),inspectVariant(v,net,'Step-by-step alignment')
          ])));aligned.appendChild(more);}
        if(r.unaligned_variants?.length){
          const more=document.createElement('details');
          more.appendChild(el('summary','Variants without a completed alignment ('+r.unaligned_variants.length+' of '+r.unaligned.variants+')'));
          more.appendChild(table(['Variant','Cases','Evidence'],r.unaligned_variants.map(v=>[
            v.path.join(' → '),Number(v.cases).toLocaleString(),inspectVariant(v,net,'Variant without a completed alignment')
          ])));
          aligned.appendChild(more);
        }
        aligned.appendChild(el('div',r.caveat,'muted'));
        if(r.non_fitting_variants.length){
          const download=button('Download non-fitting cases (CSV)','secondary');download.id='owgPetriCasesCsv';
          download.onclick=async()=>{
            download.disabled=true;
            try{const response=await api(logPath('petri-net-alignments/cases.csv',{}),{method:'POST',headers:{'Content-Type':'application/xml'},body:net.body});
              const blob=await response.blob();const link=document.createElement('a');link.href=URL.createObjectURL(blob);
              link.download=(state.logId||'log')+'-non-fitting-cases.csv';document.body.appendChild(link);link.click();link.remove();
              setTimeout(()=>URL.revokeObjectURL(link.href),1000);}
            catch(error){status.textContent=error.message;}
            finally{download.disabled=false;}};
          aligned.appendChild(download);
          // Tag every non-fitting case, so the tag can focus other analyses on them (or compare them).
          const tagName=input('owgPetriTagName','text');tagName.value='off-model';tagName.maxLength=60;tagName.autocomplete='off';
          const tagRun=button('Tag the '+Number(r.cases-f.fitting_cases).toLocaleString()+' non-fitting cases','secondary');tagRun.id='owgPetriTag';
          const tagMessage=el('div',null,'muted');tagMessage.id='owgPetriTagMessage';tagMessage.setAttribute('role','status');tagMessage.setAttribute('aria-live','polite');
          const tagRow=el('div',null,'row');tagRow.style.alignItems='end';tagRow.append(field('Tag',tagName),tagRun);
          aligned.append(tagRow,tagMessage);
          tagRun.onclick=async()=>{
            if(!tagName.value.trim()){tagMessage.textContent='Enter a tag.';return;}
            tagRun.disabled=true;tagMessage.textContent='Tagging…';
            try{const t2=await (await api(logPath('petri-net-alignments/tag',{new_tag:tagName.value.trim()}),{method:'POST',headers:{'Content-Type':'application/xml'},body:net.body})).json();
              document.querySelectorAll('#owgCaseTags').forEach(node=>node.dispatchEvent(new CustomEvent('owg-tags-changed')));
              tagMessage.textContent='Tagged '+Number(t2.tagged).toLocaleString()+' cases “'+t2.tag+'”'+(t2.cases_not_tagged?' ('+Number(t2.cases_not_tagged).toLocaleString()+' on less common paths were left out)':'')+'. Use the tag in the case filter to focus every analysis on them.';}
            catch(error){tagMessage.textContent=error.message;}
            finally{tagRun.disabled=false;}};
          const why=button('What goes with these deviations?','secondary');why.id='owgPetriCauses';
          const causes=el('div');causes.id='owgPetriCausesResults';causes.setAttribute('role','status');causes.setAttribute('aria-live','polite');
          aligned.append(why,causes);
          why.onclick=async()=>{
            if(generation!==state.generation)return;why.disabled=true;causes.replaceChildren(el('div','Comparing deviating and fitting cases…','muted'));
            try{
              const c=await (await api(logPath('petri-net-deviation-causes',{}),{method:'POST',headers:{'Content-Type':'application/xml'},body:net.body})).json();
              if(generation!==state.generation)return;
              const pts=x=>(x>0?'+':'')+(x*100).toFixed(1)+' pts';
              const list=(c.associations||[]).slice(0,15);
              causes.replaceChildren(el('div',Number(c.outcome_cases||0).toLocaleString()+' of '+Number(c.cases).toLocaleString()+' cases deviate; '+Number(c.features_tested||0)+' case features tested.'+(list.length?'':' None goes with deviating cases in this log.'),'muted'));
              if(list.length)causes.appendChild(table(['Feature','Cases with it','Deviate with','Deviate without','Difference (95% CI)','Holds after correction'],list.map(a=>[a.feature.kind+': '+a.feature.value,Number(a.cases_with_feature).toLocaleString(),pct(a.outcome_rate_with),pct(a.outcome_rate_without),pts(a.risk_difference)+' ['+(a.ci95[0]*100).toFixed(1)+', '+(a.ci95[1]*100).toFixed(1)+']',a.holds_after_bonferroni?'Yes':'No'])));
              causes.appendChild(el('div',c.caveat||c.note||'','muted'));
            }catch(error){causes.replaceChildren(el('div',error.message,'muted'));}
            finally{why.disabled=false;}};}
      }catch(error){status.textContent=error.message;}
      finally{run.disabled=own.disabled=false;align.disabled=!lastNet;}};
    run.onclick=async()=>{const chosen=file.files&&file.files[0];if(!chosen){statusLine.textContent='Choose a .pnml, .ptml or .bpmn file first.';return;}
      if(chosen.size>2*1024*1024){statusLine.textContent='The Petri net file is larger than 2 MB.';return;}
      if(/\.bpmn$/i.test(chosen.name)){
        const epoch=++conversionEpoch;bpmnConversion.replaceChildren();
        try{
          statusLine.textContent='Converting supported BPMN control flow…';
          const selected=bpmnProcess.value;
          const converted=await (await api('/v1/event-logs/bpmn-to-pnml'+(selected?'?process_id='+encodeURIComponent(selected):''),{method:'POST',headers:{'Content-Type':'application/xml'},body:await chosen.arrayBuffer()})).json();
          if(epoch!==conversionEpoch||sectionGeneration!==state.generation||file.files?.[0]!==chosen)return;
          const label=chosen.name+' (BPMN control flow)';
          await replay(converted.pnml,label);
          if(conversionEpoch!==epoch+1||sectionGeneration!==state.generation||lastNet?.body!==converted.pnml||lastNet?.label!==label)return;
          bpmnConversion.append(el('h4','BPMN conversion evidence'),el('div',converted.nodes+' BPMN nodes · '+converted.sequence_flows+' sequence flows · '+Object.keys(converted.parallel_pairs).length+' paired parallel regions · '+(converted.subprocess_boundary_instances||[]).length+' embedded subprocesses · '+Object.keys(converted.call_boundaries||{}).length+' expanded calls · '+(converted.multi_instance_activities||[]).length+' multi-instance activities. '+converted.caveat,'muted'));
          const download=(name,data,mime)=>{
            const url=URL.createObjectURL(new Blob([data],{type:mime}));
            const link=document.createElement('a');link.href=url;link.download=name;document.body.appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
          };
          const pnmlDownload=button('Download converted PNML','secondary');pnmlDownload.onclick=()=>{if(conversionEpoch===epoch+1)download('converted-'+converted.pnml_sha256.slice(0,12)+'.pnml',converted.pnml,'application/xml');};
          const mappingDownload=button('Download BPMN conversion evidence (JSON)','secondary');mappingDownload.onclick=()=>{if(conversionEpoch===epoch+1)download('bpmn-conversion-'+converted.bpmn_sha256.slice(0,12)+'.json',JSON.stringify(converted,null,2),'application/json');};
          bpmnConversion.append(pnmlDownload,mappingDownload);
        }catch(error){if(epoch===conversionEpoch&&sectionGeneration===state.generation)statusLine.textContent=error.message;}
        return;
      }
      // A process tree from PM4Py or ProM is converted to its workflow net first, then replayed as usual.
      if(/\.ptml$/i.test(chosen.name)){
        try{
          statusLine.textContent='Converting the process tree…';
          const converted=await (await api('/v1/event-logs/ptml-to-pnml',{method:'POST',headers:{'Content-Type':'application/xml'},body:await chosen.arrayBuffer()})).json();
          await replay(converted.pnml,chosen.name+' (process tree)');
        }catch(error){statusLine.textContent=error.message;}
        return;
      }
      await replay(await chosen.text(),chosen.name);};
    happy.onclick=async()=>{
      try{statusLine.textContent='Building the most common path…';const response=await api(logPath('variant.pnml',{rank:'1'}));
        const share=/share=([0-9.]+)/.exec(response.headers.get('X-OWG-Path-Cases')||'');
        await replay(await response.text(),'the most common path'+(share?' (followed by '+Math.round(Number(share[1])*1000)/10+'% of cases)':''));}
      catch(error){statusLine.textContent=error.message;}};
    own.onclick=async()=>{
      try{statusLine.textContent='Discovering…';const xml=await (await api(logPath('model-discovery.pnml',{noise:'0'}))).text();await replay(xml,'the discovered net (every path kept)');}
      catch(error){statusLine.textContent=error.message;}};
    return {node:box,replayScored:async(body,label)=>{
      if(run.disabled)throw new Error('Wait for the current Petri net check to finish.');
      statusLine.tabIndex=-1;statusLine.focus();
      await replay(body,label);
    }};
  }

  function temporalProfileSection(inspection){
    const box=section('Temporal profile');box.id='owgTemporal';
    box.appendChild(el('div','For every pair of activities in a case, even far apart, the usual time from the first to the second. Cases whose time is more than the chosen number of standard deviations from the usual one are listed: unusual timings to review, not errors.','muted'));
    const zeta=select('owgTemporalZeta',[['3','3 standard deviations'],['2','2 standard deviations'],['4','4 standard deviations'],['6','6 standard deviations']]);
    const cutoff=input('owgTemporalBaselineCutoff','datetime-local');
    const run=button('Check timings','secondary');run.id='owgTemporalRun';
    const row=el('div',null,'row');row.style.alignItems='end';row.append(field('Flag times beyond',zeta),field('Baseline cutoff (UTC, optional)',cutoff),run);
    const statusLine=el('div',null,'muted');statusLine.id='owgTemporalStatus';statusLine.setAttribute('role','status');statusLine.setAttribute('aria-live','polite');
    const out=el('div');out.id='owgTemporalResults';
    const review=el('div');review.id='owgTemporalCases';
    box.append(row,el('p','Set a UTC cutoff to learn from earlier cases and check later cases. Cases spanning the cutoff are excluded.','muted'),
      statusLine,out,review);
    const generation=state.generation;
    let revision=0,selection=0;
    const reset=()=>{
      ++revision;run.disabled=false;out.replaceChildren();review.replaceChildren();
      statusLine.textContent='Settings changed. Check timings again.';
    };
    zeta.onchange=cutoff.oninput=reset;
    function reviewCases(url,pair){
      const report=revision,chosen=++selection;
      const heading=el('h4',pair?'Timing deviations from '+pair.from+' to '+pair.to:'All cases with unusual timings');heading.tabIndex=-1;
      const direction=select('owgTemporalDirection',[['all','Both directions'],['slower','Slower than usual'],['faster','Faster than usual']]);
      const message=el('div');message.setAttribute('role','status');
      const rows=el('div'),nav=el('div',null,'row');
      const previous=button('Previous page','secondary'),next=button('Next page','secondary');
      nav.append(previous,next);review.replaceChildren(heading,field('Direction',direction),message,rows,nav);heading.focus();
      const cursors=[null];let page=0,more=null,turn=0;
      async function load(index){
        const ticket=++turn;
        const current=()=>generation===state.generation&&report===revision&&chosen===selection&&ticket===turn;
        previous.disabled=next.disabled=true;message.textContent='Loading cases…';rows.replaceChildren();
        try{
          const endpoint=new URL(url,window.location.origin);endpoint.pathname+='/cases';
          const spec={direction:direction.value};
          if(pair){spec.source=pair.from;spec.destination=pair.to;}
          if(cursors[index]!==null)spec.after=cursors[index];
          const result=await (await api(endpoint.pathname+endpoint.search,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(spec)})).json();
          if(!current())return;
          page=index;more=result.next_after;
          const count=(value,label)=>value.toLocaleString()+' '+label+(value===1?'':'s');
          message.textContent=count(result.deviating_cases,'matching case')+' with '+count(result.deviations,'deviation')+'. Showing '+result.cases.length+'.';
          rows.replaceChildren(result.cases.length?table(['Case','Deviations','Strongest pair','Direction','Took','Usual','Evidence'],
            result.cases.map(item=>{
              const open=button('Open case','secondary');open.setAttribute('aria-label','Open case '+item.case_id);
              open.onclick=()=>inspection.open(item.case_id);
              return [item.case_id,item.deviations,item.strongest.from+' → '+item.strongest.to,item.direction,
                duration(item.strongest.seconds),duration(item.strongest.mean_seconds),open];
            })):el('div','No cases match these timings.','muted'));
        }catch(error){if(current())message.textContent=error.message;}
        finally{if(current()){previous.disabled=page===0;next.disabled=more===null;}}
      }
      previous.onclick=()=>load(page-1);next.onclick=()=>{cursors[page+1]=more;load(page+1);};
      direction.onchange=()=>{cursors.length=1;page=0;more=null;load(0);};load(0);
    }
    run.onclick=async()=>{
      const report=++revision;
      const current=()=>generation===state.generation&&report===revision;
      run.disabled=true;statusLine.textContent='Checking…';out.replaceChildren();review.replaceChildren();
      try{
        const query={zeta:zeta.value};
        if(cutoff.value)query.baseline_cutoff=cutoff.value+'Z';
        const url=logPath('temporal-profile',query),r=await getJSON(url);
        if(!current())return;
        const baseline=r.baseline;
        if(baseline){
          out.append(el('h4','Baseline and assessment coverage'),table(
            ['Cutoff (UTC)','Baseline cases','Later cases','Cases spanning cutoff','Later cases with a checked pair','Later pair occurrences without a baseline'],
            [[baseline.cutoff,baseline.baseline_cases,baseline.assessment_cases,baseline.crossing_cases,
              baseline.assessment_cases_with_profile,baseline.assessment_pair_occurrences_without_profile]]
          ));
          const covered=baseline.assessment_cases_with_profile;
          statusLine.textContent=covered?
            r.deviating_cases.toLocaleString()+' of '+covered.toLocaleString()+' later cases with checked pairs have unusual timings.':
            'No later cases have activity pairs with enough varied baseline timings to check.';
        }else{
          if(!r.profile_pairs){statusLine.textContent='No pair of activities occurs often enough, with varying times, to check.';return;}
          statusLine.textContent=r.deviating_cases.toLocaleString()+' of '+r.cases.toLocaleString()+' cases ('+Math.round((r.deviating_case_share||0)*100)+'%) have at least one unusual timing across '+r.profile_pairs+' checked pairs.'+(r.cases_before_filter?' Filtered from '+Number(r.cases_before_filter).toLocaleString()+' cases.':'');
        }
        const pairs=r.pairs.filter(p=>p.deviations).slice(0,15);
        if(pairs.length){out.appendChild(el('h4','Pairs most often outside their usual time'));
          out.appendChild(table(['From','To','Usual time','Allowed range',...(baseline?['Baseline occurrences']:[]),'Outside','Slower','Faster','Evidence'],pairs.map(p=>{
            const inspect=button('Inspect cases','secondary');inspect.setAttribute('aria-label','Inspect timings from '+p.from+' to '+p.to);
            inspect.onclick=()=>reviewCases(url,p);
            return [p.from,p.to,duration(p.mean_seconds),duration(p.allowed_seconds[0])+'–'+duration(p.allowed_seconds[1]),
              ...(baseline?[p.baseline_occurrences]:[]),p.deviations+' of '+p.occurrences,String(p.slower),String(p.faster),inspect];
          })));}
        if(r.top_cases.length){out.appendChild(el('h4','Cases with most unusual timings'));
          const all=button('Browse all deviating cases','secondary');all.onclick=()=>reviewCases(url);
          out.appendChild(all);
          out.appendChild(table(['Case','Unusual pairs','Strongest','Took','Usual'],r.top_cases.map(c=>[c.case_id,String(c.deviations),c.strongest.from+' → '+c.strongest.to+' ('+c.strongest.standard_deviations+' sd)',duration(c.strongest.seconds),duration(c.strongest.mean_seconds)])));}
        out.appendChild(el('div',r.caveat,'muted'));
      }catch(error){if(current())statusLine.textContent=error.message;}
      finally{if(current())run.disabled=false;}};
    return box;
  }
  const sections=Object.freeze({modelChangeSection,modelQualitySection,footprintsSection,petriReplaySection,temporalProfileSection});
  window.owgEventLogConformance={bind};
  window.owgDashboardModules?.publishContract?.('event-log','event-log-conformance-v1',window.owgEventLogConformance);
})();
