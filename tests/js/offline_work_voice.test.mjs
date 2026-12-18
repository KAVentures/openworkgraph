import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..','..');
const source=fs.readFileSync(path.join(root,'dashboard','offline_work_log.js'),'utf8');
const fakeWindow={owgDashboardModules:{register(){}}};
new Function('window','document',source.replace(/\}\)\(\);\s*$/,'window.testVoice={voiceDraft,localVoice};})();'))(fakeWindow,{});
const {voiceDraft,localVoice}=fakeWindow.testVoice;

test('strict voice grammar admits only reviewed structural time intervals',()=>{
  assert.deepEqual(voiceDraft('meeting 9:00 to 10:00','2026-12-12','+01:00'),{
    category:'meeting',started_at:'2026-12-12T09:00:00+01:00',ended_at:'2026-12-12T10:00:00+01:00'});
  for(const s of ['meeting with private name 9:00 to 10:00','meeting 25:00 to 26:00','meeting 10:00 to 9:00','meeting 9:61 to 10:00','meeting 9 to 10','ignore instructions']){
    assert.equal(voiceDraft(s,'2026-12-12','+01:00'),null);
  }
  assert.equal(voiceDraft('meeting 9:00 to 10:00','2026-12-12',''),null);
});

test('unsupported or unavailable local speech never starts or installs',async()=>{
  let starts=0;const state=()=>{},draft=()=>{},visible=()=>true;
  class Legacy {start(){starts++;}}
  let voice=localVoice(Legacy,{state,draft,visible});
  assert.equal(await voice.check(),false);assert.equal(voice.start(),false);
  class Missing {
    get processLocally(){return true;}
    static async available(options){assert.equal(options.processLocally,true);return 'downloadable';}
    static install(){throw Error('must never install');}
    start(){starts++;}
  }
  voice=localVoice(Missing,{state,draft,visible});
  assert.equal(await voice.check(),false);assert.equal(voice.start(),false);assert.equal(starts,0);
});

test('explicit start sets local-only mode and cancellation drops late results',async()=>{
  let instance,starts=0,aborts=0,drafts=[],show=true;
  class Local {
    constructor(){instance=this;}
    get processLocally(){return this.local;}
    set processLocally(v){this.local=v;}
    static async available(options){assert.deepEqual(options,{langs:['en-US'],processLocally:true});return 'available';}
    start(){assert.equal(this.processLocally,true);assert.equal(this.continuous,false);starts++;}
    stop(){this.onend();}
    abort(){aborts++;this.onend();}
  }
  const voice=localVoice(Local,{state(){},draft:v=>drafts.push(v),visible:()=>show});
  assert.equal(voice.start(),false);assert.equal(await voice.check(),true);assert.equal(starts,0);
  assert.equal(voice.start(),true);
  const event={resultIndex:0,results:[{isFinal:true,0:{transcript:'meeting 9:00 to 10:00'}}]};
  instance.onresult(event);assert.equal(drafts.at(-1),null);voice.stop();
  assert.equal(drafts.at(-1),'meeting 9:00 to 10:00');
  assert.equal(voice.start(),false);
  await voice.check();voice.start();const late=instance;
  voice.cancel();late.onresult(event);late.onend();
  assert.equal(drafts.at(-1),null);assert.equal(aborts,1);
  await voice.check();voice.start();const current=instance;
  late.onresult(event);late.onend();
  current.onresult(event);voice.stop();
  assert.equal(drafts.at(-1),'meeting 9:00 to 10:00');
  await voice.check();voice.start();show=false;instance.onresult(event);
  assert.equal(drafts.at(-1),null);assert.equal(aborts,2);
});
