import {test} from 'node:test';
import assert from 'node:assert/strict';
import {webcrypto} from 'node:crypto';
import * as S from '../../dashboard/implementation_delivery_study.js';
import * as Z from '../../dashboard/implementation_delivery_skill_zip.js';
import * as L from '../../dashboard/implementation_delivery_skill_library.js';
import * as B from '../../dashboard/implementation_delivery_skill_bundle.js';
import * as F from '../../dashboard/implementation_delivery_skill_fleet.js';
if(!globalThis.crypto?.subtle)Object.defineProperty(globalThis,'crypto',{value:webcrypto,configurable:true});

export function fleetCases({S,Z,L,B,F,assert}){
  const p=n=>n.repeat(64),clone=o=>JSON.parse(S.canonical(o)),enc=new TextEncoder();
  const FLAGS={project_identity_verified:false,operator_identity_verified:false,actual_installed_version_verified:false,
    client_discovery_verified:false,skill_invocation_verified:false,client_permissions_verified:false,deployment_verified:false,
    business_outcome_verified:false,source_authenticity_verified:false,execution_authorized:false,external_sharing_authorized:false};
  const SAFETY={execution_authorized:false,deployment_verified:false,client_permissions_verified:false,
    external_sharing_authorized:false,source_authenticity_verified:false};
  const states=['exact_desired_skill_bytes_present','missing_skill','different_skill_bytes',
    'unexpected_skill_directory_contents','unsafe_or_unreadable_skill_path','client_not_supported'];
  const spec={scope_id:'program_a',project_ids:['project_a','project_b','project_c','project_d'],
    opened_minute:100,maximum_return_age_minutes:60,scope_review_sha256:p('8')};
  async function makeSkill(name,body='Draft only. Ä 😀\n',draft=p('4')){
    const manual='# '+name+' — shadow evaluation only\n\n'+body,skill='---\nname: '+name+'\ndescription: "Reviewed shadow"\ndisable-model-invocation: true\n---\n\n'+manual;
    const rendered_files={'CHATGPT_INSTRUCTIONS.md':manual,['claude/'+name+'/SKILL.md']:skill},files={},members={};
    for(const [path,text] of Object.entries(rendered_files)){
      const raw=enc.encode(text);members[path]=raw;files[path]={sha256:await Z.hashBytes(raw),bytes:raw.length};
    }
    const manifest=await S.seal(Z.PACKAGE,{name,packet_sha256:p('1'),proposal_sha256:p('2'),structural_review_sha256:p('3'),
      draft_sha256:draft,review_note_sha256:p('5'),selected_option_index:0,selected_environment:'local_model',files,mode:'shadow_only',
      semantic_correctness_verified:false,deployment_verified:false,client_permissions_verified:false,execution_authorized:false},'package_sha256');
    members['manifest.json']=enc.encode(S.canonical(manifest));const bytes=Z.canonicalZip(members);
    return {name,bytes,packagePin:manifest.package_sha256,archivePin:await Z.hashBytes(bytes)};
  }
  async function fixture(){
    const a=await makeSkill('invoice-review'),b=await makeSkill('invoice-review','Draft only.\nEscalate exceptions.\n',p('6')),
      c=await makeSkill('customer-followup','PRIVATE other instructions.\n');
    let library=await L.emptyLibrary();
    for(const [f,v] of [[a,'v1'],[b,'v2'],[c,'v1']])library=await L.addPackage(library,library.library_sha256,f.bytes,f.archivePin,f.packagePin,
      {family_id:f.name,version_label:v,owner_id:'private_owner',review_note:'PRIVATE library note'},true);
    for(const [id,client] of [['project_a','claude_code'],['project_b','claude_code'],['project_c','chatgpt'],['project_d','claude_code']]){
      library=await L.saveProject(library,library.library_sha256,{project_id:id,owner_id:'private_owner',client,environment:'isolated_shadow',scope_note:'PRIVATE scope note'},true);
    }
    for(const [id,pkg] of [['project_a',a],['project_a',c],['project_b',b],['project_c',a]]){
      library=await L.selectPackage(library,library.library_sha256,{project_id:id,package_sha256:pkg.packagePin,
        assigned_by:'private_reviewer',assignment_review_sha256:p('9'),purpose:'isolated_shadow'},null,true);
    }
    const scope=await F.freezeFleetScope(library,library.library_sha256,spec,true),ledger=await F.makeFleetLedger(scope,scope.scope_sha256,[],true);
    return {a,b,c,library,scope,ledger};
  }
  function project(scope,id){return scope.projects.find(q=>q.project_id===id);}
  async function audit(scope,id,declaredStates=null){
    const q=project(scope,id);
    if(declaredStates===null)declaredStates=q.packages.map(()=>q.client==='claude_code'?states[0]:states[5]);
    const rows=q.packages.map((r,i)=>{
      const state=declaredStates[i],same=state===states[0],different=state===states[2];
      return {skill_name:r.skill_name,package_sha256:r.package_sha256,desired_skill_sha256:r.desired_skill_sha256,
        desired_skill_bytes:r.desired_skill_bytes,state,current_skill_sha256:same?r.desired_skill_sha256:different?p('e'):null,
        current_skill_bytes:same?r.desired_skill_bytes:different?100:null};
    });
    return S.seal(B.AUDIT,{bundle_sha256:q.bundle_sha256,handoff_sha256:q.handoff_sha256,intake_sha256:q.intake_sha256,
      project_id:id,client:q.client,project_binding_sha256:q.client==='claude_code'?p('a'):null,selected_package_count:rows.length,rows,
      state_counts:Object.fromEntries(states.map(s=>[s,rows.filter(r=>r.state===s).length])),
      project_files_read_only:true,unrelated_skill_inventory_inspected:false,actual_installed_version_verified:false,project_identity_verified:false,
      client_discovery_verified:false,skill_invocation_verified:false,installation_performed:false,...SAFETY},'audit_sha256');
  }
  async function capture(scope,id,run='1',minute=110,declaredStates=null){
    const request=await F.makeFleetAuditRequest(scope,scope.scope_sha256,id,true),a=await audit(scope,id,declaredStates);
    return S.seal(F.CAPTURE,{scope_sha256:scope.scope_sha256,request_sha256:request.request_sha256,project_id:id,operator_id:'operator_a',
      run_id:run.repeat(32),declared_capture_minute:minute,audit:a,audit_sha256:a.audit_sha256,fresh_local_read_declared:true,
      local_clock_independently_verified:false,includes_private_instruction_text:false,...FLAGS},'capture_sha256');
  }
  async function append(scope,ledger,c,receiptMinute=120,supersedes=undefined){
    const previous=ledger.returns.filter(r=>r.project_id===c.project_id).at(-1);
    const returned=await F.prepareFleetReturn(scope,scope.scope_sha256,c,c.capture_sha256,
      {declared_received_minute:receiptMinute,supersedes_return_sha256:supersedes===undefined?previous?.return_sha256??null:supersedes},true);
    return F.appendFleetReturn(ledger,ledger.ledger_sha256,scope,scope.scope_sha256,returned,returned.return_sha256,true);
  }
  async function report(scope,ledger,minute=130){return F.reviewFleet(scope,scope.scope_sha256,ledger,ledger.ledger_sha256,minute,true);}
  async function repin(doc,key,updates){
    const body=Object.fromEntries(Object.entries(doc).filter(([k])=>k!==key)),value={...body,...updates};
    return {...value,[key]:await S.digest(value)};
  }
  async function basis(scope,ledger,minute=130){
    const r=await report(scope,ledger,minute);
    return {scope,scopePin:scope.scope_sha256,ledger,ledgerPin:ledger.ledger_sha256,report:r,reportPin:r.report_sha256};
  }
  const cases=[
    ['freeze exact declared projects, including empty projects, no private text',async()=>{
      const f=await fixture(),s=f.scope;
      assert.equal(s.project_count,4);assert.equal(s.assignment_count,4);
      assert.equal(project(s,'project_d').bundle_sha256,null);assert.equal(project(s,'project_d').packages.length,0);
      assert.equal(s.includes_private_instruction_text,false);assert.equal(s.execution_authorized,false);
      const raw=S.canonical(s);
      for(const value of ['PRIVATE other instructions','PRIVATE library note','PRIVATE scope note','private_owner','private_reviewer'])assert(!raw.includes(value));
      const reordered=await F.freezeFleetScope(f.library,f.library.library_sha256,{...spec,project_ids:spec.project_ids.slice().reverse()},true);
      assert.equal(reordered.scope_sha256,s.scope_sha256);
      const verified=await F.inspectFleetScope(s,s.scope_sha256,f.library,f.library.library_sha256);
      assert.equal(verified.scope_sha256,s.scope_sha256);
    }],
    ['scope refuses unconfirmed, duplicate, absent, malformed or tampered selection',async()=>{
      const f=await fixture();
      await assert.rejects(()=>F.freezeFleetScope(f.library,f.library.library_sha256,spec,false));
      for(const project_ids of [[],['project_a','project_a'],['unknown']]){
        await assert.rejects(()=>F.freezeFleetScope(f.library,f.library.library_sha256,{...spec,project_ids},true));
      }
      await assert.rejects(()=>F.freezeFleetScope(f.library,f.library.library_sha256,{...spec,maximum_return_age_minutes:0},true));
      const fake=await repin(f.scope,'scope_sha256',{assignment_count:99});
      await assert.rejects(()=>F.inspectFleetScope(fake,fake.scope_sha256,f.library,f.library.library_sha256));
      await assert.rejects(()=>F.inspectFleetScope(f.scope,p('0'),f.library,f.library.library_sha256));
    }],
    ['one purpose-limited operator request exactly matches original selected bundle',async()=>{
      const f=await fixture(),r=await F.makeFleetAuditRequest(f.scope,f.scope.scope_sha256,'project_b',true),
        b=await B.makeProjectBundle(f.library,f.library.library_sha256,'project_b',true);
      assert.equal(r.bundle_sha256,b.bundle_sha256);assert.equal(r.handoff_sha256,b.handoff_sha256);
      assert.equal(r.selected_package_count,1);assert.equal(r.selected_packages[0].package_sha256,f.b.packagePin);
      const text=S.canonical(r);
      for(const value of ['project_a','project_c','project_d',f.a.packagePin,f.c.packagePin,'PRIVATE'])assert(!text.includes(value));
      await assert.rejects(()=>F.makeFleetAuditRequest(f.scope,f.scope.scope_sha256,'project_d',true));
      await assert.rejects(()=>F.makeFleetAuditRequest(f.scope,f.scope.scope_sha256,'project_b',false));
    }],
    ['all absent returns retain denominator and empty project state',async()=>{
      const f=await fixture(),r=await report(f.scope,f.ledger);
      assert.equal(r.assignment_count,4);assert.equal(r.review_state_counts.no_return,4);
      assert.equal(r.declared_current_exact_file_count,0);assert.equal(r.other_or_unknown_assignment_count,4);
      assert.equal(r.project_rows.find(q=>q.project_id==='project_d').project_review_state,'no_selected_skills');
      assert.equal(r.original_project_files_independently_read,false);
      assert(r.assignment_rows.every(row=>row.recommended_review_action==='request_original_project_audit'));
    }],
    ['full mixed fleet review exact missing unsupported and absent return',async()=>{
      const f=await fixture();
      let ledger=await append(f.scope,f.ledger,await capture(f.scope,'project_a','1',110,[states[0],states[1]]));
      ledger=await append(f.scope,ledger,await capture(f.scope,'project_c','2'));
      const r=await report(f.scope,ledger);
      assert.equal(r.declared_current_exact_file_count,1);assert.equal(r.review_state_counts.missing_skill,1);
      assert.equal(r.review_state_counts.client_not_supported,1);assert.equal(r.review_state_counts.no_return,1);
      assert.equal(r.other_or_unknown_assignment_count,3);assert.equal(r.project_count,4);
      assert.equal(r.deployment_verified,false);assert.equal(r.business_outcome_verified,false);
      const manual=r.assignment_rows.find(q=>q.project_id==='project_c');
      assert.equal(manual.recommended_review_action,'use_existing_manual_client_evaluation');
      assert.equal(manual.declared_current_skill_sha256,null);
      await F.verifyFleetReport(r,r.report_sha256,f.scope,f.scope.scope_sha256,ledger,ledger.ledger_sha256);
    }],
    ['declared staleness based on capture time, not delayed receipt time',async()=>{
      const f=await fixture(),c=await capture(f.scope,'project_b','1',110);
      const ledger=await append(f.scope,f.ledger,c,180);
      const exact=await report(f.scope,ledger,180);
      assert.equal(exact.review_state_counts.declared_receipt_stale,1);
      assert.equal(exact.declared_current_exact_file_count,0);
      const row=exact.assignment_rows.find(r=>r.project_id==='project_b');
      assert.equal(row.declared_age_minutes,70);assert.equal(row.declared_audit_state,states[0]);
      assert.equal(row.recommended_review_action,'request_new_project_audit');
      await assert.rejects(()=>report(f.scope,ledger,179));
      const other=await append(f.scope,f.ledger,c,120);
      assert.equal((await report(f.scope,other,170)).declared_current_exact_file_count,1);
      assert.equal((await report(f.scope,other,171)).declared_current_exact_file_count,0);
    }],
    ['repeated equal audit with new distinct run is allowed, replay is not',async()=>{
      const f=await fixture(),a=await capture(f.scope,'project_b','1',110),b=await capture(f.scope,'project_b','2',180);
      assert.equal(a.audit_sha256,b.audit_sha256);assert(a.capture_sha256!==b.capture_sha256);
      let ledger=await append(f.scope,f.ledger,a,120);
      await assert.rejects(()=>append(f.scope,ledger,a,200));
      const duplicate=await capture(f.scope,'project_b','1',181);
      await assert.rejects(()=>append(f.scope,ledger,duplicate,200));
      ledger=await append(f.scope,ledger,b,190);
      assert.equal(ledger.return_count,2);assert.equal(ledger.current_return_count,1);
      const r=await report(f.scope,ledger,195);assert.equal(r.declared_current_exact_file_count,1);
      assert.equal(r.assignment_rows.find(r=>r.project_id==='project_b').capture_sha256,b.capture_sha256);
    }],
    ['supersession is explicit and chronology cannot be rewritten',async()=>{
      const f=await fixture(),a=await capture(f.scope,'project_a','1',110),b=await capture(f.scope,'project_a','2',111);
      const ledger=await append(f.scope,f.ledger,a,120);
      await assert.rejects(()=>append(f.scope,ledger,b,130,null));
      await assert.rejects(()=>append(f.scope,ledger,b,130,p('0')));
      await assert.rejects(()=>append(f.scope,ledger,b,119));
      await assert.rejects(async()=>append(f.scope,ledger,await capture(f.scope,'project_a','3',109),130));
      await assert.rejects(()=>append(f.scope,f.ledger,b,110));
      const next=await append(f.scope,ledger,b,130);
      assert.equal(next.returns[1].supersedes_return_sha256,next.returns[0].return_sha256);
    }],
    ['capture rejects modified request, unknown operator data and authority',async()=>{
      const f=await fixture(),a=await capture(f.scope,'project_b');
      for(const updates of [{request_sha256:p('0')},{scope_sha256:p('0')},{operator_identity_verified:true},
        {local_clock_independently_verified:true},{run_id:'not-opaque'},{declared_capture_minute:99},{project_id:'project_a'},
        {raw_project_path:'/private/project'}]){
        const bad=await repin(a,'capture_sha256',updates);
        await assert.rejects(()=>F.inspectFleetCapture(f.scope,f.scope.scope_sha256,bad,bad.capture_sha256));
      }
    }],
    ['capture validates full desired population and file states',async()=>{
      const f=await fixture(),a=await capture(f.scope,'project_a');
      for(const updates of [{rows:[]},{rows:a.audit.rows.slice().reverse()},{state_counts:{...a.audit.state_counts,exact_desired_skill_bytes_present:0}},
        {rows:[{...a.audit.rows[0],desired_skill_sha256:p('0')},a.audit.rows[1]]},
        {rows:[{...a.audit.rows[0],current_skill_sha256:p('0')},a.audit.rows[1]]},
        {rows:[{...a.audit.rows[0],state:'client_not_supported',current_skill_sha256:null,current_skill_bytes:null},a.audit.rows[1]]},
        {deployment_verified:true}]){
        const badAudit=await repin(a.audit,'audit_sha256',updates);
        const bad=await repin(a,'capture_sha256',{audit:badAudit,audit_sha256:badAudit.audit_sha256});
        await assert.rejects(()=>F.inspectFleetCapture(f.scope,f.scope.scope_sha256,bad,bad.capture_sha256));
      }
    }],
    ['ledger rejects reordered chain and repinned altered return',async()=>{
      const f=await fixture();
      let l=await append(f.scope,f.ledger,await capture(f.scope,'project_a','1'));
      l=await append(f.scope,l,await capture(f.scope,'project_a','2',121),130);
      const reordered=await repin(l,'ledger_sha256',{returns:l.returns.slice().reverse()});
      await assert.rejects(()=>F.inspectFleetLedger(reordered,reordered.ledger_sha256,f.scope,f.scope.scope_sha256));
      const bad=await repin(l.returns[0],'return_sha256',{operator_id:'different_operator'});
      const forged=await repin(l,'ledger_sha256',{returns:[bad,l.returns[1]]});
      await assert.rejects(()=>F.inspectFleetLedger(forged,forged.ledger_sha256,f.scope,f.scope.scope_sha256));
      const claims=await repin(l,'ledger_sha256',{approval_restored:true});
      await assert.rejects(()=>F.inspectFleetLedger(claims,claims.ledger_sha256,f.scope,f.scope.scope_sha256));
    }],
    ['scope becomes historical when assignment changes, old returns cannot enter new scope',async()=>{
      const f=await fixture(),old=await capture(f.scope,'project_a','1');
      const library=await L.selectPackage(f.library,f.library.library_sha256,{project_id:'project_a',package_sha256:f.b.packagePin,
        assigned_by:'new_reviewer',assignment_review_sha256:p('7'),purpose:'isolated_shadow'},f.a.packagePin,true);
      const s=await F.freezeFleetScope(library,library.library_sha256,spec,true);
      assert(s.scope_sha256!==f.scope.scope_sha256);
      await assert.rejects(()=>F.inspectFleetScope(f.scope,f.scope.scope_sha256,library,library.library_sha256));
      await assert.rejects(()=>F.inspectFleetCapture(s,s.scope_sha256,old,old.capture_sha256));
      const l=await F.makeFleetLedger(s,s.scope_sha256,[],true),r=await report(s,l);
      assert.equal(r.declared_current_exact_file_count,0);
      const before=await basis(f.scope,f.ledger),after=await basis(s,l,131),change=await F.compareFleetReports(before,after,true);
      assert.equal(change.change_counts.assignment_changed,1);assert.equal(change.change_counts.unchanged,3);
      assert.equal(change.causal_improvement_verified,false);
    }],
    ['fleet comparison distinguishes state change, fresh same state and assignment removal/addition',async()=>{
      const f=await fixture(),l=await append(f.scope,f.ledger,await capture(f.scope,'project_b','1'));
      const next=await append(f.scope,l,await capture(f.scope,'project_b','2',125),130);
      const change=await F.compareFleetReports(await basis(f.scope,l),await basis(f.scope,next,131),true);
      assert.equal(change.change_counts.new_declared_audit_same_state,1);assert.equal(change.change_counts.unchanged,3);
      const ageChange=await F.compareFleetReports(await basis(f.scope,next,131),await basis(f.scope,next,190),true);
      assert.equal(ageChange.change_counts.declared_review_state_changed,1);
      const newScope=await F.freezeFleetScope(f.library,f.library.library_sha256,{...spec,project_ids:['project_a','project_d']},true),
        empty=await F.makeFleetLedger(newScope,newScope.scope_sha256,[],true);
      const removed=await F.compareFleetReports(await basis(f.scope,f.ledger),await basis(newScope,empty,131),true);
      assert.equal(removed.change_counts.assignment_removed,2);
      const added=await F.compareFleetReports(await basis(newScope,empty,130),await basis(f.scope,f.ledger,131),true);
      assert.equal(added.change_counts.assignment_added,2);
    }],
    ['report and checkpoint are recomputed, not trusted as summary claims',async()=>{
      const f=await fixture(),l=await append(f.scope,f.ledger,await capture(f.scope,'project_b')),r=await report(f.scope,l);
      const cp=await F.makeFleetCheckpoint(f.scope,f.scope.scope_sha256,l,l.ledger_sha256,r,r.report_sha256,true);
      assert.equal(cp.original_private_library_included,false);assert.equal(cp.approval_restored,false);
      const rebuilt=await F.inspectFleetCheckpoint(cp,cp.checkpoint_sha256);
      assert.equal(rebuilt.checkpoint_sha256,cp.checkpoint_sha256);
      const altered=await repin(r,'report_sha256',{declared_current_exact_file_count:4});
      await assert.rejects(()=>F.verifyFleetReport(altered,altered.report_sha256,f.scope,f.scope.scope_sha256,l,l.ledger_sha256));
      const forged=await repin(cp,'checkpoint_sha256',{approval_restored:true});
      await assert.rejects(()=>F.inspectFleetCheckpoint(forged,forged.checkpoint_sha256));
      const compare=await F.compareFleetReports(F.comparisonBasis(cp),F.comparisonBasis(cp),true);
      assert.equal(compare.change_counts.unchanged,4);
    }],
    ['historical review refuses inconsistent program, time and invalid source summary',async()=>{
      const f=await fixture(),a=await basis(f.scope,f.ledger),b=await basis(f.scope,f.ledger,131);
      await assert.rejects(()=>F.compareFleetReports(b,a,true));
      const other=await F.freezeFleetScope(f.library,f.library.library_sha256,{...spec,scope_id:'other_program'},true),
        l=await F.makeFleetLedger(other,other.scope_sha256,[],true);
      await assert.rejects(async()=>F.compareFleetReports(a,await basis(other,l,131),true));
      const fake=await repin(b.report,'report_sha256',{other_or_unknown_assignment_count:0});
      await assert.rejects(()=>F.compareFleetReports(a,{...b,report:fake,reportPin:fake.report_sha256},true));
    }]
  ];
  return cases;
}
for(const [name,fn] of fleetCases({S,Z,L,B,F,assert}))test(name,fn);
