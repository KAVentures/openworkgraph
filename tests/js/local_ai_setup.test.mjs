import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import {fileURLToPath} from 'node:url';

const here=path.dirname(fileURLToPath(import.meta.url));
const source=fs.readFileSync(path.join(here,'..','..','dashboard','local_ai_setup.js'),'utf8');

// Load only the pure state logic: without a document the script stops before the DOM part.
function load(){
  const window={};
  vm.runInNewContext(source,{window});
  return window.OWGLocalAiSetup;
}
const raw=load();
// Results come from another realm; copy them so deepEqual compares plain values.
const setup=Object.fromEntries(Object.entries(raw).map(([k,f])=>[k,typeof f==="function"?(...a)=>JSON.parse(JSON.stringify(f(...a))??"null"):f]));
const base={ai_access_enabled:false,recommended_model:'qwen3:0.6b',recommended_model_size:'about 520 MB',saved:null};

test('script parses and exposes the state logic without a DOM',()=>{
  assert.doesNotThrow(()=>new Function(source));
  for(const name of ['view','plan','confirmText','validModel','formatBytes'])assert.equal(typeof setup[name],'function',name);
});

test('loading, idle and saved states',()=>{
  assert.equal(setup.view(null).state,'loading');
  assert.equal(setup.view(null).canStart,false);
  const idle=setup.view({...base,job:null});
  assert.equal(idle.state,'idle');assert.equal(idle.canStart,true);assert.equal(idle.canCancel,false);
  const saved=setup.view({...base,job:null,saved:{model:'qwen3:0.6b',base_url:'http://127.0.0.1:11434/v1'}});
  assert.equal(saved.state,'saved');assert.match(saved.message,/qwen3:0\.6b on http:\/\/127\.0\.0\.1:11434\/v1/);
});

test('download progress is shown with a determinate bar and can be cancelled',()=>{
  const v=setup.view({...base,job:{status:'running',phase:'pulling',model:'qwen3:0.6b',
    progress:{status:'pulling abc',completed:260e6,total:520e6}}});
  assert.equal(v.state,'running');assert.equal(v.canCancel,true);assert.equal(v.canStart,false);
  assert.deepEqual(v.progress,{value:260e6,max:520e6});
  assert.match(v.message,/260 MB of 520 MB \(50%\)/);
  const unknown=setup.view({...base,job:{status:'running',phase:'pulling',model:'m',progress:{status:'pulling manifest',completed:0,total:0}}});
  assert.deepEqual(unknown.progress,{value:null,max:null});
  assert.match(unknown.message,/pulling manifest/);
});

test('other running phases show their message without a bar',()=>{
  const v=setup.view({...base,job:{status:'running',phase:'starting',message:'Starting Ollama…'}});
  assert.equal(v.progress,null);assert.equal(v.message,'Starting Ollama…');
  const install=setup.view({...base,job:{status:'running',phase:'installing',install_log:['line 1']}});
  assert.deepEqual(install.log,['line 1']);
});

test('failed, interrupted and cancelled jobs can be retried',()=>{
  for(const job of [
    {status:'failed',failure:'pull_interrupted',message:'The download was interrupted. Start setup again to resume it.'},
    {status:'failed',failure:'pull_failed'},
    {status:'cancelled',message:'Setup cancelled.'},
  ]){
    const v=setup.view({...base,job});
    assert.equal(v.canStart,true,job.failure||job.status);
    assert.equal(v.canCancel,false);
    assert.ok(v.message.length>0);
  }
  assert.equal(setup.view({...base,job:{status:'failed',failure:'pull_failed'}}).message,'The model download failed.');
});

test('done never claims AI access changed, and the note always names the switch',()=>{
  const v=setup.view({...base,job:{status:'done',saved:{model:'qwen3:0.6b',base_url:'http://127.0.0.1:11434/v1'}}});
  assert.equal(v.state,'done');assert.match(v.message,/AI access was not changed/);
  assert.match(v.accessNote,/never changes AI access/);assert.match(v.accessNote,/OFF now/);
  assert.match(setup.view({...base,ai_access_enabled:true,job:null}).accessNote,/ON now/);
});

test('the confirmation lists the exact install command and every step',()=>{
  const info={...base,detected:{running:false,installed:false,port:11434,models:[],
    install:{method:'official_script',runnable:true,command:'curl -fsSL https://ollama.com/install.sh | sh'}}};
  const planned=setup.plan(info,'ollama','qwen3:0.6b');
  assert.equal(planned.blocked,false);
  assert.equal(planned.install_command,'curl -fsSL https://ollama.com/install.sh | sh');
  const text=setup.confirmText(planned);
  assert.match(text,/curl -fsSL https:\/\/ollama\.com\/install\.sh \| sh/);
  assert.match(text,/Download the model qwen3:0\.6b \(about 520 MB\)/);
  assert.match(text,/synthetic test/);assert.match(text,/does not turn on AI access/);
});

test('no runnable installer blocks setup and offers the official download instead',()=>{
  const info={...base,detected:{running:false,installed:false,port:11434,models:[],
    install:{method:'download',runnable:false,url:'https://ollama.com/download/Ollama.dmg'}}};
  const planned=setup.plan(info,'ollama','qwen3:0.6b');
  assert.equal(planned.blocked,true);assert.equal(planned.install.url,'https://ollama.com/download/Ollama.dmg');
});

test('running or installed Ollama needs no install command; present models are not downloaded',()=>{
  const running=setup.plan({...base,detected:{running:true,installed:true,version:'0.40.30',port:11434,models:['qwen3:0.6b']}},'ollama','qwen3:0.6b');
  assert.equal(running.install_command,undefined);
  assert.match(setup.confirmText(running),/already downloaded/);
  const stopped=setup.plan({...base,detected:{running:false,installed:true,port:11434,models:[]}},'ollama','llama3.2');
  assert.equal(stopped.install_command,undefined);assert.match(stopped.steps[0],/Start Ollama/);
  const llama=setup.plan({...base,detected:{running:true,port:8080,models:['m.gguf']}},'llama.cpp','m.gguf');
  assert.doesNotMatch(setup.confirmText(llama),/Download|Install/);
});

test('model names are checked with the same strict pattern as the server',()=>{
  for(const ok of ['qwen3:0.6b','llama3.2','library/qwen3:latest','gemma3:1b-it-q4_K_M'])assert.ok(setup.validModel('ollama',ok),ok);
  for(const bad of ['','../x','a..b','qwen3 0.6b','-x','Qwen3','hf.co/u/r:Q4','x;rm -rf'])assert.ok(!setup.validModel('ollama',bad),bad);
  assert.ok(setup.validModel('llama.cpp','Qwen3-0.6B-Q8_0.gguf'));
});
