/* Event-log organization and compliance: handovers, shared cases and
 * discovered roles between resources, and compliance rule checks. Split
 * from event_log_workspace.js without behavior change. The workspace binds
 * its shared helpers through the versioned event-log-organization-v1
 * contract; this file has no other access to workspace state. */
(function(){
  'use strict';
  // Workspace helpers, bound by the event-log workspace before rendering.
  let activityLabelLookup,api,button,download,duration,el,field,getJSON,input,logPath,pct,section,select,show,state,table;
  const KIT=["activityLabelLookup","api","button","download","duration","el","field","getJSON","input","logPath","pct","section","select","show","state","table"];
  function bind(kit){
    const missing=KIT.filter(name=>!kit||kit[name]===undefined);
    if(missing.length)throw new Error('Event-log workspace helpers missing: '+missing.join(', '));
    ({activityLabelLookup,api,button,download,duration,el,field,getJSON,input,logPath,pct,section,select,show,state,table}=kit);
    return sections;
  }
  function organizationSection(inspection){
    const box=section('Who hands work to whom');box.id='owgEventLogOrganization';
    box.appendChild(el('div','Handovers and shared cases between the resources in this log. Resources are shown as Resource 01, 02… unless you choose to show names. No speed, waiting time or performance score is calculated for anyone.','muted'));
    const namesLabel=el('label');namesLabel.style.cssText='display:flex;gap:6px;align-items:center';
    const names=input('owgEventLogOrgNames','checkbox');namesLabel.append(names,document.createTextNode(' Show resource names from the log'));
    const run=button('Show handovers','secondary');run.id='owgEventLogOrgRun';
    const rolesRun=button('Discover roles','secondary');rolesRun.id='owgEventLogRolesRun';
    const threshold=input('owgEventLogRolesThreshold','number');threshold.value='0.65';threshold.min='0.01';threshold.max='0.99';threshold.step='0.01';
    const network=button('Download network (GraphML)','secondary');network.id='owgEventLogOrgGraphml';
    const row=el('div',null,'row');row.style.alignItems='end';row.append(namesLabel,run,field('Role similarity threshold',threshold),rolesRun,network);
    const out=el('div');out.id='owgEventLogOrgResults';out.setAttribute('role','status');
    const evidence=el('div');evidence.id='owgEventLogOrgCaseReview';
    box.append(row,out,evidence);
    let request=0;
    const clear=()=>{request++;out.replaceChildren();evidence.replaceChildren();};
    names.addEventListener('change',clear);threshold.addEventListener('input',clear);
    // The same network for Gephi, yEd or Cytoscape; pseudonymous unless names are shown.
    network.onclick=async()=>{
      try{
        network.disabled=true;
        const response=await api(logPath('organization.graphml',{names:names.checked?'shown':'pseudonymous'}));
        download(state.logId+'-resources.graphml',await response.text(),'application/graphml+xml');
        out.replaceChildren(el('div','Downloaded the resource network ('+(response.headers.get('X-OWG-Network')||'').replace(/; /g,', ')+'). It opens in Gephi, yEd and Cytoscape. '+(names.checked?'It contains resource names from the log.':'Resources are pseudonymous in the file.'),'muted'));
      }catch(error){out.textContent=error.message;}
      finally{network.disabled=false;}
    };
    function reviewCases(kind,pair,report,current){
      const panel=el('div');
      const titles={handover:'Handover',return:'Return handover',shared:'Shared cases'};
      const heading=el('h4',titles[kind]+' · '+pair.join(kind==='shared'?' + ':' → '));heading.tabIndex=-1;
      const message=el('div',null,'muted');message.setAttribute('role','status');
      const rows=el('div'),nav=el('div',null,'row');
      const first=button('First case page','secondary'),next=button('Next case page','secondary');
      nav.append(first,next);panel.append(heading,message,rows,nav);
      evidence.replaceChildren(panel);heading.focus();
      const valid=()=>current()&&names.checked&&panel.isConnected;
      let cursor=null;
      async function load(after){
        first.disabled=next.disabled=true;rows.replaceChildren();message.textContent='Loading cases…';
        try{
          const endpoint='/v1/event-logs/'+encodeURIComponent(state.logId)+'/organization/cases?case_type='+encodeURIComponent(report.case_notion);
          const found=await (await api(endpoint,{method:'POST',headers:{'Content-Type':'application/json'},
            body:JSON.stringify({names:'shown',kind,resources:pair,cohort:report.cohort,after,limit:30})})).json();
          if(!valid())return;
          cursor=found.next_after;
          message.textContent=found.selected_cases.toLocaleString()+' matching cases. Showing '+found.cases.length+' on this page.';
          if(found.cases.length){
            rows.appendChild(table(['Case',...(kind==='shared'?[]:['Matches in case'])],found.cases.map(item=>{
              const open=button(item.case_id,'secondary');open.style.cssText='white-space:pre-wrap;overflow-wrap:anywhere;max-width:100%';
              open.setAttribute('aria-label','Open case '+item.case_id);
              open.onclick=()=>{if(valid())inspection.open(item.case_id);};
              return [open,...(kind==='shared'?[]:[item.matches])];
            })));
          }
          first.disabled=after===null;next.disabled=cursor===null;
        }catch(error){
          if(!valid())return;
          message.textContent=error.message;
          const retry=button('Retry loading cases','secondary');retry.onclick=()=>load(after);rows.appendChild(retry);
        }
      }
      first.onclick=()=>load(null);next.onclick=()=>load(cursor);load(null);
    }
    rolesRun.onclick=async()=>{
      const generation=state.generation,ticket=++request;
      try{
        rolesRun.disabled=true;evidence.replaceChildren();out.replaceChildren(el('div','Grouping resources by the activities they perform…','muted'));
        const cutoff=Number(threshold.value);
        if(!(cutoff>0&&cutoff<1))throw new Error('Choose a role similarity threshold above 0 and below 1.');
        const r=await getJSON(logPath('roles',{names:names.checked?'shown':'pseudonymous',threshold:cutoff}));
        if(generation!==state.generation||ticket!==request)return;
        if(!r.roles.length){
          out.textContent=r.coverage.events_with_resource
            ? 'No events fall within both the resource and activity analysis limits. Try a narrower case filter.'
            : 'No events in the selected cases have a resource label.';
          return;
        }
        out.replaceChildren(
          el('p',r.roles.length+' roles from '+r.coverage.resources_represented+' resources whose activity mixes correlate at '+r.threshold+' or more.','muted'),
          el('p','Coverage: '+Number(r.coverage.events_represented).toLocaleString()+' of '+
            Number(r.coverage.events_with_resource).toLocaleString()+' events with a resource, '+
            Number(r.coverage.resources_represented).toLocaleString()+' of '+Number(r.coverage.resources).toLocaleString()+' resources, and '+
            Number(r.coverage.activities_represented).toLocaleString()+' of '+Number(r.coverage.activities).toLocaleString()+' activities.','muted'),
          table(['Role','Members','Events','Main activities','Only this role'],r.roles.map(x=>[x.role,x.members.join(', '),Number(x.events).toLocaleString(),
            x.activity_mix.slice(0,4).map(a=>a.activity+' '+Math.round(a.share*100)+'%').join(', '),x.exclusive_activities.join(', ')||'\u2014'])),
          el('div','“Only this role” checks every resource label in the selected cases. '+r.interpretation,'muted'));
      }catch(error){if(generation===state.generation&&ticket===request)out.textContent=error.message;}
      finally{rolesRun.disabled=false;}
    };
    run.onclick=async()=>{
      const generation=state.generation,ticket=++request;
      const current=()=>generation===state.generation&&ticket===request&&box.isConnected;
      try{
        evidence.replaceChildren();out.replaceChildren(el('div','Reading resources…','muted'));
        const r=await getJSON(logPath('organization',{names:names.checked?'shown':'pseudonymous'}));
        if(!current())return;
        if(!r.resources.length){out.replaceChildren(el('div','This log has no resource column values to analyse.','muted'));return;}
        const m=r.activity_resource_matrix,named=new Set(r.resources.map(item=>item.resource));
        const count=(kind,pair,n)=>{
          if(r.names!=='shown'||!pair.every(label=>named.has(label)))return n.toLocaleString();
          const open=button(n.toLocaleString(),'secondary');
          open.setAttribute('aria-label','Review '+kind+' cases for '+pair.join(kind==='shared'?' + ':' → '));
          open.setAttribute('aria-controls',evidence.id);
          open.onclick=()=>reviewCases(kind,pair,r,current);
          return open;
        };
        out.replaceChildren(
          el('div',Number(r.coverage.events_with_resource).toLocaleString()+' of '+Number(r.coverage.events).toLocaleString()+' events name a resource; '+Number(r.cases_with_handover).toLocaleString()+' cases contain a handover.'+(r.resources_truncated?' Less active resources are grouped as “Other resources”.':''),'muted'),
          table(['From','To','Handovers','Cases'],r.handover_of_work.slice(0,25).map(h=>[h.from,h.to,Number(h.handovers).toLocaleString(),count('handover',[h.from,h.to],h.cases)])),
          ...(r.subcontracting&&r.subcontracting.length?[el('h4','Subcontracting: work passed to another resource and straight back'),table(['From','To and back','Times','Cases'],r.subcontracting.slice(0,25).map(s=>[s.from,s.to,Number(s.times).toLocaleString(),count('return',[s.from,s.to],s.cases)]))]:[]),
          table(['Resources','Shared cases'],r.working_together.slice(0,25).map(w=>[w.resources.join(' + '),count('shared',w.resources,w.shared_cases)])),
          table(['Activity',...m.resources.slice(0,10)],m.activities.slice(0,15).map((a,i)=>[a,...m.events[i].slice(0,10).map(n=>n?Number(n).toLocaleString():'')])),
          el('div',r.interpretation+(r.working_together_excluded_cases?' '+r.working_together_excluded_cases+' cases with very many resources are left out of shared-case pairs.':''),'muted'));
      }catch(error){if(generation===state.generation&&ticket===request)out.textContent=error.message;}
    };
    return box;
  }


  const COMPLIANCE_TEMPLATES=[['response','Every A is eventually followed by B'],['chain_response','Every A is immediately followed by B'],['precedence','Every B needs an earlier A'],['response_within','Every A is followed by B within N hours'],['segregation_of_duties','A and B are done by different people'],['not_coexistence','A and B never happen in the same case'],['existence','A happens a set number of times']];
  // Builds one compliance rule from form values; throws a readable error.
  function complianceRule(values){
    const rule={template:values.template,a:values.a};
    if(!rule.a||Array.from(rule.a).length>200)throw new Error('Choose activity A with at most 200 characters.');
    if(values.template==='existence'){
      const min=values.min===''?0:Number(values.min),max=values.max===''?null:Number(values.max);
      if(!Number.isInteger(min)||min<0||(max!==null&&(!Number.isInteger(max)||max<min)))throw new Error('Enter whole numbers with the maximum at least the minimum.');
      if(min===0&&max===null)throw new Error('Set a minimum above 0 or a maximum.');
      rule.min=min;if(max!==null)rule.max=max;return rule;
    }
    rule.b=values.b;if(!rule.b||Array.from(rule.b).length>200||rule.b===rule.a)throw new Error('Choose a different activity B with at most 200 characters.');
    if(values.template==='response_within'){const h=Number(values.hours);if(!(h>0))throw new Error('Enter the time limit in hours.');rule.seconds=Math.round(h*3600);}
    return rule;
  }

  function complianceSection(activityNames,inspection){
    const box=section('Compliance rules');box.id='owgEventLogCompliance';
    box.appendChild(el('div','Check cases against rules such as "every order is approved before payment" or "the person who creates a purchase order does not approve it". Results describe this log; they are not an audit or legal finding, and no names are shown.','muted'));
    const template=select('owgComplianceTemplate',COMPLIANCE_TEMPLATES);
    const options=activityNames.slice(0,500).map(x=>[x,x]);
    const a=select('owgComplianceA',options),b=select('owgComplianceB',options);if(options.length>1)b.selectedIndex=1;
    const exactA=input('owgComplianceAExact','text','Exact activity A (optional)'),exactB=input('owgComplianceBExact','text','Exact activity B (optional)');
    exactA.maxLength=exactB.maxLength=400;
    const lookupA=activityLabelLookup(exactA,{id:part=>'owgComplianceA'+part,subject:'compliance activity A'});
    const lookupB=activityLabelLookup(exactB,{id:part=>'owgComplianceB'+part,subject:'compliance activity B'});
    exactA.addEventListener('input',lookupA.reset);exactB.addEventListener('input',lookupB.reset);
    a.addEventListener('change',()=>{exactA.value='';lookupA.reset();});b.addEventListener('change',()=>{exactB.value='';lookupB.reset();});
    const hours=input('owgComplianceHours','number');hours.min='0';hours.step='any';
    const min=input('owgComplianceMin','number');min.min='0';min.step='1';const max=input('owgComplianceMax','number');max.min='0';max.step='1';
    const add=button('Add rule','secondary');add.id='owgComplianceAdd';
    const run=button('Check rules');run.id='owgComplianceRun';run.disabled=true;
    const f={b:field('Activity B',b),exactB:field('Exact activity B',exactB),lookupB:lookupB.wrap,hours:field('Within (hours)',hours),min:field('At least',min),max:field('At most',max)};
    const sync=()=>{const t=template.value;show(f.b,t!=='existence');show(f.exactB,t!=='existence');show(f.lookupB,t!=='existence');show(f.hours,t==='response_within');show(f.min,t==='existence');show(f.max,t==='existence');};
    template.onchange=sync;sync();
    const row=el('div',null,'row');row.style.alignItems='end';row.append(field('Rule',template),field('Activity A',a),field('Exact activity A',exactA),lookupA.wrap,...Object.values(f),add);
    const pending=el('div');pending.id='owgComplianceRules';
    const message=el('div',null,'muted');message.id='owgComplianceStatus';message.setAttribute('role','status');
    const out=el('div');out.id='owgComplianceResults';
    const review=el('div');review.id='owgComplianceViolations';
    const confidence=input('owgComplianceConfidence','number');confidence.min='50';confidence.max='100';confidence.step='1';confidence.value='95';
    const support=input('owgComplianceSupport','number');support.min='0';support.max='100';support.step='1';support.value='10';
    const suggest=button('Suggest rules from this log','secondary');suggest.id='owgComplianceSuggest';
    const suggestions=el('div');suggestions.id='owgComplianceSuggestions';
    const suggestRow=el('div',null,'row');suggestRow.style.alignItems='end';
    suggestRow.append(field('Followed by at least (% of cases)',confidence),field('Applies to at least (% of cases)',support),suggest);
    box.append(row,suggestRow,suggestions,pending,run,message,out,review);
    const rules=[];const generation=state.generation;
    const endpoint='/v1/event-logs/'+encodeURIComponent(state.logId)+'/compliance';
    const post=(suffix,body)=>api(endpoint+suffix,{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify(body)}).then(response=>response.json());
    let checkTurn=0,reviewTurn=0;
    function reviewViolations(result,scope){
      const ticket=++reviewTurn;
      const current=()=>ticket===reviewTurn&&generation===state.generation;
      const heading=el('h4','Violations of '+result.description);heading.tabIndex=-1;
      const status=el('div');status.setAttribute('role','status');
      const rows=el('div');
      const previous=button('Previous page','secondary'),next=button('Next page','secondary');
      const controls=el('div',null,'row');controls.append(previous,next);
      review.replaceChildren(heading,status,rows,controls);
      heading.focus();
      const cursors=[null];
      let page=0,nextAfter=null;
      async function load(index){
        previous.disabled=next.disabled=true;
        status.textContent='Loading violations…';
        try{
          const response=await post('/violations',{...scope,rule:result.rule,after:cursors[index]});
          if(!current())return;
          page=index;nextAfter=response.next_after;
          status.textContent=Number(response.violating_cases).toLocaleString()+' violations. Showing '+response.cases.length+' cases on this page.';
          rows.replaceChildren(response.cases.length?table(['Case','Reason','Evidence'],response.cases.map(item=>{
            const open=button('Open case','secondary');open.setAttribute('aria-label','Open case '+item.case_id);
            open.onclick=()=>inspection.open(item.case_id);
            return [item.case_id,item.detail,open];
          })):el('div','No violations on this page.','muted'));
        }catch(error){if(current())status.textContent=error.message;}
        finally{if(current()){previous.disabled=page===0;next.disabled=nextAfter===null;}}
      }
      previous.onclick=()=>load(page-1);
      next.onclick=()=>{cursors[page+1]=nextAfter;load(page+1);};
      load(0);
    }
    suggest.onclick=async()=>{
      try{
        const body={min_confidence:Number(confidence.value)/100,min_support:Number(support.value)/100};if(state.caseType)body.case_type=state.caseType;
        const r=await post('/discover',body);
        if(generation!==state.generation)return;
        const same=(x,y)=>JSON.stringify(x)===JSON.stringify(y);
        const rows=r.candidates.map(c=>{
          const take=button('Add','secondary');take.setAttribute('aria-label','Add suggested rule: '+c.description);
          take.onclick=()=>{if(rules.length>=20){message.textContent='Check at most 20 rules at once.';return;}if(!rules.some(x=>same(x,c.rule)))rules.push(c.rule);drawPending();};
          return [c.description,pct(c.confidence)+' ['+pct(c.confidence_ci95[0])+', '+pct(c.confidence_ci95[1])+']',pct(c.support),Number(c.violating_cases).toLocaleString(),take];});
        suggestions.replaceChildren(el('div',r.candidates.length+' suggestions from '+Number(r.cases).toLocaleString()+' cases'+(r.activities_truncated?' (the '+r.activities_considered+' most frequent of '+r.activities_in_log+' activities)':'')+'. '+r.interpretation,'muted'),
          r.candidates.length?table(['Suggested rule','Followed by (95% CI)','Applies to','Violating cases',''],rows):el('div','No rule meets these thresholds. Lower them to see more.','muted'));
      }catch(error){suggestions.replaceChildren(el('div',error.message,'muted'));}
    };
    const label=r=>({response:'every '+r.a+' is eventually followed by '+r.b,chain_response:'every '+r.a+' is immediately followed by '+r.b,precedence:'every '+r.b+' needs an earlier '+r.a,response_within:'every '+r.a+' is followed by '+r.b+' within '+duration(r.seconds),segregation_of_duties:r.a+' and '+r.b+' are done by different people',not_coexistence:r.a+' and '+r.b+' never happen together',existence:r.a+' happens '+(r.max===undefined?'at least '+r.min:r.min===r.max?'exactly '+r.min:r.min+'–'+r.max)+' times'}[r.template]);
    function drawPending(){
      ++checkTurn;++reviewTurn;out.replaceChildren();review.replaceChildren();
      pending.replaceChildren(rules.length?table(['Rule',''],rules.map((r,i)=>{const del=button('Remove','secondary');del.setAttribute('aria-label','Remove rule '+label(r));del.onclick=()=>{rules.splice(i,1);drawPending();};return [label(r),del];})):el('div','No rules added yet.','muted'));
      run.disabled=!rules.length;
    }
    drawPending();
    add.onclick=()=>{try{if(rules.length>=20)throw new Error('Check at most 20 rules at once.');rules.push(complianceRule({template:template.value,a:exactA.value||a.value,b:exactB.value||b.value,hours:hours.value,min:min.value,max:max.value}));message.textContent='';drawPending();}catch(error){message.textContent=error.message;}};
    run.onclick=async()=>{
      const ticket=++checkTurn;
      const current=()=>ticket===checkTurn&&generation===state.generation;
      ++reviewTurn;review.replaceChildren();out.replaceChildren();
      try{
        const scope=state.caseType?{case_type:state.caseType}:{};
        const r=await post('',{...scope,rules});
        if(!current())return;
        const rows=r.results.map(res=>{
          const keep=button('Save as signal','secondary');keep.setAttribute('aria-label','Save as signal: '+res.description);
          keep.onclick=async()=>{if(!current())return;try{const sig={name:res.description.slice(0,120),when:{kind:'compliance',rule:res.rule}};if(state.caseType)sig.case_type=state.caseType;
            await api('/v1/event-logs/'+encodeURIComponent(state.logId)+'/signals',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(sig)});if(current())message.textContent='Saved as a signal.';}catch(error){if(current())message.textContent=error.message;}};
          const rate=res.violation_rate===null?'—':pct(res.violation_rate)+' ['+pct(res.violation_rate_ci95[0])+', '+pct(res.violation_rate_ci95[1])+']';
          const actions=el('div',null,'row');
          if(res.violating_cases){
            const browse=button('Review violations','secondary');browse.setAttribute('aria-label','Review violations of '+res.description);
            browse.onclick=()=>{if(current())reviewViolations(res,scope);};
            actions.append(browse);
          }
          actions.append(keep);
          return [res.description,Number(res.activated_cases).toLocaleString(),Number(res.violating_cases).toLocaleString(),rate,res.unknown_cases?Number(res.unknown_cases).toLocaleString():'—',res.violating_case_examples.slice(0,5).map(e=>e.case_id).join(', '),actions];});
        out.replaceChildren(el('div',r.rules_with_violations+' of '+r.results.length+' rules have violations.','muted'),
          table(['Rule','Cases it applies to','Violating cases','Violation rate (95% CI)','Unknown','Example cases',''],rows),el('div',r.interpretation,'muted'));
      }catch(error){if(current())out.replaceChildren(el('div',error.message,'muted'));}
    };
    return box;
  }

  const sections=Object.freeze({organizationSection,complianceSection});
  window.owgEventLogOrganization={bind};
  // Pure rule builder, for direct checks.
  window.__owgEventLogOrganizationModel=Object.freeze({complianceRule});
  window.owgDashboardModules?.publishContract?.('event-log','event-log-organization-v1',window.owgEventLogOrganization);
})();
