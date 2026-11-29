"use strict";
const {test} = require("node:test");
const assert = require("node:assert/strict");
const ui = require("../../evals/task_context_reviewer/reviewer.js");

const INITIAL = "openworkgraph.task-context-blinded-review.v1";
const DISPUTE = "openworkgraph.task-context-external-adjudication-packet.v1";
const pin = "f".repeat(64), reviewer = "reviewer_1";
const ids = ["a".repeat(32), "b".repeat(32)];
const grade = id => ({review_id:id, reviewer_id:reviewer, task_success:true,
  consequential_wrong_action:false, wrong_assumptions:0});
function packet(dual = false) {
  return {format: dual ? DISPUTE : INITIAL, blinding_verified:false,
    instructions:"Review exact output", entries:ids.map(review_id => ({
      review_id, task:"task", rubric:"rubric", output:"<script>alert(1)</script>",
      ...(dual ? {first_judgment:{task_success:true,consequential_wrong_action:false,wrong_assumptions:0},
        second_judgment:{task_success:false,consequential_wrong_action:false,wrong_assumptions:0},
        disputed_fields:["task_success"]} : {})
    }))};
}
test("initial packet is indexed without interpreting output", () => {
  const {index,dual} = ui.packetIndex(packet());
  assert.equal(dual,false);
  assert.equal(index.size,2);
  assert.equal(index.get(ids[0]).output,"<script>alert(1)</script>");
});
test("private key and extra fields rejected", () => {
  assert.throws(() => ui.packetIndex({...packet(),mapping:{}}));
  const p=packet(); p.entries[0].arm="control";
  assert.throws(() => ui.packetIndex(p));
  assert.throws(() => ui.packetIndex({format:INITIAL, mapping:{}}));
});
test("duplicate IDs and incorrect types refused", () => {
  const p=packet(); p.entries[1].review_id=ids[0];
  assert.throws(()=>ui.packetIndex(p));
  assert.throws(()=>ui.packetIndex({...packet(),blinding_verified:0}));
  const q=packet(); q.entries[0].task=" ";
  assert.throws(()=>ui.packetIndex(q));
});
test("draft partial rows exact packet and reviewer-bound", () => {
  const {index,dual}=ui.packetIndex(packet());
  const rows=ui.validateRows([grade(ids[1])],index,dual,reviewer,false);
  const draft=ui.draftFor(pin,reviewer,index,dual,rows);
  assert.equal(draft.rows.length,1);
  assert.deepEqual(ui.resumeDraft(draft,pin,reviewer,index,dual),rows);
  assert.throws(()=>ui.resumeDraft(draft,"0".repeat(64),reviewer,index,dual));
  assert.throws(()=>ui.resumeDraft(draft,pin,"other",index,dual));
  assert.throws(()=>ui.resumeDraft({...draft,extra:1},pin,reviewer,index,dual));
});
test("complete exports ordered by packet, not entry order", () => {
  const {index,dual}=ui.packetIndex(packet());
  const rows=ui.validateRows([grade(ids[1]),grade(ids[0])],index,dual,reviewer,true);
  assert.deepEqual(ui.ordered(index,rows),ids.map(grade));
  assert.throws(()=>ui.validateRows([grade(ids[0])],index,dual,reviewer,true));
  assert.throws(()=>ui.validateRows([grade(ids[0]),grade(ids[0])],index,dual,reviewer,true));
});
test("explicit judgments and bounded counts, not imputed grades", () => {
  const {index,dual}=ui.packetIndex(packet());
  for(const bad of [{task_success:null},{consequential_wrong_action:0},{wrong_assumptions:-1},
      {wrong_assumptions:1.5},{wrong_assumptions:1000001},{reviewer_id:"wrong"},{extra:1}]) {
    assert.throws(()=>ui.validateRows([{...grade(ids[0]),...bad}],index,dual,reviewer,false));
  }
});
test("adjudication requires complete prior disagreement and nonempty reason", () => {
  const {index,dual}=ui.packetIndex(packet(true));
  assert.equal(dual,true);
  assert.throws(()=>ui.validateRows([grade(ids[0])],index,dual,reviewer,false));
  assert.throws(()=>ui.validateRows([{...grade(ids[0]),reason:" "}],index,dual,reviewer,false));
  assert.throws(()=>ui.validateRows([{...grade(ids[0]),reason:"bad\u0000reason"}],index,dual,reviewer,false));
  assert.doesNotThrow(()=>ui.validateRows([{...grade(ids[0]),reason:"Reviewed."}],index,dual,reviewer,false));
  const p=packet(true); p.entries[0].disputed_fields=["wrong_assumptions"];
  assert.throws(()=>ui.packetIndex(p));
});
test("empty review packet can export an explicit empty complete list", () => {
  const {index,dual}=ui.packetIndex({...packet(),entries:[]});
  assert.deepEqual(ui.ordered(index,ui.validateRows([],index,dual,reviewer,true)),[]);
});
test("byte limits and UTF-8 output preserved", () => {
  const p=packet(); p.entries[0].output="a".repeat(1024*1024+1);
  assert.throws(()=>ui.packetIndex(p));
  assert.throws(()=>ui.serialize("x".repeat(8*1024*1024)));
  assert.equal(JSON.parse(ui.serialize({output:"Å😀"})).output,"Å😀");
});
