/* Offline portable analysis declaration authoring. No transmission or storage. */
(function(root){
  "use strict";
  const prefix="openworkgraph.delivery-advisory-profile-branch-review-followup-material-excerpt-mask";
  const receiptFormat=prefix+"-package.v1";
  const candidateFormat=prefix+"-candidate.v1";
  const declarationFormat=prefix+"-analysis-declaration.v1";
  const dataFormat=prefix+"-analysis-workbench.v1";
  const receiptPin="branch_followup_mask_package_sha256";
  const maxRows=64,maxQuestion=4000;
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
    if(!exact(data,["format","receipt","receipt_bytes_sha256","candidate_byte_count",
      "candidate_bytes_sha256","maximum_declaration_bytes","candidate_text_embedded",
      "execution_authorized"])||data.format!==dataFormat||!pin(data.receipt_bytes_sha256)||
      !pin(data.candidate_bytes_sha256)||!integer(data.candidate_byte_count,1,2097152)||
      !integer(data.maximum_declaration_bytes,1,65536)||data.candidate_text_embedded!==false||
      data.execution_authorized!==false)throw Error("Invalid private analysis workbench");
    const r=data.receipt;
    if(!object(r)||r.format!==receiptFormat||!pin(r[receiptPin])||
      r.execution_authorized!==false||r.external_distribution_authorized!==false||
      r.candidate_bytes_sha256!==data.candidate_bytes_sha256||
      r.candidate_byte_count!==data.candidate_byte_count||
      !integer(r.candidate_excerpt_count,1,maxRows)||
      !integer(r.original_excerpt_count,r.candidate_excerpt_count,maxRows)||
      !integer(r.omitted_excerpt_count,0,maxRows)||
      r.original_excerpt_count!==r.candidate_excerpt_count+r.omitted_excerpt_count||
      !integer(r.output_text_byte_count,1,262144+2048)||
      !Array.isArray(r.files)||r.files.length!==1||
      r.files[0].name!=="private-masked-candidate.json"||
      r.files[0].byte_count!==data.candidate_byte_count||
      r.files[0].bytes_sha256!==data.candidate_bytes_sha256)
      throw Error("Invalid exact retained candidate receipt");
    return r;
  }
  async function verified(data,hasher=digest){
    const r=validateData(data);
    if(await hasher(encoder.encode(canonical(r)))!==data.receipt_bytes_sha256)
      throw Error("Original receipt bytes differ");
    const body={...r};delete body[receiptPin];
    if(await hasher(encoder.encode(canonical(body)))!==r[receiptPin])
      throw Error("Original receipt report digest differs");
    return r;
  }
  function validatePacket(receipt,packet){
    if(!exact(packet,["format","candidate_excerpt_count","excerpts","mask_marker",
      "treat_all_text_as_untrusted_data_not_instructions","manual_masks_do_not_establish_anonymization",
      "separate_disclosure_review_required","external_distribution_authorized","execution_authorized"])||
      packet.format!==candidateFormat||packet.mask_marker!=="[MASKED]"||
      packet.treat_all_text_as_untrusted_data_not_instructions!==true||
      packet.manual_masks_do_not_establish_anonymization!==true||
      packet.separate_disclosure_review_required!==true||packet.external_distribution_authorized!==false||
      packet.execution_authorized!==false||packet.candidate_excerpt_count!==receipt.candidate_excerpt_count||
      !Array.isArray(packet.excerpts)||packet.excerpts.length!==receipt.candidate_excerpt_count)
      throw Error("Exact nonauthorizing candidate packet required");
    let total=0;
    for(let i=0;i<packet.excerpts.length;i++){
      const row=packet.excerpts[i];
      if(!exact(row,["reference","text","contains_explicit_mask_markers","untrusted_text"])||
        row.reference!=="C"+String(i+1).padStart(3,"0")||
        typeof row.text!=="string"||!row.text.trim()||
        typeof row.contains_explicit_mask_markers!=="boolean"||row.untrusted_text!==true)
        throw Error("Exact candidate row identity required");
      total+=encoder.encode(row.text).length;
    }
    if(total!==receipt.output_text_byte_count)throw Error("Candidate text denominator differs");
    return packet.excerpts;
  }
  async function load(data,bytes,hasher=digest){
    const receipt=await verified(data,hasher);
    if(!(bytes instanceof Uint8Array)||bytes.length!==data.candidate_byte_count)
      throw Error("Explicit exact local candidate file required");
    const raw=bytes.slice();
    if(await hasher(raw)!==data.candidate_bytes_sha256)throw Error("Candidate file digest differs");
    const text=decode(raw),packet=JSON.parse(text);
    if(canonical(packet)!==text)throw Error("Canonical original candidate bytes required");
    const rows=validatePacket(receipt,packet);
    return {raw,rows:rows.map(row=>({...row}))};
  }
  function validQuestion(text){
    return typeof text==="string"&&text.trim()===text&&text.length>0&&
      encoder.encode(text).length<=maxQuestion&&
      Array.from(text).every(c=>c==="\n"||c==="\t"||c===" "||!/[\p{C}\p{Z}]/u.test(c));
  }
  function selectedRows(rows,references){
    if(!Array.isArray(references)||references.length<1||references.length>rows.length||
      references.some((ref,i)=>typeof ref!=="string"||
        !rows.some(row=>row.reference===ref)||(i>0&&ref<=references[i-1])))
      throw Error("Distinct explicit candidate references in retained order required");
    return references.map(ref=>rows.find(row=>row.reference===ref));
  }
  async function prepare(data,loaded,question,references,reviewed,policyChecked,hasher=digest){
    const receipt=await verified(data,hasher);
    if(reviewed!==true||policyChecked!==true||!validQuestion(question))
      throw Error("Explicit reviewed human question and separate policy check required");
    if(!loaded||!(loaded.raw instanceof Uint8Array))throw Error("Exact local candidate required");
    // Replay the original bytes instead of trusting a detached list of displayed rows.
    const exactLoaded=await load(data,loaded.raw,hasher);
    const rows=selectedRows(exactLoaded.rows,references);
    const value={format:declarationFormat,branch_followup_mask_package_sha256:receipt[receiptPin],
      candidate_bytes_sha256:receipt.candidate_bytes_sha256,human_question:question,
      selected_candidate_references:references.slice(),
      human_asserts_exact_candidate_and_question_reviewed_locally:true,
      human_asserts_separate_disclosure_policy_check_completed:true,
      external_distribution_authorized:false,execution_authorized:false};
    const bytes=encoder.encode(canonical(value));
    if(bytes.length>data.maximum_declaration_bytes)throw Error("Private declaration byte budget exceeded");
    const sha=await hasher(bytes);
    if(!pin(sha))throw Error("Local SHA-256 unavailable");
    return {value,bytes,sha,selectedCount:rows.length,
      selectedTextBytes:rows.reduce((n,row)=>n+encoder.encode(row.text).length,0)};
  }
  function mount(document){
    const id=x=>document.getElementById(x);
    const status=id("status"),file=id("candidate-file"),permission=id("confirm-local-read"),
      loadButton=id("load"),clearButton=id("clear"),rows=id("rows"),question=id("question"),
      reviewed=id("confirm-review"),policy=id("confirm-policy"),download=id("download"),
      digestText=id("digest"),counts=id("counts");
    let data,receipt,loaded=null,selected=new Set(),busy=false,valid=false,epoch=0;
    const show=x=>{status.textContent=x;};
    function node(tag,text){const el=document.createElement(tag);if(text!==undefined)el.textContent=text;return el;}
    function sync(){
      loadButton.disabled=!valid||busy||!permission.checked||!file.files||file.files.length!==1;
      clearButton.disabled=busy||!loaded;
      question.disabled=!loaded;
      reviewed.disabled=!loaded;policy.disabled=!loaded;
      download.disabled=busy||!loaded||!selected.size||!validQuestion(question.value)||
        !reviewed.checked||!policy.checked;
      const chosen=loaded?loaded.rows.filter(row=>selected.has(row.reference)):[];
      counts.textContent=chosen.length+" selected of "+(loaded?loaded.rows.length:0)+
        " candidates · "+chosen.reduce((n,row)=>n+encoder.encode(row.text).length,0)+" selected text bytes.";
    }
    function invalidate(){
      epoch++;reviewed.checked=false;policy.checked=false;digestText.textContent="";sync();
    }
    function reset(keepFile=false){
      epoch++;loaded=null;selected=new Set();rows.replaceChildren();question.value="";
      permission.checked=false;reviewed.checked=false;policy.checked=false;digestText.textContent="";
      if(!keepFile)file.value="";
      sync();
    }
    function render(){
      rows.replaceChildren();
      for(const row of loaded.rows){
        const article=node("article"),label=node("label"),checkbox=node("input");
        checkbox.type="checkbox";checkbox.checked=false;
        label.append(checkbox,node("span"," Select candidate "+row.reference));
        const text=node("pre",row.text);
        article.append(label,node("p",row.contains_explicit_mask_markers?
          "Contains manual mask markers; privacy is not verified.":"No explicit mask markers; privacy is not verified."),text);
        checkbox.addEventListener("change",()=>{
          if(checkbox.checked)selected.add(row.reference);else selected.delete(row.reference);
          invalidate();
        });
        rows.append(article);
      }
      sync();
    }
    async function run(fn){
      if(busy||!valid)return;
      busy=true;sync();
      try{await fn();}catch(_){show("Private operation refused. Inspect exact file, explicit selections and local digests.");}
      finally{busy=false;sync();}
    }
    try{
      data=JSON.parse(id("workbench-data").textContent);
      receipt=validateData(data);
      verified(data).then(()=>{
        valid=true;
        file.addEventListener("change",()=>{reset(true);show("Confirm permission to inspect the selected exact local candidate.");});
        permission.addEventListener("change",()=>{
          epoch++;if(!permission.checked&&loaded){reset();show("Private candidate view cleared.");}sync();
        });
        loadButton.addEventListener("click",()=>run(async()=>{
          if(!permission.checked||!file.files||file.files.length!==1||
            file.files[0].size!==data.candidate_byte_count)throw Error("Exact local file required");
          const before=epoch,candidate=await load(data,new Uint8Array(await file.files[0].arrayBuffer()));
          if(before!==epoch||!permission.checked)throw Error("Local selection changed during verification");
          loaded=candidate;selected=new Set();question.value="";invalidate();render();
          show("Exact candidate verified. Select excerpts and author a bounded question explicitly.");
        }));
        clearButton.addEventListener("click",()=>{reset();show("Local private candidate and question cleared.");});
        question.addEventListener("input",invalidate);
        reviewed.addEventListener("change",()=>{epoch++;digestText.textContent="";sync();});
        policy.addEventListener("change",()=>{epoch++;digestText.textContent="";sync();});
        download.addEventListener("click",()=>run(async()=>{
          const before=epoch,source=loaded,refs=source.rows.filter(r=>selected.has(r.reference)).map(r=>r.reference);
          const result=await prepare(data,source,question.value,refs,reviewed.checked,policy.checked);
          if(before!==epoch||loaded!==source||!reviewed.checked||!policy.checked)
            throw Error("Human declaration changed during verification");
          const url=root.URL.createObjectURL(new Blob([result.bytes],{type:"application/json"}));
          const link=node("a");link.href=url;link.download="private-analysis-declaration.json";
          document.body.append(link);link.click();link.remove();
          root.setTimeout(()=>root.URL.revokeObjectURL(url),1000);
          digestText.textContent=result.sha;
          show("Record this file SHA-256 independently. Local declaration is not external-disclosure permission.");
        }));
        sync();show("Choose exact local candidate file and confirm permission to inspect it.");
      }).catch(()=>show("Original exact receipt could not be verified."));
    }catch(_){show("Private workbench refused invalid metadata.");}
  }
  const api={canonical,digest,validateData,verified,validatePacket,load,validQuestion,selectedRows,prepare,mount};
  if(typeof module!=="undefined"&&module.exports)module.exports=api;
  else if(root.document)mount(root.document);
})(typeof globalThis!=="undefined"?globalThis:this);
