/* Offline source profile binding authoring; no external resources or stored permission. */
(function(root) {
  "use strict";
  const encoder = new TextEncoder();
  const format = "openworkgraph.delivery-advisory-manual-evidence-profile-worksheet.v1";
  const inputFormat = "openworkgraph.delivery-advisory-manual-evidence-profile-bindings.v1";
  const pinField = "manual_evidence_profile_worksheet_sha256";
  const isPin = value => typeof value === "string" && /^[0-9a-f]{64}$/.test(value);
  const own = (obj,key) => Object.prototype.hasOwnProperty.call(obj,key);
  const plain = obj => obj && Object.getPrototypeOf(obj) === Object.prototype;
  function exact(obj,keys) {
    return plain(obj) && Object.keys(obj).length === keys.length && keys.every(key=>own(obj,key));
  }
  function ascii(value) {
    return JSON.stringify(value).replace(/[\u007f-\uffff]/g,
      char=>"\\u"+char.charCodeAt(0).toString(16).padStart(4,"0"));
  }
  function canonical(value) {
    if (value === null) return "null";
    if (typeof value === "string") return ascii(value);
    if (typeof value === "boolean") return String(value);
    if (Number.isSafeInteger(value)) return String(value);
    if (Array.isArray(value)) return "["+value.map(canonical).join(",")+"]";
    if (plain(value)) return "{"+Object.keys(value).sort().map(key=>ascii(key)+":"+canonical(value[key])).join(",")+"}";
    throw Error("Unsupported canonical JSON value");
  }
  async function digest(bytes) {
    if (!root.crypto || !root.crypto.subtle) throw Error("Local SHA-256 unavailable");
    return Array.from(new Uint8Array(await root.crypto.subtle.digest("SHA-256",bytes)),
      b=>b.toString(16).padStart(2,"0")).join("");
  }
  function validateWorksheet(data) {
    const keys=["format","stage","parent_stage","parent_profile_bytes_sha256",
      "inherited_source_binding_count","total_source_binding_count","new_source_binding_count",
      "source_fields","maximum_input_bytes","maximum_path_characters","maximum_byte_limit",
      "binding_input_format","source_values_included","source_artifacts_verified",
      "local_confirmation_stored","execution_authorized",pinField];
    if (!exact(data,keys) || data.format !== format || data.binding_input_format !== inputFormat ||
        typeof data.stage !== "string" || !/^[a-z][a-z-]{1,63}$/.test(data.stage) ||
        !isPin(data[pinField]) ||
        !Number.isSafeInteger(data.maximum_input_bytes) || data.maximum_input_bytes < 1 ||
        data.maximum_input_bytes > 524288 ||
        !Number.isSafeInteger(data.maximum_path_characters) || data.maximum_path_characters < 1 ||
        data.maximum_path_characters > 4096 ||
        !Number.isSafeInteger(data.maximum_byte_limit) || data.maximum_byte_limit < 1 ||
        data.maximum_byte_limit > 134217728 ||
        !Number.isSafeInteger(data.inherited_source_binding_count) || data.inherited_source_binding_count < 0 ||
        !Number.isSafeInteger(data.total_source_binding_count) || data.total_source_binding_count > 120 ||
        !Number.isSafeInteger(data.new_source_binding_count) || data.new_source_binding_count < 1 ||
        data.inherited_source_binding_count + data.new_source_binding_count !== data.total_source_binding_count ||
        !Array.isArray(data.source_fields) || data.source_fields.length !== data.new_source_binding_count ||
        data.source_values_included !== false || data.source_artifacts_verified !== false ||
        data.local_confirmation_stored !== false || data.execution_authorized !== false)
      throw Error("Invalid original private binding worksheet");
    if (data.parent_stage === null) {
      if (data.parent_profile_bytes_sha256 !== null || data.inherited_source_binding_count !== 0)
        throw Error("Invalid new profile worksheet");
    } else if (typeof data.parent_stage !== "string" || !/^[a-z][a-z-]{1,63}$/.test(data.parent_stage) ||
               !isPin(data.parent_profile_bytes_sha256) || data.inherited_source_binding_count < 1)
      throw Error("Invalid extension worksheet binding");
    const seen = new Set();
    for (const field of data.source_fields) {
      if (!exact(field,["flag","kind","choices","value"]) ||
          typeof field.flag !== "string" || !/^--[a-z][a-z0-9-]{1,80}$/.test(field.flag) ||
          seen.has(field.flag) || ["--confirm-local","--show-private-json","--output","--expected-sha256"].includes(field.flag) ||
          !["path","pin","positive_int","enum"].includes(field.kind) || field.value !== null ||
          !Array.isArray(field.choices)) throw Error("Invalid source field worksheet");
      if (field.kind === "enum") {
        if (field.flag !== "--kind" || !field.choices.length ||
            !field.choices.every(choice=>typeof choice==="string" && /^[a-z][a-z0-9_-]*$/.test(choice)) ||
            new Set(field.choices).size !== field.choices.length) throw Error("Invalid fixed source kind");
      } else if (field.choices.length ||
                 (field.kind==="pin" && !field.flag.endsWith("-sha256")) ||
                 (field.kind==="positive_int" && !field.flag.startsWith("--max-"))) {
        throw Error("Invalid typed source field");
      }
      seen.add(field.flag);
    }
    return data;
  }
  function scalar(field,value,data) {
    if (field.kind==="pin") {
      if (!isPin(value)) throw Error("Expected independent lowercase SHA-256.");
      return value;
    }
    if (field.kind==="positive_int") {
      if (typeof value !== "string" || !/^[1-9][0-9]*$/.test(value)) throw Error("Expected a positive decimal integer.");
      const number=Number(value);
      if (!Number.isSafeInteger(number) || number>data.maximum_byte_limit) throw Error("Byte limit exceeds profile bound.");
      return number;
    }
    if (field.kind==="enum") {
      if (typeof value!=="string" || !field.choices.includes(value)) throw Error("Select an explicit fixed source kind.");
      return value;
    }
    // Browser checks are deliberately conservative and structural.
    // Python performs authoritative platform-specific canonical path
    // resolution and nonsymlink checks, without browser file discovery.
    if (typeof value!=="string" || !value || Array.from(value).length>data.maximum_path_characters ||
        /[\p{C}\p{Zl}\p{Zp}]/u.test(value) ||
        !(/^\//.test(value) || /^[A-Za-z]:[\\/]/.test(value) || /^\\\\[^\\]+\\[^\\]+/.test(value)))
      throw Error("Enter a bounded absolute local path.");
    if (value==="/" || /^[A-Za-z]:[\\/]$/.test(value) || /(?:^|[\\/])\.{1,2}(?:[\\/]|$)/.test(value))
      throw Error("Use a canonical nonroot path without dot segments.");
    return value;
  }
  async function prepare(data,values,hasher=digest) {
    let checked;
    try {
      checked=validateWorksheet(data);
      const body={...checked};delete body[pinField];
      if(await hasher(encoder.encode(canonical(body)))!==checked[pinField]) throw Error("Worksheet digest differs");
    } catch (_) {
      return {ok:false,issues:["Original worksheet identity or local SHA-256 could not be verified."]};
    }
    if (!exact(values,checked.source_fields.map(field=>field.flag)))
      return {ok:false,issues:["Every original new source field must be provided exactly once."]};
    const bindings={},issues=[];
    for(const field of checked.source_fields) {
      try { bindings[field.flag]=scalar(field,values[field.flag],checked); }
      catch(error) { if(issues.length<50) issues.push(field.flag+": "+error.message); }
    }
    if(issues.length) return {ok:false,issues};
    const value={format:inputFormat,stage:checked.stage,bindings};
    const bytes=encoder.encode(canonical(value));
    if(bytes.length>checked.maximum_input_bytes) return {ok:false,issues:["Complete binding input exceeds byte budget."]};
    let sha;
    try{sha=await hasher(bytes);}catch(_){sha=null;}
    if(!isPin(sha))return {ok:false,issues:["Local SHA-256 failed. Use the authoritative Python CLI."]};
    return {ok:true,value,bytes,digest:sha,authoritative:false};
  }
  function mount(document,data) {
    const form=document.getElementById("fields"), status=document.getElementById("status");
    const button=document.getElementById("download"), copy=document.getElementById("copy");
    const digestOutput=document.getElementById("digest"), issues=document.getElementById("issues");
    function el(tag,text,parent) {
      const node=document.createElement(tag);if(text!==undefined)node.textContent=text;
      if(parent)parent.appendChild(node);return node;
    }
    try{validateWorksheet(data);}catch(_){status.textContent="Invalid worksheet. Re-export locally.";return;}
    const controls=[];
    for(const field of data.source_fields) {
      const article=el("article",undefined,form), label=el("label",field.flag,article);
      el("p",({path:"Absolute canonical private local path",pin:"Independently recorded lowercase SHA-256",
        positive_int:"Explicit positive byte limit",enum:"Fixed source kind"})[field.kind],article);
      let control;
      if(field.kind==="enum") {
        control=el("select",undefined,label);
        const first=el("option","Choose explicitly…",control);first.value="";
        for(const choice of field.choices){const option=el("option",choice,control);option.value=choice;}
      } else {
        control=el("input",undefined,label);control.type="text";
        control.autocomplete="off";control.spellcheck=false;
        control.maxLength=field.kind==="pin"?64:field.kind==="positive_int"?12:data.maximum_path_characters*2;
        if(field.kind==="positive_int")control.inputMode="numeric";
      }
      control.addEventListener("input",update);control.addEventListener("change",update);
      controls.push({field,control});
    }
    let generation=0,last=null;
    function values(){return Object.fromEntries(controls.map(({field,control})=>[field.flag,control.value]));}
    function update(){
      generation++;last=null;digestOutput.textContent="";copy.disabled=true;issues.replaceChildren();
      const completed=controls.filter(row=>row.control.value!=="").length;
      status.textContent=completed+" / "+controls.length+" fields entered. Values remain local and unsaved.";
      button.disabled=completed!==controls.length;
    }
    button.addEventListener("click",async()=>{
      const current=generation;button.disabled=true;status.textContent="Preparing canonical local binding input…";
      const result=await prepare(data,values());
      if(current!==generation)return;
      button.disabled=false;issues.replaceChildren();
      if(!result.ok){for(const issue of result.issues)el("li",issue,issues);status.textContent="No file generated.";return;}
      last=result;digestOutput.textContent=result.digest;copy.disabled=false;
      const url=root.URL.createObjectURL(new Blob([result.bytes],{type:"application/json"}));
      const link=el("a","Download private binding input",document.body);
      link.href=url;link.download="private-source-profile-bindings.json";link.click();link.remove();
      root.setTimeout(()=>root.URL.revokeObjectURL(url),1000);
      status.textContent="Download requested. Save privately, record the digest, then use create-preview or extend-preview. No operation was run.";
    });
    copy.addEventListener("click",async()=>{
      const prepared=last;if(!prepared)return;
      try{await root.navigator.clipboard.writeText(prepared.digest);if(last===prepared)status.textContent="Digest copied.";}
      catch(_){status.textContent="Clipboard unavailable; select the displayed digest manually.";}
    });
    update();
  }
  const api={canonical,validateWorksheet,scalar,prepare,mount};
  if(typeof module!=="undefined"&&module.exports)module.exports=api;
  else if(root.document){
    try{mount(root.document,JSON.parse(root.document.getElementById("worksheet-data").textContent));}
    catch(_){root.document.getElementById("status").textContent="Invalid worksheet. Re-export locally.";}
  }
})(typeof globalThis!=="undefined"?globalThis:this);
