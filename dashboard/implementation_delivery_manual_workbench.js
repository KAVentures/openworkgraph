/* Separate manual client roles mounted from the native skill dashboard. */
import {mountManualCoordinator} from './implementation_delivery_ui_manual_coordinator.js';
import {mountManualOperator,mountManualReviewer} from './implementation_delivery_ui_manual_roles.js';
import {inspectPackage} from './implementation_delivery_manual_client.js';
import {node,section,field,select,button,check,status} from './implementation_delivery_ui_common.js';

function localDownload(name,mime,raw){
  const url=URL.createObjectURL(new Blob([raw],{type:mime})),a=document.createElement('a');
  a.href=url;a.download=name;document.body.append(a);
  try{a.click();}finally{a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);}
}
export function mountManualClientExercise(host){
  const panel=section('owgManualClientExercise','Run a reviewed skill as an isolated manual client exercise',
    'Use the existing reviewed package and frozen native shadow roster to prepare case-specific draft-only prompts for your existing AI. This workbench does not invoke a model or grant permissions. All selected files are processed locally in the browser.');
  if(!globalThis.crypto?.subtle||!globalThis.crypto?.getRandomValues){
    panel.append(node('p','A secure browser context is required for exact artifact hashing. Use the existing trusted local dashboard.'));
    host.append(panel);return {acceptPreview:async()=>{throw Error('Secure context required.');}};
  }
  const choice=select([['','Select a role'],['coordinator','Private exercise coordinator'],['operator','Assigned manual client operator'],['reviewer','Independent manual output reviewer']],'');
  const consent=check(),apply=button('Open selected manual exercise role'),message=status('No manual exercise role open.'),content=node('div');
  let current=null,currentRole='',pending=null,generation=0;
  function refresh(){
    apply.disabled=!choice.value||(choice.value===currentRole&&!pending)||!!currentRole&&!consent.checked;
    consent.disabled=!currentRole;
  }
  function mount(role,transfer=null){
    current?.clear();content.replaceChildren();currentRole=role;
    const config={download:localDownload,transferred:transfer};
    current=role==='coordinator'?mountManualCoordinator(content,config):
      role==='operator'?mountManualOperator(content,config):mountManualReviewer(content,config);
    consent.checked=false;pending=null;
    message.textContent='Opened '+role+' role. Previously retained artifacts must be imported explicitly.';refresh();
  }
  choice.onchange=()=>{consent.checked=false;refresh();};consent.onchange=refresh;
  apply.onclick=()=>{
    if(apply.disabled)return;
    const role=choice.value,transfer=role==='coordinator'?pending:null;
    generation++;mount(role,transfer);
  };
  panel.append(node('p','Use separate authorized sessions for coordinator, operator and independent reviewer. Selecting a role is not account authorization. Changing roles clears mounted private data; export needed artifacts first.'),
    field('Manual exercise participant role',choice),
    field('I retained needed artifacts and intend to clear the current role before switching.',consent),apply,message,content);
  host.append(panel);refresh();
  return {async acceptPreview(value){
    const ticket=++generation;
    const manifest=value.manifest,instructions=value.rendered_files?.['CHATGPT_INSTRUCTIONS.md'];
    await inspectPackage(manifest,manifest.package_sha256,instructions);
    if(ticket!==generation)return;
    pending={manifest,instructions};choice.value='coordinator';panel.open=true;
    consent.checked=false;
    message.textContent='Exact reviewed package snapshot ready to transfer. Open the coordinator role explicitly; retain the roster and independent pins separately.';
    refresh();
  }};
}
