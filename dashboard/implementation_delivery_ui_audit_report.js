/* Read-only filtered private audit views and remediation editor.
 * Render bounded pages; the full frozen population is always exported.
 */
import * as audit from './implementation_delivery_audit.js';
import * as remediation from './implementation_delivery_remediation.js';
import {node,box,button,check,field,status,select,input,table,downloadJson,pinnedFile} from './implementation_delivery_ui_common.js';
const PAGE=25;
const LABELS={
  retained_attempt_count:'Retained attempts',
  reviewed_attempt_count:'Reviewed attempts',
  reviewed_unique_grade_reconciled_count:'Reviewed attempts with unique matching original grade',
  reviewed_without_unique_grade_count:'Reviewed attempts without unique matching original grade',
  reviewed_native_custody_count:'Reviewed attempts with native custody',
  reviewed_source_custody_count:'Reviewed attempts with source custody',
  reviewed_dual_custody_consistency_count:'Reviewed attempts with consistent retained dual custody',
  declared_usable_attempt_count:'Declared usable attempts',
  declared_usable_without_dual_custody_consistency_count:'Declared usable attempts without consistent dual custody',
  attempts_with_audit_issues:'Attempts with audit issues',
  planned_opportunity_count:'Planned opportunities',
  no_retained_attempt_count:'Planned opportunities with no retained attempt',
  declared_usable_opportunity_count:'Declared usable opportunities',
  declared_usable_opportunity_without_dual_custody_consistency_count:'Declared usable opportunities without consistent dual custody',
  declared_usable_unknown_count:'Opportunities with unresolved usable-skill status',
  incomplete_attempt_inventory_opportunity_count:'Opportunities with incomplete declared attempt inventory'
};
const ATTEMPT_METRICS=Object.keys(LABELS).slice(0,10),OPPORTUNITY_METRICS=Object.keys(LABELS).slice(10);
const human=v=>v.replaceAll('_',' ');
const stateLabel={
  no_reviewed_attempts:'No reviewed attempts in the frozen ledger',
  review_archive_gaps:'Original review archive gaps',
  custody_review_required:'Custody evidence review required',
  retained_review_and_custody_consistent:'Retained review and custody documents consistent'
};
function yes(v){return v===null?'Unknown':v?'Yes':'No';}
function metricsTable(fields,totals,native,owg){
  return table(['Evidence coverage metric','Entire cohort','Native AI','AI + OWG'],fields.map(k=>[LABELS[k],totals[k],native[k],owg[k]]));
}
function paginated(host,rows,render){
  const navigation=node('div'),contents=node('div'),previous=button('Previous page'),next=button('Next page'),label=status('');
  let page=0,all=rows;
  function draw(){
    const pages=Math.max(1,Math.ceil(all.length/PAGE));
    page=Math.max(0,Math.min(page,pages-1));
    previous.disabled=page===0;next.disabled=page+1>=pages;
    label.textContent=all.length+' matching rows · page '+(page+1)+' of '+pages;
    contents.replaceChildren();render(contents,all.slice(page*PAGE,(page+1)*PAGE));
  }
  previous.onclick=()=>{page--;draw();};next.onclick=()=>{page++;draw();};
  navigation.append(previous,next,label);host.append(navigation,contents);draw();
  return {setRows(rows){all=rows;page=0;draw();}};
}
function attemptDetails(host,row){
  host.replaceChildren();
  if(!row)return;
  host.append(node('h4','Attempt '+row.attempt_id),node('p',row.unit_id+' / '+row.arm+' / '+row.truth_id+' / '+row.importance),
    table(['Retained attempt fact','Result'],[
      ['Status',human(row.attempt_status)],['Declared usable skill',yes(row.declared_usable_skill)],
      ['Declared source outcome',yes(row.declared_source_outcome)],['Declared consequential wrong action',yes(row.declared_wrong_action)],
      ['Original applied grade uniquely reconciled',yes(row.exact_unique_applied_grade_reconciled)],
      ['Retained native custody present',yes(row.native_custody_present)],['Retained source custody present',yes(row.source_custody_present)],
      ['Retained dual custody consistency',yes(row.retained_dual_custody_consistency)]
    ]),
    node('p','Exact attempt pin: '+row.attempt_sha256),
    node('h4','Audit issue codes'),
    row.issues.length?table(['Issue'],row.issues.map(k=>[human(k)])):node('p','No listed audit issue in the supplied documents. This is not a passed case.'));
  for(const a of row.archives){
    const group=box('Archived blind item '+a.blind_id);
    group.append(node('p','Original packet pin: '+a.packet_pin),
      node('p','Original grade-return pin: '+(a.return_pin||'Not retained')),
      node('p','Retained grade lineage: '+human(a.review_state)));
    if(a.native){
      group.append(table(['Native evidence dimension','Retained status'],[
        ['Observation',human(a.native.status)],['All original artifacts matched',yes(a.native.all_original_artifacts_matched)],
        ['Exact output matches Stop digest',yes(a.native.exact_output_matches_stop)],
        ['Coverage gap count',a.native.coverage_gap_count],['Observed deviation count',a.native.observed_deviation_count]
      ]),node('p','Native inspection pin: '+a.native.receipt_pin),node('p','Native binding pin: '+a.native.binding_pin));
    }else group.append(node('p','Native custody not supplied for this archived item.'));
    if(a.source){
      group.append(table(['Source evidence dimension','Retained status'],[
        ['Source evidence',human(a.source.status)],['Baseline comparison',human(a.source.baseline_comparison)],
        ['Historical operation reported',yes(a.source.historical_operation_reported)],
        ['Local reference needs review',yes(a.source.retained_reference_needs_review)]
      ]),node('p','Source inspection pin: '+a.source.receipt_pin));
    }else group.append(node('p','Source custody not supplied for this archived item.'));
    host.append(group);
  }
}
function attemptTable(host,rows){
  const panel=box('Private attempt-level audit');
  const arm=select([['','Both arms'],['native','Native AI'],['owg','AI + OWG']],''),
    importance=select([['','All importance levels'],['critical','Critical'],['standard','Standard']],''),
    filter=select([['','All attempts'],['issue','Attempts with audit issues'],['missing','Reviewed without unique grade'],['custody','Reviewed without consistent dual custody'],['usable','Declared usable without consistent dual custody']],''),
    issue=select([['','Any issue'],...audit.AUDIT_ISSUES.map(k=>[k,human(k)])],''),
    search=input('','Opaque attempt / unit / truth ID',96),content=node('div'),detail=node('div');
  const pages=paginated(content,rows,(target,part)=>{
    const t=table(['Attempt','Scope','Ledger status','Matching grades','Dual custody','Issues'],[]);
    const body=t.querySelector('tbody');
    for(const row of part){
      const tr=node('tr'),control=button(row.attempt_id);
      control.onclick=()=>attemptDetails(detail,row);
      const first=node('td');first.append(control);tr.append(first);
      for(const value of [row.unit_id+' / '+row.arm+' / '+row.truth_id,human(row.attempt_status),row.matching_grade_archive_count,yes(row.retained_dual_custody_consistency),row.issues.length])
        tr.append(node('td',value));
      body.append(tr);
    }
    target.append(t);
  });
  function change(){
    const q=search.value.trim().toLowerCase();
    const selected=rows.filter(r=>(!arm.value||r.arm===arm.value)&&(!importance.value||r.importance===importance.value)&&
      (!issue.value||r.issues.includes(issue.value))&&(!q||[r.attempt_id,r.unit_id,r.truth_id].some(v=>v.toLowerCase().includes(q)))&&
      (!filter.value||filter.value==='issue'&&r.issues.length||filter.value==='missing'&&r.attempt_status==='reviewed'&&!r.exact_unique_applied_grade_reconciled||
        filter.value==='custody'&&r.attempt_status==='reviewed'&&!r.retained_dual_custody_consistency||
        filter.value==='usable'&&r.declared_usable_skill&&!r.retained_dual_custody_consistency));
    detail.replaceChildren();pages.setRows(selected);
  }
  for(const x of [arm,importance,filter,issue])x.onchange=change;search.oninput=change;
  panel.append(field('Filter by arm',arm),field('Filter by importance',importance),field('Attempt evidence status',filter),
    field('Audit issue code',issue),field('Search opaque IDs',search),content,detail);host.append(panel);
}
function opportunityTable(host,rows){
  const panel=box('Complete planned opportunity inventory');
  const choose=select([['','All planned opportunities'],['none','No retained attempt'],['unknown','Usable-skill status unresolved'],['gap','Declared usable without consistent dual custody'],['incomplete','Incomplete attempt inventory']],'');
  const content=node('div');
  const pages=paginated(content,rows,(target,part)=>target.append(table(
    ['Unit','Arm','Reference','Importance','Ledger status','Attempts','Declared usable','Consistent custody on usable attempt'],
    part.map(r=>[r.unit_id,r.arm,r.truth_id,r.importance,human(r.ledger_status),r.retained_attempt_count,
      yes(r.declared_usable_skill_ever),yes(r.any_declared_usable_attempt_with_dual_custody_consistency)]))));
  choose.onchange=()=>pages.setRows(rows.filter(r=>!choose.value||choose.value==='none'&&r.retained_attempt_count===0||
    choose.value==='unknown'&&r.declared_usable_skill_ever===null||choose.value==='gap'&&r.declared_usable_skill_ever===true&&!r.any_declared_usable_attempt_with_dual_custody_consistency||
    choose.value==='incomplete'&&!r.attempt_inventory_complete_declared));
  panel.append(field('Opportunity inventory filter',choose),content);host.append(panel);
}
export function renderAuditReport(host,value){
  host.replaceChildren();
  host.append(node('h3',stateLabel[value.audit_status]),node('p','The existing frozen delivery report remains unchanged. This audit reconciles retained document lineage and flags limitations; it is not a new quality gate, deployment approval, verified business outcome, or independent proof of client invocation.'),
    node('p','Exact whole-study audit pin: '+value.audit_sha256),
    node('p','Existing declared delivery decision: '+human(value.existing_declared_pilot_decision)),
    table(['Existing declared pilot gate','Unchanged disposition'],Object.entries(value.existing_declared_pilot_gates).map(([k,v])=>[human(k),human(v)])),
    node('h4','Attempt evidence coverage'),
    metricsTable(ATTEMPT_METRICS,value.totals.attempts,value.arms.native.attempts,value.arms.owg.attempts),
    node('h4','Planned opportunity coverage'),
    metricsTable(OPPORTUNITY_METRICS,value.totals.opportunities,value.arms.native.opportunities,value.arms.owg.opportunities),
    node('h4','Archived review dispositions'),
    table(['Archived item status','Count'],Object.entries(value.archive_review_states).map(([k,v])=>[human(k),v])),
    node('h4','Audit issue totals'),
    table(['Issue','Affected retained attempts'],Object.entries(value.totals.attempts.issue_counts).filter(([,n])=>n>0).map(([k,n])=>[human(k),n])));
  const repeats=box('Repeated exact artifacts across distinct attempts');
  for(const [code,groups] of Object.entries(value.repeated_artifacts)){
    repeats.append(node('p',human(code)+': '+groups.length+' repeated groups. Reuse requires independent review; this is not an accusation of invalid execution.'));
    if(groups.length){
      const area=node('div');
      paginated(area,groups,(target,part)=>target.append(table(['Exact artifact pin','Distinct retained attempt IDs'],
        part.map(g=>[g.artifact_pin,g.attempt_ids.join(', ')]))));
      repeats.append(area);
    }
  }
  host.append(repeats);
  const teams=box('Private team-level coverage'),teamChoice=select(value.teams.map(t=>[t.team_id,t.team_id]),value.teams[0]?.team_id),teamArea=node('div');
  function team(){
    teamArea.replaceChildren();const t=value.teams.find(x=>x.team_id===teamChoice.value);if(!t)return;
    const n=t.arms.native.attempts,b=t.arms.owg.attempts;
    const no=t.arms.native.opportunities,bo=t.arms.owg.opportunities;
    teamArea.append(table(['Attempt metric','Native AI','AI + OWG'],ATTEMPT_METRICS.map(k=>[LABELS[k],n[k],b[k]])),
      table(['Opportunity metric','Native AI','AI + OWG'],OPPORTUNITY_METRICS.map(k=>[LABELS[k],no[k],bo[k]])));
  }
  teamChoice.onchange=team;teams.append(field('Private team',teamChoice),teamArea);team();host.append(teams);
  attemptTable(host,value.attempts);opportunityTable(host,value.opportunities);
}
export function mountRemediation(host,{inputs,download}){
  const panel=box('Private remediation handoff');
  panel.append(node('p','Assign exact audit issue follow-up to authorized humans. Assignment or a declared review record does not resolve an issue, change an independent grade, or grant deployment approval. The next audit must be recomputed against original evidence.'));
  const begin=button('Derive complete remediation inventory'),save=button('Download PRIVATE remediation handoff'),
    confirm=check(),message=status('Derive the full issue inventory from this exact audit.'),workspace=node('div');
  let template=null,rows=[],busy=false,generation=0,disposed=false;
  function refresh(){
    if(disposed)return;
    begin.disabled=busy;save.disabled=busy||!template||!confirm.checked;
  }
  function invalidate(){
    generation++;confirm.checked=false;refresh();
  }
  function draw(){
    workspace.replaceChildren();if(!template)return;
    const filter=select([['','All priorities'],['urgent_review','Urgent review'],['review_required','Review required'],['evidence_followup','Evidence follow-up']],''),
      pageHost=node('div'),editor=node('div'),summary=status('');
    function show(item){
      editor.replaceChildren();
      const row=rows.find(r=>r.item_id===item.item_id);
      if(!row)return;
      const disposition=select(remediation.REMEDIATION_DISPOSITIONS.map(k=>[k,human(k)]),row.disposition),
        owner=input(row.owner_id||'','Opaque authorized review owner',96),
        pin=input(row.review_record_sha256||'','Independent review record SHA-256',64),apply=button('Retain declared remediation disposition'),local=status('');
      function toggle(){
        owner.disabled=disposition.value==='unassigned';
        pin.disabled=!['independently_reviewed','not_applicable_declared'].includes(disposition.value);
        if(owner.disabled)owner.value='';
        if(pin.disabled)pin.value='';
      }
      disposition.onchange=toggle;toggle();
      apply.onclick=()=>{
        if(disposed||busy)return;
        if(!owner.disabled&&!/^[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}$/.test(owner.value.trim())){
          local.textContent='Use an opaque authorized review owner ID.';return;
        }
        if(!pin.disabled&&!/^[a-f0-9]{64}$/.test(pin.value.trim())){
          local.textContent='Retain an independent review-record SHA-256.';return;
        }
        row.disposition=disposition.value;row.owner_id=owner.disabled?null:owner.value.trim();
        row.review_record_sha256=pin.disabled?null:pin.value.trim();invalidate();
        local.textContent='Declared disposition retained locally; original issue remains in the audit.';updateSummary();
      };
      editor.append(node('h4',item.attempt_id+' · '+human(item.issue_code)),
        node('p',item.suggested_review),field('Declared disposition',disposition),
        field('Opaque authorized owner ID',owner),field('Independent review-record pin (where required)',pin),apply,local);
    }
    function updateSummary(){
      summary.textContent=rows.length+' retained remediation items · '+rows.filter(r=>r.disposition==='unassigned').length+' unassigned.';
    }
    const pages=paginated(pageHost,template.items,(target,part)=>{
      const t=table(['Attempt / issue','Priority','Category'],[]),body=t.querySelector('tbody');
      for(const item of part){
        const tr=node('tr'),td=node('td'),control=button(item.attempt_id+' / '+human(item.issue_code));
        control.onclick=()=>show(item);td.append(control);tr.append(td,node('td',human(item.priority)),node('td',human(item.category)));body.append(tr);
      }
      target.append(t);
    });
    filter.onchange=()=>{editor.replaceChildren();pages.setRows(template.items.filter(i=>!filter.value||i.priority===filter.value));};
    updateSummary();workspace.append(summary,field('Remediation priority',filter),pageHost,editor);
  }
  begin.onclick=async()=>{
    if(begin.disabled)return;
    const ticket=++generation;busy=true;refresh();
    try{
      const value=await remediation.remediationTemplate(inputs,true);
      if(disposed||ticket!==generation)return;
      template=value;rows=value.dispositions.map(r=>({...r}));draw();confirm.checked=false;
      message.textContent='Complete remediation inventory derived from the exact retained audit.';
    }catch(_){if(!disposed&&ticket===generation)message.textContent='Remediation derivation refused.';}
    finally{if(!disposed){busy=false;refresh();}}
  };
  const loaded=pinnedFile('Previously exported PRIVATE remediation handoff',{verify:async(v,h)=>remediation.verifyRemediation(v,h,inputs),
    onLoad:async v=>{
      if(disposed)return;
      const ticket=++generation;
      const next=await remediation.remediationTemplate(inputs,true);
      if(disposed||ticket!==generation)return;
      template=next;rows=v.dispositions.map(r=>({...r}));draw();confirm.checked=false;
      message.textContent='Exact same-audit remediation restored. No issue resolution was verified.';refresh();
    }});
  confirm.onchange=refresh;
  save.onclick=async()=>{
    if(save.disabled)return;
    const ticket=++generation;busy=true;refresh();
    const snapshot=rows.map(r=>({...r}));
    try{
      const value=await remediation.makeRemediation(inputs,snapshot,true);
      if(disposed||ticket!==generation)return;
      downloadJson(download,'owg-PRIVATE-delivery-remediation.json',value);
      message.textContent='Private remediation exported. Retain pin independently: '+value.remediation_sha256;
    }catch(_){if(!disposed&&ticket===generation)message.textContent='Remediation export refused; check the complete declared dispositions.';}
    finally{if(!disposed){busy=false;confirm.checked=false;refresh();}}
  };
  panel.append(begin,loaded.host,workspace,field('I will retain this private remediation handoff as declarations, not verified resolution.',confirm),save,message);
  host.append(panel);refresh();
  return {clear(){disposed=true;generation++;template=null;rows=[];loaded.clear();workspace.replaceChildren();}};
}
