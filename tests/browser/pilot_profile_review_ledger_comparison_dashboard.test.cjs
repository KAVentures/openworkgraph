"use strict";

const assert=require("node:assert/strict");
const test=require("node:test");
const {createHash}=require("node:crypto");
const api=require("../../evals/pilot_profile_review_ledger_comparison_dashboard.js");
const enc=new TextEncoder(),hash=async b=>createHash("sha256").update(b).digest("hex");
const pin=x=>x.repeat(64);
const prefix="openworkgraph.delivery-advisory-profile-branch-review-followup-material-excerpt-mask-analysis-quote-provenance-private-review-ledger-comparison";
const reportPin="branch_analysis_review_ledger_comparison_sha256";
const claimLabels=["claim_review_not_supplied","unreviewed","declined","requires_independent_verification","candidate_for_separate_human_evaluation"];
const selectionLabels=["selection_not_supplied","not_selected","selected"];
const contextLabels=["selection_not_supplied","not_selected","context_review_not_supplied","unreviewed","no_further_check_requested","requires_separate_source_check","requires_separate_claim_review","declined"];
const artifacts={claim_review:"branch_analysis_human_review_sha256",occurrence_selection:"branch_quote_inspection_sha256",
  context_packet:"branch_quote_inspection_packet_sha256",context_review:"branch_quote_context_review_sha256"};
const counts=(labels,states)=>Object.fromEntries(labels.map(label=>[label,states.filter(x=>x===label).length]));
const cross=(left,right)=>Array.from(new Set(left.map((x,i)=>x+"\u0000"+right[i]))).map(key=>{
  const [a,b]=key.split("\u0000");return {left_label:a,right_label:b,count:left.filter((x,i)=>x===a&&right[i]===b).length};
});
async function seal(data){
  const r=data.report;delete r[reportPin];
  r[reportPin]=await hash(enc.encode(api.canonical(r)));
  data.report_bytes_sha256=await hash(enc.encode(api.canonical(r)));
  return data;
}
async function fixture(){
  const snapshots=[
    {snapshot_ordinal:1,ledger_sha256:pin("1"),mode:"baseline",claim_review_artifact_supplied:false,
      occurrence_selection_artifact_supplied:false,context_review_artifact_supplied:false,
      branch_analysis_human_review_sha256:null,branch_quote_inspection_sha256:null,
      branch_quote_inspection_packet_sha256:null,branch_quote_context_review_sha256:null},
    {snapshot_ordinal:2,ledger_sha256:pin("2"),mode:"combined",claim_review_artifact_supplied:true,
      occurrence_selection_artifact_supplied:true,context_review_artifact_supplied:true,
      branch_analysis_human_review_sha256:pin("a"),branch_quote_inspection_sha256:pin("b"),
      branch_quote_inspection_packet_sha256:pin("c"),branch_quote_context_review_sha256:pin("d")},
    {snapshot_ordinal:3,ledger_sha256:pin("3"),mode:"combined",claim_review_artifact_supplied:true,
      occurrence_selection_artifact_supplied:true,context_review_artifact_supplied:true,
      branch_analysis_human_review_sha256:pin("a"),branch_quote_inspection_sha256:pin("b"),
      branch_quote_inspection_packet_sha256:pin("e"),branch_quote_context_review_sha256:pin("f")}
  ];
  const claimStates=["claim_review_not_supplied","requires_independent_verification","requires_independent_verification"];
  const claims=[{claim_reference:"R001",kind:"observation",citation_count:1,snapshot_states:claimStates,
    state_counts:counts(claimLabels,claimStates)}];
  const citations=[{citation_reference:"T0001",claim_reference:"R001",portable_reference:"A001",
    original_artifact_ordinal:1,literal_occurrence_count:3,retained_occurrence_count:2,unretained_occurrence_count:1,
    snapshot_selected_occurrence_ordinals:[null,[2],[2]]}];
  const occurrences=[
    {citation_reference:"T0001",claim_reference:"R001",portable_reference:"A001",original_artifact_ordinal:1,
      occurrence_ordinal:1,kind:"copied_source_only",snapshot_selection_states:["selection_not_supplied","not_selected","not_selected"],
      snapshot_context_states:["selection_not_supplied","not_selected","not_selected"],snapshot_context_packet_sha256:[null,null,null]},
    {citation_reference:"T0001",claim_reference:"R001",portable_reference:"A001",original_artifact_ordinal:1,
      occurrence_ordinal:2,kind:"inserted_marker_only",snapshot_selection_states:["selection_not_supplied","selected","selected"],
      snapshot_context_states:["selection_not_supplied","unreviewed","no_further_check_requested"],
      snapshot_context_packet_sha256:[null,pin("c"),pin("e")]}
  ];
  for(const row of occurrences){
    row.selection_counts=counts(selectionLabels,row.snapshot_selection_states);
    row.context_state_counts=counts(contextLabels,row.snapshot_context_states);
  }
  const sources=[{artifact_ordinal:1,citation_count:1,
    snapshot_coverage:[{inspection_selected_distinct_source_byte_count:null},{inspection_selected_distinct_source_byte_count:0},{inspection_selected_distinct_source_byte_count:0}],
    snapshot_selected_occurrence_counts:[null,1,1],
    snapshot_context_disposition_counts:[null,{unreviewed:1},{no_further_check_requested:1}]}];
  const evidence=[{portable_reference:"A001",citation_count:1,
    snapshot_coverage:[{inspection_selected_distinct_candidate_byte_count:null},{inspection_selected_distinct_candidate_byte_count:8},{inspection_selected_distinct_candidate_byte_count:8}],
    snapshot_selected_occurrence_counts:[null,1,1],
    snapshot_context_disposition_counts:[null,{unreviewed:1},{no_further_check_requested:1}]}];
  const pairs=[];
  for(let i=0;i<3;i++)for(let j=i+1;j<3;j++){
    pairs.push({left_snapshot_ordinal:i+1,right_snapshot_ordinal:j+1,original_claim_count:1,
      original_retained_occurrence_count:2,claim_label_cross_counts:cross([claimStates[i]],[claimStates[j]]),
      occurrence_selection_cross_counts:cross(occurrences.map(x=>x.snapshot_selection_states[i]),occurrences.map(x=>x.snapshot_selection_states[j])),
      context_label_cross_counts:cross(occurrences.map(x=>x.snapshot_context_states[i]),occurrences.map(x=>x.snapshot_context_states[j])),
      both_context_dispositions_supplied_same_packet_count:0,both_context_dispositions_supplied_different_packet_count:i===1?1:0,
      same_packet_same_context_label_count:0,same_packet_different_context_label_count:0,
      supplied_order_is_not_chronology:true,numeric_difference_is_not_progress:true,
      right_minus_left_counts:{inspection_selected_occurrence_count:i===0?null:0,recorded_context_disposition_count:i===0?null:1}});
  }
  const pair_source_coverage=[],pair_candidate_coverage=[];
  function overlap(left,right){
    const both=left!==null&&right!==null,shared=both?Math.min(left,right):null;
    return {left_distinct_byte_count:left,right_distinct_byte_count:right,shared_distinct_byte_count:shared,
      left_only_distinct_byte_count:both?left-shared:null,right_only_distinct_byte_count:both?right-shared:null,
      union_distinct_byte_count:both?left+right-shared:null,right_minus_left_distinct_byte_count:both?right-left:null,
      exact_interval_sets_equal:both?left===right:null};
  }
  for(const pair of pairs){
    const l=pair.left_snapshot_ordinal,r=pair.right_snapshot_ordinal;
    const left=l!==1,right=r!==1,common={left_snapshot_ordinal:l,right_snapshot_ordinal:r,
      left_selection_artifact_supplied:left,right_selection_artifact_supplied:right};
    pair.selected_source_overlap=overlap(left?0:null,right?0:null);
    pair.selected_candidate_overlap=overlap(left?8:null,right?8:null);
    pair.selected_copied_overlap=overlap(left?0:null,right?0:null);
    pair.selected_marker_overlap=overlap(left?8:null,right?8:null);
    pair_source_coverage.push({...common,artifact_ordinal:1,selected_source_overlap:{...pair.selected_source_overlap}});
    pair_candidate_coverage.push({...common,portable_reference:"A001",
      selected_candidate_overlap:{...pair.selected_candidate_overlap},selected_copied_overlap:{...pair.selected_copied_overlap},
      selected_marker_overlap:{...pair.selected_marker_overlap}});
  }
  const artifact_identity_groups=[];
  for(const [artifact,key] of Object.entries(artifacts)){
    const groups=new Map();
    for(const s of snapshots){if(!groups.has(s[key]))groups.set(s[key],[]);groups.get(s[key]).push(s.snapshot_ordinal);}
    for(const [digest,ordinals] of groups)artifact_identity_groups.push({artifact,artifact_sha256:digest,
      artifact_supplied:digest!==null,snapshot_ordinals:ordinals});
  }
  const report={format:prefix+".v1",private_ledger_comparison_index_sha256:pin("7"),
    branch_analysis_quote_provenance_sha256:pin("8"),branch_followup_analysis_return_sha256:pin("9"),
    portable_request_bytes_sha256:pin("a"),normalized_response_bytes_sha256:pin("b"),
    snapshot_count:3,pair_count:3,claim_count:1,citation_count:1,literal_occurrence_count:3,
    retained_occurrence_count:2,unretained_occurrence_count:1,original_artifact_count:1,selected_candidate_count:1,
    snapshots,claims,citations,occurrences,sources,evidence,pairs,artifact_identity_groups,pair_source_coverage,pair_candidate_coverage,
    execution_authorized:false,external_distribution_authorized:false,reviewer_consensus_inferred:false,
    chronological_order_verified:false,review_progress_inferred:false,comparison_is_authorization:false,
    private_claim_quote_context_reason_and_path_text_excluded:true,comparison_requires_authoritative_source_replay:true};
  return seal({format:prefix+"-dashboard.v1",report,report_bytes_sha256:pin("0"),
    private_metadata_embedded:true,execution_authorized:false});
}

test("exact embedded comparison verifies and separates missing selection from explicitly unselected",async()=>{
  const data=await fixture(),r=await api.verified(data,hash);
  const a=api.view(r,"occurrences",1,2);
  assert.equal(a.originalCount,2);
  assert.equal(a.rows[0][3],"selection not supplied");
  assert.equal(a.rows[0][4],"not selected");
  assert.equal(a.rows[1][6],"unreviewed");
  assert.equal(a.rows[1][7],"Not comparable");
  const b=api.view(r,"occurrences",2,3);
  assert.equal(b.rows[1][5],"unreviewed");assert.equal(b.rows[1][6],"no further check requested");
  assert.equal(b.rows[1][7],"Different digest");
  assert.equal(Object.fromEntries(api.pairSummary(r,2,3))["Both context dispositions supplied, different packets"],1);
});
test("filters and pagination preserve original denominator and do not infer missing bytes as zero",async()=>{
  const r=(await fixture()).report;
  const first=api.view(r,"occurrences",2,3,"",0,1),second=api.view(r,"occurrences",2,3,"",first.nextOffset,1);
  assert.equal(first.rows[0][1],"1");assert.equal(second.rows[0][1],"2");
  assert.equal(second.previousOffset,0);assert.equal(second.nextOffset,null);
  assert.equal(api.view(r,"occurrences",2,3,"UNREVIEWED").filteredCount,1);
  assert.equal(api.view(r,"occurrences",2,3,"unreviewed").originalCount,2);
  assert.equal(api.view(r,"occurrences",2,3,"none here").filteredCount,0);
  assert.equal(api.view(r,"sources",1,2).rows[0][4],"Not supplied");
  assert.equal(api.view(r,"sources",1,2).rows[0][5],"0");
  assert.equal(api.view(r,"sources",1,2).rows[0][6],"Not supplied");
  assert.equal(api.view(r,"sources",2,3).rows[0][6],"0");
  assert.deepEqual(api.view(r,"pair_source_coverage",1,2).rows[0],["1","Not supplied","0","Not supplied","Not supplied","Not supplied","Not supplied","Not comparable"]);
  assert.deepEqual(api.view(r,"pair_candidate_coverage",2,3).rows[0],["A001","8","8","8","0","0","8","Yes"]);
  assert.equal(Object.fromEntries(api.pairSummary(r,2,3))["Shared inserted marker bytes"],"8");
  assert.equal(api.view(r,"citations",1,2).rows[0][6],"Not supplied");
  assert.equal(api.view(r,"citations",1,2).rows[0][7],"2");
  for(const args of [["occurrences",2,1],["unknown",1,2],["claims",1,2,"",0,101]])
    assert.throws(()=>api.view(r,...args));
});
test("canonical whole-file and independent embedded body digests must match",async()=>{
  const a=await fixture();a.report_bytes_sha256=pin("0");
  await assert.rejects(api.verified(a,hash),/bytes differ/);
  const b=await fixture();b.report[reportPin]=pin("0");
  b.report_bytes_sha256=await hash(enc.encode(api.canonical(b.report)));
  await assert.rejects(api.verified(b,hash),/report digest differs/);
});
test("resealed inconsistent original state, packet, selection, and pair metadata refused",async()=>{
  for(const change of [
    r=>r.execution_authorized=true,
    r=>r.snapshots[2].ledger_sha256=r.snapshots[1].ledger_sha256,
    r=>r.claims[0].snapshot_states[0]="unreviewed",
    r=>r.citations[0].snapshot_selected_occurrence_ordinals[1]=[1],
    r=>r.occurrences[1].occurrence_ordinal=1,
    r=>r.occurrences[1].snapshot_context_packet_sha256[2]=pin("c"),
    r=>r.occurrences[1].context_state_counts.unreviewed=9,
    r=>r.pairs[2].same_packet_same_context_label_count=1,
    r=>r.pairs[0].claim_label_cross_counts[0].count=2,
    r=>r.sources[0].snapshot_coverage[0].inspection_selected_distinct_source_byte_count=0,
    r=>r.artifact_identity_groups[0].snapshot_ordinals.push(2),
    r=>r.pairs[2].selected_source_overlap.shared_distinct_byte_count=1,
    r=>r.pair_candidate_coverage[2].selected_marker_overlap.union_distinct_byte_count=9,
  ]){
    const data=await fixture();change(data.report);await seal(data);
    await assert.rejects(api.verified(data,hash));
  }
});

const fs=require("node:fs"),path=require("node:path"),vm=require("node:vm");
const source=fs.readFileSync(path.join(__dirname,"../../evals/pilot_profile_review_ledger_comparison_dashboard.js"),"utf8");
class Element{
  constructor(tag,document){this.tagName=tag;this.document=document;this.children=[];this.listeners=new Map();
    this.textContent="";this.value="";this.disabled=false;this.checked=false;this.hidden=false;this.id="";}
  append(...children){this.children.push(...children);}
  replaceChildren(...children){this.children=children;}
  addEventListener(event,listener){const list=this.listeners.get(event)||[];list.push(listener);this.listeners.set(event,list);}
  async emit(event){for(const listener of this.listeners.get(event)||[])await listener({target:this});}
  click(){if(!this.disabled)return this.emit("click");}
}
function find(node,predicate){if(predicate(node))return node;for(const child of node.children){const found=find(child,predicate);if(found)return found;}return null;}
async function mounted(data,{failCrypto=false}={}){
  const document={createElement(tag){return new Element(tag,this);},getElementById(id){return find(this.body,e=>e.id===id);}};
  document.body=document.createElement("body");
  const controls={"status":"p","panel":"section","confirm-display":"input","show":"button","hide":"button",
    "totals":"dl","pair-totals":"dl","pair":"select","family":"select","query":"input","page-size":"select",
    "previous":"button","next":"button","caption":"p","table":"table","reset":"button","dashboard-data":"script"};
  for(const [id,tag] of Object.entries(controls)){
    const el=document.createElement(tag);el.id=id;if(["show","hide","previous","next"].includes(id))el.disabled=true;
    if(id==="panel")el.hidden=true;document.body.append(el);
  }
  document.getElementById("dashboard-data").textContent=JSON.stringify(data);
  const crypto={subtle:{async digest(algorithm,raw){
    assert.equal(algorithm,"SHA-256");if(failCrypto)throw Error("unavailable");
    const result=createHash("sha256").update(raw).digest();
    return result.buffer.slice(result.byteOffset,result.byteOffset+result.byteLength);
  }}};
  vm.runInNewContext(source,{document,crypto,TextEncoder},{filename:"offline-comparison.js"});
  for(let i=0;i<60;i++)await Promise.resolve();
  return {byId:id=>document.getElementById(id)};
}
async function show(ui){ui.byId("confirm-display").checked=true;await ui.byId("confirm-display").emit("change");await ui.byId("show").click();}
test("actual UI requires display permission and changes pair without altering global denominators",async()=>{
  const ui=await mounted(await fixture());
  assert.equal(ui.byId("panel").hidden,true);assert.equal(ui.byId("show").disabled,true);
  await show(ui);
  assert.equal(ui.byId("panel").hidden,false);
  assert.equal(ui.byId("pair").children.length,3);
  const totals=ui.byId("totals").children.map(el=>el.textContent);
  ui.byId("pair").value="2:3";await ui.byId("pair").emit("change");
  ui.byId("query").value="unreviewed";await ui.byId("query").emit("input");
  assert.match(ui.byId("caption").textContent,/1 matching of 2 original/);
  assert.deepEqual(ui.byId("totals").children.map(el=>el.textContent),totals);
  await ui.byId("reset").click();assert.match(ui.byId("caption").textContent,/2 matching of 2 original/);
  ui.byId("confirm-display").checked=false;await ui.byId("confirm-display").emit("change");
  assert.equal(ui.byId("panel").hidden,true);
  assert.equal(ui.byId("table").children.length,0);assert.equal(ui.byId("pair-totals").children.length,0);
});
test("actual UI refuses corrupted embedded report and unavailable local hashing",async()=>{
  const corrupted=await fixture();corrupted.report_bytes_sha256=pin("0");
  for(const ui of [await mounted(corrupted),await mounted(await fixture(),{failCrypto:true})]){
    assert.equal(ui.byId("show").disabled,true);
    assert.match(ui.byId("status").textContent,/refused/);
  }
});
