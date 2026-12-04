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
