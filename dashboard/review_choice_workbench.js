/* Local authenticated reviewer choice workbench. No packet uploads or action grants. */
(() => {
  'use strict';
  const node=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n;};
  function build(){
    const panel=document.getElementById('panel-evidence');
    if(!panel||document.getElementById('owgReviewChoiceWorkbench'))return;
    const card=node('section');card.className='card';card.id='owgReviewChoiceWorkbench';
    const heading=node('h2','Review a handoff choice');
    const intro=node('p','Inspect a recorded opportunity and choose an exact project for human review. This does not authorize an agent, read a provider, or verify a business outcome.');
    intro.className='muted';
    const label=node('label','Opportunity ID');const input=node('input');input.id='owgReviewChoiceId';input.maxLength=128;label.htmlFor=input.id;
    const load=node('button','Inspect choices');load.type='button';
    const status=node('p','Enter an existing opportunity ID.');status.setAttribute('role','status');status.setAttribute('aria-live','polite');
    const results=node('div');const choice=node('select');choice.setAttribute('aria-label','Exact project for human review');
    const review=node('button','Review selected project');review.type='button';review.disabled=true;
    const details=node('div');let snapshot=null;let generation=0;
    // A review is bound to the exact choice; switching choices must invalidate it.
    choice.addEventListener('change',()=>{generation++;details.replaceChildren();review.disabled=!snapshot;status.textContent='Project changed. Review the newly selected export before proceeding.';});
    const clear=()=>{snapshot=null;choice.replaceChildren();results.replaceChildren();details.replaceChildren();review.disabled=true;};
    const validProjects=(projects,revision)=>Array.isArray(projects)&&projects.length<=64&&
      new Set(projects.map(p=>p.project_id)).size===projects.length&&
      projects.every(p=>typeof p.project_id==='string'&&p.project_id.length>0&&
        /^[a-f0-9]{64}$/i.test(p.spec_sha256)&&/^[a-f0-9]{64}$/i.test(p.archive_sha256)&&
        Number.isSafeInteger(p.idea_revision)&&p.idea_revision>=0&&p.idea_revision<=revision&&
        Array.isArray(p.blockers)&&p.blockers.every(b=>typeof b==='string')&&
        p.execution_authorized===false&&p.review_required===true);
    input.addEventListener('input',()=>{generation++;clear();load.disabled=false;status.textContent='Selection changed. Inspect again before reviewing.';});
    async function request(path){
      await window.__owgAuthReady;
      const response=await fetch(path,{cache:'no-store'});
      if(!response.ok)throw new Error('Review inspection unavailable ('+response.status+').');
      return response.json();
    }
    load.onclick=async()=>{
      const id=input.value.trim();const current=++generation;clear();
      if(!id){status.textContent='Enter an opportunity ID.';return;}
      load.disabled=true;status.textContent='Inspecting current local records…';
      try{
        const data=await request('/v1/review-choice-workbench/'+encodeURIComponent(id));
        if(current!==generation)return;
        if(data.format!=='openworkgraph.review-choices.v1'||data.idea?.idea_id!==id||
           !validProjects(data.projects,data.idea?.revision)||!/^[a-f0-9]{64}$/i.test(data.project_set_sha256)||data.projects_truncated||data.execution_authorized!==false||
           data.source_read_authorized!==false||data.verified_business_outcomes!==false||
           !Number.isSafeInteger(data.idea?.revision)||data.idea.revision<0)
          throw new Error('Incomplete or inconsistent review basis.');
        snapshot=data;
        results.append(node('p','Opportunity revision '+data.idea.revision+' · '+data.idea.state+' · saved process '+data.process_status));
        for(const p of data.projects){const opt=node('option',p.project_id+' · idea revision '+p.idea_revision);opt.value=p.project_id;choice.append(opt);}
        if(!data.projects.length)results.append(node('p','No recorded project export. Export a reviewed project in the automation pipeline first.'));
        else {results.append(choice,review);review.disabled=false;}
        status.textContent='Choose an exact export; review is read-only.';
      }catch(e){if(current===generation)status.textContent=e.message;}
      finally{if(current===generation)load.disabled=false;}
    };
    review.onclick=async()=>{
      const id=input.value.trim(),projectId=choice.value,selected=snapshot?.projects.find(p=>p.project_id===projectId);
      if(!selected)return;
      const current=++generation;review.disabled=true;details.replaceChildren();status.textContent='Rechecking current revisions…';
      try{
        const fresh=await request('/v1/review-choice-workbench/'+encodeURIComponent(id));
        if(current!==generation||choice.value!==projectId||input.value.trim()!==id)return;
        const candidate=fresh.projects?.find(p=>p.project_id===projectId);
        if(fresh.format!=='openworkgraph.review-choices.v1'||fresh.idea?.idea_id!==id||
           fresh.execution_authorized!==false||fresh.source_read_authorized!==false||
           fresh.verified_business_outcomes!==false||!validProjects(fresh.projects,fresh.idea?.revision)||
           fresh.projects_truncated||fresh.project_set_sha256!==snapshot.project_set_sha256||fresh.idea?.revision!==snapshot.idea.revision||
           fresh.idea?.state!==snapshot.idea.state||
           fresh.process_status!==snapshot.process_status||
           JSON.stringify(fresh.process_reference)!==JSON.stringify(snapshot.process_reference)||
           JSON.stringify(fresh.dataset_origins)!==JSON.stringify(snapshot.dataset_origins)||
           fresh.dataset_origin_check_available!==snapshot.dataset_origin_check_available||!candidate||
           JSON.stringify(candidate)!==JSON.stringify(selected)||
           JSON.stringify(fresh.projects)!==JSON.stringify(snapshot.projects)){
          clear();status.textContent='Review basis changed. Inspect again before choosing.';return;
        }
        details.append(node('h3','Human review · exact recorded project'),node('p','Project '+projectId),
          node('p','Specification SHA-256: '+selected.spec_sha256),
          node('p','Archive SHA-256: '+selected.archive_sha256));
        // Display the actual provenance bound to this review basis, not just
        // export hashes. Render source-provided values only as inert text.
        const provenance=node('section');
        provenance.setAttribute('aria-label','Recorded workflow and dataset provenance');
        const process=snapshot.process_reference;
        provenance.append(node('h4','Recorded workflow provenance'),
          node('p','Process status: '+String(snapshot.process_status)),
          node('p','Workflow ID: '+String(process?.workflow_id??'not recorded')),
          node('p','Workflow revision: '+String(process?.revision??'not recorded')),
          node('p','Workflow content SHA-256: '+String(process?.content_sha256??'not recorded')));
        const origins=node('ul');
        const datasets=Array.isArray(snapshot.dataset_origins)?snapshot.dataset_origins:[];
        if(!datasets.length)origins.append(node('li','No dataset origin linked'));
        for(const origin of datasets.slice(0,64)){
          origins.append(node('li','Origin status: '+String(origin?.status??'unknown')+
            ' · source SHA-256: '+String(origin?.source_content_sha256??'not recorded')+
            ' · selection SHA-256: '+String(origin?.selection_sha256??'not recorded')));
        }
        provenance.append(node('p','Dataset origin records: '+datasets.length),origins);
        details.append(provenance);
        const blockers=node('ul');
        for(const blocker of selected.blockers)blockers.append(node('li',blocker.replaceAll('_',' ')));
        blockers.append(node('li','Independent execution and business outcomes remain unverified'));
        details.append(node('p','Outstanding review requirements:'),blockers,
          node('p','This selection is not an execution approval or a provider source read.'));
        const confirm=node('button','Revalidate review basis on server');confirm.type='button';
        confirm.onclick=async()=>{
          const token=++generation;confirm.disabled=true;
          status.textContent='Checking exact export against current local records…';
          try{
            await window.__owgAuthReady;
            const response=await fetch('/v1/review-choice-workbench/'+encodeURIComponent(id)+'/preflight',{
              method:'POST',cache:'no-store',headers:{'Content-Type':'application/json'},
              body:JSON.stringify({project_id:projectId,project_set_sha256:snapshot.project_set_sha256,idea_revision:snapshot.idea.revision,idea_state:snapshot.idea.state,
                spec_sha256:selected.spec_sha256,archive_sha256:selected.archive_sha256,
                process_status:snapshot.process_status,process_reference:snapshot.process_reference,
                dataset_origins:snapshot.dataset_origins,
                dataset_origin_check_available:snapshot.dataset_origin_check_available,
                blockers:selected.blockers})
            });
            if(token!==generation||choice.value!==projectId||input.value.trim()!==id)return;
            if(!response.ok)throw new Error('Server review preflight refused ('+response.status+').');
            const result=await response.json();
            // A JSON body may resolve after the operator changes the opportunity or export.
            // Never mount review/approval controls from an obsolete preflight.
            if(token!==generation||choice.value!==projectId||input.value.trim()!==id)return;
            if(result.format!=='openworkgraph.review-preflight.v1'||result.idea_id!==id||
               result.idea_revision!==snapshot.idea.revision||result.project_id!==projectId||
               result.project_set_sha256!==snapshot.project_set_sha256||
               result.spec_sha256!==selected.spec_sha256||result.archive_sha256!==selected.archive_sha256||
               result.execution_authorized!==false||result.source_read_authorized!==false||
               result.verified_business_outcomes!==false||result.review_required!==true||
               JSON.stringify(result.blockers)!==JSON.stringify(selected.blockers))
              throw new Error('Inconsistent server review evidence.');
            // Continue into the existing authenticated pipeline decision UI, not a
            // second approval implementation. Preflight is non-authorizing; the
            // pipeline requires its own current-revision check on any decision.
            const consentLabel=node('label');const consent=node('input');consent.type='checkbox';consent.setAttribute('aria-label','Confirm exact reviewed project before handoff');consentLabel.append(consent,node('span',' I inspected this project and understand approval does not authorize execution.'));const continueReview=node('button','Open opportunity decision and handoff');continueReview.type='button';continueReview.disabled=true;let consentEpoch=0,notesEpoch=0;consent.addEventListener('change',()=>{consentEpoch++;updateContinue();});
            continueReview.onclick=async()=>{
              if(token!==generation||choice.value!==projectId||input.value.trim()!==id||continueReview.disabled||!reviewReady())return;
              const pipelineCard=document.getElementById('owgPipelineCard');
              if(!pipelineCard){status.textContent='Automation pipeline unavailable. Reopen the dashboard and inspect again.';return;}
              // The opportunity can change after the first preflight. Revalidate
              // immediately before crossing into the decision surface, fail closed.
              const startedConsentEpoch=consentEpoch,startedNotesEpoch=notesEpoch;
              handoffPending=true;updateContinue();
              status.textContent='Rechecking current evidence before opening the decision…';
              try{
                await window.__owgAuthReady;
                const response=await fetch('/v1/review-choice-workbench/'+encodeURIComponent(id)+'/reviewed-handoff-preflight',{
                  method:'POST',cache:'no-store',headers:{'Content-Type':'application/json'},
                  body:JSON.stringify({project_id:projectId,project_set_sha256:snapshot.project_set_sha256,idea_revision:snapshot.idea.revision,idea_state:snapshot.idea.state,
                    spec_sha256:selected.spec_sha256,archive_sha256:selected.archive_sha256,
                    process_status:snapshot.process_status,process_reference:snapshot.process_reference,
                    dataset_origins:snapshot.dataset_origins,
                    dataset_origin_check_available:snapshot.dataset_origin_check_available,
                    blockers:selected.blockers})
                });
                if(token!==generation||choice.value!==projectId||input.value.trim()!==id)return;
                if(!response.ok)throw new Error('Decision preflight refused ('+response.status+').');
                const result=await response.json();
                // Parsing a delayed response is another async boundary: the user may
                // have changed the selected opportunity, review or consent meanwhile.
                // A different selection owns the screen now, so stay silent. A changed
                // consent or review falls through to the check below, which fails closed
                // and tells the person the decision review expired.
                if(token!==generation||choice.value!==projectId||input.value.trim()!==id||
                   !reviewStillSelected())return;
                if(result.format!=='openworkgraph.reviewed-handoff-preflight.v1'||
                   result.idea_id!==id||result.project_id!==projectId||
                   result.idea_revision!==snapshot.idea.revision||
                   result.spec_sha256!==selected.spec_sha256||
                   result.archive_sha256!==selected.archive_sha256||
                   result.project_set_sha256!==snapshot.project_set_sha256||
                   !Number.isSafeInteger(result.review_revision)||result.review_revision!==reviewRevision||
                   result.human_review_approved!==true||result.execution_authorized!==false||
                   result.source_read_authorized!==false||!consent.checked||consentEpoch!==startedConsentEpoch||
                   notesEpoch!==startedNotesEpoch||!reviewTrusted||currentDecision!=='approved'||notes.value!==savedNotes||reviewPending)
                  throw new Error('Decision evidence changed.');
                currentDecision='handoff-completed';consent.checked=false;updateContinue();
                window.dispatchEvent(new CustomEvent('owg-pipeline-open',{detail:{idea_id:id,project_id:projectId,idea_revision:snapshot.idea.revision,idea_state:snapshot.idea.state,review_revision:result.review_revision,spec_sha256:selected.spec_sha256,archive_sha256:selected.archive_sha256,review_basis:{project_id:projectId,project_set_sha256:snapshot.project_set_sha256,idea_revision:snapshot.idea.revision,idea_state:snapshot.idea.state,spec_sha256:selected.spec_sha256,archive_sha256:selected.archive_sha256,process_status:snapshot.process_status,process_reference:snapshot.process_reference,dataset_origins:snapshot.dataset_origins,dataset_origin_check_available:snapshot.dataset_origin_check_available,blockers:selected.blockers}}}));
                pipelineCard.scrollIntoView({block:'start',behavior:'auto'});
                status.textContent='Opened reviewed opportunity decision. Human approval verified; no agent execution access was granted.';
              }catch(e){
                if(token===generation){clear();status.textContent='Decision review expired. Inspect again. '+e.message;}
              }finally{handoffPending=false;updateContinue();}
            };
            // Durable human review is a separate, non-executing decision.
            const notes=node('textarea');notes.maxLength=2000;notes.setAttribute('aria-label','Human review notes');
            const reviewState=node('p','Loading saved review…');reviewState.setAttribute('role','status');
            const saveDraft=node('button','Save review draft');
            const approve=node('button','Approve reviewed choice');
            const revoke=node('button','Revoke reviewed choice');
            for(const b of [saveDraft,approve,revoke])b.type='button';
            const reviewPath='/v1/review-choice-workbench/'+encodeURIComponent(id)+'/review';
            let reviewRevision=0,currentDecision='unreviewed',savedNotes='',reviewPending=false,handoffPending=false,reviewTrusted=false;
            const reviewReady=()=>consent.checked&&reviewTrusted&&!reviewPending&&!handoffPending&&
              currentDecision==='approved'&&notes.value===savedNotes&&reviewStillSelected();
            const updateContinue=()=>{continueReview.disabled=!reviewReady();};
            notes.addEventListener('input',()=>{notesEpoch++;updateContinue();});
            // A pending read must never overwrite a later save/revoke result.
            // Disable mutation until the authoritative revision has loaded.
            let reviewRequestGeneration=0;
            for(const b of [saveDraft,approve,revoke])b.disabled=true;
            // Async review state belongs to the inspected choice, not to a later selection.
            const reviewGeneration=token;
            const reviewStillSelected=()=>reviewGeneration===generation&&
              input.value.trim()===id&&choice.value===projectId;
            const basis={project_id:projectId,project_set_sha256:snapshot.project_set_sha256,
              idea_revision:snapshot.idea.revision,idea_state:snapshot.idea.state,
              spec_sha256:selected.spec_sha256,archive_sha256:selected.archive_sha256,
              process_status:snapshot.process_status,process_reference:snapshot.process_reference,
              dataset_origins:snapshot.dataset_origins,
              dataset_origin_check_available:snapshot.dataset_origin_check_available,blockers:selected.blockers};
            async function refreshReview(){
              // An uncertain write must never inherit a previously trusted approval.
              reviewTrusted=false;consent.checked=false;updateContinue();
              const requestGeneration=++reviewRequestGeneration;
              const response=await fetch(reviewPath+'/'+encodeURIComponent(projectId),{cache:'no-store'});
              if(!response.ok)throw new Error('Review state unavailable ('+response.status+').');
              const state=await response.json();
              if(!reviewStillSelected()||requestGeneration!==reviewRequestGeneration)return;
              if(state.execution_authorized!==false||state.project_id!==projectId||!Number.isSafeInteger(state.revision)||state.revision<0||!['unreviewed','draft','approved','revoked'].includes(state.decision))throw new Error('Invalid review state');
              reviewRevision=state.revision;notes.value=state.reviewer_notes||'';
              savedNotes=notes.value;currentDecision=state.decision;reviewPending=false;reviewTrusted=true;consent.checked=false;updateContinue();
              reviewState.textContent='Saved review: '+state.decision+' (revision '+state.revision+'). No agent access granted.';
              for(const b of [saveDraft,approve,revoke])b.disabled=false;
            }
            async function persistReview(decision){
              if(!reviewStillSelected())return;
              ++reviewRequestGeneration;
              reviewPending=true;reviewTrusted=false;consent.checked=false;updateContinue();
              for(const b of [saveDraft,approve,revoke])b.disabled=true;
              const submittedNotes=notes.value,submittedNotesEpoch=notesEpoch;
              try{
                const response=await fetch(reviewPath,{method:'POST',cache:'no-store',
                  headers:{'Content-Type':'application/json'},
                  body:JSON.stringify({basis,expected_review_revision:reviewRevision,decision,reviewer_notes:submittedNotes})});
                if(!response.ok)throw new Error('Review save refused ('+response.status+'); re-inspect or reload.');
                const state=await response.json();
                if(!reviewStillSelected())return;
                if(state.execution_authorized!==false||state.project_id!==projectId||state.decision!==decision||!Number.isSafeInteger(state.revision)||state.revision!==reviewRevision+1)throw new Error('Invalid saved review');
                reviewRevision=state.revision;currentDecision=decision;savedNotes=submittedNotes;
                // Edits made while the request was in flight are not part of this approval.
                reviewTrusted=notesEpoch===submittedNotesEpoch&&notes.value===submittedNotes;
                reviewState.textContent=reviewTrusted
                  ? 'Saved '+decision+' at revision '+reviewRevision+'. This does not authorize execution.'
                  : 'Saved '+decision+' at revision '+reviewRevision+', but notes changed during save. Reload or save again before handoff.';
              }catch(e){
                if(reviewStillSelected()){
                  reviewState.textContent=e.message+' Reloading authoritative review revision…';
                  try{await refreshReview();}
                  catch(refreshError){
                    reviewState.textContent='Review state uncertain. Inspect again before editing: '+refreshError.message;
                    for(const b of [saveDraft,approve,revoke])b.disabled=true;
                  }
                }
              }finally{
                // A failed refresh keeps controls disabled; only a verified state
                // may re-enable them. Do not resurrect a superseded selection.
                if(!reviewStillSelected())for(const b of [saveDraft,approve,revoke])b.disabled=true;
                else if(reviewState.textContent.startsWith('Saved ')||reviewState.textContent.startsWith('Review revoked'))
                  for(const b of [saveDraft,approve,revoke])b.disabled=false;
                reviewPending=false;updateContinue();
              }
            }
            saveDraft.onclick=()=>persistReview('draft');
            approve.onclick=()=>persistReview('approved');
            revoke.onclick=async()=>{
              if(!reviewStillSelected()||reviewRevision<1)return;
              ++reviewRequestGeneration;
              reviewPending=true;reviewTrusted=false;consent.checked=false;updateContinue();
              // Revocation must work when evidence has changed since approval.
              // Never depend on the stale-basis preflight for withdrawing consent.
              for(const b of [saveDraft,approve,revoke])b.disabled=true;
              try{
                const response=await fetch(reviewPath+'/'+encodeURIComponent(projectId)+'/revoke',{
                  method:'POST',cache:'no-store',headers:{'Content-Type':'application/json'},
                  body:JSON.stringify({expected_review_revision:reviewRevision})});
                if(!response.ok)throw new Error('Revocation refused ('+response.status+'); reload review state.');
                const state=await response.json();
                if(!reviewStillSelected())return;
                if(state.decision!=='revoked'||state.execution_authorized!==false||
                   state.project_id!==projectId||state.revision!==reviewRevision+1)
                  throw new Error('Invalid revocation response');
                reviewRevision=state.revision;currentDecision='revoked';savedNotes=notes.value;reviewTrusted=true;
                reviewState.textContent='Review revoked at revision '+reviewRevision+'. No agent access granted.';
              }catch(e){
                if(reviewStillSelected()){
                  reviewState.textContent=e.message+' Reloading authoritative review revision…';
                  try{await refreshReview();}
                  catch(refreshError){
                    reviewState.textContent='Review state uncertain. Inspect again before editing: '+refreshError.message;
                    for(const b of [saveDraft,approve,revoke])b.disabled=true;
                  }
                }
              }finally{
                // A failed refresh keeps controls disabled; only a verified state
                // may re-enable them. Do not resurrect a superseded selection.
                if(!reviewStillSelected())for(const b of [saveDraft,approve,revoke])b.disabled=true;
                else if(reviewState.textContent.startsWith('Saved ')||reviewState.textContent.startsWith('Review revoked'))
                  for(const b of [saveDraft,approve,revoke])b.disabled=false;
                reviewPending=false;updateContinue();
              }
            };
            details.append(node('h3','Record human review'),notes,saveDraft,approve,revoke,reviewState);
            refreshReview().catch(e=>{if(reviewStillSelected()){reviewState.textContent=e.message;for(const b of [saveDraft,approve,revoke])b.disabled=true;}});
            details.append(consentLabel,continueReview);
            status.textContent='Current export basis confirmed by server. Continue to the existing opportunity decision; agent handoff still requires separate authorization.';
          }catch(e){if(token===generation){clear();status.textContent='Server preflight failed. Inspect again. '+e.message;}}
        };
        details.append(confirm);
        status.textContent='Read-only choice inspected against current local records.';
      }catch(e){if(current===generation){clear();status.textContent='Review failed. Inspect current records again before choosing. '+e.message;}}
      finally{if(current===generation&&snapshot&&choice.value===projectId)review.disabled=false;}
    };
    // Recovery must remain reachable when the original opportunity or project
    // cannot be inspected. It only reads/revokes a previously saved decision.
    const recovery=node('section');recovery.setAttribute('aria-label','Recover saved human review');
    const recoveryHeading=node('h3','Recover or revoke a saved review');
    const recoveryHelp=node('p','If source evidence disappeared, enter the saved opportunity and project IDs to retrieve its review revision and withdraw approval. No source access or execution is granted.');
    const recoveryIdeaLabel=node('label','Saved opportunity ID');
    const recoveryIdea=node('input');recoveryIdea.maxLength=128;recoveryIdeaLabel.append(recoveryIdea);
    const recoveryProjectLabel=node('label','Saved project ID');
    const recoveryProject=node('input');recoveryProject.maxLength=128;recoveryProjectLabel.append(recoveryProject);
    const recoveryLoad=node('button','Load saved review');recoveryLoad.type='button';
    const recoveryRevoke=node('button','Revoke saved review');recoveryRevoke.type='button';recoveryRevoke.disabled=true;
    const recoveryStatus=node('p','No saved review loaded.');recoveryStatus.setAttribute('role','status');recoveryStatus.setAttribute('aria-live','polite');
    let recoveryGeneration=0,recoveryRevision=null,recoveryIdentity=null;
    function resetRecovery(){
      recoveryGeneration++;recoveryRevision=null;recoveryIdentity=null;
      // Superseded asynchronous operations must not strand recovery disabled.
      recoveryLoad.disabled=false;recoveryRevoke.disabled=true;
      recoveryStatus.textContent='IDs changed. Load the saved review again.';
    }
    recoveryIdea.addEventListener('input',resetRecovery);
    recoveryProject.addEventListener('input',resetRecovery);
    const recoveryPath=(idea,project)=>'/v1/review-choice-workbench/'+encodeURIComponent(idea)+'/review/'+encodeURIComponent(project);
    recoveryLoad.onclick=async()=>{
      const idea=recoveryIdea.value.trim(),project=recoveryProject.value.trim();
      const generation=++recoveryGeneration;
      recoveryRevision=null;recoveryIdentity=null;recoveryRevoke.disabled=true;
      if(!idea||!project){recoveryStatus.textContent='Both saved IDs are required.';return;}
      recoveryLoad.disabled=true;recoveryStatus.textContent='Reading authenticated saved review…';
      try{
        const state=await request(recoveryPath(idea,project));
        if(generation!==recoveryGeneration)return;
        if(state.format!=='openworkgraph.human-review.v1'||state.idea_id!==idea||
           state.project_id!==project||state.execution_authorized!==false||
           !Number.isSafeInteger(state.revision)||state.revision<0)
          throw new Error('Invalid saved review state.');
        recoveryRevision=state.revision;recoveryIdentity={idea,project};
        recoveryRevoke.disabled=state.revision===0||state.decision==='revoked';
        recoveryStatus.textContent='Saved decision: '+state.decision+' (revision '+state.revision+'). No execution access granted.';
      }catch(e){if(generation===recoveryGeneration)recoveryStatus.textContent=e.message;}
      finally{if(generation===recoveryGeneration)recoveryLoad.disabled=false;}
    };
    recoveryRevoke.onclick=async()=>{
      if(!recoveryIdentity||recoveryRevision===null)return;
      const {idea,project}=recoveryIdentity,revision=recoveryRevision,generation=++recoveryGeneration;
      recoveryRevoke.disabled=true;recoveryLoad.disabled=true;
      recoveryStatus.textContent='Withdrawing saved review…';
      try{
        await window.__owgAuthReady;
        const response=await fetch(recoveryPath(idea,project)+'/revoke',{
          method:'POST',cache:'no-store',headers:{'Content-Type':'application/json'},
          body:JSON.stringify({expected_review_revision:revision})
        });
        if(generation!==recoveryGeneration)return;
        if(!response.ok)throw new Error('Revocation refused ('+response.status+'). Reload the saved revision.');
        const state=await response.json();
        // Parsing the response can finish after the operator switches recovery IDs.
        // Never apply a stale revocation receipt to a different saved review.
        if(generation!==recoveryGeneration)return;
        if(state.idea_id!==idea||state.project_id!==project||state.decision!=='revoked'||
           state.execution_authorized!==false||state.revision!==revision+1)
          throw new Error('Inconsistent revocation response; reload the saved review.');
        recoveryRevision=state.revision;
        recoveryStatus.textContent='Review revoked (revision '+state.revision+'). No execution access granted.';
      }catch(e){if(generation===recoveryGeneration)recoveryStatus.textContent=e.message;}
      finally{if(generation===recoveryGeneration)recoveryLoad.disabled=false;}
    };
    recovery.append(recoveryHeading,recoveryHelp,recoveryIdeaLabel,recoveryProjectLabel,
      recoveryLoad,recoveryRevoke,recoveryStatus);
    card.append(heading,intro,label,input,load,status,results,details,recovery);panel.append(card);
  }
  if(window.owgDashboardModules)window.owgDashboardModules.register('review-choice',build);
  else if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',build,{once:true});
  else build();
})();
