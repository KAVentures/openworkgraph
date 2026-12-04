/* Offline local byte-range authoring for retained OWG material.
 * No network, automatic storage, automatic disclosure or execution.
 */
(function(root) {
  "use strict";
  const prefix="openworkgraph.delivery-advisory-profile-branch-review-followup-material";
  const receiptFormat=prefix+"-package.v1";
  const scopeFormat=prefix+"-excerpt-scope.v1";
  const dataFormat=prefix+"-excerpt-workbench.v1";
  const receiptPin="branch_followup_material_package_sha256";
  const maxArtifact=4*1024*1024;
  const maxExcerpt=16*1024;
  const maxSelected=256*1024;
  const maxRanges=64;
  const maxPerArtifact=8;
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
  function sameBytes(a,b) {
    return a.length===b.length&&a.every((byte,i)=>byte===b[i]);
  }
  function validateData(data) {
    if(!exact(data,["format","receipt","receipt_bytes_sha256","maximum_scope_bytes",
      "source_text_embedded","execution_authorized"])||data.format!==dataFormat||
      !pin(data.receipt_bytes_sha256)||!integer(data.maximum_scope_bytes,1,131072)||
      data.source_text_embedded!==false||data.execution_authorized!==false)
      throw Error("Invalid private excerpt workbench");
    const r=data.receipt;
    if(!object(r)||r.format!==receiptFormat||!pin(r[receiptPin])||
      r.execution_authorized!==false||r.external_distribution_authorized!==false||
      r.original_paths_copied_into_package!==false||
      !integer(r.retained_artifact_count,1,128)||!Array.isArray(r.artifacts)||
      r.artifacts.length!==r.retained_artifact_count||
      !integer(r.retained_material_byte_count,1,32*1024*1024))
      throw Error("Invalid original material receipt");
    let sum=0;
    for(let i=0;i<r.artifacts.length;i++) {
      const row=r.artifacts[i],ordinal=i+1;
      if(!object(row)||row.ordinal!==ordinal||
        row.retained_filename!=="private-material-"+String(ordinal).padStart(3,"0")+".bin"||
        !integer(row.artifact_byte_count,1,maxArtifact)||!pin(row.artifact_bytes_sha256)||
        typeof row.reference!=="string"||!/^D[0-9]{4}$/.test(row.reference)||
        !["private_text","private_document","private_image","private_structured_data",
          "private_other"].includes(row.declared_kind)||row.byte_digest_verified!==true||
        row.external_distribution_authorized!==false)
        throw Error("Invalid retained artifact identity");
      sum+=row.artifact_byte_count;
    }
    if(sum!==r.retained_material_byte_count)throw Error("Material byte denominator differs");
    return r;
  }
  async function verified(data,hasher=digest) {
    const r=validateData(data);
    if(await hasher(encoder.encode(canonical(r)))!==data.receipt_bytes_sha256)
      throw Error("Original exact receipt bytes changed");
    const body={...r};delete body[receiptPin];
    if(await hasher(encoder.encode(canonical(body)))!==r[receiptPin])
      throw Error("Original exact receipt digest changed");
    return r;
  }
  function eligible(row) {
    return row.declared_kind==="private_text"||row.declared_kind==="private_structured_data";
  }
  function artifact(data,ordinal) {
    const r=validateData(data);
    if(!integer(ordinal,1,r.artifacts.length)||!eligible(r.artifacts[ordinal-1]))
      throw Error("Explicit eligible text artifact required");
    return r.artifacts[ordinal-1];
  }
  function decode(raw) {
    const text=new TextDecoder("utf-8",{fatal:true,ignoreBOM:true}).decode(raw);
    if(!sameBytes(encoder.encode(text),raw))throw Error("Exact UTF-8 bytes required");
    return text;
  }
  function validExcerpt(text) {
    return typeof text==="string"&&text.trim().length>0&&
      Array.from(text).every(c=>c==="\n"||c==="\r"||c==="\t"||!/\p{C}/u.test(c));
  }
  async function load(data,ordinal,bytes,hasher=digest) {
    await verified(data,hasher);
    const row=artifact(data,ordinal);
    if(!(bytes instanceof Uint8Array)||bytes.length!==row.artifact_byte_count)
      throw Error("Explicit local artifact bytes differ from retained identity");
    // Snapshot before hashing so asynchronous digest calculation cannot
    // verify different bytes from the ones subsequently decoded.
    const raw=bytes.slice();
    if(await hasher(raw)!==row.artifact_bytes_sha256)
      throw Error("Explicit local artifact bytes differ from retained identity");
    const text=decode(raw);
    return {ordinal,raw,text,artifactPin:row.artifact_bytes_sha256};
  }
  function boundary(text,index) {
    if(!integer(index,0,text.length))return false;
    if(index===0||index===text.length)return true;
    const before=text.charCodeAt(index-1),after=text.charCodeAt(index);
    return !(before>=0xd800&&before<=0xdbff&&after>=0xdc00&&after<=0xdfff);
  }
  async function choose(data,loaded,startChar,endChar,hasher=digest) {
    const row=artifact(data,loaded.ordinal);
    if(!(loaded.raw instanceof Uint8Array)||loaded.raw.length!==row.artifact_byte_count||
      loaded.artifactPin!==row.artifact_bytes_sha256)
      throw Error("Exact loaded material identity changed");
    const raw=loaded.raw.slice(),text=loaded.text;
    if(decode(raw)!==text||await hasher(raw)!==row.artifact_bytes_sha256)
      throw Error("Exact loaded material identity changed");
    if(!boundary(text,startChar)||!boundary(text,endChar)||endChar<=startChar)
      throw Error("Select a nonempty whole Unicode character range");
    const start=encoder.encode(text.slice(0,startChar)).length;
    const selected=encoder.encode(text.slice(startChar,endChar));
    if(!integer(selected.length,1,maxExcerpt)||!validExcerpt(decode(selected))||
      !sameBytes(selected,raw.slice(start,start+selected.length)))
      throw Error("Selected range is not bounded exact nonempty UTF-8 text");
    const sha=await hasher(selected);
    if(!pin(sha))throw Error("Local excerpt SHA-256 unavailable");
    return {artifact_ordinal:row.ordinal,artifact_bytes_sha256:row.artifact_bytes_sha256,
      start_byte:start,end_byte_exclusive:start+selected.length,excerpt_bytes_sha256:sha};
  }
  const rangeFields=["artifact_ordinal","artifact_bytes_sha256","start_byte",
    "end_byte_exclusive","excerpt_bytes_sha256"];
  function ordered(data,ranges) {
    if(!Array.isArray(ranges)||ranges.length>maxRanges)throw Error("Too many explicit ranges");
    const sorted=ranges.map(row=>{
      if(!exact(row,rangeFields))throw Error("Invalid exact range fields");
      const source=artifact(data,row.artifact_ordinal);
      if(row.artifact_bytes_sha256!==source.artifact_bytes_sha256||
        !pin(row.excerpt_bytes_sha256)||!integer(row.start_byte,0,source.artifact_byte_count-1)||
        !integer(row.end_byte_exclusive,row.start_byte+1,source.artifact_byte_count)||
        row.end_byte_exclusive-row.start_byte>maxExcerpt)throw Error("Invalid selected range");
      return {...row};
    }).sort((a,b)=>a.artifact_ordinal-b.artifact_ordinal||a.start_byte-b.start_byte);
    let total=0,previous=null,count=0;
    for(const row of sorted) {
      if(previous&&previous.artifact_ordinal===row.artifact_ordinal) {
        if(row.start_byte<previous.end_byte_exclusive)throw Error("Selected byte ranges overlap");
        count++;
      } else count=1;
      if(count>maxPerArtifact)throw Error("Too many ranges for one artifact");
      total+=row.end_byte_exclusive-row.start_byte;
      if(total>maxSelected)throw Error("Aggregate selected byte limit exceeded");
      previous=row;
    }
    return {rows:sorted,total};
  }
  async function prepare(data,ranges,hasher=digest) {
    const r=await verified(data,hasher);
    const result=ordered(data,ranges);
    if(!result.rows.length)throw Error("Select at least one exact range");
    const value={format:scopeFormat,branch_followup_material_package_sha256:r[receiptPin],
      excerpts:result.rows.map((row,i)=>({ordinal:i+1,...row}))};
    const bytes=encoder.encode(canonical(value));
    if(bytes.length>data.maximum_scope_bytes)throw Error("Canonical scope exceeds byte budget");
    const sha=await hasher(bytes);
    if(!pin(sha))throw Error("Local scope SHA-256 unavailable");
    return {value,bytes,sha,selectedBytes:result.total};
  }
  function mount(document) {
    const id=name=>document.getElementById(name);
    const status=id("status"),select=id("artifact"),file=id("source-file"),loadButton=id("load");
    const view=id("source-view"),add=id("add-range"),list=id("ranges"),clear=id("clear-source");
    const download=id("download"),digestText=id("digest"),consent=id("confirm-local-read");
    let data,loaded=null,ranges=[],busy=false,epoch=0,valid=false;
    const show=text=>{status.textContent=text;};
    function node(tag,text) {
      const el=document.createElement(tag);if(text!==undefined)el.textContent=text;return el;
    }
    function sync() {
      loadButton.disabled=!valid||busy||!consent.checked||!select.value;
      add.disabled=!valid||busy||!loaded;
      clear.disabled=!valid||busy||!loaded;
      download.disabled=!valid||busy||!ranges.length;
    }
    function forget() {
      epoch++;loaded=null;view.value="";file.value="";consent.checked=false;sync();
    }
    function render() {
      list.replaceChildren();
      const result=ordered(data,ranges);
      ranges=result.rows;
      for(let i=0;i<ranges.length;i++) {
        const row=ranges[i],item=node("li","Artifact "+row.artifact_ordinal+
          " · bytes "+row.start_byte+"–"+row.end_byte_exclusive+" (exclusive)");
        item.append(node("code"," "+row.excerpt_bytes_sha256+" "));
        const button=node("button","Remove");button.type="button";
        button.addEventListener("click",()=>{
          if(busy)return;
          epoch++;ranges.splice(i,1);digestText.textContent="";render();
        });
        item.append(button);list.append(item);
      }
      show(ranges.length+" selected ranges; "+result.total+" exact raw bytes. No external disclosure.");
      sync();
    }
    async function run(fn) {
      if(busy||!valid)return;
      busy=true;sync();
      try{await fn();}catch(_){show("Private operation refused. Check exact file identity, selection and local digest.");}
      finally{busy=false;sync();}
    }
    try {
      data=JSON.parse(id("workbench-data").textContent);
      const r=validateData(data);
      verified(data).then(()=>{
        for(const row of r.artifacts.filter(eligible)) {
          const option=node("option","Artifact "+row.ordinal+" · "+row.retained_filename+
            " · "+row.artifact_byte_count+" bytes");
          option.value=String(row.ordinal);select.append(option);
        }
        valid=true;
        select.addEventListener("change",()=>{forget();show("Select the exact private file explicitly.");});
        file.addEventListener("change",()=>{
          epoch++;loaded=null;view.value="";consent.checked=false;sync();
        });
        consent.addEventListener("change",()=>{epoch++;if(!consent.checked){loaded=null;view.value="";}sync();});
        clear.addEventListener("click",()=>{forget();show("Local source view cleared; selected byte identities retained.");});
        loadButton.addEventListener("click",()=>run(async()=>{
          if(!consent.checked||!file.files||file.files.length!==1)throw Error("Explicit local file required");
          const ordinal=Number(select.value),row=artifact(data,ordinal),before=epoch;
          if(file.files[0].size!==row.artifact_byte_count)throw Error("Wrong byte count");
          const candidate=await load(data,ordinal,new Uint8Array(await file.files[0].arrayBuffer()));
          if(before!==epoch||!consent.checked)throw Error("Selection changed during file verification");
          // Textarea values normalize CRLF on some browsers. Refuse rather
          // than risk incorrect mapping from displayed text to source bytes.
          view.value=candidate.text;
          if(view.value!==candidate.text){view.value="";throw Error("Source view changed line endings");}
          loaded=candidate;
          show("Exact local file verified. Highlight the permitted text, then add the range explicitly.");
        }));
        add.addEventListener("click",()=>run(async()=>{
          const before=epoch,source=loaded,start=view.selectionStart,end=view.selectionEnd;
          if(!source||view.value!==source.text)throw Error("Exact local text view changed");
          const row=await choose(data,source,start,end);
          if(before!==epoch||loaded!==source||view.selectionStart!==start||
            view.selectionEnd!==end)throw Error("Source selection changed");
          const next=ordered(data,[...ranges,row]);
          ranges=next.rows;epoch++;digestText.textContent="";render();
        }));
        download.addEventListener("click",()=>run(async()=>{
          const before=epoch,result=await prepare(data,ranges.map(x=>({...x})));
          if(before!==epoch)throw Error("Selected ranges changed");
          const url=root.URL.createObjectURL(new Blob([result.bytes],{type:"application/json"}));
          const link=node("a");link.href=url;link.download="private-material-excerpt-scope.json";
          document.body.append(link);link.click();link.remove();
          root.setTimeout(()=>root.URL.revokeObjectURL(url),1000);
          digestText.textContent=result.sha;
          show("Record this scope file SHA-256 independently. Authoritative local verification still required.");
        }));
        show(r.artifacts.some(eligible)?"Choose an eligible artifact and explicitly load its local bytes.":
          "No artifact was declared as eligible text. No scope can be authored.");
        sync();
      }).catch(()=>show("Original exact material receipt could not be verified."));
    }catch(_){show("Private workbench refused invalid receipt.");}
  }
  const api={canonical,digest,validateData,verified,artifact,load,choose,ordered,prepare,boundary,mount};
  if(typeof module!=="undefined"&&module.exports)module.exports=api;
  else if(root.document)mount(root.document);
})(typeof globalThis!=="undefined"?globalThis:this);
