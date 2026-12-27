(() => {
  'use strict';
  const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const fmt=s=>{s=Math.max(0,Number(s)||0);const h=Math.floor(s/3600),m=Math.floor((s%3600)/60);return h?`${h}h ${m}m`:`${m}m`;};
  let policy=null, history=null, access=null, memory=null, outcomes=null, brief=null, books=null;

  async function call(url,options={}){
    await window.__owgAuthReady;
    const r=await fetch(url,{cache:'no-store',...options});
    const d=await r.json().catch(()=>({}));
    if(!r.ok)throw new Error(d.detail||'History request failed');
    return d;
  }
  function parseChoice(value){
    if(value==='ephemeral')return {mode:'ephemeral',days:null};
    if(value==='forever')return {mode:'forever',days:null};
    const days=Number(String(value).replace('days:',''))||90;return {mode:'days',days};
  }
  // A switch that saves immediately (no separate Save button).
  function switchRow(id,on,label){return `<div class="switch-row"><button type="button" class="sw" role="switch" id="${id}" aria-checked="${on?'true':'false'}"></button><label for="${id}">${label}</label></div>`;}
  function isOn(el){return el?.getAttribute('aria-checked')==='true';}
  const toast=message=>{if(typeof window.toast==='function')window.toast(message);};
  // Same choice as the Agents tab: hide history from agents whose Observe is off.
  const agentHistoryParam=()=>{try{return localStorage.getItem('owg_show_disconnected_agents')==='1'?'':'?hide_disconnected=true';}catch(_){return '?hide_disconnected=true';}};
  const retentionLabel=s=>s.retention_mode==='ephemeral'?'Until the session ends':s.retention_mode==='forever'?'Until you delete it':s.retention_mode==='days'?'Kept for a set number of days':String(s.retention_mode||'');
  function choiceValue(v){return v?.mode==='days'?`days:${v.days}`:(v?.mode||'ephemeral');}
  const damagedNote='Your saved history settings could not be read, so the file was set aside. Until you choose again, OpenWorkGraph keeps no new history after each session, deletes nothing automatically, and saved-history AI access is off.';
  const options=selected=>['ephemeral','days:7','days:30','days:90','days:365','forever'].map(v=>`<option value="${v}" ${selected===v?'selected':''}>${v==='ephemeral'?'Don’t keep after session':v==='forever'?'Keep until I delete':v==='days:7'?'7 days':v==='days:30'?'30 days':v==='days:90'?'90 days':'1 year'}</option>`).join('');

  function ensureUI(){
    const tabs=document.querySelector('.tabs'); const main=document.querySelector('main');
    if(!tabs||!main||document.querySelector('#tab-history'))return;
    const tab=document.createElement('button');tab.type='button';tab.role='tab';tab.id='tab-history';tab.dataset.tab='history';tab.setAttribute('aria-controls','panel-history');tab.setAttribute('aria-selected','false');tab.textContent='History';
    const exportTab=document.querySelector('#tab-export');tabs.insertBefore(tab,exportTab||null);
    const panel=document.createElement('section');panel.className='tabpanel';panel.role='tabpanel';panel.id='panel-history';panel.dataset.panel='history';panel.setAttribute('aria-labelledby','tab-history');panel.hidden=true;
    panel.innerHTML=`
      <div class="card"><h2>History & retention</h2><div class="muted">Capture, keeping history, and letting an AI read saved history are separate choices. Saved history stays on this computer unless you explicitly export or share it.</div><div id="historyPolicyMount" style="margin-top:14px"></div></div>
      <div class="card"><h2>Run memory</h2><div class="muted">A small, content-free summary of each run: steps, outcome, commands used, test results, file and line counts, tokens. No titles, paths, prompts or content. It is kept even after retention deletes the session, so OpenWorkGraph can still learn repeated workflows. Deleting a session or date range yourself deletes its summary too. It never leaves this computer.</div><div id="runMemoryMount" style="margin-top:14px"></div></div>
      <div class="card" id="outcomeCard"><h2>Did agent work hold up?</h2><div class="muted">Off by default. When on, pull requests your agents open are checked through your own <code>gh</code> login (read-only) for merged/closed and CI status, so runs are judged by what happened to the work, not only by how the agent ended. Only the pull request link is kept, on this computer, until it is resolved or 30 days pass. Turning this off deletes every stored link.</div><div id="outcomeMount" style="margin-top:14px"></div></div>
      <div class="card" id="briefCard"><h2>Session briefs</h2><div class="muted">Turn briefs on or off per app in <strong>Connect</strong> (Brief column). When on, a new agent session starts with a short, content-free brief from your past runs in the same project: how tests usually end, pull request outcomes, commands used, typical size, tokens. No titles, paths, prompts or content, and it is labeled as observational, not instructions. Every brief sent is counted here.</div><div id="briefMount" style="margin-top:14px"></div></div>
      <div class="card" id="playbookCard"><h2>Playbooks</h2><div class="muted">Share how a kind of work usually goes, without sharing the work: a playbook holds the typical steps, commands, how tests and pull requests ended, how often you reworked the result, and typical size. No titles, paths, prompts or content. Imported playbooks are readable by your agents through MCP (get_playbooks).</div><div id="playbookMount" style="margin-top:14px"></div></div>
      <div class="card" id="historyAiCard"><h2>AI access to saved history</h2><div class="muted">Turning on AI access in Connect lets connected apps read the current run only. Older saved work needs separate permission, either for a limited time or until you explicitly revoke it. Both are summarized at the top of Connect.</div><div id="historyAiMount" style="margin-top:14px"></div></div>
      <div class="card"><div style="display:flex;justify-content:space-between;gap:12px;align-items:center;flex-wrap:wrap"><div><h2>Saved sessions</h2><div class="muted">A human session is one recording run. Long idle breaks stay inside it as activity blocks. Agent sessions use observed execution boundaries.</div></div><button class="secondary" id="historyExportAll">Export retained history JSON</button></div><div id="historySessions" style="margin-top:12px"></div></div>`;
    const exportPanel=document.querySelector('#panel-export');main.insertBefore(panel,exportPanel||null);
    tab.addEventListener('click',()=>{ if(typeof window.activateTab==='function')window.activateTab('history'); else {document.querySelectorAll('.tabpanel').forEach(x=>x.hidden=x!==panel);panel.hidden=false;} refresh(); });
    panel.querySelector('#historyExportAll').addEventListener('click',()=>exportRange());
  }
  function onboarding(){
    if(policy?.onboarding_complete)return;
    const overview=document.querySelector('#panel-overview');if(!overview||document.querySelector('#historyOnboarding'))return;
    const box=document.createElement('div');box.id='historyOnboarding';box.className='card';box.style.borderLeft='4px solid #3159a5';
    const undecidedGrace=policy?.human_retention?.mode==='days'&&Number(policy?.human_retention?.days)===7&&!policy?.upgrade_preserved_existing_history;
    const current=policy?.policy_damaged?damagedNote:undecidedGrace?'While you decide, OpenWorkGraph keeps new history locally for up to 7 days so closing the app does not erase your first sessions. Saved-history AI access stays OFF unless you separately grant it.':policy?.human_retention?.mode==='ephemeral'?'Right now OpenWorkGraph deletes what it saw when this session ends.':'Your existing history is kept until you choose otherwise.';
    box.innerHTML=`<h2>How long should OpenWorkGraph keep this?</h2><div class="muted">${current} Keeping history lets it answer “last month” questions, compare periods and find patterns across days. It stays on this computer, and detected names and contact details are replaced with tokens before anything is stored.${policy?.run_memory?.enabled?` A small content-free summary of each run is kept for ${Number(policy.run_memory.days||90)} days either way (run memory; you can turn it off in History).`:''}</div><div class="modal-actions"><button id="keep90" class="green">Keep 90 days</button><button id="keepNone" class="secondary">Don’t keep after sessions</button><button id="openHistory" class="ghost">Choose separately</button></div>${policy?.upgrade_preserved_existing_history?'<div class="note" style="margin-top:10px">Existing history was preserved during this upgrade. Nothing was deleted automatically.</div>':''}`;
    // After the first-value reconstruction when it is showing: value, then the choice.
    const firstValue=document.querySelector('#firstValueCard');
    if(firstValue&&firstValue.parentNode===overview)firstValue.insertAdjacentElement('afterend',box);else overview.insertBefore(box,overview.firstChild);
    box.querySelector('#keep90').onclick=()=>quickPolicy('days',90);
    box.querySelector('#keepNone').onclick=()=>quickPolicy('ephemeral',null);
    box.querySelector('#openHistory').onclick=()=>document.querySelector('#tab-history')?.click();
  }

  async function quickPolicy(mode,days){
    await call('/v1/history-policy',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({human_mode:mode,human_days:days,agent_mode:mode,agent_days:days,onboarding_complete:true})});
    document.querySelector('#historyOnboarding')?.remove();clearReconstructionEvidence('History retention changed. Reload authorized evidence.');await refresh();
  }

  function renderPolicy(){
    const host=document.querySelector('#historyPolicyMount');if(!host||!policy)return;
    const h=choiceValue(policy.human_retention),a=choiceValue(policy.agent_retention);
    const undecided=!policy.onboarding_complete&&policy?.human_retention?.mode==='days'&&Number(policy?.human_retention?.days)===7;
    host.innerHTML=`<div class="row"><div><label class="label" for="humanRetention">Human workflow history</label><select id="humanRetention" style="width:100%;min-height:42px;border:1px solid #cfd3cb;border-radius:9px;padding:8px">${options(h)}</select></div><div><label class="label" for="agentRetention">Agent run history</label><select id="agentRetention" style="width:100%;min-height:42px;border:1px solid #cfd3cb;border-radius:9px;padding:8px">${options(a)}</select></div></div><div class="note" style="margin-top:12px">${policy.policy_damaged?`<strong>${damagedNote}</strong> Save your retention choices to continue. `:''}${undecided?'No retention choice has been saved yet. The current 7-day setting is a local grace period while you decide; it does not grant AI access to saved history. ':''}“Don’t keep” uses temporary local working storage while the session is active, then deletes it. If OpenWorkGraph crashes, stale ephemeral sessions are deleted on the next start.</div><div class="modal-actions"><button id="saveHistoryPolicy" class="green">Save retention choices</button></div>`;
    host.querySelector('#saveHistoryPolicy').onclick=async()=>{const hc=parseChoice(host.querySelector('#humanRetention').value),ac=parseChoice(host.querySelector('#agentRetention').value);await call('/v1/history-policy',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({human_mode:hc.mode,human_days:hc.days,agent_mode:ac.mode,agent_days:ac.days,onboarding_complete:true})});clearReconstructionEvidence('History retention changed. Reload authorized evidence.');if(typeof window.toast==='function')window.toast('History retention updated.');await refresh();};
  }

  // Access ends at midnight after the last chosen day, so that day itself is included.
  const lastDay=until=>until?new Date(Date.parse(until)-1).toISOString().slice(0,10):'';

  function renderAccess(){
    const host=document.querySelector('#historyAiMount');if(!host||!access)return;const mode=access.mode||'off';
    host.innerHTML=`<div class="filter-row"><select id="historyAccessMode" aria-label="What AI apps may read" style="min-height:42px;border:1px solid #cfd3cb;border-radius:9px;padding:8px"><option value="off" ${mode==='off'?'selected':''}>Off</option><option value="selected_range" ${mode==='selected_range'?'selected':''}>Selected dates</option><option value="all_saved" ${mode==='all_saved'?'selected':''}>All saved history</option></select><input type="date" id="historySince" aria-label="First day" value="${esc((access.since||'').slice(0,10))}" style="min-height:42px;border:1px solid #cfd3cb;border-radius:9px;padding:8px"><input type="date" id="historyUntil" aria-label="Last day" value="${esc(lastDay(access.until))}" style="min-height:42px;border:1px solid #cfd3cb;border-radius:9px;padding:8px"><select id="historyExpiry" aria-label="For how long" style="min-height:42px;border:1px solid #cfd3cb;border-radius:9px;padding:8px"><option value="60">1 hour</option><option value="480">8 hours</option><option value="1440">Today / 24h</option><option value="standing">Until I revoke access</option></select><button id="saveHistoryAccess" class="${mode==='off'?'secondary':'green'}">Apply</button></div><div class="muted">${mode==='off'?'Saved-history AI access is OFF.':`Access expires ${esc(access.expires_at||'when revoked')}.`} Turning normal AI access off also prevents all MCP reads.</div>`;
    if(mode!=='off'&&!access.expires_at)host.querySelector('#historyExpiry').value='standing';
    const sync=()=>{const selected=host.querySelector('#historyAccessMode').value==='selected_range';host.querySelector('#historySince').disabled=!selected;host.querySelector('#historyUntil').disabled=!selected;};host.querySelector('#historyAccessMode').onchange=sync;sync();
    host.querySelector('#saveHistoryAccess').onclick=async()=>{const m=host.querySelector('#historyAccessMode').value;let since=null,until=null;if(m==='selected_range'){const a=host.querySelector('#historySince').value,b=host.querySelector('#historyUntil').value;if(!a||!b){if(typeof window.toast==='function')window.toast('Choose both history dates.');return;}since=new Date(a+'T00:00:00Z').toISOString();until=new Date(Date.parse(b+'T00:00:00Z')+86400000).toISOString();}await call('/v1/history/ai-access',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mode:m,since,until,expires_minutes:host.querySelector('#historyExpiry').value==='standing'?null:Number(host.querySelector('#historyExpiry').value)})});clearReconstructionEvidence('History access changed. Reload authorized evidence.');if(typeof window.toast==='function')window.toast('Saved-history AI access updated.');await refresh();};
  }

  function memoryLine(r){const w=r.work_summary||{},bits=[];if(w.tests)bits.push(`tests ${w.tests.ended}`);if(w.git)bits.push(Object.keys(w.git).map(k=>'git '+k).join(', '));if(w.files&&w.files.edited)bits.push(`${w.files.edited} file${w.files.edited===1?'':'s'} edited`);if(w.total_tokens)bits.push(`${w.total_tokens} tokens`);const b=((r.human_context||{}).after||{}).between_turns;if(b&&b.agent_files_changed)bits.push(`you changed ${b.agent_files_changed} of its files after`);const d=r.delivery_outcome;if(d&&d.prs)bits.push(`PR ${d.merged?'merged':d.closed_unmerged?'closed unmerged':d.open?'open':'unknown'}${d.ci&&d.ci!=='none'?`, CI ${d.ci}`:''}`);return bits.join(' · ');}
  function renderMemory(){
    const host=document.querySelector('#runMemoryMount');if(!host||!memory)return;const p=memory.policy||{enabled:true,days:90},rows=memory.runs||[];
    const dayOpts=[30,90,180,365].map(d=>`<option value="${d}" ${Number(p.days)===d?'selected':''}>${d} days</option>`).join('');
    host.innerHTML=`<div class="filter-row">${switchRow('runMemoryOn',p.enabled,'Keep run memory')}<label class="sub" style="display:flex;gap:6px;align-items:center">for <select id="runMemoryDays" aria-label="Keep run memory for" ${p.enabled?'':'disabled'}>${dayOpts}</select></label><span style="flex:1"></span><button id="forgetRunMemory" class="danger-quiet small" ${memory.total?'':'disabled'}>Delete all run memory</button></div><div class="muted">${p.enabled?`${Number(memory.total||0)} runs remembered.`:'Run memory is off; nothing is kept after retention deletes a session.'}</div>${rows.length?`<div class="table-wrap" style="margin-top:10px"><table><thead><tr><th>Run</th><th>When</th><th title="The run’s own end status, e.g. the agent finished its turn. Test results are under What it did.">Agent reported</th><th>What it did</th><th></th></tr></thead><tbody>${rows.slice(0,20).map((r,i)=>`<tr><td><strong>${esc(r.actor_kind==='agent'?((r.agent||{}).name||'Agent'):'You')}</strong></td><td>${esc(String(r.started_at||'').replace('T',' ').slice(0,16))}</td><td>${esc(r.outcome_status||'unknown')}</td><td>${esc(memoryLine(r))}</td><td><button class="danger-quiet small" data-forget="${i}" aria-label="Delete this run's memory">Delete</button></td></tr>`).join('')}</tbody></table></div>`:''}`;
    const saveMemory=async on=>{if(!on&&!confirm('Turn off run memory? All remembered runs are deleted.'))return;await call('/v1/run-memory/policy',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({enabled:on,days:Number(host.querySelector('#runMemoryDays').value)})});toast(on?'Run memory on.':'Run memory off. Remembered runs deleted.');await refresh();};
    host.querySelector('#runMemoryOn').onclick=()=>saveMemory(!isOn(host.querySelector('#runMemoryOn')));
    host.querySelector('#runMemoryDays').onchange=()=>saveMemory(true);
    host.querySelector('#forgetRunMemory').onclick=async()=>{if(!confirm('Delete all run memory from this computer?'))return;await call('/v1/run-memory/forget',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({all:true})});await refresh();};
    host.querySelectorAll('[data-forget]').forEach(b=>b.onclick=async()=>{const r=rows[Number(b.dataset.forget)];await call('/v1/run-memory/forget',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({execution_id:r.execution_id})});await refresh();});
  }

  function renderOutcomes(){
    const host=document.querySelector('#outcomeMount');if(!host||!outcomes)return;const o=outcomes;
    const gh=!o.gh_found?'The GitHub CLI (gh) was not found on this computer.':o.enabled&&o.gh_logged_in===false?'gh is installed but not logged in (run gh auth login).':'';
    host.innerHTML=`<div class="filter-row">${switchRow('outcomeOn',o.enabled,'Track pull request outcomes')}${o.enabled?'<button id="checkOutcome" class="ghost">Check now</button>':''}</div><div class="muted">${o.enabled?`${Number(o.watching||0)} pull requests being watched · ${Number(o.resolved||0)} resolved${o.last_poll_at?` · last check ${esc(String(o.last_poll_at).replace('T',' ').slice(0,16))}`:''}${o.last_error?` · last problem: ${esc(o.last_error)}`:''}`:'Off: OpenWorkGraph never contacts GitHub.'}${gh?` <strong>${esc(gh)}</strong>`:''}</div>`;
    host.querySelector('#outcomeOn').onclick=async()=>{const on=!o.enabled;if(!on&&!confirm('Turn off outcome tracking? Stored pull request links are deleted.'))return;await call('/v1/outcome-tracking',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({enabled:on})});toast(on?'Outcome tracking on.':'Outcome tracking off. Stored links deleted.');await refresh();};
    const now=host.querySelector('#checkOutcome');if(now)now.onclick=async()=>{await call('/v1/outcome-tracking/check-now',{method:'POST'});await refresh();};
  }

  function renderBrief(){
    const host=document.querySelector('#briefMount');if(!host||!brief)return;const fw=(brief.frameworks||{})['claude-code']||{};
    host.innerHTML=`<div class="filter-row"><span><strong>Claude Code:</strong> ${fw.enabled?'on':'off'}</span><button id="openBriefSwitch" class="ghost">Change in Connect</button><button id="previewBrief" class="ghost">Preview brief</button></div><div class="muted">${fw.enabled?`On${fw.hook_installed?'':' (hook missing: save again)'} · applies ${esc(brief.applies||'in new sessions')} · ${Number(brief.briefs_delivered||0)} brief${Number(brief.briefs_delivered||0)===1?'':'s'} sent${brief.last_delivered_at?`, last ${esc(String(brief.last_delivered_at).replace('T',' ').slice(0,16))}`:''}`:'Off: agents receive nothing from OpenWorkGraph at session start.'}</div><div class="filter-row" style="margin-top:8px">${switchRow('briefEval',!!(brief.evaluation||{}).enabled,'Measure whether briefs help (holds the brief back from a random 1 in 5 sessions)')}<button id="showEval" class="ghost">Results</button></div><div id="evalResult" class="muted"></div><pre id="briefPreview" hidden style="white-space:pre-wrap;margin-top:10px;padding:10px;border:1px solid #cfd3cb;border-radius:9px;font-size:12px"></pre>`;
    host.querySelector('#openBriefSwitch').onclick=()=>document.querySelector('#tab-connect')?.click();
    host.querySelector('#briefEval').onclick=async()=>{const on=!isOn(host.querySelector('#briefEval'));await call('/v1/agent-brief/evaluation',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({enabled:on})});toast(on?'Measuring whether briefs help.':'Brief measurement off.');await refresh();};
    host.querySelector('#showEval').onclick=async()=>{const r=await call('/v1/agent-brief/evaluation');const out=host.querySelector('#evalResult');const label={test_fail_rate:'Turns ending with failing tests',rework_rate:'Turns you reworked',pr_merge_rate:'PRs merged',tokens_per_turn:'Tokens per turn',turns:'Turns per session'};const verdict={briefed_better:'briefs help',briefed_worse:'briefs hurt',no_clear_difference:'no clear difference',not_enough_data:'not enough data yet'};out.innerHTML=`${Number(r.sessions?.brief||0)} briefed and ${Number(r.sessions?.control||0)} held-back sessions (at least ${Number(r.min_sessions_per_arm)} each needed).`+`<div class="table-wrap"><table><thead><tr><th>Measure</th><th>Briefed</th><th>Held back</th><th>Difference (95% interval)</th><th>Verdict</th></tr></thead><tbody>${Object.entries(r.metrics||{}).map(([k,m])=>`<tr><td>${esc(label[k]||k)}</td><td>${m.mean?.brief??'–'}</td><td>${m.mean?.control??'–'}</td><td>${m.difference!=null?`${m.difference} [${m.ci95[0]}, ${m.ci95[1]}]`:'–'}</td><td>${esc(verdict[m.verdict]||m.verdict)}</td></tr>`).join('')}</tbody></table></div>`;};
    host.querySelector('#previewBrief').onclick=async()=>{const p=await call('/v1/agent-brief/preview?framework=claude-code');const pre=host.querySelector('#briefPreview');pre.hidden=false;pre.textContent=p.text||'No brief yet: there are no observed Claude Code runs with work detail in the past 30 days.';};
  }

  function renderPlaybooks(){
    const host=document.querySelector('#playbookMount');if(!host||!books)return;const fams=books.local||[],imp=books.imported||[];
    host.innerHTML=`<div class="label">Your repeated workflows</div>${fams.length?`<div class="table-wrap"><table><thead><tr><th>Agent</th><th>Runs</th><th>Typical steps</th><th></th></tr></thead><tbody>${fams.map((f,i)=>`<tr><td>${esc((f.agent_frameworks||[]).join(', ')||'Agent')}</td><td>${Number(f.runs_observed)}</td><td class="muted">${esc((f.typical_steps||[]).join(' → '))}</td><td><button class="secondary" data-export="${i}">Export</button></td></tr>`).join('')}</tbody></table></div>`:'<div class="empty"><strong>No repeated agent workflow yet</strong>A playbook can be exported once the same kind of agent work has run at least twice.</div>'}<div class="label" style="margin-top:12px">Imported</div><div class="filter-row"><input type="file" id="playbookFile" aria-label="Playbook file" accept="application/json,.json"><button id="playbookImport" class="secondary">Import</button></div>${imp.length?`<div class="table-wrap"><table><tbody>${imp.map((p,i)=>`<tr><td><strong>${esc(p.name)}</strong><div class="muted">${Number(p.runs_observed)} runs · ${esc((p.agent_frameworks||[]).join(', '))}</div></td><td class="muted">${esc((p.typical_steps||[]).slice(0,6).join(' → '))}</td><td><button class="danger-quiet small" data-remove="${i}">Delete</button></td></tr>`).join('')}</tbody></table></div>`:'<div class="muted">None imported.</div>'}`;
    host.querySelectorAll('[data-export]').forEach(b=>b.onclick=async()=>{const f=fams[Number(b.dataset.export)];const name=prompt('Name this playbook (plain words, up to 80 characters):','Coding workflow');if(!name)return;const r=await fetch('/v1/playbooks/export?'+new URLSearchParams({family_key:f.family_key,name}).toString(),{cache:'no-store'});if(!r.ok){const d=await r.json().catch(()=>({}));if(typeof window.toast==='function')window.toast(d.detail||'Export failed.');return;}const blob=await r.blob(),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='openworkgraph-playbook.json';document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),5000);});
    host.querySelector('#playbookImport').onclick=async()=>{const file=host.querySelector('#playbookFile').files[0];if(!file)return;try{await call('/v1/playbooks/import',{method:'POST',headers:{'Content-Type':'application/json'},body:await file.text()});if(typeof window.toast==='function')window.toast('Playbook imported.');}catch(e){if(typeof window.toast==='function')window.toast(e.message);}await refresh();};
    host.querySelectorAll('[data-remove]').forEach(b=>b.onclick=async()=>{const p=imp[Number(b.dataset.remove)];if(!confirm(`Delete the imported playbook “${p.name}”?`))return;await call('/v1/playbooks/imported/'+encodeURIComponent(p.playbook_id),{method:'DELETE'});await refresh();});
  }

  function sessionLabel(s){if(s.kind==='agent'){const a=s.agent||{};const level=typeof window.observationLevelLabel==='function'?window.observationLevelLabel(s.observation_level):(s.observation_level||'');return `${a.framework||a.provider||a.name||'Agent'}${level?` · ${level}`:''}`;}return `Your work · ${fmt(s.engaged_seconds)} engaged`;}
  function renderSessions(){
    const host=document.querySelector('#historySessions');if(!host||!history)return;const rows=history.sessions||[];
    if(!rows.length){host.innerHTML='<div class="empty"><strong>No saved sessions yet</strong>Sessions you keep appear here once a recording run ends, so you can export or delete them.</div>';return;}
    host.innerHTML=`<div class="table-wrap"><table><thead><tr><th>Session</th><th>When</th><th>Evidence</th><th>Retention</th><th></th></tr></thead><tbody>${rows.map((s,i)=>`<tr><td><strong>${esc(sessionLabel(s))}</strong>${s.surfaces?.length?`<div class="muted">${esc(s.surfaces.slice(0,5).join(' · '))}</div>`:''}</td><td>${esc(String(s.started_at||'').replace('T',' ').slice(0,16))}<div class="muted">to ${esc(String(s.ended_at||'').replace('T',' ').slice(0,16))}</div></td><td>${Number(s.event_count||0)} events${s.activity_blocks?.length?` · ${s.activity_blocks.length} blocks`:''}</td><td>${esc(retentionLabel(s))} ${s.expires_at?`<div class="muted">deleted on ${esc(String(s.expires_at).slice(0,10))}</div>`:''}</td><td><div style="display:flex;gap:6px"><button class="secondary" data-export="${i}">Export</button><button class="danger-quiet small" data-delete="${i}">Delete</button></div></td></tr>`).join('')}</tbody></table></div>`;
    host.querySelectorAll('[data-delete]').forEach(b=>b.onclick=async()=>{const s=rows[Number(b.dataset.delete)];if(!confirm('Delete this retained session from this computer? This cannot recall evidence already synchronized to an organization Gateway.'))return;await call('/v1/history/delete-session',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({history_session_id:s.history_session_id})});clearReconstructionEvidence('Saved history changed. Reload authorized evidence.');if(typeof window.toast==='function')window.toast('Session deleted.');await refresh();});
    host.querySelectorAll('[data-export]').forEach(b=>b.onclick=()=>{const s=rows[Number(b.dataset.export)];exportRange(s.started_at,s.ended_at);});
  }

  async function exportRange(since=null,until=null){
    const q=new URLSearchParams();if(since)q.set('since',since);if(until)q.set('until',until);q.set('include_raw','false');q.set('redact_names','true');
    const r=await fetch('/v1/history/export-json?'+q.toString(),{cache:'no-store'});if(!r.ok){if(typeof window.toast==='function')window.toast('History export failed.');return;}const blob=await r.blob(),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='openworkgraph-history.json';document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),5000);
  }

  async function refresh(){
    ensureUI();
    try{[policy,history,access,memory,outcomes,brief,books]=await Promise.all([call('/v1/history-policy'),call('/v1/history?limit=200'),call('/v1/history/ai-access'),call('/v1/run-memory?limit=20').catch(()=>null),call('/v1/outcome-tracking').catch(()=>null),call('/v1/agent-brief').catch(()=>null),Promise.all([call('/v1/playbooks/local'+agentHistoryParam()),call('/v1/playbooks/imported')]).then(([l,i])=>({local:l.families,imported:i.playbooks})).catch(()=>null)]);access=access.access||{mode:'off'};renderPolicy();renderAccess();renderMemory();renderOutcomes();renderBrief();renderPlaybooks();renderSessions();onboarding();}catch(e){const host=document.querySelector('#historySessions');if(host)host.innerHTML=`<div class="off">${esc(e.message)}</div>`;}
  }
  // Agent-learning features live on the Agents tab; History keeps retention,
  // run memory, saved-history AI access and the session list.
  function placeAgentCards(){
    const agents=document.querySelector('#panel-agents');if(!agents)return;
    let section=document.querySelector('#agentLearning');
    if(!section){
      section=document.createElement('section');section.id='agentLearning';
      section.innerHTML='<h2 style="margin:18px 2px 8px">Agent learning</h2><div class="muted" style="margin:0 2px 10px">Optional ways for OpenWorkGraph to judge and share how agent work goes. Each is off by default and keeps whatever setting you chose before.</div>';
      agents.appendChild(section);
      document.querySelector('#tab-agents')?.addEventListener('click',()=>setTimeout(refresh,0));
    }
    for(const id of ['briefCard','outcomeCard','playbookCard']){
      const card=document.getElementById(id);if(card&&card.parentNode!==section)section.appendChild(card);
    }
  }
  const baseRefresh=refresh;
  refresh=async function(){ensureUI();placeAgentCards();return baseRefresh();};
  window.refreshHistory=refresh;
  document.addEventListener('DOMContentLoaded',()=>{ensureUI();refresh();});
  // R1/R2: local-only reviewer workbench. No labels are persisted or exported.
  // Every event requires an explicit reviewer acknowledgement before scoring.
  let reconstructionEvidence=null;
  let reconstructionChoices=[];
  let reconstructionRequestEpoch=0;
  let reconstructionScoring=false;
  let reconstructionLabelEpoch=0;
  let reconstructionScoredEnvelope=null;
  function reconstructionWorkbench(){
    const panel=document.querySelector('#panel-history');
    if(!panel||document.querySelector('#reconstructionWorkbench'))return;
    const card=document.createElement('div');
    card.className='card';card.id='reconstructionWorkbench';
    card.innerHTML='<h2>Reconstruction evidence review</h2><p class="muted">Requires an explicit all-saved AI history grant. Candidate pairs are observations, not confirmed cases. Labels remain in this tab unless explicitly saved locally for one hour under the current evidence and history grant. Scores cover only surfaced candidate pairs. Reviewers can add missed true pairs for surfaced events, but unseen events cannot be labeled here; complete case recall, case accuracy and held-out performance are not measured.</p><button type="button" id="reconstructionLoad">Load current evidence</button><div id="reconstructionStatus" role="status" aria-live="polite"></div><div id="reconstructionEvents"></div><button type="button" id="reconstructionScore" disabled>Score explicitly reviewed events</button><button type="button" id="reconstructionSave" disabled>Save reviewed labels locally (1 hour)</button><button type="button" id="reconstructionForget">Delete saved labels</button><pre id="reconstructionMetrics" style="white-space:pre-wrap;overflow-wrap:anywhere"></pre><details><summary>Score a complete source-event cohort (advanced)</summary><p class="muted">Paste an externally labeled JSON array of source events, including negative and missed events. This does not certify independent labels, complete source coverage or held-out accuracy. Labels are sent only to the local authenticated scorer and are not saved.</p><label for="reconstructionCohortLabels">Source-event labels (JSON array)</label><textarea id="reconstructionCohortLabels" rows="5" spellcheck="false" autocomplete="off"></textarea><button type="button" id="reconstructionCohortScore" disabled>Score source-event cohort</button><pre id="reconstructionCohortMetrics" role="status" aria-live="polite" style="white-space:pre-wrap;overflow-wrap:anywhere"></pre></details>';
    panel.appendChild(card);
    card.querySelector('#reconstructionLoad').addEventListener('click',loadReconstructionEvidence);
    card.querySelector('#reconstructionScore').addEventListener('click',scoreReconstructionEvidence);
    card.querySelector('#reconstructionCohortScore').addEventListener('click',scoreReconstructionSourceCohort);
    card.querySelector('#reconstructionSave').addEventListener('click',saveReconstructionLabels);
    card.querySelector('#reconstructionForget').addEventListener('click',deleteReconstructionLabels);
  }
  function clearReconstructionEvidence(message){
    reconstructionRequestEpoch++;
    // Invalidate the in-flight score lease as well as the evidence. An older
    // request must not lock a freshly loaded review after revocation/reload.
    reconstructionScoring=false;
    reconstructionLabelEpoch++;
    reconstructionEvidence=null;reconstructionChoices=[];reconstructionScoredEnvelope=null;
    const root=document.querySelector('#reconstructionWorkbench');if(!root)return;
    root.querySelector('#reconstructionEvents').replaceChildren();
    root.querySelector('#reconstructionMetrics').textContent='';
    root.querySelector('#reconstructionCohortMetrics').textContent='';
    root.querySelector('#reconstructionCohortLabels').value='';
    root.querySelector('#reconstructionCohortScore').disabled=true;
    root.querySelector('#reconstructionProvenance')?.remove();
    root.querySelector('#reconstructionScore').disabled=true;
    root.querySelector('#reconstructionSave').disabled=true;
    root.querySelector('#reconstructionStatus').textContent=message||'';
  }
  async function loadReconstructionEvidence(){
    clearReconstructionEvidence('Loading authorized local evidence…');
    const epoch=reconstructionRequestEpoch;
    const root=document.querySelector('#reconstructionWorkbench');
    if(!root)return;
    try{
      await window.__owgAuthReady;
      const response=await fetch('/v1/history/reconstruction-review',{cache:'no-store'});
      const data=await response.json().catch(()=>({}));
      if(epoch!==reconstructionRequestEpoch)return;
      if(!response.ok)throw new Error(data.detail||'Evidence access denied');
      const review=data.review;
      if(!review||!Array.isArray(review.event_reviews)||!review.evidence_sha256)
        throw new Error('Invalid reconstruction evidence');
      reconstructionEvidence=review;
      root.querySelector('#reconstructionCohortScore').disabled=false;
      root.querySelector('#reconstructionCohortMetrics').textContent='';
      // Display actual scan boundaries and interruption timelines as inert text.
      // This is observed provenance, not evidence of a confirmed case.
      const provenance=document.createElement('details');
      provenance.id='reconstructionProvenance';
      const summary=document.createElement('summary');
      summary.textContent='Inspect scan coverage and identity timelines (observed, not confirmed cases)';
      const evidence=document.createElement('pre');
      evidence.style.whiteSpace='pre-wrap';
      evidence.style.overflowWrap='anywhere';
      evidence.textContent=JSON.stringify({
        coverage:data.coverage||{},
        identity_timelines:Array.isArray(data.identity_timelines)?data.identity_timelines:[],
        identity_timelines_truncated:data.identity_timelines_truncated===true,
        identity_timelines_returned_count:Number.isInteger(data.identity_timelines_returned_count)?data.identity_timelines_returned_count:null,
        // Direct event-level support and interruption/continuity context are
        // observed provenance only; never infer transitive case membership.
        observed_pair_event_assignments:Array.isArray(data.observed_pair_event_assignments)?data.observed_pair_event_assignments:[],
        observed_group_continuity:Array.isArray(data.observed_group_continuity)?data.observed_group_continuity:[],
        observed_case_groups:Array.isArray(data.observed_case_groups)?data.observed_case_groups:[],
        observed_case_groups_truncated:data.observed_case_groups_truncated===true,
        observed_case_groups_returned_count:Number.isInteger(data.observed_case_groups_returned_count)?data.observed_case_groups_returned_count:null,
        observed_pair_event_assignments_truncated:data.observed_pair_event_assignments_truncated===true,
        observed_pair_event_assignments_returned_count:Number.isInteger(data.observed_pair_event_assignments_returned_count)?data.observed_pair_event_assignments_returned_count:null,
        observed_group_continuity_truncated:data.observed_group_continuity_truncated===true,
        observed_group_continuity_returned_count:Number.isInteger(data.observed_group_continuity_returned_count)?data.observed_group_continuity_returned_count:null,
        notice:data.notice||null,
        derived:data.derived,
        authoritative:data.authoritative
      },null,2);
      provenance.append(summary,evidence);
      root.querySelector('#reconstructionStatus').insertAdjacentElement('afterend',provenance);
      const host=root.querySelector('#reconstructionEvents');
      review.event_reviews.forEach((row,index)=>{
        const item=document.createElement('fieldset');
        const legend=document.createElement('legend');
        legend.textContent=(row.window||'')+' · '+(row.event_id||'')+' ('+(row.review_status||'review')+')';
        item.appendChild(legend);
        const selected=new Set();
        const pairs=Array.isArray(row.candidate_resource_pairs)?row.candidate_resource_pairs:[];
        pairs.forEach((pair,pairIndex)=>{
          const label=document.createElement('label');
          const check=document.createElement('input');check.type='checkbox';
          check.addEventListener('change',()=>{if(check.checked)selected.add(pairIndex);else selected.delete(pairIndex);reconstructionLabelEpoch++;reconstructionScoredEnvelope=null;root.querySelector('#reconstructionSave').disabled=true;root.querySelector('#reconstructionMetrics').textContent='';});
          label.append(check,document.createTextNode(' True pair: '+JSON.stringify(pair)));
          item.appendChild(label);item.appendChild(document.createElement('div'));
        });
        // Candidate checkboxes alone cannot capture false negatives: allow
        // independently observed true pairs absent from the candidate set.
        const missed=document.createElement('textarea');
        missed.rows=2;missed.placeholder='Optional missed true pairs as JSON: [[[provider, kind, ref], [provider, kind, ref]]]';
        missed.setAttribute('aria-label','Additional true resource pairs missed by reconstruction for this event (JSON)');
        missed.addEventListener('input',()=>{reconstructionLabelEpoch++;reconstructionScoredEnvelope=null;root.querySelector('#reconstructionSave').disabled=true;root.querySelector('#reconstructionMetrics').textContent='';});
        item.appendChild(missed);
        const acknowledge=document.createElement('label');
        const done=document.createElement('input');done.type='checkbox';
        done.addEventListener('change',()=>{reconstructionLabelEpoch++;reconstructionScoredEnvelope=null;root.querySelector('#reconstructionSave').disabled=true;root.querySelector('#reconstructionMetrics').textContent='';});
        acknowledge.append(done,document.createTextNode(' I reviewed this event (unchecked pairs are negatives)'));
        item.appendChild(acknowledge);host.appendChild(item);
        reconstructionChoices[index]={row,pairs,selected,done,missed};
      });
      const savedResponse=await fetch('/v1/history/reconstruction-review/saved',{cache:'no-store'});
      if(epoch!==reconstructionRequestEpoch)return;
      if(savedResponse.ok){
        const saved=(await savedResponse.json()).saved;
        if(saved&&saved.evidence_sha256===review.evidence_sha256&&Array.isArray(saved.annotations)){
          const labels=new Map(saved.annotations.map(a=>[JSON.stringify([a.window,a.event_id]),a]));
          reconstructionChoices.forEach(c=>{
            const label=labels.get(JSON.stringify([c.row.window,c.row.event_id]));
            if(!label||!Array.isArray(label.true_resource_pairs))return;
            const extra=[];
            label.true_resource_pairs.forEach(pair=>{
              const i=c.pairs.findIndex(candidate=>JSON.stringify(candidate)===JSON.stringify(pair));
              if(i>=0){c.selected.add(i);c.done.closest('fieldset').querySelectorAll('input[type="checkbox"]')[i].checked=true;}
              else extra.push(pair);
            });
            c.missed.value=extra.length?JSON.stringify(extra):'';
            c.done.checked=true;
          });
        }
      }
      root.querySelector('#reconstructionScore').disabled=!!review.coverage_incomplete||!reconstructionChoices.length||reconstructionChoices.length>192;
      root.querySelector('#reconstructionStatus').textContent=review.coverage_incomplete
        ?'Source coverage is incomplete; scoring is disabled.'
        :reconstructionChoices.length>192?'More than 192 surfaced events; scoring is unavailable for this bounded review. Narrow the evidence window.':review.event_reviews_count+' surfaced events ('+(review.ambiguous_event_reviews_count||0)+' ambiguous multi-pair events). Review candidate and missed true pairs explicitly; absent events are not evaluated.';
    }catch(error){if(epoch===reconstructionRequestEpoch)clearReconstructionEvidence(String(error.message||error));}
  }
  async function scoreReconstructionSourceCohort(){
    const root=document.querySelector('#reconstructionWorkbench');
    if(!root||!reconstructionEvidence)return;
    const button=root.querySelector('#reconstructionCohortScore');
    const output=root.querySelector('#reconstructionCohortMetrics');
    const epoch=reconstructionRequestEpoch;
    const submittedLabels=root.querySelector('#reconstructionCohortLabels').value;
    button.disabled=true;
    output.textContent='Scoring source-event inventory…';
    try{
      const labels=JSON.parse(root.querySelector('#reconstructionCohortLabels').value);
      if(!Array.isArray(labels)||labels.length<1||labels.length>4096)throw new Error('Provide 1–4096 labeled source events.');
      await window.__owgAuthReady;
      const response=await fetch('/v1/history/reconstruction-review/source-cohort-score',{
        method:'POST',cache:'no-store',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({evidence_sha256:reconstructionEvidence.evidence_sha256,source_labels:labels})});
      const result=await response.json().catch(()=>({}));
      if(epoch!==reconstructionRequestEpoch)return;
      if(root.querySelector('#reconstructionCohortLabels').value!==submittedLabels){
        output.textContent='Source labels changed while scoring. Submit the current inventory again.';
        return;
      }
      if(!response.ok)throw new Error('Cohort scoring rejected (HTTP '+response.status+'). Reload evidence and check inventory.');
      output.textContent=JSON.stringify(result,null,2)+'\\nIndependent labeling and exhaustive source coverage are NOT verified.';
    }catch(error){if(epoch===reconstructionRequestEpoch)output.textContent=String(error.message||error);}
    finally{if(epoch===reconstructionRequestEpoch)button.disabled=false;}
  }
  async function scoreReconstructionEvidence(){
    const root=document.querySelector('#reconstructionWorkbench');
    if(!root||!reconstructionEvidence||reconstructionScoring)return;
    if(reconstructionChoices.some(c=>!c.done.checked)){
      root.querySelector('#reconstructionStatus').textContent='Explicitly review every surfaced event before scoring.';
      return;
    }
    // Include independently identified missing pairs in ground truth.
    // Otherwise false negatives are structurally impossible and recall is
    // misleadingly perfect whenever a candidate pair is accepted.
    let annotations;
    try{
      annotations=reconstructionChoices.map(c=>{
        const extra=c.missed.value.trim()?JSON.parse(c.missed.value):[];
        if(!Array.isArray(extra)||extra.length>24||extra.some(pair=>
          !Array.isArray(pair)||pair.length!==2||pair.some(identity=>
            !Array.isArray(identity)||identity.length!==3||identity.some(part=>
              typeof part!=='string'||!part||part.length>256))))
          throw new Error('Additional true pairs must be JSON pairs of [provider, kind, ref] identities.');
        const chosen=[...c.selected].sort((a,b)=>a-b).map(i=>c.pairs[i]);
        return {window:c.row.window,event_id:c.row.event_id,true_resource_pairs:chosen.concat(extra)};
      });
    }catch(error){
      root.querySelector('#reconstructionStatus').textContent='Invalid additional ground truth: '+String(error.message||error);
      return;
    }
    const envelope={evidence_sha256:reconstructionEvidence.evidence_sha256,annotations};
    root.querySelector('#reconstructionScore').disabled=true;
    reconstructionScoring=true;
    const epoch=reconstructionRequestEpoch;
    const labelEpoch=reconstructionLabelEpoch;
    try{
      await window.__owgAuthReady;
      const response=await fetch('/v1/history/reconstruction-review/score',{
        method:'POST',cache:'no-store',headers:{'Content-Type':'application/json'},
        body:JSON.stringify(envelope)});
      const result=await response.json().catch(()=>({}));
      if(epoch!==reconstructionRequestEpoch)return;
      if(labelEpoch!==reconstructionLabelEpoch){
        root.querySelector('#reconstructionStatus').textContent='Labels changed while scoring. Submit the current review again.';
        return;
      }
      if(!response.ok)throw new Error(result.detail||'Review scoring refused');
      reconstructionScoredEnvelope=envelope;
      root.querySelector('#reconstructionSave').disabled=false;
      const metrics=root.querySelector('#reconstructionMetrics');
      metrics.textContent=JSON.stringify({
        candidate_pair_precision:result.precision,candidate_pair_recall:result.recall,candidate_pair_f1:result.f1,
        complete_case_recall_measured:result.complete_case_recall_measured,
        missed_source_events_measured:result.missed_source_events_measured,
        annotated_events:result.annotated_events,per_window_metrics:result.per_window_metrics,
        event_disagreements:result.event_disagreements,
        held_out_verified:result.held_out_verified,
        cross_case_contamination_measured:result.cross_case_contamination_measured
      },null,2);
      // Link each scored disagreement back to its exact event/window review.
      // Never navigate by resource similarity: interleaved cases may share
      // resources and must not inherit one another's reviewer decisions.
      const disagreements=Array.isArray(result.event_disagreements)?result.event_disagreements:[];
      if(disagreements.length){
        const navigation=document.createElement('div');
        navigation.setAttribute('aria-label','Review event-level disagreements');
        const heading=document.createElement('p');
        heading.textContent=disagreements.length+' event-level disagreements (not confirmed cases)';
        navigation.appendChild(heading);
        disagreements.slice(0,192).forEach(item=>{
          const index=reconstructionChoices.findIndex(choice=>
            choice.row.window===item.window&&choice.row.event_id===item.event_id);
          if(index<0)return;
          const button=document.createElement('button');
          button.type='button';
          button.textContent='Inspect '+String(item.window)+' · '+String(item.event_id);
          button.addEventListener('click',()=>{
            const target=root.querySelector('#reconstructionEvents').children[index];
            if(target){target.scrollIntoView({block:'center'});target.querySelector('input')?.focus();}
          });
          navigation.appendChild(button);
        });
        metrics.appendChild(navigation);
      }
      root.querySelector('#reconstructionStatus').textContent='Local review scored. No case confirmed; no labels saved.';
    }catch(error){
      // Revocation or changed evidence invalidates all in-memory labels.
      if(epoch===reconstructionRequestEpoch)clearReconstructionEvidence('Review refused: '+String(error.message||error)+'. Reload current evidence.');
    }finally{
      // A superseded score must never unlock or alter the newer review.
      if(epoch===reconstructionRequestEpoch){
        reconstructionScoring=false;
        if(reconstructionEvidence)root.querySelector('#reconstructionScore').disabled=false;
      }
    }
  }

  async function saveReconstructionLabels(){
    const root=document.querySelector('#reconstructionWorkbench');
    if(!root||!reconstructionScoredEnvelope)return;
    const envelope=reconstructionScoredEnvelope;
    const epoch=reconstructionRequestEpoch,labelEpoch=reconstructionLabelEpoch;
    root.querySelector('#reconstructionSave').disabled=true;
    try{
      await window.__owgAuthReady;
      const response=await fetch('/v1/history/reconstruction-review/save',{
        method:'POST',cache:'no-store',headers:{'Content-Type':'application/json'},
        body:JSON.stringify(envelope)});
      const data=await response.json().catch(()=>({}));
      if(epoch!==reconstructionRequestEpoch)return;
      if(labelEpoch!==reconstructionLabelEpoch)throw new Error('Labels changed during save; reload evidence.');
      if(!response.ok)throw new Error(data.detail||'Save refused');
      root.querySelector('#reconstructionStatus').textContent='Labels saved privately until '+data.expires_at+'. These are not confirmed cases.';
    }catch(error){
      if(epoch===reconstructionRequestEpoch)root.querySelector('#reconstructionStatus').textContent=String(error.message||error);
    }
  }
  async function deleteReconstructionLabels(){
    const root=document.querySelector('#reconstructionWorkbench');
    clearReconstructionEvidence('Deleting saved labels…');
    try{
      await window.__owgAuthReady;
      const response=await fetch('/v1/history/reconstruction-review/saved',{method:'DELETE',cache:'no-store'});
      if(!response.ok)throw new Error('Deletion refused');
      if(root)root.querySelector('#reconstructionStatus').textContent='Saved reviewer labels deleted. Reload evidence to review again.';
    }catch(error){if(root)root.querySelector('#reconstructionStatus').textContent=String(error.message||error);}
  }
  document.addEventListener('DOMContentLoaded',reconstructionWorkbench);
})();
