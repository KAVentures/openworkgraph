/* Arm operator workstation. Never receives the private reference truth or mapping. */
import * as op from './implementation_delivery_operator.js';
import {DISCOVERY_STATUSES,requireValue} from './implementation_delivery_study.js';
import {node,button,field,select,input,area,fileInput,check,status,section,box,list,table,clone,opaqueError,
  downloadJson,pinnedFile,digestField,utcLabel} from './implementation_delivery_ui_common.js';

const SCOPE_LABELS={source_state_sha256:'Frozen source state',documentation_sha256:'Company documentation',
  connector_scope_sha256:'Authorized connector scope',task_sha256:'Exact task instructions',model_settings_sha256:'Model settings',owg_evidence_artifact_sha256:'Exact OWG treatment evidence'};
const ARMLABEL={native:'Native AI without OWG evidence',owg:'Same AI with OWG evidence'};
export function mountStudyOperator(host,{download}){
  const panel=section('owgStudyOperator','Study participant: return discovery candidates',
    'Use only your assigned work order. The private truth roster and the other arm are not needed. Work in the authorized AI client outside OWG. This panel never invokes a model or shares files.');
  const summary=node('div'),form=node('div'),message=status('Load an arm-specific work order.'),save=button('Download arm return bundle');
  let order=null,orderPin=null,draft=null,checked=new Map(),busy=false,generation=0,result=null;
  function refresh(){
    save.disabled=busy||!result;
  }
  function invalidate(){
    generation++;result=null;refresh();
  }
  function reset(){
    invalidate();order=null;orderPin=null;draft=null;checked=new Map();summary.replaceChildren();form.replaceChildren();
    message.textContent='Load an arm-specific work order.';refresh();
  }
  const imported=pinnedFile('Assigned arm work order',{
    verify:op.inspectOrder,onLoad:(v,p)=>{
      reset();order=v;orderPin=p;draft=op.workReturnTemplate(order);
      summary.append(node('h4',ARMLABEL[order.arm]),table(['Frozen field','Value'],[
        ['Unit',order.unit_id],['Operator',order.operator_id],['Model',order.model_id],
        ['Window start',utcLabel(order.start_minute)],['Window end',utcLabel(order.end_minute)],
        ['Study',order.plan_sha256],['Protocol',order.protocol_sha256]]));
      render();
    },onInvalidate:reset});
  function render(){
    form.replaceChildren();if(!order)return;
    const disposition=select(DISCOVERY_STATUSES.map(x=>[x,x.replaceAll('_',' ')]),draft.status);
    const confirmation=check(),finish=button('Validate complete arm return');
    function changed(){
      invalidate();confirmation.checked=false;message.textContent='Local draft changed. Validate again before downloading.';
    }
    disposition.onchange=()=>{
      draft.status=disposition.value;changed();render();
    };
    form.append(field('Discovery disposition',disposition));
    if(draft.status==='completed'){
      const scope=box('Check the original frozen scope files');
      scope.append(node('p','Select each original file used for this arm. The browser hashes exact bytes and compares the work-order pin; it does not retain or transmit the file content.'));
      for(const key of op.assignedArtifactFields(order)){
        const label=SCOPE_LABELS[key];
        const item=box(label),f=fileInput(),verify=button('Check exact file'),msg=status(checked.get(key)===true?'Exact bytes match the order.':'Not checked.');
        item.append(node('p','Expected SHA-256: '+order[key]),f,verify,msg);
        f.onchange=()=>{
          checked.delete(key);draft.scope_artifacts_matched_declared[key]=false;changed();
          msg.textContent='File changed; check again.';
        };
        verify.onclick=async()=>{
          const selected=f.files?.[0],localOrder=order,localPin=orderPin,ticket=++generation;
          if(!selected){msg.textContent='Choose an original scope file.';return;}
          result=null;refresh();verify.disabled=true;
          try{
            const r=await op.compareOrderArtifact(localOrder,localPin,key,selected);
            if(ticket!==generation||order!==localOrder||f.files?.[0]!==selected)return;
            checked.set(key,r.matches);draft.scope_artifacts_matched_declared[key]=r.matches;
            msg.textContent=r.matches?'Exact bytes match.':'Mismatch: '+r.actual_sha256;
            confirmation.checked=false;
          }catch(e){if(ticket===generation)msg.textContent=opaqueError(e);}
          finally{verify.disabled=false;}
        };
        scope.append(item);
      }
      form.append(scope);
      for(const [key,label] of [['request_sha256','Actual retained request or prepared-input artifact'],
        ['output_sha256','Complete retained model output artifact']]){
        form.append(digestField(label,draft[key],v=>{draft[key]=v;changed();}).host);
      }
      const candidates=box('All returned candidates, including duplicates and unsupported items');
      candidates.append(node('p','Do not filter results against private ground truth. If the external output contains no opportunities, leave the list empty. Candidate descriptions should be accurate, reviewed transcriptions of returned proposals, not improved answers.'));
      const candidateRows=node('div'),add=button('Add returned candidate');
      function drawCandidates(){
        candidateRows.replaceChildren();
        for(let i=0;i<draft.candidates.length;i++){
          const row=draft.candidates[i],item=box('Candidate '+(i+1)),id=input(row.candidate_id,'Opaque candidate ID'),
            description=area(row.description,'Exact candidate description'),remove=button('Remove candidate from draft');
          id.oninput=()=>{row.candidate_id=id.value;changed();};
          description.oninput=()=>{row.description=description.value;changed();};
          remove.onclick=()=>{draft.candidates.splice(i,1);changed();drawCandidates();};
          item.append(field('Candidate ID',id),field('Candidate description',description),
            digestField('Candidate artifact digest',row.output_sha256,v=>{row.output_sha256=v;changed();}).host,remove);
          candidateRows.append(item);
        }
        add.disabled=draft.candidates.length>=100;
      }
      add.onclick=()=>{
        if(draft.candidates.length>=100)return;
        let n=draft.candidates.length+1;
        while(draft.candidates.some(r=>r.candidate_id==='candidate_'+n))n++;
        draft.candidates.push({candidate_id:'candidate_'+n,description:'',output_sha256:''});changed();drawCandidates();
      };
      candidates.append(candidateRows,add);drawCandidates();form.append(candidates);
      form.append(field('I retained every returned candidate, checked the exact assigned artifacts, used only the assigned context, and did not add answers after seeing independent grades.',confirmation));
    }else{
      form.append(node('p','This disposition retains the planned arm in the denominator. It cannot be returned as a successful completed discovery.'),
        field('I confirm this incomplete disposition.',confirmation));
    }
    finish.onclick=async()=>{
      if(busy||!confirmation.checked)return;
      const selected=order,pin=orderPin,ticket=++generation;
      const spec=draft.status==='completed'?{...clone(draft),assigned_context_only_declared:confirmation.checked}:{status:draft.status};
      busy=true;result=null;refresh();finish.disabled=true;
      try{
        const value=await op.makeWorkReturn(selected,pin,spec,true);
        if(ticket!==generation||order!==selected)return;
        result={work_order:selected,order_sha256:pin,work_return:value,return_sha256:value.return_sha256};
        message.textContent='Return validated. Retain the return SHA-256 separately: '+value.return_sha256;
      }catch(e){if(ticket===generation)message.textContent=opaqueError(e);}
      finally{busy=false;finish.disabled=false;refresh();}
    };
    form.append(finish);
  }
  save.onclick=()=>{
    if(!result||busy)return;
    downloadJson(download,'owg-discovery-arm-return.json',result);
  };
  panel.append(imported.host,summary,form,message,save);host.append(panel);refresh();
  return {clear:()=>imported.clear()};
}
