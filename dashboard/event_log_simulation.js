/* Optional Event Log simulation workbench. The workspace supplies a bounded
 * host interface; this module owns rendering and requests for simulation only.
 * Loading the script performs no reads or mounts. */
(() => {
  'use strict';
  function create(host) {
    const {state,
      el, field, input, select, show, button,
      duration, pct, api, getJSON, logPath, table,
      section, download, exportButtons, parseWeightedPaths, formatWeightedPaths, simCalendar,
      simPriorities, simBatch, simPool, simArrivals, arrivalText, calendarText,
      validationText, TIME_BASES, ROUTINGS, visitRows, simUncertainty, uncertaintyRows,
      measuredMinutes, serviceModelRows
    } = host;
    function serviceModelReview(models){
      return [el('h4','Activity-time distribution and calibration coverage'),
        el('p','These are recorded gaps, including waiting, not observed processing times. Use the mean gap basis to match the measured moments.','muted'),
        table(['Activity','Distribution','Recorded gaps','Coefficient of variation','Basis / fallback'],serviceModelRows(models))];
    }
  
    function validationBlock(){
      const wrap=el('div');
      const share=select('owgEventLogSimHoldout',[['0.3','Latest 30% of cases'],['0.2','Latest 20% of cases'],['0.4','Latest 40% of cases']]);
      const dist=select('owgEventLogSimHoldoutDistribution',[['exponential','Variable (exponential)'],['fixed','Fixed'],['measured_gamma','Measured gap variability (Gamma)']]);
      const basis=select('owgEventLogSimHoldoutBasis',TIME_BASES);
      const holdoutRouting=select('owgEventLogSimHoldoutRouting',ROUTINGS);
      const run=button('Check against later cases','secondary');run.id='owgEventLogSimValidate';
      const row=el('div',null,'row');row.style.alignItems='end';row.append(field('Hold out',share),field('Activity times',dist),field('Measured time per activity',basis),field('Routing',holdoutRouting),run);
      const out=el('div');out.id='owgEventLogSimValidation';out.setAttribute('role','status');
      wrap.append(el('h4','Does the model reproduce later cases?'),el('div','Calibrate on earlier cases only, simulate, and compare with the cases that started afterwards.','muted'),row,out);
      run.onclick=async()=>{
        run.disabled=true;out.replaceChildren(el('div','Checking…','muted'));
        try{
          const r=await (await api(logPath('simulation/validation'),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({holdout_share:Number(share.value),distribution:dist.value,activity_time_basis:basis.value,routing:holdoutRouting.value})})).json();
          const t=validationText(r);
          out.replaceChildren(el('div',t.cases,'muted'),...[t.routing,t.stopped].filter(Boolean).map(x=>el('div',x,'note')),table(['','Simulated','Later cases','Difference'],t.rows),el('div',t.verdict,'note'),
            ...(r.service_time_models?serviceModelReview(r.service_time_models):[]),
            (()=>{const list=el('ul');list.className='muted';r.assumptions.slice(0,4).forEach(x=>list.appendChild(el('li',x)));return list;})());
        }catch(error){out.replaceChildren(el('div',error.message,'muted'));}
        finally{run.disabled=false;}
      };
      const multi=el('details');multi.append(el('summary','Temporal sensitivity across cutoffs and seeds'));
      const shares=input('owgSimTemporalShares','text'),seeds=input('owgSimTemporalSeeds','text'),tolerance=input('owgSimTemporalTolerance','number');
      const trialCases=input('owgSimTemporalCases','number');trialCases.value='500';trialCases.min='50';trialCases.max='2000';trialCases.step='1';
      shares.value='0.2, 0.3, 0.4';seeds.value='1, 2';tolerance.value='20';tolerance.min='0';tolerance.max='1000';tolerance.step='any';
      const compare=button('Review all specified splits and seeds','secondary'),multiOut=el('div');multiOut.setAttribute('role','status');
      let multiTurn=0;
      const reset=()=>{multiTurn++;multiOut.replaceChildren();compare.disabled=false;};
      for(const c of [shares,seeds,tolerance,trialCases,dist,basis,holdoutRouting])c.addEventListener('input',reset);
      compare.onclick=async()=>{
        const turn=++multiTurn,generation=state.generation;
        const active=()=>turn===multiTurn&&generation===state.generation&&multi.isConnected;
        const parse=x=>x.split(',').map(v=>v.trim()).map(v=>v===''?NaN:Number(v));
        const cuts=parse(shares.value),randomSeeds=parse(seeds.value),max=Number(tolerance.value),count=Number(trialCases.value);
        if(cuts.length<2||cuts.length>4||cuts.some(x=>!Number.isFinite(x)||x<.05||x>.5)||
            randomSeeds.length<1||randomSeeds.length>2||randomSeeds.some(x=>!Number.isInteger(x)||x<0||x>2147483647)||
            !tolerance.value||!Number.isFinite(max)||max<0||max>1000||!Number.isInteger(count)||count<50||count>2000||
            new Set(cuts).size!==cuts.length||new Set(randomSeeds).size!==randomSeeds.length){
          multiOut.replaceChildren(el('p','Choose 2–4 distinct shares, 1–2 distinct integer seeds, 50–2000 simulated cases and an error tolerance between 0 and 1000%.','note'));return;}
        compare.disabled=true;multiOut.replaceChildren(el('p','Checking every specified split and seed…','muted'));
        try{
          const r=await (await api(logPath('simulation/temporal-sensitivity'),{method:'POST',headers:{'Content-Type':'application/json'},
            body:JSON.stringify({holdout_shares:cuts,seeds:randomSeeds,cases:count,distribution:dist.value,activity_time_basis:basis.value,routing:holdoutRouting.value,max_absolute_relative_error:max/100})})).json();
          if(!active())return;
          const percent=v=>v==null?'—':(v*100).toFixed(2)+'%';
          const download=button('Download complete temporal review JSON','secondary');download.onclick=()=>{
            if(!active())return;const url=URL.createObjectURL(new Blob([JSON.stringify(r,null,2)],{type:'application/json'}));
            const a=el('a');a.href=url;a.download='owg-simulation-temporal-review.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
          multiOut.replaceChildren(el('p',r.run_count+' simulations · '+r.distinct_cutoffs+' distinct cutoffs'),
            table(['Metric','Within','Outside','Unresolved','Error range','Status'],Object.entries(r.metric_summary).map(([k,v])=>[k,v.within,v.outside,v.unresolved,percent(v.minimum_relative_error)+' – '+percent(v.maximum_relative_error),v.status.replaceAll('_',' ')])),
            table(['Holdout','Seed','Cutoff','Calibration cases','Held-out cases','Spanning excluded','Median error','P90 error','Mean error','Stopped routes'],
              r.runs.map(x=>[percent(x.holdout_share),x.seed,x.cutoff,x.cases.calibration,x.cases.held_out,x.cases.spanning_cutoff_left_out,
                ...['p50','p90','mean'].map(k=>percent(x.cycle_time_seconds.relative_error[k])),x.routes_stopped_at_path_limit])),
            ...(r.split_sensitivity?[el('h5','Within-split seed sensitivity'),
              table(['Holdout','Metric','Observed elapsed','Simulated minimum','Simulated maximum','Simulated spread','Resolved seeds'],
                r.split_sensitivity.flatMap(s=>Object.entries(s.metrics).map(([metric,m])=>[percent(s.holdout_share),metric,
                  duration(m.observed_seconds),duration(m.simulated_seconds_minimum),duration(m.simulated_seconds_maximum),
                  m.simulated_seconds_spread==null?'—':duration(m.simulated_seconds_spread),m.resolved_seeds+' / '+s.seed_count])))]:[]),
            ...r.interpretation.map(x=>el('p',x,'muted')),download);
        }catch(error){if(active())multiOut.replaceChildren(el('p',error.message,'note'));}
        finally{if(active())compare.disabled=false;}
      };
      multi.append(el('p','Use the same distribution, measured time basis and routing selected above. No best split or seed is selected.','muted'),
        field('Holdout shares, comma separated',shares),field('Seeds, comma separated',seeds),field('Simulated cases per run',trialCases),field('Maximum absolute relative error (%)',tolerance),compare,multiOut);
      wrap.append(multi);
      return wrap;
    }
  
    const SIM_SCENARIO_FORMAT='openworkgraph.simulation-scenario.v1';
    const SIM_REPORT_FORMAT='openworkgraph.simulation-report.v1';
    const SIM_PORTFOLIO_FORMAT='openworkgraph.simulation-portfolio.v1';
    const SIM_PORTFOLIO_REPORT_FORMAT='openworkgraph.simulation-portfolio-report.v1';
    const SIM_PORTFOLIO_INPUT_LIMIT=65536;
  
    function simulationScenarioFile(raw){
      if(raw.length>2*1024*1024)throw Error('Choose JSON of at most 2 MiB.');
      let doc;
      try{doc=JSON.parse(raw);}catch(_){throw Error('Scenario inputs must be valid JSON.');}
      if(doc?.format===SIM_SCENARIO_FORMAT)return {scenario:doc};
      if(doc?.format!==SIM_REPORT_FORMAT)throw Error('Choose an OWG scenario or simulation report.');
      if(doc.submitted_scenario?.format!==SIM_SCENARIO_FORMAT)throw Error('This report has no reusable submitted scenario.');
      const source=[doc.analysis?.log?.name,doc.analysis?.case_notion]
        .filter(v=>typeof v==='string'&&v.trim()).map(v=>v.slice(0,200)).join(' · ');
      return {scenario:doc.submitted_scenario,source:source||'Unknown source'};
    }
  
    const CAPACITY_FORMAT='openworkgraph.simulation-capacity-grid.v1';
    const CAPACITY_REPORT='openworkgraph.simulation-capacity-report.v1';
    const capacityStatus={met_in_all_runs:'Met in every tested run',not_met_in_all_runs:'Known miss in at least one run',
      overloaded:'Overloaded in at least one run',indeterminate:'Not demonstrated — unresolved arrivals'};
    function capacityCSV(report){
      const rows=[['design','arrivals_per_hour','status','seed','post_warmup_arrivals','completed_on_time',
        'completed_late','abandoned','unresolved','target_share_lower','target_share_upper','overloaded',
        'completed_case_p90_seconds_or_paired_change','calibration_and_inputs_sha256']];
      for(const cell of report.cells)for(const r of cell.runs)rows.push([
        cell.design,cell.arrival_rate_per_hour,cell.status,r.seed,r.post_warmup_arrivals,r.completed_on_time,
        r.completed_late,r.abandoned,r.unresolved,r.target_share_lower,r.target_share_upper,r.overloaded,
        r.cycle_time_seconds_completed_only.p90,report.calibration_and_inputs_sha256]);
      for(const comparison of report.paired_comparisons||[])for(const pair of comparison.pairs)rows.push([
        comparison.design,comparison.arrival_rate_per_hour,'paired_change_vs_baseline',pair.seed,'','','','','',
        pair.target_share_change_bounds.lower,pair.target_share_change_bounds.upper,'',
        pair.completed_case_p90_change_seconds,report.calibration_and_inputs_sha256]);
      return rows;
    }
    function capacityPanel(cal, getContext, isCurrent){
      const panel=document.createElement('details');panel.id='owgCapacityPanel';
      const demand=input('owgCapacityDemand','text','0.5, 1, 2');
      const rate=Number(cal.arrivals_per_hour);
      demand.value=rate>0?[rate*.5,rate,rate*1.5,rate*2].map(n=>Number(n.toPrecision(5))).join(', '):'0.5, 1, 2';
      const activity=select('owgCapacityActivity',Object.keys(cal.activities||{}).map(a=>[a,a]));
      const staffing=input('owgCapacityStaffing','text','2, 3');
      const fillStaff=()=>{const n=cal.activities[activity.value]?.resources||1;
        staffing.value=[Math.min(1000,n+1),Math.min(1000,n+2)].filter((v,i,a)=>a.indexOf(v)===i).join(', ');};
      activity.onchange=fillStaff;fillStaff();
      const target=input('owgCapacityTarget','number');target.min='.001';target.max='525600';target.step='any';target.value='240';
      const share=input('owgCapacityShare','number');share.min='1';share.max='100';share.step='any';share.value='90';
      const reps=input('owgCapacityReps','number');reps.min='2';reps.max='8';reps.step='1';reps.value='3';
      const cases=input('owgCapacityCases','number');cases.min='50';cases.max='3000';cases.step='1';cases.value='300';
      const seed=input('owgCapacitySeed','number');seed.min='0';seed.max='2147483640';seed.step='1';seed.value='1';
      const basis=select('owgCapacityBasis',TIME_BASES);
      const dist=select('owgCapacityDist',[['exponential','Variable (exponential)'],['fixed','Fixed']]);
      const decisionEnabled=input('owgCapacityDecisionEnabled','checkbox');
      const currency=input('owgCapacityCurrency','text','SEK');currency.maxLength=3;
      const hourCost=input('owgCapacityHourCost','number');hourCost.min='0';hourCost.max='1000000000';hourCost.step='any';
      const budget=input('owgCapacityBudget','number');budget.min='0';budget.max='1000000000000000';budget.step='any';
      const weights=input('owgCapacityWeights','text','One positive weight per entered demand rate, e.g. 1, 2, 1');
      const thresholds=input('owgCapacityThresholds','text','e.g. 80, 90, 95');
      const decisionControls=el('div',null,'row');decisionControls.style.alignItems='end';decisionControls.hidden=true;
      decisionControls.append(field('Currency code',currency),field('Default cost per resource-hour',hourCost),field('Maximum cost per staffed hour',budget),
        field('Demand weights (same order as demand rates)',weights),field('Service share sensitivity (%)',thresholds));
      decisionEnabled.onchange=()=>{decisionControls.hidden=!decisionEnabled.checked;};
      const prepare=button('Prepare capacity grid','secondary');prepare.id='owgCapacityPrepare';
      const file=input('owgCapacityFile','file');file.accept='.json,application/json';
      const draft=document.createElement('textarea');draft.id='owgCapacityInputs';draft.rows=10;draft.style.width='100%';
      const run=button('Run reviewed capacity grid','secondary');run.id='owgCapacityRun';run.disabled=true;
      const status=el('p',null,'muted');status.setAttribute('role','status');status.setAttribute('aria-live','polite');
      const out=el('div');out.id='owgCapacityResults';
      let latest=null,busy=false,readTurn=0;
      const current=()=>panel.isConnected&&isCurrent();
      const exports=exportButtons('owg-capacity-stress-test',()=>latest,capacityCSV);
      const inputs=button('Download reviewed inputs','secondary');inputs.disabled=true;
      inputs.onclick=()=>{if(latest)download('owg-capacity-inputs.json',JSON.stringify(latest.inputs,null,2),'application/json');};
      const clearResult=()=>{latest=null;out.replaceChildren();exports.enable(false);inputs.disabled=true;};
      const sync=()=>{run.disabled=busy||!draft.value.trim();prepare.disabled=busy;file.disabled=busy;draft.disabled=busy;};
      function numbers(value,what){
        const parts=value.split(',').map(x=>x.trim());
        if(!parts.length||parts.some(x=>!x||!Number.isFinite(Number(x))))throw Error('Enter comma-separated '+what+'.');
        return parts.map(Number);
      }
      prepare.onclick=()=>{
        try{
          const rates=numbers(demand.value,'demand rates'),counts=numbers(staffing.value,'staffing counts');
          if(rates.length<2||rates.length>8||rates.some(x=>x<.001||x>10000)||new Set(rates).size!==rates.length)
            throw Error('Enter 2–8 distinct demand rates between 0.001 and 10000 per hour.');
          if(!activity.value||counts.length<1||counts.length>3||counts.some(x=>!Number.isInteger(x)||x<1||x>1000)||new Set(counts).size!==counts.length)
            throw Error('Enter 1–3 distinct whole staffing counts between 1 and 1000.');
          const caseCount=Number(cases.value),repCount=Number(reps.value),firstSeed=Number(seed.value),
            minutes=Number(target.value),percent=Number(share.value);
          if(!Number.isInteger(caseCount)||caseCount<50||caseCount>3000||!Number.isInteger(repCount)||repCount<2||repCount>8||
            !Number.isInteger(firstSeed)||firstSeed<0||firstSeed>2147483648-repCount+1||
            !(minutes>=.001&&minutes<=525600)||!(percent>=1&&percent<=100))
            throw Error('Review cases, seeds, replications and target bounds.');
          if((counts.length+1)*rates.length>24||(counts.length+1)*rates.length*repCount*caseCount>100000)
            throw Error('Reduce the experiment to at most 24 cells and 100,000 simulated cases.');
          const baseline={cases:caseCount,seed:firstSeed,activity_time_basis:basis.value,distribution:dist.value,...getContext()};
          const designs=counts.map(n=>{
            const overrides=Object.create(null);overrides[activity.value]={resources:n};
            return {label:String(n)+' resources',activities:overrides};
          });
          const packet={format:CAPACITY_FORMAT,baseline,designs,arrival_rates_per_hour:rates,
            replications:repCount,target:{cycle_time_minutes:minutes,minimum_completion_share:percent/100}};
          if(decisionEnabled.checked){
            const w=numbers(weights.value,'demand weights'),t=numbers(thresholds.value,'service-share percentages');
            if(!/^[A-Z]{3}$/.test(currency.value)||[hourCost,budget].some(n=>!n.value||!n.checkValidity())||
              w.length!==rates.length||w.some(x=>x<.000001||x>1e9)||t.length<1||t.length>8||
              t.some(x=>x<1||x>100)||new Set(t).size!==t.length||!t.includes(percent))
              throw Error('Enter currency, explicit costs and budget, one positive weight per rate, and distinct service thresholds including the grid target.');
            packet.decision_review={currency:currency.value,default_resource_hour_cost:Number(hourCost.value),
              maximum_staffed_hour_cost:Number(budget.value),demand_weights:rates.map((r,i)=>({arrival_rate_per_hour:r,weight:w[i]})),
              service_share_thresholds:t.map(v=>v/100),dedicated_hour_costs:{},pool_hour_costs:{}};
          }
          draft.value=JSON.stringify(packet,null,2);
          readTurn++;clearResult();status.textContent='Review the exact inputs below. Nothing has run yet.';sync();
        }catch(error){status.textContent=error.message;}
      };
      draft.oninput=()=>{readTurn++;clearResult();status.textContent='Inputs changed; run again to review results.';sync();};
      file.onchange=async()=>{
        const turn=++readTurn,selected=file.files[0];draft.value='';clearResult();sync();
        if(!selected)return;
        try{
          if(selected.size>2*1024*1024)throw Error('Choose JSON of at most 2 MiB.');
          const doc=JSON.parse(await selected.text());
          if(!current()||turn!==readTurn)return;
          const packet=doc?.format===CAPACITY_REPORT?doc.inputs:doc;
          if(packet?.format!==CAPACITY_FORMAT)throw Error('Choose OWG capacity inputs or a capacity report.');
          draft.value=JSON.stringify(packet,null,2);status.textContent='Loaded for review. Rerunning recalibrates from the selected log.';sync();
        }catch(error){if(current()&&turn===readTurn)status.textContent=error.message;}
      };
      function showDecisionReview(review){
        const section=el('div');
        if(!review)return section;
        const range=b=>pct(b.lower)+' – '+pct(b.upper);
        const money=x=>x===null?'None':x+' '+review.currency;
        const status=s=>s.replaceAll('_',' ');
        section.append(el('h4','Cost-constrained staffing decision review'),
          el('p','Budget: '+money(review.maximum_staffed_hour_cost_decimal)+' per staffed hour. Service gates require every tested rate and seed; weights do not override an individual failed rate.','muted'),
          table(['Design','Staffed resources','Cost / staffed hour','Budget','Every-rate service gate','Worst rate / seed bounds','Worst seed demand mix bounds'],
            review.designs.map(d=>[d.design,d.staffed_resources,money(d.staffed_hour_cost_decimal),d.within_budget?'Within':'Over',status(d.service_status_all_tested_rates),range(d.worst_rate_and_seed_target_bounds),range(d.worst_seed_demand_mix_target_bounds)])),
          el('h4','Declared demand mixture'),table(['Demand / hour','Normalized weight'],review.normalized_demand_weights.map(r=>[r.arrival_rate_per_hour,pct(r.weight)])),
          el('h4','Service threshold sensitivity'),table(['Service threshold','Demonstrated within budget','Minimum qualifying tested cost','Equal minimum cost designs'],review.service_threshold_sensitivity.map(r=>[pct(r.service_share_threshold),r.demonstrated_designs.join(', ')||'None',money(r.minimum_tested_qualifying_staffed_hour_cost_decimal),r.equal_minimum_cost_designs.join(', ')||'None'])),
          el('h4','Robust dominance among tested stable designs'),
          el('p','Not robustly dominated: '+review.not_robustly_dominated_tested_designs.join(', ')+'. Not a staffing recommendation.'),
          ...(review.robust_dominance_witnesses.length?[table(['Dominant','Dominated','Matched rate/seed cells','Minimum service advantage','Cost advantage / hour'],review.robust_dominance_witnesses.map(w=>[w.dominant_design,w.dominated_design,w.matched_rate_seed_cells,pct(w.minimum_service_advantage_lower_bound),money(w.staffed_hour_cost_advantage_decimal)]))]:[el('p','No strict robust dominance established.')]),
          el('h4','Inspect effective cost and demand evidence'));
        const picker=select('owgCapacityDecisionDesign',review.designs.map((d,i)=>[String(i),d.design]));const details=el('div');
        const draw=()=>{const d=review.designs[Number(picker.value)];if(!d)return;
          details.replaceChildren(table(['Resource basis','Exact resource name','Resources','Unit hourly cost','Staffed hourly cost','Rate source'],d.cost_basis.map(r=>[status(r.kind),r.name,r.resources,money(r.unit_hour_cost_decimal),money(r.staffed_hour_cost_decimal),r.explicit_override?'Explicit override':'Declared default'])),
            table(['Demand / hour','Weight','Service gate','Overloaded runs','Worst seed bounds'],d.demand_evidence.map(r=>[r.arrival_rate_per_hour,pct(r.normalized_weight),status(r.service_status),r.overloaded_replications,range(r.worst_seed_target_bounds)])),
            table(['Shared seed','Demand-mix target bounds'],d.demand_mix_by_seed.map(r=>[r.seed,range(r.target_bounds)])));
        };picker.onchange=draw;draw();section.append(field('Exact staffing design',picker),details);
        const notes=el('ul');review.interpretation.forEach(t=>notes.append(el('li',t)));section.append(notes);return section;
      }
      function showReport(report){
        const grid=table(['Design','Demand / hour','Target status','Worst run target share (bounds)','Completed-case p90 range','Overloaded runs'],
          report.cells.map(c=>[
            c.design,c.arrival_rate_per_hour,capacityStatus[c.status]||c.status,
            pct(c.worst_replication_target_share_bounds.lower)+' – '+pct(c.worst_replication_target_share_bounds.upper),
            c.completed_case_p90_seconds_across_replications?
              duration(c.completed_case_p90_seconds_across_replications.min)+' – '+duration(c.completed_case_p90_seconds_across_replications.max):'—',
            c.overloaded_replications+' / '+c.replications]));
        const envelope=table(['Design','Tested rates meeting target','Other tested rates','Highest tested rate meeting target'],
          report.tested_envelope.map(e=>[e.design,e.tested_rates_meeting_target.join(', ')||'None',
            e.tested_rates_not_demonstrated.join(', ')||'None',e.highest_tested_rate_meeting_target??'—']));
        const pp=x=>(x>0?'+':'')+(x*100).toFixed(2)+' pp';
        const signedTime=x=>(x<0?'−':x>0?'+':'')+duration(Math.abs(x));
        const comparisons=table(['Design','Demand / hour','On-time share change bounds vs baseline','Completed-case p90 change range','Comparable cycle runs'],
          (report.paired_comparisons||[]).map(c=>[
            c.design,c.arrival_rate_per_hour,pp(c.target_share_change_bounds_across_tested_seeds.lower)+' – '+
              pp(c.target_share_change_bounds_across_tested_seeds.upper),
            c.completed_case_p90_change_seconds_across_replications?
              signedTime(c.completed_case_p90_change_seconds_across_replications.min)+' – '+
              signedTime(c.completed_case_p90_change_seconds_across_replications.max):'Withheld',
            c.comparable_cycle_replications+' / '+c.replications]));
        const cellSelect=select('owgCapacityCell',report.cells.map((c,i)=>[String(i),c.design+' · '+c.arrival_rate_per_hour+'/h']));
        const details=el('div');
        const draw=()=>{
          const c=report.cells[Number(cellSelect.value)];if(!c)return;
          details.replaceChildren(table(['Seed','Arrivals','On time','Late','Abandoned','Unresolved','Target share bounds','Highest offered loads'],
            c.runs.map(r=>[r.seed,r.post_warmup_arrivals,r.completed_on_time,r.completed_late,r.abandoned,r.unresolved,
              pct(r.target_share_lower)+' – '+pct(r.target_share_upper),r.highest_offered_load_activities.map(a=>
                a.activity+(a.pool?' ('+a.pool+')':'')+': '+pct(a.offered_load)).join(', ')])));
        };
        cellSelect.onchange=draw;draw();
        const assumptions=el('ul');for(const text of report.assumptions||[])assumptions.append(el('li',text));
        out.replaceChildren(el('p','Calibrated once from '+report.log.name+' · '+report.case_notion+
          '. '+Number(report.simulated_cases).toLocaleString()+' simulated cases across '+report.cells.length+' cells.','muted'),
          grid,el('h4','Tested operating envelope'),envelope,
          el('p','No extrapolation to untested demand, staffing recommendation or production capacity guarantee.','note'),
          ...(report.tested_envelope.some(e=>e.nonmonotonic_tested_pattern)?
            [el('p','At least one design passed a higher tested rate but did not pass a lower rate. Inspect individual runs; do not assume monotonic behavior.','note')]:[]),
          el('h4','Paired changes against baseline'),comparisons,
          el('p','Target-share differences are percentage-point bounds across the tested seeds. Cycle-time differences are withheld unless every pair has complete, stable completion populations.','muted'),
          el('h4','Inspect every replication'),field('Design and demand',cellSelect),details,showDecisionReview(report.decision_review),el('h4','Assumptions'),assumptions);
      }
      run.onclick=async()=>{
        if(busy)return;
        let packet;
        try{if(new TextEncoder().encode(draft.value).length>65536)throw Error('Inputs must fit within 64 KiB.');
          packet=JSON.parse(draft.value);if(packet?.format!==CAPACITY_FORMAT)throw Error('Invalid capacity grid format.');
        }catch(error){status.textContent=error.message;return;}
        busy=true;clearResult();sync();status.textContent='Running bounded capacity grid locally…';
        try{
          const report=await(await api(logPath('simulation/capacity-grid'),{method:'POST',
            headers:{'Content-Type':'application/json'},body:JSON.stringify(packet)})).json();
          if(!current())return;
          showReport(report);latest=report;exports.enable(true);inputs.disabled=false;
          status.textContent='Capacity grid complete. Inspect the seed-level evidence before using the model.';
        }catch(error){if(current())status.textContent=error.message;}
        finally{busy=false;if(current())sync();}
      };
      const controls=el('div',null,'row');controls.style.alignItems='end';
      controls.append(field('Demand rates (cases/hour)',demand),field('Activity to vary',activity),
        field('Alternative staffing counts',staffing),field('Cycle target (minutes)',target),
        field('Minimum on-time arrivals (%)',share),field('Replications',reps),field('Cases per run',cases),
        field('First seed',seed),field('Measured time basis',basis),field('Activity-time distribution',dist),prepare);
      panel.append(el('summary','Demand and capacity stress testing'),
        el('p','Test a grid of staffing designs and explicit arrival rates using one calibration. Targets count every post-warm-up arrival. This uses complete-path routing and fixed or exponential activity times.','muted'),
        controls,field('Include cost-constrained decision review',decisionEnabled),decisionControls,
        el('p','Optional cost review uses one currency, a default resource-hour rate and explicit demand weights. Exact dedicated/pool rate overrides can be edited in the reviewed JSON. Prepare the grid again after changing controls.','muted'),
        field('Import capacity inputs or report JSON',file),field('Review or edit exact capacity inputs',draft),
        run,status,exports.node,inputs,out);
      return panel;
    }
  
    function simulationSection(){
      const box=section('What-if simulation');
      box.appendChild(el('div','Simulate cases flowing through the process with the times and staffing you set. Start from values measured in this log, change them, and compare. Results are model outputs under the listed assumptions, not forecasts.','muted'));
      const load=button('Load measured values','secondary');load.id='owgEventLogSimLoad';
      const form=el('div');form.id='owgEventLogSimForm';
      const out=el('div');out.id='owgEventLogSimulationResults';
      const runStatus=el('div',null,'muted');runStatus.setAttribute('role','status');
      const replay=document.createElement('details');replay.id='owgEventLogSimReplay';
      const source=input('owgEventLogSimReplayFile','file');source.accept='.json,application/json';
      const draft=document.createElement('textarea');draft.id='owgEventLogSimReplayInputs';draft.rows=8;draft.style.width='100%';
      const rerun=button('Run reviewed scenario','secondary');rerun.id='owgEventLogSimReplayRun';rerun.disabled=true;
      const ready=el('p',null,'muted');ready.setAttribute('role','status');
      const targetLog=state.logs.find(l=>l.log_id===state.logId);
      const notion=state.caseType;
      replay.append(el('summary','Rerun saved simulation inputs'),
        el('p','Run against '+(targetLog?.name||state.logId)+' · '+(notion||'default case notion')+'. Calibration uses the whole case notion.'),
        field('Scenario or simulation report JSON',source),field('Review or edit scenario JSON',draft),rerun,ready);
      const portfolioReplay=document.createElement('details');
      const portfolioFile=input('owgEventLogSimPortfolioFile','file');portfolioFile.accept='.json,application/json';
      const portfolioDraft=document.createElement('textarea');
      portfolioDraft.id='owgEventLogSimPortfolioDraft';portfolioDraft.rows=8;portfolioDraft.style.width='100%';
      const portfolioRun=button('Run reviewed comparison','secondary');
      portfolioRun.id='owgEventLogSimPortfolioReplayRun';portfolioRun.disabled=true;
      const portfolioReplayStatus=el('p',null,'muted');portfolioReplayStatus.setAttribute('role','status');
      const portfolioReplayResults=el('div');portfolioReplayResults.id='owgEventLogSimPortfolioReplayResults';
      portfolioReplay.append(el('summary','Rerun a saved staffing comparison'),
        el('p','Uses the selected log and case notion to recalibrate the baseline.'),
        field('Staffing comparison JSON',portfolioFile),field('Review or edit comparison JSON',portfolioDraft),
        portfolioRun,portfolioReplayStatus,portfolioReplayResults);
      box.append(load,form,replay,portfolioReplay,runStatus,out,validationBlock());
  
      const generation=state.generation,simulationPath=logPath('simulate');
      const active=()=>generation===state.generation&&box.isConnected;
      let portfolioRead=0,portfolioRunning=false;
      const durationOrMissing=value=>value==null?'—':duration(value);
      async function runPortfolio(packet,result,button,isCurrent){
        if(new TextEncoder().encode(JSON.stringify(packet)).length>SIM_PORTFOLIO_INPUT_LIMIT){
          result.replaceChildren(el('p','Comparison inputs must be at most 64 KiB.','muted'));
          return;
        }
        button.disabled=true;
        result.replaceChildren(el('p','Comparing the alternatives locally…','muted'));
        try{
          const report=await(await api(logPath('simulation/portfolio'),{
            method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(packet)
          })).json();
          if(!active()||!isCurrent())return;
          const metrics=run=>[
            durationOrMissing(run.cycle_time_seconds?.p50),durationOrMissing(run.cycle_time_seconds?.p90),
            run.cases_measured,run.completed_per_day??'—',
            run.longest_wait_activities?.map(item=>item.activity+' ('+durationOrMissing(item.mean_wait_seconds)+')').join(', ')||'—'
          ];
          const entries=[['Calibrated baseline',...metrics(report.baseline),
            report.baseline.unstable?'Overloaded':'Reference']];
          for(const item of report.alternatives){
            const delta=item.cycle_time_change_seconds.p50;
            const status=item.descriptive_cycle_time_comparable&&delta!=null?
              'Median change '+(delta>=0?'+':'−')+duration(Math.abs(delta)):
              'No comparable delta'+(item.reasons_deltas_withheld.length?
                ': '+item.reasons_deltas_withheld.join(', ').replaceAll('_',' '):'');
            entries.push([item.label,...metrics(item.result),status]);
          }
          const saveInputs=buttonForDownload('Download comparison inputs','owg-simulation-portfolio.json',packet);
          const saveReport=buttonForDownload('Download comparison report','owg-simulation-portfolio-report.json',
            {format:SIM_PORTFOLIO_REPORT_FORMAT,submitted_portfolio:packet,comparison:report});
          result.replaceChildren(
            table(['Run','Median cycle time','90th percentile cycle time','Post-warm-up cases completed','Completions per day','Longest mean waits','Comparison status'],entries),
            el('p','Runs with unstable queues or incomplete or abandoned cases have their deltas withheld. No winning option is selected or executed.','muted'),
            ...(report.service_time_models?[
              el('h4','Baseline variability'),...serviceModelReview(report.service_time_models.baseline),
              ...Object.entries(report.service_time_models.alternatives).flatMap(([name,models])=>[
                el('h4',name),...serviceModelReview(models)])
            ]:[]),
            saveInputs,saveReport
          );
        }catch(error){if(active()&&isCurrent())result.replaceChildren(el('p',error.message,'muted'));}
        finally{if(isCurrent())button.disabled=false;}
      }
      function buttonForDownload(label,filename,packet){
        const control=button(label,'secondary');
        control.onclick=()=>download(filename,JSON.stringify(packet,null,2),'application/json');
        return control;
      }
      function syncPortfolioReplay(){
        portfolioFile.disabled=portfolioDraft.disabled=portfolioRunning;
        portfolioRun.disabled=portfolioRunning||!portfolioDraft.value.trim();
      }
      portfolioDraft.oninput=()=>{
        portfolioRead++;portfolioReplayStatus.textContent='';portfolioReplayResults.replaceChildren();syncPortfolioReplay();
      };
      portfolioFile.onchange=async()=>{
        const turn=++portfolioRead,file=portfolioFile.files[0];
        portfolioDraft.value='';portfolioReplayStatus.textContent='';portfolioReplayResults.replaceChildren();syncPortfolioReplay();
        if(!file)return;
        try{
          if(file.size>2*1024*1024)throw Error('Choose a JSON file of at most 2 MiB.');
          const doc=JSON.parse(await file.text());
          if(!active()||turn!==portfolioRead)return;
          const packet=doc?.format===SIM_PORTFOLIO_REPORT_FORMAT?doc.submitted_portfolio:doc;
          if(packet?.format!==SIM_PORTFOLIO_FORMAT)throw Error('Choose an OWG staffing comparison or comparison report.');
          portfolioDraft.value=JSON.stringify(packet,null,2);
          const sourceName=doc.format===SIM_PORTFOLIO_REPORT_FORMAT?doc.comparison?.log?.name:null;
          portfolioReplayStatus.textContent=typeof sourceName==='string'?
            'Loaded comparison inputs from '+sourceName.slice(0,200)+'. Review them before running.':
            'Review the loaded comparison inputs before running.';
          syncPortfolioReplay();
        }catch(error){if(active()&&turn===portfolioRead)portfolioReplayStatus.textContent=error instanceof SyntaxError?
          'Comparison inputs must be valid JSON.':error.message;}
      };
      portfolioRun.onclick=async()=>{
        let packet;
        try{packet=JSON.parse(portfolioDraft.value);}
        catch(_){portfolioReplayStatus.textContent='Comparison inputs must be valid JSON.';return;}
        portfolioReplayStatus.textContent='';
        portfolioRunning=true;syncPortfolioReplay();
        try{await runPortfolio(packet,portfolioReplayResults,portfolioRun,()=>portfolioReplayResults.isConnected);}
        finally{portfolioRunning=false;syncPortfolioReplay();}
      };
      let reading=0,working=false,formRun=null;
      function syncRun(){
        if(formRun)formRun.disabled=working;
        source.disabled=draft.disabled=working;
        rerun.disabled=working||!draft.value.trim();
      }
      source.onchange=async()=>{
        const turn=++reading,file=source.files[0];
        draft.value='';ready.textContent='';syncRun();
        if(!file)return;
        try{
          if(file.size>2*1024*1024)throw Error('Choose a JSON file of at most 2 MiB.');
          const decoded=simulationScenarioFile(await file.text());
          if(!active()||turn!==reading)return;
          draft.value=JSON.stringify(decoded.scenario,null,2);
          ready.textContent=decoded.source?'Saved report · '+decoded.source+'. Review its submitted inputs before running.':
            'Scenario loaded. Review its inputs before running.';
        }catch(error){if(active()&&turn===reading)ready.textContent=error.message;}
        finally{if(active()&&turn===reading)syncRun();}
      };
      draft.oninput=()=>{reading++;ready.textContent='';source.value='';syncRun();};
      rerun.onclick=async()=>{
        try{await runScenario(simulationScenarioFile(draft.value).scenario);}
        catch(error){if(active()){out.replaceChildren();runStatus.textContent=error.message;}}
      };
      async function runScenario(scenario){
        if(!active()||working)return;
        const body=JSON.stringify(scenario);
        if(new TextEncoder().encode(body).length>65536)throw Error('Scenario JSON must fit within 64 KiB.');
        working=true;syncRun();out.replaceChildren();runStatus.textContent='Simulating…';
        try{
          const r=await (await api(simulationPath,{method:'POST',headers:{'Content-Type':'application/json'},body})).json();
          if(active()){renderSimulation(scenario,r);runStatus.textContent='Simulation results ready.';}
        }finally{if(active()){working=false;syncRun();}}
      }
      function renderSimulation(scenario,r){
        const line=(name,x)=>{const c=x.cycle_time_seconds||{};return [name,duration(c.p50),duration(c.p90),duration(c.mean),x.completed_per_day===null?'—':Number(x.completed_per_day).toFixed(1)];};
        const change=r.median_cycle_time_change_seconds;
        const report={format:SIM_REPORT_FORMAT,generated_at:new Date().toISOString(),
          interpretation:'Modelled outcomes under stated assumptions; not measured savings or execution approval.',
          submitted_scenario:scenario,analysis:r};
        const exports=exportButtons('owgEventLogSimulation',()=>report,()=>{
          const data=[['section','run','metric','value','unit']];
          for(const [name,result] of [['baseline',r.baseline],['scenario',r.result]]){
            for(const metric of ['p50','p90','mean'])data.push(['cycle_time',name,metric,result.cycle_time_seconds?.[metric],'seconds']);
            data.push(['throughput',name,'completed_per_day',result.completed_per_day,'cases/day']);
            data.push(['stability',name,'unstable',Boolean(result.unstable),'boolean']);
            for(const activity of result.activities||[])for(const metric of ['resources','minutes','utilization','mean_wait_seconds','p90_wait_seconds'])
              data.push(['activity',name,activity.activity+' / '+metric,activity[metric],metric==='minutes'?'minutes':metric.endsWith('_seconds')?'seconds':metric==='utilization'?'fraction':'resources']);
          }
          if(r.baseline_service_time_models){
            const models=[['baseline',r.baseline_service_time_models],
              ['scenario',Object.fromEntries(Object.entries(r.scenario.activities).map(([a,p])=>[a,p.service_time_model]))]];
            for(const [name,items] of models)for(const [activity,m] of Object.entries(items)){
              for(const key of ['model','observed_gaps','coefficient_of_variation','reason'])
                data.push(['service_time_model',name,activity+' / '+key,m[key]??'',key==='observed_gaps'?'gaps':'']);
            }
          }
          for(const assumption of r.assumptions||[])data.push(['assumption','both',assumption,'','']);
          data.push(['interpretation','both',report.interpretation,'','']);
          return data;
        });
        exports.enable(true);
        const saveInputs=button('Download scenario inputs','secondary');saveInputs.id='owgEventLogSimDownloadInputs';
        saveInputs.onclick=()=>download('owg-simulation-scenario.json',JSON.stringify(scenario,null,2),'application/json');
        exports.node.append(saveInputs);
        out.replaceChildren(
          exports.node,
          el('p','Calibrated against '+r.log.name+' · '+r.case_notion+' using '+r.calibration.calibrated_cases+' complete cases.','muted'),
          el('div','Downloads include activity labels, log metadata, declared schedules and model assumptions. Review them before sharing. JSON contains the complete run; CSV summarizes metrics in their stated units.','muted'),
          ...(r.result.unstable?[el('div','Warning: at least one activity has more work arriving than its resources can handle, so its queue keeps growing. Times below depend on how many cases you simulate.','note')]:[]),
          table(['Run','Median cycle time','90th percentile','Mean','Completed per day'],[line('Simulated baseline',r.baseline),line(r.scenario.label||'Scenario',r.result)]),
          el('div',change===null?'':'Median cycle time change: '+(change>=0?'+':'−')+duration(Math.abs(change))+'.','muted'),
          ...(r.baseline_service_time_models?[
            el('h4','Baseline variability'),...serviceModelReview(r.baseline_service_time_models),
            el('h4','Scenario variability'),...serviceModelReview(Object.fromEntries(Object.entries(r.scenario.activities).map(([a,p])=>[a,p.service_time_model])))
          ]:[]),
          ...(r.result.visits_per_case?[el('h4','Visits per case (step-by-step routing)'),
            table(['Activity','Baseline','Scenario','Change'],visitRows(r.baseline,r.result)),
            ...(r.result.routes_cut_at_path_limit||r.baseline.routes_cut_at_path_limit?[el('div',(r.result.routes_cut_at_path_limit+r.baseline.routes_cut_at_path_limit)+' simulated cases reached the path-length limit and were stopped there.','note')]:[])]:[]),
          ...(r.uncertainty?[(()=>{const box=el('div');box.id='owgEventLogSimUncertainty';
            box.append(el('h4','Uncertainty from routing and arrivals ('+r.uncertainty.replications+' replications, 95% range)'),
              table(['Run','Median cycle time','90th percentile'],uncertaintyRows(r.uncertainty)),
              table(['Measured path','Cases','Share drawn (95% range)'],r.uncertainty.measured_routing.map(p=>[p.activities.join(' → '),Number(p.observed_cases).toLocaleString(),pct(p.drawn.median)+' ('+pct(p.drawn.low)+' – '+pct(p.drawn.high)+')'])),
              ...((r.uncertainty.measured_activity_minutes||[]).length?[table(['Measured activity','Gaps measured','Minutes drawn (95% range)'],r.uncertainty.measured_activity_minutes.map(a=>[a.activity,Number(a.observed_gaps).toLocaleString(),a.drawn.median.toFixed(1)+' ('+a.drawn.low.toFixed(1)+' – '+a.drawn.high.toFixed(1)+')']))]:[]),
              el('div','The scenario median is faster in '+r.uncertainty.replications_where_scenario_median_is_faster+' of '+r.uncertainty.replications+' replications. Values you entered stay fixed.','muted'));return box;})()]:[]),
          ...(r.scenario.arrival_pattern?[el('div','Arrivals: '+arrivalText(r.scenario.arrival_pattern)+'. The arrival rate you set stays the long-run average.','muted')]:[]),
          ...(r.baseline_calendar||r.scenario.calendar?[el('div','Working time: baseline '+calendarText(r.baseline_calendar)+'; scenario '+calendarText(r.scenario.calendar)+'. Utilization is measured against working time.','muted')]:[]),
          table(['Activity','Resources','Minutes','Utilization','Mean wait','90th percentile wait'],r.result.activities.map(a=>[a.activity+(a.pool?' ('+a.pool+')':''),a.resources,a.minutes,pct(a.utilization),duration(a.mean_wait_seconds),duration(a.p90_wait_seconds)])),
          ...(r.result.activities.some(a=>a.batch)?[table(['Batched activity','Cases per batch','Longest wait','Batches run','Average batch','Mean wait','Still waiting'],r.result.activities.filter(a=>a.batch).map(a=>[a.activity,a.batch.size,a.batch.max_wait_minutes?duration(a.batch.max_wait_minutes*60):'no limit',Number(a.batch.batches).toLocaleString(),a.batch.mean_batch_size===null?'—':Number(a.batch.mean_batch_size).toFixed(1),duration(a.mean_wait_seconds),a.batch.waiting_in_unfilled_batch]))]:[]),
          ...(r.result.priority_classes?[table(['Priority class','Share','Rank','Median cycle time','90th percentile','Mean wait per step'],r.result.priority_classes.map(c=>[c.name,pct(c.share),c.rank,duration(c.cycle_time_seconds.p50),duration(c.cycle_time_seconds.p90),duration(c.mean_wait_seconds_per_step)]))]:[]),
          ...(r.result.pools?[table(['Shared pool','People','Activities','Utilization','Mean wait','90th percentile wait'],r.result.pools.map(p=>[p.pool,p.resources,p.activities.join(', '),pct(p.utilization),duration(p.mean_wait_seconds),duration(p.p90_wait_seconds)]))]:[]),
          (()=>{const list=el('ul');list.className='muted';r.assumptions.forEach(x=>list.appendChild(el('li',x)));return list;})());
      }
      load.onclick=async()=>{
        try{
          const cal=await getJSON(logPath('simulation/calibration'));
          if(!active())return;
          const coverage='Calibrated '+cal.calibrated_cases+' of '+cal.observed_cases+' complete cases ('+pct(cal.paths_cover_cases_share)+'). Omitted cases: '+
            Object.entries(cal.excluded_case_reasons||{}).map(([reason,n])=>reason.replace(/_/g,' ')+': '+n).join(', ')+'. Arrivals and activity parameters use the selected complete cases only.';
          if(!cal.paths?.length){form.replaceChildren(el('div',coverage+' No complete paths fit the simulation limits.','muted'));return;}
          const arrivals=input('owgEventLogSimArrivals','number');arrivals.min='0';arrivals.step='any';arrivals.value=cal.arrivals_per_hour===null?'':String(cal.arrivals_per_hour);
          const cases=input('owgEventLogSimCases','number');cases.min='10';cases.max='20000';cases.value='2000';
          const dist=select('owgEventLogSimDistribution',[['exponential','Variable (exponential)'],['fixed','Fixed'],['measured_gamma','Measured gap variability (Gamma)']]);
          const label=input('owgEventLogSimLabel','text','e.g. Two reviewers');label.maxLength=80;
          const top=el('div',null,'row');top.style.alignItems='end';
          const timeBasis=select('owgEventLogSimTimeBasis',TIME_BASES);
          const spread=input('owgEventLogSimReplications','number','Off');spread.min='0';spread.max='50';spread.step='1';
          top.append(field('Scenario name',label),field('Cases arriving per hour',arrivals),field('Activity times',dist),field('Measured time per activity',timeBasis),field('Cases to simulate',cases),field('Uncertainty replications (2–50)',spread));
          const dayChoices=[['weekdays','Monday to Friday'],['weekdays_sat','Monday to Saturday'],['every_day','Every day']];
          const days=select('owgEventLogSimDays',[['','Around the clock'],...dayChoices]);
          const scenarioDays=select('owgEventLogSimScenarioDays',[['','Same as the baseline'],...dayChoices]);
          const from=input('owgEventLogSimFrom','time');from.value='09:00';const to=input('owgEventLogSimTo','time');to.value='17:00';
          const zone=input('owgEventLogSimTimezone','text','Europe/Berlin');zone.maxLength=64;
          try{zone.value=Intl.DateTimeFormat().resolvedOptions().timeZone||'';}catch(_){}
          const holidays=input('owgEventLogSimHolidays','text','2025-12-25, 2025-12-26');
          const calRow=el('div',null,'row');calRow.style.alignItems='end';
          const calFields={from:field('Working from',from),to:field('Until',to),zone:field('Time zone',zone),holidays:field('Holidays (dates)',holidays),scenario:field('Scenario working days',scenarioDays)};
          const syncCal=()=>Object.values(calFields).forEach(f=>show(f,!!days.value));days.onchange=syncCal;syncCal();
          calRow.append(field('Working days (both runs)',days),...Object.values(calFields));
          // How cases arrive over the week, for both runs: steady, measured from this log, or weights you enter.
          const arrivalMode=select('owgEventLogSimArrivalMode',[['','Steady around the clock'],['from_log','Measured from this log (hour of week)'],['weights','Weights I enter']]);
          const hourly=input('owgEventLogSimHourly','text','24 numbers, midnight first, e.g. 0 0 0 0 0 0 0 0 0 1 1 1 1 1 1 1 1 0 0 0 0 0 0 0');
          const daily=input('owgEventLogSimDaily','text','7 numbers, Monday first, e.g. 1 1 1 1 1 0 0');
          const arrivalFields=[field('Hourly arrival weights',hourly),field('Daily arrival weights',daily)];
          const zoneField=calFields.zone;
          const syncArrivals=()=>{arrivalFields.forEach(f=>show(f,arrivalMode.value==='weights'));show(zoneField,!!days.value||!!arrivalMode.value);};
          arrivalMode.onchange=syncArrivals;days.addEventListener('change',syncArrivals);syncArrivals();
          const arrivalRow=el('div',null,'row');arrivalRow.style.alignItems='end';
          arrivalRow.append(field('How cases arrive (both runs)',arrivalMode),...arrivalFields);
          const paths=document.createElement('textarea');paths.id='owgEventLogSimPaths';paths.rows=4;paths.style.width='100%';paths.value=formatWeightedPaths(cal.paths||[]);
          const measuredRouting=paths.value,measuredArrivals=arrivals.value;
          const rows=[];
          const body=el('tbody');
          const addRow=(name,p)=>{
            const i=rows.length;
            const minutes=input('owgEventLogSimMinutes'+i,'number');minutes.min='0';minutes.step='any';minutes.value=String(p.minutes);minutes.setAttribute('aria-label','Minutes for '+name);
            const people=input('owgEventLogSimResources'+i,'number');people.min='1';people.step='1';people.value=String(p.resources);people.setAttribute('aria-label','Resources for '+name);
            rows.push({name,minutes,people,measured:cal.activities&&cal.activities[name]});
            const tr=el('tr');const a=el('td'),b=el('td');a.appendChild(minutes);b.appendChild(people);tr.append(el('td',name),a,b);body.appendChild(tr);
          };
          Object.entries(cal.activities||{}).forEach(([name,p])=>addRow(name,p));
          // Switching the basis refills the measured minutes; activities added by hand keep what was typed.
          timeBasis.onchange=()=>rows.forEach(r=>{if(r.measured)r.minutes.value=String(measuredMinutes(r.measured,timeBasis.value));});
          const wrap=el('div',null,'table-wrap');wrap.tabIndex=0;wrap.setAttribute('role','region');wrap.setAttribute('aria-label','Table: activity minutes and resources');const t=el('table');const head=el('thead');const hr=el('tr');['Activity','Minutes per case','Resources'].forEach(h=>hr.appendChild(el('th',h)));head.appendChild(hr);
          t.append(head,body);wrap.appendChild(t);
          const newName=input('owgEventLogSimNewName','text','New activity');newName.maxLength=200;
          const add=button('Add activity','secondary');add.id='owgEventLogSimAdd';
          add.onclick=()=>{const name=newName.value.trim();if(!name||rows.some(r=>r.name===name))return;addRow(name,{minutes:0,resources:1});newName.value='';};
          const addRowNode=el('div',null,'row');addRowNode.style.alignItems='end';addRowNode.append(field('Activity not in the log',newName),add);
          // One shared pool for the scenario: the chosen activities draw on one team through one queue.
          const poolName=input('owgEventLogSimPoolName','text','e.g. Review team');poolName.maxLength=80;
          const poolSize=input('owgEventLogSimPoolResources','number');poolSize.min='1';poolSize.step='1';poolSize.value='2';
          const poolActivities=select('owgEventLogSimPoolActivities',Object.keys(cal.activities||{}).map(a=>[a,a]));poolActivities.multiple=true;poolActivities.size=3;
          const poolRow=el('div',null,'row');poolRow.style.alignItems='end';
          const priorityText=input('owgEventLogSimPriorities','text','e.g. urgent 30% 0, standard 70% 1');priorityText.maxLength=300;
          const batchActivity=select('owgEventLogSimBatchActivity',[['','No batching'],...Object.keys(cal.activities||{}).map(a=>[a,a])]);
          const batchSize=input('owgEventLogSimBatchSize','number');batchSize.min='2';batchSize.step='1';batchSize.value='10';
          const batchWait=input('owgEventLogSimBatchWait','number');batchWait.min='0';batchWait.step='any';batchWait.placeholder='no limit';
          poolRow.append(field('Shared pool in the scenario (optional)',poolName),field('People in the pool',poolSize),field('Activities the pool does',poolActivities),field('Priority classes in the scenario (optional; rank 0 is served first)',priorityText),
            field('Batch an activity in the scenario',batchActivity),field('Cases per batch',batchSize),field('Longest wait for a batch (hours)',batchWait));
          const run=button('Run simulation','secondary');run.id='owgEventLogSimRun';
          const routeKind=select('owgEventLogSimRouting',ROUTINGS);
          const pathsField=field('Routing: weighted lines or JSON for exact labels and weights',paths);
          // Step-by-step routing can also depend on the previous activity or on a case attribute (#370 R14).
          const routeContext=select('owgEventLogSimRoutingContext',[['current','The current activity only'],['history','The previous and current activity'],['attribute','A case attribute']]);
          const routeAttribute=input('owgEventLogSimRoutingAttribute','text','e.g. priority');routeAttribute.maxLength=64;
          const contextField=field('The next step depends on',routeContext),attributeField=field('Case attribute',routeAttribute);
          const showContext=()=>{const steps=routeKind.value==='transitions';show(contextField,steps);show(attributeField,steps&&routeContext.value==='attribute');};
          routeContext.onchange=showContext;
          routeKind.onchange=()=>{show(pathsField,routeKind.value==='paths');showContext();};showContext();
          form.replaceChildren(top,calRow,arrivalRow,field('How cases move between activities',routeKind),contextField,attributeField,pathsField,wrap,addRowNode,poolRow,
            el('div','Measured times are median gaps before each activity and include waiting. '+coverage,'muted'),run);
  
          // Compare 2–4 reviewed staffing proposals against ONE static calibration.
          // This small visual entry point changes one mapped activity's staffing
          // per alternative; the API also supports multi-activity configurations.
          const portfolioPanel=el('div');portfolioPanel.id='owgEventLogSimPortfolio';
          const portfolioChoices=el('div');
          const portfolioCases=input('owgEventLogSimPortfolioCases','number');
          portfolioCases.min='10';portfolioCases.max='5000';portfolioCases.step='1';portfolioCases.value='400';
          const portfolioRows=[];
          function addPortfolioChoice(){
            if(portfolioRows.length>=4)return;
            const n=portfolioRows.length+1;
            const title=input('owgEventLogSimPortfolioName'+n,'text');
            title.value='Alternative '+n;title.maxLength=80;
            const activity=select('owgEventLogSimPortfolioActivity'+n,
              Object.keys(cal.activities||{}).map(value=>[value,value]));
            const staff=input('owgEventLogSimPortfolioStaff'+n,'number');
            staff.min='1';staff.max='1000';staff.step='1';
            const original=cal.activities[activity.value]?.resources||1;
            staff.value=String(Math.min(1000,original+(n-1)));
            activity.onchange=()=>{staff.value=String(cal.activities[activity.value]?.resources||1);};
            const row=el('div',null,'row');row.style.alignItems='end';
            row.append(field('Alternative name',title),field('Measured activity',activity),
              field('People assigned',staff));
            portfolioChoices.append(row);
            portfolioRows.push({title,activity,staff});
          }
          addPortfolioChoice();addPortfolioChoice();
          const addPortfolio=button('Add staffing alternative','secondary');
          addPortfolio.id='owgEventLogSimPortfolioAdd';
          addPortfolio.onclick=()=>{addPortfolioChoice();addPortfolio.disabled=portfolioRows.length>=4;};
          const comparePortfolio=button('Compare staffing alternatives','secondary');
          comparePortfolio.id='owgEventLogSimPortfolioRun';
          const portfolioResult=el('div');portfolioResult.id='owgEventLogSimPortfolioResults';
          portfolioResult.setAttribute('role','status');portfolioResult.setAttribute('aria-live','polite');
          const compareToolbar=el('div',null,'row');
          compareToolbar.style.alignItems='end';
          compareToolbar.append(field('Cases per simulated run',portfolioCases),addPortfolio,comparePortfolio);
          portfolioPanel.append(el('h4','Compare several staffing alternatives'),
            el('p','Select two to four candidate staffing levels. The same observed paths, input calibration, random seed and sample count are used across every run. This is hypothetical process modeling, not a staffing recommendation, forecast or employee performance score.','muted'),
            portfolioChoices,compareToolbar,portfolioResult);
          form.append(portfolioPanel);
          form.append(capacityPanel(cal,()=>days.value?{calendar:simCalendar({days:days.value,from:from.value,to:to.value,timezone:zone.value,holidays:holidays.value})}:{},active));
          comparePortfolio.onclick=async()=>{
            try{
              const caseCount=Number(portfolioCases.value);
              if(!Number.isInteger(caseCount)||caseCount<10||caseCount>5000)
                throw new Error('Choose 10–5000 cases for the portfolio.');
              const choices=portfolioRows.map(item=>{
                const name=item.title.value.trim(),activity=item.activity.value,
                  staff=Number(item.staff.value);
                if(!name||name.length>80||!activity||!Number.isInteger(staff)||staff<1||staff>1000)
                  throw new Error('Review each alternative name, activity and staffing level.');
                // Object.create(null) prevents activity names like __proto__
                // from changing any object's prototype during construction.
                const overrides=Object.create(null);overrides[activity]={resources:staff};
                return {label:name,activities:overrides};
              });
              if(new Set(choices.map(x=>x.label)).size!==choices.length)
                throw new Error('Give every alternative a distinct name.');
              const baseline={cases:caseCount,seed:1,activity_time_basis:timeBasis.value};
              if(dist.value==='measured_gamma')baseline.distribution=dist.value;
              if(arrivals.value!=='')baseline.arrivals_per_hour=Number(arrivals.value);
              if(days.value)baseline.calendar=simCalendar({
                days:days.value,from:from.value,to:to.value,
                timezone:zone.value,holidays:holidays.value});
              const packet={format:SIM_PORTFOLIO_FORMAT,baseline,alternatives:choices};
              await runPortfolio(packet,portfolioResult,comparePortfolio,()=>portfolioResult.isConnected);
            }catch(error){portfolioResult.replaceChildren(el('p',error.message,'muted'));}
          };
          formRun=run;syncRun();
          run.onclick=async()=>{
            try{
              const activities=Object.create(null);
              for(const r of rows){const m=Number(r.minutes.value),n=Number(r.people.value);if(!(m>=0)||!(n>=1)||!Number.isInteger(n))throw new Error('Check the minutes and resources for '+r.name+'.');activities[r.name]={minutes:m,resources:n};}
              const scenario={format:SIM_SCENARIO_FORMAT,label:label.value.trim(),paths:parseWeightedPaths(paths.value),activities,distribution:dist.value,cases:Math.round(Number(cases.value)||2000),activity_time_basis:timeBasis.value};
              if(arrivals.value!=='')scenario.arrivals_per_hour=Number(arrivals.value);
              if(routeKind.value==='transitions'){scenario.routing='transitions';delete scenario.paths;
                if(routeContext.value==='history')scenario.routing_context='history';
                else if(routeContext.value==='attribute'){const name=routeAttribute.value.trim();if(!name)throw new Error('Enter the case attribute that routing depends on.');scenario.routing_context='attribute:'+name;}}
              const pool=simPool({name:poolName.value,resources:poolSize.value,activities:[...poolActivities.selectedOptions].map(o=>o.value)});
              if(pool)scenario.pools=pool;
              const batched=simBatch({activity:batchActivity.value,size:batchSize.value,maxWaitHours:batchWait.value});
              if(batched)activities[batched.activity]={...activities[batched.activity],batch:batched.batch};
              const classes=simPriorities(priorityText.value);
              if(classes)scenario.priorities=classes;
              const calValues={days:days.value,from:from.value,to:to.value,timezone:zone.value,holidays:holidays.value};
              const calendar=simCalendar(calValues);
              const pattern=simArrivals({mode:arrivalMode.value,timezone:zone.value,hourly:hourly.value,daily:daily.value});
              if(pattern)scenario.arrival_pattern=pattern;
              if(calendar){scenario.calendar=calendar;if(scenarioDays.value&&scenarioDays.value!==days.value)scenario.scenario_calendar=simCalendar({...calValues,days:scenarioDays.value});}
              const uncertainty=simUncertainty(spread.value);
              if(uncertainty){
                if(dist.value==='measured_gamma')throw Error('Turn off uncertainty replications for measured gap variability.');
                scenario.uncertainty=uncertainty;
                // Values still as measured are left to the server, which draws them from what the log supports.
                if(paths.value===measuredRouting)delete scenario.paths;
                if(arrivals.value===measuredArrivals)delete scenario.arrivals_per_hour;
                for(const r of rows){
                  if(!r.measured||r.minutes.value!==String(measuredMinutes(r.measured,timeBasis.value)))continue;
                  if(Number(r.people.value)===r.measured.resources)delete activities[r.name];else delete activities[r.name].minutes;
                }
              }
              await runScenario(scenario);
            }catch(error){if(active()){out.replaceChildren();runStatus.textContent=error.message;}}
          };
        }catch(error){if(active())form.replaceChildren(el('div',error.message,'muted'));}
      };
      return box;
    }
    return simulationSection();
  }
  window.owgEventLogSimulation = Object.freeze({create});
})();
