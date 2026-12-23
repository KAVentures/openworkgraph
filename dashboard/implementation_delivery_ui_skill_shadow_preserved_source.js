/* Local creation and inspection of selected source preservation evidence. */
import * as C from './implementation_delivery_skill_shadow_preserved_source.js';
import {canonical,requireValue as need} from './implementation_delivery_study.js';
import {node,section,box,field,button,input,check,select,status,table,pinnedFile,fileInput,downloadJson} from './implementation_delivery_ui_common.js';
const hex=v=>/^[a-f0-9]{64}$/.test(v);
const TYPES={github_pull_request:['open','closed_unmerged','merged'],stripe_invoice:['draft','open','paid','uncollectible','void'],
  stripe_refund:['pending','requires_action','succeeded','failed','canceled'],jira_issue:['new','indeterminate','done']};
const title=x=>String(x??'Not available').replaceAll('_',' ');
async function textFile(file){
  need(file&&Number.isSafeInteger(file.size)&&file.size>0&&file.size<=65536,'Select a bounded exact source JSON file.');
  const raw=await file.arrayBuffer();need(raw.byteLength===file.size,'Source file size changed.');
  const text=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(raw);
  return text;
}
async function hashText(text){
  const raw=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(text));
  return Array.from(new Uint8Array(raw),v=>v.toString(16).padStart(2,'0')).join('');
}
export function mountPreservedSourceExpectation(host,{getCase,download,onPin,isCurrent=()=>true}){
  const root=section('owgPreservedSourceExpectation','Optional: design an exact selected-source preservation check',
    'Use a reviewed opaque source record for a draft-only or negative-control case. Matching state observations do not prove absence of writes, intervening actions or changes elsewhere.');
  let busy=false,revision=0,prepared=null,disposed=false;
  const alive=()=>!disposed&&root.isConnected&&isCurrent();
  const type=select(Object.keys(TYPES).map(k=>[k,title(k)])),resource=input('','owg:r:…',38),
    expected=select([]),scope=input('','Independent selected source scope review SHA-256',64),
    consent=check(),make=button('Create exact preserved-source expectation'),save=button('Download private preserved-source expectation'),
    bind=button('Use exact expectation file digest for selected case'),msg=status('');
  function refresh(){
    const c=getCase(),current=alive()&&!busy;
    make.disabled=!current||!c.case_id||!c.skill_name||!/^owg:r:[a-f0-9]{32}$/.test(resource.value.trim())||!hex(scope.value.trim())||!consent.checked;
    const matches=prepared&&prepared.value.case_id===c.case_id&&prepared.value.skill_name===c.skill_name;
    save.disabled=!current||!matches;bind.disabled=!current||!matches;
  }
  function edit(){revision++;prepared=null;consent.checked=false;refresh();}
  function options(){
    expected.replaceChildren(node('option','No specific baseline value required'));expected.firstChild.value='';
    for(const k of TYPES[type.value]){const n=node('option',title(k));n.value=k;expected.append(n);}edit();
  }
  type.onchange=options;resource.oninput=scope.oninput=expected.onchange=edit;consent.onchange=refresh;
  make.onclick=async()=>{
    if(make.disabled)return;
    const c=getCase(),ticket=++revision;busy=true;prepared=null;refresh();
    try{
      const value=C.makeExpectation({...c,source_type:type.value,resource_ref:resource.value.trim(),expected_baseline_state:expected.value||null,
        source_scope_review_sha256:scope.value.trim()},true);
      const pin=await hashText(canonical(value)+'\n');
      const current=getCase();if(!alive()||ticket!==revision||!consent.checked||current.case_id!==c.case_id||current.skill_name!==c.skill_name)return;
      prepared={value,pin};msg.textContent='Exact file SHA-256: '+pin+'. Download and retain the original expectation separately before freezing the case.';
    }catch(_){if(alive())msg.textContent='Expectation refused. Check the opaque case, selected skill, exact source record and independent review.';}
    finally{busy=false;consent.checked=false;refresh();}
  };
  save.onclick=()=>{if(!save.disabled)downloadJson(download,'owg-PRIVATE-preserved-source-expectation.json',prepared.value);};
  bind.onclick=()=>{if(!bind.disabled)onPin(prepared.pin);};
  root.append(field('Reviewed source type',type),field('Exact observed opaque source record',resource),
    field('Optional expected baseline state',expected),field('Independent selected source scope review SHA-256',scope),
    field('I explicitly design a selected-record state comparison only.',consent),make,msg,save,bind);
  host.append(root);options();refresh();
  return {refresh,clear(){disposed=true;revision++;prepared=null;root.replaceChildren();}};
}
export function mountPreservedSourceEvidence(host,{inputs,entries,download,onChange,isCurrent=()=>true}){
  const root=section('owgPreservedSourceEvidence','Optional: compare retained before and after source states',
    'Use original selected-record state receipts and the exact frozen source expectation. This compares reported states around the observed session; it does not establish a complete write history.');
  const cases=entries.filter(e=>e.spec.acceptance!==null);
  const retained=new Map();let busy=false,revision=0,disposed=false,loaded=null;
  const alive=()=>!disposed&&root.isConnected&&isCurrent();
  const selected=select(cases.map(e=>[e.returned.case_id,e.returned.skill_name+' / '+e.returned.case_id])),
    expectation=fileInput('.json,application/json'),before=fileInput('.json,application/json'),after=fileInput('.json,application/json'),
    reviewer=input('','Opaque source comparison reviewer ID',96),reviewPin=input('','Independent source comparison review SHA-256',64),
    consent=check(),retain=button('Recompute and retain exact source comparison'),
    savePrivate=button('Download selected private original source evidence'),saveSummary=button('Download selected minimized source comparison'),
    removeConsent=check(),remove=button('Remove selected source comparison'),msg=status(''),
    listHost=node('div'),importConsent=check(),importCase=button('Retain imported exact private source evidence');
  function active(){return cases.find(e=>e.returned.case_id===selected.value);}
  function refresh(){
    const current=alive()&&!busy,has=retained.has(selected.value);
    retain.disabled=!current||!active()||!expectation.files?.[0]||!before.files?.[0]||!after.files?.[0]||
      !reviewer.value.trim()||!hex(reviewPin.value.trim())||!consent.checked||has;
    savePrivate.disabled=saveSummary.disabled=!current||!has;remove.disabled=!current||!has||!removeConsent.checked;
    importCase.disabled=!current||!loaded||!importConsent.checked||retained.has(loaded.case_id);
  }
  function draw(){
    listHost.replaceChildren(table(['Returned case','Retained selected-source comparison','Declared time bracketing'],cases.map(e=>{
      const v=retained.get(e.returned.case_id)?.privateEvidence.comparison;
      return [e.returned.case_id,v?title(v.status):'Not supplied',v?(v.declared_source_receipts_bracket_observed_session?'Matches declared window':'Unresolved'):'Not supplied'];
    })));refresh();
  }
  function change(){revision++;consent.checked=false;removeConsent.checked=false;refresh();}
  selected.onchange=expectation.onchange=before.onchange=after.onchange=reviewer.oninput=reviewPin.oninput=change;
  consent.onchange=removeConsent.onchange=importConsent.onchange=refresh;
  function notify(){onChange([...retained.values()]);draw();}
  retain.onclick=async()=>{
    if(retain.disabled)return;
    const e=active(),ticket=++revision,files=[expectation.files[0],before.files[0],after.files[0]],reviewerId=reviewer.value.trim(),reviewRecordPin=reviewPin.value.trim();
    busy=true;refresh();
    try{
      const [expectationJson,beforeJson,afterJson]=await Promise.all(files.map(textFile));
      const v=await C.makePrivateSourceEvidence(inputs,e,{expectationJson,beforeJson,afterJson,reviewerId,reviewRecordPin},true);
      if(!alive()||ticket!==revision||!consent.checked||retained.has(v.case_id))return;
      retained.set(v.case_id,{privateEvidence:v,privateEvidencePin:v.private_evidence_sha256});
      msg.textContent='Exact private evidence SHA-256: '+v.private_evidence_sha256+'. Retain separately from the case checkpoint.';notify();
    }catch(_){if(alive())msg.textContent='Source comparison refused. Check exact original expectation, selected blind item before/after pins and reviewed source record.';}
    finally{busy=false;consent.checked=false;refresh();}
  };
  savePrivate.onclick=()=>{if(!savePrivate.disabled)downloadJson(download,'owg-PRIVATE-preserved-source-evidence.json',retained.get(selected.value).privateEvidence);};
  saveSummary.onclick=()=>{if(!saveSummary.disabled)downloadJson(download,'owg-minimized-preserved-source-comparison.json',retained.get(selected.value).privateEvidence.comparison);};
  remove.onclick=()=>{if(!remove.disabled){retained.delete(selected.value);change();notify();}};
  const imported=pinnedFile('Original private preserved-source evidence',{verify:async(v,h)=>{
    const e=cases.find(x=>x.returned.case_id===v.case_id);need(e,'Source evidence case absent from exact returned population.');
    await C.inspectPrivateSourceEvidence(v,h,inputs,e);
  },onLoad:(v,h)=>{loaded={case_id:v.case_id,privateEvidence:v,privateEvidencePin:h};revision++;importConsent.checked=false;refresh();},
    onInvalidate:()=>{loaded=null;revision++;importConsent.checked=false;refresh();}});
  importCase.onclick=()=>{
    if(importCase.disabled)return;retained.set(loaded.case_id,{privateEvidence:loaded.privateEvidence,privateEvidencePin:loaded.privateEvidencePin});
    imported.clear();notify();msg.textContent='Exact original private source evidence restored.';
  };
  root.append(node('p','Selected acceptance items must pin the before receipt as source state and the after receipt as source check. Do not select a positive-operation inspection for a preservation expectation.'),
    field('Returned case with selected blind item',selected),field('Exact frozen source expectation JSON',expectation),
    field('Original before source-state receipt JSON',before),field('Original after source-state receipt JSON',after),
    field('Opaque source comparison reviewer ID',reviewer),field('Independent source comparison review SHA-256',reviewPin),
    field('I explicitly retain a selected-state comparison, not a proof of absent writes.',consent),retain,msg,
    listHost,savePrivate,saveSummary,field('I explicitly remove the selected source comparison from this draft review.',removeConsent),remove,
    imported.host,field('I explicitly import the original private source evidence without replacing another comparison.',importConsent),importCase);
  if(!cases.length)root.append(node('p','No exact returned cases with a selected blind acceptance item yet.'));
  host.append(root);draw();
  return {clear(){disposed=true;revision++;retained.clear();loaded=null;root.replaceChildren();}};
}
