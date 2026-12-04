"use strict";
const {test} = require("node:test");
const assert = require("node:assert/strict");
const {createHash} = require("node:crypto");
const api = require("../../evals/pilot_profile_branch_review_workbench.js");
const hash = async bytes => createHash("sha256").update(bytes).digest("hex");
const pin = char => char.repeat(64);
const prefix = "openworkgraph.delivery-advisory-profile-branch-review";
const encode = value => new TextEncoder().encode(api.canonical(value));

async function fixture() {
  const scope = {
    format: prefix + "-scope.v1",
    branch_comparison_sha256: pin("a"),
    selected_profile_ordinals: [2,3,5],
    original_difference_row_count: 3,
    selected_difference_row_count: 2,
    omitted_difference_row_count: 1,
    selected_references: ["D0001","D0003"],
    explicit_selection_is_not_approval: true,
    binding_change_authorized: false,
    execution_authorized: false,
    rows: [
      {reference:"D0001",comparison_row_sha256:pin("b"),flag:"--raw-response-sha256",
        kind:"different",present_profile_ordinals:[2,3,5],absent_profile_ordinals:[],
        exact_binding_groups:[[2,5],[3]],binding_kinds:["pin"]},
      {reference:"D0003",comparison_row_sha256:pin("c"),flag:"--review-input",
        kind:"absent",present_profile_ordinals:[5],absent_profile_ordinals:[2,3],
        exact_binding_groups:[[5]],binding_kinds:["path"]}
    ]
  };
  scope.branch_review_scope_sha256 = await hash(encode(scope));
  return {format:prefix+"-workbench.v1",scope,scope_bytes_sha256:await hash(encode(scope)),
    maximum_choices_bytes:2097152,execution_authorized:false};
}
async function reseal(data) {
  delete data.scope.branch_review_scope_sha256;
  data.scope.branch_review_scope_sha256 = await hash(encode(data.scope));
  data.scope_bytes_sha256 = await hash(encode(data.scope));
}
test("exact scope verification and unresolved initial state", async () => {
  const data = await fixture();
  const scope = await api.verified(data,hash);
  const rows = api.blank(scope);
  assert.equal(rows.length,2);
  assert(rows.every(row=>row.state===null&&row.private_reason===null));
  await assert.rejects(api.prepare(data,rows,false,hash), /explicit disposition/);
});
test("canonical choices format and Unicode encoding match Python canonical form", async () => {
  const data = await fixture();
  const rows = api.blank(data.scope);
  rows[0].state = "difference_noted";
  rows[0].private_reason = "Résumé 😀";
  rows[1].state = "unreviewed";
  const result = await api.prepare(data,rows,false,hash);
  assert.equal(result.value.format,prefix+"-choices.v1");
  assert.equal(result.value.branch_review_scope_sha256,data.scope.branch_review_scope_sha256);
  assert.deepEqual(result.value.choices,rows);
  assert.match(new TextDecoder().decode(result.bytes),/R\\u00e9sum\\u00e9 \\ud83d\\ude00/);
  assert.equal(result.sha,await hash(result.bytes));
  assert.deepEqual((await api.restore(data,result.bytes,result.sha,hash)).drafts,rows);
});
test("checkpoint retains unresolved rows without producing final choices", async () => {
  const data = await fixture();
  const rows = api.blank(data.scope);
  rows[0].state = "unreviewed";
  const result = await api.prepare(data,rows,true,hash);
  assert.equal(result.remaining,1);
  assert.equal(result.value.format,prefix+"-checkpoint.v1");
  assert.equal(result.value.execution_authorized,false);
  const restored = await api.restore(data,result.bytes,result.sha,hash);
  assert.equal(restored.checkpoint,true);
  assert.deepEqual(restored.drafts,rows);
  await assert.rejects(api.prepare(data,restored.drafts,false,hash));
});
test("restore rejects wrong pin, noncanonical data and different scope", async () => {
  const data = await fixture();
  const rows = api.blank(data.scope);
  const result = await api.prepare(data,rows,true,hash);
  await assert.rejects(api.restore(data,result.bytes,pin("f"),hash));
  const noncanonical = new TextEncoder().encode(new TextDecoder().decode(result.bytes)+"\n");
  await assert.rejects(api.restore(data,noncanonical,await hash(noncanonical),hash));
  const other = await fixture();
  other.scope.rows[0].flag = "--other-input";
  await reseal(other);
  await assert.rejects(api.restore(other,result.bytes,result.sha,hash));
});
test("checkpoint cannot claim authority or a different unresolved count", async () => {
  const data = await fixture();
  const result = await api.prepare(data,api.blank(data.scope),true,hash);
  for (const change of [{execution_authorized:true},{unresolved_count:0},{scope_bytes_sha256:pin("f")}]) {
    const bytes=encode({...result.value,...change});
    await assert.rejects(api.restore(data,bytes,await hash(bytes),hash));
  }
});
test("malformed rows and private reasons fail closed", async () => {
  const data = await fixture();
  for (const value of ["", " padded ", "line\nbreak", "\u0000", "x".repeat(501)]) {
    const rows = api.blank(data.scope);
    rows[0].state="difference_noted";
    rows[0].private_reason=value;
    rows[1].state="unreviewed";
    await assert.rejects(api.prepare(data,rows,false,hash));
  }
  for (const change of [{state:"approved"},{reference:"D0003"},
    {comparison_row_sha256:pin("f")},{private_reason:"secret"}]) {
    const rows=api.blank(data.scope);
    rows[0]={...rows[0],state:"unreviewed",...change};
    rows[1].state="unreviewed";
    await assert.rejects(api.prepare(data,rows,false,hash));
  }
});
test("scope digest and partition tampering refused even with resealed rows",async()=>{
  const data=await fixture();
  data.scope.rows[0].flag="--different";
  await assert.rejects(api.verified(data,hash));
  for (const change of [
    {exact_binding_groups:[[2,3],[3,5]]},
    {absent_profile_ordinals:[2]},
    {kind:"absent"},
    {flag:"<script>"},
    {reference:"D0003"}
  ]) {
    const altered=await fixture();
    Object.assign(altered.scope.rows[0],change);
    await reseal(altered);
    await assert.rejects(api.verified(altered,hash));
  }
});
test("byte budget is checked before exporting or restoring",async()=>{
  const data=await fixture();
  const rows=api.blank(data.scope);
  data.maximum_choices_bytes=1;
  await assert.rejects(api.prepare(data,rows,true,hash),/byte budget/);
  await assert.rejects(api.restore(data,encode({x:1}),pin("a"),hash));
});
