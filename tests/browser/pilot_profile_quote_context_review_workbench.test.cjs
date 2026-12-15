"use strict";

const assert=require("node:assert/strict");
const test=require("node:test");
const {createHash}=require("node:crypto");
const api=require("../../evals/pilot_profile_quote_context_review_workbench.js");
const enc=new TextEncoder(),dec=new TextDecoder();
const hash=async b=>createHash("sha256").update(b).digest("hex");
const pin=c=>c.repeat(64);
const prefix="openworkgraph.delivery-advisory-profile-branch-review-followup-material-excerpt-mask-analysis-quote-provenance-inspection-packet";
const reviewPrefix=prefix+"-human-review";
const rosterPin="branch_quote_context_review_roster_sha256";

async function fixture(){
  const rows=[
    {inspection_reference:"I0001",citation_reference:"T0001",claim_reference:"R001",
      portable_reference:"A001",selected_occurrence_ordinal:1,kind:"copied_source_only",
      copied_quote_byte_count:1,inserted_marker_quote_byte_count:0,
      untrusted_candidate_text:true,literal_quote_reconstructed_from_exact_segments:true,
      semantic_support_verified:false,human_inspection_completion_verified:false,
      candidate_context_start_byte:0,candidate_quote_start_byte:4,candidate_quote_end_byte_exclusive:5,
      candidate_context_end_byte_exclusive:7,before_byte_count:4,quote_byte_count:1,
      after_byte_count:2,candidate_context_byte_count:7,before_text:"🧪",quote_text:"Q",
      after_text:"é",context_left_truncated_by_budget:false,context_right_truncated_by_budget:true},
    {inspection_reference:"I0002",citation_reference:"T0002",claim_reference:"R002",
      portable_reference:"A002",selected_occurrence_ordinal:2,kind:"inserted_marker_only",
      copied_quote_byte_count:0,inserted_marker_quote_byte_count:8,
      untrusted_candidate_text:true,literal_quote_reconstructed_from_exact_segments:true,
      semantic_support_verified:false,human_inspection_completion_verified:false,
      candidate_context_start_byte:3,candidate_quote_start_byte:4,candidate_quote_end_byte_exclusive:12,
      candidate_context_end_byte_exclusive:13,before_byte_count:1,quote_byte_count:8,
      after_byte_count:1,candidate_context_byte_count:10,before_text:"<",quote_text:"[MASKED]",
      after_text:">",context_left_truncated_by_budget:true,context_right_truncated_by_budget:false}
  ];
  const packet={format:prefix+".v1",context_budget_bytes_per_side:4,selected_occurrence_count:2,
    contexts:rows,context_drawn_only_from_exact_transformed_portable_candidate:true,
    all_context_text_untrusted:true,original_unselected_and_masked_bytes_not_restored:true,
    local_private_inspection_only:true,execution_authorized:false,external_distribution_authorized:false,
    human_context_review_completed:false,masked_source_bytes_restored:false,
    claim_truth_verified:false,citation_semantic_support_verified:false};
  const raw=enc.encode(api.canonical(packet)),packetPin=await hash(raw);
  const rosterRows=await Promise.all(rows.map(async(row,i)=>({
    inspection_reference:row.inspection_reference,
    private_context_row_sha256:await hash(enc.encode(api.canonical(row))),
    citation_reference:row.citation_reference,claim_reference:row.claim_reference,
    portable_reference:row.portable_reference,selected_occurrence_ordinal:row.selected_occurrence_ordinal,
    kind:row.kind,copied_quote_byte_count:row.copied_quote_byte_count,
    inserted_marker_quote_byte_count:row.inserted_marker_quote_byte_count,
    before_byte_count:row.before_byte_count,quote_byte_count:row.quote_byte_count,
    after_byte_count:row.after_byte_count,context_left_truncated_by_budget:row.context_left_truncated_by_budget,
    context_right_truncated_by_budget:row.context_right_truncated_by_budget,
    private_occurrence_row_sha256:pin(i?"b":"a"),default_disposition:null
  })));
  const roster={format:reviewPrefix+"-roster.v1",branch_quote_inspection_packet_sha256:pin("1"),
    branch_quote_inspection_sha256:pin("2"),branch_analysis_quote_provenance_sha256:pin("3"),
    branch_followup_analysis_return_sha256:pin("4"),portable_request_bytes_sha256:pin("5"),
    context_packet_bytes_sha256:packetPin,context_budget_bytes_per_side:4,
    claim_count:2,citation_count:2,selected_candidate_count:2,omitted_candidate_count:1,
    literal_occurrence_count:7,retained_occurrence_count:5,unretained_occurrence_count:2,
    retained_unselected_occurrence_count:3,original_context_count:2,original_material_byte_count:99,
    inspection_selected_distinct_source_byte_count:1,context_text_byte_count_with_repetitions:17,
    rows:rosterRows,all_contexts_initially_without_disposition:true,
    private_context_and_claim_text_excluded:true,execution_authorized:false,
    external_distribution_authorized:false,human_context_review_completed:false,
    claim_truth_verified:false,no_further_check_is_semantic_approval:false,
    separate_source_check_authorized:false};
  roster[rosterPin]=await hash(enc.encode(api.canonical(roster)));
  const data={format:reviewPrefix+"-workbench.v1",roster,
    roster_bytes_sha256:await hash(enc.encode(api.canonical(roster))),
    context_packet_bytes_sha256:packetPin,context_packet_byte_count:raw.length,
    maximum_choices_bytes:2097152,context_text_embedded:false,execution_authorized:false};
  return {data,raw,packet};
}

async function setup(){
  const f=await fixture(),loaded=await api.load(f.data,f.raw,hash);
  return {...f,loaded,drafts:api.blank(f.data.roster)};
}
async function rebind(f,{rebindRows=false}={}){
  f.raw=enc.encode(api.canonical(f.packet));
  const packetPin=await hash(f.raw);
  f.data.context_packet_byte_count=f.raw.length;
  f.data.context_packet_bytes_sha256=packetPin;
  f.data.roster.context_packet_bytes_sha256=packetPin;
  if(rebindRows){
    for(let i=0;i<f.packet.contexts.length;i++)
      f.data.roster.rows[i].private_context_row_sha256=await hash(enc.encode(api.canonical(f.packet.contexts[i])));
  }
  delete f.data.roster[rosterPin];
  f.data.roster[rosterPin]=await hash(enc.encode(api.canonical(f.data.roster)));
  f.data.roster_bytes_sha256=await hash(enc.encode(api.canonical(f.data.roster)));
}

test("all exact private rows start unresolved; final choices require every row",async()=>{
  const {data,loaded,drafts}=await setup();
  assert.equal(loaded.rows.length,2);
  assert.equal(loaded.rows[0].before_text,"🧪");
  assert(drafts.every(row=>row.state===null&&row.private_reason===null));
  assert.equal(api.isResolved(drafts[0]),false);
  await assert.rejects(api.prepare(data,loaded,drafts,false,hash));
  const saved=await api.prepare(data,loaded,drafts,true,hash);
  assert.equal(saved.unresolved,2);
  assert.equal(saved.value.format,reviewPrefix+"-checkpoint.v1");
  assert.equal(saved.value.execution_authorized,false);
  assert(!dec.decode(saved.bytes).includes("[MASKED]"));
});

test("final choices retain only exact identities, explicit human states and private reasons",async()=>{
  const {data,loaded,drafts}=await setup();
  drafts[0].state="requires_separate_source_check";
  drafts[0].private_reason="Separate check requested 🧪";
  drafts[1].state="unreviewed";
  assert(drafts.every(api.isResolved));
  const result=await api.prepare(data,loaded,drafts,false,hash);
  assert.equal(result.value.format,reviewPrefix+"-choices.v1");
  assert.equal(result.recorded,1);
  assert.equal(result.unreviewed,1);
  assert.equal(result.unresolved,0);
  assert.deepEqual(result.value.choices,drafts);
  assert.equal(result.sha,await hash(result.bytes));
  assert.equal(dec.decode(result.bytes),api.canonical(result.value));
  assert(!dec.decode(result.bytes).includes("[MASKED]"));
  assert.deepEqual((await api.restore(data,loaded,result.bytes,result.sha,hash)).drafts,drafts);
});

test("checkpoint retains selected state without a reason as unresolved",async()=>{
  const {data,loaded,drafts}=await setup();
  drafts[0].state="requires_separate_claim_review";
  drafts[1].state="declined";
  drafts[1].private_reason="Separate process";
  const result=await api.prepare(data,loaded,drafts,true,hash);
  assert.equal(result.unresolved,1);
  const restored=await api.restore(data,loaded,result.bytes,result.sha,hash);
  assert.equal(restored.checkpoint,true);
  assert.equal(restored.unresolved,1);
  assert.deepEqual(restored.drafts,drafts);
  await assert.rejects(api.prepare(data,loaded,restored.drafts,false,hash));
  const changed=enc.encode(api.canonical({...result.value,unresolved_count:0}));
  await assert.rejects(api.restore(data,loaded,changed,await hash(changed),hash));
});

test("private reasons use strict nonempty single-line UTF-8 byte budget",async()=>{
  for(const reason of ["", " ", " padded", "padded ", "a\nb", "a\tb", "a\u0000b",
    "a\u202eb", "a\u00a0b", "\ud800", "🧪".repeat(251)]){
    assert.equal(api.validReason(reason),false,JSON.stringify(reason));
  }
  assert(api.validReason("🧪".repeat(250)));
  assert(api.validReason("Ordinary reason"));
  const {data,loaded,drafts}=await setup();
  drafts[0].state="unreviewed";drafts[0].private_reason="Forbidden";
  drafts[1].state="declined";drafts[1].private_reason="Reason";
  await assert.rejects(api.prepare(data,loaded,drafts,false,hash));
  drafts[0].private_reason=null;drafts[1].private_reason="🧪".repeat(251);
  await assert.rejects(api.prepare(data,loaded,drafts,false,hash));
});

test("filtering or editing displayed rows cannot silently omit required choices",async()=>{
  const {data,loaded,drafts}=await setup();
  drafts[0].state="declined";drafts[0].private_reason="Private reason";
  drafts[1].state="unreviewed";
  await assert.rejects(api.prepare(data,loaded,drafts.slice(0,1),false,hash));
  await assert.rejects(api.prepare(data,loaded,[drafts[1],drafts[0]],false,hash));
  loaded.rows[0].quote_text="Detached alteration";
  const result=await api.prepare(data,loaded,drafts,false,hash);
  assert.equal(result.recorded,1);
  loaded.raw[0]^=1;
  await assert.rejects(api.prepare(data,loaded,drafts,false,hash));
});

test("exact packet and every row digest required even for unreviewed entries",async()=>{
  const f=await fixture();
  const tampered=f.raw.slice();tampered[0]^=1;
  await assert.rejects(api.load(f.data,tampered,hash),/bytes differ/);
  f.packet.contexts[1].quote_text="[CHANGED";
  await rebind(f);
  await assert.rejects(api.load(f.data,f.raw,hash),/row bytes differ/);
});

test("resealed inconsistent coordinates, flags, and UTF-8 partitions are refused",async()=>{
  for(const mutate of [
    p=>p.execution_authorized=true,
    p=>p.contexts[0].human_inspection_completion_verified=true,
    p=>p.contexts[0].quote_text="🧪",
    p=>p.contexts[1].candidate_context_end_byte_exclusive++,
    p=>p.contexts[0].context_left_truncated_by_budget=true,
    p=>p.contexts[0].private_path="/private"
  ]){
    const f=await fixture();mutate(f.packet);await rebind(f,{rebindRows:true});
    await assert.rejects(api.load(f.data,f.raw,hash));
  }
});

test("reject implicit permission and different original roster, choices, or receipt binding",async()=>{
  const {data,loaded,drafts}=await setup();
  drafts[0].state="unreviewed";drafts[1].state="unreviewed";
  const result=await api.prepare(data,loaded,drafts,false,hash);
  await assert.rejects(api.restore(data,loaded,result.bytes,pin("f"),hash));
  const changed=enc.encode(api.canonical({...result.value,branch_quote_context_review_roster_sha256:pin("f")}));
  await assert.rejects(api.restore(data,loaded,changed,await hash(changed),hash));
  drafts[1].state="verified";await assert.rejects(api.prepare(data,loaded,drafts,false,hash));
  drafts[1].state="unreviewed";drafts[1].authorization=true;
  await assert.rejects(api.prepare(data,loaded,drafts,false,hash));
  data.roster.execution_authorized=true;
  await assert.rejects(api.prepare(data,loaded,drafts,false,hash));
});

test("noncanonical files and byte budgets fail closed",async()=>{
  const {data,loaded,drafts}=await setup();
  drafts[0].state="unreviewed";drafts[1].state="unreviewed";
  const result=await api.prepare(data,loaded,drafts,false,hash);
  const noncanonical=enc.encode(JSON.stringify(result.value,null,2));
  await assert.rejects(api.restore(data,loaded,noncanonical,await hash(noncanonical),hash));
  data.maximum_choices_bytes=1;
  await assert.rejects(api.prepare(data,loaded,drafts,false,hash),/budget/);
});


const fs=require("node:fs");
const path=require("node:path");
const vm=require("node:vm");
const source=fs.readFileSync(path.join(__dirname,"../../evals/pilot_profile_quote_context_review_workbench.js"),"utf8");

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
  const controls={"status":"p","packet-file":"input","confirm-local-read":"input",
    "load":"button","clear":"button","rows":"section","download-final":"button",
    "download-checkpoint":"button","restore":"button","restore-file":"input","restore-pin":"input",
    "confirm-replacement":"input","digest":"code","counts":"p","claim-filter":"select",
    "state-filter":"select","workbench-data":"script"};
  for(const [id,tag] of Object.entries(controls)){
    const el=document.createElement(tag);el.id=id;if(tag==="button")el.disabled=true;document.body.append(el);
  }
  document.getElementById("workbench-data").textContent=JSON.stringify(data);
  return document;
}
async function settle(){for(let i=0;i<80;i++)await Promise.resolve();}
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
  vm.runInNewContext(source,context,{filename:"offline-context-review.js"});
  await settle();
  return {document,blobs,byId:id=>document.getElementById(id),
    pauseDigest(){let release;pause=new Promise(resolve=>{release=resolve;});return release;}};
}
function localFile(raw){
  return {size:raw.length,async arrayBuffer(){return raw.buffer.slice(raw.byteOffset,raw.byteOffset+raw.byteLength);}};
}
async function loadUI(ui,raw){
  ui.byId("packet-file").files=[localFile(raw)];
  await ui.byId("packet-file").emit("change");
  ui.byId("confirm-local-read").checked=true;
  await ui.byId("confirm-local-read").emit("change");
  await ui.byId("load").click();
}
async function setState(ui,i,state,reason=null){
  const select=ui.byId("context-state-"+i);
  select.value=state;await select.emit("change");
  if(reason!==null){
    const field=ui.byId("context-reason-"+i);
    field.value=reason;await field.emit("input");
  }
}
async function setFilter(ui,id,value){
  ui.byId(id).value=value;await ui.byId(id).emit("change");
}
async function downloaded(ui,index){
  const item=ui.document.downloads[index];assert(item);
  const raw=new Uint8Array(await ui.blobs.get(item.href).arrayBuffer());
  return {item,raw,sha:await hash(raw),value:JSON.parse(dec.decode(raw))};
}
async function restoreInputs(ui,saved){
  ui.byId("restore-file").files=[localFile(saved.raw)];
  await ui.byId("restore-file").emit("change");
  ui.byId("restore-pin").value=saved.sha;
  await ui.byId("restore-pin").emit("input");
  ui.byId("confirm-replacement").checked=true;
  await ui.byId("confirm-replacement").emit("change");
}

test("actual offline UI loads only exact explicitly permitted local context and highlights untrusted quote",async()=>{
  const {data,raw}=await fixture(),ui=await mounted(data);
  assert.equal(ui.byId("rows").children.length,0);
  assert.equal(ui.byId("load").disabled,true);
  ui.byId("packet-file").files=[localFile(raw)];
  await ui.byId("packet-file").emit("change");
  assert.equal(ui.byId("load").disabled,true);
  await loadUI(ui,raw);
  assert.equal(ui.byId("rows").children.length,2);
  assert.equal(ui.byId("context-state-0").value,"");
  assert.equal(ui.byId("context-reason-0").disabled,true);
  const highlights=all(ui.byId("rows"),el=>el.tagName==="mark");
  assert.deepEqual(highlights.map(el=>el.textContent),["Q","[MASKED]"]);
  assert(!all(ui.byId("rows"),el=>el.tagName==="script").length);
  assert.equal(ui.byId("download-final").disabled,true);
  await setState(ui,0,"requires_separate_source_check","Private reason");
  await setState(ui,1,"unreviewed");
  assert.equal(ui.byId("download-final").disabled,false);
  await ui.byId("download-final").click();
  const saved=await downloaded(ui,0);
  assert.equal(saved.item.name,"private-quote-context-review-choices.json");
  assert.equal(saved.value.choices[0].private_reason,"Private reason");
  assert.equal(saved.value.choices[1].private_reason,null);
  assert.equal(ui.byId("digest").textContent,saved.sha);
  assert(!dec.decode(saved.raw).includes("[MASKED]"));
});

test("actual UI claim and state filters never drop hidden original context decisions",async()=>{
  const {data,raw}=await fixture(),ui=await mounted(data);
  await loadUI(ui,raw);
  await setFilter(ui,"claim-filter","R001");
  assert.equal(ui.byId("rows").children.length,1);
  assert.equal(ui.byId("context-state-1"),null);
  await setState(ui,0,"declined","Local private note");
  assert.equal(ui.byId("download-final").disabled,true);
  assert.match(ui.byId("counts").textContent,/1 resolved of 2/);
  await setFilter(ui,"claim-filter","R002");
  assert.equal(ui.byId("context-state-0"),null);
  await setState(ui,1,"unreviewed");
  assert.equal(ui.byId("download-final").disabled,false);
  await setFilter(ui,"state-filter","unresolved");
  assert.match(ui.byId("rows").children[0].textContent,/No context matches/);
  await ui.byId("download-final").click();
  const saved=await downloaded(ui,0);
  assert.deepEqual(saved.value.choices.map(row=>row.state),["declined","unreviewed"]);
  assert.equal(saved.value.choices[0].private_reason,"Local private note");
});

test("actual UI restores unresolved checkpoints only after explicit exact replacement",async()=>{
  const {data,raw}=await fixture(),ui=await mounted(data);
  await loadUI(ui,raw);
  await setState(ui,0,"requires_separate_claim_review");
  await ui.byId("download-checkpoint").click();
  const saved=await downloaded(ui,0);
  assert.equal(saved.value.unresolved_count,2);
  await setState(ui,0,"declined","Unsaved note");
  await setState(ui,1,"unreviewed");
  ui.byId("restore-file").files=[localFile(saved.raw)];
  await ui.byId("restore-file").emit("change");
  ui.byId("restore-pin").value=saved.sha;await ui.byId("restore-pin").emit("input");
  assert.equal(ui.byId("restore").disabled,true);
  await restoreInputs(ui,saved);
  ui.byId("restore-pin").value=pin("f");await ui.byId("restore-pin").emit("input");
  await ui.byId("restore").click();
  assert.equal(ui.byId("context-state-0").value,"declined");
  await restoreInputs(ui,saved);
  await ui.byId("restore").click();
  assert.equal(ui.byId("context-state-0").value,"requires_separate_claim_review");
  assert.equal(ui.byId("context-reason-0").value,"");
  assert.equal(ui.byId("context-state-1").value,"");
  assert.equal(ui.byId("download-final").disabled,true);
  assert.equal(ui.byId("confirm-replacement").checked,false);
});

test("actual UI discards private reason when context explicitly becomes unreviewed",async()=>{
  const {data,raw}=await fixture(),ui=await mounted(data);
  await loadUI(ui,raw);
  await setState(ui,0,"declined","Old private note");
  await setState(ui,0,"unreviewed");
  assert.equal(ui.byId("context-reason-0").value,"");
  assert.equal(ui.byId("context-reason-0").disabled,true);
  await setState(ui,1,"unreviewed");
  await ui.byId("download-final").click();
  const saved=await downloaded(ui,0);
  assert(saved.value.choices.every(row=>row.state==="unreviewed"&&row.private_reason===null));
  assert(!dec.decode(saved.raw).includes("Old private note"));
});

test("actual UI refuses an export if a reason changes during asynchronous verification",async()=>{
  const {data,raw}=await fixture(),ui=await mounted(data);
  await loadUI(ui,raw);await setState(ui,0,"declined","Old note");await setState(ui,1,"unreviewed");
  const release=ui.pauseDigest(),exporting=ui.byId("download-final").click();
  await settle();await setState(ui,0,"declined","New note");
  release();await exporting;
  assert.equal(ui.document.downloads.length,0);
  assert.equal(ui.byId("digest").textContent,"");
  assert.match(ui.byId("status").textContent,/refused/);
  await ui.byId("download-final").click();
  const saved=await downloaded(ui,0);
  assert.equal(saved.value.choices[0].private_reason,"New note");
});

test("actual UI refuses restore if selected file or digest changes while verifying",async()=>{
  const {data,raw}=await fixture(),ui=await mounted(data);
  await loadUI(ui,raw);
  await setState(ui,0,"declined","Old checkpoint note");
  await ui.byId("download-checkpoint").click();
  const saved=await downloaded(ui,0);
  await setState(ui,0,"declined","New unsaved note");
  await restoreInputs(ui,saved);
  const release=ui.pauseDigest(),restoring=ui.byId("restore").click();
  await settle();
  ui.byId("restore-pin").value=pin("e");await ui.byId("restore-pin").emit("input");
  release();await restoring;
  assert.equal(ui.byId("context-reason-0").value,"New unsaved note");
  assert.match(ui.byId("status").textContent,/refused/);
});

test("actual UI fails closed on tampered file, withdrawn permission and unavailable crypto",async()=>{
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
  const unavailable=await mounted(data,{failCrypto:true});
  assert.equal(unavailable.byId("load").disabled,true);
  assert.equal(unavailable.byId("download-final").disabled,true);
  assert.match(unavailable.byId("status").textContent,/verification failed/);
});
