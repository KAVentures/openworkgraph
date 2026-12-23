/* Offline selection of exact retained quotation occurrences.
 * No source artifact access, network, automatic storage or approval.
 */
(function(root){
  "use strict";
  const prefix="openworkgraph.delivery-advisory-profile-branch-review-followup-material-excerpt-mask-analysis";
  const rosterFormat=prefix+"-quote-provenance-inspection-roster.v1";
  const choicesFormat=prefix+"-quote-provenance-inspection-choices.v1";
  const checkpointFormat=prefix+"-quote-provenance-inspection-checkpoint.v1";
  const dataFormat=prefix+"-quote-provenance-inspection-workbench.v1";
  const responseFormat=prefix+"-normalized-untrusted-response.v1";
  const rosterPin="branch_quote_inspection_roster_sha256";
  const states=["not_selected","selected_for_local_inspection"];
  const kinds=["copied_source_only","inserted_marker_only","mixed_copy_and_marker"];
  const maxRows=256,maxOccurrences=16,maxSelected=256,maxResponse=524288;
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
  function validateData(data){
    if(!exact(data,["format","roster","roster_bytes_sha256",
      "normalized_response_bytes_sha256","normalized_response_byte_count",
      "original_response_bytes_sha256","maximum_choices_bytes","claim_text_embedded",
      "execution_authorized"])||data.format!==dataFormat||!pin(data.roster_bytes_sha256)||
      !pin(data.normalized_response_bytes_sha256)||!pin(data.original_response_bytes_sha256)||
      !integer(data.normalized_response_byte_count,1,maxResponse)||
      !integer(data.maximum_choices_bytes,1,524288)||data.claim_text_embedded!==false||
      data.execution_authorized!==false)throw Error("Invalid private inspection workbench");
    const r=data.roster;
    if(!object(r)||r.format!==rosterFormat||!pin(r[rosterPin])||
      !pin(r.branch_analysis_quote_provenance_sha256)||
      !pin(r.branch_followup_analysis_return_sha256)||
      !pin(r.portable_request_bytes_sha256)||r.execution_authorized!==false||
      r.external_distribution_authorized!==false||r.model_intended_occurrence_inferred!==false||
      r.citation_semantic_support_verified!==false||r.human_inspection_completion_verified!==false||
      r.every_occurrence_initially_unselected!==true||
      !integer(r.claim_count,0,32)||!integer(r.citation_count,0,maxRows)||
      !Array.isArray(r.rows)||r.rows.length!==r.citation_count||
      !["claims_returned","declined","insufficient_evidence"].includes(r.response_outcome))
      throw Error("Invalid exact retained citation inspection roster");
    let literal=0,retained=0,unretained=0;
    for(let i=0;i<r.rows.length;i++){
      const row=r.rows[i];
      if(!object(row)||row.citation_reference!=="T"+String(i+1).padStart(4,"0")||
        !pin(row.private_citation_row_sha256)||typeof row.claim_reference!=="string"||
        !/^R[0-9]{3}$/.test(row.claim_reference)||typeof row.portable_reference!=="string"||
        !/^A[0-9]{3}$/.test(row.portable_reference)||
        !integer(row.original_artifact_ordinal,1,128)||
        !integer(row.retained_occurrence_count,1,maxOccurrences)||
        !integer(row.unretained_occurrence_count,0,1000000)||
        !integer(row.literal_occurrence_count,row.retained_occurrence_count,1000000)||
        row.literal_occurrence_count!==row.retained_occurrence_count+row.unretained_occurrence_count||
        row.unique_literal_occurrence!==(row.literal_occurrence_count===1)||
        !Array.isArray(row.occurrences)||row.occurrences.length!==row.retained_occurrence_count)
        throw Error("Invalid exact citation occurrence population");
      let previous=-1;
      for(let j=0;j<row.occurrences.length;j++){
        const occurrence=row.occurrences[j];
        if(!object(occurrence)||occurrence.occurrence_ordinal!==j+1||
          !pin(occurrence.private_occurrence_row_sha256)||
          !integer(occurrence.candidate_start_byte,0,18432)||
          !integer(occurrence.candidate_end_byte_exclusive,occurrence.candidate_start_byte+1,18432)||
          occurrence.candidate_start_byte<=previous||!kinds.includes(occurrence.kind)||
          !integer(occurrence.copied_source_byte_count,0,2000)||
          !integer(occurrence.inserted_marker_byte_count,0,2000)||
          occurrence.copied_source_byte_count+occurrence.inserted_marker_byte_count!==
            occurrence.candidate_end_byte_exclusive-occurrence.candidate_start_byte||
          occurrence.default_selected!==false)throw Error("Invalid exact retained occurrence identity");
        const copied=occurrence.copied_source_byte_count,markers=occurrence.inserted_marker_byte_count;
        const kind=copied&&markers?"mixed_copy_and_marker":copied?"copied_source_only":"inserted_marker_only";
        if(kind!==occurrence.kind)throw Error("Occurrence copied/marker denominator differs");
        previous=occurrence.candidate_start_byte;
      }
      literal+=row.literal_occurrence_count;retained+=row.retained_occurrence_count;
      unretained+=row.unretained_occurrence_count;
    }
    if(literal!==r.literal_occurrence_count||retained!==r.retained_occurrence_count||
      unretained!==r.unretained_occurrence_count)throw Error("Original occurrence denominators differ");
    return r;
  }
  async function verified(data,hasher=digest){
    const r=validateData(data);
    if(await hasher(encoder.encode(canonical(r)))!==data.roster_bytes_sha256)
      throw Error("Original roster bytes differ");
    const body={...r};delete body[rosterPin];
    if(await hasher(encoder.encode(canonical(body)))!==r[rosterPin])
      throw Error("Original roster report digest differs");
    return r;
  }
  function blank(roster){
    return roster.rows.map(row=>({citation_reference:row.citation_reference,
      private_citation_row_sha256:row.private_citation_row_sha256,state:null,selected_occurrences:[]}));
  }
  async function load(data,bytes,hasher=digest){
    const roster=await verified(data,hasher);
    if(!(bytes instanceof Uint8Array)||bytes.length!==data.normalized_response_byte_count)
      throw Error("Explicit exact local normalized response required");
    const raw=bytes.slice();
    if(await hasher(raw)!==data.normalized_response_bytes_sha256)
      throw Error("Normalized response bytes differ");
    const text=decode(raw),response=JSON.parse(text);
    if(canonical(response)!==text||!object(response)||response.format!==responseFormat||
      response.request_bytes_sha256!==roster.portable_request_bytes_sha256||
      response.original_response_bytes_sha256!==data.original_response_bytes_sha256||
      response.outcome!==roster.response_outcome||
      response.all_text_is_untrusted_model_output!==true||
      response.separate_human_review_required!==true||
      response.claim_truth_verified!==false||response.citation_semantic_support_verified!==false||
      response.execution_authorized!==false||response.external_distribution_authorized!==false||
      !Array.isArray(response.claims)||response.claims.length!==roster.claim_count)
      throw Error("Exact nonauthorizing normalized response required");
    const citations=[];
    for(let i=0;i<response.claims.length;i++){
      const claim=response.claims[i];
      if(!object(claim)||claim.claim_reference!=="R"+String(i+1).padStart(3,"0")||
        claim.untrusted_model_output!==true||claim.claim_truth_verified!==false||
        claim.semantic_support_verified!==false||typeof claim.statement!=="string"||
        !Array.isArray(claim.citations)||claim.citations.length>8)
        throw Error("Exact normalized claim identity required");
      for(const citation of claim.citations){
        const row=roster.rows[citations.length];
        if(!row||row.claim_reference!==claim.claim_reference||
          row.portable_reference!==citation.reference||
          citation.exact_quote_present_in_candidate!==true||
          citation.semantic_support_verified!==false||typeof citation.quote!=="string"||
          !citation.quote.trim()||encoder.encode(citation.quote).length>2000||
          row.occurrences.some(o=>o.candidate_end_byte_exclusive-o.candidate_start_byte!==
            encoder.encode(citation.quote).length))
          throw Error("Exact normalized citation and retained occurrence identity required");
        citations.push({claimReference:claim.claim_reference,statement:claim.statement,
          quote:citation.quote,portableReference:citation.reference});
      }
    }
    if(citations.length!==roster.citation_count)throw Error("Original citation denominator differs");
    return {raw,citations};
  }
  function validateChoices(roster,drafts,checkpoint=false){
    if(!Array.isArray(drafts)||drafts.length!==roster.rows.length||!drafts.length)
      throw Error("Every nonempty original citation roster needs an explicit choice");
    let selected=0,unresolved=0;
    for(let i=0;i<drafts.length;i++){
      const row=drafts[i],original=roster.rows[i];
      if(!exact(row,["citation_reference","private_citation_row_sha256","state","selected_occurrences"])||
        row.citation_reference!==original.citation_reference||
        row.private_citation_row_sha256!==original.private_citation_row_sha256||
        !Array.isArray(row.selected_occurrences)||row.selected_occurrences.length>original.retained_occurrence_count)
        throw Error("Exact original citation selection identity required");
      if(row.state===null){
        if(!checkpoint||row.selected_occurrences.length)throw Error("Every citation must be explicitly resolved");
        unresolved++;continue;
      }
      if(!states.includes(row.state)||
        (row.state==="selected_for_local_inspection")!==!!row.selected_occurrences.length)
        throw Error("Explicit selection state must agree with chosen occurrence population");
      let previous=0;
      for(const occurrence of row.selected_occurrences){
        if(!exact(occurrence,["occurrence_ordinal","private_occurrence_row_sha256"])||
          !integer(occurrence.occurrence_ordinal,previous+1,original.retained_occurrence_count)||
          occurrence.private_occurrence_row_sha256!==original.occurrences[occurrence.occurrence_ordinal-1].private_occurrence_row_sha256)
          throw Error("Distinct exact ordered retained occurrence identities required");
        previous=occurrence.occurrence_ordinal;
      }
      selected+=row.selected_occurrences.length;
      if(selected>maxSelected)throw Error("Explicit selected occurrence budget exceeded");
    }
    return {selected,unresolved};
  }
  async function prepare(data,loaded,drafts,checkpoint=false,hasher=digest){
    const roster=await verified(data,hasher);
    if(!loaded||!(loaded.raw instanceof Uint8Array))throw Error("Exact local normalized response required");
    await load(data,loaded.raw,hasher);
    const choices=drafts.map(row=>({...row,selected_occurrences:row.selected_occurrences.map(item=>({...item}))}));
    const checked=validateChoices(roster,choices,checkpoint);
    const value={format:checkpoint?checkpointFormat:choicesFormat,
      branch_quote_inspection_roster_sha256:roster[rosterPin],choices};
    if(checkpoint)Object.assign(value,{normalized_response_bytes_sha256:data.normalized_response_bytes_sha256,
      unresolved_count:checked.unresolved,execution_authorized:false});
    const bytes=encoder.encode(canonical(value));
    if(bytes.length>data.maximum_choices_bytes)throw Error("Private inspection choice byte budget exceeded");
    const sha=await hasher(bytes);
    if(!pin(sha))throw Error("Local SHA-256 unavailable");
    return {value,bytes,sha,...checked};
  }
  async function restore(data,loaded,bytes,expected,hasher=digest){
    const roster=await verified(data,hasher);
    if(!(bytes instanceof Uint8Array)||!integer(bytes.length,1,data.maximum_choices_bytes)||!pin(expected))
      throw Error("Exact private choice file and independent digest required");
    const raw=bytes.slice();
    if(await hasher(raw)!==expected)throw Error("Private choice file digest differs");
    const text=decode(raw),value=JSON.parse(text);
    if(canonical(value)!==text||value.branch_quote_inspection_roster_sha256!==roster[rosterPin])
      throw Error("Exact canonical roster-bound private choice file required");
    const checkpoint=value.format===checkpointFormat;
    if(checkpoint){
      if(!exact(value,["format","branch_quote_inspection_roster_sha256","choices",
          "normalized_response_bytes_sha256","unresolved_count","execution_authorized"])||
        value.normalized_response_bytes_sha256!==data.normalized_response_bytes_sha256||
        value.execution_authorized!==false)throw Error("Exact nonauthorizing checkpoint required");
    }else if(value.format!==choicesFormat||
      !exact(value,["format","branch_quote_inspection_roster_sha256","choices"]))
      throw Error("Exact final inspection choices required");
    const result=await prepare(data,loaded,value.choices,checkpoint,hasher);
    if(!same(result.bytes,raw))throw Error("Exact choice/checkpoint reproduction failed");
    return {drafts:result.value.choices,checkpoint,unresolved:result.unresolved};
  }
  function mount(document){
    const id=x=>document.getElementById(x);
    const status=id("status"),file=id("response-file"),permission=id("confirm-local-read"),
      loadButton=id("load"),clearButton=id("clear"),rows=id("rows"),final=id("download-final"),
      checkpoint=id("download-checkpoint"),restoreButton=id("restore"),restoreFile=id("restore-file"),
      restorePin=id("restore-pin"),replace=id("confirm-replacement"),digestText=id("digest"),
      counts=id("counts");
    let data,roster,loaded=null,drafts=[],valid=false,busy=false,epoch=0;
    const show=x=>{status.textContent=x;};
    function node(tag,text){const el=document.createElement(tag);if(text!==undefined)el.textContent=text;return el;}
    function sync(){
      loadButton.disabled=!valid||busy||!permission.checked||!file.files||file.files.length!==1;
      clearButton.disabled=busy||!loaded;
      const selected=drafts.reduce((n,row)=>n+row.selected_occurrences.length,0);
      const unresolved=drafts.filter(row=>row.state===null||
        (row.state==="selected_for_local_inspection"&&!row.selected_occurrences.length)).length;
      final.disabled=busy||!loaded||!drafts.length||!!unresolved||selected>maxSelected;
      checkpoint.disabled=busy||!loaded||!drafts.length||selected>maxSelected;
      restoreButton.disabled=busy||!loaded||!drafts.length;
      counts.textContent=selected+" explicitly selected retained occurrences; "+unresolved+" unresolved citations.";
    }
    function clear(keepFile=false){
      epoch++;loaded=null;drafts=[];rows.replaceChildren();permission.checked=false;
      restoreFile.value="";restorePin.value="";replace.checked=false;digestText.textContent="";
      if(!keepFile)file.value="";sync();
    }
    function edit(){epoch++;digestText.textContent="";sync();}
    function render(){
      rows.replaceChildren();
      if(!loaded){sync();return;}
      drafts.forEach((row,i)=>{
        const original=roster.rows[i],citation=loaded.citations[i],article=node("article");
        article.append(node("h2",row.citation_reference+" · "+citation.claimReference+" · "+citation.portableReference),
          node("p","Untrusted returned claim"),node("pre",citation.statement),
          node("p","Exact returned literal quotation (not semantic support)"),node("pre",citation.quote),
          node("p",original.literal_occurrence_count+" literal matches · "+original.retained_occurrence_count+
            " retained · "+original.unretained_occurrence_count+" unretained"));
        const choice=node("select");choice.id="selection-state-"+i;
        const label=node("label","Explicit local inspection selection");label.htmlFor=choice.id;
        const options=[["","Choose explicitly"],["not_selected","Do not select occurrences"],
          ["selected_for_local_inspection","Select retained occurrence(s) for inspection"]];
        for(const [value,title] of options){const option=node("option",title);option.value=value;choice.append(option);}
        choice.value=row.state||"";
        const occurrenceControls=node("div");
        function refresh(){
          occurrenceControls.replaceChildren();
          for(const occurrence of original.occurrences){
            const checkbox=node("input");checkbox.type="checkbox";
            checkbox.checked=row.selected_occurrences.some(x=>x.occurrence_ordinal===occurrence.occurrence_ordinal);
            checkbox.disabled=row.state!=="selected_for_local_inspection";
            const label=node("label");
            label.append(checkbox,node("span"," Match "+occurrence.occurrence_ordinal+" · candidate bytes "+
              occurrence.candidate_start_byte+"–"+occurrence.candidate_end_byte_exclusive+
              " (exclusive) · "+occurrence.kind.replace(/_/g," ")+" · "+
              occurrence.copied_source_byte_count+" copied bytes / "+occurrence.inserted_marker_byte_count+
              " inserted marker bytes"));
            checkbox.addEventListener("change",()=>{
              if(row.state!=="selected_for_local_inspection")return;
              const selectedTotal=drafts.reduce((n,x)=>n+x.selected_occurrences.length,0);
              if(checkbox.checked&&selectedTotal>=maxSelected){
                checkbox.checked=false;show("Selected occurrence budget reached.");return;
              }
              row.selected_occurrences=row.selected_occurrences.filter(x=>x.occurrence_ordinal!==occurrence.occurrence_ordinal);
              if(checkbox.checked)row.selected_occurrences.push({occurrence_ordinal:occurrence.occurrence_ordinal,
                private_occurrence_row_sha256:occurrence.private_occurrence_row_sha256});
              row.selected_occurrences.sort((a,b)=>a.occurrence_ordinal-b.occurrence_ordinal);
              edit();
            });
            occurrenceControls.append(label);
          }
        }
        choice.addEventListener("change",()=>{
          row.state=choice.value||null;
          if(row.state!=="selected_for_local_inspection")row.selected_occurrences=[];
          refresh();edit();
        });
        article.append(label,choice,occurrenceControls);refresh();rows.append(article);
      });
      sync();
    }
    async function run(fn){
      if(busy||!valid)return;
      busy=true;sync();
      try{await fn();}catch(_){show("Private operation refused. Inspect exact response, choices and local digests.");}
      finally{busy=false;sync();}
    }
    async function download(asCheckpoint){
      const before=epoch,source=loaded;
      // A chosen selection state without checked occurrences is still
      // unresolved, not an implicit selection or final choice.
      const copy=drafts.map(row=>row.state==="selected_for_local_inspection"&&!row.selected_occurrences.length?
        {...row,state:null,selected_occurrences:[]}:row);
      const result=await prepare(data,source,copy,asCheckpoint);
      if(before!==epoch||source!==loaded)throw Error("Private choices changed during verification");
      const url=root.URL.createObjectURL(new Blob([result.bytes],{type:"application/json"}));
      const link=node("a");link.href=url;
      link.download=asCheckpoint?"private-quote-inspection-checkpoint.json":"private-quote-inspection-choices.json";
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
        file.addEventListener("change",()=>{clear(true);show("Confirm permission to inspect the exact selected local response.");});
        permission.addEventListener("change",()=>{
          epoch++;if(!permission.checked&&loaded){clear();show("Private response cleared.");}sync();
        });
        loadButton.addEventListener("click",()=>run(async()=>{
          if(!permission.checked||!file.files||file.files.length!==1||
            file.files[0].size!==data.normalized_response_byte_count)
            throw Error("Explicit exact normalized response file required");
          const before=epoch,candidate=await load(data,new Uint8Array(await file.files[0].arrayBuffer()));
          if(before!==epoch||!permission.checked)throw Error("Local file selection changed");
          loaded=candidate;drafts=blank(roster);epoch++;digestText.textContent="";render();
          show(roster.citation_count?"Exact response verified. Resolve each citation explicitly.":
            "Exact response verified; no citations exist. No final inspection choices can be authored.");
        }));
        clearButton.addEventListener("click",()=>{clear();show("Local private response and choices cleared.");});
        final.addEventListener("click",()=>run(()=>download(false)));
        checkpoint.addEventListener("click",()=>run(()=>download(true)));
        restoreButton.addEventListener("click",()=>run(async()=>{
          if(!replace.checked||!restoreFile.files||restoreFile.files.length!==1||
            restoreFile.files[0].size>data.maximum_choices_bytes)throw Error("Explicit private restore required");
          const before=epoch,source=loaded;
          const result=await restore(data,source,new Uint8Array(await restoreFile.files[0].arrayBuffer()),restorePin.value);
          if(before!==epoch||source!==loaded||!replace.checked)throw Error("Private choices changed during restore");
          drafts=result.drafts;epoch++;replace.checked=false;restoreFile.value="";restorePin.value="";
          digestText.textContent="";render();show("Exact private inspection choices restored.");
        }));
        sync();show("Choose exact local normalized response and confirm permission to inspect it.");
      }).catch(()=>show("Original exact roster verification failed."));
    }catch(_){show("Private workbench refused invalid metadata.");}
  }
  const api={canonical,digest,validateData,verified,blank,load,validateChoices,prepare,restore,mount};
  if(typeof module!=="undefined"&&module.exports)module.exports=api;
  else if(root.document)mount(root.document);
})(typeof globalThis!=="undefined"?globalThis:this);
