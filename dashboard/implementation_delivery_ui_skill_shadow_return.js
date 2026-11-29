/* Local coordinator review of exact returned native case evidence. */
import * as C from './implementation_delivery_skill_shadow_return.js';
import {mountImplementationDecision} from './implementation_delivery_ui_skill_shadow_decision.js';
import {mountCaseEvidenceCheckpoint} from './implementation_delivery_ui_skill_shadow_checkpoint.js';
import * as A from './implementation_delivery_acceptance.js';
import {inspectSourceInspection} from './implementation_delivery_source_inspection.js';
import {verify,requireValue as need,canonical} from './implementation_delivery_study.js';
import {node,section,field,button,input,check,select,status,table,pinnedFile,downloadJson} from './implementation_delivery_ui_common.js';

const hex=v=>/^[a-f0-9]{64}$/.test(v);
const MAX_RETAINED=64*1024*1024,enc=new TextEncoder();
const LABEL={not_returned:'Not returned',consistent_retained_observations:'Consistent retained observations',
  incomplete_observation:'Incomplete observation',observed_deviations:'Observed deviations'};
export function mountShadowCaseReturns(host,{roster,handoff,inputs,download,isCurrent=()=>true}){
  const root=section('owgNativeShadowCaseReturns','Reconcile returned native shadow cases',
    'Recompute exact original observation inventories and associate separate independent reviews. No observed command, matching output or returned grade constitutes authorization or verified business success.');
  let disposed=false,busy=false,revision=0,report=null,decisionPanel=null,checkpointPanel=null;
  const entries=new Map();
  const alive=()=>!disposed&&root.isConnected&&isCurrent();
  const project=inputs.following.scope.projects.find(p=>p.project_id===roster.project_id);
  const audit=inputs.following.ledger.returns.filter(r=>r.project_id===roster.project_id).at(-1)?.capture.audit;
  need(project&&audit,'Original selected project audit missing.');
  const selected=select(roster.cases.map(c=>[c.case_id,c.skill_name+' / '+c.case_id])),
    reviewer=input('','Opaque evidence custodian ID',96),reviewPin=input('','Independent case reconciliation review SHA-256',64),
    nativeReviewPin=input('','Independent native review SHA-256',64),nativeFilePin=input('','Independent review file SHA-256',64),
    associate=check(),blindId=input('','Opaque blind item ID',96),associationPin=input('','Independent case association review SHA-256',64),
    consent=check(),retain=button('Retain exact recomputed case return'),remove=button('Remove selected retained return'),
    saveCase=button('Download selected minimized return'),make=button('Recompute frozen case report'),reportConsent=check(),
    saveReport=button('Download minimized case report'),msg=status('Select the original project bundle and case evidence.'),
    listHost=node('div'),detail=node('div'),checkpointHost=node('div'),replaceConsent=check(),removeConsent=check();
  const basis=()=>({roster,rosterPin:roster.roster_sha256,handoff,handoffPin:handoff.handoff_sha256,bundle:bundle.value,
    bundlePin:project.bundle_sha256,collectionPin:project.handoff_sha256,audit,auditPin:roster.following_audit_sha256});
  const invalidate=()=>{decisionPanel?.clear();decisionPanel=null;revision++;report=null;consent.checked=false;reportConsent.checked=false;replaceConsent.checked=false;removeConsent.checked=false;detail.replaceChildren();refresh();};
  const bundle=pinnedFile('Original selected private project bundle',{verify:async(v,h)=>{
    need(h===project.bundle_sha256,'Original project bundle pin differs.');
    await C.inspectCaseBasis({...basis(),bundle:v});
  },onLoad:()=>{entries.clear();draw();invalidate();},onInvalidate:()=>{entries.clear();draw();invalidate();}});
  const prep=pinnedFile('Original selected local case preparation',{verify:async(v,h)=>{
    need(bundle.value&&v.case_id===selected.value,'Select the exact case and original bundle.');
    await C.inspectCasePreparation(v,h,basis());
  },onLoad:invalidate,onInvalidate:invalidate});
  const observation=pinnedFile('Original minimized native observation bundle (up to 8 MiB)',{verify:async(v,h)=>{
    need(prep.value&&v.plan_sha256===prep.value.observation_plan_sha256,'Observation differs from selected preparation.');
    await verify(v,h,'openworkgraph.native-client-observation-bundle.v1','bundle_sha256');
  },onLoad:invalidate,onInvalidate:invalidate});
  const packet=pinnedFile('Optional original blind acceptance packet',{verify:A.inspectPacket,onLoad:invalidate,onInvalidate:invalidate});
  const grade=pinnedFile('Optional original independent acceptance return',{verify:async(v,h)=>{
    need(packet.value,'Load the original acceptance packet first.');
    await A.verifyReturn(packet.value,packet.pin,v,h);
  },onLoad:invalidate,onInvalidate:invalidate});
  const source=pinnedFile('Optional original source inspection',{verify:async(v,h)=>{
    need(packet.value,'Load the original acceptance packet first.');
    await inspectSourceInspection(v,h,packet.value,packet.pin);
  },onLoad:invalidate,onInvalidate:invalidate});
  function refresh(){
    const current=alive()&&!busy;
    retain.disabled=!current||!bundle.value||!prep.value||prep.value.case_id!==selected.value||!observation.value||
      !hex(nativeReviewPin.value.trim())||!hex(nativeFilePin.value.trim())||!reviewer.value.trim()||!hex(reviewPin.value.trim())||
      !consent.checked||(entries.has(selected.value)&&!replaceConsent.checked)||(associate.checked&&(!packet.value||!blindId.value.trim()||!hex(associationPin.value.trim())));
    remove.disabled=!current||!entries.has(selected.value)||!removeConsent.checked;saveCase.disabled=!current||!entries.has(selected.value);
    make.disabled=!current||!bundle.value||!reportConsent.checked;saveReport.disabled=!current||!report;
    checkpointPanel?.refresh();
  }
  function draw(){
    listHost.replaceChildren(table(['Frozen case','Native observation','Independent grade','Source inspection'],
      roster.cases.map(c=>{const r=entries.get(c.case_id)?.returned;return [c.case_id,LABEL[r?.observation_status??'not_returned'],
        r?.acceptance?.grade_disposition??'Not returned',r?.acceptance?.source_evidence_status??'Not returned'];})));
    refresh();
  }
  selected.onchange=()=>{prep.clear();observation.clear();packet.clear();grade.clear();source.clear();invalidate();};
  for(const control of [reviewer,reviewPin,nativeReviewPin,nativeFilePin,blindId,associationPin])control.oninput=invalidate;
  associate.onchange=invalidate;consent.onchange=reportConsent.onchange=replaceConsent.onchange=removeConsent.onchange=refresh;
  retain.onclick=async()=>{
    if(retain.disabled)return;
    const ticket=revision,id=selected.value,b=basis(),spec={preparation:prep.value,preparationPin:prep.pin,
      observation:observation.value,observationPin:observation.pin,reviewPin:nativeReviewPin.value.trim(),reviewFilePin:nativeFilePin.value.trim(),
      reviewerId:reviewer.value.trim(),reviewRecordPin:reviewPin.value.trim(),acceptance:associate.checked?{
        packet:packet.value,packetPin:packet.pin,blindId:blindId.value.trim(),returned:grade.value,returnPin:grade.pin,
        source:source.value,sourcePin:source.pin,associationReviewPin:associationPin.value.trim()}:null};
    busy=true;refresh();
    try{
      const returned=await C.makeCaseReturn(b,spec,true);
      if(!alive()||ticket!==revision||!consent.checked||returned.case_id!==id)return;
      const next=new Map(entries);next.set(id,{returned,returnPin:returned.return_sha256,spec});
      // Count all retained evidence, including optional private acceptance packets.
      need([...next.values()].reduce((n,e)=>n+enc.encode(canonical(e.spec)).byteLength,0)<=MAX_RETAINED,'Local retained evidence budget exceeded.');
      // Recompute the full denominator before replacing an earlier selection;
      // rejects a duplicate capture or blind item without changing existing entries.
      await C.makeCaseReport(b,[...next.values()],true);
      if(!alive()||ticket!==revision||!consent.checked||(entries.has(id)&&!replaceConsent.checked))return;
      entries.set(id,next.get(id));invalidate();draw();
      msg.textContent='Exact returned case retained: '+returned.return_sha256;
    }catch(_){if(alive())msg.textContent='Case return refused. Check original independently retained pins, exact case lineage, and evidence uniqueness.';}
    finally{busy=false;consent.checked=false;refresh();}
  };
  remove.onclick=()=>{if(remove.disabled)return;entries.delete(selected.value);invalidate();draw();};
  saveCase.onclick=()=>{const r=entries.get(selected.value)?.returned;if(!saveCase.disabled&&r)downloadJson(download,'owg-native-shadow-case-return.json',r);};
  make.onclick=async()=>{
    if(make.disabled)return;
    const ticket=revision,b=basis(),all=[...entries.values()];
    busy=true;decisionPanel?.clear();decisionPanel=null;report=null;detail.replaceChildren();refresh();
    try{
      const r=await C.makeCaseReport(b,all,true);
      if(!alive()||ticket!==revision||!reportConsent.checked)return;
      report=r;detail.replaceChildren(table(['Declared case population','Count'],[['Frozen cases',r.case_count],
        ['Returned cases',r.returned_case_count],['Missing cases',r.missing_case_count],
        ['Independent reviewed grades',r.independent_reviewed_case_count],['Source inspections',r.source_inspection_case_count]]),
        node('p','Exact report SHA-256: '+r.report_sha256+'. No verified business success or execution permission asserted.'));
      decisionPanel=mountImplementationDecision(detail,{inputs:b,entries:all,report:r,reportPin:r.report_sha256,download,isCurrent:()=>alive()&&report===r});
    }catch(_){if(alive())msg.textContent='Case report refused. Check exact retained original evidence and population.';}
    finally{busy=false;reportConsent.checked=false;refresh();}
  };
  saveReport.onclick=()=>{if(!saveReport.disabled&&report)downloadJson(download,'owg-native-shadow-case-report.json',report);};
  root.append(bundle.host,field('Selected frozen case',selected),prep.host,observation.host,
    field('Independent native review pin',nativeReviewPin),field('Independent exact review file pin',nativeFilePin),
    field('Explicitly associate this case with a separate blind acceptance item',associate),packet.host,
    field('Selected blind item ID',blindId),field('Independent case association review pin',associationPin),grade.host,source.host,
    field('Evidence custodian ID',reviewer),field('Independent case reconciliation review pin',reviewPin),
    field('I explicitly reconcile exact retained evidence only; no automatic grade or authorization.',consent),
    field('If replacing a different current case, I have separately retained its original private evidence.',replaceConsent),retain,
    field('I explicitly remove the selected return from this draft population; preserve its original evidence separately.',removeConsent),remove,saveCase,msg,
    listHost,field('I explicitly recompute the full frozen population, including missing cases.',reportConsent),make,detail,saveReport,checkpointHost);
  host.append(root);
  checkpointPanel=mountCaseEvidenceCheckpoint(checkpointHost,{snapshot:()=>({inputs:bundle.value?basis():null,entries:[...entries.values()],report,revision,busy}),
    applyEntries:(next,expected)=>{
      if(!alive()||busy||expected!==revision||!bundle.value)return false;
      entries.clear();for(const e of next)entries.set(e.returned.case_id,e);
      invalidate();draw();return true;
    },download,isCurrent:alive});
  draw();refresh();
  return {clear(){checkpointPanel?.clear();checkpointPanel=null;decisionPanel?.clear();decisionPanel=null;disposed=true;revision++;entries.clear();report=null;root.replaceChildren();}};
}
