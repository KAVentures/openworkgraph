"use strict";
const {test}=require("node:test");
const assert=require("node:assert/strict");
const {createHash}=require("node:crypto");
const fs=require("node:fs");
const path=require("node:path");
const vm=require("node:vm");
const api=require("../../evals/pilot_profile_quote_inspection_workbench.js");
const source=fs.readFileSync(path.join(__dirname,"../../evals/pilot_profile_quote_inspection_workbench.js"),"utf8");
const hash=async b=>createHash("sha256").update(b).digest("hex");
const enc=new TextEncoder(),dec=new TextDecoder();
const bytes=x=>enc.encode(x);
const pin=c=>c.repeat(64);
const prefix="openworkgraph.delivery-advisory-profile-branch-review-followup-material-excerpt-mask-analysis";
const rosterPrefix=prefix+"-quote-provenance-inspection";
const rosterPin="branch_quote_inspection_roster_sha256";

async function fixture({empty=false}={}){
  const first={claim_reference:"R001",statement:"Unverified synthetic claim <script>not executable</script>",
    kind:"observation",untrusted_model_output:true,claim_truth_verified:false,semantic_support_verified:false,
    citations:[{reference:"A001",quote:"[MASKED]",exact_quote_present_in_candidate:true,semantic_support_verified:false},
      {reference:"A001",quote:"aa",exact_quote_present_in_candidate:true,semantic_support_verified:false}]};
  const response={format:prefix+"-normalized-untrusted-response.v1",
    request_bytes_sha256:pin("a"),original_response_bytes_sha256:pin("b"),
    outcome:empty?"declined":"claims_returned",claims:empty?[]:[first],
    all_text_is_untrusted_model_output:true,separate_human_review_required:true,
    claim_truth_verified:false,citation_semantic_support_verified:false,
    execution_authorized:false,external_distribution_authorized:false};
  const raw=bytes(api.canonical(response));
  const occurrences=[
    {occurrence_ordinal:1,private_occurrence_row_sha256:pin("c"),candidate_start_byte:4,
      candidate_end_byte_exclusive:12,kind:"copied_source_only",copied_source_byte_count:8,
      inserted_marker_byte_count:0,default_selected:false},
    {occurrence_ordinal:2,private_occurrence_row_sha256:pin("d"),candidate_start_byte:20,
      candidate_end_byte_exclusive:28,kind:"inserted_marker_only",copied_source_byte_count:0,
      inserted_marker_byte_count:8,default_selected:false}
  ];
  const rows=empty?[]:[
    {citation_reference:"T0001",private_citation_row_sha256:pin("e"),claim_reference:"R001",
      portable_reference:"A001",candidate_reference:"C001",original_excerpt_reference:"E002",
      original_artifact_ordinal:2,literal_occurrence_count:2,retained_occurrence_count:2,
      unretained_occurrence_count:0,unique_literal_occurrence:false,occurrences},
    {citation_reference:"T0002",private_citation_row_sha256:pin("f"),claim_reference:"R001",
      portable_reference:"A001",candidate_reference:"C001",original_excerpt_reference:"E002",
      original_artifact_ordinal:2,literal_occurrence_count:3,retained_occurrence_count:1,
      unretained_occurrence_count:2,unique_literal_occurrence:false,occurrences:[
        {occurrence_ordinal:1,private_occurrence_row_sha256:pin("1"),candidate_start_byte:32,
          candidate_end_byte_exclusive:34,kind:"copied_source_only",copied_source_byte_count:2,
          inserted_marker_byte_count:0,default_selected:false}]}
  ];
  const roster={format:rosterPrefix+"-roster.v1",
    branch_analysis_quote_provenance_sha256:pin("2"),branch_followup_analysis_return_sha256:pin("3"),
    portable_request_bytes_sha256:pin("a"),response_outcome:response.outcome,claim_count:empty?0:1,
    citation_count:rows.length,literal_occurrence_count:empty?0:5,retained_occurrence_count:empty?0:3,
    unretained_occurrence_count:empty?0:2,rows,every_occurrence_initially_unselected:true,
    execution_authorized:false,external_distribution_authorized:false,model_intended_occurrence_inferred:false,
    citation_semantic_support_verified:false,human_inspection_completion_verified:false};
  roster[rosterPin]=await hash(bytes(api.canonical(roster)));
  const data={format:rosterPrefix+"-workbench.v1",roster,
    roster_bytes_sha256:await hash(bytes(api.canonical(roster))),
    normalized_response_bytes_sha256:await hash(raw),normalized_response_byte_count:raw.length,
    original_response_bytes_sha256:pin("b"),maximum_choices_bytes:524288,
    claim_text_embedded:false,execution_authorized:false};
  return {data,raw,response};
}
async function rebindRoster(data){
  delete data.roster[rosterPin];
  data.roster[rosterPin]=await hash(bytes(api.canonical(data.roster)));
  data.roster_bytes_sha256=await hash(bytes(api.canonical(data.roster)));
}
async function rebindResponse(data,response){
  const raw=bytes(api.canonical(response));
  data.normalized_response_byte_count=raw.length;
  data.normalized_response_bytes_sha256=await hash(raw);
  return raw;
}
function choose(data,drafts,i,ordinals){
  const row=drafts[i],source=data.roster.rows[i];
  row.state=ordinals.length?"selected_for_local_inspection":"not_selected";
  row.selected_occurrences=ordinals.map(n=>({occurrence_ordinal:n,
    private_occurrence_row_sha256:source.occurrences[n-1].private_occurrence_row_sha256}));
}
test("exact normalized response is required before displaying untrusted quotations",async()=>{
  const {data,raw}=await fixture(),loaded=await api.load(data,raw,hash);
  assert.equal(loaded.citations.length,2);
  assert.equal(loaded.citations[0].quote,"[MASKED]");
  assert.equal(loaded.citations[1].quote,"aa");
  assert.notEqual(loaded.raw,raw);
  const bad=raw.slice();bad[0]^=1;
  await assert.rejects(api.load(data,bad,hash),/bytes differ/);
  data.roster.rows[0].occurrences[0].default_selected=true;
  await assert.rejects(api.load(data,raw,hash));
});
test("no occurrence is implicitly selected, including unique matches",async()=>{
  const {data,raw}=await fixture(),loaded=await api.load(data,raw,hash);
  const drafts=api.blank(data.roster);
  assert(drafts.every(row=>row.state===null&&row.selected_occurrences.length===0));
  await assert.rejects(api.prepare(data,loaded,drafts,false,hash));
  const checkpoint=await api.prepare(data,loaded,drafts,true,hash);
  assert.equal(checkpoint.unresolved,2);
  assert.equal(checkpoint.value.format,rosterPrefix+"-checkpoint.v1");
  assert.equal(checkpoint.value.execution_authorized,false);
  assert(!dec.decode(checkpoint.bytes).includes("Unverified synthetic claim"));
});
test("explicit marker occurrence and explicit no selection produce canonical choices only",async()=>{
  const {data,raw}=await fixture(),loaded=await api.load(data,raw,hash),drafts=api.blank(data.roster);
  choose(data,drafts,0,[2]);choose(data,drafts,1,[]);
  const result=await api.prepare(data,loaded,drafts,false,hash);
  assert.equal(result.value.format,rosterPrefix+"-choices.v1");
  assert.equal(result.selected,1);
  assert.equal(result.unresolved,0);
  assert.deepEqual(result.value.choices,drafts);
  assert.equal(result.sha,await hash(result.bytes));
  assert.equal(dec.decode(result.bytes),api.canonical(result.value));
  assert(!dec.decode(result.bytes).includes("[MASKED]"));
  assert.deepEqual((await api.restore(data,loaded,result.bytes,result.sha,hash)).drafts,drafts);
});
test("unretained, duplicate, reordered and implicit selections fail closed",async()=>{
  const {data,raw}=await fixture(),loaded=await api.load(data,raw,hash);
  const valid=()=>{const drafts=api.blank(data.roster);choose(data,drafts,0,[1,2]);choose(data,drafts,1,[]);return drafts;};
  for(const mutate of [
    d=>d.pop(),d=>d.reverse(),d=>d[0].selected_occurrences.reverse(),
    d=>d[0].selected_occurrences.push(d[0].selected_occurrences[0]),
    d=>d[1].selected_occurrences=[{occurrence_ordinal:2,private_occurrence_row_sha256:pin("2")}],
    d=>d[0].selected_occurrences[0].private_occurrence_row_sha256=pin("0"),
    d=>d[0].selected_occurrences[0].occurrence_ordinal=true,
    d=>d[0].state="model_intended_occurrence",d=>d[0].state="not_selected",
    d=>d[0].selected_occurrences=[],d=>d[0].approved=true
  ]){
    const drafts=valid();mutate(drafts);
    await assert.rejects(api.prepare(data,loaded,drafts,false,hash));
  }
});
test("checkpoint restoration requires independent digest and exact unresolved denominator",async()=>{
  const {data,raw}=await fixture(),loaded=await api.load(data,raw,hash),drafts=api.blank(data.roster);
  choose(data,drafts,0,[1]);
  const checkpoint=await api.prepare(data,loaded,drafts,true,hash);
  const restored=await api.restore(data,loaded,checkpoint.bytes,checkpoint.sha,hash);
  assert.equal(restored.checkpoint,true);
  assert.equal(restored.unresolved,1);
  assert.deepEqual(restored.drafts,drafts);
  await assert.rejects(api.restore(data,loaded,checkpoint.bytes,pin("f"),hash));
  for(const value of [
    {...checkpoint.value,unresolved_count:0},
    {...checkpoint.value,execution_authorized:true},
    {...checkpoint.value,normalized_response_bytes_sha256:pin("4")},
    {...checkpoint.value,branch_quote_inspection_roster_sha256:pin("5")}
  ]){
    const raw=bytes(api.canonical(value));
    await assert.rejects(api.restore(data,loaded,raw,await hash(raw),hash));
  }
});
test("resealed inconsistent roster and normalized response fields are rejected",async()=>{
  for(const mutate of [
    r=>r.execution_authorized=true,
    r=>r.rows[0].occurrences[1].kind="copied_source_only",
    r=>r.rows[0].occurrences[1].default_selected=true,
    r=>r.rows[0].occurrences[1].candidate_start_byte=4,
    r=>r.literal_occurrence_count++,
    r=>r.rows[1].retained_occurrence_count++
  ]){
    const {data,raw}=await fixture();mutate(data.roster);await rebindRoster(data);
    await assert.rejects(api.load(data,raw,hash));
  }
  for(const mutate of [
    r=>r.execution_authorized=true,r=>r.claim_truth_verified=true,
    r=>r.claims[0].citations[0].reference="A999",
    r=>r.claims[0].citations[0].quote="Wrong length",
    r=>r.claims[0].citations[0].semantic_support_verified=true,
    r=>r.claims[0].citations.pop()
  ]){
    const {data,response}=await fixture();mutate(response);
    const raw=await rebindResponse(data,response);
    await assert.rejects(api.load(data,raw,hash));
  }
});
test("detached displayed rows and byte budget do not change authoritative choices",async()=>{
  const {data,raw}=await fixture(),loaded=await api.load(data,raw,hash),drafts=api.blank(data.roster);
  choose(data,drafts,0,[2]);choose(data,drafts,1,[]);
  loaded.citations[0].quote="Detached display";
  assert.equal((await api.prepare(data,loaded,drafts,false,hash)).selected,1);
  data.maximum_choices_bytes=1;
  await assert.rejects(api.prepare(data,loaded,drafts,false,hash),/budget/);
  data.maximum_choices_bytes=524288;loaded.raw[0]^=1;
  await assert.rejects(api.prepare(data,loaded,drafts,false,hash));
});
test("no-citation response cannot fabricate inspection choices",async()=>{
  const {data,raw}=await fixture({empty:true}),loaded=await api.load(data,raw,hash);
  assert.deepEqual(loaded.citations,[]);
  assert.deepEqual(api.blank(data.roster),[]);
  await assert.rejects(api.prepare(data,loaded,[],false,hash));
  await assert.rejects(api.prepare(data,loaded,[],true,hash));
});

class Element{
  constructor(tag,document){
    this.tagName=tag;this.document=document;this.children=[];this.listeners=new Map();
    this.textContent="";this.value="";this.disabled=false;this.checked=false;
    this.files=[];this.parent=null;this.id="";
  }
  append(...children){for(const child of children){this.children.push(child);child.parent=this;}}
  replaceChildren(...children){this.children.forEach(c=>c.parent=null);this.children=[];this.append(...children);}
  addEventListener(event,listener){const list=this.listeners.get(event)||[];list.push(listener);this.listeners.set(event,list);}
  async emit(event){for(const listener of this.listeners.get(event)||[])await listener({target:this});}
  click(){
    if(this.tagName==="a"){this.document.downloads.push({href:this.href,name:this.download});return;}
    if(!this.disabled)return this.emit("click");
  }
  remove(){if(this.parent){const i=this.parent.children.indexOf(this);if(i>=0)this.parent.children.splice(i,1);this.parent=null;}}
}
function find(element,predicate){
  if(predicate(element))return element;
  for(const child of element.children){const found=find(child,predicate);if(found)return found;}
  return null;
}
function all(element,predicate){
  return [...(predicate(element)?[element]:[]),...element.children.flatMap(child=>all(child,predicate))];
}
function fakeDocument(data){
  const document={downloads:[],createElement(tag){return new Element(tag,this);},
    getElementById(id){return find(this.body,e=>e.id===id);}};
  document.body=document.createElement("body");
  const controls={"status":"p","response-file":"input","confirm-local-read":"input",
    "load":"button","clear":"button","rows":"section","download-final":"button",
    "download-checkpoint":"button","restore":"button","restore-file":"input","restore-pin":"input",
    "confirm-replacement":"input","digest":"code","counts":"p","workbench-data":"script"};
  for(const [id,tag] of Object.entries(controls)){
    const el=document.createElement(tag);el.id=id;if(tag==="button")el.disabled=true;document.body.append(el);
  }
  document.getElementById("workbench-data").textContent=JSON.stringify(data);
  return document;
}
async function settle(){for(let i=0;i<60;i++)await Promise.resolve();}
async function mounted(data,{failCrypto=false}={}){
  const document=fakeDocument(data),blobs=new Map();
  let ordinal=0,pause=null;
  const crypto={subtle:{async digest(algorithm,raw){
    assert.equal(algorithm,"SHA-256");
    if(failCrypto)throw Error("unavailable");
    if(pause){const current=pause;pause=null;await current;}
    const result=createHash("sha256").update(raw).digest();
    return result.buffer.slice(result.byteOffset,result.byteOffset+result.byteLength);
  }}};
  const context={document,crypto,TextEncoder,TextDecoder,Blob,
    URL:{createObjectURL(blob){const url="blob:local-"+(++ordinal);blobs.set(url,blob);return url;},revokeObjectURL(){}},
    setTimeout(fn){fn();}};
  vm.runInNewContext(source,context,{filename:"offline-quote-inspection.js"});
  await settle();
  return {document,blobs,byId:id=>document.getElementById(id),
    pauseDigest(){let release;pause=new Promise(resolve=>{release=resolve;});return release;}};
}
function localFile(raw){
  return {size:raw.length,async arrayBuffer(){return raw.buffer.slice(raw.byteOffset,raw.byteOffset+raw.byteLength);}};
}
async function loadUI(ui,raw){
  ui.byId("response-file").files=[localFile(raw)];
  await ui.byId("response-file").emit("change");
  ui.byId("confirm-local-read").checked=true;
  await ui.byId("confirm-local-read").emit("change");
  await ui.byId("load").click();
}
async function setState(ui,i,state){
  const select=ui.byId("selection-state-"+i);
  select.value=state;await select.emit("change");
}
function occurrence(ui,i,j){
  return all(ui.byId("rows").children[i],el=>el.tagName==="input"&&el.type==="checkbox")[j];
}
async function checkOccurrence(ui,i,j){
  const box=occurrence(ui,i,j);
  box.checked=true;await box.emit("change");
}
async function downloaded(ui,index){
  const item=ui.document.downloads[index];assert(item);
  const raw=new Uint8Array(await ui.blobs.get(item.href).arrayBuffer());
  return {item,raw,sha:await hash(raw),value:JSON.parse(dec.decode(raw))};
}
test("actual UI loads only explicitly selected local response and never preselects occurrences",async()=>{
  const {data,raw}=await fixture(),ui=await mounted(data);
  assert.equal(ui.byId("rows").children.length,0);
  assert.equal(ui.byId("load").disabled,true);
  ui.byId("response-file").files=[localFile(raw)];
  await ui.byId("response-file").emit("change");
  assert.equal(ui.byId("load").disabled,true);
  await loadUI(ui,raw);
  assert.equal(ui.byId("rows").children.length,2);
  assert.equal(ui.byId("selection-state-0").value,"");
  assert.equal(occurrence(ui,0,0).checked,false);
  assert.equal(occurrence(ui,0,1).checked,false);
  assert.equal(ui.byId("download-final").disabled,true);
  const displayed=all(ui.byId("rows"),el=>el.tagName==="pre");
  assert(displayed.some(el=>el.textContent.includes("<script>not executable</script>")));
  assert(!all(ui.byId("rows"),el=>el.tagName==="script").length);
  await setState(ui,0,"selected_for_local_inspection");
  assert.equal(ui.byId("download-final").disabled,true);
  await checkOccurrence(ui,0,1);
  await setState(ui,1,"not_selected");
  assert.equal(ui.byId("download-final").disabled,false);
  await ui.byId("download-final").click();
  const saved=await downloaded(ui,0);
  assert.equal(saved.item.name,"private-quote-inspection-choices.json");
  assert.equal(saved.value.choices[0].selected_occurrences[0].occurrence_ordinal,2);
  assert.equal(saved.value.choices[1].state,"not_selected");
  assert.equal(ui.byId("digest").textContent,saved.sha);
  assert(!dec.decode(saved.raw).includes("[MASKED]"));
});
test("actual UI checkpoint requires independent digest and explicit replacement",async()=>{
  const {data,raw}=await fixture(),ui=await mounted(data);
  await loadUI(ui,raw);
  await setState(ui,0,"selected_for_local_inspection");
  await checkOccurrence(ui,0,0);
  await ui.byId("download-checkpoint").click();
  const saved=await downloaded(ui,0);
  assert.equal(saved.value.unresolved_count,1);
  await setState(ui,0,"not_selected");await setState(ui,1,"not_selected");
  ui.byId("restore-file").files=[localFile(saved.raw)];
  ui.byId("restore-pin").value=saved.sha;
  await ui.byId("restore").click();
  assert.equal(ui.byId("selection-state-0").value,"not_selected");
  ui.byId("confirm-replacement").checked=true;ui.byId("restore-pin").value=pin("f");
  await ui.byId("restore").click();
  assert.equal(ui.byId("selection-state-0").value,"not_selected");
  ui.byId("restore-pin").value=saved.sha;
  await ui.byId("restore").click();
  assert.equal(ui.byId("selection-state-0").value,"selected_for_local_inspection");
  assert.equal(occurrence(ui,0,0).checked,true);
  assert.equal(ui.byId("selection-state-1").value,"");
  assert.equal(ui.byId("confirm-replacement").checked,false);
});
test("actual UI refuses an export if a choice changes during asynchronous verification",async()=>{
  const {data,raw}=await fixture(),ui=await mounted(data);
  await loadUI(ui,raw);await setState(ui,0,"not_selected");await setState(ui,1,"not_selected");
  const release=ui.pauseDigest(),exporting=ui.byId("download-final").click();
  await settle();await setState(ui,0,"selected_for_local_inspection");await checkOccurrence(ui,0,0);
  release();await exporting;
  assert.equal(ui.document.downloads.length,0);
  assert.equal(ui.byId("digest").textContent,"");
  assert.match(ui.byId("status").textContent,/refused/);
  await ui.byId("download-final").click();
  const saved=await downloaded(ui,0);
  assert.equal(saved.value.choices[0].selected_occurrences[0].occurrence_ordinal,1);
});
test("actual UI rejects changed local file and clears sensitive text when permission is withdrawn",async()=>{
  const {data,raw}=await fixture(),ui=await mounted(data);
  const changed=raw.slice();changed[0]^=1;
  await loadUI(ui,changed);
  assert.equal(ui.byId("rows").children.length,0);
  assert.match(ui.byId("status").textContent,/refused/);
  await loadUI(ui,raw);
  assert.equal(ui.byId("rows").children.length,2);
  ui.byId("confirm-local-read").checked=false;
  await ui.byId("confirm-local-read").emit("change");
  assert.equal(ui.byId("rows").children.length,0);
  assert.equal(ui.byId("download-checkpoint").disabled,true);
});
test("actual UI fails closed without cryptographic verification",async()=>{
  const {data,raw}=await fixture(),ui=await mounted(data,{failCrypto:true});
  assert.equal(ui.byId("load").disabled,true);
  assert.equal(ui.byId("download-final").disabled,true);
  assert.equal(ui.byId("rows").children.length,0);
  assert.match(ui.byId("status").textContent,/verification failed/);
});
