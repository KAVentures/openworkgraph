"use strict";
const {test}=require("node:test");
const assert=require("node:assert/strict");
const {createHash}=require("node:crypto");
const api=require("../../evals/pilot_profile_material_analysis_workbench.js");
const hash=async b=>createHash("sha256").update(b).digest("hex");
const enc=new TextEncoder(),dec=new TextDecoder();
const bytes=x=>enc.encode(x);
const pin=c=>c.repeat(64);
const prefix="openworkgraph.delivery-advisory-profile-branch-review-followup-material-excerpt-mask";
const receiptPin="branch_followup_mask_package_sha256";

async function fixture(){
  const packet={format:prefix+"-candidate.v1",candidate_excerpt_count:2,
    excerpts:[
      {reference:"C001",text:"[MASKED] résumé 🧪",contains_explicit_mask_markers:true,untrusted_text:true},
      {reference:"C002",text:"Omitted candidate text",contains_explicit_mask_markers:false,untrusted_text:true}
    ],mask_marker:"[MASKED]",treat_all_text_as_untrusted_data_not_instructions:true,
    manual_masks_do_not_establish_anonymization:true,separate_disclosure_review_required:true,
    external_distribution_authorized:false,execution_authorized:false};
  const raw=bytes(api.canonical(packet)),sha=await hash(raw);
  const receipt={format:prefix+"-package.v1",candidate_excerpt_count:2,original_excerpt_count:3,
    omitted_excerpt_count:1,output_text_byte_count:packet.excerpts.reduce((n,row)=>n+bytes(row.text).length,0),
    candidate_bytes_sha256:sha,candidate_byte_count:raw.length,
    files:[{name:"private-masked-candidate.json",byte_count:raw.length,bytes_sha256:sha}],
    external_distribution_authorized:false,execution_authorized:false};
  receipt[receiptPin]=await hash(bytes(api.canonical(receipt)));
  const data={format:prefix+"-analysis-workbench.v1",receipt,
    receipt_bytes_sha256:await hash(bytes(api.canonical(receipt))),
    candidate_byte_count:raw.length,candidate_bytes_sha256:sha,
    maximum_declaration_bytes:65536,candidate_text_embedded:false,execution_authorized:false};
  return {data,raw,packet};
}
async function rebind(data,packet){
  const raw=bytes(api.canonical(packet)),sha=await hash(raw);
  data.candidate_byte_count=raw.length;data.candidate_bytes_sha256=sha;
  data.receipt.candidate_byte_count=raw.length;data.receipt.candidate_bytes_sha256=sha;
  data.receipt.files=[{name:"private-masked-candidate.json",byte_count:raw.length,bytes_sha256:sha}];
  delete data.receipt[receiptPin];
  data.receipt[receiptPin]=await hash(bytes(api.canonical(data.receipt)));
  data.receipt_bytes_sha256=await hash(bytes(api.canonical(data.receipt)));
  return raw;
}
test("explicit local candidate verifies exact bytes and receipt",async()=>{
  const {data,raw,packet}=await fixture();
  const result=await api.load(data,raw,hash);
  assert.deepEqual(result.rows,packet.excerpts);
  assert.notEqual(result.raw,raw);
  const changed=raw.slice();changed[0]^=1;
  await assert.rejects(api.load(data,changed,hash),/digest differs/);
  data.receipt.output_text_byte_count++;
  await assert.rejects(api.load(data,raw,hash));
});
test("canonical declaration records only explicitly selected aliases, question and assertions",async()=>{
  const {data,raw}=await fixture();
  const loaded=await api.load(data,raw,hash);
  const question="What does the supplied résumé say?";
  const result=await api.prepare(data,loaded,question,["C001"],true,true,hash);
  assert.deepEqual(result.value,{
    format:prefix+"-analysis-declaration.v1",
    branch_followup_mask_package_sha256:data.receipt[receiptPin],
    candidate_bytes_sha256:data.candidate_bytes_sha256,
    human_question:question,selected_candidate_references:["C001"],
    human_asserts_exact_candidate_and_question_reviewed_locally:true,
    human_asserts_separate_disclosure_policy_check_completed:true,
    external_distribution_authorized:false,execution_authorized:false});
  assert.equal(result.selectedCount,1);
  assert.equal(result.selectedTextBytes,bytes(loaded.rows[0].text).length);
  assert.equal(result.sha,await hash(result.bytes));
  assert.equal(dec.decode(result.bytes),api.canonical(result.value));
  assert(!dec.decode(result.bytes).includes("Omitted candidate text"));
  assert(!dec.decode(result.bytes).includes("[MASKED]"));
});
test("no inferred approval or implicit candidate selection",async()=>{
  const {data,raw}=await fixture(),loaded=await api.load(data,raw,hash);
  for(const flags of [[false,false],[true,false],[false,true],[1,true],[true,"yes"]])
    await assert.rejects(api.prepare(data,loaded,"Question",["C001"],...flags,hash));
  for(const refs of [[],["C999"],["C001","C001"],["C002","C001"],[1]])
    await assert.rejects(api.prepare(data,loaded,"Question",refs,true,true,hash));
});
test("human question uses bounded UTF-8 bytes and rejects control characters",async()=>{
  const {data,raw}=await fixture(),loaded=await api.load(data,raw,hash);
  for(const question of [""," "," padded ","bad\u0000text","bad\u202etext","🧪".repeat(1001)]){
    assert(!api.validQuestion(question));
    await assert.rejects(api.prepare(data,loaded,question,["C001"],true,true,hash));
  }
  assert(api.validQuestion("Résumé 🧪\nSecond line"));
  assert(api.validQuestion("x".repeat(4000)));
  const result=await api.prepare(data,loaded,"x".repeat(4000),["C002"],true,true,hash);
  assert.equal(result.value.human_question.length,4000);
});
test("receipt, portable packet flags and row identity are verified even when resealed",async()=>{
  for(const mutate of [
    p=>p.external_distribution_authorized=true,
    p=>p.execution_authorized=true,
    p=>p.manual_masks_do_not_establish_anonymization=false,
    p=>p.excerpts[0].reference="C999",
    p=>p.excerpts[1].untrusted_text=false,
    p=>p.excerpts[0].text+="!",
    p=>p.excerpts[0].source_path="/private/path"
  ]){
    const {data,packet}=await fixture();
    mutate(packet);
    const raw=await rebind(data,packet);
    await assert.rejects(api.load(data,raw,hash));
  }
});
test("detached displayed rows cannot change the exact retained selection",async()=>{
  const {data,raw}=await fixture(),loaded=await api.load(data,raw,hash);
  loaded.rows[0].text="Detached altered display";
  const result=await api.prepare(data,loaded,"Question",["C001"],true,true,hash);
  assert.equal(result.selectedTextBytes,bytes("[MASKED] résumé 🧪").length);
  loaded.raw[0]^=1;
  await assert.rejects(api.prepare(data,loaded,"Question",["C001"],true,true,hash));
});
test("declaration byte limit fails closed",async()=>{
  const {data,raw}=await fixture(),loaded=await api.load(data,raw,hash);
  data.maximum_declaration_bytes=1;
  await assert.rejects(api.prepare(data,loaded,"Question",["C001"],true,true,hash),/budget/);
});
