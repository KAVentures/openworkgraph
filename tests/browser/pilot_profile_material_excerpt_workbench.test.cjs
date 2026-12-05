"use strict";
const {test}=require("node:test");
const assert=require("node:assert/strict");
const {createHash}=require("node:crypto");
const api=require("../../evals/pilot_profile_material_excerpt_workbench.js");
const hash=async b=>createHash("sha256").update(b).digest("hex");
const enc=new TextEncoder();
const pin=c=>c.repeat(64);
const prefix="openworkgraph.delivery-advisory-profile-branch-review-followup-material";
const receiptPin="branch_followup_material_package_sha256";
const bytes=x=>enc.encode(x);

async function fixture(raws=[bytes("Header\nRésumé 🧪\nTail"),bytes("Second text"),new Uint8Array([0,255])]){
  const artifacts=[];
  for(let i=0;i<raws.length;i++){
    artifacts.push({ordinal:i+1,retained_filename:"private-material-"+String(i+1).padStart(3,"0")+".bin",
      artifact_byte_count:raws[i].length,artifact_bytes_sha256:await hash(raws[i]),
      reference:"D0001",declared_kind:i===2?"private_other":"private_text",
      byte_digest_verified:true,external_distribution_authorized:false});
  }
  const receipt={format:prefix+"-package.v1",execution_authorized:false,
    external_distribution_authorized:false,original_paths_copied_into_package:false,
    retained_artifact_count:artifacts.length,retained_material_byte_count:raws.reduce((n,r)=>n+r.length,0),
    artifacts};
  receipt[receiptPin]=await hash(bytes(api.canonical(receipt)));
  return {data:{format:prefix+"-excerpt-workbench.v1",receipt,
    receipt_bytes_sha256:await hash(bytes(api.canonical(receipt))),
    maximum_scope_bytes:131072,source_text_embedded:false,execution_authorized:false},raws};
}
async function reseal(data){
  delete data.receipt[receiptPin];
  data.receipt[receiptPin]=await hash(bytes(api.canonical(data.receipt)));
  data.receipt_bytes_sha256=await hash(bytes(api.canonical(data.receipt)));
}
test("explicit local file verifies against retained size and digest before text access",async()=>{
  const {data,raws}=await fixture();
  const loaded=await api.load(data,1,raws[0],hash);
  assert.equal(loaded.text,"Header\nRésumé 🧪\nTail");
  assert.notEqual(loaded.raw,raws[0]);
  assert.deepEqual(loaded.raw,raws[0]);
  await assert.rejects(api.load(data,2,raws[0],hash));
  await assert.rejects(api.load(data,3,raws[2],hash));
  const changed=raws[0].slice();changed[0]^=1;
  await assert.rejects(api.load(data,1,changed,hash),/differ/);
});
test("multibyte and surrogate offsets are exact UTF-8 bytes, not character counts",async()=>{
  const {data,raws}=await fixture();
  const loaded=await api.load(data,1,raws[0],hash);
  const start=loaded.text.indexOf("Résumé"),end=loaded.text.indexOf("\nTail");
  const row=await api.choose(data,loaded,start,end,hash);
  const raw=bytes("Résumé 🧪");
  assert.equal(row.start_byte,bytes("Header\n").length);
  assert.equal(row.end_byte_exclusive,row.start_byte+raw.length);
  assert.equal(row.excerpt_bytes_sha256,await hash(raw));
  assert.deepEqual(raws[0].slice(row.start_byte,row.end_byte_exclusive),raw);
  const emoji=loaded.text.indexOf("🧪");
  assert.equal(api.boundary(loaded.text,emoji+1),false);
  await assert.rejects(api.choose(data,loaded,emoji,emoji+1,hash));
  await assert.rejects(api.choose(data,loaded,emoji+1,emoji+2,hash));
});
test("scope is canonical, sorted, provenance-only and compatible with the Python format",async()=>{
  const {data,raws}=await fixture();
  const first=await api.load(data,1,raws[0],hash),second=await api.load(data,2,raws[1],hash);
  const a=await api.choose(data,first,0,6,hash);
  const b=await api.choose(data,first,7,13,hash);
  const c=await api.choose(data,second,0,second.text.length,hash);
  const result=await api.prepare(data,[c,b,a],hash);
  assert.equal(result.value.format,prefix+"-excerpt-scope.v1");
  assert.equal(result.value.branch_followup_material_package_sha256,data.receipt[receiptPin]);
  assert.deepEqual(result.value.excerpts,[{ordinal:1,...a},{ordinal:2,...b},{ordinal:3,...c}]);
  assert.equal(result.sha,await hash(result.bytes));
  const text=new TextDecoder().decode(result.bytes);
  assert.equal(text,api.canonical(result.value));
  assert(!text.includes("Header"));
  assert(!text.includes("Second text"));
  assert(!text.includes("retained_filename"));
  assert.equal(result.selectedBytes,[a,b,c].reduce((n,r)=>n+r.end_byte_exclusive-r.start_byte,0));
});
test("overlapping or duplicate selected ranges, empty scopes and extra fields are refused",async()=>{
  const {data,raws}=await fixture();
  const loaded=await api.load(data,1,raws[0],hash);
  const a=await api.choose(data,loaded,0,6,hash),b=await api.choose(data,loaded,3,6,hash);
  await assert.rejects(api.prepare(data,[a,b],hash),/overlap/);
  await assert.rejects(api.prepare(data,[a,a],hash),/overlap/);
  await assert.rejects(api.prepare(data,[],hash));
  await assert.rejects(api.prepare(data,[{...a,text:"Header"}],hash));
  await assert.rejects(api.prepare(data,[{...a,artifact_bytes_sha256:pin("f")}],hash));
  await assert.rejects(api.prepare(data,[{...a,start_byte:-1}],hash));
  await assert.rejects(api.prepare(data,[{...a,end_byte_exclusive:999}],hash));
});
test("invalid UTF-8, format/control characters and blank ranges are refused",async()=>{
  for(const raw of [new Uint8Array([255]),bytes("x\u0000y"),bytes("x\u202ey"),bytes(" \t\n")]){
    const {data,raws}=await fixture([raw]);
    if(raw[0]===255)await assert.rejects(api.load(data,1,raws[0],hash));
    else{
      const loaded=await api.load(data,1,raws[0],hash);
      await assert.rejects(api.choose(data,loaded,0,loaded.text.length,hash));
    }
  }
});
test("exact UTF-8 BOM and CRLF byte identity is preserved or rejected on selection",async()=>{
  const {data,raws}=await fixture([bytes("\ufeffA\r\nB")]);
  const loaded=await api.load(data,1,raws[0],hash);
  assert.equal(loaded.text,"\ufeffA\r\nB");
  await assert.rejects(api.choose(data,loaded,0,1,hash));
  const selected=await api.choose(data,loaded,1,loaded.text.length,hash);
  assert.equal(selected.start_byte,3);
  assert.equal(selected.end_byte_exclusive,raws[0].length);
  assert.equal(selected.excerpt_bytes_sha256,await hash(bytes("A\r\nB")));
});
test("receipt identity and nonauthorizing fields are independently verified",async()=>{
  const {data}=await fixture();
  data.receipt.artifacts[0].reference="D0002";
  await assert.rejects(api.verified(data,hash));
  for(const mutation of [
    r=>r.execution_authorized=true,
    r=>r.external_distribution_authorized=true,
    r=>r.original_paths_copied_into_package=true,
    r=>r.retained_material_byte_count++,
    r=>r.artifacts[0].retained_filename="../private",
    r=>r.artifacts[0].ordinal=2,
    r=>r.artifacts[0].byte_digest_verified=false
  ]){
    const {data:altered}=await fixture();
    mutation(altered.receipt);
    await reseal(altered);
    await assert.rejects(api.verified(altered,hash));
  }
});
test("selected byte and scope encoding limits fail closed",async()=>{
  const {data,raws}=await fixture([bytes("a".repeat(20000))]);
  const loaded=await api.load(data,1,raws[0],hash);
  await assert.rejects(api.choose(data,loaded,0,20000,hash));
  const row=await api.choose(data,loaded,0,1,hash);
  const ranges=[];
  for(let i=0;i<9;i++)ranges.push(await api.choose(data,loaded,i,i+1,hash));
  await assert.rejects(api.prepare(data,ranges,hash),/Too many ranges/);
  data.maximum_scope_bytes=1;
  await assert.rejects(api.prepare(data,[row],hash),/byte budget/);
});
test("loaded bytes and text cannot silently change before a range is selected",async()=>{
  const {data,raws}=await fixture();
  const loaded=await api.load(data,1,raws[0],hash);
  loaded.raw[0]^=1;
  await assert.rejects(api.choose(data,loaded,0,1,hash));
  const other=await api.load(data,1,raws[0],hash);
  other.text="Different";
  await assert.rejects(api.choose(data,other,0,1,hash));
});
