/* Manual operator and independent reviewer workspaces.
 * No external network calls. Client use is entirely outside OWG.
 */
import * as m from './implementation_delivery_manual_client.js';
import * as x from './implementation_delivery_manual_exchange.js';
import {canonical,requireValue as need} from './implementation_delivery_study.js';
import {node,box,button,field,check,input,area,fileInput,select,status,table,pinnedFile,downloadJson} from './implementation_delivery_ui_common.js';

function showText(host,label,value){
  const n=node('pre',value);n.style.whiteSpace='pre-wrap';n.style.overflowWrap='anywhere';n.style.maxHeight='22rem';n.style.overflow='auto';
  host.append(node('h4',label),n);
}
function getFile(input){return input.files?.[0]||null;}
const hex=v=>/^[a-f0-9]{64}$/.test(v);
function hashInput(label){
  const n=input('','Independently retained SHA-256',64);
  return {host:field(label,n),control:n,get value(){return n.value.trim();}};
}
function opaque(label,value=''){
  const n=input(value,'Opaque identifier',96);return {host:field(label,n),control:n,get value(){return n.value.trim();}};
}
export function mountManualOperator(host,{download}){
  const panel=box('Assigned manual client shadow exercise');
  panel.append(node('p','Load only your assigned case bundle. Review the exact draft-only prompt. Use the existing independently restricted manual client outside OWG only after your own authorization. Do not send sensitive evidence to an unapproved client or enable tools. A downloaded prompt does not establish that it was actually submitted.'));
  const body=node('div'),message=status('Load the exact original assigned work bundle.');
  let bundle=null,bundlePin=null,generation=0,disposed=false,busy=false;
  function reset(){
    generation++;bundle=null;bundlePin=null;body.replaceChildren();
    message.textContent='Assigned case selection cleared.';
  }
  const original=pinnedFile('Original assigned case work bundle',{
    verify:x.inspectWorkBundle,onLoad:(v,h)=>{if(!disposed){reset();bundle=v;bundlePin=h;draw();}},
    onInvalidate:reset});
  function draw(){
    body.replaceChildren();if(!bundle)return;
    const b=bundle,w=b.work,p=b.plan;
    body.append(node('h3',w.case_id+' — '+w.kind.replaceAll('_',' ')),
      table(['Assigned scope','Retained value'],[['Declared client',w.client],['Declared model',w.declared_model],['Case classification',w.input_classification],
        ['Exact prompt SHA-256',w.prompt_sha256],['Client settings SHA-256',w.settings_sha256],['Client policy review SHA-256',w.policy_review_sha256]]),
      node('p','Inspect the prompt for sensitive data, conflicting requirements and approval boundaries before any external use. No authorization is granted here.'));
    const prompt=box('Exact isolated draft prompt');showText(prompt,'Prompt to review',b.prompt);
    const promptConsent=check(),savePrompt=button('Download exact case prompt text');savePrompt.disabled=true;
    promptConsent.onchange=()=>{savePrompt.disabled=!promptConsent.checked||busy;};
    savePrompt.onclick=()=>{if(!savePrompt.disabled&&bundle===b)download('owg-'+w.case_id+'-draft-prompt.txt','text/plain;charset=utf-8',b.prompt);};
    prompt.append(field('I am authorized to retain this exact case prompt locally and will check sharing separately.',promptConsent),savePrompt);
    const attempt=box('Retain the actual operator-returned transcript'),id=opaque('Opaque unique attempt ID'),
      state=select(m.STATUS.map(v=>[v,v.replaceAll('_',' ')]),'completed'),
      elapsed=input('','Optional elapsed milliseconds',12),failure=select([['','Select failure reason'],['client_error','Client error'],['timeout','Timeout'],
        ['operator_stopped','Operator stopped'],['missing_approval','Missing approval'],['unexpected_tool_activity','Unexpected tool activity'],['other','Other']],''),
      setup=hashInput('Exact retained client setup record SHA-256'),setupFile=fileInput(),hashSetup=button('Hash exact local setup record'),
      tools=check(),fresh=check(),outputFile=fileInput(),output=area('','Exact operator transcript, including failures where available',1024*1024),
      loadOutput=button('Load original returned transcript text'),retain=check(),create=button('Prepare PRIVATE operator return'),
      save=button('Download PRIVATE operator return bundle'),local=status('');
    let returned=null,token=0,exactOutput='';
    function refresh(){
      failure.disabled=busy||state.value==='completed';
      create.disabled=busy||!retain.checked||!id.value||!hex(setup.value);
      save.disabled=busy||!returned;
    }
    function changed(){
      token++;returned=null;retain.checked=false;local.textContent='Attempt changed; prepare a new exact return.';refresh();
    }
    for(const n of [id.control,state,elapsed,failure,setup.control,tools,fresh])n.addEventListener(n.type==='checkbox'||n.tagName==='SELECT'?'change':'input',changed);
    setupFile.onchange=outputFile.onchange=changed;output.oninput=()=>{exactOutput=output.value;changed();};retain.onchange=refresh;
    hashSetup.onclick=async()=>{
      const f=getFile(setupFile),ticket=token;
      if(!f)return;
      try{
        const data=await m.readExactText(f,1024*1024);
        if(disposed||bundle!==b||ticket!==token||f!==getFile(setupFile))return;
        setup.control.value=data.sha256;changed();
        local.textContent='Exact local setup record bytes hashed. This is not permission attestation.';
      }catch(_){local.textContent='Select a bounded exact UTF-8 setup record.';}
    };
    loadOutput.onclick=async()=>{
      const f=getFile(outputFile),ticket=token;
      if(!f)return;
      try{
        const data=await m.readExactText(f,1024*1024);
        if(disposed||bundle!==b||ticket!==token||f!==getFile(outputFile))return;
        exactOutput=data.text;output.value=data.text;changed();local.textContent='Exact returned transcript bytes loaded, including original line endings.';
      }catch(_){local.textContent='Select a bounded exact UTF-8 transcript.';}
    };
    create.onclick=async()=>{
      if(create.disabled||bundle!==b)return;
      const ticket=++token,outer=generation;
      busy=true;returned=null;refresh();
      try{
        const duration=elapsed.value.trim();
        need(duration===''||/^\d+$/.test(duration),'Invalid duration.');
        const spec={attempt_id:id.value,status:state.value,elapsed_ms:duration===''?null:Number(duration),
          output:exactOutput===''?null:exactOutput,failure_reason:state.value==='completed'?null:failure.value,
          client_setup_sha256:setup.value,declared_tools_disabled:tools.checked,declared_fresh_session:fresh.checked};
        const value=await x.makeReturnBundle(b,bundlePin,spec,true);
        if(disposed||bundle!==b||ticket!==token||outer!==generation)return;
        returned=value;local.textContent='Exact operator return bundle pin: '+value.return_bundle_sha256+'. Retain separately. Invocation and output origin remain unverified.';
      }catch(_){if(!disposed&&ticket===token)local.textContent='Return refused. Check exact original prompt, attempt disposition, setup record, duration and returned transcript.';}
      finally{if(!disposed){busy=false;retain.checked=false;refresh();}}
    };
    save.onclick=()=>{if(!save.disabled&&bundle===b)downloadJson(download,'owg-PRIVATE-'+w.case_id+'-return.json',returned);};
    attempt.append(id.host,field('Declared attempt disposition',state),field('Optional elapsed milliseconds',elapsed),field('Failure reason if incomplete',failure),
      setup.host,field('Optional original client setup record file',setupFile),hashSetup,
      field('I declare tools were disabled in the existing client for this attempt.',tools),
      field('I declare this attempt used a fresh isolated session.',fresh),
      field('Original returned transcript file (optional)',outputFile),loadOutput,field('Exact returned transcript text',output),
      field('I explicitly authorize retaining this PRIVATE attempt, including failures. I understand this is operator-declared evidence.',retain),
      create,save,local);
    body.append(prompt,attempt);refresh();
  }
  const clear=button('Clear local assigned case');clear.onclick=()=>{original.clear();reset();};
  panel.append(original.host,clear,message,body);host.append(panel);
  return {clear(){disposed=true;original.clear();reset();}};
}
export function mountManualReviewer(host,{download}){
  const panel=box('Independent manual output reviewer');
  panel.append(node('p','Load the purpose-limited reviewer kit, not the private coordinator mapping. The kit contains original task, case input and returned output; raw text can reveal identities, so blinding is not guaranteed. Keep the independent rubric and evidence of each grade. Unknown items remain unresolved.'));
  const body=node('div'),message=status('Load original reviewer kit with independently retained pin.');
  let kit=null,kitPin=null,rows=[],generation=0,disposed=false,busy=false;
  function reset(){
    generation++;kit=null;kitPin=null;rows=[];body.replaceChildren();message.textContent='Reviewer selection cleared.';
  }
  const original=pinnedFile('Original independent reviewer kit',{
    verify:x.inspectReviewKit,onLoad:(v,h)=>{
      if(disposed)return;reset();kit=v;kitPin=h;
      rows=v.packet.items.map(i=>({review_id:i.review_id,disposition:'unresolved'}));draw();
    },onInvalidate:reset});
  function draw(){
    body.replaceChildren();if(!kit)return;
    const k=kit,p=k.packet;
    const reviewer=opaque('Opaque independent reviewer ID'),rubricFile=fileInput(),loadRubric=button('Validate original independent rubric'),
      rubricMessage=status('Select the original frozen rubric.'),choose=select(p.items.map(i=>[i.review_id,i.review_id]),p.items[0]?.review_id),
      content=node('div'),coverage=status(''),saveConfirm=check(),prepare=button('Prepare independent grade return'),
      save=button('Download independent grade return'),local=status('');
    let rubric=null,returned=null,token=0;
    function refresh(){
      prepare.disabled=busy||!reviewer.value||!saveConfirm.checked;
      save.disabled=busy||!returned;
      coverage.textContent=rows.filter(r=>r.disposition!=='unresolved').length+' reviewed / '+rows.length+' items. Unresolved items are retained.';
    }
    function changed(){token++;returned=null;saveConfirm.checked=false;refresh();}
    reviewer.control.oninput=changed;rubricFile.onchange=()=>{rubric=null;changed();rubricMessage.textContent='Rubric changed; validate the original again.';};
    loadRubric.onclick=async()=>{
      const f=getFile(rubricFile),ticket=token;if(!f)return;
      try{
        const data=await m.readExactText(f,256*1024);
        if(disposed||kit!==k||ticket!==token||f!==getFile(rubricFile))return;
        need(p.items.every(i=>i.rubric_sha256===data.sha256),'Frozen rubric differs.');
        rubric=data.text;changed();rubricMessage.textContent='Exact frozen rubric bytes matched all review items.';
      }catch(_){rubric=null;changed();rubricMessage.textContent='Original rubric refused. Check exact retained bytes.';}
    };
    function item(){
      content.replaceChildren();const a=k.artifacts.find(r=>r.review_id===choose.value);if(!a)return;
      const row=rows.find(r=>r.review_id===a.review_id),kind=select(m.GRADES.map(v=>[v,v]),row.disposition),
        evidence=fileInput(),evidenceText=area('','Independent retained review evidence text',256*1024),
        take=button('Load independent review evidence file'),consent=check(),apply=button('Retain independent grade for this item'),msg=status('');
      let exactEvidence='';
      showText(content,'Original task',a.task);showText(content,'Original untrusted case input',a.input);showText(content,'Original returned draft',a.output);
      function toggle(){apply.disabled=busy||!consent.checked||(kind.value!=='unresolved'&&!rubric);}
      kind.onchange=()=>{token++;consent.checked=false;toggle();};consent.onchange=toggle;
      evidenceText.oninput=()=>{exactEvidence=evidenceText.value;token++;consent.checked=false;toggle();};
      evidence.onchange=()=>{token++;consent.checked=false;toggle();};
      take.onclick=async()=>{
        const f=getFile(evidence),ticket=token;if(!f)return;
        try{
          const data=await m.readExactText(f,256*1024);
          if(disposed||kit!==k||ticket!==token||choose.value!==a.review_id||getFile(evidence)!==f)return;
          exactEvidence=data.text;evidenceText.value=data.text;token++;consent.checked=false;toggle();msg.textContent='Exact review evidence bytes loaded, including original line endings.';
        }catch(_){msg.textContent='Select a bounded UTF-8 review evidence file.';}
      };
      apply.onclick=async()=>{
        if(apply.disabled||kit!==k)return;
        const ticket=++token;busy=true;toggle();refresh();
        try{
          const grade=await x.prepareReviewedGrade(k,kitPin,a.review_id,rubric,exactEvidence,kind.value,true);
          if(disposed||kit!==k||ticket!==token||choose.value!==a.review_id)return;
          rows=rows.map(r=>r.review_id===a.review_id?grade:r);changed();msg.textContent='Independent declared '+grade.disposition+' grade retained. Retain its original review evidence separately.';
        }catch(_){msg.textContent='Grade refused. Match original rubric and retain independent review evidence.';}
        finally{if(!disposed){busy=false;consent.checked=false;toggle();refresh();}}
      };
      content.append(field('Independent declared disposition',kind),field('Optional original review evidence file',evidence),take,
        field('Exact independent review evidence text',evidenceText),field('I independently reviewed the exact task, case input, returned draft and frozen rubric.',consent),apply,msg);toggle();
    }
    choose.onchange=()=>{token++;item();};saveConfirm.onchange=refresh;
    prepare.onclick=async()=>{
      if(prepare.disabled||kit!==k)return;
      const ticket=++token;busy=true;refresh();
      try{
        const result=await m.makeGradeReturn(p,p.packet_sha256,reviewer.value,rows,true);
        if(disposed||kit!==k||ticket!==token)return;
        returned=result;local.textContent='Independent grade return pin: '+result.grade_sha256+'. This does not certify execution, permission or business outcome.';
      }catch(_){local.textContent='Grade return refused. Check every declared grade and reviewer ID.';}
      finally{if(!disposed){busy=false;saveConfirm.checked=false;refresh();}}
    };
    save.onclick=()=>{if(!save.disabled&&kit===k)downloadJson(download,'owg-manual-independent-grade-return.json',returned);};
    body.append(reviewer.host,field('Original frozen independent rubric file',rubricFile),loadRubric,rubricMessage,
      coverage,field('Exact review item',choose),content,
      field('I explicitly authorize retaining this independent grade return, including all unresolved items.',saveConfirm),
      prepare,save,local);item();refresh();
  }
  const clear=button('Clear local reviewer');clear.onclick=()=>{original.clear();reset();};
  panel.append(original.host,clear,message,body);host.append(panel);
  return {clear(){disposed=true;original.clear();reset();}};
}
