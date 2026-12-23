/* Offline manual masking choices. No automatic masking or disclosure. */
(function(root) {
  "use strict";
  const prefix="openworkgraph.delivery-advisory-profile-branch-review-followup-material-excerpt";
  const receiptFormat=prefix+"-package.v1";
  const packetFormat=prefix+"-packet.v1";
  const choicesFormat=prefix+"-mask-choices.v1";
  const workbenchFormat=prefix+"-mask-workbench.v1";
  const checkpointFormat=prefix+"-mask-checkpoint.v1";
  const receiptPin="branch_followup_excerpt_package_sha256";
  const states=["retain_exact","mask_ranges","omit_entirely"];
  const labels=["Retain exact text","Mask explicitly selected ranges","Omit entire excerpt"];
  const marker="[MASKED]";
  const maxRows=64,maxRanges=256,maxPerRow=32,maxRaw=16384;
  const encoder=new TextEncoder();
  const pin=x=>typeof x==="string"&&/^[a-f0-9]{64}$/.test(x);
  const object=x=>x!==null&&typeof x==="object"&&Object.getPrototypeOf(x)===Object.prototype;
  const exact=(x,fields)=>object(x)&&Object.keys(x).length===fields.length&&
    fields.every(k=>Object.prototype.hasOwnProperty.call(x,k));
  const integer=(x,min,max)=>Number.isSafeInteger(x)&&x>=min&&x<=max;
  const ascii=x=>JSON.stringify(x).replace(/[\u007f-\uffff]/g,
    c=>"\\u"+c.charCodeAt(0).toString(16).padStart(4,"0"));
  function canonical(x) {
    if(x===null)return "null";
    if(typeof x==="string")return ascii(x);
    if(typeof x==="boolean"||Number.isSafeInteger(x))return String(x);
    if(Array.isArray(x))return "["+x.map(canonical).join(",")+"]";
    if(object(x))return "{"+Object.keys(x).sort().map(k=>ascii(k)+":"+canonical(x[k])).join(",")+"}";
    throw Error("Unsupported canonical JSON value");
  }
  async function digest(bytes) {
    if(!root.crypto||!root.crypto.subtle)throw Error("Local SHA-256 unavailable");
    return Array.from(new Uint8Array(await root.crypto.subtle.digest("SHA-256",bytes)),
      b=>b.toString(16).padStart(2,"0")).join("");
  }
  function same(a,b) {return a.length===b.length&&a.every((x,i)=>x===b[i]);}
  function decode(bytes) {
    const text=new TextDecoder("utf-8",{fatal:true,ignoreBOM:true}).decode(bytes);
    if(!same(encoder.encode(text),bytes))throw Error("Exact UTF-8 bytes required");
    return text;
  }
  function validText(text) {
    return typeof text==="string"&&text.trim().length>0&&
      Array.from(text).every(c=>c==="\n"||c==="\r"||c==="\t"||!/\p{C}/u.test(c));
  }
  function validateData(data) {
    if(!exact(data,["format","receipt","receipt_bytes_sha256","packet_bytes_sha256",
        "packet_byte_count","maximum_choices_bytes","source_text_embedded",
        "execution_authorized"])||data.format!==workbenchFormat||
      !pin(data.receipt_bytes_sha256)||!pin(data.packet_bytes_sha256)||
      !integer(data.packet_byte_count,1,2097152)||
      !integer(data.maximum_choices_bytes,1,262144)||data.source_text_embedded!==false||
      data.execution_authorized!==false)throw Error("Invalid private masking workbench");
    const r=data.receipt;
    if(!object(r)||r.format!==receiptFormat||!pin(r[receiptPin])||
      r.execution_authorized!==false||r.external_distribution_authorized!==false||
      !integer(r.selected_excerpt_count,1,maxRows)||!Array.isArray(r.excerpts)||
      r.excerpts.length!==r.selected_excerpt_count||!Array.isArray(r.files)||r.files.length!==1||
      r.files[0].name!=="private-material-excerpt-packet.json"||
      r.files[0].byte_count!==data.packet_byte_count||
      r.files[0].bytes_sha256!==data.packet_bytes_sha256)
      throw Error("Invalid original excerpt receipt");
    let sum=0;
    for(let i=0;i<r.excerpts.length;i++) {
      const row=r.excerpts[i];
      if(!object(row)||row.excerpt_reference!=="E"+String(i+1).padStart(3,"0")||
        !pin(row.excerpt_bytes_sha256)||!integer(row.excerpt_byte_count,1,maxRaw)||
        row.untrusted_text!==true)throw Error("Invalid original excerpt row identity");
      sum+=row.excerpt_byte_count;
    }
    if(sum!==r.selected_byte_count)throw Error("Original excerpt byte denominator differs");
    return r;
  }
  async function verified(data,hasher=digest) {
    const r=validateData(data);
    if(await hasher(encoder.encode(canonical(r)))!==data.receipt_bytes_sha256)
      throw Error("Original receipt bytes differ");
    const body={...r};delete body[receiptPin];
    if(await hasher(encoder.encode(canonical(body)))!==r[receiptPin])
      throw Error("Original receipt report digest differs");
    return r;
  }
  function blank(receipt) {
    return receipt.excerpts.map(row=>({excerpt_reference:row.excerpt_reference,
      excerpt_bytes_sha256:row.excerpt_bytes_sha256,state:null,ranges:[]}));
  }
  async function load(data,bytes,hasher=digest) {
    const r=await verified(data,hasher);
    if(!(bytes instanceof Uint8Array)||bytes.length!==data.packet_byte_count)
      throw Error("Explicit exact local excerpt packet required");
    const raw=bytes.slice();
    if(await hasher(raw)!==data.packet_bytes_sha256)throw Error("Packet bytes differ");
    const text=decode(raw),packet=JSON.parse(text);
    if(canonical(packet)!==text||!object(packet)||packet.format!==packetFormat||
      packet.branch_followup_material_package_sha256!==r.branch_followup_material_package_sha256||
      packet.private_excerpt_scope_bytes_sha256!==r.private_excerpt_scope_bytes_sha256||
      packet.execution_authorized!==false||packet.external_distribution_authorized!==false||
      packet.treat_all_excerpt_text_as_untrusted_data_not_instructions!==true||
      packet.separate_authorization_required_before_any_external_disclosure!==true||
      !Array.isArray(packet.excerpts)||packet.excerpts.length!==r.excerpts.length)
      throw Error("Exact nonauthorizing original excerpt packet required");
    for(const key of ["selected_excerpt_count","selected_byte_count","original_material_byte_count",
      "omitted_material_byte_count"])
      if(packet[key]!==r[key])throw Error("Original denominator changed");
    const originals=[];
    for(let i=0;i<packet.excerpts.length;i++) {
      const row=packet.excerpts[i],metadata=r.excerpts[i];
      if(!exact(row,[...Object.keys(metadata),"text"])||
        Object.keys(metadata).some(k=>canonical(row[k])!==canonical(metadata[k]))||
        !validText(row.text))throw Error("Exact source excerpt identity required");
      const bytes=encoder.encode(row.text);
      if(bytes.length!==metadata.excerpt_byte_count||
        await hasher(bytes)!==metadata.excerpt_bytes_sha256)
        throw Error("Original excerpt digest differs");
      originals.push({text:row.text,raw:bytes});
    }
    return originals;
  }
  function charBoundary(text,index) {
    if(!integer(index,0,text.length))return false;
    if(index===0||index===text.length)return true;
    const a=text.charCodeAt(index-1),b=text.charCodeAt(index);
    return !(a>=0xd800&&a<=0xdbff&&b>=0xdc00&&b<=0xdfff);
  }
  function selectRange(original,start,end) {
    if(!charBoundary(original.text,start)||!charBoundary(original.text,end)||start>=end||
      !same(encoder.encode(original.text),original.raw))
      throw Error("Select exact whole Unicode characters");
    return {start_byte:encoder.encode(original.text.slice(0,start)).length,
      end_byte_exclusive:encoder.encode(original.text.slice(0,end)).length};
  }
  function byteBoundary(raw,offset) {
    return offset===0||offset===raw.length||(raw[offset]&192)!==128;
  }
  function transform(original,row) {
    if(row.state==="omit_entirely")return null;
    if(row.state==="retain_exact")return original.text;
    const chunks=[];
    let previous=0;
    for(const range of row.ranges) {
      if(!byteBoundary(original.raw,range.start_byte)||!byteBoundary(original.raw,range.end_byte_exclusive))
        throw Error("Range splits a UTF-8 character");
      chunks.push(decode(original.raw.slice(previous,range.start_byte)),marker);
      previous=range.end_byte_exclusive;
    }
    chunks.push(decode(original.raw.slice(previous)));
    return chunks.join("");
  }
  function validateRows(receipt,originals,drafts,checkpoint=false) {
    if(!Array.isArray(originals)||originals.length!==receipt.excerpts.length||
      !Array.isArray(drafts)||drafts.length!==receipt.excerpts.length)
      throw Error("Every original exact excerpt requires a choice row");
    let total=0,unresolved=0,retained=0;
    const texts=[];
    for(let i=0;i<drafts.length;i++) {
      const row=drafts[i],meta=receipt.excerpts[i],original=originals[i];
      if(!exact(row,["excerpt_reference","excerpt_bytes_sha256","state","ranges"])||
        row.excerpt_reference!==meta.excerpt_reference||row.excerpt_bytes_sha256!==meta.excerpt_bytes_sha256||
        !(original.raw instanceof Uint8Array)||original.raw.length!==meta.excerpt_byte_count||
        !same(encoder.encode(original.text),original.raw)||!Array.isArray(row.ranges)||
        row.ranges.length>maxPerRow)
        throw Error("Exact original choice identity required");
      if(row.state===null) {
        if(!checkpoint||row.ranges.length)throw Error("Every excerpt needs an explicit choice");
        unresolved++;texts.push(null);continue;
      }
      if(!states.includes(row.state)||
        (row.state==="mask_ranges"?!row.ranges.length:!!row.ranges.length))
        throw Error("Invalid explicit disposition and mask ranges");
      let previous=0,covered=0;
      for(const range of row.ranges) {
        if(!exact(range,["start_byte","end_byte_exclusive"])||
          !integer(range.start_byte,previous,original.raw.length-1)||
          !integer(range.end_byte_exclusive,range.start_byte+1,original.raw.length))
          throw Error("Ordered nonoverlapping mask ranges required");
        previous=range.end_byte_exclusive;
        covered+=range.end_byte_exclusive-range.start_byte;
      }
      if(covered>=original.raw.length)throw Error("Omit the entire excerpt explicitly instead");
      total+=row.ranges.length;
      if(total>maxRanges)throw Error("Too many explicit mask ranges");
      const text=transform(original,row);
      if(text!==null){if(!validText(text))throw Error("Invalid transformed text");retained++;}
      texts.push(text);
    }
    if(!checkpoint&&!retained)throw Error("At least one explicitly retained or masked excerpt required");
    return {unresolved,retained,total,texts};
  }
  async function prepare(data,originals,drafts,checkpoint=false,hasher=digest) {
    const receipt=await verified(data,hasher);
    // Verify every original, even if its choice is omit. Snapshot before
    // awaiting the digest; a caller cannot change the verified text later.
    const originalsCopy=originals.map(x=>({text:x.text,raw:x.raw.slice()}));
    for(let i=0;i<originalsCopy.length;i++)
      if(await hasher(originalsCopy[i].raw)!==receipt.excerpts[i].excerpt_bytes_sha256)
        throw Error("Original exact excerpt changed");
    const choices=drafts.map(row=>({...row,ranges:row.ranges.map(r=>({...r}))}));
    const checked=validateRows(receipt,originalsCopy,choices,checkpoint);
    const value={format:checkpoint?checkpointFormat:choicesFormat,
      branch_followup_excerpt_package_sha256:receipt[receiptPin],choices};
    if(checkpoint)Object.assign(value,{packet_bytes_sha256:data.packet_bytes_sha256,
      unresolved_count:checked.unresolved,execution_authorized:false});
    const bytes=encoder.encode(canonical(value));
    if(bytes.length>data.maximum_choices_bytes)throw Error("Private choice byte budget exceeded");
    const sha=await hasher(bytes);
    if(!pin(sha))throw Error("Local SHA-256 unavailable");
    return {value,bytes,sha,...checked};
  }
  async function restore(data,originals,bytes,expected,hasher=digest) {
    const r=await verified(data,hasher);
    if(!(bytes instanceof Uint8Array)||!integer(bytes.length,1,data.maximum_choices_bytes)||!pin(expected))
      throw Error("Exact private file and independent digest required");
    const raw=bytes.slice();
    if(await hasher(raw)!==expected)throw Error("Private file digest changed");
    const text=decode(raw),value=JSON.parse(text);
    if(canonical(value)!==text||value.branch_followup_excerpt_package_sha256!==r[receiptPin])
      throw Error("Exact scope-bound canonical private file required");
    const checkpoint=value.format===checkpointFormat;
    if(checkpoint) {
      if(!exact(value,["format","branch_followup_excerpt_package_sha256","choices",
          "packet_bytes_sha256","unresolved_count","execution_authorized"])||
        value.packet_bytes_sha256!==data.packet_bytes_sha256||value.execution_authorized!==false)
        throw Error("Exact nonauthorizing checkpoint required");
    } else if(value.format!==choicesFormat||
      !exact(value,["format","branch_followup_excerpt_package_sha256","choices"]))
      throw Error("Exact final choices required");
    const prepared=await prepare(data,originals,value.choices,checkpoint,hasher);
    if(!same(prepared.bytes,raw))throw Error("Exact canonical choices or checkpoint failed reproduction");
    return {drafts:prepared.value.choices,checkpoint,unresolved:prepared.unresolved};
  }
  function mount(document) {
    const id=x=>document.getElementById(x);
    const status=id("status"),packetFile=id("packet-file"),permission=id("confirm-local-read"),
      loadButton=id("load"),clearButton=id("clear"),rows=id("rows"),final=id("download-final"),
      checkpoint=id("download-checkpoint"),restoreButton=id("restore"),
      restoreFile=id("restore-file"),restorePin=id("restore-pin"),
      replace=id("confirm-replacement"),digestText=id("digest");
    let data,receipt,originals=null,drafts=[],valid=false,busy=false,epoch=0;
    const show=x=>{status.textContent=x;};
    function node(tag,text){const el=document.createElement(tag);if(text!==undefined)el.textContent=text;return el;}
    function sync(){
      loadButton.disabled=!valid||busy||!permission.checked||!packetFile.files||packetFile.files.length!==1;
      clearButton.disabled=busy||!originals;
      final.disabled=busy||!originals||drafts.some(r=>r.state===null)||
        drafts.every(r=>r.state==="omit_entirely");
      checkpoint.disabled=busy||!originals;
      restoreButton.disabled=busy||!originals;
    }
    function clear(){
      epoch++;originals=null;drafts=[];rows.replaceChildren();permission.checked=false;
      packetFile.value="";restoreFile.value="";restorePin.value="";replace.checked=false;
      digestText.textContent="";sync();
    }
    function render(){
      rows.replaceChildren();
      if(!originals){sync();return;}
      drafts.forEach((row,i)=>{
        const original=originals[i],article=node("article");
        article.append(node("h2",row.excerpt_reference));
        const view=node("textarea");view.readOnly=true;view.spellcheck=false;view.value=original.text;
        const label=node("label","Untrusted original excerpt");view.id="source-"+i;label.htmlFor=view.id;
        const choice=node("select");choice.id="state-"+i;
        const choiceLabel=node("label","Explicit disposition");choiceLabel.htmlFor=choice.id;
        const blankOption=node("option","Choose explicitly");blankOption.value="";choice.append(blankOption);
        states.forEach((state,j)=>{const option=node("option",labels[j]);option.value=state;choice.append(option);});
        choice.value=row.state||"";
        const add=node("button","Mask highlighted range");add.type="button";add.disabled=row.state!=="mask_ranges";
        const list=node("ol"),preview=node("pre");
        const previewLabel=node("p","Candidate preview (still private and untrusted)");
        function refresh(){
          list.replaceChildren();
          row.ranges.forEach((range,j)=>{
            const item=node("li","Bytes "+range.start_byte+"–"+range.end_byte_exclusive+" (exclusive)");
            const remove=node("button","Remove");remove.type="button";
            remove.addEventListener("click",()=>{if(busy)return;row.ranges.splice(j,1);epoch++;digestText.textContent="";refresh();sync();});
            item.append(remove);list.append(item);
          });
          try{preview.textContent=row.state===null?"No disposition":transform(original,row)??"Omitted";}
          catch(_){preview.textContent="Invalid selected range";}
          add.disabled=row.state!=="mask_ranges"||view.value!==original.text;
        }
        choice.addEventListener("change",()=>{
          epoch++;row.state=choice.value||null;
          if(row.state!=="mask_ranges")row.ranges=[];
          digestText.textContent="";refresh();sync();
        });
        add.addEventListener("click",()=>{
          if(busy||row.state!=="mask_ranges"||view.value!==original.text)return;
          try{
            const next=selectRange(original,view.selectionStart,view.selectionEnd);
            const ranges=[...row.ranges,next].sort((a,b)=>a.start_byte-b.start_byte);
            if(ranges.length>maxPerRow||ranges.some((r,j)=>j&&r.start_byte<ranges[j-1].end_byte_exclusive)||
              ranges.reduce((n,r)=>n+r.end_byte_exclusive-r.start_byte,0)>=original.raw.length||
              drafts.reduce((n,r)=>n+r.ranges.length,0)>=maxRanges)
              throw Error("Invalid range selection");
            row.ranges=ranges;epoch++;digestText.textContent="";refresh();sync();
          }catch(_){show("Range refused; select whole, nonoverlapping characters without masking the entire excerpt.");}
        });
        article.append(label,view,choiceLabel,choice,add,list,previewLabel,preview);
        refresh();rows.append(article);
      });
      sync();
    }
    async function run(fn){
      if(busy||!valid)return;
      busy=true;sync();
      try{await fn();}catch(_){show("Private operation refused. Inspect exact file, choices and local digests.");}
      finally{busy=false;sync();}
    }
    async function download(asCheckpoint){
      const before=epoch;
      const result=await prepare(data,originals,drafts,asCheckpoint);
      if(before!==epoch)throw Error("Choices changed during verification");
      const url=root.URL.createObjectURL(new Blob([result.bytes],{type:"application/json"}));
      const link=node("a");link.href=url;
      link.download=asCheckpoint?"private-mask-checkpoint.json":"private-mask-choices.json";
      document.body.append(link);link.click();link.remove();
      root.setTimeout(()=>root.URL.revokeObjectURL(url),1000);
      digestText.textContent=result.sha;
      show("Record this file SHA-256 independently. "+
        (asCheckpoint?"Checkpoint is not final choices.":"Authoritative Python validation remains required."));
    }
    try{
      data=JSON.parse(id("workbench-data").textContent);
      receipt=validateData(data);
      verified(data).then(()=>{
        valid=true;
        packetFile.addEventListener("change",()=>{
          epoch++;originals=null;drafts=[];rows.replaceChildren();permission.checked=false;
          restoreFile.value="";restorePin.value="";replace.checked=false;digestText.textContent="";
          sync();show("Confirm permission to inspect the selected exact local packet.");
        });
        permission.addEventListener("change",()=>{
          epoch++;if(!permission.checked&&originals){clear();show("Private text view cleared.");}sync();
        });
        loadButton.addEventListener("click",()=>run(async()=>{
          if(!permission.checked||!packetFile.files||packetFile.files.length!==1||
            packetFile.files[0].size!==data.packet_byte_count)throw Error("Exact local packet required");
          const before=epoch,candidate=await load(data,new Uint8Array(await packetFile.files[0].arrayBuffer()));
          if(before!==epoch||!permission.checked)throw Error("Local selection changed");
          originals=candidate;drafts=blank(receipt);epoch++;digestText.textContent="";
          render();show("Exact local packet verified. Every excerpt requires an explicit disposition.");
        }));
        clearButton.addEventListener("click",()=>{clear();show("Local private text and draft cleared.");});
        final.addEventListener("click",()=>run(()=>download(false)));
        checkpoint.addEventListener("click",()=>run(()=>download(true)));
        restoreButton.addEventListener("click",()=>run(async()=>{
          if(!replace.checked||!restoreFile.files||restoreFile.files.length!==1||
            restoreFile.files[0].size>data.maximum_choices_bytes)throw Error("Explicit local restore required");
          const before=epoch,source=originals;
          const result=await restore(data,source,new Uint8Array(await restoreFile.files[0].arrayBuffer()),restorePin.value);
          if(before!==epoch||source!==originals||!replace.checked)throw Error("Draft changed during restore");
          drafts=result.drafts;epoch++;replace.checked=false;restoreFile.value="";restorePin.value="";
          digestText.textContent="";render();show("Exact private choices restored.");
        }));
        sync();show("Choose the exact local excerpt packet and confirm permission to inspect.");
      }).catch(()=>show("Original receipt verification failed."));
    }catch(_){show("Private workbench refused invalid metadata.");}
  }
  const api={canonical,digest,validateData,verified,blank,load,selectRange,transform,validateRows,
    prepare,restore,mount};
  if(typeof module!=="undefined"&&module.exports)module.exports=api;
  else if(root.document)mount(root.document);
})(typeof globalThis!=="undefined"?globalThis:this);
