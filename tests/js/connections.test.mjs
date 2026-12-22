import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const here=path.dirname(fileURLToPath(import.meta.url));
const source=fs.readFileSync(path.join(here,'..','..','dashboard','connections.js'),'utf8');

test('connections panel parses',()=>{
  assert.doesNotThrow(()=>new Function(source));
});

test('one switch per app and kind, backed by the shared connections API',()=>{
  assert.match(source,/role="switch"/);
  assert.match(source,/aria-checked=/);
  assert.match(source,/\/v1\/connections/);
  assert.match(source,/action:on\?'on':'off'/);
  assert.match(source,/kind:'both',action:'remove'/);
});

test('status is evidence based and the CLI is shown for agents',()=>{
  assert.match(source,/Telemetry observed/);
  assert.match(source,/Context used/);
  assert.match(source,/For agents and scripts/);
  assert.match(source,/owg_connect|state\.cli/);
});

test('context switch respects the AI access master switch and says whether it resets',()=>{
  assert.match(source,/AI access: <strong>/);
  assert.match(source,/resets_on_restart/);
  assert.match(source,/\/v1\/ai-access/);
});

test('conflicts fall back to manual setup without claiming success',()=>{
  assert.match(source,/manual_setup_required/);
  assert.match(source,/Nothing was changed/);
});

test('both Agents-tab scripts request the same history-filtered run list',()=>{
  const read=f=>fs.readFileSync(path.join(here,'..','..','dashboard',f),'utf8');
  for(const f of ['agent_observability_v090.js','v0571_polish.js']){
    const src=read(f);
    assert.match(src,/max_events_per_execution=100'\+agentHistoryParam\(\)/,f);
    assert.match(src,/owg_show_disconnected_agents/,f);
    assert.match(src,/hide_disconnected=true/,f);
  }
  assert.match(read('agent_control_plane.js'),/Show past runs from agents whose Observe is off/);
});

test('entries that can no longer start are shown as needing repair, not on',()=>{
  assert.match(source,/info\?\.needs_repair/);
  assert.match(source,/info\.repair_reason/);
  assert.match(source,/needs repair\./);
  assert.match(source,/change\.repaired/);
  // The repair line wins over the restart hint for the same app.
  assert.ok(source.indexOf('const repair=repairLine(client)')<source.indexOf('const restart=restartLine(client)'));
  // The switch reflects the server's "on", which is false while repair is needed.
  assert.match(source,/aria-checked="\$\{info\.on\?'true':'false'\}"/);
});

test('restart-needed and cloud-app guidance are shown',()=>{
  assert.match(source,/restart_needed/);
  assert.match(source,/Quit and reopen/);
  assert.match(source,/Lovable/);
});

test('AI context detail: Redacted default, Full opt-in, organization lock, never/always lists',()=>{
  assert.match(source,/AI context detail/);
  assert.match(source,/\/v1\/ai-context/);
  assert.match(source,/value="redacted"/);
  assert.match(source,/value="full"/);
  assert.match(source,/Locked to Redacted by your organization/);
  assert.match(source,/owgNeverRedact/);
  assert.match(source,/owgAlwaysRedact/);
  assert.match(source,/PERSON_1A2B3C/);
});

test('export is redacted by default, with the same redactor as AI context',()=>{
  const html=fs.readFileSync(path.join(here,'..','..','dashboard','index.html'),'utf8');
  assert.match(html,/id="redactNames" checked/);
  assert.match(html,/Redacted <span class="muted">\(recommended/);
  assert.match(html,/redact_names=\$\{redact\}/);
});

test('Connect lists found apps first and has a Brief column',()=>{
  const js=fs.readFileSync(path.join(here,'..','..','dashboard','connections.js'),'utf8');
  assert.doesNotThrow(()=>new Function(js));
  for(const needle of ['Recommended:','owgOtherApps','not found on this computer','/v1/agent-brief','data-brief','>Brief</th>'])assert.ok(js.includes(needle),needle);
});

test('connecting one app never enables reads for all clients',async()=>{
  const body=source.slice(source.indexOf('async function toggle(clientId'),source.indexOf('async function removeClient'));
  const requests=[];
  const toggle=new Function('api','window',`
    const aiAccess={enabled:false}, busy=new Set(), lastMessage={};
    const render=()=>{},refresh=async()=>{},describe=()=>({text:'Connected.'});
    ${body}
    return toggle;
  `)(async(path,options)=>{requests.push([path,JSON.parse(options.body)]);return {};},{});
  await toggle('codex','mcp',true);
  assert.deepEqual(requests,[['/v1/connections',{client:'codex',kind:'mcp',action:'on'}]]);
  const secure=fs.readFileSync(path.join(here,'..','..','server','secure_app.py'),'utf8');
  assert.doesNotMatch(secure,/ensureAiAccess\(|setAiAccess\(true\)/);
});

test('an entry that does not name its app offers an update that keeps the current switch state',()=>{
  assert.match(source,/info\.can_update/);
  assert.match(source,/data-on="\$\{info\.enabled\?'true':'false'\}"/);
  assert.match(source,/toggle\(button\.dataset\.update,button\.dataset\.kind,button\.dataset\.on==='true'\)/);
  // A manual step is shown instead of claiming that everything is done.
  assert.ok(source.indexOf('if(change.message)')<source.indexOf("if(action==='off')return"));
});
