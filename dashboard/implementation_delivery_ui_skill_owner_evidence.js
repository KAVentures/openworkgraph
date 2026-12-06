/* Local owner evidence comparison, bound to the exact current follow-up. */
import * as E from './implementation_delivery_skill_owner_evidence.js';
import {node,section,box,button,field,select,input,check,status,table,pinnedFile,downloadJson,fileInput,utcLabel} from './implementation_delivery_ui_common.js';
import {requireValue as need} from './implementation_delivery_study.js';
const hex=v=>/^[a-f0-9]{64}$/.test(v);
const words=v=>String(v).replaceAll('_',' ');
export function mountOwnerEvidence(host,{basis,download,isCurrent=()=>true}){
  const root=section('owgOwnerEvidenceIntake','Reconcile original owner-submitted evidence',
    'Compare selected original local file bytes with exact current submitted references, or explicitly retain missing and non-byte references. This is not a project review or source truth verification.');
  host.append(root);
  const b=basis,submitted=b.followup.rows.filter(r=>r.owner_status==='review_submitted');
  if(!submitted.length){root.append(node('p','No current submitted owner review requires intake.'));return;}
  const choose=select([['','Select current submitted action'],...submitted.map(r=>[r.action_sha256,r.project_id+' / '+r.skill_name])]),
    open=button('Load exact submitted reference inventory'),msg=status('Select the current action to reconcile.'),
    work=node('div'),resultHost=node('div');
  let revision=0,busy=false,result=null,selected=null;
  const alive=()=>root.isConnected&&isCurrent();
  function invalidate(){revision++;result=null;selected=null;work.replaceChildren();resultHost.replaceChildren();refresh();}
  function refresh(){choose.disabled=busy;open.disabled=!alive()||busy||!choose.value;}
  choose.onchange=invalidate;
  function showResult(v){
    resultHost.replaceChildren(node('p','Intake SHA-256: '+v.intake_sha256+'. Retain independently.'),
      table(['Exact reference disposition','Count'],Object.entries(v.result_counts).map(([k,n])=>[words(k),n])),
      node('p','Fresh separate project review remains required even if every raw digest matches.'));
  }
  function draw(v){
    const controls=[],reviewer=input('','Opaque independent reviewer label',96),
      pin=input('','Independent intake review SHA-256',64),at=node('input'),confirm=check(),
      make=button('Freeze complete owner evidence intake'),save=button('Download minimized evidence intake');
    at.type='datetime-local';at.step='60';at.value=new Date(b.followup.declared_review_minute*60000).toISOString().slice(0,16);
    const valid=()=>alive()&&selected===v;
    let hashes=0;
    function sync(){
      for(const x of controls){
        x.file.disabled=x.mode.value!=='compared_raw_sha256'||x.busy||busy;
        x.hash.disabled=x.file.disabled||!x.file.files?.[0];
        x.pin.disabled=x.mode.value==='not_examined';
      }
      make.disabled=!valid()||busy||hashes>0||!confirm.checked||!reviewer.value.trim()||!hex(pin.value.trim())||!at.value||
        controls.some(x=>x.mode.value!=='not_examined'&&!hex(x.pin.value.trim())||x.mode.value==='compared_raw_sha256'&&!x.measurement);
      save.disabled=!valid()||busy||!result;
    }
    function edit(){revision++;result=null;confirm.checked=false;resultHost.replaceChildren();sync();}
    const group=box('Exact current owner reference inventory');
    group.append(node('p',v.project_id+' / '+v.skill_name+' · submitted by '+v.owner_id+' · '+v.evidence_sha256s.length+' exact references. Received '+utcLabel(v.declared_received_minute)+'.'));
    for(const ref of v.evidence_sha256s){
      const mode=select(E.DISPOSITIONS.map(s=>[s,words(s)]),'not_examined'),file=fileInput(),
        hash=button('Compare exact selected file bytes'),record=input('','Independent reference review SHA-256',64),
        note=status('No original examined.'),row=box(ref),
        x={ref,mode,file,hash,pin:record,measurement:null,busy:false,generation:0};
      controls.push(x);
      function clear(){x.generation++;x.measurement=null;file.value='';note.textContent='No raw byte comparison retained.';edit();}
      mode.onchange=clear;record.oninput=edit;
      file.onchange=()=>{x.generation++;x.measurement=null;note.textContent='File changed; compare again.';edit();};
      hash.onclick=async()=>{
        if(hash.disabled||!file.files?.[0])return;
        const chosen=file.files[0],ticket=++x.generation;x.busy=true;hashes++;x.measurement=null;edit();
        try{
          const measured=await E.compareLocalFile(chosen);
          if(!valid()||ticket!==x.generation||chosen!==file.files?.[0]||mode.value!=='compared_raw_sha256')return;
          x.measurement=measured;note.textContent=(measured.observed_raw_sha256===ref?'Raw digest matches. ':'Raw digest differs. ')+measured.observed_byte_count+' bytes; no contents retained.';
        }catch(_){if(valid()&&ticket===x.generation)note.textContent='Local byte comparison refused; check the original and size limit.';}
        finally{x.busy=false;hashes--;if(valid())edit();}
      };
      row.append(field('Reference disposition',mode),field('Original file (raw-byte SHA-256 only)',file),hash,note,
        field('Independent reference review record SHA-256',record));group.append(row);
    }
    reviewer.oninput=pin.oninput=at.oninput=edit;confirm.onchange=sync;
    make.onclick=async()=>{
      if(make.disabled)return;
      const t=revision;busy=true;result=null;resultHost.replaceChildren();refresh();sync();
      try{
        const ms=Date.parse(at.value+'Z');need(Number.isFinite(ms)&&new Date(ms).toISOString().slice(0,16)===at.value,'Invalid declared UTC minute.');
        const value=await E.makeIntake(b,{action_sha256:v.action_sha256,reviewer_id:reviewer.value.trim(),review_record_sha256:pin.value.trim(),
          declared_review_minute:ms/60000,references:controls.map(x=>({
            reference_sha256:x.ref,disposition:x.mode.value,
            observed_raw_sha256:x.measurement?.observed_raw_sha256??null,observed_byte_count:x.measurement?.observed_byte_count??null,
            review_record_sha256:x.mode.value==='not_examined'?null:x.pin.value.trim()
          }))},true);
        if(!valid()||t!==revision||!confirm.checked)return;
        result=value;showResult(value);msg.textContent='Complete selected reference intake prepared.';
      }catch(_){if(valid()&&t===revision)msg.textContent='Intake refused. Check exact current submission, reviewer labels, declared times and reference dispositions.';}
      finally{busy=false;confirm.checked=false;refresh();if(valid())sync();}
    };
    save.onclick=()=>{if(!save.disabled&&valid())downloadJson(download,'owg-company-owner-evidence-intake.json',result);};
    group.append(field('Declared separate reviewer label',reviewer),field('Independent overall review SHA-256',pin),
      field('Declared review UTC minute',at),field('I explicitly retain these reference comparisons only, not project approval.',confirm),make,save);
    work.replaceChildren(group);sync();
  }
  open.onclick=async()=>{
    if(open.disabled)return;
    const action=choose.value,t=++revision;busy=true;selected=null;result=null;work.replaceChildren();resultHost.replaceChildren();refresh();
    try{
      const v=await E.inspectSubmission(b,action);
      if(alive()&&t===revision&&choose.value===action){selected=v;msg.textContent='Exact current submitted references loaded.';}
    }catch(_){if(alive()&&t===revision)msg.textContent='Original current submission could not be reconciled.';}
    finally{busy=false;refresh();if(alive()&&t===revision&&selected)draw(selected);}
  };
  const existing=pinnedFile('Revalidate earlier minimized intake against current history',{
    verify:async(v,h)=>{need(alive(),'Current portfolio changed.');await E.verifyIntake(v,h,b);need(alive(),'Current portfolio changed.');},
    onLoad:(v)=>{if(alive())msg.textContent='Prior intake matches this exact current basis. SHA-256: '+v.intake_sha256;},
    onInvalidate:()=>{}
  });
  root.append(field('Current submitted action',choose),open,work,msg,resultHost,existing.host);refresh();
}
