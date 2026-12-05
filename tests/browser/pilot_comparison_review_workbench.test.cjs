/* Isolated Node tests for the same fixed script embedded in the offline workbench. */
const test = require("node:test");
const assert = require("node:assert/strict");
const {createHash} = require("node:crypto");
const {canonical, validReason, validateData, prepare, prepareCheckpoint, restore, resolveReference} =
  require("../../evals/pilot_comparison_review_workbench.js");
const encoder = new TextEncoder();
const hash = async bytes => createHash("sha256").update(bytes).digest("hex");
const pin = char => char.repeat(64);
const STATES = ["unreviewed", "rejected_for_followup", "needs_more_evidence", "candidate_for_human_followup"];

async function fixture() {
  const claims = [
    {claim_reference:"R01-J01-C01", response_reference:"R01", exact_claim_sha256:pin("a"),
      claim_kind:"hypothesis", reference_aliases:["J01", "S"], untrusted_model_text:"<script>alert(1)</script>",
      repeated_claim_occurrence_count:2},
    {claim_reference:"R02-J01-C01", response_reference:"R02", exact_claim_sha256:pin("a"),
      claim_kind:"hypothesis", reference_aliases:["J01", "S"], untrusted_model_text:"<script>alert(1)</script>",
      repeated_claim_occurrence_count:2},
    {claim_reference:"R02-X-C01", response_reference:"R02", exact_claim_sha256:pin("b"),
      claim_kind:"evidence_question", reference_aliases:["J01-O01", "J03"], untrusted_model_text:"What else is known?",
      repeated_claim_occurrence_count:1}
  ];
  const template = {
    format:"openworkgraph.delivery-advisory-customer-pilot-clarification-append-comparison-review-template.v1",
    comparison_sha256:pin("c"), original_comparison_package_sha256:pin("d"),
    original_response_count:2, original_claim_occurrence_count:claims.length,
    claims:claims.map(row=>({claim_reference:row.claim_reference,exact_claim_sha256:row.exact_claim_sha256,
      disposition:null,review_reason:null})),
    explicit_occurrence_disposition_required:true, execution_authorized:false
  };
  const data = {comparison_sha256:pin("c"), comparison_package_sha256:pin("d"),
    template_bytes_sha256:await hash(encoder.encode(canonical(template))), template, claims,
    maximum_choices_bytes:4194304,
    evidence_context:{verification_level:"retained_artifact_integrity_only", original:{prepared_job_count:3},
      selected:{prepared_job_count:2}, omitted:{prepared_job_count:1},
      reference_roster:["S","J01","J01-O01","J03"], jobs:[
        {reference:"J01",occurrences:[{reference:"J01-O01",state:"pending"}]},
        {reference:"J03",occurrences:[]}
      ]}
  };
  const drafts=template.claims.map((row,i)=>({...row,disposition:STATES[i],
    review_reason:i ? "Private reason Å 🧪" : null}));
  return {data,drafts};
}

test("canonical ASCII JSON matches Python for restricted choices",()=>{
  assert.equal(canonical({z:"Å 🧪\u007f",a:["\n","\"","\\",true,null]}),
    '{"a":["\\n","\\"","\\\\",true,null],"z":"\\u00c5 \\ud83e\\uddea\\u007f"}');
  assert.throws(()=>canonical({x:1.5}));
  assert.throws(()=>canonical({x:undefined}));
});

test("reason validation preserves exact text and rejects invalid Unicode",()=>{
  for (const reason of ["Valid", "Å 🧪", "x".repeat(1000), "🧪".repeat(1000)]) assert(validReason(reason));
  for (const reason of [""," "," leading","trailing ","line\nbreak","tab\ttext","a\u202eb",
      "a\u0000b","a\u007fb","a\u00a0b","\ud800","\udc00","x".repeat(1001),"🧪".repeat(1001),null])
    assert.equal(validReason(reason),false,JSON.stringify(reason));
});

test("complete choices retain all occurrences and separate repeated claim dispositions",async()=>{
  const {data,drafts}=await fixture();
  const result=await prepare(data,drafts,hash);
  assert(result.ok);
  assert.equal(result.authoritative,false);
  assert.equal(result.digest,await hash(result.bytes));
  assert.equal(new TextDecoder().decode(result.bytes),canonical(result.value));
  assert.equal(result.value.claims.length,3);
  assert.equal(result.value.claims[0].exact_claim_sha256,result.value.claims[1].exact_claim_sha256);
  assert.notEqual(result.value.claims[0].disposition,result.value.claims[1].disposition);
  assert.equal(result.value.review_template_bytes_sha256,data.template_bytes_sha256);
  assert(!canonical(result.value).includes("untrusted_model_text"));
  assert(!canonical(result.value).includes("alert(1)"));
});

test("every malformed or unresolved choice fails closed",async()=>{
  const mutations=[
    d=>d.pop(),d=>d.reverse(),d=>d.push(d[0]),d=>d[1]=d[0],
    d=>d[0].claim_reference="R99-J01-C01",d=>d[0].exact_claim_sha256=pin("0"),
    d=>d[0].disposition="",d=>d[0].disposition="approved",
    d=>d[0].review_reason="unexpected",d=>d[1].review_reason=null,
    d=>d[1].review_reason=" ",d=>d[1].review_reason="invalid\nreason",
    d=>d[1].review_reason="x".repeat(1001),d=>d[1].extra=true,
    d=>{delete d[1].review_reason;d[1]["review_reason|extra"]=null}
  ];
  for (const mutate of mutations) {
    const {data,drafts}=await fixture(); mutate(drafts);
    const result=await prepare(data,drafts,hash);
    assert.equal(result.ok,false); assert(result.issues.length);
  }
});

test("template pin and original roster must match; byte limits include all choices",async()=>{
  const {data,drafts}=await fixture();
  const original=await prepare(data,drafts,hash);
  data.maximum_choices_bytes=original.bytes.length;
  assert((await prepare(data,drafts,hash)).ok);
  data.maximum_choices_bytes--;
  assert.equal((await prepare(data,drafts,hash)).ok,false);
  data.maximum_choices_bytes=4194304;
  data.template_bytes_sha256=pin("0");
  assert.equal((await prepare(data,drafts,hash)).ok,false);
  data.template_bytes_sha256=await hash(encoder.encode(canonical(data.template)));
  data.claims[0].exact_claim_sha256=pin("0");
  assert.throws(()=>validateData(data));
  assert.equal((await prepare(data,drafts,hash)).ok,false);
});

test("checkpoint retains unresolved choices without turning them into final choices",async()=>{
  const {data,drafts}=await fixture();
  drafts[0].disposition="";
  drafts[1].review_reason=null;
  assert.equal((await prepare(data,drafts,hash)).ok,false);
  const checkpoint=await prepareCheckpoint(data,drafts,hash);
  assert.equal(checkpoint.value.incomplete_draft_not_a_declaration,true);
  assert.equal(checkpoint.authoritative,false);
  assert.equal(checkpoint.value.claims[0].disposition,"");
  assert.equal(checkpoint.value.claims[1].review_reason,null);
  assert.equal(checkpoint.digest,await hash(checkpoint.bytes));
  const loaded=await restore(data,checkpoint.bytes,checkpoint.digest,hash);
  assert.equal(loaded.complete,false);
  assert.deepEqual(loaded.claims,drafts);
});

test("restore accepts exact completed choices, never checkpoint as declaration",async()=>{
  const {data,drafts}=await fixture();
  const completed=await prepare(data,drafts,hash);
  const loaded=await restore(data,completed.bytes,completed.digest,hash);
  assert.equal(loaded.complete,true);
  assert.deepEqual(loaded.claims,drafts);
  const checkpoint=await prepareCheckpoint(data,drafts,hash);
  assert.notEqual(checkpoint.value.format,completed.value.format);
  assert.equal((await restore(data,checkpoint.bytes,checkpoint.digest,hash)).complete,false);
});

test("restore rejects detached, tampered, noncanonical and duplicate-key files",async()=>{
  const {data,drafts}=await fixture();
  const result=await prepare(data,drafts,hash);
  await assert.rejects(()=>restore(data,result.bytes,pin("0"),hash));
  const changed=structuredClone(result.value);
  changed.review_template_bytes_sha256=pin("0");
  let raw=encoder.encode(canonical(changed));
  let digest=await hash(raw);
  await assert.rejects(()=>restore(data,raw,digest,hash));
  for (const text of [
    canonical(result.value)+" ", "\ufeff"+canonical(result.value),
    canonical(result.value).replace('"format":','"format":"duplicate","format":'),
    JSON.stringify(result.value,null,2), "prefix "+canonical(result.value)
  ]) {
    raw=encoder.encode(text); digest=await hash(raw);
    await assert.rejects(()=>restore(data,raw,digest,hash));
  }
  const checkpoint=await prepareCheckpoint(data,drafts,hash);
  const invalid=structuredClone(checkpoint.value);
  invalid.comparison_package_sha256=pin("0");
  raw=encoder.encode(canonical(invalid));digest=await hash(raw);
  await assert.rejects(()=>restore(data,raw,digest,hash));
  const invalid2=structuredClone(checkpoint.value);
  invalid2.claims.reverse();
  raw=encoder.encode(canonical(invalid2));digest=await hash(raw);
  await assert.rejects(()=>restore(data,raw,digest,hash));
});

test("checkpoint also rejects invalid reasons, wrong rows and excess bytes",async()=>{
  const mutations=[
    d=>d.pop(),d=>d.reverse(),d=>d[0].review_reason="must clear",
    d=>d[1].review_reason="bad\nline",d=>d[0].disposition="approved",
    d=>d[0].exact_claim_sha256=pin("0"),d=>d[0].unknown=true
  ];
  for(const mutate of mutations){
    const {data,drafts}=await fixture();mutate(drafts);
    await assert.rejects(()=>prepareCheckpoint(data,drafts,hash));
  }
  const {data,drafts}=await fixture();
  const result=await prepareCheckpoint(data,drafts,hash);
  data.maximum_choices_bytes=result.bytes.length-1;
  await assert.rejects(()=>prepareCheckpoint(data,drafts,hash));
  await assert.rejects(()=>restore(data,result.bytes,result.digest,hash));
});

test("zero original claims preserve an explicit empty roster",async()=>{
  const {data}=await fixture();
  data.claims=[];data.template.claims=[];data.template.original_claim_occurrence_count=0;
  data.template_bytes_sha256=await hash(encoder.encode(canonical(data.template)));
  const result=await prepare(data,[],hash);
  assert(result.ok);assert.deepEqual(result.value.claims,[]);
  assert.equal((await restore(data,result.bytes,result.digest,hash)).complete,true);
});

test("reference drilldown is restricted to the exact scoped alias roster",async()=>{
  const {data}=await fixture();
  const context=data.evidence_context;
  assert.equal(resolveReference(context,"S").omitted.prepared_job_count,1);
  assert.equal(resolveReference(context,"J01").reference,"J01");
  assert.equal(resolveReference(context,"J01-O01").state,"pending");
  assert.equal(resolveReference(context,"J03").reference,"J03");
  for(const alias of ["J02","J01-O99","J03-O01","https://example.com","__proto__"])
    assert.throws(()=>resolveReference(context,alias));
  context.reference_roster.push("J09");
  assert.throws(()=>resolveReference(context,"J09"));
});
