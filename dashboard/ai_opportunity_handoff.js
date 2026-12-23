/* Human-reviewed external AI handoff: only create an unassessed local idea. */
export function mountAiOpportunityHandoff(host, post, onCreated, onStage){
  const el=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n;};
  const field=(label,control)=>{const n=el('label',label+' ');if(control.tagName==='SELECT')control.setAttribute('aria-label',label);n.append(control);return n;};
  const file=()=>{const n=el('input');n.type='file';n.accept='.json,application/json';return n;};
  const sources=file();sources.multiple=true;
  const proposal=file(),title=el('input'),description=el('textarea');
  title.maxLength=200;description.maxLength=2000;description.rows=3;
  const preview=el('button','Review exact proposal'),commit=el('button','Create unassessed idea');
  const stage=el('button','Start new shadow skill draft from reviewed proposal');
  preview.type=commit.type=stage.type='button';stage.disabled=true;stage.hidden=typeof onStage!=='function';
  const confirmation=el('input');confirmation.type='checkbox';confirmation.disabled=true;commit.disabled=true;
  const status=el('div','Choose the original evidence files and AI proposal; enter a human-reviewed idea title and details.');
  status.setAttribute('role','status');status.setAttribute('aria-live','polite');
  const summary=el('pre');summary.style.whiteSpace='pre-wrap';summary.style.overflowWrap='anywhere';
  const controls=[sources,proposal,title,description],order=el('ol');
  let generation=0,basis=null,stageable=null,busy=false,orderedSources=[];
  let packetGeneration=0,preparedPacket=null,firstWorkflow=null,createdIdea=null,sourceInventory=null,knowledgePanel=null,proposalInspector=null,jointRevision=null,evidenceRefresh=null,knowledgePublication=null,claimReview=null,evidenceCollection=null,crossPacket=null;
  let generatedResult=null,selectedGenerated=false,trialPanel=null,evidencePicker=null,batchPanel=null,batchProposal=null,compatPanel=null,compatProposal=null,checkpointPanel=null;
  const budget=el('select');
  for(const [value,label] of [[131072,'128 KiB'],[524288,'512 KiB'],[2097152,'2 MiB'],[8388608,'8 MiB']]){
    const option=el('option',label);option.value=String(value);budget.append(option);
  }
  budget.value='524288';
  const prepare=el('button','Prepare evidence packet'),downloadPacket=el('button','Download evidence packet'),downloadGuide=el('button','Download AI instructions');
  const downloadCompact=el('button','Download compact evidence packet'),downloadCompactGuide=el('button','Download compact AI instructions');
  prepare.type=downloadPacket.type=downloadGuide.type=downloadCompact.type=downloadCompactGuide.type='button';
  downloadPacket.disabled=downloadGuide.disabled=downloadCompact.disabled=downloadCompactGuide.disabled=true;
  const packetStatus=el('div','Choose original evidence files and a context byte budget. Nothing is sent to an AI.');
  packetStatus.setAttribute('role','status');packetStatus.setAttribute('aria-live','polite');
  function invalidatePacket(){
    packetGeneration++;preparedPacket=null;knowledgePanel?.invalidate();downloadPacket.disabled=downloadGuide.disabled=downloadCompact.disabled=downloadCompactGuide.disabled=true;
    contextMode.value='original';clearLocal();trialPanel?.invalidate();batchPanel?.invalidate();compatPanel?.invalidate();
    packetStatus.textContent='Evidence selection or budget changed. Prepare a new packet.';firstWorkflow?.refresh();proposalInspector?.refresh();jointRevision?.refresh();evidenceRefresh?.refresh();knowledgePublication?.refresh();claimReview?.refresh();evidenceCollection?.refresh();crossPacket?.refresh();
  }
  budget.addEventListener('change',invalidatePacket);
  function downloadLocal(name,mime,contents){
    const url=URL.createObjectURL(new Blob([contents],{type:mime}));
    const anchor=el('a');anchor.href=url;anchor.download=name;
    document.body.append(anchor);
    try{anchor.click();}finally{anchor.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);}
  }
  downloadPacket.onclick=()=>{
    if(!busy&&preparedPacket)downloadLocal('owg-implementation-evidence.json','application/json',preparedPacket.packet_json);
  };
  downloadGuide.onclick=()=>{
    if(!busy&&preparedPacket)downloadLocal('owg-ai-implementation-instructions.txt','text/plain;charset=utf-8',preparedPacket.instructions);
  };
  downloadCompact.onclick=()=>{
    if(!busy&&preparedPacket?.compact_download)downloadLocal('owg-implementation-evidence-compact.json','application/json',preparedPacket.compact_download.packet_json);
  };
  downloadCompactGuide.onclick=()=>{
    if(!busy&&preparedPacket?.compact_download)downloadLocal('owg-ai-implementation-compact-instructions.txt','text/plain;charset=utf-8',preparedPacket.compact_download.instructions);
  };
  function validatePrepared(response,files,maxBytes){
      if(response.format!=='openworkgraph.ai-implementation-packet-preview.v1'||
        response.execution_authorized!==false||response.external_model_invoked!==false||
        response.external_sharing_authorized!==false||response.source_count!==files.length||
        response.max_packet_bytes!==maxBytes||!Number.isSafeInteger(response.packet_bytes)||
        response.packet_bytes<1||response.packet_bytes>maxBytes||
        typeof response.packet_json!=='string'||new TextEncoder().encode(response.packet_json).length!==response.packet_bytes||
        typeof response.instructions!=='string'||!response.instructions||response.instructions.length>16000||
        !Number.isSafeInteger(response.event_count)||response.event_count<1||
        !Number.isSafeInteger(response.coverage_gap_count)||response.coverage_gap_count<0||
        !/^[0-9a-f]{64}$/.test(response.packet_sha256))throw Error('Unexpected packet preparation response.');
      const packet=JSON.parse(response.packet_json);
      if(packet.format!=='openworkgraph.ai-implementation-evidence.v1'||packet.execution_authorized!==false||
        packet.packet_sha256!==response.packet_sha256||packet.event_count!==response.event_count||
        !Array.isArray(packet.coverage_gaps)||packet.coverage_gaps.length!==response.coverage_gap_count)
        throw Error('Unexpected evidence packet.');
      const compact=response.compaction;
      if(maxBytes<=524288){
        if(!compact||!/^[0-9a-f]{64}$/.test(compact.compact_sha256)||
          !Number.isSafeInteger(compact.compact_bytes)||compact.compact_bytes<1||
          !Number.isSafeInteger(compact.bytes_saved)||compact.bytes_saved!==response.packet_bytes-compact.compact_bytes||
          compact.available!==(compact.bytes_saved>0)||compact.token_savings_measured!==false)
          throw Error('Unexpected compaction preview.');
      }else if(compact!==null)throw Error('Unexpected compaction scope.');
      const compactDownload=response.compact_download;
      if(compactDownload!==null){
        const bytes=s=>new TextEncoder().encode(s).length;
        if(!compact?.available||!compactDownload||typeof compactDownload.packet_json!=='string'||
          typeof compactDownload.instructions!=='string'||compactDownload.instructions.length>16000||
          compactDownload.token_savings_verified!==false||compactDownload.model_quality_equivalence_verified!==false||
          compactDownload.external_sharing_authorized!==false||
          bytes(compactDownload.packet_json)!==compact.compact_bytes||
          compactDownload.original_total_bytes!==response.packet_bytes+bytes(response.instructions)||
          compactDownload.compact_total_bytes!==compact.compact_bytes+bytes(compactDownload.instructions)||
          compactDownload.total_bytes_saved!==compactDownload.original_total_bytes-compactDownload.compact_total_bytes||
          compactDownload.total_bytes_saved<=0)throw Error('Unexpected compact download.');
        const decoded=JSON.parse(compactDownload.packet_json);
        if(decoded.format!=='openworkgraph.ai-implementation-evidence-compact.v1'||
          decoded.original_packet_sha256!==response.packet_sha256||decoded.compact_sha256!==compact.compact_sha256)
          throw Error('Compact download does not match the original packet.');
      }
  }
  function acceptPrepared(response){
    const compact=response.compaction,compactDownload=response.compact_download;
      preparedPacket=response;
      // Every validated packet installation restores downloads, including fresh and checkpoint selection.
      // Keep them disabled while a request owns the editor lock.
      downloadPacket.disabled=downloadGuide.disabled=busy;
      downloadCompact.disabled=downloadCompactGuide.disabled=busy||!compactDownload;
      firstWorkflow?.refresh();knowledgePanel?.refresh();proposalInspector?.refresh();jointRevision?.refresh();evidenceRefresh?.refresh();knowledgePublication?.refresh();claimReview?.refresh();evidenceCollection?.refresh();crossPacket?.refresh();
      packetStatus.textContent='Packet ready: '+response.event_count+' events, '+response.coverage_gap_count+' coverage gaps, '+response.packet_bytes+' bytes. SHA-256: '+response.packet_sha256+'. Review before sharing with your chosen AI. No upload or inference occurred.'+(compact?(compact.available?' Optional compact representation saves '+compact.bytes_saved+' evidence bytes; token savings unmeasured.':' Compaction does not reduce evidence bytes.'):'')+(compactDownload?' Compact external handoff saves '+compactDownload.total_bytes_saved+' combined evidence/instruction bytes. Use the matching compact instructions; token savings and model quality remain unverified.':'');
  }
  prepare.onclick=async()=>{
    if(busy)return;
    invalidatePacket();const ticket=packetGeneration;lock(true);
    packetStatus.textContent='Preparing selected evidence locally…';
    try{
      const files=orderedSources.slice(),maxBytes=Number(budget.value);
      if(files.length<1||files.length>8)throw Error('Choose one to eight original evidence JSON files.');
      if(files.reduce((n,f)=>n+f.size,0)>8*1024*1024)throw Error('Selected evidence exceeds 8 MiB.');
      const response=await post('/v1/ai-opportunity-handoff/prepare-packet',{sources:await Promise.all(files.map(f=>f.text())),max_bytes:maxBytes});
      if(ticket!==packetGeneration)return;
      validatePrepared(response,files,maxBytes);acceptPrepared(response);
    }catch(error){if(ticket===packetGeneration)packetStatus.textContent=error.message;}
    finally{lock(false);}
  };
  const localModel=el('input'),localPort=el('input'),localTokens=el('input'),localJsonMode=el('input'),localConfirm=el('input');
  const contextMode=el('select');
  for(const [value,label] of [['original','Original evidence (default)'],['compact','Lossless compact evidence (experimental)']]){
    const option=el('option',label);option.value=value;contextMode.append(option);
  }
  contextMode.value='original';
  localModel.maxLength=120;localModel.placeholder='Exact configured model ID';
  localPort.type=localTokens.type='number';localPort.min='1';localPort.max='65535';localPort.value='11434';
  localTokens.min='128';localTokens.max='16384';localTokens.value='4096';
  localJsonMode.type=localConfirm.type='checkbox';
  const generate=el('button','Generate with local model'),useGenerated=el('button','Use generated proposal for review'),
    saveProposal=el('button','Download generated proposal'),saveReceipt=el('button','Download local model receipt');
  for(const n of [generate,useGenerated,saveProposal,saveReceipt]){n.type='button';n.disabled=true;}
  const localStatus=el('div','Prepare an evidence packet to enable the optional local model route.');
  localStatus.setAttribute('role','status');localStatus.setAttribute('aria-live','polite');
  const generatedText=el('textarea');generatedText.readOnly=true;generatedText.rows=8;
  generatedText.hidden=true;
  const localControls=[localModel,localPort,localTokens,localJsonMode,localConfirm,contextMode];
  function localReady(){
    return !!preparedPacket&&preparedPacket.max_packet_bytes<=524288&&localConfirm.checked&&
      (contextMode.value==='original'||(contextMode.value==='compact'&&preparedPacket.compaction?.available===true))&&
      /^[A-Za-z0-9][A-Za-z0-9._:/-]{0,119}$/.test(localModel.value)&&
      Number.isInteger(Number(localPort.value))&&Number(localPort.value)>=1&&Number(localPort.value)<=65535&&
      Number.isInteger(Number(localTokens.value))&&Number(localTokens.value)>=128&&Number(localTokens.value)<=16384;
  }
  function refreshLocal(){
    for(const n of localControls)n.disabled=busy||!preparedPacket||preparedPacket.max_packet_bytes>524288;
    contextMode.options[1].disabled=preparedPacket?.compaction?.available!==true;
    generate.disabled=busy||!localReady();
    useGenerated.disabled=saveProposal.disabled=saveReceipt.disabled=busy||!generatedResult;
    trialPanel?.refresh();
  }
  function clearLocal(){
    const wasSelected=selectedGenerated;
    generatedResult=null;selectedGenerated=false;localConfirm.checked=false;
    generatedText.value='';generatedText.hidden=true;
    localStatus.textContent='Local draft cleared. Prepare the evidence and explicitly confirm the next request.';
    if(wasSelected)invalidate();
    refreshLocal();
  }
  for(const n of [localModel,localPort,localTokens,localJsonMode])n.addEventListener('input',()=>{clearLocal();trialPanel?.invalidate();});
  contextMode.addEventListener('change',clearLocal);
  localConfirm.addEventListener('change',refreshLocal);
  useGenerated.onclick=()=>{
    if(busy||!generatedResult)return;
    proposal.value='';batchProposal=null;compatProposal=null;selectedGenerated=true;invalidate();
    status.textContent='Generated proposal selected. Enter human-reviewed idea details and review exact proposal.';
  };
  saveProposal.onclick=()=>{if(!busy&&generatedResult)downloadLocal('owg-local-model-proposal.json','application/json',generatedResult.proposal_json);};
  saveReceipt.onclick=()=>{if(!busy&&generatedResult)downloadLocal('owg-local-model-receipt.json','application/json',JSON.stringify(generatedResult.receipt,null,2));};
  generate.onclick=async()=>{
    if(busy||!localReady())return;
    const packet=preparedPacket,ticket=packetGeneration,files=orderedSources.slice();
    const settings={model:localModel.value,port:Number(localPort.value),max_output_tokens:Number(localTokens.value),json_mode:localJsonMode.checked,context_representation:contextMode.value};
    clearLocal();lock(true);localStatus.textContent='Requesting one draft from the confirmed loopback model service…';
    try{
      const response=await post('/v1/ai-opportunity-handoff/generate-local',{
        sources:await Promise.all(files.map(f=>f.text())),expected_packet_sha256:packet.packet_sha256,
        max_bytes:packet.max_packet_bytes,...settings,confirm_local_inference:true});
      if(ticket!==packetGeneration)return;
      const receipt=response.receipt;
      if(response.format!=='openworkgraph.ai-implementation-local-handoff.v1'||response.packet_sha256!==packet.packet_sha256||
        response.execution_authorized!==false||response.semantic_correctness_verified!==false||response.opportunity_created!==false||
        response.human_review_required!==true||typeof response.proposal_json!=='string'||
        new TextEncoder().encode(response.proposal_json).length>1048576||
        !receipt||receipt.format!=='openworkgraph.ai-implementation-local-model-receipt.v1'||
        receipt.packet_sha256!==packet.packet_sha256||receipt.requested_model!==settings.model||receipt.endpoint_reported_model!==settings.model||
        receipt.endpoint_is_loopback!==true||receipt.inference_location_verified!==false||
        receipt.execution_authorized!==false||receipt.actual_cost_verified!==false||receipt.semantic_correctness_verified!==false||
        receipt.context_representation!==settings.context_representation||receipt.original_context_bytes!==packet.packet_bytes||
        receipt.requested_output_tokens!==settings.max_output_tokens||receipt.json_mode!==settings.json_mode||
        receipt.token_savings_verified!==false||receipt.model_quality_equivalence_verified!==false||
        receipt.transmitted_context_bytes!==(settings.context_representation==='compact'?packet.compaction?.compact_bytes:packet.packet_bytes)||
        receipt.compact_sha256!==(settings.context_representation==='compact'?packet.compaction?.compact_sha256:null)||
        receipt.context_bytes_saved!==receipt.original_context_bytes-receipt.transmitted_context_bytes||
        !/^[0-9a-f]{64}$/.test(receipt.proposal_sha256)||receipt.review_status!=='structural_review_only'||
        !Number.isSafeInteger(receipt.elapsed_ms)||receipt.elapsed_ms<0||!receipt.usage||
        !['prompt_tokens','completion_tokens','total_tokens'].every(k=>receipt.usage[k]===null||
          (Number.isSafeInteger(receipt.usage[k])&&receipt.usage[k]>=0)))
        throw Error('Unexpected local proposal response.');
      const parsed=JSON.parse(response.proposal_json);
      if(parsed.format!=='openworkgraph.ai-implementation-proposal.v1'||parsed.packet_sha256!==packet.packet_sha256||parsed.author_model!==settings.model)
        throw Error('Local proposal does not match the selected packet and model.');
      generatedResult=response;generatedText.value=JSON.stringify(parsed,null,2);generatedText.hidden=false;
      const usage=receipt.usage,display=value=>value===null?'unknown':String(value);
      localStatus.textContent='Local model draft ready: '+display(usage.prompt_tokens)+' input, '+display(usage.completion_tokens)+
        ' output, '+display(usage.total_tokens)+' total reported tokens; '+receipt.elapsed_ms+' ms. '+receipt.context_representation+' context: '+receipt.transmitted_context_bytes+' bytes, '+receipt.context_bytes_saved+' bytes saved. Token savings, costs, quality equivalence and inference location are unverified. Inspect the proposal before using it.';
    }catch(error){if(ticket===packetGeneration)localStatus.textContent=error.message;}
    finally{lock(false);}
  };
  function renderOrder(){
    order.replaceChildren();
    orderedSources.forEach((f,i)=>{
      const row=el('li',f.name+' '),up=el('button','Move earlier'),down=el('button','Move later'),remove=el('button','Remove');
      up.type=down.type=remove.type='button';up.disabled=busy||i===0;down.disabled=busy||i===orderedSources.length-1;remove.disabled=busy;
      up.setAttribute('aria-label','Move evidence file '+(i+1)+' earlier');
      down.setAttribute('aria-label','Move evidence file '+(i+1)+' later');
      const move=delta=>{
        if(busy)return;
        [orderedSources[i],orderedSources[i+delta]]=[orderedSources[i+delta],orderedSources[i]];
        invalidate();invalidatePacket();renderOrder();
      };
      up.onclick=()=>move(-1);down.onclick=()=>move(1);remove.setAttribute('aria-label','Remove evidence file '+(i+1));
      remove.onclick=()=>{if(busy)return;sources.value='';orderedSources=orderedSources.filter((_,index)=>index!==i);invalidate();invalidatePacket();renderOrder();};
      row.append(up,down,remove);order.append(row);
    });
    sourceInventory?.refresh();
  }
  function invalidate(){
    generation++;basis=null;stageable=null;createdIdea=null;confirmation.checked=false;confirmation.disabled=true;commit.disabled=true;stage.disabled=true;
    summary.textContent='';status.textContent='Inputs changed. Review the exact proposal again.';firstWorkflow?.refresh();proposalInspector?.refresh();jointRevision?.refresh();evidenceRefresh?.refresh();knowledgePublication?.refresh();claimReview?.refresh();evidenceCollection?.refresh();crossPacket?.refresh();
  }
  sources.addEventListener('change',()=>{orderedSources=Array.from(sources.files||[]);invalidate();invalidatePacket();renderOrder();});
  proposal.addEventListener('input',()=>{selectedGenerated=false;batchProposal=null;compatProposal=null;invalidate();});
  for(const n of [title,description])n.addEventListener('input',invalidate);
  confirmation.addEventListener('change',()=>{commit.disabled=busy||!basis||!confirmation.checked;});
  function lock(value){
    busy=value;for(const n of controls)n.disabled=value;preview.disabled=value;
    budget.disabled=prepare.disabled=value;downloadPacket.disabled=downloadGuide.disabled=value||!preparedPacket;
    downloadCompact.disabled=downloadCompactGuide.disabled=value||!preparedPacket?.compact_download;
    confirmation.disabled=value||!basis;commit.disabled=value||!basis||!confirmation.checked;stage.disabled=value||!(basis||stageable)||typeof onStage!=='function';renderOrder();refreshLocal();evidencePicker?.refresh();batchPanel?.refresh();compatPanel?.refresh();checkpointPanel?.refresh();firstWorkflow?.refresh();knowledgePanel?.refresh();proposalInspector?.refresh();jointRevision?.refresh();evidenceRefresh?.refresh();knowledgePublication?.refresh();claimReview?.refresh();evidenceCollection?.refresh();crossPacket?.refresh();
  }
  preview.onclick=async()=>{
    if(busy)return;
    invalidate();const ticket=generation;lock(true);
    try{
      const files=orderedSources.slice(),proposed=proposal.files?.[0],localText=compatProposal||batchProposal||(selectedGenerated&&generatedResult?generatedResult.proposal_json:null);
      if(files.length<1||files.length>8||(!proposed&&!localText)||!title.value.trim())throw Error('Choose one to eight evidence JSON files, one proposal and a title.');
      const proposalSize=localText?new TextEncoder().encode(localText).length:proposed.size;
      if(files.reduce((n,f)=>n+f.size,proposalSize)>8*1024*1024)throw Error('Selected files exceed 8 MiB.');
      const draft={sources:await Promise.all(files.map(f=>f.text())),proposal:localText||await proposed.text(),title:title.value,description:description.value};
      const response=await post('/v1/ai-opportunity-handoff/preview',draft);
      if(ticket!==generation)return;
      if(response.format!=='openworkgraph.ai-opportunity-handoff.v1'||response.execution_authorized!==false||
        response.state_on_create!=='idea'||response.assessment_on_create!==null||
        !/^[0-9a-f]{64}$/.test(response.preview_sha256)||!/^[0-9a-f]{64}$/.test(response.lineage?.packet_sha256)||response.review?.packet_sha256!==response.lineage.packet_sha256||
        !/^[0-9a-f]{64}$/.test(response.lineage.proposal_sha256)||response.review?.proposal_sha256!==response.lineage.proposal_sha256)throw Error('Unexpected review response.');
      basis={draft,pin:response.preview_sha256,packetPin:response.lineage.packet_sha256,proposalPin:response.lineage.proposal_sha256};
      summary.textContent='Candidate: '+response.idea.title+'\nCited events: '+response.review.cited_event_count+
        ' / '+response.review.selected_event_count+'\nUnresolved questions: '+response.review.unresolved_question_count+
        '\nCoverage gaps: '+response.review.coverage_gaps.length+'\nCandidate environments: '+response.review.environments.join(', ')+
        '\nProposal SHA-256: '+response.lineage.proposal_sha256+'\nPreview SHA-256: '+response.preview_sha256;
      status.textContent='Structural review passed. Review the original proposal and evidence yourself before creating an idea; no semantic verification or permission.';
    }catch(error){if(ticket===generation)status.textContent=error.message;}
    finally{lock(false);}
  };
  stage.onclick=async()=>{
    const selected=basis||stageable;
    if(busy||!selected||typeof onStage!=='function')return;
    lock(true);
    try{
      await onStage({sources:selected.draft.sources.slice(),proposal:selected.draft.proposal});
      status.textContent='Transferred the exact reviewed inputs into a new shadow skill draft. No approval or execution transferred.';
    }catch(error){status.textContent=error.message;}
    finally{lock(false);}
  };
  commit.onclick=async()=>{
    if(busy||!basis||!confirmation.checked)return;
    const selected=basis;lock(true);
    try{
      const made=await post('/v1/ai-opportunity-handoff/commit',{draft:selected.draft,expected_preview_sha256:selected.pin,confirm_create_idea:true});
      if(made.state!=='idea'||made.execution_authorized!==false||made.assessment!==null)throw Error('Unexpected response; refresh the pipeline before retrying.');
      // The inputs are unchanged, so the same exact review can still start a skill draft.
      invalidate();createdIdea=made.idea_id;stageable=selected;status.textContent='Unassessed idea created: '+made.idea_id+'. No execution is authorized.'+(typeof onStage==='function'?' You can still start a shadow skill draft from the same reviewed proposal.':'');
      try{await onCreated(made.idea_id);}catch(_){status.textContent='Idea created: '+made.idea_id+'. Refresh the pipeline to inspect it.';}
    }catch(error){status.textContent=error.message;}
    finally{lock(false);}
  };
  const trialHost=el('div');
  const localSection=el('details');localSection.id='owgLocalImplementationModel';
  localSection.append(el('summary','Optional: generate a draft with your local model'),
    el('p','Prepare a packet of at most 512 KiB. OWG makes one request to the configured port on the OWG server’s IPv4 loopback, not necessarily the browser machine. A loopback service may proxy or retain data; verify the service, egress and permissions first. No remote fallback.'),
    field('Local model ID',localModel),field('Local model port',localPort),field('Maximum output tokens',localTokens),
    field('Model evidence representation',contextMode),field('Request JSON-object mode',localJsonMode),field('I authorize sending the selected evidence to this configured loopback model service',localConfirm),
    generate,localStatus,field('Generated proposal (unverified interpretation)',generatedText),useGenerated,saveProposal,saveReceipt,trialHost);
  refreshLocal();
  const evidencePickerHost=el('div'),batchHost=el('div'),compatHost=el('div'),checkpointHost=el('div'),firstWorkflowHost=el('div'),inventoryHost=el('div'),knowledgeHost=el('div'),inspectorHost=el('div');
  const deliveryStudyHost=el('div'),jointRevisionHost=el('div'),evidenceRefreshHost=el('div'),knowledgePublicationHost=el('div'),claimReviewHost=el('div'),evidenceCollectionHost=el('div'),crossPacketHost=el('div');
  const details=el('details');details.id='owgAiOpportunityHandoff';
  details.append(el('summary','Add an external AI proposal to the implementation portfolio'),
    el('p','Preparation and review stay on the local OWG server. The optional local model request sends selected evidence only when explicitly confirmed. The pipeline keeps your entered idea, digests, run references, counts and observed run durations; not the evidence or the proposal text. Nothing is approved or executed.'),
    firstWorkflowHost,evidencePickerHost,evidenceCollectionHost,field('Original workflow evidence JSON files (ordered as in the portable packet)',sources),order,inventoryHost,
    el('p','Prepare a packet using the same ordered evidence below, or use an existing exact packet. The byte budget is not a token count. A too-small budget refuses rather than drops events. Download and inspect the files, then share only through an authorized local or cloud AI environment.'),
    field('Context byte budget',budget),prepare,packetStatus,downloadPacket,downloadGuide,knowledgeHost,checkpointHost,
    el('p','Optional compact external handoff: download both matching files, inspect locally and share only with an authorized AI. Compact format is reversible, not redaction.'),downloadCompact,downloadCompactGuide,localSection,batchHost,compatHost,
    field('External AI proposal JSON',proposal),field('Human-reviewed opportunity title',title),
    field('Human-reviewed opportunity details',description),preview,status,summary,inspectorHost,claimReviewHost,jointRevisionHost,evidenceRefreshHost,knowledgePublicationHost,
    ...(typeof onStage==='function'?[el('p','Starting a new shadow skill draft replaces any unfinished skill draft. The skill still requires its own human review and confirmation.'),stage]:[]),
    field('I reviewed the original proposal and want to create an unassessed idea only',confirmation),commit,crossPacketHost,deliveryStudyHost);
  host.append(details);
  function focusControl(control){control.scrollIntoView({block:'nearest'});control.focus();}
  function openPanel(panelHost,fallback){
    const panel=panelHost.querySelector('details');
    if(panel){panel.open=true;focusControl(panel.querySelector('summary'));}else focusControl(fallback);
  }
  import('/ai-implementation-proposal-inspector.js').then(module=>{
    proposalInspector=module.mountProposalInspector(inspectorHost,{
      getState:()=>({busy,reviewed:basis,packet:preparedPacket}),
      onSelect:raw=>{
        if(busy)throw Error('Review is busy.');
        const transfer=new DataTransfer();
        transfer.items.add(new File([raw],'pasted-proposal.json',{type:'application/json'}));
        proposal.files=transfer.files;
        selectedGenerated=false;batchProposal=compatProposal=null;
        title.value='';description.value='';invalidate();
        status.textContent='Pasted proposal selected. Enter human-reviewed details and review exact proposal.';
      },
      download:downloadLocal
    });
  }).catch(()=>{inspectorHost.textContent='In-place proposal inspection unavailable; manual import and review remain available.';});
  import('/ai-implementation-first-workflow.js').then(module=>{
    firstWorkflow=module.mountFirstWorkflow(firstWorkflowHost,{
      getState:()=>({busy,sourceCount:orderedSources.length,packet:preparedPacket,hasProposal:!!(proposal.files?.[0]||compatProposal||batchProposal||(selectedGenerated&&generatedResult)),hasTitle:!!title.value.trim(),reviewed:basis,createdIdea,canStage:!!stageable&&typeof onStage==='function'}),
      actions:{select:()=>openPanel(evidencePickerHost,sources),import:()=>focusControl(sources),restore:()=>openPanel(checkpointHost,sources),
        prepare:()=>prepare.click(),proposal:()=>focusControl(proposal),title:()=>focusControl(title),review:()=>preview.click(),reviewed:()=>focusControl(typeof onStage==='function'?stage:confirmation),stage:()=>focusControl(stage)},
      download:downloadLocal
    });
  }).catch(()=>{firstWorkflowHost.textContent='First-workflow guide unavailable; all individual controls remain available.';});
  const inventoryModule=import('/ai-implementation-source-inventory.js').catch(()=>null);
  inventoryModule.then(module=>{
    if(module)sourceInventory=module.mountSourceInventory(inventoryHost,{getFiles:()=>orderedSources.slice()});
    else inventoryHost.textContent='Source coverage inventory unavailable; existing packet preparation remains available.';
  });
  Promise.all([import('/ai-implementation-knowledge-context.js'),import('/ai-implementation-combined-authoring.js').catch(()=>null),import('/ai-implementation-first-workflow.js').catch(()=>null)]).then(([module,combined,first])=>{
    knowledgePanel=module.mountKnowledgeContext(knowledgeHost,{
      getState:()=>({busy,packet:preparedPacket,files:orderedSources.slice()}),
      post,lock,download:downloadLocal,
      combinedAuthoring:combined&&first?(p,r,m)=>combined.combinedAuthoring(p,r,m,first.authoringFile):undefined
    });
  }).catch(()=>{knowledgeHost.textContent='Reviewed knowledge companion unavailable; original evidence handoff remains available.';});
  import('/ai-implementation-evidence-picker.js').then(module=>{
    evidencePicker=module.mountImplementationEvidencePicker(evidencePickerHost,{
      getBusy:()=>busy,lock,download:downloadLocal,onSelected:file=>{
        sources.value='';orderedSources=[file];invalidate();invalidatePacket();renderOrder();
      },onAppend:async file=>{
        const before=orderedSources.slice(),module=await inventoryModule;
        if(!module)throw Error('Append unavailable; retain the existing selection or import original files.');
        const next=await module.appendEvidenceSource(before,file);
        if(orderedSources.length!==before.length||!before.every((f,i)=>f===orderedSources[i]))throw Error('Source selection changed; append cancelled.');
        sources.value='';orderedSources=next;invalidate();invalidatePacket();renderOrder();
      }
    });
  }).catch(()=>{evidencePickerHost.textContent='Direct local evidence selection unavailable; original file import remains available.';});
  Promise.all([import('/ai-implementation-evidence-collection.js'),import('/ai-implementation-collection-checkpoint.js').catch(()=>null)]).then(([module,checkpointModule])=>{
    evidenceCollection=module.mountEvidenceCollection(evidenceCollectionHost,{
      getBusy:()=>busy,lock,post,download:downloadLocal,checkpointModule,
      canApplyFresh:packet=>!!evidenceRefresh?.canAcceptCollection(packet),
      onApplyFresh:value=>{
        if(!evidenceRefresh?.canAcceptCollection(value.packet))throw Error('Fresh revision editor is not ready.');
        evidenceRefresh.acceptCollection(value);
      },
      onApply:({originals,packet,receipt})=>{
        if(busy||!Array.isArray(originals)||receipt.packet_sha256!==packet.packet_sha256||
           receipt.included_window_ids.length!==originals.length||
           !originals.every((o,i)=>o.window_id===receipt.included_window_ids[i]&&typeof o.raw==='string'))throw Error('Selected collection unavailable.');
        const replacement=originals.map(o=>new File([o.raw],'owg-original-'+o.window_id+'.json',{type:'application/json'}));
        validatePrepared(packet,replacement,packet.max_packet_bytes);
        sources.value='';orderedSources=replacement;proposal.value='';selectedGenerated=false;batchProposal=compatProposal=null;
        title.value='';description.value='';budget.value=String(packet.max_packet_bytes);
        invalidate();invalidatePacket();acceptPrepared(packet);renderOrder();
        downloadPacket.disabled=downloadGuide.disabled=false;
        downloadCompact.disabled=downloadCompactGuide.disabled=!packet.compact_download;
        status.textContent='Selected collection installed. Request an external proposal using the new packet and review its exact evidence before creating an idea.';
      }
    });
  }).catch(()=>{evidenceCollectionHost.textContent='Multi-window collection unavailable; single-window selection and file import remain available.';});
  import('/ai-implementation-batch.js').then(module=>{
    batchPanel=module.mountImplementationBatch(batchHost,{
      getState:()=>({busy,packet:preparedPacket,files:orderedSources.slice()}),post,lock,download:downloadLocal,
      onSelected:raw=>{
        proposal.value='';selectedGenerated=false;compatProposal=null;batchProposal=raw;
        title.value='';description.value='';invalidate();
        status.textContent='Batch proposal selected. Enter human-reviewed idea details and review exact proposal.';
      },
      onClear:()=>{if(batchProposal!==null){batchProposal=null;invalidate();}}
    });
  }).catch(()=>{batchHost.textContent='Batch review unavailable; individual proposal import remains available.';});
  import('/ai-implementation-compat.js').then(module=>{
    compatPanel=module.mountImplementationCompat(compatHost,{
      getState:()=>({busy,packet:preparedPacket,files:orderedSources.slice()}),post,lock,download:downloadLocal,
      onSelected:raw=>{
        proposal.value='';selectedGenerated=false;batchProposal=null;compatProposal=raw;
        title.value='';description.value='';invalidate();
        status.textContent='Re-authored proposal selected. Enter human-reviewed idea details and review exact proposal.';
      },
      onClear:()=>{if(compatProposal!==null){compatProposal=null;invalidate();}}
    });
  }).catch(()=>{compatHost.textContent='Earlier proposal compatibility unavailable; individual import remains available.';});
  import('/ai-implementation-checkpoint.js').then(module=>{
    checkpointPanel=module.mountImplementationCheckpoint(checkpointHost,{
      getState:()=>({busy,packet:preparedPacket,files:orderedSources.slice(),reviewed:basis}),
      post,lock,download:downloadLocal,onRestore:({checkpoint:c,packet})=>{
        const files=c.sources.map((raw,i)=>new File([raw],'restored-evidence-'+(i+1)+'.json',{type:'application/json'}));
        validatePrepared(packet,files,c.max_bytes);
        const transfer=new DataTransfer();
        if(c.draft)transfer.items.add(new File([c.draft.proposal],'restored-proposal.json',{type:'application/json'}));
        // All remote verification and local packet checks happen before replacing inputs.
        sources.value='';orderedSources=files;proposal.files=transfer.files;
        selectedGenerated=false;batchProposal=compatProposal=null;
        title.value=c.draft?.title??'';description.value=c.draft?.description??'';
        budget.value=String(c.max_bytes);
        invalidate();invalidatePacket();acceptPrepared(packet);renderOrder();
        status.textContent=c.draft?'Restored draft inputs. Review exact proposal again; no confirmation restored.':'Restored original evidence. Select an AI proposal to review.';
      }
    });
  }).catch(()=>{checkpointHost.textContent='Checkpoint unavailable; original file import remains available.';});
  import('/implementation_delivery_ui_joint_revision.js').then(module=>{
    jointRevision=module.mountJointRevision(jointRevisionHost,{
      getState:()=>({busy,packet:preparedPacket,reviewed:basis}),post,download:downloadLocal,
      onSelect:raw=>{
        if(busy)throw Error('Review is busy.');
        const transfer=new DataTransfer();
        transfer.items.add(new File([raw],'returned-operational-revision.json',{type:'application/json'}));
        proposal.files=transfer.files;selectedGenerated=false;batchProposal=compatProposal=null;
        title.value='';description.value='';invalidate();
        status.textContent='Returned revision selected. Enter human-reviewed opportunity details and review exact proposal. No approval was transferred.';
      }
    });
  }).catch(()=>{jointRevisionHost.textContent='Operational revision handoff unavailable; ordinary proposal import and review remain available.';});
  Promise.all([import('/ai-implementation-evidence-refresh.js'),import('/ai-implementation-evidence-refresh-checkpoint.js').catch(()=>null)]).then(([module,checkpointModule])=>{
    evidenceRefresh=module.mountEvidenceRefresh(evidenceRefreshHost,{
      getState:()=>({busy,packet:preparedPacket,reviewed:basis}),post,download:downloadLocal,checkpointModule,
      onRestoreOriginal:v=>{
        if(busy)throw Error('Original editor busy.');
        const x=v.checkpoint.inputs,packet=v.originalPacket;
        const replacement=x.original_sources.map((raw,i)=>new File([raw],'restored-original-evidence-'+(i+1)+'.json',{type:'application/json'}));
        validatePrepared(packet,replacement,x.original_max_bytes);
        const transfer=new DataTransfer();transfer.items.add(new File([x.original_proposal_json],'restored-original-proposal.json',{type:'application/json'}));
        sources.value='';orderedSources=replacement;proposal.files=transfer.files;
        selectedGenerated=false;batchProposal=compatProposal=null;title.value=x.original_title;description.value=x.original_description;
        budget.value=String(x.original_max_bytes);invalidate();invalidatePacket();acceptPrepared(packet);renderOrder();
        status.textContent='Private revision original inputs restored. Review the exact original proposal again; no confirmation restored.';
      },
      onSelect:({files,texts,packet,proposalRaw,expectedProposalSha256})=>{
        if(busy||!Array.isArray(files)||files.length!==texts.length||!/^[a-f0-9]{64}$/.test(expectedProposalSha256))throw Error('Fresh selection unavailable.');
        const replacement=texts.map((raw,i)=>new File([raw],'fresh-evidence-'+(i+1)+'.json',{type:'application/json'}));
        validatePrepared(packet,replacement,packet.max_packet_bytes);
        const parsed=JSON.parse(proposalRaw);
        if(parsed.format!=='openworkgraph.ai-implementation-proposal.v1'||parsed.packet_sha256!==packet.packet_sha256)throw Error('Fresh proposal packet differs.');
        const transfer=new DataTransfer();transfer.items.add(new File([proposalRaw],'returned-fresh-proposal.json',{type:'application/json'}));
        // All validation precedes replacing editor inputs. No prior
        // ordinary review, approval or confirmation is transferred.
        sources.value='';orderedSources=replacement;proposal.files=transfer.files;
        selectedGenerated=false;batchProposal=compatProposal=null;title.value='';description.value='';
        budget.value=String(packet.max_packet_bytes);
        invalidate();invalidatePacket();acceptPrepared(packet);renderOrder();
        status.textContent='Fresh evidence and returned proposal selected. Enter human-reviewed details and review exact proposal. No approval was transferred.';
      }
    });evidenceCollection?.refresh();crossPacket?.refresh();
  }).catch(()=>{evidenceRefreshHost.textContent='Fresh evidence revision unavailable; ordinary evidence and proposal import remain available.';});
  import('/ai-implementation-knowledge-publication.js').then(module=>{
    knowledgePublication=module.mountKnowledgePublication(knowledgePublicationHost,{
      getState:()=>({busy,reviewed:basis}),post,download:downloadLocal,onSaved:()=>knowledgePanel?.invalidate()
    });
  }).catch(()=>{knowledgePublicationHost.textContent='Reviewed knowledge publication unavailable; existing knowledge catalog remains available.';});
  import('/ai-implementation-claim-review.js').then(module=>{
    claimReview=module.mountClaimReview(claimReviewHost,{
      getState:()=>({busy,reviewed:basis,packet:preparedPacket}),post,download:downloadLocal,
      onSelect:raw=>{
        if(busy||typeof raw!=='string')throw Error('Candidate selection unavailable.');
        const parsed=JSON.parse(raw);
        if(parsed.format!=='openworkgraph.ai-implementation-proposal.v1'||parsed.packet_sha256!==basis?.packetPin)throw Error('Candidate packet differs.');
        const transfer=new DataTransfer();transfer.items.add(new File([raw],'returned-claim-review-proposal.json',{type:'application/json'}));
        proposal.files=transfer.files;selectedGenerated=false;batchProposal=compatProposal=null;title.value='';description.value='';
        invalidate();status.textContent='Returned claim review candidate selected. Enter human-reviewed details and review exact proposal again.';
      }
    });
  }).catch(()=>{claimReviewHost.textContent='Claim-level review unavailable; ordinary structural proposal review remains available.';});
  import('/ai-implementation-cross-packet.js').then(module=>{
    crossPacket=module.mountCrossPacketPortfolio(crossPacketHost,{
      getState:()=>({busy,packet:preparedPacket,reviewed:basis}),post,lock,download:downloadLocal,
      onRegistered:async rows=>{if(rows.length&&typeof onCreated==='function')await onCreated(rows[0].idea_id);},
      onOpenSaved:typeof onCreated==='function'?id=>onCreated(id):null,
      onStageSaved:typeof onStage==='function'?draft=>onStage(draft):null,
      onApply:({checkpoint:c,packet,receipt})=>{
        if(busy||receipt.packet_sha256!==c.packet_sha256||receipt.ordinary_review_required_again!==true||receipt.approval_restored!==false)throw Error('Exact candidate editor replacement unavailable.');
        const replacement=c.sources.map((raw,i)=>new File([raw],'cross-packet-original-'+(i+1)+'.json',{type:'application/json'}));
        validatePrepared(packet,replacement,c.max_bytes);
        const transfer=new DataTransfer();transfer.items.add(new File([c.draft.proposal],'cross-packet-proposal.json',{type:'application/json'}));
        sources.value='';orderedSources=replacement;proposal.files=transfer.files;
        selectedGenerated=false;batchProposal=compatProposal=null;title.value=c.draft.title;description.value=c.draft.description;
        budget.value=String(c.max_bytes);invalidate();invalidatePacket();acceptPrepared(packet);renderOrder();
        downloadPacket.disabled=downloadGuide.disabled=false;
        downloadCompact.disabled=downloadCompactGuide.disabled=!packet.compact_download;
        status.textContent='Cross-packet candidate installed. Review exact original proposal again; no confirmation restored.';
      }
    });
  }).catch(()=>{crossPacketHost.textContent='Cross-packet portfolio intake unavailable; ordinary proposal review remains available.';});
  import('/implementation_delivery_workbench.js').then(module=>{
    module.mountImplementationDeliveryStudy(deliveryStudyHost,{download:downloadLocal});
  }).catch(()=>{deliveryStudyHost.textContent='Prospective implementation study unavailable; existing handoff and review controls remain available.';});
  import('/ai-context-trial.js').then(module=>{
    trialPanel=module.mountContextTrial(trialHost,{
      getState:()=>({busy,packet:preparedPacket,files:orderedSources.slice(),
        settings:{model:localModel.value,port:Number(localPort.value),max_output_tokens:Number(localTokens.value),json_mode:localJsonMode.checked}}),
      post,lock,download:downloadLocal
    });
  }).catch(()=>{trialHost.textContent='Paired context experiment unavailable.';});
}
