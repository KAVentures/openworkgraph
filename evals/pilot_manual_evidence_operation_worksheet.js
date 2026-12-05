/* Author typed fresh controls for exactly one existing local OWG operation.
 * Browser validation is structural. Python validates the authoritative profile
 * and exact source-bound operation. No command, source read or stored authority.
 */
(function(root){
  "use strict";
  const encoder=new TextEncoder();
  const pinField="profile_operation_worksheet_sha256";
  const format="openworkgraph.delivery-advisory-profile-operation-worksheet.v1";
  const inputFormat="openworkgraph.delivery-advisory-profile-operation-controls.v1";
  const falseFields=["source_artifacts_verified","operation_executed","operation_completion_verified",
    "local_confirmation_stored","disclosure_permission_stored","execution_authorized",
    "source_values_in_report","fresh_values_in_report"];
  const kinds=["path","pin","positive_int","offset","page_limit","enum",
    "request_aliases","question_aliases","comparison_claim_aliases"];
  const aliasPatterns={
    request_aliases:/^F(?:00[1-9]|0[1-9][0-9]|100)-Q0[1-4]$/,
    question_aliases:/^Q(?:00[1-9]|0[1-4][0-9]|050)$/,
    comparison_claim_aliases:/^B00[1-6]-Q(?:00[1-9]|0[1-4][0-9]|050)-C0[1-5]$/,
  };
  const allowedAliases={request_aliases:"--request",question_aliases:"--question",comparison_claim_aliases:"--claim"};
  const pin=value=>typeof value==="string"&&/^[0-9a-f]{64}$/.test(value);
  const own=(object,key)=>Object.prototype.hasOwnProperty.call(object,key);
  const plain=value=>value!==null&&typeof value==="object"&&Object.getPrototypeOf(value)===Object.prototype;
  const exact=(value,keys)=>plain(value)&&Object.keys(value).length===keys.length&&keys.every(key=>own(value,key));
  const integer=(value,min,max)=>Number.isSafeInteger(value)&&value>=min&&value<=max;
  function ascii(value){
    return JSON.stringify(value).replace(/[\u007f-\uffff]/g,
      char=>"\\u"+char.charCodeAt(0).toString(16).padStart(4,"0"));
  }
  function canonical(value){
    if(value===null)return "null";
    if(typeof value==="string")return ascii(value);
    if(typeof value==="boolean")return String(value);
    if(Number.isSafeInteger(value))return String(value);
    if(Array.isArray(value))return "["+value.map(canonical).join(",")+"]";
    if(plain(value))return "{"+Object.keys(value).sort().map(key=>ascii(key)+":"+canonical(value[key])).join(",")+"}";
    throw Error("Unsupported canonical JSON value");
  }
  async function digest(bytes){
    if(!root.crypto||!root.crypto.subtle)throw Error("Local SHA-256 unavailable");
    return Array.from(new Uint8Array(await root.crypto.subtle.digest("SHA-256",bytes)),
      b=>b.toString(16).padStart(2,"0")).join("");
  }
  function validateWorksheet(data){
    const keys=["format","profile_bytes_sha256","stage","local_operation","source_binding_count",
      "fresh_fields","required_fresh_field_count","optional_fresh_field_count","private_json_opt_in_allowed",
      "explicit_private_json_required_at_invocation","maximum_input_bytes","maximum_path_characters",
      "maximum_byte_limit","controls_input_format","fresh_local_confirmation_required_at_invocation",
      "independent_operation_reselection_required_at_invocation","preflight_is_not_source_verification",
      ...falseFields,pinField];
    if(!exact(data,keys)||data.format!==format||data.controls_input_format!==inputFormat||
      !pin(data.profile_bytes_sha256)||!pin(data[pinField])||
      typeof data.stage!=="string"||!/^[a-z][a-z-]{1,63}$/.test(data.stage)||
      typeof data.local_operation!=="string"||!/^[a-z][a-z-]{1,63}$/.test(data.local_operation)||
      !integer(data.source_binding_count,1,120)||!integer(data.maximum_input_bytes,1,524288)||
      !integer(data.maximum_path_characters,1,4096)||!integer(data.maximum_byte_limit,1,134217728)||
      !Array.isArray(data.fresh_fields)||data.fresh_fields.length>32||
      !integer(data.required_fresh_field_count,0,32)||!integer(data.optional_fresh_field_count,0,32)||
      data.required_fresh_field_count+data.optional_fresh_field_count!==data.fresh_fields.length||
      typeof data.private_json_opt_in_allowed!=="boolean"||
      typeof data.explicit_private_json_required_at_invocation!=="boolean"||
      (data.explicit_private_json_required_at_invocation&&!data.private_json_opt_in_allowed)||
      data.fresh_local_confirmation_required_at_invocation!==true||
      data.independent_operation_reselection_required_at_invocation!==true||
      data.preflight_is_not_source_verification!==true||falseFields.some(key=>data[key]!==false))
      throw Error("Invalid original operation worksheet");
    const names=new Set();
    let required=0;
    for(const field of data.fresh_fields){
      if(!exact(field,["flag","kind","choices","required","value"])||
        typeof field.flag!=="string"||!/^--[a-z][a-z0-9-]{1,80}$/.test(field.flag)||
        ["--confirm-local","--show-private-json","--profile","--profile-sha256","--local-operation",
          "--preflight-sha256","--controls","--controls-sha256"].includes(field.flag)||
        names.has(field.flag)||!kinds.includes(field.kind)||typeof field.required!=="boolean"||
        field.value!==null||!Array.isArray(field.choices))throw Error("Invalid fresh field definition");
      if(field.kind==="enum"){
        if(!["--family","--mode","--evaluation-task"].includes(field.flag)||!field.choices.length||
          !field.choices.every(choice=>typeof choice==="string"&&/^[a-z][a-z0-9_-]*$/.test(choice))||
          new Set(field.choices).size!==field.choices.length)throw Error("Invalid fixed choice contract");
      }else if(field.choices.length||
        (field.kind==="pin"&&!field.flag.endsWith("-sha256"))||
        (field.kind==="positive_int"&&!field.flag.startsWith("--max-"))||
        (field.kind==="offset"&&field.flag!=="--offset")||
        (field.kind==="page_limit"&&field.flag!=="--limit")||
        (own(aliasPatterns,field.kind)&&allowedAliases[field.kind]!==field.flag)){
        throw Error("Invalid typed fresh field contract");
      }
      names.add(field.flag);if(field.required)required++;
    }
    if(required!==data.required_fresh_field_count)throw Error("Fresh field denominator differs");
    return data;
  }
  function scalar(field,value,data){
    if(field.kind==="pin"){
      if(!pin(value))throw Error("Expected independent lowercase SHA-256.");
      return value;
    }
    if(["positive_int","offset","page_limit"].includes(field.kind)){
      if(typeof value!=="string"||!/^(0|[1-9][0-9]*)$/.test(value))throw Error("Expected an explicit decimal integer.");
      const number=Number(value),min=field.kind==="offset"?0:1;
      const max=field.kind==="offset"?1000000:field.kind==="page_limit"?100:data.maximum_byte_limit;
      if(!integer(number,min,max))throw Error("Integer outside allowed bound.");
      return number;
    }
    if(field.kind==="enum"){
      if(typeof value!=="string"||!field.choices.includes(value))throw Error("Select an explicit fixed choice.");
      return value;
    }
    if(own(aliasPatterns,field.kind)){
      if(typeof value!=="string")throw Error("Expected one exact alias per line.");
      const rows=value.split(/\r?\n/);
      const maximum=field.kind==="request_aliases"?100:50;
      if(rows.length<1||rows.length>maximum||rows.some(row=>!aliasPatterns[field.kind].test(row))||
        rows.join(",")!==Array.from(new Set(rows)).sort().join(","))
        throw Error("Enter distinct ordered exact aliases, one per line.");
      return rows;
    }
    // Browser checks are deliberately conservative; the authoritative
    // platform path resolver and private file checks run only in Python.
    if(typeof value!=="string"||!value||Array.from(value).length>data.maximum_path_characters||
      /[\p{C}\p{Zl}\p{Zp}]/u.test(value)||
      !(/^\//.test(value)||/^[A-Za-z]:[\\/]/.test(value)||/^\\\\[^\\]+\\[^\\]+/.test(value))||
      value==="/"||/^[A-Za-z]:[\\/]$/.test(value)||/(?:^|[\\/])\.{1,2}(?:[\\/]|$)/.test(value))
      throw Error("Enter a bounded absolute canonical nonroot local path.");
    return value;
  }
  async function prepare(data,values,hasher=digest){
    try{
      validateWorksheet(data);
      const body={...data};delete body[pinField];
      if(await hasher(encoder.encode(canonical(body)))!==data[pinField])throw Error("Worksheet digest differs");
    }catch(_){return {ok:false,issues:["Original worksheet identity or local SHA-256 could not be verified."]};}
    const names=data.fresh_fields.map(field=>field.flag);
    if(!plain(values)||Object.keys(values).some(key=>!names.includes(key)))
      return {ok:false,issues:["Unexpected fresh controls."]};
    const fresh={},issues=[];
    for(const field of data.fresh_fields){
      if(!own(values,field.flag)){
        if(field.required)issues.push(field.flag+": Required field is missing.");
        continue;
      }
      try{fresh[field.flag]=scalar(field,values[field.flag],data);}
      catch(error){issues.push(field.flag+": "+error.message);}
    }
    if(issues.length)return {ok:false,issues};
    const value={format:inputFormat,profile_bytes_sha256:data.profile_bytes_sha256,stage:data.stage,
      local_operation:data.local_operation,worksheet_sha256:data[pinField],fresh};
    const bytes=encoder.encode(canonical(value));
    if(bytes.length>data.maximum_input_bytes)return {ok:false,issues:["Complete control input exceeds byte budget."]};
    let sha;
    try{sha=await hasher(bytes);}catch(_){sha=null;}
    if(!pin(sha))return {ok:false,issues:["Local SHA-256 failed. Use the authoritative Python CLI."]};
    return {ok:true,value,bytes,digest:sha,authoritative:false};
  }
  function mount(document,data){
    validateWorksheet(data);
    const container=document.getElementById("fields"),status=document.getElementById("status");
    const download=document.getElementById("download"),copy=document.getElementById("copy");
    const digestOutput=document.getElementById("digest"),issues=document.getElementById("issues");
    const el=(tag,text,parent)=>{
      const node=document.createElement(tag);if(text!==undefined)node.textContent=text;
      if(parent)parent.appendChild(node);return node;
    };
    const controls=[];
    for(const field of data.fresh_fields){
      const article=el("article",undefined,container);
      const label=el("label",field.flag+(field.required?" (required)":" (optional)"),article);
      let control;
      if(field.kind==="enum"){
        control=el("select",undefined,label);el("option","Choose explicitly…",control).value="";
        field.choices.forEach(choice=>{el("option",choice,control).value=choice;});
      }else if(own(aliasPatterns,field.kind)){
        el("p","Distinct exact aliases, one per line, in canonical order.",article);
        control=el("textarea",undefined,label);control.rows=4;control.maxLength=2000;
      }else{
        control=el("input",undefined,label);control.type="text";
        control.maxLength=field.kind==="pin"?64:field.kind==="path"?data.maximum_path_characters*2:12;
        if(["positive_int","offset","page_limit"].includes(field.kind))control.inputMode="numeric";
      }
      control.autocomplete="off";control.spellcheck=false;
      control.addEventListener("input",update);control.addEventListener("change",update);
      controls.push({field,control});
    }
    let generation=0,last=null;
    function values(){
      return Object.fromEntries(controls.filter(({field,control})=>field.required||control.value!=="")
        .map(({field,control})=>[field.flag,control.value]));
    }
    function update(){
      generation++;last=null;digestOutput.textContent="";copy.disabled=true;issues.replaceChildren();
      const entered=controls.filter(row=>row.field.required&&row.control.value!=="").length;
      download.disabled=entered!==data.required_fresh_field_count;
      status.textContent=entered+" / "+data.required_fresh_field_count+
        " required controls entered. No operation has been run.";
    }
    download.addEventListener("click",async()=>{
      const current=generation;download.disabled=true;
      const result=await prepare(data,values());
      if(current!==generation)return;
      download.disabled=false;issues.replaceChildren();
      if(!result.ok){for(const issue of result.issues)el("li",issue,issues);status.textContent="No file generated.";return;}
      last=result;copy.disabled=false;digestOutput.textContent=result.digest;
      const url=root.URL.createObjectURL(new Blob([result.bytes],{type:"application/json"}));
      const link=el("a","Download private controls",document.body);
      link.href=url;link.download="private-operation-controls.json";link.click();link.remove();
      root.setTimeout(()=>root.URL.revokeObjectURL(url),1000);
      status.textContent="Download requested. Save privately, record its digest and use the local preflight. No operation was run.";
    });
    copy.addEventListener("click",async()=>{
      const result=last;if(!result)return;
      try{await root.navigator.clipboard.writeText(result.digest);if(last===result)status.textContent="Digest copied.";}
      catch(_){if(last===result)status.textContent="Clipboard unavailable; select the displayed digest manually.";}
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
