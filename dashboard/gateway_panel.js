(() => {
  async function gwCall(url, options={}) {
    await window.__owgAuthReady;
    const r = await fetch(url, {cache:'no-store', ...options});
    let d={}; try { d=await r.json(); } catch (_) {}
    if (!r.ok) throw new Error(d.detail || d.error || 'OpenWorkGraph request failed');
    return d;
  }

  function e(value) {
    if (typeof window.esc === 'function') return window.esc(String(value ?? ''));
    const x=document.createElement('div'); x.textContent=String(value ?? ''); return x.innerHTML;
  }

  function fmtDuration(seconds) {
    const s=Math.max(0,Math.floor(Number(seconds)||0));
    const h=Math.floor(s/3600), m=Math.floor((s%3600)/60), r=s%60;
    return h ? `${h}h ${String(m).padStart(2,'0')}m ${String(r).padStart(2,'0')}s` : `${m}m ${String(r).padStart(2,'0')}s`;
  }

  function localDate(value) {
    const time = new Date(String(value || ''));
    return Number.isFinite(time.getTime())
      ? time.toLocaleString(undefined, {dateStyle:'medium', timeStyle:'short'})
      : 'unavailable';
  }

  function modeLabel(s) {
    if (s.mode==='demo_local_only') return 'Demo — local only';
    if (s.mode==='local_only') return 'Local only';
    if (s.mode==='configured_not_enrolled') return 'Configured, not enrolled';
    if (s.mode==='revoked') return 'Removed from organization';
    if (s.mode==='connected_paused') return 'Connected — sharing paused';
    if (s.mode==='connected') return s.sync_status==='error' ? 'Connected — sync error' : 'Connected';
    return String(s.mode || 'Local only');
  }

  function statusHtml(s) {
    const revoked = s.mode==='revoked' || !!s.device_revoked;
    const connected = !revoked && !!s.enrolled && !!s.gateway_enabled;
    const url = s.gateway_url ? `<code>${e(s.gateway_url)}</code>` : 'No organization Gateway configured';
    const last = s.last_success_at ? `Last successful sync: ${e(localDate(s.last_success_at))} (your local time)` : 'No evidence has been synchronized yet';
    const quarantine = Number(s.quarantined_events || 0) > 0 ? `<div class="note" style="margin-top:8px"><strong>Sync quarantine:</strong> ${e(s.quarantined_events)} terminally invalid event(s) remain local and did not block later evidence.</div>` : '';
    const err = s.last_error ? `<div class="note" style="margin-top:8px"><strong>Sync error:</strong> ${e(s.last_error)}</div>` : '';
    const controls = revoked
      ? `<button class="green" onclick="continueLocallyAfterRevoke()">Continue locally</button>`
      : !connected
      ? `<button class="green" onclick="openGatewaySetup()">Connect to organization</button>`
      : `<button class="${s.sharing_paused?'green':'secondary'}" onclick="setGatewaySharing(${s.sharing_paused?'true':'false'})">${s.sharing_paused?'Resume sharing':'Pause sharing'}</button><button class="secondary" onclick="disconnectGateway()">Disconnect</button>${s.history_backfill_available?'<button class="secondary" onclick="openHistoricalGatewayPreview()">Review older history…</button>':''}`;
    const rejoinHelp = !connected && !revoked
      ? '<div class="muted" style="margin-top:7px">Have a new invitation? Choose Connect to organization here, or open Advanced → Organization → Join your organization.</div>'
      : '';
    const revokedNotice = revoked
      ? '<div class="note"><strong>Your organization removed this computer.</strong> Organization syncing has stopped. Your local recording, saved history and connected local AI apps remain available. To reconnect, request a new invitation from IT. Choose Continue locally to remove the old device credential from this computer.</div>'
      : '';
    return revokedNotice+`<div style="display:flex;justify-content:space-between;gap:14px;align-items:flex-start;flex-wrap:wrap"><div><h2 style="margin:0 0 6px">Organization Gateway</h2><div><strong>${e(modeLabel(s))}</strong> · ${url}</div><div class="muted" style="margin-top:5px">${e(last)}${s.worker_running?' · sync worker running':''}</div></div><div class="modal-actions">${controls}</div></div>${rejoinHelp}${err}${quarantine}<div class="note" style="margin-top:10px">Local recording always continues independently. New connections share evidence captured <strong>after enrollment</strong>; earlier local history stays local by default unless you separately preview and confirm a specific older date range when that feature is enabled. While organization sharing is paused, local capture continues but that sharing-paused interval is <strong>never backfilled</strong> on resume. No OpenWorkGraph cloud account is required.</div><div class="note" style="margin-top:10px">Optional local source integrations: <button class="secondary" onclick="openLocalStripeSource()">Manage Stripe read-only source</button>. This is separate from organization evidence sharing.</div>`;
  }

  // One answer to "is my work going to the cloud?", used by the button at the top of every page and by
  // each cloud switch. Off is the default: nothing is uploaded until the person signs in and confirms.
  function cloudView(s) {
    const mode=String(s?.mode||'');
    const org=s?.sharing_destination==='organization';
    const last=s?.last_success_at?` Last sent: ${localDate(s.last_success_at)}.`:' Nothing has been sent yet.';
    const local='None of your recorded work is uploaded. AI apps on this computer still work. An online AI sends what it reads to the company that runs it.';
    if (mode==='demo_local_only') return {on:false,chip:'Cloud: off · demo',title:'Cloud is off',text:'This is demo data. Nothing is recorded or uploaded.',action:'demo'};
    if (mode==='revoked') return {on:false,warn:true,chip:org?'Organization access removed':'Cloud: off · access removed',title:'Cloud is off',text:'This computer was removed, so nothing is uploaded.',action:'panel'};
    if (mode==='configured_not_enrolled') return {on:false,chip:'Cloud: off · local only',title:'Cloud is off',text:local+' A connection was started but not finished.',action:'panel'};
    if (mode==='connected_paused') return {on:false,chip:org?'Organization sharing: off · local only':'Cloud: off · local only',title:org?'Organization sharing is off':'Cloud is off',
      text:org?'No new activity is sent to your organization. What was sent before stays there.'
        :local+' What you sent before stays in your OWG account, and AI apps you connected to it can still read it. To stop that, disconnect OpenWorkGraph in those apps.',action:'resume'};
    if (mode==='connected') {
      const failing=!!s.last_error||s.sync_status==='error';
      const name=org?'Organization sharing':'Cloud';
      return {on:true,warn:failing,chip:failing?`${name}: on · not sending`:`${name}: on`,title:`${name} is on`,
        text:(failing?'New activity cannot be sent right now. OpenWorkGraph keeps trying.'
          :org?'New activity on this computer is sent to your organization, within the limits it set.'
          :'New activity on this computer is sent to your OWG account, so AI apps such as ChatGPT and Claude on the web can use it. Names and personal details are filtered first. Older history stays here.')+last,action:'pause'};
    }
    return {on:false,chip:'Cloud: off · local only',title:'Cloud is off',text:local,action:'link'};
  }
  window.owgCloudView=cloudView;

  let cloudStatus=null;
  function renderCloud(s) {
    cloudStatus=s;
    const view=s?cloudView(s):{on:false,chip:'Cloud: status unavailable',title:'Cloud status unavailable',text:'OpenWorkGraph could not read whether sharing is on.'};
    const chip=document.querySelector('#gatewayStatusChip');
    if (chip) {
      chip.textContent=view.chip;
      chip.classList.toggle('on',view.on&&!view.warn);
      chip.classList.toggle('off',!!view.warn||!s);
    }
    for (const node of document.querySelectorAll?.('[data-cloud]')||[]) {
      const button=node.querySelector('[data-cloud-switch]');
      node.querySelector('[data-cloud-title]').textContent=view.title;
      node.querySelector('[data-cloud-text]').textContent=view.text;
      if (button.dataset.busy) continue;
      button.disabled=!s;
      button.setAttribute('aria-checked',view.on?'true':'false');
      button.onclick=()=>switchCloud(button);
    }
    // The line at the top right says that everything stays here. Do not say it while work is being sent.
    const line=document.querySelector('.privacy-line');
    if (line&&s) {
      if (view.on) { line.dataset.local??=line.textContent; line.textContent=s.sharing_destination==='organization'?'New activity is shared with your organization':'New activity is also sent to your OWG cloud account'; }
      else if (line.dataset.local) { line.textContent=line.dataset.local; delete line.dataset.local; }
    }
  }

  async function switchCloud(button) {
    const action=cloudStatus?cloudView(cloudStatus).action:'';
    if (action==='demo') { window.toast?.('Cloud is not available in the demo.'); return; }
    if (action==='panel') { window.activateTab?.('organization'); return; }
    if (action==='link') { window.openChatGPTPersonalLink(); return; }
    button.dataset.busy='1'; button.disabled=true;
    try { await window.setGatewaySharing(action==='resume'); }
    finally { delete button.dataset.busy; renderCloud(cloudStatus); }
  }

  window.openCloudSettings=function() {
    if (cloudStatus&&(cloudStatus.sharing_destination==='organization'||cloudView(cloudStatus).action==='panel')) { window.activateTab?.('organization'); return; }
    window.activateTab?.('connect');
    const card=document.querySelector('#chatgptPersonalConnect');
    card?.scrollIntoView({block:'center'});
    card?.querySelector('[data-cloud-switch]')?.focus({preventScroll:true});
  };

  window.openLocalStripeSource = async function() {
    try {
      const status = await gwCall('/v1/local-source/stripe');
      if (!status.native_supported) {
        openModal('Stripe source','Local-only connection',
          '<p>OS-native secure credential storage is currently supported on macOS and Windows. Stripe status reads remain off here unless an operator explicitly configures the legacy read-only environment settings.</p>');
        return;
      }
      const state = status.configured ? 'Connected on this computer' : 'Off (default)';
      openModal('Stripe source','Local, separately authorized read-only access',
        '<p><strong>'+e(state)+'</strong>. This allows agents with your existing local OWG access to request live Stripe status for <strong>previously observed</strong> invoices/refunds only. It never authorizes writes or payments, and is not an organization-wide grant.</p>'+
        '<p>Use a <strong>Stripe restricted key</strong> with read access only to Account, Invoices, and Refunds. OWG verifies the exact account before saving the key in your operating system credential vault; neither the key nor a customer name is uploaded to OWG cloud.</p>'+
        '<label>Stripe account ID</label><input id="owgStripeAccount" autocomplete="off" placeholder="acct_…" style="width:100%;margin:5px 0 12px">'+
        '<label>Restricted read-only key</label><input id="owgStripeRestrictedKey" type="password" autocomplete="new-password" style="width:100%;margin:5px 0 12px">'+
        '<div id="owgStripeNotice" role="status" class="note">No source access is enabled until you explicitly connect.</div>'+
        '<div class="modal-actions"><button id="owgStripeConnect">Verify &amp; connect</button>'+
        (status.configured?'<button class="secondary" id="owgStripeRevoke">Disconnect &amp; delete key</button>':'')+
        '<button class="secondary" onclick="closeModal()">Cancel</button></div>'
      );
      const notice = document.getElementById('owgStripeNotice');
      const connect = document.getElementById('owgStripeConnect');
      if (connect) connect.onclick = async () => {
        const account = document.getElementById('owgStripeAccount');
        const secret = document.getElementById('owgStripeRestrictedKey');
        if (!account || !secret) return;
        connect.disabled=true;
        try {
          if (!window.confirm('Allow this computer to read Stripe status for observed records in the specified account?')) return;
          const result=await gwCall('/v1/local-source/stripe',{
            method:'POST',headers:{'Content-Type':'application/json'},
            body:JSON.stringify({enabled:true,account:account.value.trim(),restricted_key:secret.value})
          });
          notice.textContent=result.configured
            ? 'Connected. Stripe status can now be fetched for previously observed records when requested; no payment or write permission was granted.'
            : 'Source connection was not enabled.';
          account.value='';
          window.refreshGatewayPanel?.();
        } catch(err) {
          notice.textContent='Not connected: '+String(err.message||'Source read authorization failed');
        } finally {
          secret.value='';
          connect.disabled=false;
        }
      };
      const revoke=document.getElementById('owgStripeRevoke');
      if (revoke) revoke.onclick=async()=>{
        if (!window.confirm('Stop local Stripe status reads and delete the stored restricted key?')) return;
        revoke.disabled=true;
        try {
          const result=await gwCall('/v1/local-source/stripe',{method:'DELETE'});
          notice.textContent=result.configured ? 'The source is still configured.' : 'Source disconnected; local Stripe reads are disabled.';
          window.refreshGatewayPanel?.();
        } catch(err) {
          notice.textContent='Could not finish credential cleanup: '+String(err.message||'error');
        } finally {
          revoke.disabled=false;
        }
      };
    } catch(err) {
      openModal('Stripe source','Unavailable',
        '<p>'+e(err.message||'Could not open local Stripe source settings')+'</p>');
    }
  };

  window.openHistoricalGatewayPreview = function() {
    openModal('Optional older history','Preview before sharing',
      '<p>Normally only work captured after enrollment is shared. Sharing older retained work requires a separate review of the exact date range. This action never includes saved AI conversations, typed text, clipboard contents or screenshots.</p>'+
      '<label>Start (your local time)</label><input id="owgHistStart" type="datetime-local" style="width:100%;margin:5px 0 12px">'+
      '<label>End (your local time)</label><input id="owgHistEnd" type="datetime-local" style="width:100%;margin:5px 0 12px">'+
      '<div id="owgHistPreview" role="status" class="note">No data is uploaded by a preview.</div>'+
      '<div class="modal-actions"><button id="owgHistPreviewBtn">Preview eligible history</button><button class="secondary" onclick="closeModal()">Cancel</button></div>'
    );
    const button=document.getElementById('owgHistPreviewBtn');
    if (!button) return;
    button.onclick=async()=>{
      const report=document.getElementById('owgHistPreview');
      try {
        const start=document.getElementById('owgHistStart').value;
        const end=document.getElementById('owgHistEnd').value;
        if (!start || !end) throw new Error('Choose both date and time boundaries.');
        const since=new Date(start).toISOString();
        const until=new Date(end).toISOString();
        button.disabled=true;
        const result=await gwCall('/v1/gateway-history/preview',{
          method:'POST',headers:{'Content-Type':'application/json'},
          body:JSON.stringify({since,until})
        });
        if (report) report.textContent='Eligible privacy-hardened events: '+result.eligible+
          '. Excluded by privacy/org policy: '+result.excluded+
          '. Range: '+new Date(result.since).toLocaleString()+' – '+
          new Date(result.until).toLocaleString()+'.';
        if (!result.eligible) return;
        if (!window.confirm('Share exactly these '+result.eligible+
            ' older privacy-hardened events with your organization Gateway? You can cancel; no earlier data has been shared.')) return;
        button.textContent='Sending confirmed older evidence…';
        const sent=await gwCall('/v1/gateway-history/confirm',{
          method:'POST',headers:{'Content-Type':'application/json'},
          body:JSON.stringify({since,until,
            confirmation_token:result.confirmation_token,
            explicit_confirmation:'I explicitly consent to share the previewed older evidence'})
        });
        if (report) report.textContent='Confirmed older history: '+sent.acknowledged+
          ' events accepted, '+sent.rejected+' rejected. Ordinary sync was not rewound.';
        button.textContent='Preview another range';
        window.refreshGatewayPanel?.();
      } catch(err) {
        if (report) report.textContent='Not shared: '+String(err.message||err);
      } finally {
        button.disabled=false;
      }
    };
  };

  window.refreshGatewayPanel = async function() {
    const panel=document.querySelector('#gatewayPanel');
    try {
      const status=await gwCall('/v1/gateway-status');
      renderCloud(status);
      if (panel) panel.innerHTML=statusHtml(status);
    } catch (err) {
      renderCloud(null);
      if (panel) panel.innerHTML=`<h2>Organization Gateway</h2><div class="off">Status unavailable: ${e(err.message)}</div>`;
    }
  };

  async function refreshAiAccessSurface() {
    // Only the top-bar chip. The on/off switch lives in Connect > Connections
    // and the read log in the "Recent AI reads" card (server/secure_app.py).
    const chip=document.querySelector('#aiStatusChip');
    try {
      const [access, activity] = await Promise.all([gwCall('/v1/ai-access'), gwCall('/v1/mcp-activity?limit=20')]);
      const reads=(activity.items||[]).filter(x=>x.status!=='denied').length;
      if (chip) {
        chip.textContent=access.enabled && !window.__owgAiOff ? `AI access: on · ${reads} ${reads===1?'read':'reads'}` : `Your AI can't use your work · Turn on AI`;
        chip.title=access.enabled ? 'Connected AI apps can read your recent work, with names shown as tokens. Change it in Privacy or AI apps.' : 'Connected AI apps cannot read anything. Click to turn it on.';
        const on=access.enabled&&!window.__owgAiOff;chip.classList.toggle('on',on); chip.classList.toggle('off',!on);
      }
    } catch (_) {
      if (chip) chip.textContent='AI access: unavailable';
    }
  }
  window.refreshDashboardAiAccess=refreshAiAccessSurface;

  async function captureAction(action) {
    try {
      if (action==='stop' && !confirm('Stop local recording? Existing data stays on this computer and the dashboard remains open.')) return;
      const status=await gwCall(`/v1/capture/${action}`,{method:'POST'});
      if (typeof window.toast==='function') {
        const message=action==='pause'?'Recording paused. Nothing from the paused interval will be stored.':action==='resume'?'Recording resumed.':action==='stop'?'Recording stopped. Existing data is kept locally.':'New recording run started.';
        window.toast(message);
      }
      renderCaptureStatus(status);
      if (action==='start' && typeof window.load==='function') window.load();
    } catch(err) {
      if (typeof window.toast==='function') window.toast(err.message||'Could not change recording state.');
    }
  }

  let clock=null;
  function tickClock() {
    const label=document.querySelector('#captureLabel');
    if (!clock || !label) return;
    const elapsed=clock.base+(Date.now()-clock.at)/1000;
    label.textContent=`Recording · ${fmtDuration(elapsed)}`+clock.suffix;
  }

  function renderCaptureStatus(s) {
    const label=document.querySelector('#captureLabel');
    const dot=document.querySelector('#captureDot');
    const buttons=document.querySelector('#captureButtons');
    if (!label || !dot || !buttons) return;
    window.__owgCaptureStatusLive=true;  // this poller now owns the recording label
    if (s.demo) {
      clock=null;
      label.textContent='Demo data · not recording'; dot.style.background='#8b8f8b'; buttons.innerHTML=''; return;
    }
    const state=String(s.state||'recording');
    if (state==='recording') {
      const names={accessibility:'Accessibility',input_monitoring:'Input Monitoring'};
      const missing=(s.missing_permissions||[]).map(p=>names[p]||p);
      // Short enough for the header; the hover text names each missing permission.
      // Linux: a desktop session where the active window cannot be read.
      const blindWindows=s.foreground_capture?.available===false;
      clock={base:Number(s.run_elapsed_seconds)||0,at:Date.now(),suffix:(s.collector_alive===false?' · waiting for the recorder':'')+(s.away?' · away':'')+(missing.length?' · macOS permission missing':'')+(blindWindows?' · window titles unavailable':'')};
      tickClock();
      label.title=missing.length?`OpenWorkGraph cannot see everything: allow it under System Settings → Privacy & Security → ${missing.join(' / ')}, then restart OpenWorkGraph.`
        :blindWindows?`OpenWorkGraph cannot see which window is active: ${String(s.foreground_capture.message||'this desktop is not supported.')}`:'';
      dot.style.background='#d25a5a';
      buttons.innerHTML='<button class="secondary" id="pauseCapture">Pause</button><button class="secondary" id="stopCapture">Stop</button>';
      buttons.querySelector('#pauseCapture').onclick=()=>captureAction('pause');
      buttons.querySelector('#stopCapture').onclick=()=>captureAction('stop');
    } else if (state==='paused') {
      clock=null;
      label.textContent='Paused · not recording'; dot.style.background='#d49a2f';
      buttons.innerHTML='<button class="secondary" id="resumeCapture">Resume</button><button class="secondary" id="stopCapture">Stop</button>';
      buttons.querySelector('#resumeCapture').onclick=()=>captureAction('resume');
      buttons.querySelector('#stopCapture').onclick=()=>captureAction('stop');
    } else {
      clock=null;
      label.textContent='Stopped · data kept locally'; dot.style.background='#8b8f8b';
      buttons.innerHTML='<button class="secondary" id="startCapture">Start new run</button>';
      buttons.querySelector('#startCapture').onclick=()=>captureAction('start');
    }
  }

  async function refreshCaptureStatus() {
    try { renderCaptureStatus(await gwCall('/v1/capture/status')); } catch (_) {}
  }
  window.refreshCaptureStatus=refreshCaptureStatus;

  function renderTimeline(payload) {
    const host=document.querySelector('#timelineMount');
    if (!host) return;
    const spans=payload.spans||[];
    if (!spans.length) {
      host.className='timeline-placeholder'; host.innerHTML='<div><strong>Your timeline starts here</strong><div class="muted" style="margin-top:4px">Keep working normally. Each tool gets its own lane after its first minute in front.</div></div>'; return;
    }
    const starts=spans.map(x=>Date.parse(x.start)).filter(Number.isFinite);
    const ends=spans.map(x=>Date.parse(x.end)).filter(Number.isFinite);
    if (!starts.length || !ends.length) return;
    const lo=Math.min(...starts), hi=Math.max(...ends), total=Math.max(60000,hi-lo);
    const groups=new Map();
    for (const span of spans) {
      const surface=String(span.surface||'Unknown');
      if (!groups.has(surface)) groups.set(surface,[]);
      groups.get(surface).push(span);
    }
    const color=surface=>typeof window.surfaceColor==='function'?window.surfaceColor(surface):'#657';
    const lanes=[...groups.entries()].sort((a,b)=>b[1].reduce((n,x)=>n+Number(x.engaged_seconds||0),0)-a[1].reduce((n,x)=>n+Number(x.engaged_seconds||0),0));
    const ticks=Array.from({length:7},(_,i)=>lo+(total*i/6));
    host.className='';
    host.innerHTML=`<div style="min-width:660px;overflow:auto"><div style="display:grid;grid-template-columns:150px minmax(480px,1fr) 90px;gap:10px;align-items:end;margin-bottom:7px"><div></div><div style="position:relative;height:24px">${ticks.map((t,i)=>`<span class="muted" style="position:absolute;left:${i/6*100}%;transform:translateX(${i===0?'0':i===6?'-100%':'-50%'})">${new Date(t).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'})}</span>`).join('')}</div><div class="muted">Engaged</div></div>${lanes.map(([surface,items])=>{const engaged=items.reduce((n,x)=>n+Number(x.engaged_seconds||0),0);return `<div style="display:grid;grid-template-columns:150px minmax(480px,1fr) 90px;gap:10px;align-items:center;margin:7px 0"><div style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis"><span class="surface-dot" style="--surface:${color(surface)}"></span><strong>${e(surface)}</strong></div><div style="height:24px;background:#f0f2ed;border-radius:7px;position:relative;overflow:hidden">${items.map(x=>{const a=Date.parse(x.start),b=Date.parse(x.end);const left=Math.max(0,(a-lo)/total*100),width=Math.max(.4,(b-a)/total*100);return `<span title="${e(surface)} · ${fmtDuration(x.engaged_seconds)} engaged" style="position:absolute;left:${left}%;width:${width}%;top:3px;bottom:3px;border-radius:5px;background:${color(surface)}"></span>`;}).join('')}</div><div>${fmtDuration(engaged)}</div></div>`;}).join('')}</div>`;
  }

  function renderRichPatterns(payload) {
    const host=document.querySelector('#patternList');
    if (!host) return;
    const patterns=Array.isArray(payload.patterns)?payload.patterns:[];
    // One source for the headline count and the cards. Do not use the
    // separate summary's older repeated_task_patterns projection.
    const counter=document.querySelector('#completedRuns');
    if(counter) counter.textContent=String(patterns.reduce(
      (total,p)=>total+Number(p.observed_count||p.runs?.length||0),0
    ));
    host.innerHTML=patterns.map((p,i)=>{
      const usable=(p.steps||[]).map(step=>String(step.surface||'')).filter(name=>name&&!/^[0-9a-f]{8,}$/i.test(name));
      const suggested=String(p.name||'').trim();
      const safeName=usable.length>=2?usable.slice(0,5).join(' → '):
        (suggested&&!/[0-9a-f]{8,}/i.test(suggested)?suggested:'Observed workflow');
      const steps=(p.steps||[]).map(step=>`<span class="pill"><span class="surface-dot" style="--surface:${typeof window.surfaceColor==='function'?window.surfaceColor(step.surface):'#657'}"></span>${e(step.surface)}${step.action?` · ${e(String(step.action).replaceAll('_',' '))}`:''}</span>`).join('');
      const runs=(p.runs||[]).map(run=>`<tr><td>${e(String(run.started_at||'').replace('T',' ').slice(0,16))}–${e(String(run.ended_at||'').slice(11,16))}</td><td>${(run.surfaces||[]).map(e).join(' → ')}</td><td>${fmtDuration(run.engaged_seconds)}</td><td>${e(String((run.boundary||{}).end_reason||'').replace(/_/g,' '))}</td></tr>`).join('');
      const data=encodeURIComponent(JSON.stringify({name:p.name,signature:p.signature,event_ids:(p.runs||[]).flatMap(r=>r.event_ids||[])}));
      return `<div class="pattern" id="rich-pattern-${i}"><div class="pattern-head"><div><strong>${e(safeName)}</strong> <span class="badge">Needs review · ${e(p.confidence||'low')}</span><div style="margin-top:7px">${steps}</div></div><div><strong>×${Number(p.observed_count||p.runs?.length||0)}</strong><div class="muted">median ${fmtDuration(p.median_engaged_seconds)} · total ${fmtDuration(p.total_engaged_seconds)}</div></div></div><div class="pattern-actions"><button class="secondary" data-show-runs="${i}">Show the ${Number(p.runs?.length||p.observed_count||0)} runs</button><button class="secondary" data-automation="${i}">Prepare automation context</button><button class="secondary" data-pattern-export="${data}">Export evidence IDs</button></div><div class="pattern-runs"><div class="table-wrap"><table><thead><tr><th>When</th><th>Steps</th><th>Engaged time</th><th>How it ended</th></tr></thead><tbody>${runs||'<tr><td colspan="4">Execution windows are unavailable for this pattern.</td></tr>'}</tbody></table></div></div></div>`;
    }).join('') || (typeof window.emptyState==='function' ? window.emptyState('No repeated pattern found in this run','You can still prepare the recorded chronology for AI analysis.') : '<div class="muted">No repeated pattern found in this run. You can still prepare the recorded chronology for AI analysis.</div>');
    host.querySelectorAll('[data-show-runs]').forEach(btn=>btn.onclick=()=>document.querySelector(`#rich-pattern-${btn.dataset.showRuns}`)?.classList.toggle('expanded'));
    host.querySelectorAll('[data-automation]').forEach(btn=>btn.onclick=()=>{if(typeof window.activateTab==='function')window.activateTab('connect');if(typeof window.toast==='function')window.toast('Connect your AI, then ask it to inspect this repeated workflow through OpenWorkGraph MCP.');});
    host.querySelectorAll('[data-pattern-export]').forEach(btn=>btn.onclick=()=>{
      const payload=JSON.parse(decodeURIComponent(btn.dataset.patternExport||''));
      const blob=new Blob([JSON.stringify(payload,null,2)],{type:'application/json'});
      const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='openworkgraph-pattern-evidence-ids.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
    });
  }

  async function refreshOverviewDerived() {
    const active=document.querySelector('[role="tab"][aria-selected="true"]')?.dataset.tab;
    if (active!=='overview') return;
    try {
      const [timeline,patterns]=await Promise.all([gwCall('/v1/timeline?scope=current'),gwCall('/v1/dashboard-patterns?scope=current')]);
      renderTimeline(timeline); renderRichPatterns(patterns);
    } catch (_) {
      // Unavailable is not the same as zero observed workflows.
      const counter=document.querySelector('#completedRuns');
      if(counter) counter.textContent='—';
      const patternHost=document.querySelector('#patternList');
      if(patternHost) patternHost.textContent='Current-run workflow summary is temporarily unavailable.';
    }
  }
  window.refreshOverviewDerived=refreshOverviewDerived;

  window.openGatewaySetup = function() {
    if (typeof window.openModal !== 'function') return;
    const content=`<p>Connect this endpoint to a <strong>customer-controlled OpenWorkGraph Gateway</strong>. Prefer a short-lived, single-use enrollment code issued by the Gateway administrator.</p><div class="note" style="margin-bottom:12px"><strong>Shared by default after you connect:</strong> privacy-hardened app/window/page context, timestamps and effort/interaction metadata, safe UI/semantic labels, and copy/cut/paste occurrence/linkage. <strong>Pre-enrollment history stays local.</strong><br><br><strong>Never sent by this Gateway path:</strong> typed text, clipboard contents, ordinary key identities, password values, or screenshot bytes. Organization policy may further reduce what is shared; it cannot broaden your local sharing policy.</div><label for="gwUrl">Gateway URL</label><input id="gwUrl" style="width:100%;box-sizing:border-box;margin:5px 0 10px" placeholder="https://openworkgraph.company.internal"><label for="gwOrg">Organization ID</label><input id="gwOrg" style="width:100%;box-sizing:border-box;margin:5px 0 10px" placeholder="acme"><label for="gwActor">Actor ID <span class="muted">(optional; normally bound by the enrollment code)</span></label><input id="gwActor" style="width:100%;box-sizing:border-box;margin:5px 0 10px"><label for="gwToken">Enrollment code</label><input id="gwToken" type="password" autocomplete="off" style="width:100%;box-sizing:border-box;margin:5px 0 10px"><div class="note">Non-local Gateways require HTTPS. Nothing is shared until enrollment succeeds. Pausing later keeps that sharing-paused interval permanently local while local capture continues.</div><div class="modal-actions"><button id="gwConnectBtn">Connect and share from now</button><button class="secondary" onclick="closeModal()">Cancel</button></div>`;
    openModal('Connect organization Gateway','Self-hosted / customer-controlled',content);
    document.querySelector('#gwConnectBtn').onclick=async function(){
      const btn=this; btn.disabled=true; btn.textContent='Connecting…';
      try {
        const payload={gateway_url:document.querySelector('#gwUrl').value,organization_id:document.querySelector('#gwOrg').value,actor_id:document.querySelector('#gwActor').value,enrollment_token:document.querySelector('#gwToken').value,verify_tls:true,allow_insecure_http:false};
        document.querySelector('#gwToken').value='';
        await gwCall('/v1/gateway-enroll',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
        closeModal(); await refreshGatewayPanel();
      } catch(err) { btn.disabled=false; btn.textContent='Connect and share from now'; alert(err.message); }
    };
  };

  window.setGatewaySharing = async function(enabled) {
    const cloud=cloudStatus?.sharing_destination==='owg_cloud';
    if (!enabled && !confirm(cloud
      ? 'Turn cloud off? New work stays only on this computer, also if you turn cloud on again later. What was already sent stays in your OWG account. Web page text you chose to share is removed from the cloud.'
      : 'Pause organization sharing? Local capture will continue, but evidence captured while sharing is paused will stay local permanently and will not be uploaded when you resume.')) return;
    if (enabled && cloud && !confirm('Turn cloud on? New activity from now on is sent to your OWG account. Work recorded while it was off stays on this computer.')) return;
    try { await gwCall('/v1/gateway-sharing',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({enabled:!!enabled})}); await refreshGatewayPanel(); window.refreshOwgFacts?.(); }
    catch(err) { alert(err.message); }
  };

  window.continueLocallyAfterRevoke = async function() {
    if (!confirm('Remove the revoked organization credential and continue using OpenWorkGraph locally? Your local evidence will remain unchanged.')) return;
    try {
      await gwCall('/v1/gateway-disconnect',{method:'POST',
        headers:{'Content-Type':'application/json'},
        body:JSON.stringify({force_local:true})});
      await refreshGatewayPanel();
      if (typeof window.refreshOrgJoin === 'function') window.refreshOrgJoin();
    } catch(err) { alert(err.message); }
  };

  window.disconnectGateway = async function() {
    if (!confirm('Disconnect this computer from the organization Gateway? The device credential will be revoked first. Local OpenWorkGraph data will remain on this computer.')) return;
    try { await gwCall('/v1/gateway-disconnect',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({force_local:false})}); await refreshGatewayPanel(); }
    catch(err) { alert(err.message); }
  };

  let personalLinkGeneration = 0;
  window.openChatGPTPersonalLink = function() {
    const generation = ++personalLinkGeneration;
    openModal('Turn on cloud','Off until you confirm',`<p>For AI apps on the web, such as ChatGPT and Claude. AI apps on this computer do not need it.</p><p>Sign in with the <strong>same OWG account</strong> you use in those apps. If you have not added OpenWorkGraph there yet, you can do that later. Sign-in alone does not upload evidence or affect standalone AI use.</p><div class="note">After sign-in, you can explicitly share privacy-hardened <strong>new evidence</strong> with the OWG cloud Gateway. Earlier history stays local. Typed text, clipboard values, passwords and screenshots are never sent through this path. Your Observe and AI-access preferences remain unchanged.</div><div id="personalLinkMessage" role="status"></div><div class="modal-actions"><button id="personalLinkStart">Sign in to OWG</button><button id="personalLinkCancel" class="secondary">Cancel</button><button class="secondary" onclick="showAdvancedHttp('Local endpoint for a secure tunnel')">Advanced: local tunnel</button></div>`);
    const message = document.querySelector('#personalLinkMessage');
    const start = document.querySelector('#personalLinkStart');
    document.querySelector('#personalLinkCancel').onclick = async () => {
      ++personalLinkGeneration;
      try { await gwCall('/v1/chatgpt-link/cancel', {method:'POST'}); } catch (_) {}
      closeModal();
    };
    start.onclick = async () => {
      const popup = window.open('about:blank', '_blank');
      if (popup) popup.opener = null;
      start.disabled = true;
      try {
        const result = await gwCall('/v1/chatgpt-link/start', {method:'POST'});
        if (popup) popup.location = result.authorization_url;
        else {
          const anchor = document.createElement('a');
          anchor.href = result.authorization_url; anchor.target = '_blank'; anchor.rel = 'noreferrer';
          anchor.textContent = 'Open OWG sign-in'; message.replaceChildren(anchor);
        }
        start.textContent = 'Waiting for sign-in…';
        const deadline = Date.now() + result.expires_in * 1000;
        async function poll() {
          if (generation !== personalLinkGeneration || !message.isConnected) return;
          try {
            const status = await gwCall('/v1/chatgpt-link/status');
            if (status.status === 'ready') {
              message.textContent = 'Signed in. Confirm below to begin sharing new evidence.';
              start.disabled = false; start.textContent = 'Link and share new evidence';
              start.onclick = async () => {
                start.disabled = true;
                try {
                  const connected = await gwCall('/v1/chatgpt-link/complete', {method:'POST'});
                  ++personalLinkGeneration;
                  openModal('Cloud is on','This computer is linked',`<p>New privacy-hardened evidence can now sync. If you already connected the OpenWorkGraph plugin in ChatGPT, return there after some work has synced. Otherwise, you can add the plugin in ChatGPT and sign in with the same OWG account. In Claude, add a custom connector with this address:</p><div class="codebox">${e(connected.mcp_url)}</div><p>Choose OAuth and sign in with the same OWG account. Turn cloud off any time with the <strong>Cloud</strong> button at the top.</p><div class="modal-actions"><button onclick="closeModal()">Done</button></div>`);
                  await refreshGatewayPanel(); window.refreshOwgFacts?.();
                } catch (err) { message.textContent = err.message; start.textContent = 'Restart linking'; start.disabled = false; start.onclick = window.openChatGPTPersonalLink; }
              };
              return;
            }
            if (status.status === 'error' || Date.now() > deadline) throw new Error('Sign-in did not complete. Cancel and try again.');
            setTimeout(poll, 1500);
          } catch (err) { message.textContent = err.message; start.textContent = 'Sign-in stopped'; }
        }
        poll();
      } catch (err) {
        if (popup) popup.close();
        message.textContent = err.message; start.disabled = false; start.textContent = 'Sign in to OWG';
      }
    };
  };

  document.addEventListener('DOMContentLoaded', () => {
    let panel=document.querySelector('#gatewayPanel');
    if (!panel) {
      panel=document.createElement('div'); panel.id='gatewayPanel'; panel.className='card'; panel.style.marginTop='12px';
      const anchor=document.querySelector('.connect-grid');
      const parent=(anchor && anchor.parentElement) || document.querySelector('main') || document.body;
      if (anchor && anchor.parentElement) anchor.insertAdjacentElement('afterend', panel); else parent.appendChild(panel);
    }
    const aiChip=document.querySelector('#aiStatusChip');
    if (aiChip) aiChip.onclick=()=>{if(typeof window.activateTab==='function')window.activateTab('connect');};
    const baseRender=window.renderOverview;
    if (typeof baseRender==='function') {
      window.renderOverview=function(data){baseRender(data);refreshOverviewDerived();};
    }
    refreshGatewayPanel(); refreshAiAccessSurface(); refreshCaptureStatus(); refreshOverviewDerived();
    // Server state every 5 s while the dashboard is visible; the recording
    // clock ticks locally in between so it still counts every second.
    setInterval(()=>{if(!document.hidden){refreshGatewayPanel();refreshAiAccessSurface();refreshCaptureStatus();refreshOverviewDerived();}},5000);
    setInterval(()=>{if(!document.hidden)tickClock();},1000);
    document.addEventListener('visibilitychange',()=>{if(!document.hidden){refreshCaptureStatus();refreshAiAccessSurface();refreshOverviewDerived();}});
  });
})();
