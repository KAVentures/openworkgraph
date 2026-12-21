/* Process catalog companion: retained monitoring journals and AI workforce
 * exchange, schedule, allocation and monitoring overview. Split from
 * process_catalog.js without behavior change; it mounts only inside the
 * catalog card through the versioned process-catalog-workforce-v1 contract. */
(function(){
  'use strict';
  const el=(tag,text)=>{const n=document.createElement(tag);if(text!=null)n.textContent=String(text);return n;};
  const status=text=>{const n=document.getElementById('owgCatalogStatus');if(n)n.textContent=String(text);};
  const button=(text,fn)=>{const n=el('button',text);n.type='button';n.className='secondary';n.addEventListener('click',()=>Promise.resolve().then(fn).catch(error=>status(error.message)));return n;};
  const catalogContract=()=>typeof window.owgDashboardModules?.consumeContract==='function'
    ?window.owgDashboardModules.consumeContract('process-catalog-workforce','process-catalog-v1'):window.owgProcessCatalog;
  async function request(path,body){
    await window.__owgAuthReady;
    const response=await fetch(path,{cache:'no-store',...(body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{})});
    if(!response.ok){const data=await response.json().catch(()=>({}));throw new Error(String(data.detail||'Local process request failed'));}
    return response.json();
  }
  function openSaved(workflowId,revision){
    const catalog=catalogContract();
    if(!catalog)throw new Error('Process catalog is unavailable.');
    return catalog.openSaved({workflow_id:workflowId,revision});
  }
  function installJournalWorkbench(host,scope,initialId=''){
    const section=el('details');
    section.append(el('summary','Manage retained monitoring journals'),
      el('p','Exact saved revision '+scope.revision+'. Actions use the latest explicitly displayed audit head. No provider, deployment or business operation is performed.'));
    const output=el('div');output.setAttribute('aria-live','polite');
    let serial=0,working=false;
    const valid=attempt=>attempt===serial&&section.isConnected;
    const call=(op,document)=>request('/v1/process-catalog/procurement/'+op+'?'+new URLSearchParams({workflow_id:scope.workflow_id,revision:String(scope.revision)}),{document:JSON.stringify(document)}).then(e=>e.result);
    const perform=async(fn)=>{
      if(working||!section.isConnected)return;
      working=true;
      try{await fn();}catch(error){output.appendChild(el('p','Action failed: '+error.message+' · reload the journal before retrying.'));}
      finally{working=false;}
    };
    const download=(value,name)=>button('Download '+name,()=>{
      const url=URL.createObjectURL(new Blob([JSON.stringify(value,null,2)+'\n'],{type:'application/json'}));
      const link=el('a');link.href=url;link.download=name+'.json';link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
    });
    const loadList=async()=>{
      const attempt=++serial;
      const value=await call('router-journal-list',{});
      if(!valid(attempt))return;
      output.replaceChildren(el('p',value.journals.length+' retained journals for this revision.'));
      for(const row of value.journals){
        output.appendChild(button('Open journal '+row.monitor_id,()=>perform(()=>loadDetail(row.monitor_id))));
      }
    };
    const loadDetail=async(id)=>{
      const attempt=++serial;
      const value=await call('router-journal-detail',{monitor_id:id});
      if(!valid(attempt))return;
      draw(value);
    };
    const draw=value=>{
      output.replaceChildren(el('h5',value.monitor_id),el('p','Current audit head: '+value.head_sha256),
        el('p',value.entry_count+' audit entries · '+value.ordinary_entries_remaining+' ordinary entries remaining · '+value.reserved_disable_entries+' reserved for disable actions'),
        el('p',value.eligible_for_continued_monitoring_review?'Eligible for separate continuation review':'Continuation blocked or incomplete'),
        el('p','Latest monitoring cutoff: '+new Date(value.latest_report.as_of_ms).toISOString()),
        el('p','Recorded rollback referral: '+(value.rollback_referral_recorded?'yes':'no')+' · sticky incidents: '+value.sticky_rollback_triggers.length));
      const base={monitor_id:value.monitor_id,expected_head_sha256:value.head_sha256,confirmed:true};
      const change=(op,extra,message)=>perform(async()=>{
        if(!window.confirm(message))return;
        const attempt=++serial;
        await call(op,{...base,...extra});
        if(valid(attempt))await loadDetail(value.monitor_id);
      });
      output.append(button('Reload current journal',()=>perform(()=>loadDetail(value.monitor_id))),
        button('Refresh monitoring cutoff',()=>change('router-journal-refresh',{},'Reevaluate retained evidence using the current local clock?')),
        button(value.scheduled_deadline_review_enabled?'Withdraw scheduled review consent':'Enable journal scheduled review consent',()=>change('router-journal-schedule',{enabled:!value.scheduled_deadline_review_enabled},'Change scheduled review consent for this exact retained journal?')),
        download(value,'owg-monitor-journal'));
      const reviewer=el('input');reviewer.maxLength=80;reviewer.setAttribute('aria-label','Monitoring reviewer alias');
      const label=el('label','Distinct reviewer alias ');label.appendChild(reviewer);
      const disposition=el('select');disposition.setAttribute('aria-label','Monitoring review disposition');
      for(const [key,name] of [['hold','Hold'],['refer_for_rollback_review','Refer for rollback review'],['refer_for_continued_monitoring_review','Refer for continuation review']]){
        const opt=el('option',name);opt.value=key;if(key==='refer_for_continued_monitoring_review'&&!value.eligible_for_continued_monitoring_review)opt.disabled=true;disposition.appendChild(opt);
      }
      const dispositionLabel=el('label','Disposition ');dispositionLabel.appendChild(disposition);
      output.append(label,dispositionLabel,button('Record monitoring review decision',()=>change('router-journal-decide',{reviewer_alias:reviewer.value,disposition:disposition.value},'Record this review referral or hold? This does not execute a rollback or deployment.')));
      const corroboration=value.outcome_corroboration;
      const reviewSection=el('details');reviewSection.append(el('summary','Separate outcome corroboration'),
        el('p',corroboration.matched+'/'+corroboration.enrolled+' matched · '+corroboration.reviewed+' reviewed · '+corroboration.conflicts+' conflicts · '+corroboration.source_overlap+' source/alias overlaps'),
        el('p',corroboration.required?'Full corroboration required for continuation.':'Separate corroboration optional; any discovered conflict still blocks continuation.'),
        el('p','Separate declared evidence is not proof of reviewer identity or source-system accuracy.'));
      if(!corroboration.required)reviewSection.appendChild(button('Require complete outcome corroboration',()=>change('router-corroboration-require',{},'Require full outcome corroboration for continuation? This cannot be switched off within this journal.')));
      const reviewWindow=el('select');reviewWindow.setAttribute('aria-label','Closed corroboration window');
      for(const w of value.latest_report.windows){
        if(w.end_exclusive_ms<=value.latest_report.as_of_ms&&w.end_exclusive_ms<=Date.now()){
          const opt=el('option',w.window_id);opt.value=w.window_id;reviewWindow.appendChild(opt);
        }
      }
      const reviewLabel=el('label','Closed window ');reviewLabel.appendChild(reviewWindow);
      const reviewAlias=el('input');reviewAlias.maxLength=80;reviewAlias.setAttribute('aria-label','Separate outcome reviewer alias');
      const aliasLabel=el('label','Reviewer alias ');aliasLabel.appendChild(reviewAlias);
      const reviewFile=el('input');reviewFile.type='file';reviewFile.accept='.json,application/json';reviewFile.setAttribute('aria-label','Separate reviewer outcome rows JSON');
      const reviewPin={expected_report_sha256:value.latest_report.report_sha256};
      reviewSection.append(reviewLabel,button('Prepare blind corroboration manifest',()=>perform(async()=>{
        if(!reviewWindow.value)throw new Error('Choose a closed monitoring window.');
        if(!window.confirm('Export unreviewed opaque case and slot references without arm assignments or producer outcomes?'))return;
        const attempt=++serial;
        const manifest=await call('router-corroboration-manifest',{...base,...reviewPin,window_id:reviewWindow.value});
        if(valid(attempt))reviewSection.appendChild(download(manifest,'owg-corroboration-manifest'));
      })),aliasLabel,el('p','Upload a JSON array of resolved reviewer rows. See AGENT_PROCUREMENT_CORROBORATION.md. Unresolved cases may be omitted and reviewed later.'),reviewFile,
      button('Retain separate reviewer evidence',()=>perform(async()=>{
        if(!reviewWindow.value)throw new Error('Choose a closed monitoring window.');
        const file=reviewFile.files?.[0];if(!file||file.size>512*1024)throw new Error('Choose reviewer rows JSON of at most 512 KiB.');
        // Keep the original JSON array text: do not round or discard duplicate
        // fields in a browser parse before the server validates it.
        const raw=await file.text();
        if(!window.confirm('Retain separate reviewer declarations? Submitted slots cannot be rewritten. Conflicts block continuation.'))return;
        const attempt=++serial;
        const prefix=JSON.stringify({...base,...reviewPin,window_id:reviewWindow.value,reviewer_alias:reviewAlias.value,confirm_separate_source_review:true});
        const document=prefix.slice(0,-1)+',"rows":'+raw+'}';
        await request('/v1/process-catalog/procurement/router-corroboration-record?'+new URLSearchParams({workflow_id:scope.workflow_id,revision:String(scope.revision)}),{document});
        if(valid(attempt))await loadDetail(value.monitor_id);
      })));
      const reviewTriggers=el('ul');for(const x of corroboration.triggers)reviewTriggers.appendChild(el('li',x.window_id+' · '+x.reason+(x.fields?' · '+x.fields.join(', '):'')));
      reviewSection.appendChild(reviewTriggers);output.appendChild(reviewSection);
      const source=value.source_outcomes;
      const sourceSection=el('details');sourceSection.append(el('summary','Read-only source outcome checks'),
        el('p',source.confirmed+'/'+source.bound+' linked source predicates confirmed · '+source.unknown+' unknown · '+source.conflicts.length+' discrepancies'),
        el('p','Supports Stripe invoice payment, Jira issue resolution and GitHub pull request merge in the closed window. Each requires a separately enabled read-only source connection, retained record evidence and explicit case mapping. No source changes are made.'));
      const sourceWindow=el('select');sourceWindow.setAttribute('aria-label','Closed source outcome window');
      for(const w of value.latest_report.windows){
        if(w.end_exclusive_ms<=value.latest_report.as_of_ms&&w.end_exclusive_ms<=Date.now()){
          const opt=el('option',w.window_id);opt.value=w.window_id;sourceWindow.appendChild(opt);
        }
      }
      const sourceWindowLabel=el('label','Closed window ');sourceWindowLabel.appendChild(sourceWindow);
      const mappingFile=el('input');mappingFile.type='file';mappingFile.accept='.json,application/json';mappingFile.setAttribute('aria-label','Source outcome bindings JSON');
      sourceSection.append(sourceWindowLabel,el('p','Use the blind case manifest above to prepare an array of slot_id, case_token_sha256, observed opaque resource_ref and predicate (invoice_paid_in_window, jira_issue_resolved_in_window or github_pr_merged_in_window).'),mappingFile,
        button('Retain source outcome bindings',()=>perform(async()=>{
          const file=mappingFile.files?.[0];if(!sourceWindow.value||!file||file.size>128*1024)throw new Error('Choose a closed window and bindings JSON up to 128 KiB.');
          const raw=await file.text();
          if(!window.confirm('Retain immutable case-to-record mappings? Confirm each exact outcome definition is its selected source predicate within this window. This mapping is your declaration.'))return;
          const attempt=++serial;
          const prefix=JSON.stringify({...base,expected_report_sha256:value.latest_report.report_sha256,window_id:sourceWindow.value,confirm_operator_case_mapping:true,confirm_case_outcome_defined_by_predicate:true});
          await request('/v1/process-catalog/procurement/router-source-outcome-bind?'+new URLSearchParams({workflow_id:scope.workflow_id,revision:String(scope.revision)}),{document:prefix.slice(0,-1)+',"bindings":'+raw+'}'});
          if(valid(attempt))await loadDetail(value.monitor_id);
        })));
      for(const b of value.source_outcome_bindings){
        const result=[...value.source_outcome_checks].reverse().find(x=>x.slot_id===b.slot_id);
        const row=el('div');row.appendChild(el('p',b.window_id+' · '+b.slot_id.slice(0,12)+' · '+b.predicate+' · '+(result?result.status+' / '+result.reason:'not checked')));
        if(result?.status!=='confirmed')row.appendChild(button(b.predicate==='jira_issue_resolved_in_window'?'Check linked Jira issue':b.predicate==='github_pr_merged_in_window'?'Check linked GitHub pull request':'Check linked Stripe invoice',()=>change('router-source-outcome-check',{
          expected_report_sha256:value.latest_report.report_sha256,window_id:b.window_id,slot_ids:[b.slot_id],confirm_source_read:true
        },'Perform an explicitly authorized read-only check of the linked source record?')));
        sourceSection.appendChild(row);
      }
      output.appendChild(sourceSection);
      const sf=value.source_finance;
      const financeSection=el('details');financeSection.append(el('summary','Source invoice amount reconciliation'),
        el('p',sf.matched+' exact matches · '+sf.mismatched+' mismatches · '+sf.unknown+' unknown of '+sf.selected+' selected invoice lines'),
        el('p','Amounts below are original currency minor units. They are invoice amount_paid values, not verified booked revenue, cash settlement or ROI. Only selected, previously confirmed live invoice predicates can be checked.'));
      for(const g of sf.groups){
        financeSection.appendChild(el('p',g.window_id+' · '+g.arm+' · '+g.currency+' · '+g.matched+'/'+g.selected+' matched · '+g.unknown+' unknown · known declared '+g.known_declared_minor_units+' · known source '+g.known_source_minor_units+' · difference '+g.known_difference_minor_units+' minor units'));
      }
      for(const b of value.source_outcome_bindings){
        if(b.predicate!=='invoice_paid_in_window')continue;
        const predicate=value.source_outcome_checks.find(x=>x.slot_id===b.slot_id&&x.status==='confirmed');
        const statement=value.finance_reconciliations.find(x=>x.window_id===b.window_id);
        if(!predicate||!statement)continue;
        const latest=[...value.source_finance_checks].reverse().find(x=>x.slot_id===b.slot_id);
        const row=el('div');row.appendChild(el('p',b.window_id+' · '+b.slot_id.slice(0,12)+' · '+statement.currency+' · '+(latest?latest.status+' / '+latest.reason:'not compared')));
        if(latest&&latest.status!=='unknown'){
          row.appendChild(el('p','Declared '+latest.declared_amount_paid_minor_units+' · source '+latest.source_amount_paid_minor_units+' · difference '+latest.difference_minor_units+' minor units'));
        }else{
          const input=el('input');input.type='text';input.inputMode='numeric';input.maxLength=19;
          input.setAttribute('aria-label','Declared gross invoice paid amount in minor units');
          if(latest){input.value=latest.declared_amount_paid_minor_units;input.readOnly=true;}
          const label=el('label','Declared amount_paid ('+statement.currency+' minor units) ');label.appendChild(input);
          row.append(label,button(latest?'Retry unknown source amount':'Compare source invoice amount',()=>perform(async()=>{
            const raw=input.value.trim();
            if(!/^(0|[1-9][0-9]{0,18})$/.test(raw)||BigInt(raw)>1000000000000000000n)throw new Error('Provide an exact nonnegative integer of at most 10^18 minor units.');
            if(!window.confirm('Read the authorized live Stripe invoice amount and retain this immutable declaration? It is not booked revenue or cash settlement.'))return;
            const attempt=++serial;
            const prefix=JSON.stringify({...base,window_id:b.window_id,expected_report_sha256:value.latest_report.report_sha256,
              expected_reconciliation_sha256:statement.reconciliation_sha256,confirm_source_amount_read:true,confirm_gross_invoice_amount_not_booked_revenue:true});
            const document=prefix.slice(0,-1)+',"rows":[{"slot_id":'+JSON.stringify(b.slot_id)+',"declared_amount_paid_minor_units":'+raw+'}]}';
            await request('/v1/process-catalog/procurement/router-source-finance-check?'+new URLSearchParams({workflow_id:scope.workflow_id,revision:String(scope.revision)}),{document});
            if(valid(attempt))await loadDetail(value.monitor_id);
          })));
        }
        financeSection.appendChild(row);
      }
      output.appendChild(financeSection);
      output.appendChild(el('h6','Producer credential management'));
      for(const g of value.producer_grants){
        const row=el('div');row.appendChild(el('p',g.producer_alias+' · '+g.window_id+' / '+g.arm+' · '+(g.revoked?'revoked':g.expires_ms<=Date.now()?'expired':'active')));
        if(!g.revoked)row.appendChild(button('Revoke '+g.grant_id,()=>change('router-producer-revoke',{grant_id:g.grant_id},'Revoke this producer credential? Previously accepted evidence remains retained.')));
        if(!g.revoked&&g.expires_ms>Date.now())row.appendChild(button('Prepare assignment manifest for '+g.grant_id,()=>perform(async()=>{
          if(!window.confirm('Export the assigned opaque case and slot references for this producer?'))return;
          const attempt=++serial;
          const manifest=await call('router-producer-manifest',{...base,grant_id:g.grant_id});
          if(valid(attempt))row.appendChild(download(manifest,'owg-producer-assignment-'+g.grant_id));
        })));
        output.appendChild(row);
      }
      const name=el('input');name.maxLength=80;name.setAttribute('aria-label','Producer alias');
      const windowSelect=el('select');windowSelect.setAttribute('aria-label','Producer monitoring window');
      for(const w of value.latest_report.windows){const opt=el('option',w.window_id);opt.value=w.window_id;windowSelect.appendChild(opt);}
      const arm=el('select');arm.setAttribute('aria-label','Producer arm');
      for(const a of ['incumbent','challenger']){const opt=el('option',a);opt.value=a;arm.appendChild(opt);}
      const ttl=el('input');ttl.type='number';ttl.min='60';ttl.max='604800';ttl.step='1';ttl.value='3600';ttl.setAttribute('aria-label','Producer credential lifetime seconds');
      for(const [text,input] of [['Producer alias',name],['Window',windowSelect],['Arm',arm],['Credential lifetime seconds',ttl]]){const l=el('label',text+' ');l.appendChild(input);output.appendChild(l);}
      output.appendChild(button('Issue scoped producer credential',()=>perform(async()=>{
        const seconds=Number(ttl.value);
        if(!Number.isInteger(seconds)||seconds<60||seconds>604800)throw new Error('Choose a lifetime from 60 to 604800 seconds.');
        if(!window.confirm('Issue a write-only credential for this exact window and arm? It will be shown only once.'))return;
        const attempt=++serial;
        const grant=await call('router-producer-grant',{...base,producer_alias:name.value,window_id:windowSelect.value,arm:arm.value,ttl_seconds:seconds});
        if(!valid(attempt))return;
        // Never put this value in download state, storage, or a URL.
        output.replaceChildren(el('p','Credential issued. Copy it now; leaving this view discards the displayed secret.'));
        const input=el('input');input.type='password';input.readOnly=true;input.autocomplete='off';input.value=grant.producer_token;input.setAttribute('aria-label','One-time producer credential');
        output.append(input,button('Show or hide credential',()=>{input.type=input.type==='password'?'text':'password';}),button('Copy producer credential',()=>navigator.clipboard.writeText(input.value)),
          button('Dismiss credential and reload journal',()=>perform(()=>{input.value='';return loadDetail(value.monitor_id);})));
      })));
      output.appendChild(el('h6','Window review'));
      const windows=el('ul');for(const w of value.latest_report.windows)windows.appendChild(el('li',w.window_id+' · '+w.state+' · '+w.recorded_cases+'/'+w.scheduled_cases+' recorded'));output.appendChild(windows);
      output.appendChild(button('Remove retained journal',()=>perform(async()=>{
        if(!window.confirm('Permanently remove this local journal and its producer credentials? Existing backups and exports are not erased.'))return;
        const attempt=++serial;await call('router-journal-forget',base);
        if(valid(attempt))await loadList();
      })));
    };
    section.append(button(initialId?'Open journal '+initialId:'List retained journals',()=>perform(initialId?()=>loadDetail(initialId):loadList)),output);
    host.appendChild(section);

  }
  function installWorkforceExchange(host){
    const section=el('details');section.append(el('summary','Exchange minimized monitoring summaries across installations'),
      el('p','Explicit offline export or review. Use the same high-entropy correlation key at each source, and obtain packet pins separately from trusted operators. No automatic network transfer. Signed packets can be verified against separately obtained public keys.'));
    const alias=el('input');alias.setAttribute('aria-label','Installation alias');alias.maxLength=80;
    const secret=el('input');secret.type='password';secret.autocomplete='off';secret.maxLength=64;secret.setAttribute('aria-label','Shared 32-byte correlation key in hexadecimal');
    const aliasLabel=el('label','Installation alias ');aliasLabel.append(alias);
    const secretLabel=el('label','Shared correlation key (64 hex characters) ');secretLabel.append(secret);
    const file=el('input');file.type='file';file.accept='.json,application/json';file.setAttribute('aria-label','Pinned workforce exchange review bundle');
    const output=el('div');let generation=0;
    const download=(value,name)=>button('Download '+name,()=>{
      const url=URL.createObjectURL(new Blob([JSON.stringify(value,null,2)+'\n'],{type:'application/json'}));
      const link=el('a');link.href=url;link.download=name+'.json';link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
    });
    const signingMode=el('input');signingMode.type='checkbox';signingMode.checked=true;
    const signingLabel=el('label','Require signed export and review ');signingLabel.append(signingMode);
    const identity=button('Show installation public signing key',async()=>{
      if(!window.confirm('Create or read the local installation signing identity?'))return;
      const attempt=++generation;output.replaceChildren();
      try{
        const value=await request('/v1/process-catalog/procurement-workforce/exchange/identity',{document:JSON.stringify({confirmed:true})});
        if(attempt!==generation||!output.isConnected)return;
        output.append(el('p','Public key: '+value.public_key_hex),el('p','Fingerprint: '+value.public_key_sha256),download(value,'owg-workforce-public-identity'),el('p','Verify this fingerprint through a separate trusted channel. No private key is exported.'));
      }catch(error){if(attempt===generation)output.replaceChildren(el('p',error.message));}
    });
    const registered=el('input');registered.type='checkbox';registered.checked=true;
    const registeredLabel=el('label','Review against retained local trust registry ');registeredLabel.append(registered);
    const trustPanel=el('div');let trustRevision=null;
    const refreshTrust=async()=>{
      const value=await request('/v1/process-catalog/procurement-workforce/exchange/trust-status',{document:'{}'});
      if(!trustPanel.isConnected)return;
      trustRevision=value.revision;trustPanel.replaceChildren(el('p','Registry revision '+value.revision+' · '+value.entries.length+' enrolled or revoked identities'));
      const list=el('ul');for(const entry of value.entries){
        const item=el('li',entry.installation_alias+' · '+(entry.active?'active':'revoked')+' · namespace '+entry.correlation_namespace_sha256);
        item.append(el('p','Public key: '+entry.public_key_hex),el('p','Latest accepted packet: '+(entry.accepted_packet_sha256||'none')));list.appendChild(item);
      }trustPanel.appendChild(list);
      const ns=el('input');ns.setAttribute('aria-label','Trust correlation namespace');ns.maxLength=64;
      const name=el('input');name.setAttribute('aria-label','Trusted installation alias');name.maxLength=80;
      const key=el('input');key.setAttribute('aria-label','Separately verified public key');key.maxLength=64;
      const action=el('select');action.setAttribute('aria-label','Trust registry action');for(const v of ['enroll','rotate','revoke']){const opt=el('option',v);opt.value=v;action.appendChild(opt);}
      for(const [label,input] of [['Namespace',ns],['Installation alias',name],['Public key (ignored for revoke)',key],['Action',action]]){const l=el('label',label+' ');l.appendChild(input);trustPanel.appendChild(l);}
      trustPanel.appendChild(button('Apply trust registry change',async()=>{
        if(!window.confirm('Apply '+action.value+' for this exact alias and namespace? Verify key ownership separately.'))return;
        await request('/v1/process-catalog/procurement-workforce/exchange/trust-configure',{document:JSON.stringify({expected_revision:trustRevision,installation_alias:name.value,correlation_namespace_sha256:ns.value,action:action.value,public_key_hex:action.value==='revoke'?null:key.value,confirmed:true})});
        await refreshTrust();
      }));
    };
    const runExport=button('Create minimized exchange packet',async()=>{
      const attempt=++generation;output.replaceChildren();
      try{
        if(!window.confirm('Export minimized aggregate monitoring evidence with linkable correlation tags?'))return;
        if(!/^[a-f0-9]{64}$/.test(secret.value))throw new Error('Provide a randomly generated 32-byte key as lowercase hex.');
        const document=JSON.stringify({installation_alias:alias.value,correlation_key_hex:secret.value,confirmed:true});
        secret.value='';
        const signed=signingMode.checked;
        const result=await request('/v1/process-catalog/procurement-workforce/exchange/'+(signed?'signed-export':'export'),{document});
        if(attempt!==generation||!output.isConnected)return;
        const envelope=signed?result.signed_packet:{expected_packet_sha256:result.packet_sha256,packet:result.packet};
        output.append(el('p',envelope.packet.rows.length+' minimized journal rows · '+envelope.packet.unreadable_journals+' unreadable'),
          el('p','Packet SHA-256: '+envelope.expected_packet_sha256),
          el('p','Correlation namespace: '+envelope.packet.correlation_namespace_sha256),
          download(envelope,signed?'owg-workforce-signed-exchange-packet':'owg-workforce-exchange-packet'));
        if(signed)output.append(el('p','Signing public key fingerprint: '+result.public_key_sha256),el('p','Distribute the public key fingerprint separately; do not treat a packet as its own trust anchor.'));
      }catch(error){if(attempt===generation)output.replaceChildren(el('p',error.message));}
    });
    const renderReview=(target,result)=>{
        target.append(el('h4','Multi-installation review'),el('p',result.installations.length+' declared installations · '+result.included_journals+' included journals · '+result.excluded_journals+' excluded · '+result.unreadable_journals+' unreadable'),
          el('p',result.totals_may_be_incomplete?'Totals may be incomplete.':'No exclusions identified in the supplied packets; completeness is not independently verified.'));
        target.appendChild(el('p',result.all_packet_signatures_verified_against_operator_pins?'All signatures verified against explicit operator-pinned keys.':'Unsigned content-digest review only.'));
        for(const pin of result.trusted_key_fingerprints||[])target.appendChild(el('p',pin.installation_alias+' · key fingerprint '+pin.public_key_sha256));
        if(result.local_monotonic_packet_pins_checked)target.appendChild(el('p','Registry revision '+result.registry_revision+' · '+result.accepted_new_packets+' new packets · '+result.exact_repeated_packets+' exact repeats'));
        const money=(v,c)=>{
          if(v==null)return 'unbounded';
          const n=BigInt(v.numerator),d=BigInt(v.denominator),r=(2n*n+d)/(2n*d);
          return String(r/1000000n)+'.'+String(r%1000000n).padStart(6,'0')+' '+c+' (rounded)';
        };
        for(const g of result.currency_totals){
          const sub=el('section');sub.append(el('h5',g.currency),el('p',g.recorded_cases+' recorded / '+g.started_cases+' started / '+g.scheduled_cases+' scheduled'));
          for(const [name,a] of Object.entries(g.arms))sub.appendChild(el('p',name+': '+a.recorded+'/'+a.cases+' recorded · declared variable cost '+money(a.variable_cost.lower_microunits,g.currency)+' to '+money(a.variable_cost.upper_microunits,g.currency)));
          target.appendChild(sub);
        }
        const list=el('ul');for(const r of result.journals)list.appendChild(el('li',r.installation_alias+' · '+r.journal_tag.slice(0,12)+' · '+(r.rollback_review?'rollback review · ':r.attention?'attention · ':'')+(r.included_in_totals?'included':r.exclusion_reasons.join(', '))));
        target.append(el('h5','Incident and overlap queue'),list,download(result,'owg-workforce-exchange-review'),
          el('p','Source identity, actual business outcomes and financial benefits remain unverified. No deployment or spending authorization.'));
    };
    const inboxSection=el('details');inboxSection.append(el('summary','Retained signed installation inbox'),
      el('p','Admit signed packets individually from an approved transfer channel. Review requires fresh verified snapshots from every active site in this namespace. No automatic remote transport.'));
    const inboxNs=el('input');inboxNs.maxLength=64;inboxNs.setAttribute('aria-label','Inbox correlation namespace');
    const age=el('input');age.type='number';age.min='1';age.max='8784';age.step='1';age.value='24';age.setAttribute('aria-label','Maximum packet age in hours');
    const inboxFile=el('input');inboxFile.type='file';inboxFile.accept='.json,application/json';inboxFile.setAttribute('aria-label','Signed installation packet');
    const inboxOutput=el('div');inboxOutput.setAttribute('aria-live','polite');let inboxState=null,inboxBusy=false;
    const inboxScope=()=>{
      const hours=Number(age.value);
      if(!/^[a-f0-9]{64}$/.test(inboxNs.value)||!Number.isInteger(hours)||hours<1||hours>8784)throw new Error('Enter a namespace digest and maximum age of 1–8784 hours.');
      return {correlation_namespace_sha256:inboxNs.value,maximum_packet_age_ms:hours*3600000};
    };
    const inboxCall=(action,document)=>request('/v1/process-catalog/procurement-workforce/exchange/'+action,{document});
    const inboxPerform=async(fn)=>{
      if(inboxBusy)return;inboxBusy=true;
      try{await fn();}catch(error){inboxState=null;inboxOutput.replaceChildren(el('p','Inbox action failed: '+error.message+' · reload status before retrying.'));}
      finally{inboxBusy=false;}
    };
    const drawInbox=value=>{
      inboxState=value;inboxOutput.replaceChildren(el('p','Registry revision '+value.registry_revision+' · inbox revision '+value.inbox_revision),
        el('p',value.ready_for_complete_review?'Every active site has a fresh verified packet.':'Complete review blocked: missing, stale, changed-key or superseded packets.'),
        el('p','Active installations: '+value.active_installations));
      const list=el('ul');for(const entry of value.entries)list.appendChild(el('li',entry.installation_alias+' · '+entry.status+(entry.exported_at_ms!==null?' · '+new Date(entry.exported_at_ms).toISOString():'')+(entry.packet_sha256?' · '+entry.packet_sha256:'')));inboxOutput.appendChild(list);
      const incidents=value.retained_rollback_signals||[];
      inboxOutput.appendChild(el('h5','Retained rollback review signals: '+incidents.length));
      const retained=el('ul');for(const item of incidents)retained.appendChild(el('li',item.installation_alias+' · '+item.journal_tag.slice(0,12)+' · last reported '+new Date(item.last_exported_ms).toISOString()));
      inboxOutput.append(retained,download(value,'owg-workforce-inbox-status'));
      if(value.incident_history_retirement_available)inboxOutput.appendChild(button('Retire inactive namespace incident history',()=>inboxPerform(async()=>{
        const scope=pinnedScope();delete scope.maximum_packet_age_ms;
        if(!window.confirm('Confirm you exported and reviewed this exact incident history, and want to remove its local retained signals. This does not erase backups or change accepted trust watermarks.'))return;
        await inboxCall('inbox-retire',JSON.stringify({...scope,expected_incident_history_sha256:value.incident_history_sha256,confirm_exported_history:true}));
        await loadInbox();
      })));
    };
    const loadInbox=async()=>{
      const scope=inboxScope();const value=await inboxCall('inbox-status',JSON.stringify(scope));
      if(inboxOutput.isConnected&&JSON.stringify(scope)===JSON.stringify(inboxScope()))drawInbox(value);
    };
    const pinnedScope=()=>{
      const scope=inboxScope();
      if(!inboxState||inboxState.correlation_namespace_sha256!==scope.correlation_namespace_sha256||inboxState.maximum_packet_age_ms!==scope.maximum_packet_age_ms)throw new Error('Load current inbox status first.');
      return {...scope,expected_revision:inboxState.registry_revision,expected_inbox_revision:inboxState.inbox_revision,confirmed:true};
    };
    const admit=button('Admit signed installation packet',()=>inboxPerform(async()=>{
      const scope=pinnedScope();const f=inboxFile.files?.[0];
      if(!f||f.size>8*1024*1024)throw new Error('Choose a signed packet JSON file of at most 8 MiB.');
      if(!window.confirm('Retain this minimized signed packet locally? The registered public key and monotonic packet checks must pass.'))return;
      const prefix=JSON.stringify(scope);
      const value=await inboxCall('inbox-admit',prefix.slice(0,-1)+',"signed_packet":'+await f.text()+'}');
      if(inboxOutput.isConnected&&inboxScope().correlation_namespace_sha256===scope.correlation_namespace_sha256){drawInbox(value);inboxFile.value='';}
    }));
    const reviewInbox=button('Review complete retained cohort',()=>inboxPerform(async()=>{
      const scope=pinnedScope();
      if(!inboxState.ready_for_complete_review)throw new Error('Every active installation must have an available packet.');
      if(!window.confirm('Review all active retained installation packets and advance accepted registry pins?'))return;
      const result=await inboxCall('inbox-review',JSON.stringify(scope));
      if(!inboxOutput.isConnected||inboxScope().correlation_namespace_sha256!==scope.correlation_namespace_sha256)return;
      await loadInbox();renderReview(inboxOutput,result);
    }));
    const exportDossier=button('Export independently verifiable signed audit dossier',()=>inboxPerform(async()=>{
      const scope=pinnedScope();
      if(!inboxState.ready_for_complete_review)throw new Error('Every active installation must have an available packet.');
      if(!window.confirm('Export all current signed minimized packets and their reproducible report? Opaque tags are linkable within this namespace. Transfer only through an approved channel; separately communicate the dossier digest and trusted keys. Historical rollback signals require a separate inbox status export.'))return;
      const result=await inboxCall('inbox-dossier',JSON.stringify(scope));
      if(!inboxOutput.isConnected||JSON.stringify(scope)!==JSON.stringify(pinnedScope()))return;
      inboxOutput.append(el('h5','Historical signed audit dossier'),
        el('p','Dossier SHA-256: '+result.dossier_sha256),
        el('p','This does not advance accepted registry pins or establish current authorization. Use separately obtained trust keys and digest to recompute the report offline.'),
        button('Download signed audit dossier',()=>{
          const url=URL.createObjectURL(new Blob([JSON.stringify(result)],{type:'application/json'}));
          const link=el('a');link.href=url;link.download='owg-workforce-audit-dossier.json';link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
        }));
    }));
    const forgetInbox=button('Remove retained packets in namespace',()=>inboxPerform(async()=>{
      const scope=pinnedScope();delete scope.maximum_packet_age_ms;
      if(!window.confirm('Remove this namespace’s retained packet contents? Accepted registry watermarks and minimized rollback signals remain. Backups and exports are not erased.'))return;
      await inboxCall('inbox-forget',JSON.stringify(scope));await loadInbox();
    }));
    for(const [label,input] of [['Correlation namespace',inboxNs],['Maximum age in hours',age]]){const l=el('label',label+' ');l.appendChild(input);inboxSection.appendChild(l);}
    for(const input of [inboxNs,age])input.addEventListener('change',()=>{inboxState=null;inboxOutput.replaceChildren();});
    inboxSection.append(button('Load inbox status',()=>inboxPerform(loadInbox)),inboxFile,admit,reviewInbox,exportDossier,forgetInbox,inboxOutput);
    const auditSection=el('details');auditSection.append(el('summary','Independently verify historical workforce audit evidence'),
      el('p','Review on this local installation only, without enrolling keys or advancing registry watermarks. Obtain the expected digest and public-key trust file or timeline manifest through a separately trusted administrative channel. Never derive trust from the submitted dossier.'));
    const auditMax=8*1024*1024;
    const auditMode=el('select');auditMode.setAttribute('aria-label','Historical audit operation');
    for(const [v,label] of [['verify','Verify one signed dossier'],['timeline','Review an ordered historical timeline']]){
      const opt=el('option',label);opt.value=v;auditMode.appendChild(opt);
    }
    const auditDigest=el('input');auditDigest.type='text';auditDigest.maxLength=64;
    auditDigest.setAttribute('aria-label','Independently obtained audit digest');auditDigest.autocomplete='off';
    const makeFile=label=>{const input=el('input');input.type='file';input.accept='.json,application/json';input.setAttribute('aria-label',label);return input;};
    const auditTrust=makeFile('Independent audit trust file or timeline manifest');
    const auditInputs=el('div'),auditOutput=el('div');auditOutput.setAttribute('aria-live','polite');
    const auditLabel=(label,input)=>{const l=el('label',label+' ');l.appendChild(input);return l;};
    let auditGeneration=0,auditFiles=[];
    const invalidateAudit=()=>{auditGeneration++;auditOutput.replaceChildren();};
    const drawAuditFiles=()=>{
      auditInputs.replaceChildren();
      auditFiles.forEach((input,i)=>{
        input.setAttribute('aria-label','Historical dossier '+(i+1));
        auditInputs.appendChild(auditLabel('Dossier '+(i+1),input));
      });
      if(auditMode.value==='timeline'){
        const add=button('Add next dossier',()=>{
          if(auditFiles.length>=12)return;
          invalidateAudit();const input=makeFile('Historical dossier');
          input.addEventListener('change',invalidateAudit);auditFiles.push(input);drawAuditFiles();
        });
        add.disabled=auditFiles.length>=12;
        const remove=button('Remove last dossier',()=>{
          if(auditFiles.length<=2)return;
          invalidateAudit();auditFiles.pop();drawAuditFiles();
        });
        remove.disabled=auditFiles.length<=2;
        auditInputs.append(add,remove,el('p','Enter dossiers in the exact order of the independently pinned manifest, oldest first. Two to twelve dossiers supported.'));
      }
    };
    const resetAuditFiles=()=>{
      invalidateAudit();auditTrust.value='';auditDigest.value='';
      auditFiles=Array.from({length:auditMode.value==='timeline'?2:1},()=>{
        const input=makeFile('Historical dossier');input.addEventListener('change',invalidateAudit);return input;
      });drawAuditFiles();
    };
    const auditRead=async file=>{
      const raw=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());
      // Check syntax only. Preserve original text and numeric precision;
      // duplicate keys and canonical values are checked on the server.
      const parsed=JSON.parse(raw);
      if(!parsed||Array.isArray(parsed)||typeof parsed!=='object')throw new Error('Each audit file must be a JSON object.');
      return raw;
    };
    const renderAuditTimeline=(target,value)=>{
      const result=value.timeline;
      target.append(el('h4','Independently recomputed historical timeline'),
        el('p',result.snapshots.length+' supplied snapshots · '+result.journals.length+' distinct opaque journal identities · '+result.unique_journals_with_observed_rollback_referrals+' with observed rollback referrals'),
        el('p','Missing snapshots or a later clean report do not establish incident clearance. Key changes are separately pinned declarations, not verified rotation authority. No financial or deployment authorization.'),
        el('p','Timeline SHA-256: '+result.timeline_sha256));
      for(const s of result.snapshots){
        const item=el('details');item.append(el('summary','Snapshot '+s.snapshot+' · '+new Date(s.reviewed_as_of_ms).toISOString()+' · '+s.included_journals+' included / '+s.excluded_journals+' excluded'),
          el('p','Dossier: '+s.dossier_sha256),el('p','Report: '+s.report_sha256),
          el('p','Supplied sites: '+s.active_supplied_aliases.join(', ')),
          el('p','Added: '+(s.aliases_added_since_previous.join(', ')||'none')+' · absent: '+(s.aliases_absent_since_previous.join(', ')||'none')),
          el('p',s.unreadable_journals+' unreadable journals · '+s.journals_absent_since_previous+' journals absent since preceding snapshot'),
          el('p','Maximum packet age: '+s.maximum_packet_age_ms+' ms'+(s.packet_age_policy_changed?' (changed)':'')));
        for(const k of s.declared_key_changes)item.appendChild(el('p','Declared key change: '+k.installation_alias+' · '+k.previous_key_sha256+' → '+k.current_key_sha256));
        target.appendChild(item);
      }
      const filter=el('select');filter.setAttribute('aria-label','Historical journal review filter');
      for(const [v,label] of [['attention','Attention (rollback, source warning, regression, cohort change or exclusion)'],['all','All journals'],['rollback','Observed rollback referrals'],['source','Source attention flags'],['regression','Cutoff regressions'],['cohort','Changed or unavailable cohorts'],['excluded','Excluded in any snapshot'],['absent','Absent in latest snapshot']]){
        const opt=el('option',label);opt.value=v;filter.appendChild(opt);
      }
      const search=el('input');search.type='search';search.maxLength=80;search.setAttribute('aria-label','Search historical installation or journal tag');
      const list=el('div');list.setAttribute('aria-live','polite');let page=0;
      const isAttention=r=>r.historical_rollback_referral_observed||r.source_attention_snapshots.length||r.cutoff_regression_snapshots.length||r.changed_cohort_snapshots.length||r.excluded_snapshots.length;
      const draw=()=>{
        const q=search.value.trim().toLowerCase();
        const match=r=>({all:true,attention:isAttention(r),rollback:r.historical_rollback_referral_observed,
          source:r.source_attention_snapshots.length>0,regression:r.cutoff_regression_snapshots.length>0,cohort:r.changed_cohort_snapshots.length>0,
          excluded:r.excluded_snapshots.length>0,absent:!r.present_in_latest_snapshot}[filter.value]);
        const rows=result.journals.filter(r=>match(r)&&(!q||r.installation_alias.toLowerCase().includes(q)||r.journal_tag.includes(q)));
        const per=40;const pages=Math.max(1,Math.ceil(rows.length/per));page=Math.min(page,pages-1);
        list.replaceChildren(el('p',rows.length+' matching journals · page '+(page+1)+' of '+pages));
        for(const r of rows.slice(page*per,(page+1)*per)){
          const item=el('details');item.append(el('summary',r.installation_alias+' · '+r.journal_tag.slice(0,12)+' · '+(r.historical_rollback_referral_observed?'rollback referral observed':isAttention(r)?'review attention':'no supplied warning')+(r.present_in_latest_snapshot?'':' · absent in latest')),
            el('p','Journal tag: '+r.journal_tag),
            el('p','First snapshot '+r.first_snapshot+' · last '+r.last_snapshot+' · observed '+r.observed_snapshots+' times'),
            el('p','Rollback referral snapshots: '+(r.rollback_referral_snapshots.join(', ')||'none')),
            el('p','Source attention snapshots: '+(r.source_attention_snapshots.join(', ')||'none')),
            el('p','Cutoff regression snapshots: '+(r.cutoff_regression_snapshots.join(', ')||'none')),
            el('p','Changed/unavailable cohort snapshots: '+(r.changed_cohort_snapshots.join(', ')||'none')),
            el('p','Excluded snapshots: '+(r.excluded_snapshots.join(', ')||'none')),
            el('p','Latest recorded cutoff: '+r.latest_cutoff_ms+' · historical maximum: '+r.maximum_cutoff_ms));
          list.appendChild(item);
        }
        const prev=button('Previous journal page',()=>{if(page>0){page--;draw();}});
        const next=button('Next journal page',()=>{if(page+1<pages){page++;draw();}});
        prev.disabled=page===0;next.disabled=page+1===pages;list.append(prev,next);
      };
      for(const input of [filter,search])input.addEventListener(input===filter?'change':'input',()=>{page=0;draw();});
      target.append(el('h5','Historical journal review queue'),auditLabel('Filter',filter),auditLabel('Search',search),list,download(value,'owg-workforce-verified-audit-timeline'));draw();
    };
    const renderAuditTriage=(target,value,document,attempt)=>{
      const work=value.worklist;
      if(!work)return;
      const panel=el('details');panel.append(el('summary','Prioritized audit findings and follow-up assignments'),
        el('p',work.finding_count+' findings · exact worklist '+work.worklist_sha256),
        el('p','Assign investigation, escalation or evidence requests. A receipt records declared referrals only; it does not create tickets, verify owners or clear incidents. Unselected findings remain visible.'));
      const reviewer=el('input');reviewer.maxLength=80;reviewer.setAttribute('aria-label','Declared audit reviewer alias');
      const kind=el('select');kind.setAttribute('aria-label','Audit finding kind');
      for(const v of ['all',...Object.keys(work.counts_by_kind)]){const opt=el('option',v.replaceAll('_',' '));opt.value=v;kind.appendChild(opt);}
      const search=el('input');search.type='search';search.maxLength=80;search.setAttribute('aria-label','Search audit findings');
      const picks=new Map(),list=el('div'),selection=el('div'),receipt=el('div');receipt.setAttribute('aria-live','polite');
      let page=0,serial=0;
      const aliasValid=v=>/^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$/.test(v);
      const clearReceipt=()=>{serial++;receipt.replaceChildren();};
      const count=()=>selection.replaceChildren(el('p',picks.size+' selected of '+work.finding_count+' · '+(work.finding_count-picks.size)+' not selected'));
      const draw=()=>{
        const q=search.value.trim().toLowerCase();
        const matches=work.findings.filter(r=>(kind.value==='all'||r.kind===kind.value)&&(!q||r.finding_id.includes(q)||String(r.scope.installation_alias||'').toLowerCase().includes(q)||String(r.scope.journal_tag||'').includes(q)));
        const per=25,pages=Math.max(1,Math.ceil(matches.length/per));page=Math.min(page,pages-1);
        list.replaceChildren(el('p',matches.length+' matching findings · page '+(page+1)+' of '+pages));
        for(const row of matches.slice(page*per,(page+1)*per)){
          const item=el('fieldset');item.append(el('legend',row.kind.replaceAll('_',' ')+' · priority '+row.priority));
          const id=el('p',row.finding_id);id.style.overflowWrap='anywhere';
          item.append(id,el('p','Scope: '+Object.values(row.scope).join(' · ')),
            el('p','Evidence snapshots: '+row.evidence.snapshots.map(s=>s.snapshot).join(', ')));
          const chosen=picks.get(row.finding_id);
          const select=el('input');select.type='checkbox';select.checked=!!chosen;
          select.setAttribute('aria-label','Select finding '+row.finding_id);
          const action=el('select');action.setAttribute('aria-label','Disposition '+row.finding_id);
          for(const v of ['investigate','escalate','request_evidence',...(row.priority===0?[]:['acknowledge'])]){
            const opt=el('option',v.replaceAll('_',' '));opt.value=v;action.appendChild(opt);
          }
          action.value=chosen?.disposition||'investigate';
          const owner=el('input');owner.maxLength=80;owner.value=chosen?.owner_alias||'';owner.setAttribute('aria-label','Follow-up owner '+row.finding_id);
          const ref=el('input');ref.maxLength=80;ref.value=chosen?.external_reference||'';ref.setAttribute('aria-label','External reference '+row.finding_id);
          const sync=()=>{
            clearReceipt();
            if(select.checked){
              if(!picks.has(row.finding_id)&&picks.size>=200){select.checked=false;receipt.replaceChildren(el('p','Maximum 200 findings per receipt.'));return;}
              picks.set(row.finding_id,{finding_id:row.finding_id,expected_finding_sha256:row.finding_sha256,
                disposition:action.value,owner_alias:owner.value||null,external_reference:ref.value||null});
            }else picks.delete(row.finding_id);
            count();
          };
          select.addEventListener('change',sync);action.addEventListener('change',sync);
          for(const input of [owner,ref])input.addEventListener('input',sync);
          item.append(auditLabel('Select for receipt',select),auditLabel('Disposition',action),
            auditLabel('Declared owner (required for follow-up)',owner),auditLabel('Optional opaque external reference',ref));
          list.appendChild(item);
        }
        const prev=button('Previous finding page',()=>{if(page>0){page--;draw();}});
        const next=button('Next finding page',()=>{if(page+1<pages){page++;draw();}});
        prev.disabled=page===0;next.disabled=page+1===pages;list.append(prev,next);
      };
      for(const input of [kind,search])input.addEventListener(input===kind?'change':'input',()=>{page=0;draw();});
      reviewer.addEventListener('input',clearReceipt);
      const submit=button('Record selected audit follow-up referrals',async()=>{
        const version=++serial;receipt.replaceChildren();
        try{
          if(!aliasValid(reviewer.value)||!picks.size)throw new Error('Provide a reviewer alias and select at least one finding.');
          const selections=[...picks.values()];
          for(const p of selections){
            if((p.disposition!=='acknowledge'&&!p.owner_alias)||(p.owner_alias&&!aliasValid(p.owner_alias))||(p.external_reference&&!aliasValid(p.external_reference)))throw new Error('Use valid opaque aliases and references; follow-up requires an owner.');
          }
          if(!window.confirm('Record only the selected evidence-pinned referrals? No incident clearance or external action is authorized.'))return;
          const decision={expected_worklist_sha256:work.worklist_sha256,reviewer_alias:reviewer.value,confirmed:true,selections};
          const payload=document.slice(0,-1)+',"decision":'+JSON.stringify(decision)+'}';
          if(new TextEncoder().encode(payload).length>auditMax)throw new Error('Combined evidence and selections exceed the browser limit; use the offline CLI.');
          const result=await inboxCall('audit-triage',payload);
          if(version!==serial||attempt!==auditGeneration||!receipt.isConnected)return;
          receipt.append(el('h5','Evidence-pinned follow-up receipt'),
            el('p',result.selected_count+' declared referrals · '+result.unselected_count+' unselected findings · '+result.unselected_rollback_referrals+' unselected rollback referrals'),
            el('p','Receipt SHA-256: '+result.triage_sha256),
            el('p','No external tickets created and no incident clearance established.'),
            download(result,'owg-workforce-audit-triage'));
        }catch(error){if(version===serial&&attempt===auditGeneration&&receipt.isConnected)receipt.replaceChildren(el('p','Follow-up refused: '+error.message));}
      });
      panel.append(auditLabel('Declared reviewer',reviewer),auditLabel('Finding kind',kind),auditLabel('Search findings',search),
        selection,list,button('Clear selected findings',()=>{picks.clear();clearReceipt();count();draw();}),
        submit,receipt,download(work,'owg-workforce-audit-findings'));
      count();draw();target.appendChild(panel);
    };
    const renderAuditReconciliation=(target,document,attempt)=>{
      const panel=el('details');panel.append(el('summary','Reconcile follow-up receipts from multiple reviewers'),
        el('p','Supply each exported receipt and its separately communicated digest. Conflicting declarations remain unresolved; matching declarations do not establish reviewer independence or work completion.'));
      const inputs=el('div'),resultHost=el('div');resultHost.setAttribute('aria-live','polite');
      let entries=[],serial=0;
      const invalidate=()=>{serial++;resultHost.replaceChildren();};
      const makeEntry=()=>{
        const file=makeFile('Follow-up receipt');
        const pin=el('input');pin.type='text';pin.maxLength=64;pin.autocomplete='off';
        file.addEventListener('change',invalidate);pin.addEventListener('input',invalidate);
        return {file,pin};
      };
      const drawInputs=()=>{
        inputs.replaceChildren();
        entries.forEach(({file,pin},i)=>{
          file.setAttribute('aria-label','Reconciliation receipt '+(i+1));
          pin.setAttribute('aria-label','Independent receipt digest '+(i+1));
          inputs.append(auditLabel('Receipt '+(i+1),file),auditLabel('Independent receipt digest '+(i+1),pin));
        });
        const add=button('Add receipt',()=>{if(entries.length<40){invalidate();entries.push(makeEntry());drawInputs();}});
        const remove=button('Remove last receipt',()=>{if(entries.length>1){invalidate();entries.pop();drawInputs();}});
        add.disabled=entries.length>=40;remove.disabled=entries.length<=1;
        inputs.append(add,remove);
      };
      const show=value=>{
        resultHost.append(el('h5','Recomputed audit receipt reconciliation'),
          el('p',value.receipt_count+' receipts · '+value.finding_count+' findings'),
          el('p',value.counts_by_status.unaddressed+' unaddressed · '+value.counts_by_status.one_declaration+' single declarations · '+value.counts_by_status.matching_declarations+' matching · '+value.counts_by_status.conflicting_declarations+' conflicting'),
          el('p',value.unaddressed_rollback_referrals+' unaddressed rollback referrals · '+value.conflicting_rollback_referrals+' conflicting rollback referrals'),
          el('p','Reconciliation SHA-256: '+value.reconciliation_sha256),
          el('p','No conflict resolved, incident cleared or external assignment created.'));
        for(const aliases of value.casefold_reviewer_alias_variants)resultHost.appendChild(el('p','Reviewer alias spelling variants: '+aliases.join(', ')));
        const filter=el('select');filter.setAttribute('aria-label','Receipt reconciliation status');
        for(const [v,label] of [['attention','Conflicting or unaddressed'],['all','All findings'],['conflicting_declarations','Conflicting declarations'],['unaddressed','Unaddressed'],['matching_declarations','Matching declarations'],['one_declaration','Single declaration']]){
          const opt=el('option',label);opt.value=v;filter.appendChild(opt);
        }
        const query=el('input');query.type='search';query.setAttribute('aria-label','Search reconciled findings');query.maxLength=80;
        const list=el('div');let page=0;
        const draw=()=>{
          const q=query.value.trim().toLowerCase();
          const rows=value.findings.filter(r=>(filter.value==='all'||(filter.value==='attention'&&['unaddressed','conflicting_declarations'].includes(r.status))||r.status===filter.value)&&(!q||r.finding_id.includes(q)||String(r.scope.installation_alias||'').toLowerCase().includes(q)||String(r.scope.journal_tag||'').includes(q)));
          const per=25,pages=Math.max(1,Math.ceil(rows.length/per));page=Math.min(page,pages-1);
          list.replaceChildren(el('p',rows.length+' matching reconciliation findings · page '+(page+1)+' of '+pages));
          for(const row of rows.slice(page*per,(page+1)*per)){
            const item=el('details');item.append(el('summary',row.kind.replaceAll('_',' ')+' · '+row.status.replaceAll('_',' ')),
              el('p','Scope: '+Object.values(row.scope).join(' · ')),
              el('p','Finding: '+row.finding_id),
              el('p','Conflicting fields: '+(row.conflict_dimensions.join(', ')||'none')),
              el('p',row.declared_reviewer_alias_count+' distinct case-folded declared reviewer aliases'+(row.same_reviewer_conflict?' · same-alias conflict':'')));
            for(const d of row.declarations)item.appendChild(el('p',d.declared_reviewer_alias+' · '+d.disposition+' · owner '+(d.owner_alias||'none')+' · reference '+(d.external_reference||'none')+' · receipt '+d.triage_sha256));
            list.appendChild(item);
          }
          const prev=button('Previous reconciliation page',()=>{if(page>0){page--;draw();}});
          const next=button('Next reconciliation page',()=>{if(page+1<pages){page++;draw();}});
          prev.disabled=page===0;next.disabled=page+1===pages;list.append(prev,next);
        };
        filter.addEventListener('change',()=>{page=0;draw();});query.addEventListener('input',()=>{page=0;draw();});
        resultHost.append(auditLabel('Status',filter),auditLabel('Search',query),list,download(value,'owg-workforce-audit-reconciliation'));draw();
      };
      const submit=button('Recompute and reconcile selected receipts',async()=>{
        const version=++serial;resultHost.replaceChildren();
        try{
          const picked=entries.map(e=>({file:e.file.files?.[0],pin:e.pin.value}));
          if(picked.some(e=>!e.file||!/^[a-f0-9]{64}$/.test(e.pin)))throw new Error('Select every receipt and enter its separately obtained digest.');
          if(new Set(picked.map(e=>e.pin)).size!==picked.length)throw new Error('Duplicate receipt digest.');
          if(new TextEncoder().encode(document).length+picked.reduce((n,e)=>n+e.file.size,0)>auditMax)throw new Error('Combined evidence and receipts exceed the browser limit; use the offline CLI.');
          if(!window.confirm('Recompute the original historical evidence and every selected receipt? No declarations will be applied to external systems.'))return;
          const raw=[];
          for(const e of picked)raw.push('{"expected_triage_sha256":'+JSON.stringify(e.pin)+',"receipt":'+await auditRead(e.file)+'}');
          if(version!==serial||attempt!==auditGeneration||!resultHost.isConnected)return;
          const payload=document.slice(0,-1)+',"receipt_set":{"confirmed":true,"receipts":['+raw.join(',')+']}}';
          if(new TextEncoder().encode(payload).length>auditMax)throw new Error('Combined evidence and receipts exceed the browser limit.');
          const value=await inboxCall('audit-reconcile',payload);
          if(version!==serial||attempt!==auditGeneration||!resultHost.isConnected)return;
          show(value);
        }catch(error){if(version===serial&&attempt===auditGeneration&&resultHost.isConnected)resultHost.replaceChildren(el('p','Reconciliation refused: '+error.message));}
      });
      entries=[makeEntry()];drawInputs();
      panel.append(inputs,submit,resultHost);target.appendChild(panel);
    };
    const remediationSection=el('details');remediationSection.append(el('summary','Local audit remediation registers'),
      el('p','Opt-in persistent tracking of minimized findings and declared progress. Historical rollback flags are never cleared. Original archives and independent pins remain separate.'));
    const remediationOutput=el('div');remediationOutput.setAttribute('aria-live','polite');
    let remediationGeneration=0;
    const remediationCall=(action,body)=>inboxCall('remediation-'+action,JSON.stringify(body));
    const showRemediation=value=>{
      const attempt=++remediationGeneration;remediationOutput.replaceChildren(
        el('h5','Retained audit remediation register'),el('p','Worklist: '+value.worklist_sha256),
        el('p','Revision '+value.revision+' · history '+value.history_sha256),
        el('p',value.finding_count+' findings · '+value.rollback_referrals_retained+' historical rollback referrals retained'),
        el('p',Object.entries(value.counts_by_state).map(([k,v])=>k.replaceAll('_',' ')+': '+v).join(' · ')),
        el('p','Reported follow-up is not verified completion or incident clearance.'));
      if(value.lineage)remediationOutput.appendChild(el('p','Successor of '+value.lineage.previous_worklist_sha256+' · prior revision '+value.lineage.previous_revision+' · '+value.lineage.carried_owner_finding_ids.length+' carried owner assignments'));
      const reviewer=el('input');reviewer.maxLength=80;reviewer.setAttribute('aria-label','Remediation reviewer alias');
      const filter=el('select');filter.setAttribute('aria-label','Remediation finding state');
      for(const v of ['all',...Object.keys(value.counts_by_state)]){const opt=el('option',v.replaceAll('_',' '));opt.value=v;filter.appendChild(opt);}
      const query=el('input');query.type='search';query.maxLength=80;query.setAttribute('aria-label','Search remediation findings');
      const rows=el('div'),message=el('div');message.setAttribute('aria-live','polite');let page=0,busy=false;
      const validAlias=v=>/^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$/.test(v);
      const transitions={unassigned:['assigned'],assigned:['investigating','awaiting_evidence','assigned'],
        investigating:['awaiting_evidence','follow_up_reported','assigned'],awaiting_evidence:['investigating','assigned'],
        follow_up_reported:['investigating','assigned']};
      const pins={worklist_sha256:value.worklist_sha256,expected_revision:value.revision,expected_history_sha256:value.history_sha256};
      const ticketPanel=el('details');ticketPanel.append(el('summary','Read-only Jira ticket synchronization'),
        el('p','Bind an exact locally observed Jira issue reference to an assigned finding. Existing Jira tenant/OAuth opt-in is required for reads. Ticket state does not establish work completion or clear findings.'));
      const ticketOutput=el('div');ticketOutput.setAttribute('aria-live','polite');let ticketView=null,ticketSerial=0,ticketBusy=false;
      const drawTickets=ledger=>{
        ticketView=ledger;ticketOutput.replaceChildren(el('p',ledger.bindings.length+' retained Jira mappings · '+ledger.events.length+' ticket events'),
          el('p','Ticket history: '+ledger.ticket_history_sha256));
        const select=el('select');select.setAttribute('aria-label','Ticket synchronization finding');
        const available=value.findings.filter(r=>r.state!=='unassigned');
        for(const r of available){const option=el('option',r.kind.replaceAll('_',' ')+' · '+r.finding_id.slice(0,12));option.value=r.finding_id;select.appendChild(option);}
        const ref=el('input');ref.maxLength=38;ref.setAttribute('aria-label','Observed Jira opaque record reference');
        const detail=el('div');
        const show=()=>{
          detail.replaceChildren();const bound=ledger.bindings.find(r=>r.finding_id===select.value);
          if(bound){
            detail.append(el('p','Bound record: '+bound.resource_ref),el('p',bound.latest_check?
              'Last source state: '+bound.latest_check.source_state+' · resolution reported: '+bound.latest_check.resolution_reported+' · '+bound.latest_check.reason+(bound.check_matches_current_register?'':' · prior register revision'):'No source read yet.'));
          }
          ref.disabled=!!bound;ref.value=bound?.resource_ref||'';
        };
        select.addEventListener('change',show);
        const run=async action=>{
          if(ticketBusy||attempt!==remediationGeneration)return;
          try{
            const row=available.find(r=>r.finding_id===select.value);
            if(!row)throw new Error('Assign a finding first.');
            if(action==='bind'&&!/^owg:r:[0-9a-f]{32}$/.test(ref.value))throw new Error('Use an exact opaque reference from local observed evidence, not a Jira URL or issue key.');
            if(!window.confirm(action==='bind'?'Retain this exact declared Jira mapping locally?':'Read this exact observed Jira issue using the existing opt-in connector and retain minimized state?'))return;
            ticketBusy=true;
            const body={...pins,expected_ticket_revision:ledger.ticket_revision,expected_ticket_history_sha256:ledger.ticket_history_sha256,
              finding_id:row.finding_id,expected_finding_sha256:row.finding_sha256};
            const next=await remediationCall('ticket-'+action,action==='bind'?{...body,resource_ref:ref.value,confirm_operator_mapping:true,confirm_local_retention:true}:{...body,confirm_source_read:true});
            if(attempt===remediationGeneration&&ticketOutput.isConnected)drawTickets(next);
          }catch(e){if(attempt===remediationGeneration)message.replaceChildren(el('p','Ticket action refused: '+e.message+' · reload before retrying.'));}
          finally{ticketBusy=false;}
        };
        const bind=button('Bind observed Jira issue',()=>run('bind')),check=button('Refresh Jira ticket state',()=>run('check'));
        bind.disabled=!available.length;check.disabled=!available.length;
        ticketOutput.append(auditLabel('Finding',select),auditLabel('Observed opaque Jira reference',ref),detail,bind,check,download(ledger,'owg-workforce-remediation-ticket-ledger'));show();
      };
      const loadTickets=async()=>{
        const token=++ticketSerial;ticketOutput.replaceChildren();
        try{const ledger=await remediationCall('ticket-status',{worklist_sha256:value.worklist_sha256});
          if(token!==ticketSerial||attempt!==remediationGeneration)return;
          if(ledger.register_history_sha256!==value.history_sha256)throw new Error('Register changed; reload it first.');
          drawTickets(ledger);
        }catch(e){if(token===ticketSerial&&attempt===remediationGeneration)ticketOutput.replaceChildren(el('p',e.message));}
      };
      ticketPanel.append(button('Load Jira ticket ledger',loadTickets),ticketOutput);
      const handoffPanel=el('details');handoffPanel.append(el('summary','Explicit Jira ticket creation and follow-up comments'),
        el('p','Separate write opt-in and grant required. Preview the exact destination and minimized payload before confirming one external write. Uncertain attempts must be inspected manually; no automatic retry.'));
      const handoffOutput=el('div');handoffOutput.setAttribute('aria-live','polite');
      let handoffSerial=0,handoffBusy=false;
      const loadHandoff=async()=>{
        const token=++handoffSerial;handoffOutput.replaceChildren();
        try{
          const scope={worklist_sha256:value.worklist_sha256};
          const ledger=await remediationCall('ticket-status',scope);
          const attempts=await remediationCall('jira-status',scope);
          if(token!==handoffSerial||attempt!==remediationGeneration||!handoffOutput.isConnected)return;
          if(ledger.register_history_sha256!==value.history_sha256)throw new Error('Register changed; reload it first.');
          handoffOutput.append(el('p',attempts.attempts.length+' retained external write attempts'),download(attempts,'owg-jira-handoff-attempts'));
          for(const row of attempts.attempts)handoffOutput.appendChild(el('p',row.operation+' · '+row.finding_id.slice(0,12)+' · '+row.status+(row.issue_key?' · '+row.issue_key:'')+(row.comment_id?' · comment '+row.comment_id:'')));
          const previous=attempts.related_creation_attempts||[];
          if(previous.length){
            const related=el('details');related.open=true;
            related.append(el('summary',previous.length+' matching creation attempts in other worklists'),
              el('p','A matching structural finding ID prevents another create. It does not prove that the earlier issue refers to this incident. Inspect Jira and bind the exact locally observed issue explicitly.'));
            for(const row of previous)related.appendChild(el('p',row.finding_id.slice(0,12)+' · '+row.status+
              (row.destination_host?' · '+row.destination_host:'')+(row.destination_project?' · project '+row.destination_project:'')+
              (row.issue_key?' · '+row.issue_key:' · no confirmed issue key')+' · prior worklist '+row.previous_worklist_sha256));
            handoffOutput.appendChild(related);
          }
          const finding=el('select');finding.setAttribute('aria-label','Jira handoff finding');
          const eligible=value.findings.filter(r=>r.state!=='unassigned');
          for(const r of eligible){const option=el('option',r.kind.replaceAll('_',' ')+' · '+r.finding_id.slice(0,12));option.value=r.finding_id;finding.appendChild(option);}
          const operation=el('select');operation.setAttribute('aria-label','Jira handoff operation');
          for(const [v,label] of [['create','Create review ticket'],['comment','Append review comment to observed bound ticket']]){const opt=el('option',label);opt.value=v;operation.appendChild(opt);}
          const previewHost=el('div');let revision=0;
          const reset=()=>{revision++;previewHost.replaceChildren();};
          const existingCreation=()=>operation.value==='create'&&[...attempts.attempts,...previous].some(r=>r.finding_id===finding.value&&(r.operation==='create'||r.previous_worklist_sha256));
          const selectionChanged=()=>{
            reset();
            preview.disabled=!eligible.length||existingCreation();
            if(existingCreation())previewHost.appendChild(el('p','Creation already attempted for this finding. Inspect the retained attempt history and Jira before binding an observed issue.'));
          };
          finding.addEventListener('change',selectionChanged);operation.addEventListener('change',selectionChanged);
          const preview=button('Preview exact Jira handoff',async()=>{
            const version=++revision;previewHost.replaceChildren();
            try{
              const row=eligible.find(r=>r.finding_id===finding.value);
              if(!row)throw new Error('Assign a finding first.');
              const body={...pins,expected_ticket_revision:ledger.ticket_revision,expected_ticket_history_sha256:ledger.ticket_history_sha256,
                finding_id:row.finding_id,expected_finding_sha256:row.finding_sha256,operation:operation.value};
              const plan=await remediationCall('jira-preview',body);
              if(version!==revision||token!==handoffSerial||attempt!==remediationGeneration||!previewHost.isConnected)return;
              const payload=el('pre',JSON.stringify(plan.payload,null,2));payload.style.whiteSpace='pre-wrap';payload.style.overflowWrap='anywhere';
              previewHost.append(el('h5','Exact external write preview'),el('p',plan.operation+' · '+plan.destination.host+' · project '+plan.destination.project+
                (plan.destination.bound_issue_key?' · issue '+plan.destination.bound_issue_key:' · issue type '+plan.destination.issue_type_id)),
                el('p','Plan SHA-256: '+plan.plan_sha256),payload);
              const send=button('Confirm and send one Jira write',async()=>{
                if(handoffBusy||version!==revision||token!==handoffSerial||attempt!==remediationGeneration)return;
                if(!window.confirm('Send this exact previewed payload to the specified Jira project? A durable attempt is recorded before the request; an uncertain result cannot be automatically retried.'))return;
                handoffBusy=true;send.disabled=true;
                try{
                  const result=await remediationCall('jira-dispatch',{...body,expected_plan_sha256:plan.plan_sha256,confirm_external_write:true});
                  if(token===handoffSerial&&attempt===remediationGeneration){previewHost.appendChild(el('p','Provider result: '+result.status+(result.issue_key?' · '+result.issue_key:'')));await loadHandoff();}
                }catch(e){if(token===handoffSerial&&attempt===remediationGeneration)previewHost.appendChild(el('p','Write not confirmed: '+e.message+' · inspect retained attempts and Jira before taking further action.'));}
                finally{handoffBusy=false;}
              });previewHost.appendChild(send);
            }catch(e){if(version===revision&&token===handoffSerial)previewHost.replaceChildren(el('p','Preview refused: '+e.message));}
          });selectionChanged();
          handoffOutput.append(auditLabel('Finding',finding),auditLabel('Operation',operation),preview,previewHost);
        }catch(e){if(token===handoffSerial&&attempt===remediationGeneration)handoffOutput.replaceChildren(el('p',e.message));}
      };
      handoffPanel.append(button('Load Jira handoff attempts',loadHandoff),handoffOutput);

      const draw=()=>{
        const q=query.value.trim().toLowerCase();
        const matches=value.findings.filter(r=>(filter.value==='all'||r.state===filter.value)&&(!q||r.finding_id.includes(q)||String(r.scope.installation_alias||'').toLowerCase().includes(q)||String(r.scope.journal_tag||'').includes(q)));
        const per=20,pages=Math.max(1,Math.ceil(matches.length/per));page=Math.min(page,pages-1);
        rows.replaceChildren(el('p',matches.length+' remediation findings · page '+(page+1)+' of '+pages));
        for(const row of matches.slice(page*per,(page+1)*per)){
          const item=el('details');item.append(el('summary',row.kind.replaceAll('_',' ')+' · '+row.state.replaceAll('_',' ')),
            el('p','Scope: '+Object.values(row.scope).join(' · ')),el('p','Finding: '+row.finding_id),
            el('p','Current owner: '+(row.owner_alias||'unassigned')+' · evidence reference: '+(row.evidence_reference||'none')));
          const state=el('select');state.setAttribute('aria-label','Next remediation state '+row.finding_id);
          for(const s of transitions[row.state]){const opt=el('option',s.replaceAll('_',' '));opt.value=s;state.appendChild(opt);}
          const owner=el('input');owner.maxLength=80;owner.value=row.owner_alias||'';owner.setAttribute('aria-label','Remediation owner '+row.finding_id);
          const ref=el('input');ref.maxLength=80;ref.setAttribute('aria-label','Remediation evidence reference '+row.finding_id);
          item.append(auditLabel('Next state',state),auditLabel('Declared owner',owner),auditLabel('Opaque evidence reference',ref),
            button('Record remediation progress',async()=>{
              if(busy||attempt!==remediationGeneration)return;
              try{
                if(!validAlias(reviewer.value)||!validAlias(owner.value)||(ref.value&&!validAlias(ref.value)))throw new Error('Provide valid opaque reviewer, owner and optional evidence aliases.');
                if(state.value==='follow_up_reported'&&!ref.value)throw new Error('Reported follow-up requires a declared evidence reference.');
                if(!window.confirm('Retain this exact follow-up transition locally? This does not clear an incident or create an external assignment.'))return;
                busy=true;
                const updated=await remediationCall('change',{...pins,finding_id:row.finding_id,expected_finding_sha256:row.finding_sha256,state:state.value,owner_alias:owner.value,reviewer_alias:reviewer.value,evidence_reference:ref.value||null,confirmed:true});
                if(attempt===remediationGeneration&&remediationOutput.isConnected)showRemediation(updated);
              }catch(error){if(attempt===remediationGeneration)message.replaceChildren(el('p','Progress refused: '+error.message+' · reload register before retrying.'));}
              finally{busy=false;}
            }));
          rows.appendChild(item);
        }
        const prev=button('Previous remediation page',()=>{if(page>0){page--;draw();}});
        const next=button('Next remediation page',()=>{if(page+1<pages){page++;draw();}});
        prev.disabled=page===0;next.disabled=page+1===pages;rows.append(prev,next);
      };
      filter.addEventListener('change',()=>{page=0;draw();});query.addEventListener('input',()=>{page=0;draw();});
      const history=el('details');history.append(el('summary','Local progress history ('+value.events.length+')'));
      const events=el('div');let offset=0;
      const drawEvents=()=>{
        const subset=value.events.slice(offset,offset+25);
        events.replaceChildren(el('p','History entries '+(subset.length?offset+1:0)+'–'+(offset+subset.length)+' of '+value.events.length));
        for(const e of subset)events.appendChild(el('p','#'+e.revision+' · '+e.finding_id.slice(0,12)+' · '+e.previous_state+' → '+e.state+' · '+e.owner_alias+' · '+e.declared_reviewer_alias+' · '+(e.evidence_reference||'no reference')+' · '+e.event_sha256));
        const prev=button('Previous history page',()=>{offset=Math.max(0,offset-25);drawEvents();});
        const next=button('Next history page',()=>{offset+=25;drawEvents();});
        prev.disabled=offset===0;next.disabled=offset+25>=value.events.length;events.append(prev,next);
      };history.appendChild(events);drawEvents();
      remediationOutput.append(auditLabel('Declared reviewer',reviewer),auditLabel('Filter state',filter),auditLabel('Search',query),message,rows,history,ticketPanel,handoffPanel,
        download(value,'owg-workforce-remediation-register'),
        button('Reload register',async()=>{const token=++remediationGeneration;try{const current=await remediationCall('status',{worklist_sha256:value.worklist_sha256});if(token===remediationGeneration)showRemediation(current);}catch(e){if(token===remediationGeneration)remediationOutput.replaceChildren(el('p',e.message));}}),
        button('Remove local remediation register',async()=>{
          if(busy||attempt!==remediationGeneration)return;
          if(!window.confirm('Confirm you exported this exact register history and any loaded ticket ledger and want to remove their local records. Existing backups and exports are not erased.'))return;
          busy=true;try{await remediationCall('forget',{...pins,confirmed_exported:true,...(ticketView?{expected_ticket_history_sha256:ticketView.ticket_history_sha256}:{})});if(attempt===remediationGeneration)await listRemediation();}
          catch(error){if(attempt===remediationGeneration)message.replaceChildren(el('p',error.message));}finally{busy=false;}
        }));draw();
    };
    const listRemediation=async()=>{
      const attempt=++remediationGeneration;remediationOutput.replaceChildren();
      try{
        const result=await remediationCall('list',{});
        if(attempt!==remediationGeneration||!remediationOutput.isConnected)return;
        remediationOutput.appendChild(el('p',result.registers.length+' retained registers'));
        for(const r of result.registers){
          const item=el('div');item.append(el('p',r.worklist_sha256+' · '+r.finding_count+' findings · revision '+r.revision),
            button('Open remediation register '+r.worklist_sha256.slice(0,12),async()=>{
              const token=++remediationGeneration;
              try{const value=await remediationCall('status',{worklist_sha256:r.worklist_sha256});if(token===remediationGeneration)showRemediation(value);}
              catch(error){if(token===remediationGeneration)remediationOutput.replaceChildren(el('p',error.message));}
            }));remediationOutput.appendChild(item);
        }
      }catch(error){if(attempt===remediationGeneration)remediationOutput.replaceChildren(el('p',error.message));}
    };
    remediationSection.append(button('Load retained remediation registers',listRemediation),remediationOutput);
    const addRemediationCreate=(target,value,document,attempt)=>{
      const result=el('div');
      const create=button('Retain exact worklist for local remediation',async()=>{
        try{
          if(!value.worklist.finding_count)throw new Error('No findings to retain.');
          if(!window.confirm('Retain this exact minimized worklist and its future declared progress in the local database? No signed packets, source case tags or trust keys will be retained by this register.'))return;
          const body=document.slice(0,-1)+',"expected_worklist_sha256":'+JSON.stringify(value.worklist.worklist_sha256)+',"confirm_local_retention":true}';
          if(new TextEncoder().encode(body).length>auditMax)throw new Error('Combined retention request exceeds the browser limit.');
          const token=++remediationGeneration;
          const saved=await inboxCall('remediation-create',body);
          if(attempt!==auditGeneration||token!==remediationGeneration||!result.isConnected)return;
          result.replaceChildren(el('p','Exact remediation register retained locally.'));remediationSection.open=true;showRemediation(saved);
        }catch(error){if(attempt===auditGeneration&&result.isConnected)result.replaceChildren(el('p','Retention refused: '+error.message));}
      });
      target.append(create,result);
    };
    const renderContinuity=(target,value,document,attempt)=>{
      const panel=el('details');panel.append(el('summary','Carry remediation into an appended audit history'),
        el('p','Only an exact extension of the previous independently pinned manifest is accepted. Unchanged evidence may carry a selected owner as a new assignment; prior progress and references never carry automatically.'));
      const prior=el('select');prior.setAttribute('aria-label','Previous remediation register');
      const pin=el('input');pin.maxLength=64;pin.setAttribute('aria-label','Independently obtained previous manifest digest');
      const reviewer=el('input');reviewer.maxLength=80;reviewer.setAttribute('aria-label','Continuity reviewer alias');
      const output=el('div');output.setAttribute('aria-live','polite');
      let registers=[],serial=0;
      const invalidate=()=>{serial++;output.replaceChildren();};
      const current=()=>registers.find(r=>r.worklist_sha256===prior.value);
      const load=button('Load previous remediation registers',async()=>{
        const token=++serial;output.replaceChildren();
        try{
          const result=await remediationCall('list',{});
          if(token!==serial||attempt!==auditGeneration||!output.isConnected)return;
          registers=result.registers.filter(r=>r.worklist_sha256!==value.worklist.worklist_sha256);
          prior.replaceChildren();for(const r of registers){const opt=el('option',r.worklist_sha256.slice(0,16)+' · revision '+r.revision);opt.value=r.worklist_sha256;prior.appendChild(opt);}
          output.appendChild(el('p',registers.length+' candidate prior registers. Enter the independently obtained prior manifest digest.'));
        }catch(e){if(token===serial)output.replaceChildren(el('p',e.message));}
      });
      const base=()=>{
        const r=current();
        if(!r||!/^[a-f0-9]{64}$/.test(pin.value))throw new Error('Load and select a previous register and supply its independent manifest digest.');
        return {previous_worklist_sha256:r.worklist_sha256,expected_previous_revision:r.revision,
          expected_previous_history_sha256:r.history_sha256,previous_manifest_sha256:pin.value,
          expected_current_worklist_sha256:value.worklist.worklist_sha256,confirmed:true};
      };
      const call=(action,body)=>{
        const payload=document.slice(0,-1)+',"continuity":'+JSON.stringify(body)+'}';
        if(new TextEncoder().encode(payload).length>auditMax)throw new Error('Combined continuity request exceeds browser limit.');
        return inboxCall('remediation-continuity-'+action,payload);
      };
      const preview=button('Compare exact appended remediation history',async()=>{
        const token=++serial;output.replaceChildren();
        try{
          const req=base();
          if(!window.confirm('Compare the prior register against the exact prefix of the current verified history?'))return;
          const result=await call('preview',req);
          if(token!==serial||attempt!==auditGeneration||!output.isConnected)return;
          output.append(el('h5','Verified remediation continuity preview'),
            el('p',Object.entries(result.counts_by_relation).map(([k,v])=>k.replaceAll('_',' ')+': '+v).join(' · ')),
            el('p',result.verified_prefix_snapshot_count+' verified prior snapshots · '+result.owner_carry_eligible_count+' eligible owner assignments'),
            el('p','Missing findings remain in the previous register. No progress or clearance is inferred.'));
          const chosen=new Set(),list=el('div'),count=el('p','0 selected');let page=0;
          const filter=el('select');filter.setAttribute('aria-label','Continuity finding relation');
          for(const k of ['all','same_evidence_pin','changed_evidence_pin','new_finding','not_in_successor','eligible']){const opt=el('option',k.replaceAll('_',' '));opt.value=k;filter.appendChild(opt);}
          const draw=()=>{
            const rows=result.findings.filter(r=>filter.value==='all'||(filter.value==='eligible'?r.owner_carry_eligible:r.relation===filter.value));
            const per=25,pages=Math.max(1,Math.ceil(rows.length/per));page=Math.min(page,pages-1);
            list.replaceChildren(el('p',rows.length+' continuity findings · page '+(page+1)+' of '+pages));
            for(const r of rows.slice(page*per,(page+1)*per)){
              const item=el('div');item.append(el('p',r.kind.replaceAll('_',' ')+' · '+r.relation.replaceAll('_',' ')+' · '+Object.values(r.scope).join(' · ')),
                el('p','Prior state: '+(r.previous_state||'none')+' · prior owner: '+(r.previous_owner_alias||'none')));
              if(r.owner_carry_eligible){
                const check=el('input');check.type='checkbox';check.checked=chosen.has(r.finding_id);check.setAttribute('aria-label','Carry owner '+r.finding_id);
                check.addEventListener('change',()=>{if(check.checked&&chosen.size<200)chosen.add(r.finding_id);else{chosen.delete(r.finding_id);check.checked=false;}count.textContent=chosen.size+' selected';});
                item.appendChild(auditLabel('Carry owner as new assignment',check));
              }list.appendChild(item);
            }
            const back=button('Previous continuity page',()=>{page--;draw();}),next=button('Next continuity page',()=>{page++;draw();});
            back.disabled=page===0;next.disabled=page+1===pages;list.append(back,next);
          };
          filter.addEventListener('change',()=>{page=0;draw();});
          const message=el('div');let busy=false;
          const carry=button('Create successor remediation register',async()=>{
            if(busy||token!==serial||attempt!==auditGeneration)return;
            try{
              if(!/^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$/.test(reviewer.value))throw new Error('Provide a declared reviewer alias.');
              if(!window.confirm('Create a separate retained successor register with only the selected owners as new assignments? Prior history remains unchanged.'))return;
              busy=true;
              const next=await call('carry',{...req,expected_continuity_sha256:result.continuity_sha256,reviewer_alias:reviewer.value,carry_finding_ids:[...chosen],confirm_local_retention:true});
              if(token!==serial||attempt!==auditGeneration||!output.isConnected)return;
              message.replaceChildren(el('p','Separate successor remediation register created.'));carry.disabled=true;remediationSection.open=true;showRemediation(next);
            }catch(e){if(token===serial)message.replaceChildren(el('p','Successor creation refused: '+e.message));}
            finally{busy=false;}
          });
          output.append(auditLabel('Relation',filter),count,list,download(result,'owg-workforce-remediation-continuity'),carry,message);draw();
        }catch(e){if(token===serial)output.replaceChildren(el('p','Continuity refused: '+e.message));}
      });
      prior.addEventListener('change',invalidate);pin.addEventListener('input',invalidate);
      panel.append(load,auditLabel('Previous register',prior),auditLabel('Previous manifest digest',pin),auditLabel('Declared reviewer',reviewer),preview,output);target.appendChild(panel);
    };
    const verifyAudit=button('Recompute selected historical audit evidence',async()=>{
      const attempt=++auditGeneration;auditOutput.replaceChildren();
      try{
        const mode=auditMode.value,digest=auditDigest.value;
        if(!/^[a-f0-9]{64}$/.test(digest))throw new Error('Enter the separately obtained lowercase SHA-256 digest.');
        const anchor=auditTrust.files?.[0],files=auditFiles.map(input=>input.files?.[0]);
        if(!anchor||files.some(f=>!f))throw new Error('Select the independent trust file or manifest and every required dossier.');
        if([anchor,...files].reduce((n,f)=>n+f.size,0)>auditMax)throw new Error('Combined browser input must be at most 8 MiB. Use the offline audit CLI for larger archives.');
        if(!window.confirm('Recompute signatures and reports against the independently obtained trust anchors? Selected artifacts will be processed by the local OWG server only, without registry changes or storage by this review.'))return;
        auditOutput.appendChild(el('p','Recomputing selected evidence…'));
        const trustText=await auditRead(anchor);const raw=[];
        for(const file of files)raw.push(await auditRead(file));
        if(attempt!==auditGeneration||!auditOutput.isConnected)return;
        const document=mode==='verify'?
          '{"confirmed":true,"expected_dossier_sha256":'+JSON.stringify(digest)+',"trust":'+trustText+',"dossier":'+raw[0]+'}':
          '{"confirmed":true,"expected_manifest_sha256":'+JSON.stringify(digest)+',"manifest":'+trustText+',"dossiers":['+raw.join(',')+']}';
        if(new TextEncoder().encode(document).length>auditMax)throw new Error('Combined review document exceeds 8 MiB. Use the offline CLI.');
        const value=await inboxCall(mode==='verify'?'audit-verify':'audit-timeline',document);
        if(attempt!==auditGeneration||!auditOutput.isConnected)return;
        auditOutput.replaceChildren();
        if(mode==='verify'){
          const receipt=value.verification;
          auditOutput.append(el('h4','Historical dossier independently recomputed'),
            el('p','Dossier SHA-256: '+receipt.dossier_sha256),
            el('p','Historical review clock: '+new Date(receipt.reviewed_as_of_ms).toISOString()+' · current freshness and trusted timestamp not verified.'),
            download(value,'owg-workforce-verified-audit-dossier'));
          renderReview(auditOutput,value.report);
        }else{renderAuditTimeline(auditOutput,value);renderAuditTriage(auditOutput,value,document,attempt);renderAuditReconciliation(auditOutput,document,attempt);addRemediationCreate(auditOutput,value,document,attempt);renderContinuity(auditOutput,value,document,attempt);}
      }catch(error){if(attempt===auditGeneration&&auditOutput.isConnected)auditOutput.replaceChildren(el('p','Historical review refused. Check file ordering, independent pins and size limits. '+error.message));}
    });
    auditMode.addEventListener('change',resetAuditFiles);auditDigest.addEventListener('input',invalidateAudit);auditTrust.addEventListener('change',invalidateAudit);
    auditSection.append(auditLabel('Operation',auditMode),auditLabel('Independent digest',auditDigest),
      auditLabel('Independent trust JSON or manifest',auditTrust),auditInputs,verifyAudit,auditOutput,
      el('p','Browser review is limited to 8 MiB including the request wrapper. Larger archives can be verified offline using the documented CLI.'));
    resetAuditFiles();
    const runReview=button('Review pinned installation packets',async()=>{
      const attempt=++generation;output.replaceChildren();
      try{
        const selected=file.files?.[0];if(!selected||selected.size>8*1024*1024)throw new Error('Choose a review bundle of at most 8 MiB.');
        if(!window.confirm('Review these explicitly selected offline installation packets?'))return;
        const signed=signingMode.checked;
        const result=await request('/v1/process-catalog/procurement-workforce/exchange/'+(signed?(registered.checked?'registered-review':'signed-review'):'review'),{document:await selected.text()});
        if(attempt!==generation||!output.isConnected)return;
        renderReview(output,result);
      }catch(error){if(attempt===generation)output.replaceChildren(el('p',error.message));}
    });
    file.addEventListener('change',()=>{generation++;output.replaceChildren();});
    signingMode.addEventListener('change',()=>{generation++;output.replaceChildren();});
    registered.addEventListener('change',()=>{generation++;output.replaceChildren();});
    section.append(signingLabel,registeredLabel,identity,button('Load local trust registry',refreshTrust),trustPanel,inboxSection,auditSection,remediationSection,aliasLabel,secretLabel,runExport,el('p','Review bundle: combine downloaded packets with separately obtained pins, the expected correlation namespace and either the expected registry revision (registered review) or an explicit public-key trust list (stateless signed review) (see AGENT_PROCUREMENT_WORKFORCE_EXCHANGE.md).'),file,runReview,output);host.appendChild(section);
  }
  function installWorkforceSchedule(host){
    const section=el('details');section.append(el('summary','Schedule local workforce deadline reviews'),
      el('p','Only journals with separate explicit consent are reviewed, and only crossed frozen boundaries create a checkpoint. No external source reads, messages or deployment actions.'));
    const output=el('div');let generation=0;
    const show=async()=>{
      const attempt=++generation;
      const data=await request('/v1/schedules');
      if(attempt!==generation||!output.isConnected)return;
      output.replaceChildren(el('p',data.scheduler_running?'Local scheduler running':'Local scheduler not running'));
      const current=data.schedules.find(s=>s.kind==='procurement_monitor_deadlines'&&s.target_id==='local');
      if(!current){
        const interval=el('input');interval.type='number';interval.min='15';interval.max='10080';interval.step='1';interval.value='15';interval.setAttribute('aria-label','Monitoring review interval in minutes');
        const label=el('label','Interval in minutes ');label.append(interval);
        output.append(label,button('Enable local deadline schedule',async()=>{
          const minutes=Number(interval.value);if(!Number.isInteger(minutes)||minutes<15||minutes>10080)throw new Error('Choose an integer interval of 15 to 10080 minutes.');
          if(!window.confirm('Run local deadline reviews for explicitly opted-in monitoring journals at this interval?'))return;
          await request('/v1/schedules',{kind:'procurement_monitor_deadlines',target_id:'local',interval_minutes:minutes,confirm_scheduled_runs:true});await show();
        }));
      }else{
        output.append(el('p',(current.enabled?'Enabled':'Paused')+' · every '+current.interval_minutes+' minutes · next '+(current.next_run_at||'not scheduled')),
          el('p','Last result: '+(current.last_result||'not run')+' · pause reason '+(current.paused_reason||'none')),
          button(current.enabled?'Pause deadline schedule':'Resume deadline schedule',async()=>{
            if(!window.confirm((current.enabled?'Pause':'Resume')+' the local deadline schedule?'))return;
            await request('/v1/schedules/update',{schedule_id:current.schedule_id,enabled:!current.enabled});await show();
          }),
          button('Remove deadline schedule',async()=>{
            if(!window.confirm('Remove this schedule? Retained journals and their consent are unchanged.'))return;
            await request('/v1/schedules/delete',{schedule_id:current.schedule_id});await show();
          }));
      }
    };
    section.append(button('Load deadline schedule status',show),output);host.appendChild(section);
  }
  function installWorkforceAllocation(host){
    const section=el('details');section.append(el('summary','Optimize selected workflow AI budget scenarios'),
      el('p','Upload an exact allocation bundle (see AGENT_PROCUREMENT_WORKFORCE_ALLOCATION.md). This is a finite conditional comparison, not spending approval or an execution decision.'));
    const file=el('input');file.type='file';file.accept='.json,application/json';file.setAttribute('aria-label','Workforce allocation bundle');
    const output=el('div');let generation=0;
    const run=button('Evaluate workforce allocation',async()=>{
      const attempt=++generation;output.replaceChildren();
      try{
        const selected=file.files?.[0];
        if(!selected||selected.size>8*1024*1024)throw new Error('Choose a JSON bundle of at most 8 MiB.');
        const body={document:await selected.text()};
        const result=await request('/v1/process-catalog/procurement-workforce/allocation',body);
        if(attempt!==generation||!output.isConnected)return;
        const amount=(v,unit)=>{
          if(v==null)return 'unbounded';
          const n=BigInt(v.numerator),d=BigInt(v.denominator),a=n<0n?-n:n;
          const scale=unit==='money'?1000000n:3600000n;
          const rounded=(2n*a*100n+d*scale)/(2n*d*scale);
          return (n<0n?'-':'')+String(rounded/100n)+'.'+String(rounded%100n).padStart(2,'0')+' '+(unit==='money'?result.currency:'person-hours')+' (rounded)';
        };
        output.append(el('h4','Exact finite allocation for review'),
          el('p',result.selected_workflows+' selected workflows · '+result.feasible_combinations+' feasible / '+result.evaluated_combinations+' combinations'),
          el('p','Lower-bound first-year scenario savings: '+amount(result.first_year_savings_lower_microunits,'money')),
          el('p','Upper gross AI cost: '+amount(result.first_year_gross_ai_cost_upper_microunits,'money')+' · remaining envelope '+amount(result.gross_ai_cost_headroom_microunits,'money')),
          el('p',result.annual_ai_cases+' annual AI cases · '+result.ai_case_headroom+' remaining case capacity'),
          el('p','Worst-case additional person-time: '+amount(result.annual_additional_person_ms_upper,'time')+' · remaining envelope '+amount(result.additional_person_ms_headroom,'time')));
        for(const row of result.rows){
          const group=el('section');group.append(el('h5',row.title+' · r'+row.revision),
            el('p','Selected for review: '+(row.selected_for_review.portfolio_id||'defer')),
            button('Open allocation process revision',()=>openSaved(row.workflow_id,row.revision)));
          const ul=el('ul');
          for(const o of row.options)ul.appendChild(el('li',(o.portfolio_id||'defer')+' · '+(o.eligible?'eligible scenario; lower savings '+amount(o.first_year_savings_lower_microunits,'money')+'; upper gross cost '+amount(o.first_year_gross_ai_cost_upper_microunits,'money'):o.exclusion_reasons.join(', '))));
          group.appendChild(ul);output.appendChild(group);
        }
        output.append(el('p','No shared discounts, cross-workflow labor offsets, verified savings or purchase authority are assumed.'),
          button('Download allocation review JSON',()=>{
            const url=URL.createObjectURL(new Blob([JSON.stringify(result,null,2)+'\n'],{type:'application/json'}));
            const link=el('a');link.href=url;link.download='owg-workforce-allocation.json';link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
          }));
      }catch(error){if(attempt===generation)output.replaceChildren(el('p',error.message));}
    });
    file.addEventListener('change',()=>{generation++;output.replaceChildren();});
    section.append(file,run,output);host.appendChild(section);
  }
  async function workforceOverview(){
    const host=document.getElementById('owgWorkforceOverview');
    host.replaceChildren(el('p','Loading retained local monitoring journals…'));
    try{
      const data=await request('/v1/process-catalog/procurement-workforce/overview');
      host.replaceChildren(el('h3','AI workforce monitoring · local installation'),
        el('p',data.journal_count+' retained journals · '+data.included_journals+' included in totals · '+data.excluded_journals+' excluded · '+data.unreadable_journals.length+' unreadable'),
        el('p','Snapshot viewed '+new Date(data.as_of_server_ms).toISOString()+'. No production execution or independently verified savings.'));
      const money=(v,currency)=>{
        if(v==null)return 'unbounded';
        const n=BigInt(v.numerator),d=BigInt(v.denominator),a=n<0n?-n:n,r=(2n*a+d)/(2n*d);
        return (a%d!==0n?'≈ ':'')+(n<0n?'-':'')+String(r/1000000n)+'.'+String(r%1000000n).padStart(6,'0')+' '+currency;
      };
      const range=(v,currency)=>money(v.lower_microunits,currency)+' to '+money(v.upper_microunits,currency);
      const armLine=(name,a,currency)=>el('p',name+': '+a.recorded+'/'+a.cases+' recorded · success '+a.counts.success.lower+'–'+a.counts.success.upper+' · declared variable cost '+range(a.variable_cost,currency));
      if(data.totals_may_be_incomplete)host.appendChild(el('p','Totals exclude overlapping, historical, unreadable or otherwise ineligible journals. Inspect the exclusions before using these figures.'));
      for(const g of data.currency_totals){
        const section=el('section');section.append(el('h4',g.currency+' · '+g.journals+' included journals'),
          el('p',g.recorded_cases+' recorded / '+g.started_window_cases+' started / '+g.scheduled_cases+' scheduled · '+g.credential_authenticated_observations+' credential-attributed observations'));
        for(const [name,a] of Object.entries(g.arms))section.appendChild(armLine(name,a,g.currency));
        host.appendChild(section);
      }
      host.appendChild(el('h4','Incident and review queue'));
      const filter=el('select');filter.setAttribute('aria-label','Workforce review filter');
      for(const [value,label] of [['all','All journals'],['rollback_review','Rollback review'],['attention','Needs attention'],['excluded_review','Excluded review'],['monitoring','Monitoring'],['continuation_review','Continuation review']]){
        const o=el('option',label);o.value=value;filter.appendChild(o);
      }
      const list=el('div');const draw=()=>{
        list.replaceChildren();
        const rows=data.journals.filter(r=>filter.value==='all'||r.priority===filter.value);
        if(!rows.length)list.appendChild(el('p','No matching journals.'));
        for(const r of rows){
          const section=el('section');
          section.append(el('h5',r.title+' · r'+r.revision+' · '+r.monitor_id),
            el('p',r.priority.replaceAll('_',' ')+' · '+r.recorded_cases+'/'+r.started_window_cases+' recorded · '+(r.included_in_totals?'included in totals':'excluded: '+r.exclusion_reasons.join(', '))),
            el('p','Retained cutoff: '+new Date(r.as_of_ms).toISOString()+' · head '+r.head_sha256),
            el('p','Rollback triggers: '+(r.sticky_rollback_triggers.map(x=>(x.window_id||'cumulative')+': '+x.reason).join(' · ')||'none recorded')),
            el('p','Rollback referral: '+(r.rollback_referral_recorded?'recorded':'not recorded')+' · due for review: '+(r.due_for_review_windows.join(', ')||'none')),
            el('p','Source predicates: '+r.source_outcomes.confirmed+'/'+r.source_outcomes.bound+' confirmed'),
            el('p','Source invoice amounts: '+r.source_finance.matched+' matched · '+r.source_finance.mismatched+' discrepancies · '+r.source_finance.unknown+' unknown'),
            el('p','Outcome corroboration: '+r.outcome_corroboration.matched+'/'+r.outcome_corroboration.enrolled+' matched · '+r.outcome_corroboration.conflicts+' conflicts'),
            el('p','Declared finance statements: '+(r.finance_reconciled_windows.join(', ')||'none')+' · scheduled review consent '+(r.scheduled_deadline_review_enabled?'enabled':'disabled')),
            button('Open saved revision',()=>openSaved(r.workflow_id,r.revision)));
          installJournalWorkbench(section,{workflow_id:r.workflow_id,revision:r.revision},r.monitor_id);
          for(const [name,a] of Object.entries(r.arms))section.appendChild(armLine(name,a,r.currency));
          list.appendChild(section);
        }
      };
      filter.addEventListener('change',draw);host.append(filter,list);draw();
      for(const r of data.unreadable_journals)host.appendChild(el('p','Unreadable journal: '+r.workflow_id+' · r'+r.revision+' · '+r.monitor_id));
      host.appendChild(el('p','Currencies are never combined. Disjoint arm costs are not realized savings. Source credentials do not verify business outcomes.'));
      host.appendChild(button('Download workforce monitoring overview',()=>{
        const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)+'\n'],{type:'application/json'}));
        const link=el('a');link.href=url;link.download='owg-workforce-monitoring-overview.json';link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
      }));
    }catch(error){host.replaceChildren(el('p','Workforce overview unavailable.'));status(error.message);}
  }
  function install(host){
    host.appendChild(button('Review AI workforce monitoring',()=>workforceOverview()));
    const workforceHost=el('div');workforceHost.id='owgWorkforceOverview';host.appendChild(workforceHost);
    installWorkforceExchange(host);
    installWorkforceSchedule(host);
    installWorkforceAllocation(host);
  }
  window.owgProcessCatalogWorkforce={install,installJournalWorkbench};
  window.owgDashboardModules?.publishContract?.('process-catalog','process-catalog-workforce-v1',window.owgProcessCatalogWorkforce);
})();
