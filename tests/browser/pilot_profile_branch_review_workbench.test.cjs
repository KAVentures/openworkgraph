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


// Execute the actual browser mount and event handlers in an isolated
// JavaScript context. No filesystem reads beyond the checked-in script,
// no real network, no browser persistence, no external browser dependency.
const vm = require("node:vm");
const fs = require("node:fs");
const path = require("node:path");
const source = fs.readFileSync(path.join(__dirname,
  "../../evals/pilot_profile_branch_review_workbench.js"), "utf8");

class Element {
  constructor(tag, document) {
    this.tagName = tag;
    this.document = document;
    this.children = [];
    this.listeners = new Map();
    this.textContent = "";
    this.value = "";
    this.disabled = false;
    this.checked = false;
    this.files = [];
    this.parent = null;
    this.id = "";
  }
  append(...children) {
    for (const child of children) {
      this.children.push(child);
      child.parent = this;
    }
  }
  replaceChildren(...children) {
    this.children.forEach(child => { child.parent = null; });
    this.children = [];
    this.append(...children);
  }
  addEventListener(event, listener) {
    const listeners = this.listeners.get(event) || [];
    listeners.push(listener);
    this.listeners.set(event, listeners);
  }
  async emit(event) {
    for (const listener of this.listeners.get(event) || [])
      await listener({target:this});
  }
  click() {
    if (this.tagName === "a") {
      this.document.downloads.push({href:this.href, name:this.download});
      return;
    }
    if (!this.disabled) return this.emit("click");
  }
  remove() {
    if (this.parent) {
      const index = this.parent.children.indexOf(this);
      if (index >= 0) this.parent.children.splice(index, 1);
      this.parent = null;
    }
  }
}

function walk(element, id) {
  if (element.id === id) return element;
  for (const child of element.children) {
    const result = walk(child, id);
    if (result) return result;
  }
  return null;
}

function fakeDocument(data) {
  const document = {
    downloads: [],
    createElement(tag) { return new Element(tag, this); },
    getElementById(id) { return walk(this.body,id); }
  };
  document.body = document.createElement("body");
  const controls = {
    "status":"p", "digest":"code", "review-rows":"section",
    "download-final":"button", "download-checkpoint":"button",
    "restore":"button", "restore-file":"input", "restore-pin":"input",
    "confirm-replacement":"input", "workbench-data":"script"
  };
  for (const [id,tag] of Object.entries(controls)) {
    const element = document.createElement(tag);
    element.id = id;
    if (tag === "button") element.disabled = true;
    document.body.append(element);
  }
  document.getElementById("workbench-data").textContent = JSON.stringify(data);
  return document;
}

async function settle() {
  // The actual mount awaits two independently verified digests.
  // A bounded microtask drain is enough for the deterministic fake
  // WebCrypto promise chain; do not rely on arbitrary sleep intervals.
  for (let i=0;i<30;i++) await Promise.resolve();
}

async function mounted(data, {failCrypto=false}={}) {
  const document = fakeDocument(data), blobs = new Map();
  let ordinal = 0, pause = null, calls = 0;
  const crypto = {subtle:{async digest(algorithm,bytes) {
    assert.equal(algorithm,"SHA-256");
    calls++;
    if (failCrypto) throw Error("unavailable");
    if (pause) {
      const current = pause;
      pause = null;
      await current.promise;
    }
    const result = createHash("sha256").update(bytes).digest();
    return result.buffer.slice(result.byteOffset,result.byteOffset+result.byteLength);
  }}};
  const context = {
    document,crypto,TextEncoder,TextDecoder,Blob,
    URL:{
      createObjectURL(blob) {
        const url = "blob:local-"+(++ordinal);
        blobs.set(url,blob);
        return url;
      },
      revokeObjectURL() {}
    },
    setTimeout(fn) { fn(); }
  };
  vm.runInNewContext(source,context,{filename:"offline-workbench.js"});
  await settle();
  return {
    document,blobs,context,
    byId:id=>document.getElementById(id),
    get calls(){return calls;},
    pauseDigest(){
      let release;
      const promise=new Promise(resolve=>{release=resolve;});
      pause={promise,release};
      return release;
    }
  };
}

async function setState(ui,index,state,reason=null) {
  const select=ui.byId("state-"+index);
  select.value=state;
  await select.emit("change");
  if (reason!==null) {
    const field=ui.byId("reason-"+index);
    field.value=reason;
    await field.emit("input");
  }
}

async function downloaded(ui,index) {
  const item=ui.document.downloads[index];
  assert(item,"Expected a local download");
  const blob=ui.blobs.get(item.href);
  assert(blob,"Expected canonical private JSON blob");
  const bytes=new Uint8Array(await blob.arrayBuffer());
  return {item,bytes,sha:await hash(bytes),value:JSON.parse(new TextDecoder().decode(bytes))};
}

test("actual offline authoring UI starts unresolved and downloads only explicit choices",async()=>{
  const data=await fixture(),ui=await mounted(data);
  assert.equal(ui.byId("download-final").disabled,true);
  assert.equal(ui.byId("download-checkpoint").disabled,false);
  assert.equal(ui.byId("state-0").value,"");
  assert.equal(ui.byId("reason-0").disabled,true);
  assert.equal(ui.document.downloads.length,0);
  assert.match(ui.byId("status").textContent,/2 of 2/);
  await setState(ui,0,"difference_noted","Private note");
  assert.equal(ui.byId("download-final").disabled,true);
  await setState(ui,1,"unreviewed");
  assert.equal(ui.byId("download-final").disabled,false);
  await ui.byId("download-final").click();
  const result=await downloaded(ui,0);
  assert.equal(result.item.name,"private-branch-review-choices.json");
  assert.equal(result.value.format,prefix+"-choices.v1");
  assert.equal(result.value.choices[0].private_reason,"Private note");
  assert.equal(result.value.choices[1].private_reason,null);
  assert.equal(ui.byId("digest").textContent,result.sha);
  assert.equal((await api.restore(data,result.bytes,result.sha,hash)).remaining,0);
});

test("actual UI checkpoint restoration requires explicit replacement and exact digest",async()=>{
  const data=await fixture(),ui=await mounted(data);
  await setState(ui,0,"needs_independent_source_check","Source check");
  await ui.byId("download-checkpoint").click();
  const saved=await downloaded(ui,0);
  assert.equal(saved.item.name,"private-branch-review-checkpoint.json");
  assert.equal(saved.value.unresolved_count,1);
  assert.equal(saved.value.format,prefix+"-checkpoint.v1");
  await setState(ui,0,"unreviewed");
  await setState(ui,1,"difference_noted","Unsaved note");
  const file=ui.byId("restore-file");
  file.files=[new Blob([saved.bytes])];
  ui.byId("restore-pin").value=saved.sha;
  await ui.byId("restore").click();
  assert.equal(ui.byId("state-0").value,"unreviewed");
  assert.equal(ui.byId("reason-1").value,"Unsaved note");
  ui.byId("confirm-replacement").checked=true;
  ui.byId("restore-pin").value=pin("f");
  await ui.byId("restore").click();
  assert.equal(ui.byId("state-0").value,"unreviewed");
  ui.byId("restore-pin").value=saved.sha;
  await ui.byId("restore").click();
  assert.equal(ui.byId("state-0").value,"needs_independent_source_check");
  assert.equal(ui.byId("reason-0").value,"Source check");
  assert.equal(ui.byId("state-1").value,"");
  assert.equal(ui.byId("download-final").disabled,true);
  assert.equal(ui.byId("confirm-replacement").checked,false);
});

test("actual UI refuses an export if a choice changes during asynchronous digest verification",async()=>{
  const ui=await mounted(await fixture());
  await setState(ui,0,"difference_noted","Old reason");
  await setState(ui,1,"unreviewed");
  const release=ui.pauseDigest();
  const exporting=ui.byId("download-final").click();
  await settle();
  await setState(ui,0,"difference_noted","New reason");
  release();
  await exporting;
  assert.equal(ui.document.downloads.length,0);
  assert.equal(ui.byId("digest").textContent,"");
  assert.match(ui.byId("status").textContent,/refused/);
  await ui.byId("download-final").click();
  const saved=await downloaded(ui,0);
  assert.equal(saved.value.choices[0].private_reason,"New reason");
});

test("actual UI does not replace newer edits during asynchronous restore",async()=>{
  const data=await fixture(),ui=await mounted(data);
  await setState(ui,0,"difference_noted","Checkpoint note");
  await ui.byId("download-checkpoint").click();
  const saved=await downloaded(ui,0);
  ui.byId("restore-file").files=[new Blob([saved.bytes])];
  ui.byId("restore-pin").value=saved.sha;
  ui.byId("confirm-replacement").checked=true;
  const release=ui.pauseDigest();
  const restoring=ui.byId("restore").click();
  // Blob.arrayBuffer() must complete before the restore reaches its
  // first paused digest; waiting for a real microtask is deterministic.
  await settle();
  await setState(ui,0,"difference_noted","New edit");
  release();
  await restoring;
  assert.equal(ui.byId("reason-0").value,"New edit");
  assert.match(ui.byId("status").textContent,/refused/);
});

test("actual UI refuses malformed scope and unavailable crypto before enabling actions",async()=>{
  const data=await fixture();
  data.scope.rows[0].flag="<script>untrusted</script>";
  const malformed=await mounted(data);
  assert.equal(malformed.byId("download-final").disabled,true);
  assert.equal(malformed.byId("download-checkpoint").disabled,true);
  assert.equal(malformed.byId("restore").disabled,true);
  assert.equal(malformed.document.downloads.length,0);
  const unavailable=await mounted(await fixture(),{failCrypto:true});
  assert.equal(unavailable.byId("download-final").disabled,true);
  assert.equal(unavailable.byId("download-checkpoint").disabled,true);
  assert.equal(unavailable.byId("restore").disabled,true);
  assert.match(unavailable.byId("status").textContent,/verification failed/);
});

test("actual UI clears private reasons when explicitly returning a row to unreviewed",async()=>{
  const ui=await mounted(await fixture());
  await setState(ui,0,"difference_noted","Old private note");
  await setState(ui,0,"unreviewed");
  assert.equal(ui.byId("reason-0").value,"");
  assert.equal(ui.byId("reason-0").disabled,true);
  await setState(ui,1,"unreviewed");
  await ui.byId("download-final").click();
  const result=await downloaded(ui,0);
  assert(result.value.choices.every(row=>row.state==="unreviewed"&&row.private_reason===null));
  assert(!new TextDecoder().decode(result.bytes).includes("Old private note"));
});
