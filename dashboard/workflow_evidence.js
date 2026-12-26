(() => {
  const esc = value => typeof window.esc === 'function'
    ? window.esc(String(value ?? ''))
    : String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const fmt = seconds => typeof window.fmtTime === 'function' ? window.fmtTime(seconds) : `${Math.round(Number(seconds||0)/60)}m`;
  let families=[];
  let recordLanes=[];
  let recordLaneCoverageLimited=false;
  let loading=false;
  // Invalidate in-flight sensitive reads when an operator clears or refreshes evidence.
  let reconstructionReviewGeneration=0;

  function repeatedCard(){
    return [...document.querySelectorAll('#panel-overview .card')].find(card =>
      /repeated workflows/i.test(card.querySelector('h2')?.textContent || '')
    ) || document.querySelector('#panel-overview #patternCard') || null;
  }

  function removeOldPlaceholderActions(){
    document.querySelectorAll('#patternList .pattern-actions button').forEach(button=>{
      const text=String(button.textContent||'').trim();
      if (/prepare automation context|export evidence for pattern/i.test(text)) button.remove();
    });
    document.querySelectorAll('#patternList .pattern-runs').forEach(node=>{
      if (/execution-level windows.*stacked pattern endpoint/i.test(node.textContent||'')) node.remove();
    });
  }

  function ensureCard(){
    const parent=repeatedCard();
    if(!parent) return null;
    removeOldPlaceholderActions();
    let host=parent.querySelector('#workflowEvidenceDrafting');
    if(host) return host;
    host=document.createElement('div');
    host.id='workflowEvidenceDrafting';
    host.style.cssText='border-top:1px solid #eceee8;margin-top:14px;padding-top:14px';
    host.innerHTML=`
      <div style="display:flex;gap:12px;justify-content:space-between;align-items:flex-start;flex-wrap:wrap">
        <div style="max-width:760px">
          <h3 style="margin:0 0 5px">Teach your AI from observed work</h3>
          <div class="muted">OpenWorkGraph supplies evidence; your AI writes the skill or procedure. Derived groupings are only a way to find examples — select the runs you actually want your AI to learn from.</div>
        </div>
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap"><button class="ghost" type="button" id="refreshWorkflowEvidence">Refresh examples</button><span class="badge">Evidence → external AI</span></div>
      </div>
      <div id="owgReconstructionReview" style="border-top:1px solid #eceee8;padding-top:13px;margin-top:13px">
        <h3>Review event-to-case evidence</h3>
        <p class="muted">Read-only reconstruction. Requires a separately enabled, unexpired all-saved AI history grant; dashboard sign-in alone is insufficient. No event is a confirmed business case.</p>
        <button class="secondary" type="button" id="loadReconstructionReview">Inspect permitted event assignments</button>
        <button class="ghost" type="button" id="clearReconstructionReview">Clear review evidence</button>
        <div id="reconstructionReviewResults" role="status" aria-live="polite" style="margin-top:10px"></div>
      </div>
      <div id="workflowEvidenceCandidates" style="margin-top:10px"><div class="muted">Loading observed examples…</div></div>
      <div id="owgRecordLanes" style="border-top:1px solid #eceee8;padding-top:13px;margin-top:13px">
        <h3>Record-linked observations</h3>
        <div class="muted">Separate records stay separate even when work is interleaved. Only exact, opted-in OWG record references are matched; this is not a verified business process, handoff or outcome.</div>
        <div id="workflowRecordCaseLanes" style="margin-top:10px"></div>
      </div>`;
    host.querySelector('#refreshWorkflowEvidence').onclick=()=>refresh();
    host.querySelector('#loadReconstructionReview').onclick=()=>loadReconstructionReview();
    host.querySelector('#clearReconstructionReview').onclick=()=>{reconstructionReviewGeneration++;host.querySelector('#reconstructionReviewResults').replaceChildren();host.querySelector('#loadReconstructionReview').disabled=false;};
    const patternList=parent.querySelector('#patternList');
    if(patternList) patternList.insertAdjacentElement("afterend",host); else parent.appendChild(host);
    return host;
  }

  function stepLabel(value){
    const text=String(value||'');
    if(text.startsWith('surface:')) return text.slice(8).replace(/-/g,' ').replace(/\b\w/g,c=>c.toUpperCase());
    if(text.startsWith('action:')) return text.slice(7).replace(/_/g,' ').replace(/\b\w/g,c=>c.toUpperCase());
    if(text.startsWith('tool:')) {
      const parts=text.split(':'); return `Agent tool · ${String(parts[1]||'other').replace(/_/g,' ')}`;
    }
    return text.replace(/_/g,' ');
  }

  function candidateTitle(item){
    let steps=(item.high_support_display_steps||item.high_support_structural_steps||[]).map(stepLabel).filter(Boolean);
    if(steps.some(step=>step!=='Browser')) steps=steps.filter(step=>step!=='Browser');
    return steps.length ? steps.slice(0,4).join(' → ') : 'Observed repeated work';
  }

  function renderFamilies(){
    const host=ensureCard()?.querySelector('#workflowEvidenceCandidates');
    if(!host) return;
    if(!families.length){
      host.innerHTML='<div class="muted">No repeated structural family has at least two observed executions yet. You can still use Stored/Redacted exports or ask a connected AI to inspect canonical evidence directly.</div>';
      return;
    }
    host.innerHTML=families.slice(0,8).map((item,index)=>{
      const actors=(item.actor_kinds||[]).join(' + ');
      return `<div style="padding:11px 0;border-top:${index?'1px solid #eceee8':'0'}">
        <div style="display:flex;gap:12px;justify-content:space-between;align-items:flex-start;flex-wrap:wrap">
          <div style="min-width:240px;flex:1"><strong>${esc(candidateTitle(item))}</strong><div class="muted" style="margin-top:4px">${Number(item.execution_count||0)} observed runs · ${esc(actors||'observed work')} · median ${esc(fmt(item.median_execution_duration_seconds||0))}</div></div>
          <button class="secondary" type="button" data-review-workflow="${index}">Review examples & use with AI</button>
        </div>
        <div class="muted" style="margin-top:5px">Grouping is derived and may be wrong. Nothing here is treated as the task's meaning, policy, or permission.</div>
      </div>`;
    }).join('');
    host.querySelectorAll('[data-review-workflow]').forEach(button=>{
      button.onclick=()=>openReview(Number(button.dataset.reviewWorkflow||0));
    });
  }

  function sourceExplorerButton(host,process,label){
    const open=document.createElement('button');open.type='button';open.className='secondary';
    open.textContent='Explore '+label+' source process';
    open.addEventListener('click',()=>{
      try{
        if(!window.owgProcessMining?.showSourcePreview)throw new Error('Process explorer unavailable. Reopen the local dashboard.');
        window.owgProcessMining.showSourcePreview(process);
      }catch(error){host.appendChild(document.createTextNode(String(error.message||'Source projection unavailable.')));}
    });host.appendChild(open);
  }

  function renderRecordLanes(){
    const host=ensureCard()?.querySelector('#workflowRecordCaseLanes');
    if(!host) return;
    const rows=recordLanes.slice(0,8);
    const signature=JSON.stringify({rows,limited:recordLaneCoverageLimited});
    // Ordinary dashboard refreshes must not close source details, clear an
    // explicit selection or discard an in-progress/read source result when
    // the underlying permitted evidence has not changed.
    if(host.__owgRecordLaneSignature===signature)return;
    const opened=new Set(),checkedJira=new Set(),checkedStripe=new Set();
    host.querySelectorAll('details[data-record-resource-ref]').forEach(node=>{
      const ref=node.dataset.recordResourceRef;if(node.open)opened.add(ref);
      if(node.querySelector('[data-jira-batch-select]')?.checked)checkedJira.add(ref);
      if(node.querySelector('[data-stripe-batch-select]')?.checked)checkedStripe.add(ref);
    });
    host.__owgRecordLaneSignature=signature;
    if(!rows.length){
      host.innerHTML='<p class="muted">No repeated exact-record observations in this evidence window. This does not mean no business cases exist; exact source references require opt-in capture.</p>';
      return;
    }
    const coverage=recordLaneCoverageLimited
      ? '<p class="muted">Source event cap reached. Earlier observations may be missing; narrow the period before assessing coverage.</p>' : '';
    host.innerHTML=coverage+rows.map((item,index)=>{
      const steps=(item.observed_steps||[]).slice(0,24);
      const lines=steps.map(step=>'<li><span class="muted">'+esc(step.observed_at||'')+'</span> · '+
        esc(step.source||'unknown')+' · '+esc(step.action||'unknown')+'</li>').join('');
      const more=item.steps_truncated?'<li class="muted">Additional events not shown. Read the exact record via existing record-graph tooling for a bounded drilldown.</li>':'';
      const jiraOption=item.provider==='jira'
        ? '<button class="secondary" type="button" data-jira-process="'+index+'">Read opted-in Jira audit</button><div role="status" data-jira-process-result="'+index+'" class="muted" style="margin-top:7px"></div>'
        : '';
      const githubOption=item.provider==='github'&&item.resource_kind==='pull_request'
        ? '<button class="secondary" type="button" data-github-process="'+index+'">Read opted-in GitHub review history</button><div role="status" data-github-process-result="'+index+'" class="muted" style="margin-top:7px"></div>' : '';
      const stripeOption=item.provider==='stripe'&&item.resource_kind==='invoice'
        ? '<button class="secondary" type="button" data-stripe-process="'+index+'">Read opted-in invoice lifecycle</button><div role="status" data-stripe-process-result="'+index+'" class="muted" style="margin-top:7px"></div>'+
          '<label style="display:block;margin:8px 0"><input type="checkbox" data-stripe-batch-select="'+index+'"> Include this observed invoice in source comparison</label>' : '';
      const compareOption=item.provider==='jira'
        ? '<label style="display:block;margin:8px 0"><input type="checkbox" data-jira-batch-select="'+index+'"> Include this observed Jira record in manual source comparison</label>'
        : '';
      return '<details style="padding:9px 0;border-bottom:1px solid #eceee8" data-record-lane="'+index+'" data-record-resource-ref="'+esc(item.resource_ref||'')+'">'+
        '<summary style="cursor:pointer"><strong>'+esc(item.provider||'Record')+' · '+esc(item.resource_kind||'object')+'</strong>'+
        ' <span class="muted">· '+Number(item.observed_event_count||0)+' observed events, '+
        Number(item.observed_actor_count||0)+' actors, '+Number(item.observed_session_count||0)+' sessions</span></summary>'+
        '<p class="muted">Exact opaque reference: <code>'+esc(item.resource_ref||'')+
        '</code>. No cross-record join, verified handoff or successful business outcome is implied.</p>'+
        '<ol style="margin-top:6px">'+lines+more+'</ol>'+jiraOption+githubOption+stripeOption+compareOption+
        '</details>';
    }).join('');
    host.querySelectorAll('details[data-record-resource-ref]').forEach(node=>{
      const ref=node.dataset.recordResourceRef;node.open=opened.has(ref);
      const jira=node.querySelector('[data-jira-batch-select]'),stripe=node.querySelector('[data-stripe-batch-select]');
      if(jira)jira.checked=checkedJira.has(ref);if(stripe)stripe.checked=checkedStripe.has(ref);
    });
    if(rows.filter(item=>item.provider==='stripe'&&item.resource_kind==='invoice').length>=2){
      const bar=document.createElement('div'),compare=document.createElement('button'),output=document.createElement('div');
      compare.type='button';compare.className='secondary';compare.textContent='Compare selected invoice lifecycles';compare.disabled=true;
      output.setAttribute('role','status');output.className='muted';let batchGeneration=0;
      const selected=()=>[...host.querySelectorAll('[data-stripe-batch-select]:checked')]
        .map(input=>rows[Number(input.dataset.stripeBatchSelect||0)])
        .filter(item=>item&&item.provider==='stripe'&&item.resource_kind==='invoice');
      compare.disabled=selected().length<2||selected().length>8;
      host.querySelectorAll('[data-stripe-batch-select]').forEach(input=>input.addEventListener('change',()=>{
        batchGeneration++;output.replaceChildren();compare.disabled=selected().length<2||selected().length>8;
      }));
      compare.onclick=async()=>{
        const refs=selected().map(item=>item.resource_ref);if(refs.length<2||refs.length>8)return;
        if(!confirm('Read lifecycle timestamp fields for these '+refs.length+' exact observed invoices using your existing Stripe account/restricted read-key opt-in? Invoices remain separate cases; no bank settlement or execution authority is inferred.'))return;
        const attempt=++batchGeneration;compare.disabled=true;output.textContent='Reading explicitly selected invoice lifecycles…';
        try{
          await window.__owgAuthReady;
          const response=await fetch('/v1/process-mining/stripe-selected-invoices',{method:'POST',headers:{'Content-Type':'application/json'},
            body:JSON.stringify({resource_refs:refs,confirm_source_reads:true}),cache:'no-store'});
          const value=await response.json();if(attempt!==batchGeneration)return;
          if(!response.ok)throw new Error('Selected invoice lifecycle read unavailable ('+response.status+').');
          output.replaceChildren();const summary=document.createElement('p');
          summary.textContent=value.projected_record_count+' of '+value.requested_record_count+' selected invoices supplied lifecycle timestamps. '+
            'These remain distinct source cases with partial history; missing data does not prove missing work.';output.appendChild(summary);
          (value.selections||[]).forEach(item=>{const label=document.createElement('p');
            label.textContent='Selected invoice '+item.selection_number+' → '+(item.case_label||'no projected case')+' · '+item.projected_event_count+' lifecycle events.';output.appendChild(label);});
          if(value.process)sourceExplorerButton(output,value.process,'selected Stripe invoices');
        }catch(error){if(attempt===batchGeneration)output.textContent=String(error.message||'Invoice lifecycle comparison unavailable.');}
        finally{if(attempt===batchGeneration)compare.disabled=selected().length<2||selected().length>8;}
      };
      bar.append(compare,output);host.appendChild(bar);
    }
    if(rows.filter(item=>item.provider==='jira').length>=2){
      const bar=document.createElement('div');
      bar.style.cssText='padding:10px 0;border-bottom:1px solid #eceee8';
      const compare=document.createElement('button');
      compare.type='button';
      compare.className='secondary';
      compare.textContent='Compare selected Jira source audits';
      compare.disabled=true;
      const output=document.createElement('div');
      output.setAttribute('role','status');
      output.className='muted';
      output.style.marginTop='8px';
      const selected=()=>[...host.querySelectorAll('[data-jira-batch-select]:checked')]
        .map(input=>rows[Number(input.dataset.jiraBatchSelect||0)])
        .filter(item=>item&&item.provider==='jira');
      compare.disabled=selected().length<2;
      host.querySelectorAll('[data-jira-batch-select]').forEach(checkbox=>{
        checkbox.addEventListener('change',()=>{compare.disabled=selected().length<2;});
      });
      compare.onclick=async()=>{
        const refs=selected().map(item=>String(item.resource_ref||''));
        if(refs.length<2||refs.length>8)return;
        if(!confirm('Read '+refs.length+' exact Jira issue changelogs for a one-time local process comparison? A separate Jira read-only OAuth opt-in is required.'))return;
        compare.disabled=true;
        output.textContent='Reading explicitly selected Jira audit records…';
        try{
          await window.__owgAuthReady;
          const response=await fetch('/v1/process-mining/jira-selected-cases',{
            method:'POST',headers:{'Content-Type':'application/json'},
            body:JSON.stringify({resource_refs:refs,confirm_source_reads:true}),
            cache:'no-store'
          });
          if(!response.ok)throw new Error('Selected Jira audit read unavailable ('+response.status+').');
          const data=await response.json();
          output.replaceChildren();
          const info=document.createElement('p');
          info.textContent=String(data.audited_record_count||0)+' of '+
            String(data.requested_record_count||0)+' selected records supplied eligible source audits; '+
            String(data.partial_audit_record_count||0)+' have partial audit coverage. '+
            'Missing data does not prove missing work.';
          output.appendChild(info);
          const process=data.process;
          if(process){
            sourceExplorerButton(output,process,'Jira');
            const metrics=document.createElement('p');
            metrics.textContent=String(process.variant_count||0)+' observed variants across '+
              String(process.case_count||0)+' distinct source issues. This is not a joined cross-issue business case.';
            output.appendChild(metrics);
            const list=document.createElement('ol');
            (process.variants||[]).slice(0,8).forEach(variant=>{
              const li=document.createElement('li');
              li.textContent=String(variant.case_count||0)+' issue(s): '+
                (variant.observed_path||[]).slice(0,24).join(' → ')+
                (variant.path_truncated?' (path truncated)':'');
              if(!variant.path_truncated){
                const draft=document.createElement('button');draft.type='button';draft.className='secondary';
                draft.textContent='Draft this source variant';
                draft.addEventListener('click',()=>{
                  try{
                    if(!window.owgProcessCatalog?.draftObserved)throw new Error('Process catalog unavailable.');
                    window.owgProcessCatalog.draftObserved({path:variant.observed_path,count:variant.case_count,
                      basis:'selected_source_audit',partial:!data.all_selected_source_audits_complete,evidenceRefs:[]});
                  }catch(error){output.appendChild(document.createTextNode(String(error.message||'Could not draft source variant.')));}
                });li.appendChild(draft);
              }
              list.appendChild(li);
            });
            output.appendChild(list);
          }
          const warning=document.createElement('p');
          warning.textContent='Audit events are source-reported, not company policy, customer success, or authorization for an AI agent.';
          output.appendChild(warning);
        }catch(error){output.textContent=String(error?.message||'Audit comparison unavailable.');}
        finally{compare.disabled=selected().length<2;}
      };
      bar.append(compare,output);
      host.prepend(bar);
    }
    host.querySelectorAll('[data-jira-process]').forEach(button=>{
      button.onclick=async()=>{
        const index=Number(button.dataset.jiraProcess||0);
        const item=rows[index];
        const result=host.querySelector('[data-jira-process-result="'+index+'"]');
        if(!result||!item||item.provider!=='jira')return;
        if(!confirm('Read Jira source audit for this exact observed issue? This requires a separately enabled Jira OAuth read-only source connection.'))return;
        button.disabled=true;
        result.replaceChildren(document.createTextNode('Reading bounded Jira issue audit…'));
        try{
          await window.__owgAuthReady;
          const params=new URLSearchParams({
            resource_ref:String(item.resource_ref||''),
            confirm_source_read:'true'
          });
          const response=await fetch('/v1/process-mining/jira-case?'+params,{cache:'no-store'});
          if(!response.ok)throw new Error('Jira audit read unavailable ('+response.status+').');
          const data=await response.json();
          if(data.availability!=='source_audit'||!data.process){
            result.textContent='No eligible opted-in Jira issue changelog available ('+
              String(data.availability||'unavailable')+'). No unobserved work can be inferred.';
            return;
          }
          const process=data.process;
          result.replaceChildren();
          sourceExplorerButton(result,process,'Jira');
          result.appendChild(document.createTextNode(
            Number(process.input_rows||0)+' Jira-audited status/assignee events. '+
            (data.source_audit_complete?'Source audit page complete.':'Source audit is partial; earlier changes may be missing.')
          ));
          const list=document.createElement('ol');
          const example=(process.variants||[])[0]?.observed_path||[];
          example.slice(0,24).forEach(step=>{
            const li=document.createElement('li');li.textContent=String(step||'');
            list.appendChild(li);
          });
          result.appendChild(list);
          const interpretation=document.createElement('p');
          interpretation.textContent='These are provider-reported audit actions, not employee task acceptance, business policy, customer success or agent authorization.';
          result.appendChild(interpretation);
        }catch(error){
          result.textContent=String(error?.message||'The source audit was unavailable.');
        }finally{button.disabled=false;}
      };
    });
    host.querySelectorAll('[data-github-process]').forEach(button=>{
      button.onclick=async()=>{
        const item=rows[Number(button.dataset.githubProcess||0)];
        const result=host.querySelector('[data-github-process-result="'+button.dataset.githubProcess+'"]');
        if(!item||!result||item.provider!=='github'||item.resource_kind!=='pull_request')return;
        if(!confirm('Read a bounded review/lifecycle projection for this exact observed pull request? This requires your separate existing GitHub source-status opt-in and local GitHub CLI login.'))return;
        button.disabled=true;result.textContent='Reading selected GitHub source history…';
        try{
          await window.__owgAuthReady;
          const response=await fetch('/v1/process-mining/github-selected-cases',{method:'POST',headers:{'Content-Type':'application/json'},
            body:JSON.stringify({resource_refs:[item.resource_ref],confirm_source_reads:true}),cache:'no-store'});
          if(!response.ok)throw new Error('GitHub source history unavailable ('+response.status+').');
          const data=await response.json();result.replaceChildren();
          result.appendChild(document.createTextNode(data.process?
            data.process.input_rows+' supported review/lifecycle events. This is a partial source projection, not a complete business-case history.':
            'No eligible source history is available. Missing data does not prove missing work.'));
          if(data.process)sourceExplorerButton(result,data.process,'GitHub');
        }catch(error){result.textContent=String(error.message||'GitHub source projection unavailable.');}
        finally{button.disabled=false;}
      };
    });
    host.querySelectorAll('[data-stripe-process]').forEach(button=>{
      button.onclick=async()=>{
        const item=rows[Number(button.dataset.stripeProcess||0)];
        const result=host.querySelector('[data-stripe-process-result="'+button.dataset.stripeProcess+'"]');
        if(!item||!result||item.provider!=='stripe'||item.resource_kind!=='invoice')return;
        if(!confirm('Read lifecycle timestamp fields for this exact observed invoice? Your existing Stripe restricted read-key/account opt-in is required. This is partial lifecycle evidence, not a full audit, bank settlement or agent authority.'))return;
        button.disabled=true;result.textContent='Reading selected invoice lifecycle…';
        try{
          await window.__owgAuthReady;
          const response=await fetch('/v1/process-mining/stripe-selected-invoices',{method:'POST',headers:{'Content-Type':'application/json'},
            body:JSON.stringify({resource_refs:[item.resource_ref],confirm_source_reads:true}),cache:'no-store'});
          if(!response.ok)throw new Error('Invoice lifecycle unavailable ('+response.status+').');
          const value=await response.json();result.replaceChildren();
          result.appendChild(document.createTextNode(value.process?value.process.input_rows+
            ' provider-reported lifecycle timestamps. Partial source history; elapsed gaps are not employee labor or verified waiting.':
            'No eligible lifecycle timestamps are available. Missing timestamps do not prove missing work.'));
          if(value.invalid_timestamp_field_count||value.chronology_conflict_record_count)result.appendChild(document.createTextNode(' '+
            value.invalid_timestamp_field_count+' invalid timestamp fields and '+value.chronology_conflict_record_count+' conflicting records were omitted.'));
          if(value.process)sourceExplorerButton(result,value.process,'Stripe invoice');
        }catch(error){result.textContent=String(error.message||'Invoice lifecycle projection unavailable.');}
        finally{button.disabled=false;}
      };
    });
  }

  function selectedIds(index){
    return [...document.querySelectorAll(`#workflowEvidenceRunList input[data-family-index="${index}"]:checked`)].map(input=>input.value);
  }

  function aiRequest(ids){
    const joined=ids.join(',');
    return `Draft a reusable skill or procedure from these OpenWorkGraph examples. Use get_workflow_evidence(execution_ids="${joined}") as the evidence bundle. Reconstruct the outcome from canonical evidence rather than trusting a derived workflow label; distinguish repeated observations from variations using support/provenance; prefer current authorized connectors/APIs/tools over replaying human clicks; ask me about missing business rules, escalation criteria, source-of-truth choices, and approval boundaries; do not infer permission from repetition or invent clipboard values; draft an agent-neutral procedure first and adapt it to your supported skill format only after the procedure is clear. Do not execute the historical workflow against live systems unless I separately authorize that.`;
  }

  function updateSelectionActions(index){
    const ids=selectedIds(index);
    const count=document.querySelector('#workflowEvidenceSelectedCount');
    if(count) count.textContent=`${ids.length} run${ids.length===1?'':'s'} selected`;
    document.querySelectorAll('[data-workflow-selection-action]').forEach(button=>button.disabled=!ids.length);
  }

  async function downloadEvidence(index,representation){
    const ids=selectedIds(index); if(!ids.length) return;
    const query=new URLSearchParams({execution_ids:ids.join(','),representation,archive:'true'});
    try{
      await window.__owgAuthReady;
      const response=await fetch(`/v1/workflow-evidence/export?${query.toString()}`,{cache:'no-store'});
      if(!response.ok){
        let detail='Could not export workflow evidence.';
        try{detail=String((await response.clone().json())?.detail||detail);}catch(_){}
        throw new Error(detail);
      }
      const blob=await response.blob();
      const href=URL.createObjectURL(blob);
      const anchor=document.createElement('a');
      anchor.href=href;
      anchor.download='openworkgraph-workflow-evidence.zip';
      anchor.style.display='none';
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      setTimeout(()=>URL.revokeObjectURL(href),5000);
      if(typeof window.toast==='function') window.toast(`${representation==='redacted'?'Redacted':'Stored'} workflow evidence exported.`);
    }catch(error){
      if(typeof window.openModal==='function') window.openModal('Export unavailable','Local security',`<p>${esc(error?.message||'Could not authorize this export.')}</p><div class="note">If OpenWorkGraph restarted, reopen the dashboard from the current launcher and try again.</div>`);
    }
  }

  function openReview(index){
    const item=families[index];
    if(!item) return;
    const runs=item.executions||[];
    const rows=runs.map(run=>{
      const start=run.started_at?new Date(run.started_at).toLocaleString():'Time unavailable';
      const actor=String(run.actor_kind||'observed');
      const outcome=String(run.outcome_status||'unknown').replace(/_/g,' ');
      return `<label style="display:flex;gap:10px;align-items:flex-start;padding:10px 0;border-bottom:1px solid #eceee8;cursor:pointer">
        <input type="checkbox" data-family-index="${index}" value="${esc(run.execution_id||'')}" checked style="width:18px;height:18px;margin-top:2px">
        <span><strong>${esc(start)}</strong><span class="muted"> · ${esc(actor)} · ${esc(outcome)}</span><div class="muted mono" style="margin-top:3px">${esc(run.execution_id||'')}</div></span>
      </label>`;
    }).join('');
    const body=`
      <p><strong>Select the examples your AI should learn from.</strong> OWG's grouping is only a suggestion; uncheck anything that does not belong.</p>
      <div class="note"><strong>What the AI receives</strong><div class="muted" style="margin-top:4px">The evidence bundle contains bounded canonical evidence plus support-counted structural observations, resource types, copy/paste linkage, timing and provenance. With MCP, your AI-context setting controls Redacted vs Full context. Manual export uses the Redacted or Stored choice below. OWG does not write the skill.</div></div>
      <div id="workflowEvidenceRunList" style="margin-top:10px;max-height:310px;overflow:auto">${rows||'<div class="muted">No selectable executions were returned.</div>'}</div>
      <div class="muted" id="workflowEvidenceSelectedCount" style="margin-top:8px"></div>
      <div class="modal-actions">
        <button type="button" data-workflow-selection-action="copy">Copy request for connected AI</button>
        <button type="button" class="secondary" data-workflow-selection-action="redacted">Export redacted evidence</button>
        <button type="button" class="secondary" data-workflow-selection-action="stored">Export stored evidence</button>
      </div>
      <div class="muted" style="margin-top:8px"><strong>Redacted</strong> is recommended for upload/share. <strong>Stored</strong> means the local privacy-hardened representation, not pre-privacy capture; review it before sharing outside its intended context.</div>`;
    if(typeof window.openModal==='function') window.openModal('Draft a skill with your AI','Evidence, not inference',body);
    document.querySelectorAll(`#workflowEvidenceRunList input[data-family-index="${index}"]`).forEach(input=>input.onchange=()=>updateSelectionActions(index));
    const copy=document.querySelector('[data-workflow-selection-action="copy"]');
    const redacted=document.querySelector('[data-workflow-selection-action="redacted"]');
    const stored=document.querySelector('[data-workflow-selection-action="stored"]');
    if(copy) copy.onclick=()=>{
      const ids=selectedIds(index); if(!ids.length) return;
      const text=aiRequest(ids);
      if(typeof window.copyText==='function') window.copyText(text,copy);
      else navigator.clipboard?.writeText(text);
      if(typeof window.toast==='function') window.toast('Copied. Paste this into any connected AI; with OWG MCP it can fetch the evidence itself.');
    };
    if(redacted) redacted.onclick=()=>downloadEvidence(index,'redacted');
    if(stored) stored.onclick=()=>{
      if(confirm('Export the stored privacy-hardened representation? Redacted is safer for sharing outside your intended context.')) downloadEvidence(index,'stored');
    };
    updateSelectionActions(index);
  }

  async function loadReconstructionReview(){
    const host=ensureCard()?.querySelector('#reconstructionReviewResults');
    const button=ensureCard()?.querySelector('#loadReconstructionReview');
    if(!host||!button)return;
    const generation=++reconstructionReviewGeneration;
    button.disabled=true;
    host.textContent='Checking saved-history permission and reading bounded evidence…';
    try{
      await window.__owgAuthReady;
      if(generation!==reconstructionReviewGeneration)return;
      const response=await fetch('/v1/history/reconstruction-review',{cache:'no-store'});
      if(generation!==reconstructionReviewGeneration)return;
      if(response.status===403){
        host.textContent='Access denied or grant expired. Enable all-saved AI history access explicitly in History settings, then retry.';
        return;
      }
      if(!response.ok)throw new Error('Reconstruction review unavailable ('+response.status+').');
      const data=await response.json();
      if(generation!==reconstructionReviewGeneration)return;
      const review=data.review||{};
      if(data.derived!==true||data.authoritative!==false||review.no_case_identity_inferred!==true)
        throw new Error('Unexpected review contract');
      const rows=Array.isArray(review.event_reviews)?review.event_reviews:[];
      const warning=review.coverage_incomplete?'Evidence scan incomplete; unlisted events have unknown assignments.':'Unlisted events have unknown assignments; absence from this review is not proof of no case.';
      host.innerHTML='<p class="muted">'+esc(rows.length)+' event observations for review. '+esc(warning)+'</p>'+
        rows.slice(0,100).map(row=>{
          const pairs=Array.isArray(row.candidate_resource_pairs)?row.candidate_resource_pairs:[];
          // Review queue encodes each pointer as [provider, resource_kind, resource_ref].
          // Do not treat these tuples as objects: that hides the actual provenance.
          const candidates=pairs.map(pair=>Array.isArray(pair)?pair.map(ref=>
            Array.isArray(ref)&&ref.length===3
              ? esc(ref.map(part=>String(part)).join(' / '))
              : '[invalid provenance]').join(' + '):'[invalid candidate]').join(' OR ');
          return '<details style="padding:8px 0;border-top:1px solid #eceee8"><summary>'+
            esc(row.window||'')+' · '+esc(row.event_id||'')+' · '+
            esc(row.review_status==='ambiguous_multiple_pairs'?'Ambiguous: multiple candidates':'Observed pair, unconfirmed')+
            '</summary><p class="muted">Candidate observations (not verified cases): '+candidates+'</p></details>';
        }).join('')+(rows.length>100?'<p class="muted">Only first 100 review rows shown. Narrow evidence in source tools for deeper inspection.</p>':'');
    }catch(error){
      if(generation!==reconstructionReviewGeneration)return;
      host.textContent=String(error.message||'Reconstruction review unavailable.');
    }finally{
      // Stale responses cannot alter controls belonging to a newer request.
      if(generation===reconstructionReviewGeneration)button.disabled=false;
    }
  }

  async function refresh(){
    ensureCard();
    removeOldPlaceholderActions();
    // Refresh invalidates pending responses too, not only currently rendered evidence.
    reconstructionReviewGeneration++;
    ensureCard()?.querySelector('#reconstructionReviewResults')?.replaceChildren();
    const inspectButton=ensureCard()?.querySelector('#loadReconstructionReview');
    if(inspectButton)inspectButton.disabled=false;
    const active=document.querySelector('[role="tab"][aria-selected="true"]')?.dataset.tab;
    if(active!=='overview'||loading) return;
    loading=true;
    const button=document.querySelector('#refreshWorkflowEvidence');
    if(button){button.disabled=true;button.textContent='Refreshing…';}
    try{
      await window.__owgAuthReady;
      const response=await fetch('/v1/workflow-evidence/families?min_runs=2&limit=20',{cache:'no-store'});
      if(!response.ok) throw new Error('workflow evidence unavailable');
      const payload=await response.json();
      families=Array.isArray(payload.families)?payload.families:[];
      recordLanes=Array.isArray(payload.record_case_lanes?.lanes)?payload.record_case_lanes.lanes:[];
      recordLaneCoverageLimited=!!payload.source_limit_reached;
      renderFamilies();
      renderRecordLanes();
    }catch(_){
      families=[];
      recordLanes=[];
      recordLaneCoverageLimited=false;
      renderRecordLanes();
      const host=ensureCard()?.querySelector('#workflowEvidenceCandidates');
      if(host) host.innerHTML='<div class="muted">Workflow evidence examples are unavailable right now. Stored/Redacted evidence export and canonical MCP trace access are unchanged.</div>';
    }finally{
      loading=false;
      const current=document.querySelector('#refreshWorkflowEvidence');
      if(current){current.disabled=false;current.textContent='Refresh examples';}
    }
  }

  const observer=new MutationObserver(()=>{ensureCard();removeOldPlaceholderActions();});
  function install(){
    ensureCard();
    const overview=document.querySelector('#panel-overview');
    if(overview) observer.observe(overview,{childList:true,subtree:true});
    document.querySelector('#tab-overview')?.addEventListener('click',()=>setTimeout(refresh,0));
    refresh();
  }
  window.refreshWorkflowEvidenceDrafting=refresh;
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',install); else install();
})();
