/* Reviewed case roster design; private case files are hashed locally only. */
import * as C from './implementation_delivery_skill_shadow_roster.js';
import {mountPreservedSourceExpectation} from './implementation_delivery_ui_skill_shadow_preserved_source.js';
import {mountShadowCaseReturns} from './implementation_delivery_ui_skill_shadow_return.js';
import {node,section,box,button,field,select,input,area,check,status,table,pinnedFile,digestField,downloadJson} from './implementation_delivery_ui_common.js';

const hex=v=>/^[a-f0-9]{64}$/.test(v);
const LABEL={representative:'Representative case',exception:'Exception case',boundary:'Boundary case',negative_control:'Negative control'};
const PAGE=20;
export function mountShadowCaseRoster(host,{inputs,ledger,ledgerPin,report,reportPin,handoff,handoffPin,download,isCurrent=()=>true}){
  const root=section('owgNativeShadowCaseRoster','Freeze selected project shadow cases',
    'Design a bounded case population for the exact selected skill assignments. Case commands, policies, rubric and source-check documents are retained separately. The roster stores hashes and opaque identifiers only; it is not an approval to invoke a client.');
  const alive=()=>!disposed&&isCurrent()&&root.isConnected;
  let disposed=false,revision=0,busy=false,caseBusy=false,roster=null,page=0,returnPanel=null,expectationPanel=null;
  const cases=new Map(),caseId=input('','Opaque case ID',96),skill=select(handoff.rows.map(r=>[r.skill_name,r.skill_name])),
    type=select(C.CASE_TYPES.map(k=>[k,LABEL[k]])),toolNames=area('','Exact reviewed tool names, one per line; leave empty for none',16384),
    caseConsent=check(),retain=button('Retain explicitly reviewed case'),remove=button('Remove selected retained case'),
    selected=select([['','Select a retained case']]),listHost=node('div'),caseMsg=status(''),
    prev=button('Previous case page'),next=button('Next case page'),
    reviewer=input('','Opaque case roster reviewer ID',96),reviewPin=input('','Independent overall case roster review SHA-256',64),
    rosterConsent=check(),make=button('Freeze exact selected shadow case roster'),save=button('Download selected shadow case roster'),msg=status(''),
    summary=node('div');
  const pinValues={task_sha256:'',policy_record_sha256:'',review_rubric_sha256:'',source_check_spec_sha256:'',case_review_sha256:''};
  const digests=[
    ['task_sha256','Exact one-line manual slash command file'],
    ['policy_record_sha256','Exact company policy/tool-scope review file'],
    ['review_rubric_sha256','Independent output review rubric file'],
    ['source_check_spec_sha256','Independent source-check specification file'],
    ['case_review_sha256','Independent case selection review file'],
  ].map(([k,label])=>[k,digestField(label,'',v=>{pinValues[k]=v;editedCase();})]);
  function names(){return toolNames.value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean);}
  function counts(){
    return handoff.rows.map(r=>[r.skill_name,[...cases.values()].filter(x=>x.skill_name===r.skill_name).length,
      [...cases.values()].filter(x=>x.skill_name===r.skill_name&&x.case_type==='representative').length]);
  }
  function refresh(){
    const current=alive()&&!busy&&!caseBusy;
    retain.disabled=!current||!caseId.value.trim()||!skill.value||Object.values(pinValues).some(v=>!hex(v))||!caseConsent.checked;
    remove.disabled=!current||!cases.has(selected.value);
    make.disabled=!current||!cases.size||counts().some(x=>x[2]===0)||!reviewer.value.trim()||!hex(reviewPin.value.trim())||!rosterConsent.checked;
    save.disabled=!current||!roster;expectationPanel?.refresh();
  }
  function invalidateRoster(){returnPanel?.clear();returnPanel=null;revision++;roster=null;rosterConsent.checked=false;summary.replaceChildren();refresh();}
  function editedCase(){revision++;caseConsent.checked=false;refresh();}
  caseId.oninput=skill.onchange=type.onchange=toolNames.oninput=editedCase;caseConsent.onchange=refresh;
  reviewer.oninput=reviewPin.oninput=invalidateRoster;rosterConsent.onchange=refresh;
  function drawCases(){
    const rows=[...cases.values()].sort((a,b)=>a.skill_name<b.skill_name?-1:a.skill_name>b.skill_name?1:a.case_id<b.case_id?-1:a.case_id>b.case_id?1:0);
    const previous=selected.value;selected.replaceChildren(node('option','Select a retained case'));selected.firstChild.value='';
    for(const c of rows){const o=node('option',c.skill_name+' / '+c.case_id);o.value=c.case_id;selected.append(o);}
    selected.value=cases.has(previous)?previous:'';
    const pages=Math.max(1,Math.ceil(rows.length/PAGE));page=Math.min(page,pages-1);prev.disabled=page===0;next.disabled=page>=pages-1;
    listHost.replaceChildren(table(['Selected skill','Retained cases','Declared representative cases'],counts()),
      node('p','Page '+(page+1)+' / '+pages+' · '+rows.length+' retained cases.'),
      table(['Skill / case','Declared case type','Tool count','Exact task pin'],rows.slice(page*PAGE,(page+1)*PAGE).map(c=>[
        c.skill_name+' / '+c.case_id,LABEL[c.case_type],c.reviewed_tool_count,c.task_sha256])));
    refresh();
  }
  selected.onchange=refresh;prev.onclick=()=>{page--;drawCases();};next.onclick=()=>{page++;drawCases();};
  retain.onclick=async()=>{
    if(retain.disabled)return;
    const token=revision,id=caseId.value.trim(),name=skill.value,caseType=type.value,tools=names(),pins={...pinValues};
    caseBusy=true;refresh();
    try{
      if(!/^[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}$/.test(id))throw Error('Invalid opaque case ID.');
      if(cases.has(id))throw Error('Remove an earlier case explicitly before replacing it.');
      if(cases.size>=C.MAX_CASES)throw Error('Case population full.');
      if([...cases.values()].some(c=>c.skill_name===name&&c.task_sha256===pins.task_sha256))throw Error('Duplicate exact task.');
      const toolPin=await C.reviewedToolScopeDigest(tools);
      if(!alive()||token!==revision||!caseConsent.checked)return;
      cases.set(id,{case_id:id,skill_name:name,case_type:caseType,...pins,reviewed_tool_names_sha256:toolPin,reviewed_tool_count:tools.length});
      invalidateRoster();drawCases();caseMsg.textContent='Retained exact reviewed case '+id+'. Tool names themselves are not retained in the roster.';
      caseId.value='';toolNames.value='';for(const [,control] of digests)control.clear();
    }catch(_){if(alive())caseMsg.textContent='Case refused. Check unique opaque case ID, exact task pin, independent review pins, and distinct valid reviewed tool names.';}
    finally{caseBusy=false;caseConsent.checked=false;refresh();}
  };
  remove.onclick=()=>{if(!remove.disabled){cases.delete(selected.value);invalidateRoster();drawCases();}};
  make.onclick=async()=>{
    if(make.disabled)return;
    const ticket=revision,spec={reviewer_id:reviewer.value.trim(),review_record_sha256:reviewPin.value.trim(),cases:[...cases.values()]};
    busy=true;returnPanel?.clear();returnPanel=null;roster=null;summary.replaceChildren();refresh();
    try{
      const value=await C.makeShadowCaseRoster(inputs,ledger,ledgerPin,report,reportPin,handoff,handoffPin,spec,true);
      if(!alive()||ticket!==revision||!rosterConsent.checked)return;
      roster=value;showRoster(value);msg.textContent='Exact reviewed roster SHA-256: '+value.roster_sha256+'. Retain independently.';
    }catch(_){if(alive())msg.textContent='Roster refused. Check exact handoff, current mixed fleet review, complete selected skill population and reviewed representative cases.';}
    finally{busy=false;rosterConsent.checked=false;refresh();}
  };
  save.onclick=()=>{if(!save.disabled&&roster)downloadJson(download,'owg-selected-shadow-case-roster.json',roster);};
  function showRoster(r){
    summary.replaceChildren(table(['Exact retained input','SHA-256'],[['Shadow design handoff',r.shadow_design_handoff_sha256],
      ['Selected original private project bundle',r.bundle_sha256],['Selected project collection handoff',r.collection_handoff_sha256],
      ['Latest declared project audit',r.following_audit_sha256],['Case roster',r.roster_sha256]]),
      table(['Declared case type','Cases'],Object.entries(r.declared_case_type_counts).map(([k,v])=>[LABEL[k],v])),
      node('p','Local operator: use python -m shared.native_skill_shadow_case_prepare --help with the exact original roster, handoff, original project bundle, existing isolated project, selected case, original command/policy/tool-name files and new private destination. It rechecks the complete selected audit and uses the existing native observation preparation without launching the client. The rubric and source-check specification may remain with independent reviewers.'));
    returnPanel=mountShadowCaseReturns(summary,{roster:r,handoff,inputs,download,isCurrent:()=>alive()&&roster===r});
  }
  let restoreTicket=null;
  const restoreConsent=check(),restore=pinnedFile('Original reviewed shadow case roster',{
    verify:async(v,h)=>{
      if(!alive()||!restoreConsent.checked||busy||caseBusy)throw Error('Explicit restore required.');
      const ticket=revision;await C.verifyShadowCaseRoster(v,h,inputs,ledger,ledgerPin,report,reportPin,handoff,handoffPin);
      if(ticket!==revision||!restoreConsent.checked)throw Error('Draft changed during restore.');restoreTicket=ticket;
    },
    onLoad:(v,h)=>{
      if(!alive()||!restoreConsent.checked||busy||caseBusy||restoreTicket!==revision)return;
      cases.clear();for(const c of v.cases)cases.set(c.case_id,c);
      reviewer.value=v.reviewer_id;reviewPin.value=v.review_record_sha256;invalidateRoster();drawCases();
      restoreConsent.checked=false;msg.textContent='Restored reviewed design declarations. Review and freeze again before export; no approval was restored.';
    },onInvalidate:()=>{restoreTicket=null;revision++;}
  });
  restoreConsent.onchange=()=>{revision++;};
  const entry=box('Retain one reviewed case'),expectationHost=node('div');
  entry.append(field('Opaque case ID',caseId),field('Selected exact skill',skill),field('Declared case type',type),
    ...digests.map(([,control])=>control.host),expectationHost,field('Exact reviewed tool names (one per line)',toolNames),
    node('p','Tool names are hashed as a sorted distinct JSON array. This list describes reviewed names, not an allowance. Do not enter credentials or tool arguments.'),
    field('I explicitly retain these independently reviewed case references only.',caseConsent),retain,caseMsg);
  root.append(node('p','Original handoff SHA-256: '+handoffPin),
    field('I explicitly replace the current draft case declarations with the exact original reviewed roster.',restoreConsent),restore.host,
    entry,field('Retained case to remove',selected),remove,prev,next,listHost,
    field('Opaque case roster reviewer ID',reviewer),field('Independent overall case roster review SHA-256',reviewPin),
    field('I explicitly freeze this reviewed case design only; no client invocation is authorized.',rosterConsent),make,msg,summary,save);
  host.append(root);
  expectationPanel=mountPreservedSourceExpectation(expectationHost,{getCase:()=>({case_id:caseId.value.trim(),skill_name:skill.value}),download,isCurrent:alive,
    onPin:pin=>{const control=digests.find(([k])=>k==='source_check_spec_sha256')[1];control.clear();control.raw.value=pin;pinValues.source_check_spec_sha256=pin;editedCase();}});
  drawCases();refresh();
  return {clear(){expectationPanel?.clear();expectationPanel=null;returnPanel?.clear();returnPanel=null;disposed=true;revision++;cases.clear();roster=null;root.replaceChildren();}};
}
