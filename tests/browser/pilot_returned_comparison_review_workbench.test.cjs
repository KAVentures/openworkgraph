/* Exact private browser authoring regressions; no network or source file reads. */
const test=require("node:test");
const assert=require("node:assert/strict");
const {createHash}=require("node:crypto");
const {canonical,reason,validateData,prepare,restore}=require("../../evals/pilot_returned_comparison_review_workbench.js");
const encoder=new TextEncoder();
const hash=async bytes=>createHash("sha256").update(bytes).digest("hex");
const pin=char=>char.repeat(64);
async function fixture(empty=false){
  const claims=empty?[]:[
    {comparison_claim_reference:"B001-Q001-C01",claim_row_sha256:pin("a"),disposition:null,private_reason:null},
    {comparison_claim_reference:"B002-Q001-C01",claim_row_sha256:pin("b"),disposition:null,private_reason:null},
    {comparison_claim_reference:"B002-Q002-C01",claim_row_sha256:pin("c"),disposition:null,private_reason:null},
  ];
  const template={
    format:"openworkgraph.delivery-advisory-returned-comparison-review-template.v1",
    comparison_sha256:pin("d"),comparison_package_sha256:pin("e"),scope_bytes_sha256:pin("f"),
    selected_question_references:["Q001","Q002"],original_question_count:3,selected_question_count:2,
    original_claim_occurrence_count:empty?0:4,selected_claim_occurrence_count:claims.length,
    claims,explicit_disposition_required_per_selected_occurrence:true,execution_authorized:false,
  };
  const data={format:"openworkgraph.delivery-advisory-returned-comparison-review-workbench.v1",
    inspection_package_sha256:pin("1"),template_bytes_sha256:await hash(encoder.encode(canonical(template))),
    template,maximum_choices_bytes:8388608,claim_text_included:false,execution_authorized:false};
  const drafts=claims.map((row,i)=>({...row,disposition:["declined","candidate_for_separate_evaluation","unreviewed"][i],
    private_reason:i===2?null:i===0?"Independent verification required.":"Å 🧪 human review."}));
  return {data,drafts};
}
async function reseal(data){data.template_bytes_sha256=await hash(encoder.encode(canonical(data.template)));}
test("final choices are canonical, complete and preserve separate occurrence dispositions",async()=>{
  const {data,drafts}=await fixture();
  const result=await prepare(data,drafts,{hasher:hash});
  assert(result.ok);assert.equal(result.authoritative,false);assert.equal(result.remaining,0);
  assert.equal(result.value.format,"openworkgraph.delivery-advisory-returned-comparison-review-choices.v1");
  assert.deepEqual(result.value.claims,drafts);
  assert.equal(result.value.review_template_bytes_sha256,data.template_bytes_sha256);
  assert.deepEqual(Object.keys(result.value).sort(),["claims","format","review_template_bytes_sha256"]);
  assert.equal(result.digest,await hash(result.bytes));
  assert.equal(new TextDecoder().decode(result.bytes),canonical(result.value));
  assert(canonical(result.value).includes("\\u00c5 \\ud83e\\uddea"));
  assert.equal(canonical({z:"Å 🧪\u007f",a:["\n","\"","\\",true,null]}),
    '{"a":["\\n","\\"","\\\\",true,null],"z":"\\u00c5 \\ud83e\\uddea\\u007f"}');
  const recovered=await restore(data,result.bytes,result.digest,hash);
  assert.deepEqual(recovered.claims,drafts);
  assert.equal(recovered.checkpoint,false);
});
test("incomplete checkpoint cannot become final choices, restores explicit unresolved states",async()=>{
  const {data,drafts}=await fixture();
  drafts[1].disposition=null;drafts[1].private_reason=null;
  assert.equal((await prepare(data,drafts,{hasher:hash})).ok,false);
  const result=await prepare(data,drafts,{checkpoint:true,hasher:hash});
  assert(result.ok);assert.equal(result.remaining,1);assert.equal(result.value.unresolved_claim_occurrence_count,1);
  assert.equal(result.value.final_choices_exported,false);assert.equal(result.value.execution_authorized,false);
  assert.equal(result.value.inspection_package_sha256,data.inspection_package_sha256);
  assert.notEqual(result.value.format,"openworkgraph.delivery-advisory-returned-comparison-review-choices.v1");
  const restored=await restore(data,result.bytes,result.digest,hash);
  assert(restored.checkpoint);assert.equal(restored.remaining,1);assert.deepEqual(restored.claims,drafts);
  const wrong={...data,inspection_package_sha256:pin("2")};
  await assert.rejects(restore(wrong,result.bytes,result.digest,hash));
});
test("every occurrence, independent digest, explicit state and reason are mandatory",async()=>{
  const mutations=[
    rows=>rows.pop(),rows=>rows.push(rows[0]),rows=>rows.reverse(),
    rows=>rows[0].comparison_claim_reference="B999-Q001-C01",
    rows=>rows[0].claim_row_sha256=pin("0"),
    rows=>rows[0].disposition="approved",
    rows=>rows[0].private_reason=null,rows=>rows[0].private_reason="",
    rows=>rows[0].private_reason=" leading",rows=>rows[0].private_reason="trailing ",
    rows=>rows[0].private_reason="bad\nline",rows=>rows[0].private_reason="bad\u202e",
    rows=>rows[0].private_reason="x".repeat(1001),
    rows=>rows[2].private_reason="Not permitted.",rows=>rows[0].approved=true,
  ];
  for(const mutate of mutations){
    const {data,drafts}=await fixture();mutate(drafts);
    assert.equal((await prepare(data,drafts,{hasher:hash})).ok,false);
    assert.equal((await prepare(data,drafts,{checkpoint:true,hasher:hash})).ok,false);
  }
  assert(reason("Å 🧪 reason."));assert(!reason("\u00a0text"));assert(!reason("bad\u200btext"));
});
test("workbench fails closed on malformed original template even with resealed digest",async()=>{
  const mutations=[
    d=>d.execution_authorized=true,d=>d.claim_text_included=true,
    d=>d.template.execution_authorized=true,d=>d.template.claims[0].disposition="unreviewed",
    d=>d.template.claims[0].private_reason="Already decided",
    d=>d.template.claims[1].comparison_claim_reference=d.template.claims[0].comparison_claim_reference,
    d=>d.template.claims[0].comparison_claim_reference="B001-Q003-C01",
    d=>d.template.selected_claim_occurrence_count++,
    d=>d.template.original_claim_occurrence_count=1,
    d=>d.template.selected_question_references.reverse(),
    d=>d.template.claims[0].extra=true,
  ];
  for(const mutate of mutations){
    const {data,drafts}=await fixture();mutate(data);await reseal(data);
    assert.throws(()=>validateData(data));
    assert.equal((await prepare(data,drafts,{hasher:hash})).ok,false);
  }
  const {data,drafts}=await fixture();data.template_bytes_sha256=pin("0");
  assert.equal((await prepare(data,drafts,{hasher:hash})).ok,false);
});
test("restore rejects detached, noncanonical, edited and over-budget files",async()=>{
  const {data,drafts}=await fixture();
  const result=await prepare(data,drafts,{hasher:hash});assert(result.ok);
  await assert.rejects(restore(data,result.bytes,pin("0"),hash));
  for(const mutate of [
    v=>v.review_template_bytes_sha256=pin("0"),v=>v.claims.reverse(),
    v=>v.claims[0].disposition="approved",v=>v.claims[0].private_reason=null,
    v=>v.execution_authorized=true,
  ]){
    const value=JSON.parse(new TextDecoder().decode(result.bytes));mutate(value);
    const bytes=encoder.encode(canonical(value));
    await assert.rejects(restore(data,bytes,await hash(bytes),hash));
  }
  const noncanonical=encoder.encode(JSON.stringify(result.value,null,2));
  await assert.rejects(restore(data,noncanonical,await hash(noncanonical),hash));
  const tooSmall={...data,maximum_choices_bytes:result.bytes.length-1};
  await assert.rejects(restore(tooSmall,result.bytes,result.digest,hash));
  assert.equal((await prepare(tooSmall,drafts,{hasher:hash})).ok,false);
});
test("checkpoint cannot carry a reason for unresolved occurrence or false unresolved denominator",async()=>{
  const {data,drafts}=await fixture();
  drafts[0].disposition=null;
  assert.equal((await prepare(data,drafts,{checkpoint:true,hasher:hash})).ok,false);
  drafts[0].private_reason=null;
  const result=await prepare(data,drafts,{checkpoint:true,hasher:hash});assert(result.ok);
  const edited={...result.value,unresolved_claim_occurrence_count:0};
  const bytes=encoder.encode(canonical(edited));
  await assert.rejects(restore(data,bytes,await hash(bytes),hash));
});
test("zero selected claim occurrences produce empty choices, not approved review",async()=>{
  const {data,drafts}=await fixture(true);
  const result=await prepare(data,drafts,{hasher:hash});
  assert(result.ok);assert.deepEqual(result.value.claims,[]);
  assert.equal(result.authoritative,false);
  assert(!Object.hasOwn(result.value,"approved"));
});
