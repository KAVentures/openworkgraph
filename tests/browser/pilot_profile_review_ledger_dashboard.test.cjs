"use strict";

const assert=require("node:assert/strict");
const test=require("node:test");
const {createHash}=require("node:crypto");
const api=require("../../evals/pilot_profile_review_ledger_dashboard.js");
const enc=new TextEncoder();
const hash=async b=>createHash("sha256").update(b).digest("hex");
const pin=c=>c.repeat(64);
const prefix="openworkgraph.delivery-advisory-profile-branch-review-followup-material-excerpt-mask-analysis-quote-provenance-private-review-ledger";
const ledgerPin="branch_analysis_review_ledger_sha256";
const claimStates=["unreviewed","declined","requires_independent_verification","candidate_for_separate_human_evaluation"];
const contextStates=["unreviewed","no_further_check_requested","requires_separate_source_check","requires_separate_claim_review","declined"];
const kinds=["copied_source_only","inserted_marker_only","mixed_copy_and_marker"];
const modes={
  baseline:[false,false,false],claims:[true,false,false],selection:[false,true,false],
  "claim-selection":[true,true,false],contexts:[false,true,true],combined:[true,true,true]
};
const counts=(keys,values)=>Object.fromEntries(keys.map((key,i)=>[key,values[i]||0]));

function group(mode,citations,literal,retained,chosen){
  const [,selected,reviewed]=modes[mode];
  const result={citation_count:citations,literal_occurrence_count:literal,
    retained_occurrence_count:retained,unretained_occurrence_count:literal-retained,
    retained_occurrence_kind_counts:counts(kinds,[retained]),
    occurrence_selection_artifact_supplied:selected,context_review_artifact_supplied:reviewed,
    inspection_selected_occurrence_count:selected?chosen:null,
    retained_unselected_occurrence_count:selected?retained-chosen:null,
    selected_occurrence_kind_counts:selected?counts(kinds,[chosen]):null,
    context_count:reviewed?chosen:null,
    context_review_disposition_counts:reviewed?counts(contextStates,[0,0,chosen]):null,
    explicitly_unreviewed_context_count:reviewed?0:null,
    recorded_context_disposition_count:reviewed?chosen:null};
  return result;
}
async function seal(data){
  const r=data.ledger;delete r[ledgerPin];
  r[ledgerPin]=await hash(enc.encode(api.canonical(r)));
  data.ledger_bytes_sha256=await hash(enc.encode(api.canonical(r)));
  return data;
}
async function fixture(mode="combined",{noClaims=false,nothingSelected=false}={}){
  const [claimed,selected,reviewed]=modes[mode];
  assert(!noClaims||mode==="baseline");
  assert(!nothingSelected||selected&&!reviewed);
  const c=noClaims?0:1,literal=noClaims?0:3,retained=noClaims?0:2,chosen=noClaims||nothingSelected?0:1;
  const claimState=claimed?"requires_independent_verification":null;
  const g=group(mode,c,literal,retained,chosen),empty=group(mode,0,0,0,0);
  const claims=noClaims?[]:[
    {claim_reference:"R001",kind:"observation",claim_review_artifact_supplied:claimed,
      claim_review_state:claimState,has_no_supplied_citations:false,...g},
    {claim_reference:"R002",kind:"hypothesis",claim_review_artifact_supplied:claimed,
      claim_review_state:claimed?"unreviewed":null,has_no_supplied_citations:true,...empty}
  ];
  const citations=noClaims?[]:[{citation_reference:"T0001",claim_reference:"R001",
    portable_reference:"A001",original_artifact_ordinal:1,quote_byte_count:4,
    unique_literal_occurrence:false,claim_review_state:claimState,
    selected_occurrence_ordinals:selected?(chosen?[1]:[]):null,
    occurrence_selection_state:selected?(chosen?"selected_for_local_inspection":"not_selected"):null,...g}];
  const evidence=[{portable_reference:"A001",candidate_reference:"C001",original_excerpt_reference:"E001",
    cited_at_least_once:!!c,candidate_text_byte_count:20,
    retained_quote_distinct_candidate_byte_count:retained?6:0,
    retained_quote_distinct_copied_byte_count:retained?6:0,retained_quote_distinct_marker_byte_count:0,
    inspection_selected_distinct_candidate_byte_count:selected?chosen*4:null,
    inspection_selected_distinct_copied_byte_count:selected?chosen*4:null,
    inspection_selected_distinct_marker_byte_count:selected?0:null,...g},
    {portable_reference:"A002",candidate_reference:"C002",original_excerpt_reference:"E002",
      cited_at_least_once:false,candidate_text_byte_count:10,retained_quote_distinct_candidate_byte_count:0,
      retained_quote_distinct_copied_byte_count:0,retained_quote_distinct_marker_byte_count:0,
      inspection_selected_distinct_candidate_byte_count:selected?0:null,
      inspection_selected_distinct_copied_byte_count:selected?0:null,
      inspection_selected_distinct_marker_byte_count:selected?0:null,...empty}];
  const sources=[
    {artifact_ordinal:1,request_reference:"D0001",original_artifact_byte_count:50,
      selected_excerpt_source_byte_count:20,portable_copied_source_byte_count:20,
      retained_quote_distinct_copied_source_byte_count:retained?6:0,
      source_bytes_outside_retained_quote_union:retained?44:50,
      inspection_selected_distinct_source_byte_count:selected?chosen*4:null,
      retained_quote_source_bytes_outside_inspection_selection:selected?(retained?6:0)-chosen*4:null,
      original_source_bytes_outside_inspection_selection:selected?50-chosen*4:null,...g},
    {artifact_ordinal:2,request_reference:"D0001",original_artifact_byte_count:12,
      selected_excerpt_source_byte_count:10,portable_copied_source_byte_count:10,
      retained_quote_distinct_copied_source_byte_count:0,source_bytes_outside_retained_quote_union:12,
      inspection_selected_distinct_source_byte_count:selected?0:null,
      retained_quote_source_bytes_outside_inspection_selection:selected?0:null,
      original_source_bytes_outside_inspection_selection:selected?12:null,...empty}
  ];
  const contexts=reviewed?[{inspection_reference:"I0001",claim_reference:"R001",citation_reference:"T0001",
    portable_reference:"A001",original_artifact_ordinal:1,selected_occurrence_ordinal:1,
    kind:"copied_source_only",copied_quote_byte_count:4,inserted_marker_quote_byte_count:0,
    claim_review_state:claimState,context_review_state:"requires_separate_source_check",
    semantic_support_verified:false}]:null;
  const cross=claimed&&reviewed?claimStates.flatMap(a=>contextStates.map(b=>({
    claim_review_state:a,context_review_state:b,selected_context_occurrence_count:
      a===claimState&&b==="requires_separate_source_check"?1:0}))):null;
  const r={format:prefix+".v1",mode,branch_analysis_quote_provenance_sha256:pin("a"),
    branch_followup_analysis_return_sha256:pin("b"),portable_request_bytes_sha256:pin("c"),
    normalized_response_bytes_sha256:pin("d"),response_outcome:noClaims?"declined":"claims_returned",
    claim_review_artifact_supplied:claimed,branch_analysis_human_review_sha256:claimed?pin("1"):null,
    branch_quote_inspection_sha256:selected?pin("2"):null,
    branch_quote_context_review_sha256:reviewed?pin("3"):null,
    branch_quote_inspection_packet_sha256:reviewed?pin("4"):null,
    claim_count:claims.length,claims_without_citations_count:noClaims?0:1,
    original_candidate_count:3,selected_candidate_count:2,omitted_candidate_count:1,
    cited_evidence_count:c,uncited_evidence_count:2-c,original_artifact_count:2,
    original_material_byte_count:62,retained_quote_distinct_copied_source_byte_count:retained?6:0,
    inspection_selected_distinct_source_byte_count:selected?chosen*4:null,
    claim_review_disposition_counts:claimed?counts(claimStates,[1,0,1]):null,
    explicitly_unreviewed_claim_count:claimed?1:null,recorded_claim_disposition_count:claimed?1:null,
    ...g,claims,citations,evidence,sources,contexts,claim_context_disposition_counts:cross,
    execution_authorized:false,external_distribution_authorized:false,claim_truth_verified:false,
    ledger_is_approved_implementation_plan:false,ledger_is_verified_business_outcome:false,
    automatic_followup_prioritized:false,null_optional_counts_mean_artifact_not_supplied:true,
    private_claim_quote_context_and_reason_text_excluded:true};
  return seal({format:prefix+"-dashboard.v1",ledger:r,ledger_bytes_sha256:pin("f"),
    private_metadata_embedded:true,execution_authorized:false});
}

for(const mode of Object.keys(modes)){
  test("exact explicit "+mode+" ledger validates and exposes only supplied populations",async()=>{
    const data=await fixture(mode),r=await api.verified(data,hash);
    assert.equal(r.mode,mode);
    const [claimed,selected,reviewed]=modes[mode];
    assert.equal(api.available(r).includes("contexts"),reviewed);
    assert.equal(api.available(r).includes("claim_context_disposition_counts"),claimed&&reviewed);
    const summary=Object.fromEntries(api.summary(r));
    assert.equal(summary["Selected occurrences"],selected?"1":"Not supplied");
    assert.equal(summary["Explicitly unreviewed claims"],claimed?"1":"Not supplied");
    assert.equal(summary["Explicitly unreviewed contexts"],reviewed?"0":"Not supplied");
    const claims=api.view(r,"claims");
    assert.equal(claims.originalCount,2);
    assert.equal(claims.filteredCount,2);
    assert.equal(claims.rows[1][0],"R002");
    if(!reviewed)assert.throws(()=>api.view(r,"contexts"));
  });
}
test("zero explicit selection differs from unavailable selection and review",async()=>{
  const base=(await fixture("baseline")).ledger,zero=(await fixture("selection",{nothingSelected:true})).ledger;
  const baseline=Object.fromEntries(api.summary(base)),selected=Object.fromEntries(api.summary(zero));
  assert.equal(baseline["Selected occurrences"],"Not supplied");
  assert.equal(selected["Selected occurrences"],"0");
  assert.equal(selected["Selected contexts"],"Not supplied");
  assert.equal(selected["Selected distinct quoted source bytes"],"0");
});
test("nonclaim return retains evidence and original source populations",async()=>{
  const data=await fixture("baseline",{noClaims:true}),r=await api.verified(data,hash);
  assert.equal(api.view(r,"claims").originalCount,0);
  assert.equal(api.view(r,"citations").originalCount,0);
  assert.equal(api.view(r,"evidence").originalCount,2);
  assert.equal(api.view(r,"sources").originalCount,2);
  assert.equal(Object.fromEntries(api.summary(r))["Response outcome"],"declined");
});
test("read-only filtering and pagination preserve original populations and global denominators",async()=>{
  const r=(await fixture()).ledger;
  const first=api.view(r,"claims","",0,1),second=api.view(r,"claims","",first.nextOffset,1);
  assert.equal(first.rows[0][0],"R001");assert.equal(second.rows[0][0],"R002");
  assert.equal(second.previousOffset,0);assert.equal(second.nextOffset,null);
  const matching=api.view(r,"claims","HYPOTHESIS",0,1);
  assert.equal(matching.filteredCount,1);assert.equal(matching.originalCount,2);
  assert.equal(matching.rows[0][0],"R002");
  const empty=api.view(r,"claims","does not exist",0,20);
  assert.equal(empty.filteredCount,0);assert.equal(empty.originalCount,2);
  assert.equal(empty.nextOffset,null);assert.equal(empty.rows.length,0);
  assert.equal(api.view(r,"claims","",100,1).offset,1);
  assert.equal(Object.fromEntries(api.summary(r))["Returned claims"],"2");
  assert.throws(()=>api.view(r,"claims","x".repeat(121)));
  assert.throws(()=>api.view(r,"claims","",0,0));
  assert.throws(()=>api.view(r,"claims","",0,101));
});
test("independent embedded whole-file and body digests must match",async()=>{
  const data=await fixture();data.ledger_bytes_sha256=pin("0");
  await assert.rejects(api.verified(data,hash),/bytes differ/);
  const other=await fixture();other.ledger[ledgerPin]=pin("0");
  other.ledger_bytes_sha256=await hash(enc.encode(api.canonical(other.ledger)));
  await assert.rejects(api.verified(other,hash),/report digest differs/);
});
test("resealed inconsistent states, row identities, coverage, and cross-tab counts fail closed",async()=>{
  for(const mutate of [
    r=>r.execution_authorized=true,
    r=>r.claim_review_artifact_supplied=false,
    r=>r.inspection_selected_occurrence_count=2,
    r=>r.citations[0].selected_occurrence_ordinals=[3],
    r=>r.citations[0].original_artifact_ordinal=99,
    r=>r.claims[1].claim_review_state="accepted",
    r=>r.claims.pop(),
    r=>r.sources[0].inspection_selected_distinct_source_byte_count=100,
    r=>r.contexts[0].context_review_state="verified",
    r=>r.claim_context_disposition_counts[0].selected_context_occurrence_count=1,
    r=>r.evidence[0].retained_quote_distinct_marker_byte_count=20
  ]){
    const data=await fixture();mutate(data.ledger);await seal(data);
    await assert.rejects(api.verified(data,hash));
  }
});

const fs=require("node:fs");
const path=require("node:path");
const vm=require("node:vm");
const source=fs.readFileSync(path.join(__dirname,"../../evals/pilot_profile_review_ledger_dashboard.js"),"utf8");

class Element{
  constructor(tag,document){
    this.tagName=tag;this.document=document;this.children=[];this.listeners=new Map();
    this.textContent="";this.value="";this.disabled=false;this.checked=false;this.hidden=false;this.id="";
  }
  append(...children){this.children.push(...children);}
  replaceChildren(...children){this.children=children;}
  addEventListener(event,listener){const list=this.listeners.get(event)||[];list.push(listener);this.listeners.set(event,list);}
  async emit(event){for(const listener of this.listeners.get(event)||[])await listener({target:this});}
  click(){if(!this.disabled)return this.emit("click");}
}
function find(element,predicate){
  if(predicate(element))return element;
  for(const child of element.children){const found=find(child,predicate);if(found)return found;}
  return null;
}
async function mounted(data,{failCrypto=false}={}){
  const document={createElement(tag){return new Element(tag,this);},
    getElementById(id){return find(this.body,e=>e.id===id);}};
  document.body=document.createElement("body");
  const controls={"status":"p","panel":"section","confirm-display":"input","show":"button","hide":"button",
    "totals":"dl","family":"select","query":"input","page-size":"select","previous":"button",
    "next":"button","caption":"p","table":"table","reset":"button","dashboard-data":"script"};
  for(const [id,tag] of Object.entries(controls)){
    const el=document.createElement(tag);el.id=id;
    if(["show","hide","previous","next"].includes(id))el.disabled=true;
    if(id==="panel")el.hidden=true;
    document.body.append(el);
  }
  document.getElementById("dashboard-data").textContent=JSON.stringify(data);
  const crypto={subtle:{async digest(algorithm,raw){
    assert.equal(algorithm,"SHA-256");if(failCrypto)throw Error("unavailable");
    const result=createHash("sha256").update(raw).digest();
    return result.buffer.slice(result.byteOffset,result.byteOffset+result.byteLength);
  }}};
  vm.runInNewContext(source,{document,crypto,TextEncoder},{filename:"offline-ledger-dashboard.js"});
  for(let i=0;i<60;i++)await Promise.resolve();
  return {byId:id=>document.getElementById(id)};
}
async function show(ui){
  ui.byId("confirm-display").checked=true;
  await ui.byId("confirm-display").emit("change");
  await ui.byId("show").click();
}
test("actual read-only UI requires explicit private display and hides metadata when withdrawn",async()=>{
  const ui=await mounted(await fixture());
  assert.equal(ui.byId("panel").hidden,true);
  assert.equal(ui.byId("show").disabled,true);
  assert.equal(ui.byId("totals").children.length,0);
  await show(ui);
  assert.equal(ui.byId("panel").hidden,false);
  assert.equal(ui.byId("table").children.length,2);
  assert.match(ui.byId("caption").textContent,/2 matching of 2 original/);
  ui.byId("confirm-display").checked=false;
  await ui.byId("confirm-display").emit("change");
  assert.equal(ui.byId("panel").hidden,true);
  assert.equal(ui.byId("totals").children.length,0);
  assert.equal(ui.byId("table").children.length,0);
});
test("actual UI filters aliases and switches supplied populations without altering totals",async()=>{
  const ui=await mounted(await fixture());
  await show(ui);
  const totals=ui.byId("totals").children.map(el=>el.textContent);
  ui.byId("query").value="R002";await ui.byId("query").emit("input");
  assert.match(ui.byId("caption").textContent,/1 matching of 2 original/);
  assert.deepEqual(ui.byId("totals").children.map(el=>el.textContent),totals);
  await ui.byId("reset").click();
  ui.byId("family").value="claim_context_disposition_counts";await ui.byId("family").emit("change");
  assert.match(ui.byId("caption").textContent,/20 matching of 20 original/);
  assert.deepEqual(ui.byId("totals").children.map(el=>el.textContent),totals);
  await ui.byId("hide").click();
  assert.equal(ui.byId("panel").hidden,true);
});
test("actual UI refuses corrupted embedded ledger or unavailable crypto",async()=>{
  const corrupt=await fixture();corrupt.ledger_bytes_sha256=pin("0");
  const bad=await mounted(corrupt);
  assert.equal(bad.byId("show").disabled,true);
  assert.match(bad.byId("status").textContent,/refused/);
  const unavailable=await mounted(await fixture(),{failCrypto:true});
  assert.equal(unavailable.byId("show").disabled,true);
  assert.match(unavailable.byId("status").textContent,/refused/);
});
