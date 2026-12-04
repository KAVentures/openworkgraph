/* Offline authoring of exact selected private quotation context dispositions.
 * No external disclosure, source action, automatic persistence, or inferred approval.
 */
(function(root){
  "use strict";
  const prefix="openworkgraph.delivery-advisory-profile-branch-review-followup-material-excerpt-mask-analysis-quote-provenance-inspection-packet";
  const reviewPrefix=prefix+"-human-review";
  const packetFormat=prefix+".v1",rosterFormat=reviewPrefix+"-roster.v1";
  const choicesFormat=reviewPrefix+"-choices.v1",checkpointFormat=reviewPrefix+"-checkpoint.v1";
  const dataFormat=reviewPrefix+"-workbench.v1",rosterPin="branch_quote_context_review_roster_sha256";
  const states=["unreviewed","no_further_check_requested","requires_separate_source_check",
    "requires_separate_claim_review","declined"];
  const kinds=["copied_source_only","inserted_marker_only","mixed_copy_and_marker"];
  const maxRows=256,maxReason=1000,maxPacket=8388608,maxChoices=2097152,maxCandidate=16640;
  const encoder=new TextEncoder();
  const pin=x=>typeof x==="string"&&/^[a-f0-9]{64}$/.test(x);
  const object=x=>x!==null&&typeof x==="object"&&Object.getPrototypeOf(x)===Object.prototype;
  const exact=(x,fields)=>object(x)&&Object.keys(x).length===fields.length&&
    fields.every(k=>Object.prototype.hasOwnProperty.call(x,k));
  const integer=(x,min,max)=>Number.isSafeInteger(x)&&x>=min&&x<=max;
  const ascii=x=>JSON.stringify(x).replace(/[\u007f-\uffff]/g,
    c=>"\\u"+c.charCodeAt(0).toString(16).padStart(4,"0"));
  function canonical(x){
    if(x===null)return "null";
    if(typeof x==="string")return ascii(x);
    if(typeof x==="boolean"||Number.isSafeInteger(x))return String(x);
    if(Array.isArray(x))return "["+x.map(canonical).join(",")+"]";
    if(object(x))return "{"+Object.keys(x).sort().map(k=>ascii(k)+":"+canonical(x[k])).join(",")+"}";
    throw Error("Unsupported canonical JSON value");
  }
  async function digest(bytes){
    if(!root.crypto||!root.crypto.subtle)throw Error("Local SHA-256 unavailable");
    return Array.from(new Uint8Array(await root.crypto.subtle.digest("SHA-256",bytes)),
      b=>b.toString(16).padStart(2,"0")).join("");
  }
  function same(a,b){return a.length===b.length&&a.every((x,i)=>x===b[i]);}
  function decode(raw){
    const text=new TextDecoder("utf-8",{fatal:true,ignoreBOM:true}).decode(raw);
    if(!same(encoder.encode(text),raw))throw Error("Exact UTF-8 bytes required");
    return text;
  }
  function kindFor(copied,markers){
    return copied&&markers?"mixed_copy_and_marker":copied?"copied_source_only":"inserted_marker_only";
  }
  function validReason(value){
    return typeof value==="string"&&value.length>0&&value.trim()===value&&
      encoder.encode(value).length<=maxReason&&
      Array.from(value).every(c=>c===" "||!/[\p{C}\p{Z}]/u.test(c));
  }
  function validateData(data){
    if(!exact(data,["format","roster","roster_bytes_sha256","context_packet_bytes_sha256",
      "context_packet_byte_count","maximum_choices_bytes","context_text_embedded",
      "execution_authorized"])||data.format!==dataFormat||!pin(data.roster_bytes_sha256)||
      !pin(data.context_packet_bytes_sha256)||!integer(data.context_packet_byte_count,1,maxPacket)||
      !integer(data.maximum_choices_bytes,1,maxChoices)||data.context_text_embedded!==false||
      data.execution_authorized!==false)throw Error("Invalid private context review workbench");
    const r=data.roster;
    if(!object(r)||r.format!==rosterFormat||!pin(r[rosterPin])||
      !pin(r.branch_quote_inspection_packet_sha256)||
      !pin(r.branch_quote_inspection_sha256)||!pin(r.branch_analysis_quote_provenance_sha256)||
      !pin(r.branch_followup_analysis_return_sha256)||!pin(r.portable_request_bytes_sha256)||
      r.context_packet_bytes_sha256!==data.context_packet_bytes_sha256||
      !integer(r.context_budget_bytes_per_side,0,512)||!integer(r.claim_count,1,32)||
      !integer(r.citation_count,1,256)||!integer(r.selected_candidate_count,1,64)||
      !integer(r.original_context_count,1,maxRows)||
      !integer(r.retained_occurrence_count,r.original_context_count,4096)||
      !integer(r.unretained_occurrence_count,0,1000000)||
      r.literal_occurrence_count!==r.retained_occurrence_count+r.unretained_occurrence_count||
      r.retained_unselected_occurrence_count!==r.retained_occurrence_count-r.original_context_count||
      !integer(r.context_text_byte_count_with_repetitions,1,maxRows*(2000+1024))||
      !Array.isArray(r.rows)||r.rows.length!==r.original_context_count||
      r.all_contexts_initially_without_disposition!==true||
      r.private_context_and_claim_text_excluded!==true||
      r.execution_authorized!==false||r.external_distribution_authorized!==false||
      r.human_context_review_completed!==false||r.claim_truth_verified!==false||
      r.no_further_check_is_semantic_approval!==false||
      r.separate_source_check_authorized!==false)
      throw Error("Exact nonauthorizing retained context review roster required");
    let total=0;
    const identities=new Set();
    for(let i=0;i<r.rows.length;i++){
      const row=r.rows[i];
      if(!exact(row,["inspection_reference","private_context_row_sha256","citation_reference",
        "claim_reference","portable_reference","selected_occurrence_ordinal","kind",
        "copied_quote_byte_count","inserted_marker_quote_byte_count","before_byte_count",
        "quote_byte_count","after_byte_count","context_left_truncated_by_budget",
        "context_right_truncated_by_budget","private_occurrence_row_sha256","default_disposition"])||
        row.inspection_reference!=="I"+String(i+1).padStart(4,"0")||
        !pin(row.private_context_row_sha256)||!pin(row.private_occurrence_row_sha256)||
        typeof row.claim_reference!=="string"||!/^R[0-9]{3}$/.test(row.claim_reference)||
        typeof row.citation_reference!=="string"||!/^T[0-9]{4}$/.test(row.citation_reference)||
        typeof row.portable_reference!=="string"||!/^A[0-9]{3}$/.test(row.portable_reference)||
        !integer(row.selected_occurrence_ordinal,1,16)||!kinds.includes(row.kind)||
        !integer(row.before_byte_count,0,r.context_budget_bytes_per_side)||
        !integer(row.after_byte_count,0,r.context_budget_bytes_per_side)||
        !integer(row.quote_byte_count,1,2000)||
        !integer(row.copied_quote_byte_count,0,row.quote_byte_count)||
        !integer(row.inserted_marker_quote_byte_count,0,row.quote_byte_count)||
        row.copied_quote_byte_count+row.inserted_marker_quote_byte_count!==row.quote_byte_count||
        row.kind!==kindFor(row.copied_quote_byte_count,row.inserted_marker_quote_byte_count)||
        typeof row.context_left_truncated_by_budget!=="boolean"||
        typeof row.context_right_truncated_by_budget!=="boolean"||row.default_disposition!==null)
        throw Error("Exact original context row identity required");
      const identity=row.citation_reference+":"+row.selected_occurrence_ordinal;
      if(identities.has(identity))throw Error("Duplicate context occurrence");
      identities.add(identity);
      total+=row.before_byte_count+row.quote_byte_count+row.after_byte_count;
    }
    if(total!==r.context_text_byte_count_with_repetitions)throw Error("Original context byte denominator differs");
    return r;
  }
  async function verified(data,hasher=digest){
    const roster=validateData(data);
    if(await hasher(encoder.encode(canonical(roster)))!==data.roster_bytes_sha256)
      throw Error("Original roster bytes differ");
    const body={...roster};delete body[rosterPin];
    if(await hasher(encoder.encode(canonical(body)))!==roster[rosterPin])
      throw Error("Original roster report digest differs");
    return roster;
  }
  function blank(roster){
    return roster.rows.map(row=>({inspection_reference:row.inspection_reference,
      private_context_row_sha256:row.private_context_row_sha256,state:null,private_reason:null}));
  }
  async function load(data,bytes,hasher=digest){
    const roster=await verified(data,hasher);
    if(!(bytes instanceof Uint8Array)||bytes.length!==data.context_packet_byte_count)
      throw Error("Explicit exact local private context file required");
    const raw=bytes.slice();
    if(await hasher(raw)!==data.context_packet_bytes_sha256)throw Error("Private context packet bytes differ");
    const text=decode(raw),packet=JSON.parse(text);
    if(canonical(packet)!==text||!object(packet)||packet.format!==packetFormat||
      packet.context_budget_bytes_per_side!==roster.context_budget_bytes_per_side||
      packet.selected_occurrence_count!==roster.original_context_count||
      packet.context_drawn_only_from_exact_transformed_portable_candidate!==true||
      packet.all_context_text_untrusted!==true||
      packet.original_unselected_and_masked_bytes_not_restored!==true||
      packet.local_private_inspection_only!==true||
      packet.execution_authorized!==false||packet.external_distribution_authorized!==false||
      packet.human_context_review_completed!==false||packet.masked_source_bytes_restored!==false||
      packet.claim_truth_verified!==false||packet.citation_semantic_support_verified!==false||
      !Array.isArray(packet.contexts)||packet.contexts.length!==roster.original_context_count)
      throw Error("Exact nonauthorizing private context packet required");
    let total=0;
    for(let i=0;i<packet.contexts.length;i++){
      const row=packet.contexts[i],original=roster.rows[i];
      if(!exact(row,["inspection_reference","citation_reference","claim_reference","portable_reference",
        "selected_occurrence_ordinal","kind","copied_quote_byte_count","inserted_marker_quote_byte_count",
        "untrusted_candidate_text","literal_quote_reconstructed_from_exact_segments",
        "semantic_support_verified","human_inspection_completion_verified",
        "candidate_context_start_byte","candidate_quote_start_byte","candidate_quote_end_byte_exclusive",
        "candidate_context_end_byte_exclusive","before_byte_count","quote_byte_count","after_byte_count",
        "candidate_context_byte_count","before_text","quote_text","after_text",
        "context_left_truncated_by_budget","context_right_truncated_by_budget"])||
        !["inspection_reference","citation_reference","claim_reference","portable_reference",
          "selected_occurrence_ordinal","kind","copied_quote_byte_count","inserted_marker_quote_byte_count",
          "before_byte_count","quote_byte_count","after_byte_count","context_left_truncated_by_budget",
          "context_right_truncated_by_budget"].every(key=>row[key]===original[key])||
        row.untrusted_candidate_text!==true||row.literal_quote_reconstructed_from_exact_segments!==true||
        row.semantic_support_verified!==false||row.human_inspection_completion_verified!==false)
        throw Error("Exact private context row metadata differs");
      if(await hasher(encoder.encode(canonical(row)))!==original.private_context_row_sha256)
        throw Error("Exact original private context row bytes differ");
      const lo=row.candidate_context_start_byte,start=row.candidate_quote_start_byte,
        end=row.candidate_quote_end_byte_exclusive,hi=row.candidate_context_end_byte_exclusive;
      if(!integer(lo,0,maxCandidate-1)||!integer(start,lo,maxCandidate-1)||
        !integer(end,start+1,maxCandidate)||!integer(hi,end,maxCandidate)||
        typeof row.before_text!=="string"||typeof row.quote_text!=="string"||
        typeof row.after_text!=="string"||
        encoder.encode(row.before_text).length!==start-lo||row.before_byte_count!==start-lo||
        encoder.encode(row.quote_text).length!==end-start||row.quote_byte_count!==end-start||
        encoder.encode(row.after_text).length!==hi-end||row.after_byte_count!==hi-end||
        row.candidate_context_byte_count!==hi-lo||
        row.context_left_truncated_by_budget!==(lo>0))
        throw Error("Exact UTF-8 private context partition required");
      total+=hi-lo;
    }
    if(total!==roster.context_text_byte_count_with_repetitions)
      throw Error("Original context byte denominator differs");
    return {raw,rows:packet.contexts.map(row=>({...row}))};
  }
  function validateChoices(roster,drafts,checkpoint=false){
    if(!Array.isArray(drafts)||drafts.length!==roster.rows.length||!drafts.length)
      throw Error("One explicit disposition for every exact original context required");
    let unresolved=0,recorded=0,unreviewed=0;
    for(let i=0;i<drafts.length;i++){
      const row=drafts[i],original=roster.rows[i];
      if(!exact(row,["inspection_reference","private_context_row_sha256","state","private_reason"])||
        row.inspection_reference!==original.inspection_reference||
        row.private_context_row_sha256!==original.private_context_row_sha256)
        throw Error("Exact original context disposition identity required");
      if(row.state===null){
        if(!checkpoint||row.private_reason!==null)throw Error("Every context needs an explicit disposition");
        unresolved++;continue;
      }
      if(!states.includes(row.state))throw Error("Unknown human context disposition");
      if(row.state==="unreviewed"){
        if(row.private_reason!==null)throw Error("Unreviewed context must not contain a reason");
        unreviewed++;continue;
      }
      if(row.private_reason===null&&checkpoint){unresolved++;continue;}
      if(!validReason(row.private_reason))throw Error("Bounded single-line private human reason required");
      recorded++;
    }
    return {unresolved,recorded,unreviewed};
  }
  async function prepare(data,loaded,drafts,checkpoint=false,hasher=digest){
    const roster=await verified(data,hasher);
    if(!loaded||!(loaded.raw instanceof Uint8Array))throw Error("Exact local private context packet required");
    await load(data,loaded.raw,hasher);
    if(!Array.isArray(drafts))throw Error("Explicit private dispositions required");
    const choices=drafts.map(row=>({...row}));
    const checked=validateChoices(roster,choices,checkpoint);
    const value={format:checkpoint?checkpointFormat:choicesFormat,
      branch_quote_context_review_roster_sha256:roster[rosterPin],choices};
    if(checkpoint)Object.assign(value,{context_packet_bytes_sha256:data.context_packet_bytes_sha256,
      unresolved_count:checked.unresolved,execution_authorized:false});
    const bytes=encoder.encode(canonical(value));
    if(bytes.length>data.maximum_choices_bytes)throw Error("Private disposition byte budget exceeded");
    const sha=await hasher(bytes);
    if(!pin(sha))throw Error("Local SHA-256 unavailable");
    return {value,bytes,sha,...checked};
  }
  async function restore(data,loaded,bytes,expected,hasher=digest){
    const roster=await verified(data,hasher);
    if(!(bytes instanceof Uint8Array)||!integer(bytes.length,1,data.maximum_choices_bytes)||!pin(expected))
      throw Error("Exact private choice file and independent digest required");
    const raw=bytes.slice();
    if(await hasher(raw)!==expected)throw Error("Private disposition file digest differs");
    const text=decode(raw),value=JSON.parse(text);
    if(canonical(value)!==text||value.branch_quote_context_review_roster_sha256!==roster[rosterPin])
      throw Error("Exact canonical roster-bound private disposition file required");
    const checkpoint=value.format===checkpointFormat;
    if(checkpoint){
      if(!exact(value,["format","branch_quote_context_review_roster_sha256","choices",
          "context_packet_bytes_sha256","unresolved_count","execution_authorized"])||
        value.context_packet_bytes_sha256!==data.context_packet_bytes_sha256||
        value.execution_authorized!==false)throw Error("Exact nonauthorizing checkpoint required");
    }else if(value.format!==choicesFormat||
      !exact(value,["format","branch_quote_context_review_roster_sha256","choices"]))
      throw Error("Exact final context review choices required");
    const result=await prepare(data,loaded,value.choices,checkpoint,hasher);
    if(!same(result.bytes,raw))throw Error("Exact disposition/checkpoint reproduction failed");
    return {drafts:result.value.choices,checkpoint,unresolved:result.unresolved};
  }
  function isResolved(row){
    return row.state==="unreviewed"&&row.private_reason===null||
      states.includes(row.state)&&row.state!=="unreviewed"&&validReason(row.private_reason);
  }
  function mount(document){
    const id=x=>document.getElementById(x);
    const status=id("status"),file=id("packet-file"),permission=id("confirm-local-read"),
      loadButton=id("load"),clearButton=id("clear"),rows=id("rows"),final=id("download-final"),
      checkpoint=id("download-checkpoint"),restoreButton=id("restore"),restoreFile=id("restore-file"),
      restorePin=id("restore-pin"),replace=id("confirm-replacement"),digestText=id("digest"),
      counts=id("counts"),claimFilter=id("claim-filter"),stateFilter=id("state-filter");
    let data,roster,loaded=null,drafts=[],valid=false,busy=false,epoch=0;
    const show=x=>{status.textContent=x;};
    function node(tag,text){const el=document.createElement(tag);if(text!==undefined)el.textContent=text;return el;}
    function option(value,title){const el=node("option",title);el.value=value;return el;}
    function sync(){
      loadButton.disabled=!valid||busy||!permission.checked||!file.files||file.files.length!==1;
      clearButton.disabled=busy||!loaded;
      claimFilter.disabled=!loaded;
      stateFilter.disabled=!loaded;
      const unresolved=drafts.filter(row=>!isResolved(row)).length;
      final.disabled=busy||!loaded||!drafts.length||!!unresolved;
      checkpoint.disabled=busy||!loaded||!drafts.length;
      restoreButton.disabled=busy||!loaded||!drafts.length||!replace.checked||
        !restoreFile.files||restoreFile.files.length!==1||!pin(restorePin.value);
      counts.textContent=(drafts.length-unresolved)+" resolved of "+drafts.length+
        " exact contexts; "+unresolved+" unresolved. Filters do not change the complete choice population.";
    }
    function clear(keepFile=false){
      epoch++;loaded=null;drafts=[];rows.replaceChildren();permission.checked=false;
      restoreFile.value="";restorePin.value="";replace.checked=false;digestText.textContent="";
      claimFilter.replaceChildren(option("","All claims"));claimFilter.value="";
      stateFilter.value="";
      if(!keepFile)file.value="";sync();
    }
    function edit(){epoch++;digestText.textContent="";sync();}
    function matches(row,i){
      const original=roster.rows[i];
      return (!claimFilter.value||claimFilter.value===original.claim_reference)&&
        (!stateFilter.value||(stateFilter.value==="unresolved"&&!isResolved(row))||
          stateFilter.value===row.state&&isResolved(row));
    }
    function refreshFilters(){
      claimFilter.replaceChildren(option("","All claims"));
      const claims=[...new Set(roster.rows.map(row=>row.claim_reference))];
      for(const ref of claims)claimFilter.append(option(ref,ref));
      claimFilter.value="";stateFilter.value="";
    }
    function render(){
      rows.replaceChildren();
      if(!loaded){sync();return;}
      drafts.forEach((row,i)=>{
        if(!matches(row,i))return;
        const original=roster.rows[i],context=loaded.rows[i],article=node("article");
        article.append(node("h2",row.inspection_reference+" · "+original.claim_reference+
          " · "+original.citation_reference+" · "+original.portable_reference),
          node("p","Retained literal occurrence "+original.selected_occurrence_ordinal+
            " · "+original.kind.replace(/_/g," ")+" · "+original.copied_quote_byte_count+
            " copied quote bytes / "+original.inserted_marker_quote_byte_count+" inserted marker bytes"));
        const box=node("pre");
        if(context.context_left_truncated_by_budget)box.append(node("span","[earlier candidate bytes omitted]\n"));
        box.append(node("span",context.before_text),node("mark",context.quote_text),node("span",context.after_text));
        if(context.context_right_truncated_by_budget)box.append(node("span","\n[later candidate bytes omitted]"));
        article.append(node("p","Untrusted transformed candidate context; highlighted text is the exact returned quotation."),box);
        const choice=node("select");choice.id="context-state-"+i;
        const stateLabel=node("label","Explicit private human disposition");stateLabel.htmlFor=choice.id;
        for(const [value,title] of [
          ["","Choose explicitly"],["unreviewed","Explicitly unreviewed"],
          ["no_further_check_requested","No further check requested (not approval)"],
          ["requires_separate_source_check","Requires separate source check"],
          ["requires_separate_claim_review","Requires separate claim review"],["declined","Declined"]
        ])choice.append(option(value,title));
        choice.value=row.state||"";
        const reason=node("input");reason.type="text";reason.id="context-reason-"+i;
        reason.maxLength=maxReason;reason.autocomplete="off";reason.spellcheck=false;
        const reasonLabel=node("label","Private reason (maximum 1,000 UTF-8 bytes)");reasonLabel.htmlFor=reason.id;
        const warning=node("p");
        function syncReason(){
          reason.disabled=!row.state||row.state==="unreviewed";
          reason.value=row.private_reason||"";
          warning.textContent=reason.disabled||validReason(row.private_reason)?"":"A bounded nonempty single-line private reason is required.";
        }
        choice.addEventListener("change",()=>{
          if(!drafts.includes(row))return;
          row.state=choice.value||null;
          if(!row.state||row.state==="unreviewed")row.private_reason=null;
          syncReason();edit();
        });
        reason.addEventListener("input",()=>{
          if(!drafts.includes(row)||reason.disabled)return;
          row.private_reason=reason.value||null;
          warning.textContent=validReason(row.private_reason)?"":"A bounded nonempty single-line private reason is required.";
          edit();
        });
        article.append(stateLabel,choice,reasonLabel,reason,warning);syncReason();rows.append(article);
      });
      if(!rows.children.length)rows.append(node("p","No context matches the active filters."));
      sync();
    }
    async function run(fn){
      if(busy||!valid)return;
      busy=true;sync();
      try{await fn();}catch(_){show("Private operation refused. Inspect exact context file, choices and local digests.");}
      finally{busy=false;sync();}
    }
    async function download(asCheckpoint){
      const before=epoch,source=loaded;
      const snapshot=drafts.map(row=>({...row}));
      const result=await prepare(data,source,snapshot,asCheckpoint);
      if(before!==epoch||source!==loaded||!permission.checked)throw Error("Private choices changed during verification");
      const url=root.URL.createObjectURL(new Blob([result.bytes],{type:"application/json"}));
      const link=node("a");link.href=url;
      link.download=asCheckpoint?"private-quote-context-review-checkpoint.json":"private-quote-context-review-choices.json";
      document.body.append(link);link.click();link.remove();
      root.setTimeout(()=>root.URL.revokeObjectURL(url),1000);
      digestText.textContent=result.sha;
      show("Record this file SHA-256 independently. "+
        (asCheckpoint?"Checkpoint is not final choices.":"Authoritative Python replay remains required."));
    }
    try{
      data=JSON.parse(id("workbench-data").textContent);
      roster=validateData(data);
      verified(data).then(()=>{
        valid=true;
        file.addEventListener("change",()=>{clear(true);show("Confirm permission to inspect the exact selected local context file.");});
        permission.addEventListener("change",()=>{
          epoch++;if(!permission.checked&&loaded){clear();show("Private context cleared.");}sync();
        });
        loadButton.addEventListener("click",()=>run(async()=>{
          if(!permission.checked||!file.files||file.files.length!==1||
            file.files[0].size!==data.context_packet_byte_count)
            throw Error("Explicit exact private context file required");
          const before=epoch,candidate=await load(data,new Uint8Array(await file.files[0].arrayBuffer()));
          if(before!==epoch||!permission.checked)throw Error("Local file selection changed");
          loaded=candidate;drafts=blank(roster);epoch++;digestText.textContent="";
          refreshFilters();render();
          show("Exact private context verified. Resolve each context explicitly; no disposition is preselected.");
        }));
        clearButton.addEventListener("click",()=>{clear();show("Local private context and choices cleared.");});
        claimFilter.addEventListener("change",render);stateFilter.addEventListener("change",render);
        final.addEventListener("click",()=>run(()=>download(false)));
        checkpoint.addEventListener("click",()=>run(()=>download(true)));
        for(const [control,event] of [[restoreFile,"change"],[restorePin,"input"],[replace,"change"]])
          control.addEventListener(event,()=>{epoch++;sync();});
        restoreButton.addEventListener("click",()=>run(async()=>{
          if(!replace.checked||!restoreFile.files||restoreFile.files.length!==1||
            restoreFile.files[0].size>data.maximum_choices_bytes||!pin(restorePin.value))
            throw Error("Explicit private restore required");
          const before=epoch,source=loaded,selectedFile=restoreFile.files[0],expected=restorePin.value;
          const result=await restore(data,source,new Uint8Array(await selectedFile.arrayBuffer()),expected);
          if(before!==epoch||source!==loaded||!replace.checked||!permission.checked||
            !restoreFile.files||restoreFile.files[0]!==selectedFile||restorePin.value!==expected)
            throw Error("Private choices or restore selection changed during verification");
          drafts=result.drafts;epoch++;replace.checked=false;restoreFile.value="";restorePin.value="";
          digestText.textContent="";render();show("Exact private context review choices restored.");
        }));
        sync();show("Choose exact local private context file and confirm permission to inspect it.");
      }).catch(()=>show("Original exact roster verification failed."));
    }catch(_){show("Private workbench refused invalid metadata.");}
  }
  const api={canonical,digest,validateData,verified,blank,load,validReason,validateChoices,prepare,restore,isResolved,mount};
  if(typeof module!=="undefined"&&module.exports)module.exports=api;
  else if(root.document)mount(root.document);
})(typeof globalThis!=="undefined"?globalThis:this);
