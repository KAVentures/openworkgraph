(() => {
  // Connections → "Set up local AI". One confirmed click detects Ollama, offers
  // its official installer, starts it, downloads a small model with progress,
  // runs the synthetic check and saves the endpoint. llama.cpp: connect a
  // llama-server that is already running. AI access is never changed here.

  const NAMES={ollama:'Ollama','llama.cpp':'llama.cpp'};
  const PULL_MODEL=/^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?(?:\/[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?)?(?::[A-Za-z0-9][A-Za-z0-9._-]{0,63})?$/;

  function formatBytes(n){
    if(!Number.isFinite(n)||n<=0)return '0 MB';
    if(n>=1e9)return (n/1e9).toFixed(2)+' GB';
    return Math.max(1,Math.round(n/1e6))+' MB';
  }

  function validModel(runtime,name){
    if(typeof name!=='string'||!name)return false;
    if(runtime==='ollama')return !name.includes('..')&&PULL_MODEL.test(name);
    return /^[A-Za-z0-9][A-Za-z0-9._:/-]{0,119}$/.test(name);
  }

  // The steps the person agrees to, listed before anything runs.
  function plan(info,runtime,model){
    const detected=info?.detected||{};
    const steps=[];
    if(runtime==='llama.cpp'){
      steps.push(`Use the llama-server already running on 127.0.0.1:${detected.port}.`);
    }else if(detected.running){
      steps.push(`Use Ollama ${detected.version||''} already running on 127.0.0.1:${detected.port}.`.replace('  ',' '));
    }else if(detected.installed){
      steps.push(`Start Ollama on 127.0.0.1:${detected.port} and wait for it.`);
    }else{
      const install=detected.install||{};
      if(install.runnable&&install.command){
        steps.push(`Install Ollama by running this official command:\n    ${install.command}`);
        steps.push(`Start Ollama on 127.0.0.1:${detected.port} and wait for it.`);
      }else{
        return {blocked:true,install,steps:[]};
      }
    }
    if(runtime==='ollama'){
      const present=(detected.models||[]).includes(model.includes(':')?model:model+':latest');
      const size=model===info?.recommended_model?` (${info.recommended_model_size})`:'';
      steps.push(present?`Use ${model}, already downloaded.`:`Download the model ${model}${size} through Ollama.`);
    }
    steps.push('Send one synthetic test prompt. No work history is sent.');
    steps.push('Save this server and model as your local AI setting.');
    return {blocked:false,steps,install_command:!detected.running&&!detected.installed?detected.install?.command:undefined};
  }

  function confirmText(planned){
    return 'Set up local AI?\n\n'+planned.steps.map((s,i)=>`${i+1}. ${s}`).join('\n')
      +'\n\nThis does not turn on AI access. That stays a separate switch.';
  }

  const FAILURES={
    not_installed:'Ollama is not installed on this computer.',
    install_failed:'The Ollama installer did not finish.',
    install_needs_terminal:'Installing Ollama needs administrator rights. Run the command below in a terminal, then set up again.',
    start_failed:'Ollama did not start.',
    not_running:'llama-server is not answering.',
    pull_failed:'The model download failed.',
    pull_interrupted:'The download was interrupted. Set up again to resume it.',
    check_failed:'The model did not pass the synthetic test. Nothing was saved.',
    unexpected:'Setup stopped unexpectedly. Try again.'
  };
  const PHASES={detecting:'Checking for the server…',installing:'Installing Ollama…',starting:'Starting Ollama…',
    pulling:'Downloading the model…',checking:'Sending a synthetic test…',saving:'Saving the setting…'};

  // Pure view model: what the panel shows for a server reply. Unit tested.
  function view(info){
    const job=info?.job||null;
    const access=info?.ai_access_enabled?'on':'off';
    const accessNote=`Setup never changes AI access. It is a separate switch and is ${access.toUpperCase()} now.`;
    const out={state:'idle',message:'',progress:null,canStart:true,canCancel:false,accessNote,log:[]};
    if(!info){return {...out,state:'loading',canStart:false,message:'Checking this computer…'};}
    if(job&&job.status==='running'){
      out.state='running';out.canStart=false;out.canCancel=true;
      out.message=job.message||PHASES[job.phase]||'Working…';
      if(job.phase==='pulling'&&job.progress){
        const {completed=0,total=0,status=''}=job.progress;
        out.progress=total>0?{value:completed,max:total}:{value:null,max:null};
        out.message=total>0?`Downloading ${job.model}: ${formatBytes(completed)} of ${formatBytes(total)} (${Math.floor(completed*100/total)}%)`
          :`Downloading ${job.model}: ${status||'starting'}…`;
      }
      out.log=job.install_log||[];
      return out;
    }
    if(job&&job.status==='cancelled'){
      return {...out,state:'cancelled',message:job.message||'Setup cancelled. Set up again to resume.'};
    }
    if(job&&job.status==='failed'){
      return {...out,state:'failed',message:job.message||FAILURES[job.failure]||FAILURES.unexpected,
        install:job.install||null,log:job.install_log||[],failure:job.failure};
    }
    if(job&&job.status==='done'){
      const saved=job.saved||info.saved||{};
      return {...out,state:'done',message:`Set up: ${saved.model} on ${saved.base_url}. AI access was not changed.`};
    }
    if(info.saved){
      out.state='saved';
      out.message=`Current setting: ${info.saved.model} on ${info.saved.base_url}.`;
    }
    return out;
  }

  window.OWGLocalAiSetup={formatBytes,validModel,plan,confirmText,view,NAMES};
  if(typeof document==='undefined'||!document.createElement)return;

  // --- DOM -----------------------------------------------------------------------
  let info=null,timer=null;

  async function call(path,options){
    await window.__owgAuthReady;
    const response=await fetch(path,{cache:'no-store',...(options||{})});
    const body=await response.json().catch(()=>({}));
    if(!response.ok&&response.status!==409){const error=new Error(body.detail||`Request failed (${response.status})`);error.body=body;throw error;}
    return body;
  }

  function mount(){
    if(document.querySelector('#owgLocalAiSetup'))return true;
    const anchor=document.querySelector('#owgConnections .local-model-check');
    if(!anchor)return false;
    const section=document.createElement('details');
    section.id='owgLocalAiSetup';
    section.className='local-model-check';
    section.innerHTML=`
      <summary>Set up local AI</summary>
      <p>Run an AI model on this computer with Ollama. One click checks for Ollama, offers its official installer, starts it, downloads a small model and tests it. You confirm every step first. For llama.cpp, start llama-server yourself; setup then connects it.</p>
      <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center">
        <label>Server <select id="owgSetupRuntime"><option value="ollama">Ollama (recommended)</option><option value="llama.cpp">llama.cpp (running llama-server)</option></select></label>
        <label>Port <input type="number" id="owgSetupPort" min="1" max="65535" inputmode="numeric" placeholder="11434" style="width:7em"></label>
        <label>Model <input id="owgSetupModel" spellcheck="false" autocomplete="off" style="width:12em"><select id="owgSetupModelChoice" aria-label="Model" hidden></select></label>
        <button type="button" class="secondary" id="owgSetupStart">Set up</button>
        <button type="button" class="ghost" id="owgSetupCancel" hidden>Cancel</button>
      </div>
      <progress id="owgSetupProgress" hidden style="width:100%;margin-top:8px"></progress>
      <p role="status" id="owgSetupStatus"></p>
      <div id="owgSetupInstall"></div>
      <pre id="owgSetupLog" hidden style="max-height:9em;overflow:auto;font-size:11.5px;background:#f3f4f0;padding:6px 8px;border-radius:8px"></pre>
      <div class="sub" id="owgSetupAccess"></div>`;
    anchor.before(section);
    const $=id=>section.querySelector('#'+id);
    const runtime=$('owgSetupRuntime'),port=$('owgSetupPort'),model=$('owgSetupModel'),choice=$('owgSetupModelChoice');
    const startBtn=$('owgSetupStart'),cancelBtn=$('owgSetupCancel'),status=$('owgSetupStatus');
    const bar=$('owgSetupProgress'),installBox=$('owgSetupInstall'),log=$('owgSetupLog'),access=$('owgSetupAccess');
    const selectedModel=()=>runtime.value==='ollama'?model.value.trim():choice.value;
    const query=()=>{
      const q=new URLSearchParams({runtime:runtime.value});
      if(port.value.trim())q.set('port',port.value.trim());
      return q;
    };

    function render(){
      const v=view(info);
      status.textContent=v.message;
      access.textContent=v.accessNote;
      startBtn.disabled=!v.canStart;startBtn.textContent=(v.state==='failed'||v.state==='cancelled')?'Set up again':'Set up';
      cancelBtn.hidden=!v.canCancel;
      runtime.disabled=port.disabled=model.disabled=choice.disabled=v.state==='running';
      bar.hidden=!v.progress;
      if(v.progress){if(v.progress.max){bar.max=v.progress.max;bar.value=v.progress.value;}else bar.removeAttribute('value');}
      log.hidden=!v.log.length;log.textContent=v.log.join('\n');
      const isLlama=runtime.value==='llama.cpp';
      model.hidden=isLlama;choice.hidden=!isLlama;
      if(isLlama&&v.state!=='running'){
        const models=info?.detected?.models||[];const keep=choice.value;
        choice.replaceChildren(...models.map(id=>new Option(id,id)));
        if(models.includes(keep))choice.value=keep;
      }
    }

    function showInstall(install){
      installBox.replaceChildren();
      if(!install)return;
      const note=document.createElement('p');
      if(install.url){
        note.textContent=`${install.note||''} `;
        const link=document.createElement('a');link.href=install.url;link.target='_blank';link.rel='noopener';
        link.textContent='Open the official Ollama installer';note.append(link);
      }else if(install.command){
        note.textContent=install.note||'Run this official command:';
        const code=document.createElement('code');code.textContent=install.command;
        code.style.cssText='display:block;margin-top:6px;padding:8px 10px;border-radius:8px;background:#f3f4f0;white-space:pre-wrap';
        note.append(code);
      }else note.textContent=install.note||'';
      installBox.append(note);
    }

    async function load(detect=true){
      try{
        const q=query();if(!detect)q.set('detect','0');
        const next=await call('/v1/local-ai/setup?'+q);
        info={...info,...next,detected:detect?next.detected:info?.detected};
      }catch(error){status.textContent=error.message||'Could not check this computer.';return;}
      render();
      const running=info.job?.status==='running';
      clearTimeout(timer);
      if(running)timer=setTimeout(()=>load(false),700);
      else if(info.job&&['failed','cancelled'].includes(info.job.status))showInstall(info.job.install);
    }

    startBtn.onclick=async()=>{
      installBox.replaceChildren();
      const chosen=selectedModel();
      if(port.value.trim()&&!(Number.isInteger(Number(port.value))&&Number(port.value)>=1&&Number(port.value)<=65535)){
        status.textContent='Enter a port number from 1 to 65535.';return;
      }
      if(!validModel(runtime.value,chosen)){
        status.textContent=runtime.value==='ollama'?'Enter an Ollama model name, for example qwen3:0.6b.':'Start llama-server with a model, then choose it here.';
        await load();return;
      }
      await load();
      if(!info?.detected)return;
      if(runtime.value==='llama.cpp'&&!info.detected.running){
        status.textContent='llama-server is not answering. Start it with a model, for example: llama-server -hf ggml-org/Qwen3-0.6B-GGUF, then set up again.';
        showInstall({note:'llama.cpp is not installed by OpenWorkGraph. See its quick start:',url:info.detected.guide});return;
      }
      const planned=plan(info,runtime.value,chosen);
      if(planned.blocked){
        const install=planned.install||{};
        status.textContent='Ollama is not installed on this computer.';
        showInstall(install);
        if(install.url&&window.confirm('Open the official Ollama installer download in a new tab?\n\n'+install.url+'\n\nRun it, then choose Set up again.'))window.open(install.url,'_blank','noopener');
        return;
      }
      if(!window.confirm(confirmText(planned)))return;
      const body={runtime:runtime.value,model:chosen,confirm:true};
      if(port.value.trim())body.port=Number(port.value);
      if(planned.install_command)body.install_command=planned.install_command;
      try{
        const started=await call('/v1/local-ai/setup',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
        info={...info,...started};
      }catch(error){status.textContent=error.message||'Could not start setup.';return;}
      render();await load(false);
    };
    cancelBtn.onclick=async()=>{
      try{info={...info,...await call('/v1/local-ai/setup/cancel',{method:'POST'})};}catch(_){}
      render();
    };
    runtime.onchange=()=>{port.value='';port.placeholder=runtime.value==='ollama'?'11434':'8080';installBox.replaceChildren();load();};
    port.onchange=()=>load();
    section.addEventListener('toggle',()=>{if(section.open)load();});
    model.value='qwen3:0.6b';
    load(false);
    return true;
  }

  function install(){
    if(mount())return;
    const retry=setInterval(()=>{if(mount())clearInterval(retry);},500);
    setTimeout(()=>clearInterval(retry),30000);
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',install);else install();
})();
