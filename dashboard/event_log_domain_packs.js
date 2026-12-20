/* Event-log domain packs: install, map, benchmark and review reference
 * process packs (deadlines, portfolio, overlap and priorities).
 * Split from event_log_workspace.js without behavior change. The workspace
 * binds its shared helpers through the versioned event-log-domain-packs-v1
 * contract; this file has no other access to workspace state. */
(function(){
  'use strict';
  // Workspace helpers, bound by the event-log workspace before rendering.
  let packReportRows,el,table,button,field,state,select,setOptions,getJSON,api,input,download,exportButtons,pct,toCSV,section,duration;
  const KIT=["packReportRows","el","table","button","field","state","select","setOptions","getJSON","api","input","download","exportButtons","pct","toCSV","section","duration"];
  function bind(kit){
    const missing=KIT.filter(name=>!kit||kit[name]===undefined);
    if(missing.length)throw new Error('Event-log workspace helpers missing: '+missing.join(', '));
    ({packReportRows,el,table,button,field,state,select,setOptions,getJSON,api,input,download,exportButtons,pct,toCSV,section,duration}=kit);
    return sections;
  }
  function packMapping(roles,values){
    const out={object_types:{},activities:{}};
    for(const kind of ['object_types','activities'])for(const r of roles[kind]){const v=values[kind][r.role];if(v)out[kind][r.role]=v;}
    return out;
  }
  // A starting guess: the installed mapping, else a log name equal to the role's label (ignoring case).
  function packGuess(role,names,installed){
    if(installed&&names.includes(installed))return installed;
    return names.find(n=>n.trim().toLowerCase()===role.label.toLowerCase())||'';
  }
  // Plain rows for a domain pack report.

  function domainPackBenchmarkPanel(valid,logId){
    const panel=document.createElement('details');panel.id='owgDomainBenchmark';
    const other=select('owgDomainBenchmarkOther',[['','Choose comparison log'],...state.logs.filter(l=>l.log_id!==logId).map(l=>[l.log_id,l.name])]);
    const pack=select('owgDomainBenchmarkPack',[['','Load installed packs first']]);
    const load=button('Load installed packs','secondary'),preview=button('Review comparison basis','secondary'),run=button('Compare reviewed installations');
    load.id='owgDomainBenchmarkLoad';preview.id='owgDomainBenchmarkPreview';run.id='owgDomainBenchmarkRun';
    const status=el('p',null,'muted');status.setAttribute('role','status');
    const basis=el('div'),out=el('div');let revision=0,pin=null,report=null;
    const active=t=>valid()&&panel.isConnected&&t===revision;
    const pctOr=x=>x==null?'—':pct(x);
    const num=x=>x==null?'—':Number(x).toLocaleString(undefined,{maximumFractionDigits:2});
    const delta=x=>x==null?'—':(x>0?'+':'')+num(x);
    const pp=x=>x==null?'—':(x>0?'+':'')+num(100*x)+' pp';
    const endpoint=suffix=>'/v1/event-logs/'+encodeURIComponent(logId)+'/domain-packs/'+encodeURIComponent(pack.value)+'/benchmark'+suffix;
    const post=async(suffix,body)=>(await api(endpoint(suffix),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})).json();
    const label=r=>{
      const d=r.canonical_definition;const x=d.rule||d;
      return d.metric?d.metric.name:[x.template,x.a||x.activity||x.object_type,x.b||x.related_type].filter(Boolean).join(' · ');
    };
    const downloads=exportButtons('owg-domain-benchmark',()=>report,r=>[
      ['Section','Definition','Comparable','Baseline cases/units','Comparison cases/units','Baseline median/rate','Comparison median/rate','Difference','Baseline unknown','Comparison unknown','Reason','Report digest'],
      ...[['metric',r.metrics],['case rule',r.case_rules],['object rule',r.object_rules]].flatMap(([kind,rows])=>rows.map(row=>{
        const a=row.baseline,b=row.comparison,c=row.changes;
        return [kind,label(row),row.comparable,a?.cases??a?.units,b?.cases??b?.units,
          kind==='metric'?a?.median:a?.violation_rate,kind==='metric'?b?.median:b?.violation_rate,
          kind==='metric'?c?.median:c?.violation_rate_change,a?.unknown_cases,b?.unknown_cases,row.not_comparable_reason,r.report_sha256];
      }))]);
    function clear(){++revision;pin=null;report=null;basis.replaceChildren();out.replaceChildren();run.disabled=true;downloads.enable(false);preview.disabled=!other.value||!pack.value;}
    other.onchange=pack.onchange=()=>{clear();status.textContent='Selection changed; review both installations.';};
    load.onclick=async()=>{
      clear();const t=revision;load.disabled=true;status.textContent='Loading baseline installations…';
      try{
        const result=await getJSON('/v1/event-logs/'+encodeURIComponent(logId)+'/domain-packs');
        if(!active(t))return;
        setOptions(pack,[['','Choose installed pack'],...result.installs.map(i=>[i.pack_id,i.pack_id+' · '+i.version])]);
        status.textContent=result.installs.length?'Select a pack and another retained log.':'Install a domain pack on this log first.';
        preview.disabled=!other.value||!pack.value;
      }catch(error){if(active(t))status.textContent=error.message;}
      finally{if(valid()&&panel.isConnected)load.disabled=false;}
    };
    preview.onclick=async()=>{
      clear();const t=revision;preview.disabled=true;status.textContent='Checking exact versions, settings and sources…';
      try{
        const r=await post('/preview',{other_log_id:other.value});if(!active(t))return;
        pin=r;
        const names=[r.baseline,r.comparison];
        basis.replaceChildren(table(['Log','Pack version','Events','First event','Last event'],names.map(x=>[x.name,x.version,x.events,x.first_event_at||'—',x.last_event_at||'—'])),
          table(['Parameter','Baseline','Comparison'],Array.from(new Set([...Object.keys(r.baseline.parameters),...Object.keys(r.comparison.parameters)]))
            .map(k=>[k,r.baseline.parameters[k]??'—',r.comparison.parameters[k]??'—'])),
          table(['Role','Baseline source label','Comparison source label'],r.role_alignment.map(x=>[x.role,x.baseline_label??'Unmapped',x.comparison_label??'Unmapped'])),
          el('p',r.ready_to_compare?'Versions and parameters match. Confirm that role meanings and case populations are appropriate for comparison.':
            'Cannot compare: '+r.blockers.join(', ')+'. Reconfigure the installations explicitly before trying again.','note'));
        run.disabled=!r.ready_to_compare;status.textContent='Reviewed source and installation fingerprints captured.';
      }catch(error){if(active(t))status.textContent=error.message;}
      finally{if(active(t))preview.disabled=false;}
    };
    run.onclick=async()=>{
      const t=revision,p=pin;if(!p||!p.ready_to_compare)return;
      run.disabled=true;report=null;downloads.enable(false);out.replaceChildren();status.textContent='Running both installed reports…';
      try{
        const r=await post('',{other_log_id:other.value,expected_preflight_sha256:p.preflight_sha256});if(!active(t))return;
        report=r;
        const coverage=m=>m?num(m.coverage.cases_with_value)+' / '+num(m.cases):'—';
        const counts=m=>m?num(m.violating_cases)+' / '+num(m.decided_cases)+'; unknown '+num(m.unknown_cases):'—';
        const objectCounts=m=>m?.complete?num(m.violating)+' / '+num(m.activated):'Unknown or unavailable';
        const reason=x=>x.not_comparable_reason||'—';
        const notes=el('ul');r.assumptions.forEach(a=>notes.append(el('li',a)));
        out.replaceChildren(el('h4','Role-aligned metrics'),
          table(['Definition','Unit','Baseline median','Comparison median','Median change','Baseline coverage','Comparison coverage','Status'],
            r.metrics.map(x=>[label(x),x.baseline?.unit||x.comparison?.unit||'—',num(x.baseline?.median),num(x.comparison?.median),
              delta(x.changes?.median),coverage(x.baseline),coverage(x.comparison),reason(x)])),
          el('h4','Case rule results'),
          table(['Rule','Baseline violations / decided','Comparison violations / decided','Baseline rate','Comparison rate','Rate change','Change bounds over activated cases','Status'],
            r.case_rules.map(x=>[label(x),counts(x.baseline),counts(x.comparison),pctOr(x.baseline?.violation_rate),pctOr(x.comparison?.violation_rate),
              pp(x.changes?.violation_rate_change),x.changes?.activated_violation_share_change_bounds?
                pp(x.changes.activated_violation_share_change_bounds.lower)+' – '+pp(x.changes.activated_violation_share_change_bounds.upper):'—',reason(x)])),
          el('h4','Object rule results'),
          table(['Rule','Baseline violations / activated','Comparison violations / activated','Rate change','Status'],
            r.object_rules.map(x=>[label(x),objectCounts(x.baseline),objectCounts(x.comparison),pp(x.changes?.violation_rate_change),reason(x)])),
          el('h4','Reference object-model coverage'),
          table(['Log','Role','Objects','Replayed','Fitting','Unknown'],
            [['Baseline',r.object_models.baseline],['Comparison',r.object_models.comparison]].flatMap(([name,model])=>
              (model?.types||[]).map(x=>[name,x.role,x.objects,x.replayed_objects,x.fitting_objects,x.unknown_objects]))),notes);
        downloads.enable(true);status.textContent='Comparison complete. Changes are descriptive, not causal.';
      }catch(error){if(active(t)){pin=null;status.textContent=error.message+' Review the comparison again.';}}
      finally{if(active(t))run.disabled=!pin;}
    };
    preview.disabled=run.disabled=true;
    panel.append(el('summary','Benchmark an installed pack across retained logs'),
      el('p','Compare the same version and parameters across two explicit source mappings. Reports may have different case populations and coverage; no company ranking or causal claim is made.','muted'),
      load,field('Installed baseline pack',pack),field('Comparison log',other),preview,status,basis,run,downloads.node,out);
    return panel;
  }

  function domainPackPopulationLine(p){
    return el('p',p.case_type+': '+p.projected_cases+' of '+p.retained_objects+
      ' retained objects have linked events and are evaluated; '+p.objects_without_linked_events+
      ' without linked events are excluded, not counted as passes. Source completeness is not verified.','muted');
  }

  function domainPackDeadlinePanel(current,logId){
    const panel=el('details');panel.id='owgDomainPackDeadlineSensitivity';
    const load=button('Load installed packs','secondary');
    const pack=select('owgDeadlinePack',[]),parameter=select('owgDeadlineParameter',[]);
    const alternatives=input('owgDeadlineAlternatives','text','7, 14, 30');alternatives.maxLength=160;
    const run=button('Review alternative deadlines','secondary'),status=el('div',null,'muted');
    const out=el('div'),evidenceOut=el('div');status.setAttribute('role','status');
    run.disabled=true;
    let catalog=[],installs=[],turn=0,snapshot=null;
    const live=t=>current()&&panel.isConnected&&t===turn;
    const invalidate=()=>{turn++;snapshot=null;out.replaceChildren();evidenceOut.replaceChildren();};
    const endpoint=()=>'/v1/event-logs/'+encodeURIComponent(logId)+'/domain-packs/'+encodeURIComponent(pack.value)+'/deadline-sensitivity';
    const post=async body=>(await api(endpoint(),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})).json();
    const updateParams=()=>{
      invalidate();
      const p=catalog.find(x=>x.pack_id===pack.value),saved=installs.find(x=>x.pack_id===pack.value);
      const params=p?.parameters||[];
      setOptions(parameter,params.map(x=>[x.name,x.label+' (installed '+saved.parameters[x.name]+')']));
      alternatives.value='';run.disabled=!params.length;
      status.textContent=params.length?'Enter one to eight distinct alternatives in the parameter’s declared unit.':'No installed deadline parameters available.';
    };
    load.onclick=async()=>{
      invalidate();const t=turn;load.disabled=true;run.disabled=true;
      try{
        const base='/v1/event-logs/'+encodeURIComponent(logId)+'/domain-packs';
        const [c,i]=await Promise.all([getJSON('/v1/event-log-domain-packs'),getJSON(base)]);
        if(!live(t))return;
        installs=i.installs;catalog=c.packs.filter(p=>installs.some(x=>x.pack_id===p.pack_id&&x.version===p.latest_version));
        setOptions(pack,catalog.map(x=>[x.pack_id,x.title]));updateParams();
        if(!catalog.length)status.textContent='Install a current-version pack before reviewing deadlines.';
      }catch(error){if(live(t))status.textContent=error.message;}
      finally{if(panel.isConnected)load.disabled=false;}
    };
    pack.onchange=updateParams;
    parameter.onchange=()=>{invalidate();status.textContent='Parameter changed. Review new alternatives.';};
    alternatives.oninput=()=>{invalidate();status.textContent='Alternatives changed. Run a fresh review.';};
    run.onclick=async()=>{
      invalidate();const t=turn;run.disabled=true;
      try{
        const parts=alternatives.value.split(',').map(x=>x.trim());
        if(parts.length>8||parts.some(x=>!x||!Number.isFinite(Number(x))))throw new Error('Enter one to eight comma-separated numeric values.');
        const request={parameter:parameter.value,values:parts.map(Number)};
        status.textContent='Reviewing complete retained case populations…';
        const result=await post(request);
        if(!live(t))return;
        if(!/^[a-f0-9]{64}$/.test(result.basis_sha256||'')||result.basis.pack_id!==pack.value||result.basis.parameter!==parameter.value)throw new Error('Unexpected deadline review.');
        snapshot={request,result};
        const basis=result.basis;
        const rows=result.rules.flatMap(r=>[
          [r.rule_index+1,r.case_type,'Installed '+basis.baseline_value,r.baseline.activated_cases,r.baseline.missing_response_cases,r.baseline.late_complete_response_cases,r.baseline.violating_cases,0,0],
          ...r.alternatives.map(a=>[r.rule_index+1,r.case_type,a.value,a.activated_cases,a.missing_response_cases,a.late_complete_response_cases,a.violating_cases,a.newly_satisfied_cases,a.newly_violating_cases])]);
        const evidenceRule=select('owgDeadlineEvidenceRule',result.rules.map(r=>[String(r.rule_index),(r.rule_index+1)+': '+r.rule.a+' → '+r.rule.b+' ('+r.case_type+')']));
        const evidenceValue=select('owgDeadlineEvidenceValue',basis.alternatives.map(a=>[String(a.value),String(a.value)]));
        const evidenceState=select('owgDeadlineEvidenceState',[
          ['newly_satisfied','Newly satisfied'],['newly_violating','Newly violating'],
          ['missing_response','Missing later response'],['late_complete','Late with all responses recorded']]);
        const evidence=button('Inspect cases','secondary'),more=button('Next cases','secondary');more.hidden=true;
        const save=button('Download sensitivity JSON','secondary');
        save.onclick=()=>{if(live(t)&&snapshot)download('owg-domain-pack-deadline-sensitivity.json',JSON.stringify(result,null,2),'application/json');};
        let evidenceTurn=0,cursor=null;
        const clearEvidence=()=>{evidenceTurn++;cursor=null;more.hidden=true;evidence.disabled=false;evidenceOut.replaceChildren();};
        evidenceRule.onchange=evidenceValue.onchange=evidenceState.onchange=clearEvidence;
        const page=async after=>{
          const et=++evidenceTurn;evidence.disabled=true;more.hidden=true;
          evidenceOut.replaceChildren(el('p','Loading exact case evidence…','muted'));
          try{
            const r=await post({...request,expected_basis_sha256:result.basis_sha256,evidence:{
              rule_index:Number(evidenceRule.value),value:Number(evidenceValue.value),state:evidenceState.value,after,limit:50}});
            if(!live(t)||et!==evidenceTurn)return;
            if(r.basis_sha256!==result.basis_sha256)throw new Error('Review basis changed.');
            cursor=r.next_after;more.hidden=!cursor;
            evidenceOut.replaceChildren(el('p',r.total+' matching cases; '+r.cases.length+' on this page.'),
              table(['Case','Trigger occurrences','Missing responses','Worst observed gap (seconds)'],r.cases.map(c=>[c.case_id,c.trigger_occurrences,c.unanswered_occurrences,c.worst_observed_response_seconds??'—'])));
          }catch(error){if(live(t)&&et===evidenceTurn)evidenceOut.textContent=error.message;}
          finally{if(live(t)&&et===evidenceTurn)evidence.disabled=false;}
        };
        evidence.onclick=()=>page(null);more.onclick=()=>page(cursor);
        out.replaceChildren(el('h4','Deadline sensitivity ('+basis.parameter_unit+')'),
          ...Object.values(basis.case_populations).map(domainPackPopulationLine),
          el('p','Fixed source digest: '+basis.source_sha256,'muted'),
          table(['Rule','Object type','Deadline','Activated','Missing response','Late complete','Violating','Newly satisfied','Newly violating'],rows),
          ...result.rules.map(r=>el('p','Rule '+(r.rule_index+1)+': every '+r.rule.a+' followed by '+r.rule.b+' within the selected deadline.','muted')),
          ...(basis.omitted_rules.length?[el('p','Unmapped affected rules: '+basis.omitted_rules.map(r=>(r.rule_index+1)+' needs '+r.unmapped_role).join(', '),'muted')]:[]),
          el('h4','Observed deadline feasibility'),
          el('p','Minimum whole-second thresholds per rule, within the declared parameter range. Missing responses cannot be fixed by extending a deadline. These are descriptive thresholds, not proposed policies.','muted'),
          table(['Rule','Object type','Target satisfied','Required cases','Maximum satisfiable in range','Minimum threshold (seconds)','Status'],
            result.rules.flatMap(r=>r.frontier.targets.map(x=>[
              r.rule_index+1,r.case_type,x.target_percent+'%',x.required_satisfied_cases+' / '+r.frontier.activated_cases,
              r.frontier.maximum_satisfied_cases_in_range,x.minimum_seconds??'—',
              ({attainable:'Attainable in retained data',unattainable_missing_responses:'Missing responses',outside_declared_range:'Outside declared range',no_activated_cases:'No activated cases'})[x.status]||x.status]))),
          el('p',result.interpretation,'muted'),save,el('h4','Inspect exact case evidence'),
          field('Rule',evidenceRule),field('Alternative',evidenceValue),field('Classification',evidenceState),evidence,more);
        status.textContent='Review complete. No configuration changed.';
      }catch(error){if(live(t))status.textContent=error.message;}
      finally{if(panel.isConnected)run.disabled=!parameter.value;}
    };
    panel.append(el('summary','Compare alternative pack deadlines'),el('p','Review how declared elapsed-time thresholds affect the same retained cases without reinstalling a pack. Missing responses are separate from slow completed responses.','muted'),
      load,field('Installed pack',pack),field('Deadline parameter',parameter),field('Alternative values (comma-separated)',alternatives),run,status,out,evidenceOut);
    return panel;
  }

  function domainPackPortfolioPanel(valid,logId){
    const panel=el('details');panel.id='owgDomainPackPortfolio';
    const pack=select('owgPortfolioPack',[['','Load installed packs first']]);
    const choices=el('fieldset');choices.append(el('legend','Comparison logs (choose two to seven)'));
    const selected=new Map();
    for(const log of state.logs.filter(x=>x.log_id!==logId)){
      const label=el('label'),check=el('input');check.type='checkbox';check.value=log.log_id;
      label.append(check,document.createTextNode(' '+log.name+' ('+log.log_id+')'));choices.append(el('div'));choices.lastChild.append(label);
      selected.set(log.log_id,check);
    }
    const load=button('Load baseline packs','secondary'),preview=button('Review portfolio sources','secondary'),run=button('Compare reviewed portfolio');
    const status=el('p',null,'muted'),basis=el('div'),out=el('div');status.setAttribute('role','status');
    let revision=0,pin=null,report=null;
    const active=t=>valid()&&panel.isConnected&&t===revision;
    const ids=()=>Array.from(selected).filter(([,c])=>c.checked).map(([id])=>id);
    const ready=()=>!!pack.value&&ids().length>=2&&ids().length<=7;
    const endpoint=suffix=>'/v1/event-logs/'+encodeURIComponent(logId)+'/domain-packs/'+encodeURIComponent(pack.value)+'/portfolio'+suffix;
    const post=async(suffix,body)=>(await api(endpoint(suffix),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})).json();
    const num=x=>x==null?'—':Number(x).toLocaleString(undefined,{maximumFractionDigits:2});
    const rate=x=>x==null?'—':pct(x);
    const signed=x=>x==null?'—':(x>0?'+':'')+num(x);
    const pp=x=>x==null?'—':signed(x*100)+' pp';
    const label=row=>{
      const d=row.canonical_definition,r=d.rule||d;
      return d.metric?d.metric.name:[r.template,r.a||r.activity||r.object_type,r.b||r.related_type].filter(Boolean).join(' · ');
    };
    const exportReport=exportButtons('owg-domain-portfolio',()=>report,r=>[
      ['Section','Definition index','Definition','Log ID','Log name','Baseline','Unit','Cases or units','Observed or decided','Unknown','Median or rate','Delta vs baseline','Lower rate change bound','Upper rate change bound','Comparison status','Report digest'],
      ...[['metrics',r.metrics],['case rules',r.compliance],['object rules',r.object_rules]].flatMap(([kind,rows])=>rows.flatMap(row=>r.sources.map((source,i)=>{
        const v=row.values[i],d=i?row.baseline_comparisons[i-1]:null;
        return [kind,row.definition_index,label(row),source.log_id,source.name,i===0,v?.unit||'',
          v?.cases??v?.units,v?.coverage?.cases_with_value??v?.decided_cases??v?.activated,v?.unknown_cases,
          kind==='metrics'?v?.median:v?.violation_rate,kind==='metrics'?d?.changes?.median:d?.changes?.violation_rate_change,
          d?.changes?.activated_violation_share_change_bounds?.lower,d?.changes?.activated_violation_share_change_bounds?.upper,
          i?(d.comparable?'comparable':d.not_comparable_reason):'baseline',r.report_sha256];
      })))]);
    function clear(){
      revision++;pin=null;report=null;basis.replaceChildren();out.replaceChildren();
      run.disabled=true;preview.disabled=!ready();exportReport.enable(false);
    }
    function changed(){clear();status.textContent='Selection changed; review all source installations again.';}
    for(const c of selected.values())c.onchange=changed;
    pack.onchange=changed;
    load.onclick=async()=>{
      clear();const t=revision;load.disabled=true;preview.disabled=true;
      try{
        const r=await getJSON('/v1/event-logs/'+encodeURIComponent(logId)+'/domain-packs');
        if(!active(t))return;
        setOptions(pack,[['','Choose baseline pack'],...r.installs.map(i=>[i.pack_id,i.pack_id+' · '+i.version])]);
        status.textContent=r.installs.length?'Choose a pack and two to seven comparison logs.':'Install a pack on the baseline log first.';
        preview.disabled=!ready();
      }catch(error){if(active(t))status.textContent=error.message;}
      finally{if(panel.isConnected)load.disabled=false;}
    };
    preview.onclick=async()=>{
      clear();const t=revision;preview.disabled=true;status.textContent='Reviewing exact installation and source fingerprints…';
      try{
        const r=await post('/preview',{other_log_ids:ids()});
        if(!active(t))return;
        if(r.baseline_log_id!==logId||r.pack_id!==pack.value||!Array.isArray(r.sources)||r.sources.length!==ids().length+1||
          !/^[a-f0-9]{64}$/.test(r.preflight_sha256||''))throw new Error('Unexpected portfolio review.');
        pin=r;
        const names=r.sources.map((s,i)=>(i===0?'Baseline: ':'')+s.name);
        basis.replaceChildren(table(['Source','Log ID','Version','Events','Objects','First event','Last event'],
          r.sources.map((s,i)=>[names[i],s.log_id,s.version,s.events,s.objects,s.first_event_at??'—',s.last_event_at??'—'])),
          table(['Parameter',...names],Array.from(new Set(r.sources.flatMap(s=>Object.keys(s.parameters)))).map(k=>[k,...r.sources.map(s=>s.parameters[k]??'—')])),
          table(['Role kind','Role',...names],r.role_alignment.map(x=>[x.kind,x.role,...x.labels.map(v=>v??'Unmapped')])),
          ...(r.identical_content_pairs.length?[el('p','Identical retained content detected in '+r.identical_content_pairs.length+' source pair(s). Never pool these populations.','note'),
            table(['Identical content: left','Right'],r.identical_content_pairs.map(x=>[x.left_log_id,x.right_log_id]))]:[]),
          ...(r.blockers.length?[table(['Blocked source','Reason'],r.blockers.map(b=>[b.log_id,b.reasons.join(', ')]))]:[]),
          el('p','Source periods and populations may differ or overlap. Confirm the role meanings before comparison.','muted'));
        run.disabled=!r.ready_to_compare;
        status.textContent=r.ready_to_compare?'All selected versions and parameters match.':'Portfolio blocked; review incompatible installations.';
      }catch(error){if(active(t))status.textContent=error.message;}
      finally{if(active(t))preview.disabled=!ready();}
    };
    run.onclick=async()=>{
      const t=revision,p=pin;
      if(!p?.ready_to_compare)return;
      run.disabled=true;report=null;exportReport.enable(false);out.replaceChildren();
      status.textContent='Computing each installed pack report once…';
      try{
        const r=await post('',{other_log_ids:ids(),expected_preflight_sha256:p.preflight_sha256});
        if(!active(t))return;
        if(r.preflight_sha256!==p.preflight_sha256||!/^[a-f0-9]{64}$/.test(r.report_sha256||''))throw new Error('Unexpected portfolio report.');
        report=r;
        const rows=(section,items)=>items.flatMap(row=>r.sources.map((s,i)=>{
          const v=row.values[i],d=i?row.baseline_comparisons[i-1]:null;
          const metric=section==='metrics',cases=section==='case';
          const observed=metric?v?.coverage?.cases_with_value:cases?v?.decided_cases:v?.activated;
          const support=v?(num(observed)+' / '+num(v.cases??v.units)):'—';
          const status=i?(d.comparable?'Comparable':d.not_comparable_reason):'Baseline';
          const bounds=d?.changes?.activated_violation_share_change_bounds;
          return [label(row),s.name+' ('+s.log_id+')',metric?(v?.unit||'—'):'Rate',
            metric?num(v?.median):rate(v?.violation_rate),support,cases?num(v?.unknown_cases):'—',
            metric?signed(d?.changes?.median):pp(d?.changes?.violation_rate_change),bounds?pp(bounds.lower)+' to '+pp(bounds.upper):'—',status];
        }));
        const head=['Definition','Source','Unit','Median or rate','Observed / population','Unknown','Delta vs baseline','Rate change bounds','Status'];
        const notes=el('ul');r.interpretation.forEach(x=>notes.append(el('li',x)));
        out.replaceChildren(el('h4','Role-aligned metrics'),table(head,rows('metrics',r.metrics)),
          el('h4','Case rule results'),table(head,rows('case',r.compliance)),
          el('h4','Object rule results'),table(head,rows('object',r.object_rules)),
          el('h4','Reference lifecycle coverage by source'),
          table(['Source','Role','Objects','Replayed','Fitting','Unknown'],r.object_models.flatMap(m=>
            (m.model?.types||[]).map(x=>[r.sources.find(s=>s.log_id===m.log_id).name,x.role,x.objects,x.replayed_objects,x.fitting_objects,x.unknown_objects]))),
          notes,el('p','Report digest: '+r.report_sha256,'muted'));
        exportReport.enable(true);status.textContent='Portfolio comparison complete. No pooled population or ranking inferred.';
      }catch(error){if(active(t)){pin=null;status.textContent=error.message+' Review the sources again.';}}
      finally{if(active(t))run.disabled=!pin?.ready_to_compare;}
    };
    preview.disabled=run.disabled=true;
    panel.append(el('summary','Compare a portfolio of installed packs'),
      el('p','Compare a baseline with up to seven other logs. Every source retains its own denominator and coverage. Identical source content is flagged; no ranking or pooled case total is produced.','muted'),
      load,field('Baseline installed pack',pack),choices,preview,status,basis,run,exportReport.node,out);
    return panel;
  }

  function domainPackOverlapPanel(valid,logId){
    const panel=el('details');panel.id='owgDomainPackOverlap';
    const pack=select('owgOverlapPack',[['','Load installed packs']]);
    const kind=select('owgOverlapType',[['','Choose object type']]);
    const load=button('Load installed packs','secondary'),run=button('Review rule overlap');
    const choices=el('fieldset');choices.append(el('legend','Select two to twelve rules'));
    const status=el('p',null,'muted'),out=el('div'),evidenceOut=el('div');status.setAttribute('role','status');
    let revision=0,groups=[],checks=[],report=null;
    const active=t=>valid()&&panel.isConnected&&revision===t;
    const selected=()=>checks.filter(c=>c.checked).map(c=>Number(c.value));
    const endpoint=()=>'/v1/event-logs/'+encodeURIComponent(logId)+'/domain-packs/'+encodeURIComponent(pack.value)+'/overlap';
    const post=async body=>(await api(endpoint(),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})).json();
    const ruleLabel=r=>r.index+1+': '+[r.rule.template,r.rule.a,r.rule.b].filter(Boolean).join(' · ');
    const downloads=exportButtons('owg-domain-pack-overlap',()=>report,r=>[
      ['Section','Rule index (zero based)','Second rule index','Confirmed violations','Possible violations incl unknown','Activated or confirmed union','Unknown or possible union','Basis digest'],
      ...r.rules.map(x=>['rule',x.rule_index,'',x.violated,x.violated+x.unknown,x.activated,x.unknown,r.basis_sha256]),
      ...r.pairs.map(x=>['pair',x.left_rule_index,x.right_rule_index,x.both_violated,x.possible_both_violated,x.either_violated,x.possible_either_violated,r.basis_sha256])]);
    function clear(){revision++;report=null;out.replaceChildren();evidenceOut.replaceChildren();downloads.enable(false);run.disabled=selected().length<2||selected().length>12;}
    function showRules(){
      checks=[];choices.replaceChildren(el('legend','Select two to twelve rules'));
      for(const rule of groups.find(g=>g.case_type===kind.value)?.rules||[]){
        const c=el('input');c.type='checkbox';c.value=String(rule.index);c.checked=checks.length<12;
        const label=el('label');label.append(c,document.createTextNode(' '+ruleLabel(rule)));
        const line=el('div');line.append(label);choices.append(line);checks.push(c);
        c.onchange=()=>{clear();status.textContent='Selection changed. Review again.';};
      }
      clear();
    }
    kind.onchange=showRules;
    pack.onchange=async()=>{
      groups=[];setOptions(kind,[['','Choose object type']]);showRules();
      const t=revision;if(!pack.value)return;
      status.textContent='Loading exact installed rules…';
      try{
        const r=await getJSON(endpoint());if(!active(t))return;
        if(r.pack_id!==pack.value)throw new Error('Unexpected rule catalog.');
        groups=r.groups;
        setOptions(kind,groups.map(g=>[g.case_type,g.case_type+' ('+g.rules.length+' rules)']));
        showRules();status.textContent=groups.length?'Choose rules for one object type.':'No object type has two mapped rules.';
      }catch(error){if(active(t))status.textContent=error.message;}
    };
    load.onclick=async()=>{
      groups=[];setOptions(kind,[]);showRules();setOptions(pack,[['','Choose installed pack']]);const t=revision;load.disabled=true;
      try{
        const r=await getJSON('/v1/event-logs/'+encodeURIComponent(logId)+'/domain-packs');
        if(!active(t))return;
        setOptions(pack,[['','Choose installed pack'],...r.installs.map(i=>[i.pack_id,i.pack_id+' · '+i.version])]);
        status.textContent=r.installs.length?'Choose an installed pack.':'Install a pack first.';
      }catch(error){if(active(t))status.textContent=error.message;}
      finally{if(panel.isConnected)load.disabled=false;}
    };
    run.onclick=async()=>{
      clear();const t=revision;run.disabled=true;
      const request={case_type:kind.value,rule_indices:selected()};
      status.textContent='Reviewing the complete case population…';
      try{
        const r=await post(request);if(!active(t))return;
        if(r.basis.case_type!==kind.value||r.basis.pack_id!==pack.value||!/^[a-f0-9]{64}$/.test(r.basis_sha256||''))throw new Error('Unexpected overlap report.');
        report=r;
        const label=i=>ruleLabel(r.basis.rules.find(x=>x.index===i));
        const first=select('owgOverlapFirst',r.basis.rules.map(x=>[String(x.index),ruleLabel(x)]));
        const second=select('owgOverlapSecond',[['','Only first rule'],...r.basis.rules.map(x=>[String(x.index),ruleLabel(x)])]);
        const mode=select('owgOverlapMode',[['all_violated','All selected confirmed'],['any_violated','Any selected confirmed'],['possible_all','All selected confirmed or unknown']]);
        const inspect=button('Inspect matching cases','secondary'),more=button('Next cases','secondary');more.hidden=true;
        let eturn=0,cursor=null;
        const reset=()=>{eturn++;cursor=null;more.hidden=true;inspect.disabled=false;evidenceOut.replaceChildren();};
        first.onchange=second.onchange=mode.onchange=reset;
        const page=async after=>{
          const e=++eturn;inspect.disabled=true;more.hidden=true;
          evidenceOut.textContent='Loading exact case evidence…';
          try{
            const ids=[Number(first.value),...(second.value&&second.value!==first.value?[Number(second.value)]:[])];
            const p=await post({...request,expected_basis_sha256:r.basis_sha256,evidence:{rule_indices:ids,mode:mode.value,after,limit:50}});
            if(!active(t)||e!==eturn)return;
            if(p.basis_sha256!==r.basis_sha256)throw new Error('Reviewed basis changed.');
            cursor=p.next_after;more.hidden=!cursor;
            evidenceOut.replaceChildren(el('p',p.total+' matching cases; '+p.cases.length+' on this page.'),
              table(['Case','Confirmed rule numbers','Unknown rule numbers','Activated rule numbers'],p.cases.map(c=>[
                c.case_id,...[c.violated_rule_indices,c.unknown_rule_indices,c.activated_rule_indices].map(xs=>xs.map(i=>i+1).join(', ')||'—')])));
          }catch(error){if(active(t)&&e===eturn)evidenceOut.textContent=error.message;}
          finally{if(active(t)&&e===eturn)inspect.disabled=false;}
        };
        inspect.onclick=()=>page(null);more.onclick=()=>page(cursor);
        out.replaceChildren(el('h4','Unique affected cases'),
          domainPackPopulationLine(r.basis.population),
          el('p',r.unique_cases_with_confirmed_violation+' confirmed affected cases; up to '+r.unique_cases_with_confirmed_or_unknown_violation+' including unknowns, out of '+r.cases+' projected cases. '+r.rule_violation_instances+' rule-violation instances (not unique cases).'),
          table(['Confirmed violated rules per case','Cases'],r.confirmed_violation_count_histogram.map(h=>[h.violated_rule_count,h.cases])),
          el('h4','Rule outcomes'),table(['Rule','Activated','Confirmed violations','Unknown','Satisfied','Nonactivated'],r.rules.map(x=>[label(x.rule_index),x.activated,x.violated,x.unknown,x.satisfied,x.nonactivated])),
          el('h4','Pairwise overlap'),table(['First rule','Second rule','Both confirmed','Both possible','Either confirmed','Either possible','Confirmed Jaccard'],r.pairs.map(x=>[
            label(x.left_rule_index),label(x.right_rule_index),x.both_violated,x.possible_both_violated,x.either_violated,x.possible_either_violated,x.confirmed_jaccard==null?'—':pct(x.confirmed_jaccard)])),
          el('p',r.interpretation,'muted'),el('h4','Inspect case evidence'),
          field('First rule',first),field('Second rule',second),field('Match',mode),inspect,more);
        downloads.enable(true);status.textContent='Overlap review complete. No configuration changed.';
      }catch(error){if(active(t))status.textContent=error.message;}
      finally{if(active(t))run.disabled=selected().length<2||selected().length>12;}
    };
    run.disabled=true;
    panel.append(el('summary','Find overlapping compliance violations'),el('p','Count distinct cases and investigate overlapping rule violations within one object type. Unknown outcomes are not passes.','muted'),
      load,field('Installed pack',pack),field('Object type',kind),choices,run,status,downloads.node,out,evidenceOut);
    return panel;
  }

  function domainPackPriorityPanel(valid,logId){
    const panel=el('details');panel.id='owgDomainPackPriority';
    const pack=select('owgPriorityPack',[['','Load installed packs first']]),kind=select('owgPriorityType',[]);
    const threshold=input('owgPriorityThreshold','number');threshold.min='1';threshold.max='1200';threshold.step='1';threshold.value='1';
    const include=el('input');include.id='owgPriorityUncertain';include.type='checkbox';include.checked=true;
    const load=button('Load installed packs','secondary'),run=button('Build priority worklist'),next=button('Next cases','secondary');
    const status=el('p',null,'muted'),out=el('div'),choices=el('fieldset');status.setAttribute('role','status');
    let revision=0,groups=[],weights=[],report=null,request=null,busy=false,exporting=false,inspecting=false;
    const detailOut=el('div');detailOut.setAttribute('aria-live','polite');
    const exportAll=button('Download complete worklist JSON','secondary'),exportAllCsv=button('Download complete worklist CSV','secondary');
    const enableComplete=on=>{exportAll.disabled=exportAllCsv.disabled=!on;};enableComplete(false);
    const active=t=>valid()&&panel.isConnected&&t===revision;
    const endpoint=()=>'/v1/event-logs/'+encodeURIComponent(logId)+'/domain-packs/'+encodeURIComponent(pack.value)+'/priority';
    // Include a summary row even for an empty export, so the exact scope
    // and coverage remain visible when a spreadsheet contains no case rows.
    const csvRows=r=>{
      const b=r.basis,p=b.population;
      const metadata=[b.log_id,b.pack_id,b.version,b.case_type,r.basis_sha256,b.minimum_confirmed,b.include_uncertain,
        p.retained_objects,p.projected_cases,p.objects_without_linked_events,r.matching_cases,r.cases.length,r.complete_export,
        JSON.stringify(b.rules.map(x=>({rule_index:x.rule_index,weight:x.weight})))];
      return [
        ['Row kind','Case','Confirmed points','Possible points','Threshold status','Violated rule indices (zero based)','Unknown rule indices (zero based)',
          'Log ID','Pack','Version','Case type','Basis digest','Minimum points','Include uncertain','Retained objects','Evaluated cases',
          'Objects without linked events','Matching cases','Rows in export','Complete export','Rule weights JSON'],
        ['summary','','','','','','',...metadata],
        ...r.cases.map(c=>['case',c.case_id,c.lower,c.upper,c.threshold_status,c.violated_rule_indices.join(';'),
          c.unknown_rule_indices.join(';'),...metadata])
      ];
    };
    const downloads=exportButtons('owg-priority-worklist-page',()=>report,csvRows);
    function clear(){
      revision++;report=null;request=null;out.replaceChildren();detailOut.replaceChildren();next.hidden=true;downloads.enable(false);enableComplete(false);
      run.disabled=busy||!weights.some(w=>w.check.checked);
    }
    function edited(){clear();status.textContent='Selection changed; build a fresh worklist.';}
    function showRules(){
      weights=[];choices.replaceChildren(el('legend','Select rules and declare priority weights (1–100)'));
      for(const rule of groups.find(g=>g.case_type===kind.value)?.rules||[]){
        const check=el('input');check.type='checkbox';check.checked=weights.length<12;
        const id='owgPriorityWeight'+rule.rule_index,w=input(id,'number');w.min='1';w.max='100';w.step='1';w.value='1';
        const label=el('label');label.append(check,document.createTextNode(' '+(rule.rule_index+1)+': '+[rule.rule.template,rule.rule.a,rule.rule.b].filter(Boolean).join(' · ')));
        const line=el('div');line.append(label,field('Priority points for rule '+(rule.rule_index+1),w));choices.append(line);
        weights.push({rule,check,w});check.onchange=w.oninput=edited;
      }
      clear();
    }
    kind.onchange=showRules;threshold.oninput=include.onchange=edited;
    pack.onchange=async()=>{
      groups=[];setOptions(kind,[]);showRules();const t=revision;
      if(!pack.value)return;
      try{
        const r=await getJSON(endpoint());if(!active(t))return;
        if(r.pack_id!==pack.value)throw new Error('Unexpected installed rule catalog.');
        groups=r.groups;setOptions(kind,groups.map(g=>[g.case_type,g.case_type]));showRules();
        status.textContent=groups.length?'Choose weights and a minimum score.':'No mapped compliance rules.';
      }catch(error){if(active(t))status.textContent=error.message;}
    };
    load.onclick=async()=>{
      groups=[];setOptions(kind,[]);showRules();setOptions(pack,[['','Choose installed pack']]);const t=revision;load.disabled=true;
      try{
        const r=await getJSON('/v1/event-logs/'+encodeURIComponent(logId)+'/domain-packs');if(!active(t))return;
        setOptions(pack,[['','Choose installed pack'],...r.installs.map(i=>[i.pack_id,i.pack_id+' · '+i.version])]);
        status.textContent=r.installs.length?'Choose a pack.':'Install a domain pack first.';
      }catch(error){if(active(t))status.textContent=error.message;}
      finally{if(panel.isConnected)load.disabled=false;}
    };
    async function page(body,t){
      busy=true;detailOut.replaceChildren();run.disabled=true;next.disabled=true;downloads.enable(false);enableComplete(false);status.textContent='Evaluating retained cases…';
      try{
        const r=await (await api(endpoint(),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})).json();
        if(!active(t))return;
        if(r.basis.pack_id!==pack.value||r.basis.case_type!==kind.value||! /^[a-f0-9]{64}$/.test(r.basis_sha256||'')||
          (body.expected_basis_sha256&&r.basis_sha256!==body.expected_basis_sha256))throw new Error('Reviewed basis changed.');
        report=r;
        out.replaceChildren(el('h4','Priority worklist'),
          domainPackPopulationLine(r.basis.population),
          el('p',r.cases_evaluated+' evaluated · '+r.confirmed_threshold_cases+' confirmed at or above threshold · '+r.uncertain_threshold_cases+' uncertain · '+r.below_threshold_cases+' below threshold.'),
          el('p',r.matching_cases+' matching cases; '+r.cases.length+' on this page. Page downloads contain only these cases. Complete export is separately bounded to '+r.export_case_limit+' matching cases.','muted'),
          table(['Case','Confirmed points','Possible points','Status','Violated rules','Unknown rules'],r.cases.map(c=>[
            c.case_id,c.lower,c.upper,c.threshold_status,c.violated_rule_indices.map(i=>i+1).join(', ')||'—',c.unknown_rule_indices.map(i=>i+1).join(', ')||'—'])),
          ...r.cases.map(c=>{
            const b=button('Inspect '+c.case_id,'secondary');b.onclick=()=>inspect(c,b,r,t);return b;
          }),
          el('p',r.interpretation,'muted'));
        next.hidden=!r.next_after;downloads.enable(true);enableComplete(!exporting&&r.matching_cases<=r.export_case_limit);status.textContent='Priority review complete. No configuration changed.';
      }catch(error){if(active(t)){clear();status.textContent=error.message+' Build a fresh worklist.';}}
      finally{busy=false;if(panel.isConnected){run.disabled=!weights.some(w=>w.check.checked);next.disabled=false;}}
    }
    async function inspect(c,b,r,t){
      if(inspecting||busy||exporting||!active(t)||report!==r||!request)return;
      inspecting=true;b.disabled=true;detailOut.replaceChildren(el('p','Verifying case evidence…','muted'));
      try{
        const {limit,...selection}=request;
        const result=await (await api(endpoint()+'/case',{method:'POST',headers:{'Content-Type':'application/json'},
          body:JSON.stringify({...selection,expected_basis_sha256:r.basis_sha256,case_id:c.case_id})})).json();
        if(!active(t)||report!==r)return;
        if(result.basis_sha256!==r.basis_sha256||result.case_id!==c.case_id||result.lower!==c.lower||result.upper!==c.upper)
          throw new Error('Case evidence no longer matches the reviewed worklist.');
        detailOut.replaceChildren(el('h4','Case evidence: '+result.case_id),
          el('p',result.projected_events+' projected events · '+result.lower+' confirmed / '+result.upper+' possible points'),
          table(['Rule','Recorded outcome','Confirmed points','Possible points','Evidence detail'],result.outcomes.map(x=>[
            x.rule_index+1,x.status,x.confirmed_points,x.possible_points,x.detail??'—'])),
          el('p',result.interpretation,'muted'));
      }catch(error){if(active(t)&&report===r){clear();status.textContent=error.message+' Build a fresh worklist.';}}
      finally{inspecting=false;if(b.isConnected)b.disabled=false;}
    }
    run.onclick=()=>{
      if(busy||inspecting||exporting)return;
      clear();const t=revision,chosen=weights.filter(x=>x.check.checked);
      const points=chosen.map(x=>({rule_index:x.rule.rule_index,weight:Number(x.w.value)}));
      if(!chosen.length||chosen.length>12||chosen.some(x=>!x.w.value||!x.w.checkValidity())||
         !threshold.value||!threshold.checkValidity()||Number(threshold.value)>points.reduce((s,x)=>s+x.weight,0)){
        status.textContent='Select one to twelve rules, integer weights 1–100, and a threshold within the total points.';return;
      }
      request={case_type:kind.value,weights:points,minimum_confirmed:Number(threshold.value),include_uncertain:include.checked,limit:50};
      page(request,t);
    };
    next.onclick=()=>{if(!busy&&!inspecting&&!exporting&&report?.next_after&&request)page({...request,expected_basis_sha256:report.basis_sha256,after:report.next_after},revision);};
    async function exportComplete(format){
      if(exporting||busy||inspecting||!report||!request)return;
      const t=revision,reviewed=report,{limit,...selection}=request;
      exporting=true;enableComplete(false);status.textContent='Verifying and exporting every matching case…';
      try{
        const result=await (await api(endpoint()+'/export',{method:'POST',headers:{'Content-Type':'application/json'},
          body:JSON.stringify({...selection,expected_basis_sha256:reviewed.basis_sha256})})).json();
        if(!active(t))return;
        if(result.basis_sha256!==reviewed.basis_sha256||result.complete_export!==true||result.next_after!==null||
          result.cases.length!==result.matching_cases)throw new Error('Complete worklist verification failed.');
        if(format==='csv')download('owg-complete-priority-worklist.csv',toCSV(csvRows(result)),'text/csv');
        else download('owg-complete-priority-worklist.json',JSON.stringify(result,null,2),'application/json');
        status.textContent='Complete reviewed worklist exported.';
      }catch(error){if(active(t)){clear();status.textContent=error.message+' Build a fresh worklist.';}}
      finally{exporting=false;if(panel.isConnected)enableComplete(!busy&&!!report&&report.matching_cases<=report.export_case_limit);}
    }
    exportAll.onclick=()=>exportComplete('json');exportAllCsv.onclick=()=>exportComplete('csv');
    run.disabled=true;next.hidden=true;
    panel.append(el('summary','Build a weighted compliance priority worklist'),el('p','Declare review points per rule. Unknown outcomes contribute only to possible points. Scores are not probabilities, financial losses or staff ratings.','muted'),
      load,field('Installed pack',pack),field('Object type',kind),choices,field('Minimum priority points',threshold),
      field('Include cases that may reach the threshold',include),run,status,downloads.node,exportAll,exportAllCsv,out,next,detailOut);
    return panel;
  }

  function domainPackSection(){
    const box=section('Domain packs');box.id='owgDomainPacks';
    box.appendChild(el('div','Apply ready-made definitions for a well-known process to this log: case metrics, compliance and object rules and a reference object model. Map each role to the names your log uses; the pack states its assumptions and is not validated against your source system.','muted'));
    const status=el('div',null,'muted');status.id='owgDomainPackStatus';status.setAttribute('role','status');
    const form=el('div');form.id='owgDomainPackForm';
    const out=el('div');out.id='owgDomainPackReport';
    const historyOut=el('div');historyOut.id='owgDomainPackConfigurations';
    let historyTurn=0;
    const setup=button('Set up a domain pack','secondary');setup.id='owgDomainPackSetup';
    box.append(setup,form,status,out,historyOut);
    const generation=state.generation,logId=state.logId,base='/v1/event-logs/'+encodeURIComponent(logId)+'/domain-packs';
    let turn=0;const current=t=>generation===state.generation&&box.isConnected&&t===turn;
    // Pack installation changes invalidate every view pinned to the old setup.
    const analysisPanels=el('div');box.append(analysisPanels);
    const refreshAnalysisPanels=()=>{
      if(generation!==state.generation||!box.isConnected)return;
      const valid=()=>generation===state.generation&&box.isConnected;
      analysisPanels.replaceChildren(
        domainPackBenchmarkPanel(valid,logId),domainPackDeadlinePanel(valid,logId),
        domainPackPortfolioPanel(valid,logId),domainPackOverlapPanel(valid,logId),
        domainPackPriorityPanel(valid,logId));
    };
    // Initial construction precedes insertion of box into the document.
    analysisPanels.append(
      domainPackBenchmarkPanel(()=>generation===state.generation&&box.isConnected,logId),
      domainPackDeadlinePanel(()=>generation===state.generation&&box.isConnected,logId),
      domainPackPortfolioPanel(()=>generation===state.generation&&box.isConnected,logId),
      domainPackOverlapPanel(()=>generation===state.generation&&box.isConnected,logId),
      domainPackPriorityPanel(()=>generation===state.generation&&box.isConnected,logId));
    const post=(url,body)=>api(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    setup.onclick=async()=>{
      const t=++turn;setup.disabled=true;historyTurn++;historyOut.replaceChildren();form.replaceChildren();out.replaceChildren();status.textContent='Loading…';
      try{
        const [catalog,installs]=await Promise.all([getJSON('/v1/event-log-domain-packs'),getJSON(base)]);
        if(!current(t))return;
        const chooser=select('owgDomainPackChoice',catalog.packs.map(p=>[p.pack_id,p.title]));
        const preferred=catalog.packs.find(p=>installs.installs.some(i=>i.pack_id===p.pack_id));if(preferred)chooser.value=preferred.pack_id;
        const show=()=>{
          const pack=catalog.packs.find(p=>p.pack_id===chooser.value),installed=installs.installs.find(i=>i.pack_id===pack.pack_id);
          const choices={object_types:{},activities:{}},inputs={},templateSetters={object_types:{},activities:{}};
          const rows=[];
          for(const [kind,names] of [['object_types',installs.log_object_types],['activities',installs.log_activities]])for(const r of pack[kind]){
            // Allow an exact source label beyond the bounded suggestions. Pick
            // a sentinel that cannot collide with a real suggested label.
            let custom='__owg_exact_label__';while(names.includes(custom))custom+='_';
            const s=select('owgDomainPackRole-'+r.role,[['',r.required?'Choose (required)':'Not in this log'],...names.map(n=>[n,n]),[custom,'Enter exact label…']]);
            const exact=input('owgDomainPackExact-'+r.role,'text');exact.maxLength=400; // HTML counts UTF-16 units; server enforces 200 Unicode characters.
            exact.setAttribute('aria-label','Exact label for '+r.label);
            const saved=installed&&installed.mapping[kind][r.role];
            s.value=saved&&!names.includes(saved)?custom:packGuess(r,names,saved);
            exact.value=s.value===custom?saved:'';exact.hidden=s.value!==custom;
            s.setAttribute('aria-label',r.label+(r.required?' (required)':' (optional)'));
            const selected=()=>s.value===custom?exact.value:s.value;
            s.onchange=()=>{exact.hidden=s.value!==custom;choices[kind][r.role]=selected();edited();};
            exact.oninput=()=>{choices[kind][r.role]=selected();edited();};
            choices[kind][r.role]=selected();
            templateSetters[kind][r.role]=label=>{
              s.value=label?(names.includes(label)?label:custom):'';
              exact.value=s.value===custom?label:'';exact.hidden=s.value!==custom;
              choices[kind][r.role]=selected();
            };
            const lookup=input('owgDomainPackLookup-'+r.role,'search');lookup.maxLength=400;
            lookup.setAttribute('aria-label','Search labels for '+r.label);
            const find=button('Find labels','secondary');find.setAttribute('aria-label','Find labels for '+r.label);
            const more=button('More labels','secondary');more.hidden=true;more.setAttribute('aria-label','More labels for '+r.label);
            const found=el('div');found.id='owgDomainPackMatches-'+r.role;
            const hint=el('div',null,'muted');hint.setAttribute('role','status');
            let lookupTurn=0,nextAfter=null;
            const findPage=async after=>{
              if(generation!==state.generation||!box.isConnected)return;
              const q=lookup.value,request=++lookupTurn;find.disabled=true;more.hidden=true;
              if(!q||Array.from(q).length>200){hint.textContent='Enter 1 to 200 characters.';find.disabled=false;return;}
              hint.textContent='Searching…';found.replaceChildren();
              try{
                const url='/v1/event-logs/'+encodeURIComponent(logId)+'/domain-pack-labels';
                const result=await (await post(url,{kind,search:q,after:after||''})).json();
                if(!s.isConnected||generation!==state.generation||request!==lookupTurn)return;
                for(const label of result.labels){
                  const choose=button(label,'secondary');
                  choose.onclick=()=>{s.value=custom;exact.value=label;exact.hidden=false;choices[kind][r.role]=label;edited();hint.textContent='Label selected.';};
                  found.appendChild(choose);
                }
                nextAfter=result.next_after;more.hidden=!nextAfter;
                hint.textContent=result.labels.length?result.labels.length+' labels found on this page.':'No labels found.';
              }catch(error){if(s.isConnected&&generation===state.generation&&request===lookupTurn)hint.textContent=error.message;}
              finally{if(s.isConnected&&generation===state.generation&&request===lookupTurn)find.disabled=false;}
            };
            lookup.oninput=()=>{lookupTurn++;find.disabled=false;more.hidden=true;nextAfter=null;found.replaceChildren();hint.textContent='';};
            lookup.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();findPage('');}};
            find.onclick=()=>findPage('');more.onclick=()=>findPage(nextAfter);
            const finder=el('details');finder.id='owgDomainPackFinder-'+r.role;
            finder.append(el('summary','Find a label'),lookup,find,more,hint,found);
            const control=el('div');control.append(s,exact,finder);
            rows.push([kind==='object_types'?'Object type':'Activity',r.label+(r.required?'':' (optional)'),control]);
          }
          const params=pack.parameters.map(p=>{const i=input('owgDomainPackParam-'+p.name,'number');i.min=String(p.min);i.max=String(p.max);i.step='any';i.value=String(installed?installed.parameters[p.name]:p.default);inputs[p.name]=i;i.oninput=()=>edited();return field(p.label,i);});
          const install=button(installed?'Install '+pack.latest_version+(installed.version===pack.latest_version?' again':' (upgrade from '+installed.version+')'):'Install '+pack.title+' '+pack.latest_version);install.id='owgDomainPackInstall';
          const run=button('Run pack report','secondary');run.id='owgDomainPackRun';run.disabled=!installed;
          const remove=button('Uninstall','secondary');remove.id='owgDomainPackUninstall';remove.disabled=!installed;
          const paramRow=el('div',null,'row');paramRow.style.alignItems='end';paramRow.append(...params);
          let reportSnapshot=null,reportTurn=null;
          let previewSnapshot=null,previewRequired=false,installing=false,previewing=false;const previewButton=button('Preview and test mapping','secondary');previewButton.id='owgDomainPackPreflight';
          const exportReport=button('Download report JSON','secondary');exportReport.id='owgDomainPackDownload';exportReport.disabled=true;
          const invalidate=()=>{turn++;reportSnapshot=null;reportTurn=null;previewSnapshot=null;exportReport.disabled=true;out.replaceChildren();};
          const edited=()=>{invalidate();install.disabled=installing||previewing||previewRequired;run.disabled=true;status.textContent='Inputs changed. Preview or install the new mapping.';};
          exportReport.onclick=()=>{
            if(!reportSnapshot||!current(reportTurn))return;
            download('owg-domain-pack-'+pack.pack_id+'-'+reportSnapshot.report.pack.version+'.json',
              JSON.stringify(reportSnapshot,null,2),'application/json');
          };
          const reviewHistory=button('Review saved configurations','secondary');reviewHistory.id='owgDomainPackHistory';reviewHistory.disabled=!installed;
          reviewHistory.onclick=async()=>{
            const t2=turn,h=++historyTurn;reviewHistory.disabled=true;
            historyOut.replaceChildren(el('div','Loading saved configurations…','muted'));
            try{
              const r=await getJSON(base+'/'+pack.pack_id+'/configurations');
              if(!current(t2)||h!==historyTurn)return;
              historyOut.replaceChildren(el('h4','Saved configurations'),el('div',
                'Setup snapshots only. Older entries may be unavailable. These do not reproduce historical events or verified outcomes.','muted'));
              for(const entry of [...r.entries].reverse()){
                const details=el('details');
                details.appendChild(el('summary',(entry.current?'Current':'Earlier')+' '+entry.version+' — '+entry.installed_at));
                details.appendChild(el('div','Definitions: '+entry.definitions_sha256,'muted'));
                if(entry.configuration_available){
                  const rows=[];
                  for(const [kind,roles] of Object.entries(entry.mapping))for(const [role,name] of Object.entries(roles))rows.push([kind==='object_types'?'Object type':'Activity',role,name]);
                  details.append(table(['Kind','Role','Mapped label'],rows),table(['Parameter','Value'],Object.entries(entry.parameters)));
                }else details.appendChild(el('div','Configuration unavailable: this older entry retained only version, date and digest.','muted'));
                historyOut.appendChild(details);
              }
            }catch(error){if(current(t2)&&h===historyTurn)historyOut.replaceChildren(el('div',error.message,'muted'));}
            finally{if(reviewHistory.isConnected)reviewHistory.disabled=!installs.installs.some(i=>i.pack_id===pack.pack_id);}
          };
          const actions=el('div',null,'row');actions.append(previewButton,install,run,remove,exportReport,reviewHistory);
          const portable=el('details');portable.id='owgDomainPackTemplate';
          const templateFile=input('owgDomainPackTemplateFile','file');templateFile.accept='.json,application/json';
          templateFile.setAttribute('aria-label','Portable domain pack setup file');
          const exportTemplate=button('Download installed setup only','secondary');exportTemplate.id='owgDomainPackTemplateExport';
          const importTemplate=button('Review setup file','secondary');importTemplate.id='owgDomainPackTemplateReview';
          const templateResult=el('div');templateResult.setAttribute('role','status');
          exportTemplate.disabled=!installed;importTemplate.disabled=true;
          let fileTurn=0;
          templateFile.onchange=()=>{fileTurn++;importTemplate.disabled=!templateFile.files?.length;templateResult.replaceChildren();};
          exportTemplate.onclick=async()=>{
            exportTemplate.disabled=true;
            try{
              const response=await getJSON(base+'/'+pack.pack_id+'/template');
              if(!exportTemplate.isConnected||generation!==state.generation)return;
              download('owg-domain-pack-setup-'+pack.pack_id+'.json',JSON.stringify(response,null,2),'application/json');
            }catch(error){if(exportTemplate.isConnected)templateResult.textContent=error.message;}
            finally{if(exportTemplate.isConnected)exportTemplate.disabled=!installs.installs.some(i=>i.pack_id===pack.pack_id);}
          };
          importTemplate.onclick=async()=>{
            if(installing||previewing||!templateFile.files?.length)return;
            const file=templateFile.files[0];
            if(file.size>131072){templateResult.textContent='Setup files must be at most 128 KiB.';return;}
            previewRequired=true;invalidate();const t2=turn,ft=++fileTurn;
            install.disabled=true;run.disabled=true;importTemplate.disabled=true;
            templateResult.textContent='Checking setup against exact labels in this log…';
            try{
              const raw=await file.text();
              if(!current(t2)||ft!==fileTurn)return;
              // Send the original JSON to the strict server parser. Parsing and
              // reserializing here could hide duplicate keys in the uploaded file.
              const response=await (await api(base+'/'+pack.pack_id+'/template/review',
                {method:'POST',headers:{'Content-Type':'application/json'},body:raw})).json();
              if(!current(t2)||ft!==fileTurn)return;
              if(response.pack_id!==pack.pack_id||response.version!==pack.latest_version||
                 response.installation_performed!==false)throw new Error('Unexpected setup review.');
              for(const [kind,setters] of Object.entries(templateSetters))
                for(const [role,set] of Object.entries(setters))set(response.suggested_mapping[kind][role]||'');
              for(const [name,i] of Object.entries(inputs))i.value=String(response.parameters[name]);
              edited();
              templateResult.replaceChildren(el('p','Candidate labels loaded, replacing the unsaved form only. Review every role; a matching name is not proof of meaning.'),
                table(['Role','Label in template','Rows in destination','Status'],response.roles.map(r=>[
                  r.kind+' / '+r.role+(r.required?' (required)':''),r.template_label??'Not mapped',r.destination_count,r.status.replaceAll('_',' ')])),
                el('p',response.missing_required_roles.length?'Map missing required roles: '+response.missing_required_roles.join(', ')+'.':'All required labels have exact candidates.'),
                ...(response.missing_optional_mapped_roles.length?[el('p','Previously mapped optional roles not found: '+response.missing_optional_mapped_roles.join(', ')+'. Review or explicitly leave unmapped.')]:[]),
                el('p','Run Preview and test mapping before installing. The file grants no authority.','muted'));
            }catch(error){if(current(t2)&&ft===fileTurn)templateResult.textContent=error.message;}
            finally{if(importTemplate.isConnected&&ft===fileTurn)importTemplate.disabled=!templateFile.files?.length;}
          };
          portable.append(el('summary','Transfer a saved setup between logs'),
            el('p','Setup files contain mapped label names and parameters, not case evidence, source IDs or approval tokens. Labels can still be sensitive. Import replaces unsaved form values only.','muted'),
            exportTemplate,field('Setup JSON file',templateFile),importTemplate,templateResult);
          const assumptions=el('ul');assumptions.className='muted';pack.assumptions.forEach(a=>assumptions.appendChild(el('li',a)));
          form.replaceChildren(field('Domain pack',chooser),el('h4',pack.title+' '+pack.latest_version),el('div',pack.description,'muted'),table(['Kind','Role','Name in this log'],rows),paramRow,actions,portable,el('div','Report downloads include supplied case/object examples and mapped labels. Save and share them only where authorized.','muted'),el('h4','Assumptions'),assumptions);
          status.textContent=(installed?'Installed: '+installed.version+' on '+String(installed.installed_at).slice(0,10)+'.':'Not installed on this log.')+(installs.names_truncated?' Suggestions show the 1,000 most frequent labels; enter an exact label for others.':'');
          const proposedSetup=()=>{
            const parameters={};for(const [k,i] of Object.entries(inputs)){
              if(i.value===''||!i.checkValidity())throw new Error('Enter valid parameters before previewing or installing.');
              parameters[k]=Number(i.value);
            }
            const basis=installs.installs.find(i=>i.pack_id===pack.pack_id);
            if(basis&&!/^[a-f0-9]{64}$/.test(basis.installation_token||''))throw new Error('Installation review is unavailable. Reload setup.');
            return {version:pack.latest_version,mapping:packMapping(pack,choices),parameters,expected_installation:basis?basis.installation_token:null};
          };
          previewButton.onclick=async()=>{
            if(installing||previewing)return;previewRequired=true;previewing=true;invalidate();const t2=++turn;previewButton.disabled=true;install.disabled=true;run.disabled=true;
            out.replaceChildren(el('p','Testing unsaved mapping on the retained log…','muted'));
            try{
              const proposed=proposedSetup();
              const response=await (await post(base+'/'+pack.pack_id+'/preflight',proposed)).json();
              if(!current(t2))return;
              if(response.log_id!==logId||response.pack.pack_id!==pack.pack_id||response.pack.version!==pack.latest_version||
                 !/^[a-f0-9]{64}$/.test(response.preview_token||''))throw new Error('Unexpected preview reference.');
              previewSnapshot={response,proposed};
              const parts=[el('h4','Read-only mapping trial'),el('p','Retained revision '+response.log_revision+' · '+response.retained_events+' events · '+response.retained_objects+' objects. Nothing installed.'),
                table(['Role kind','Role','Exact mapped name','Recorded rows'],Object.entries(response.role_counts).flatMap(([kind,roles])=>roles.map(x=>[kind,x.role,x.name,x.recorded_count]))),
                el('p','Projected metric library: '+response.projected_metric_library_size+' / '+response.metric_library_limit+
                  ' · '+(response.installable?'No detected installation blockers.':'Installation blocked: '+response.installation_blockers.join(', ')+'.')),
                ...(response.metric_name_collisions.length?[el('p','Existing unowned metric names: '+response.metric_name_collisions.join(', '),'note')]:[])];
              if(response.definition_changes){
                const changes=response.definition_changes;
                parts.push(el('h4','Exact definition changes'),table(['Section','Unchanged','Added','Removed'],
                  Object.entries(changes).filter(([k])=>k!=='reference_model').map(([k,v])=>[k,v.unchanged,v.added,v.removed])),
                  el('p','Reference model: '+(changes.reference_model.changed?'changed':'unchanged')));
              }else parts.push(el('p','Previous definitions are unavailable for exact comparison.','note'));
              if(response.trial){
                const v=packReportRows(response.trial);
                parts.push(el('h4','Trial case metrics'),table(['Metric','Object type','Cases','Median','90th percentile','With a value'],v.metrics),
                  el('h4','Trial compliance rules'),table(['Object type','Rule','Applies to','Violating','Unknown'],v.compliance),
                  ...(v.objectRules.length?[el('h4','Trial object rules'),table(['Rule','Applies to','Violating'],v.objectRules)]:[]),
                  el('h4','Trial reference model'),el('div',v.model,'note'));
              }else parts.push(el('p','Trial analytics unavailable within the population bound. Setup checks only.','note'));
              if(response.trial?.not_applicable?.length)parts.push(el('p','Not applicable: '+response.trial.not_applicable.map(x=>x.section+' '+(x.index+1)+' (needs '+x.unmapped_role+')').join(', '),'muted'));
              parts.push(el('p',response.interpretation,'muted'));
              const savePreview=button('Download preview JSON','secondary');
              savePreview.onclick=()=>{if(current(t2)&&previewSnapshot)download('owg-domain-pack-preflight-'+pack.pack_id+'.json',JSON.stringify(response,null,2),'application/json');};
              parts.push(savePreview);out.replaceChildren(...parts);
              status.textContent=response.installable?'Preview ready. Install will recheck this exact setup and retained revision.':'Preview found installation blockers; correct the setup.';
            }catch(error){if(current(t2)){out.replaceChildren(el('p',error.message,'note'));status.textContent='Preview unavailable.';}}
            finally{previewing=false;if(previewButton.isConnected){previewButton.disabled=false;install.disabled=previewRequired&&(!previewSnapshot||!previewSnapshot.response.installable);}}
          };
          install.onclick=async()=>{
            if(installing||previewing||(previewRequired&&!previewSnapshot))return;
            const preview=previewSnapshot;installing=true;previewButton.disabled=true;invalidate();const t2=++turn;install.disabled=true;run.disabled=true;historyTurn++;historyOut.replaceChildren();
            try{
              const proposed=proposedSetup();
              if(preview){
                if(JSON.stringify(proposed)!==JSON.stringify(preview.proposed))throw new Error('Setup changed; rerun preview.');
                proposed.expected_preview=preview.response.preview_token;
              }
              const r=await (await post(base+'/'+pack.pack_id,proposed)).json();
              // Keep the completed save's basis even if later inputs invalidated its display.
              installs.installs=[...installs.installs.filter(i=>i.pack_id!==pack.pack_id),r];
              refreshAnalysisPanels();
              previewRequired=false;
              if(!current(t2))return;
              run.disabled=remove.disabled=reviewHistory.disabled=exportTemplate.disabled=false;
              status.textContent=({installed:'Installed',upgraded:'Upgraded from '+r.previous_version+' to',reconfigured:'Reinstalled'}[r.change])+' '+r.version+'. '+r.metric_ids.length+' case metrics were added to this log’s metric library.'+(r.not_applicable.length?' '+r.not_applicable.length+' definitions do not apply without their optional roles.':'');
            }catch(error){if(current(t2))status.textContent=error.message;}
            finally{installing=false;if(install.isConnected){previewButton.disabled=false;install.disabled=previewRequired;}}
          };
          run.onclick=async()=>{
            invalidate();const t2=++turn;run.disabled=true;out.replaceChildren(el('div','Running…','muted'));
            try{
              const r=await getJSON(base+'/'+pack.pack_id+'/report');
              if(!current(t2))return;
              reportTurn=t2;
              reportSnapshot={format:'openworkgraph.domain-pack-report-snapshot.v1',
                generated_at:new Date().toISOString(),report:r};
              exportReport.disabled=false;
              const v=packReportRows(r);
              out.replaceChildren(el('div',r.pack.title+' '+r.pack.version+' applied through your mapping.','muted'),
                el('div','Saved parameters: '+Object.entries(r.parameters).map(([name,value])=>
                  (pack.parameters.find(p=>p.name===name)?.label||name)+': '+value).join('; '),'muted'),
                el('h4','Case metrics'),table(['Metric','Object type','Cases','Median','90th percentile','With a value'],v.metrics),
                el('h4','Compliance rules'),table(['Object type','Rule','Applies to','Violating','Unknown'],v.compliance),
                ...(v.objectRules.length?[el('h4','Object rules'),table(['Rule','Applies to','Violating'],v.objectRules)]:[]),
                el('h4','Reference object model'),el('div',v.model,'note'),
                ...(v.notApplicable.length?[el('div','Not applicable with this mapping: '+v.notApplicable.join(', ')+'.','muted')]:[]),
                el('div',r.interpretation,'muted'));
            }catch(error){if(current(t2))out.replaceChildren(el('div',error.message,'muted'));}
            finally{if(current(t2))run.disabled=false;}
          };
          remove.onclick=async()=>{
            invalidate();const t2=++turn;remove.disabled=true;run.disabled=true;historyTurn++;historyOut.replaceChildren();
            try{
              const basis=installs.installs.find(i=>i.pack_id===pack.pack_id);
              if(!basis||!/^[a-f0-9]{64}$/.test(basis.installation_token||''))throw new Error('Installation review is unavailable. Reload setup before removing.');
              const r=await (await api(base+'/'+pack.pack_id+'?expected_installation='+encodeURIComponent(basis.installation_token),{method:'DELETE'})).json();
              refreshAnalysisPanels();
              if(!current(t2))return;
              installs.installs=installs.installs.filter(i=>i.pack_id!==pack.pack_id);
            run.disabled=reviewHistory.disabled=exportTemplate.disabled=true;out.replaceChildren();status.textContent='Uninstalled '+r.version+'; '+r.metrics_removed+' pack case metrics were removed.';
            }catch(error){if(current(t2)){status.textContent=error.message;remove.disabled=false;}}
          };
        };
        // Switching packs drops any answer still on its way for the previous one.
        chooser.onchange=()=>{turn++;historyTurn++;historyOut.replaceChildren();out.replaceChildren();show();};
        show();
      }catch(error){if(current(t))status.textContent=error.message;}
      finally{if(current(t))setup.disabled=false;}
    };
    return box;
  }
  const sections=Object.freeze({domainPackSection});
  window.__owgEventLogDomainPackModel=Object.freeze({packMapping,packGuess});
  window.owgEventLogDomainPacks={bind};
  window.owgDashboardModules?.publishContract?.('event-log','event-log-domain-packs-v1',window.owgEventLogDomainPacks);
})();
