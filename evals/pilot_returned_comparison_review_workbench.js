/* Offline returned-comparison dispositions. No network, automatic decisions or source access. */
(function(root) {
  "use strict";
  const encoder=new TextEncoder();
  const pin=value=>typeof value==="string"&&/^[0-9a-f]{64}$/.test(value);
  const own=(object,key)=>Object.prototype.hasOwnProperty.call(object,key);
  const plain=value=>value!==null&&typeof value==="object"&&Object.getPrototypeOf(value)===Object.prototype;
  const exact=(value,keys)=>plain(value)&&Object.keys(value).length===keys.length&&keys.every(key=>own(value,key));
  const states=["unreviewed","declined","requires_independent_verification","candidate_for_separate_evaluation"];
  const labels=["Unreviewed","Declined","Requires independent verification","Candidate for separate evaluation"];
  const templateFormat="openworkgraph.delivery-advisory-returned-comparison-review-template.v1";
  const choicesFormat="openworkgraph.delivery-advisory-returned-comparison-review-choices.v1";
  const checkpointFormat="openworkgraph.delivery-advisory-returned-comparison-review-checkpoint.v1";
  const dataFormat="openworkgraph.delivery-advisory-returned-comparison-review-workbench.v1";
  const fields=["comparison_claim_reference","claim_row_sha256","disposition","private_reason"];
  const limit=1500;
  function ascii(value) {
    return JSON.stringify(value).replace(/[\u007f-\uffff]/g,
      char=>"\\u"+char.charCodeAt(0).toString(16).padStart(4,"0"));
  }
  function canonical(value) {
    if(value===null)return "null";
    if(typeof value==="string")return ascii(value);
    if(typeof value==="boolean")return String(value);
    if(Number.isSafeInteger(value))return String(value);
    if(Array.isArray(value))return "["+value.map(canonical).join(",")+"]";
    if(plain(value))return "{"+Object.keys(value).sort().map(key=>ascii(key)+":"+canonical(value[key])).join(",")+"}";
    throw Error("Unsupported canonical JSON value");
  }
  async function digest(bytes) {
    if(!root.crypto||!root.crypto.subtle)throw Error("Local SHA-256 unavailable");
    return Array.from(new Uint8Array(await root.crypto.subtle.digest("SHA-256",bytes)),
      b=>b.toString(16).padStart(2,"0")).join("");
  }
  function integer(value,min,max) {
    return Number.isSafeInteger(value)&&value>=min&&value<=max;
  }
  function reason(value) {
    return typeof value==="string"&&value.length>0&&value.trim()===value&&
      Array.from(value).length<=1000&&encoder.encode(value).length<=4000&&
      Array.from(value).every(char=>char===" "||!/[\p{C}\p{Z}]/u.test(char));
  }
  function validateData(data) {
    if(!exact(data,["format","inspection_package_sha256","template_bytes_sha256","template",
      "maximum_choices_bytes","claim_text_included","execution_authorized"])||
      data.format!==dataFormat||!pin(data.inspection_package_sha256)||!pin(data.template_bytes_sha256)||
      !integer(data.maximum_choices_bytes,1,8388608)||data.claim_text_included!==false||
      data.execution_authorized!==false)throw Error("Invalid workbench bindings");
    const t=data.template;
    if(!exact(t,["format","comparison_sha256","comparison_package_sha256","scope_bytes_sha256",
      "selected_question_references","original_question_count","selected_question_count",
      "original_claim_occurrence_count","selected_claim_occurrence_count","claims",
      "explicit_disposition_required_per_selected_occurrence","execution_authorized"])||
      t.format!==templateFormat||!pin(t.comparison_sha256)||!pin(t.comparison_package_sha256)||
      !pin(t.scope_bytes_sha256)||!integer(t.original_question_count,1,50)||
      !integer(t.selected_question_count,1,t.original_question_count)||
      !integer(t.original_claim_occurrence_count,0,limit)||
      !integer(t.selected_claim_occurrence_count,0,t.original_claim_occurrence_count)||
      t.explicit_disposition_required_per_selected_occurrence!==true||t.execution_authorized!==false||
      !Array.isArray(t.selected_question_references)||t.selected_question_references.length!==t.selected_question_count||
      !Array.isArray(t.claims)||t.claims.length!==t.selected_claim_occurrence_count)
      throw Error("Invalid original blank worksheet");
    const selected=t.selected_question_references;
    if(!selected.every(ref=>/^Q(?:00[1-9]|0[1-4][0-9]|050)$/.test(ref))||
       selected.join(",")!==Array.from(new Set(selected)).sort().join(","))
      throw Error("Invalid selected question identities");
    const seen=new Set();
    for(const row of t.claims) {
      if(!exact(row,fields)||typeof row.comparison_claim_reference!=="string"||
        !/^B00[1-6]-Q(?:00[1-9]|0[1-4][0-9]|050)-C0[1-5]$/.test(row.comparison_claim_reference)||
        !selected.includes(row.comparison_claim_reference.slice(5,9))||
        seen.has(row.comparison_claim_reference)||!pin(row.claim_row_sha256)||
        row.disposition!==null||row.private_reason!==null)throw Error("Invalid exact claim identity");
      seen.add(row.comparison_claim_reference);
    }
    return t;
  }
  async function verified(data,hasher) {
    const t=validateData(data);
    if(await hasher(encoder.encode(canonical(t)))!==data.template_bytes_sha256)
      throw Error("Original exact blank worksheet digest differs");
    return t;
  }
  function validateDrafts(template,drafts,allowIncomplete) {
    if(!Array.isArray(drafts)||drafts.length!==template.claims.length)
      return {ok:false,issues:["Every selected occurrence must be represented exactly once."],remaining:0};
    const issues=[],rows=[];
    let remaining=0,omitted=0;
    const issue=message=>{if(issues.length<50)issues.push(message);else omitted++;};
    for(let i=0;i<template.claims.length;i++) {
      const blank=template.claims[i],row=drafts[i],prefix=blank.comparison_claim_reference+": ";
      if(!exact(row,fields)||row.comparison_claim_reference!==blank.comparison_claim_reference||
         row.claim_row_sha256!==blank.claim_row_sha256) {issue(prefix+"Exact occurrence identity or order differs.");continue;}
      if(row.disposition===null) {
        remaining++;
        if(!allowIncomplete||row.private_reason!==null) {issue(prefix+"Select an explicit disposition; unresolved rows cannot carry a reason.");continue;}
      } else if(!states.includes(row.disposition)) {
        issue(prefix+"Unknown disposition.");continue;
      } else if(row.disposition===states[0] ? row.private_reason!==null : !reason(row.private_reason)) {
        issue(prefix+"Unreviewed requires no reason; other states require a bounded single-line private reason.");continue;
      }
      rows.push({...row});
    }
    return issues.length?{ok:false,issues,omitted,remaining}:{ok:true,rows,remaining};
  }
  async function prepare(data,drafts,{checkpoint=false,hasher=digest}={}) {
    let template;
    try{template=await verified(data,hasher);}
    catch(_){return {ok:false,issues:["Original worksheet identity or local SHA-256 could not be verified."]};}
    const result=validateDrafts(template,drafts,checkpoint);
    if(!result.ok)return result;
    const value=checkpoint?{
      format:checkpointFormat,inspection_package_sha256:data.inspection_package_sha256,
      review_template_bytes_sha256:data.template_bytes_sha256,claims:result.rows,
      unresolved_claim_occurrence_count:result.remaining,
      final_choices_exported:false,execution_authorized:false,
    }:{
      format:choicesFormat,review_template_bytes_sha256:data.template_bytes_sha256,claims:result.rows
    };
    const bytes=encoder.encode(canonical(value));
    if(bytes.length>data.maximum_choices_bytes)return {ok:false,issues:["Canonical review input exceeds byte budget."]};
    let sha;
    try{sha=await hasher(bytes);}catch(_){sha=null;}
    if(!pin(sha))return {ok:false,issues:["Local SHA-256 unavailable. Use the authoritative Python CLI."]};
    return {ok:true,value,bytes,digest:sha,remaining:result.remaining,checkpoint,authoritative:false};
  }
  async function restore(data,bytes,expected,hasher=digest) {
    const template=await verified(data,hasher);
    if(!(bytes instanceof Uint8Array)||!integer(bytes.length,1,data.maximum_choices_bytes)||
      !pin(expected)||await hasher(bytes)!==expected)throw Error("Exact private input digest differs");
    const text=new TextDecoder("utf-8",{fatal:true}).decode(bytes);
    const value=JSON.parse(text);
    if(canonical(value)!==text)throw Error("Canonical private input bytes required");
    let checkpoint=false;
    if(value.format===checkpointFormat) {
      checkpoint=true;
      if(!exact(value,["format","inspection_package_sha256","review_template_bytes_sha256","claims",
        "unresolved_claim_occurrence_count","final_choices_exported","execution_authorized"])||
        value.inspection_package_sha256!==data.inspection_package_sha256||value.final_choices_exported!==false||
        value.execution_authorized!==false)throw Error("Exact checkpoint binding differs");
    } else if(value.format!==choicesFormat||!exact(value,["format","review_template_bytes_sha256","claims"])) {
      throw Error("Unknown private review input format");
    }
    if(value.review_template_bytes_sha256!==data.template_bytes_sha256)throw Error("Wrong blank worksheet");
    const checked=validateDrafts(template,value.claims,checkpoint);
    if(!checked.ok||(checkpoint&&value.unresolved_claim_occurrence_count!==checked.remaining))
      throw Error("Exact restored occurrence roster or disposition differs");
    return {claims:checked.rows,remaining:checked.remaining,checkpoint};
  }
  function mount(document,data) {
    const t=validateData(data), container=document.getElementById("claims"), status=document.getElementById("status");
    const final=document.getElementById("final"), checkpoint=document.getElementById("checkpoint");
    const copy=document.getElementById("copy"), digestOutput=document.getElementById("digest");
    const restoreButton=document.getElementById("restore"), fileInput=document.getElementById("restore-file");
    const pinInput=document.getElementById("restore-pin"), issues=document.getElementById("issues");
    const el=(tag,text,parent)=>{
      const node=document.createElement(tag);if(text!==undefined)node.textContent=text;
      if(parent)parent.appendChild(node);return node;
    };
    const controls=[];
    for(const blank of t.claims) {
      const article=el("article",undefined,container);
      el("h3",blank.comparison_claim_reference,article);
      el("p","Exact claim row SHA-256: "+blank.claim_row_sha256,article);
      const label=el("label","Disposition",article),select=el("select",undefined,label);
      el("option","Choose explicitly…",select).value="";
      states.forEach((state,i)=>{el("option",labels[i],select).value=state;});
      const reasonLabel=el("label","Private reason",article),input=el("input",undefined,reasonLabel);
      input.type="text";input.maxLength=2000;input.autocomplete="off";input.spellcheck=false;input.disabled=true;
      const row={blank,select,input};
      select.addEventListener("change",()=>{input.disabled=!select.value||select.value===states[0];update();});
      input.addEventListener("input",update);
      controls.push(row);
    }
    let generation=0,last=null;
    const drafts=()=>controls.map(({blank,select,input})=>({
      comparison_claim_reference:blank.comparison_claim_reference,claim_row_sha256:blank.claim_row_sha256,
      disposition:select.value||null,private_reason:input.disabled?null:input.value,
    }));
    function update() {
      generation++;last=null;digestOutput.textContent="";copy.disabled=true;issues.replaceChildren();
      const resolved=controls.filter(row=>row.select.value!=="").length;
      final.disabled=resolved!==controls.length;
      status.textContent=resolved+" / "+controls.length+" occurrences have an explicit disposition. "+
        "Review reasons stay local. Zero occurrences do not establish completed review.";
    }
    function download(bytes,name) {
      const url=root.URL.createObjectURL(new Blob([bytes],{type:"application/json"}));
      const link=el("a","Download private file",document.body);
      link.href=url;link.download=name;link.click();link.remove();
      root.setTimeout(()=>root.URL.revokeObjectURL(url),1000);
    }
    async function exportFile(isCheckpoint) {
      const current=generation;final.disabled=true;checkpoint.disabled=true;
      const result=await prepare(data,drafts(),{checkpoint:isCheckpoint});
      if(current!==generation){checkpoint.disabled=false;return;}
      checkpoint.disabled=false;final.disabled=controls.some(row=>!row.select.value);issues.replaceChildren();
      if(!result.ok) {
        for(const issue of result.issues)el("li",issue,issues);
        if(result.omitted)el("li",result.omitted+" additional issues.",issues);
        status.textContent="No file generated.";return;
      }
      last=result;copy.disabled=false;digestOutput.textContent=result.digest;
      download(result.bytes,isCheckpoint?"private-returned-comparison-review-checkpoint.json":
        "private-returned-comparison-review-choices.json");
      status.textContent=isCheckpoint?"Private checkpoint download requested; not final choices.":
        "Private choices download requested. Authoritative declaration validation is still required.";
    }
    final.addEventListener("click",()=>exportFile(false));
    checkpoint.addEventListener("click",()=>exportFile(true));
    restoreButton.addEventListener("click",async()=>{
      const file=fileInput.files&&fileInput.files[0],expected=pinInput.value,current=generation;
      if(!file||!integer(file.size,1,data.maximum_choices_bytes)||!pin(expected)){
        status.textContent="Select a bounded local file and enter its independent SHA-256.";return;
      }
      restoreButton.disabled=true;
      try {
        const value=await restore(data,new Uint8Array(await file.arrayBuffer()),expected);
        if(current!==generation||!root.confirm("Replace all unsaved review choices with this verified private file?"))return;
        value.claims.forEach((row,i)=>{
          const control=controls[i];control.select.value=row.disposition||"";
          control.input.value=row.private_reason||"";
          control.input.disabled=!row.disposition||row.disposition===states[0];
        });
        update();status.textContent=value.checkpoint?"Private checkpoint restored; unresolved rows remain unresolved.":
          "Exact choices restored; no declaration has been retained.";
      }catch(_){if(current===generation)status.textContent="Restore refused. No choices changed.";}
      finally{restoreButton.disabled=false;}
    });
    copy.addEventListener("click",async()=>{
      const result=last;if(!result)return;
      try{await root.navigator.clipboard.writeText(result.digest);if(last===result)status.textContent="Digest copied.";}
      catch(_){if(last===result)status.textContent="Clipboard unavailable; copy the displayed digest manually.";}
    });
    update();
  }
  const api={canonical,reason,validateData,validateDrafts,prepare,restore,mount};
  if(typeof module!=="undefined"&&module.exports)module.exports=api;
  else if(root.document) {
    try{mount(root.document,JSON.parse(root.document.getElementById("workbench-data").textContent));}
    catch(_){root.document.getElementById("status").textContent="Invalid worksheet. Re-export locally.";}
  }
})(typeof globalThis!=="undefined"?globalThis:this);
