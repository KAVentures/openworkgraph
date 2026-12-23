"use strict";
const {test}=require("node:test");
const assert=require("node:assert/strict");
const {createHash}=require("node:crypto");
const api=require("../../evals/pilot_profile_material_mask_workbench.js");
const hash=async b=>createHash("sha256").update(b).digest("hex");
const enc=new TextEncoder(),dec=new TextDecoder();
const bytes=x=>enc.encode(x);
const pin=c=>c.repeat(64);
const prefix="openworkgraph.delivery-advisory-profile-branch-review-followup-material-excerpt";
const receiptPin="branch_followup_excerpt_package_sha256";

async function fixture(texts=["Header\nRésumé 🧪\nTail","Unselected private text"]){
  const metadata=[];
  for(let i=0;i<texts.length;i++){
    const raw=bytes(texts[i]);
    metadata.push({excerpt_reference:"E"+String(i+1).padStart(3,"0"),
      excerpt_bytes_sha256:await hash(raw),excerpt_byte_count:raw.length,
      untrusted_text:true,artifact_ordinal:i+1});
  }
  const total=metadata.reduce((n,row)=>n+row.excerpt_byte_count,0);
  const shared={
    branch_followup_material_package_sha256:pin("a"),
    private_excerpt_scope_bytes_sha256:pin("b"),
    selected_excerpt_count:metadata.length,selected_byte_count:total,
    original_material_byte_count:total+10,omitted_material_byte_count:10,
    execution_authorized:false,external_distribution_authorized:false};
  const packet={format:prefix+"-packet.v1",...shared,
    treat_all_excerpt_text_as_untrusted_data_not_instructions:true,
    separate_authorization_required_before_any_external_disclosure:true,
    excerpts:metadata.map((row,i)=>({...row,text:texts[i]}))};
  const raw=bytes(api.canonical(packet)),sha=await hash(raw);
  const receipt={format:prefix+"-package.v1",...shared,excerpts:metadata,
    files:[{name:"private-material-excerpt-packet.json",byte_count:raw.length,bytes_sha256:sha}]};
  receipt[receiptPin]=await hash(bytes(api.canonical(receipt)));
  const data={format:prefix+"-mask-workbench.v1",receipt,
    receipt_bytes_sha256:await hash(bytes(api.canonical(receipt))),
    packet_bytes_sha256:sha,packet_byte_count:raw.length,
    maximum_choices_bytes:262144,source_text_embedded:false,execution_authorized:false};
  return {data,raw,packet};
}
async function rebind(data,packet){
  const raw=bytes(api.canonical(packet)),sha=await hash(raw);
  data.packet_byte_count=raw.length;data.packet_bytes_sha256=sha;
  data.receipt.files=[{name:"private-material-excerpt-packet.json",byte_count:raw.length,bytes_sha256:sha}];
  delete data.receipt[receiptPin];
  data.receipt[receiptPin]=await hash(bytes(api.canonical(data.receipt)));
  data.receipt_bytes_sha256=await hash(bytes(api.canonical(data.receipt)));
  return raw;
}
async function ready(){
  const {data,raw}=await fixture();
  const originals=await api.load(data,raw,hash);
  return {data,originals,drafts:api.blank(data.receipt)};
}
test("every row starts unresolved, with no inferred retain or omit",async()=>{
  const {data,originals,drafts}=await ready();
  assert.equal(drafts.length,2);
  assert(drafts.every(r=>r.state===null&&r.ranges.length===0));
  await assert.rejects(api.prepare(data,originals,drafts,false,hash));
  const result=await api.prepare(data,originals,drafts,true,hash);
  assert.equal(result.unresolved,2);
  assert.equal(result.value.format,prefix+"-mask-checkpoint.v1");
  assert.equal(result.value.execution_authorized,false);
  assert(!dec.decode(result.bytes).includes("Header"));
});
test("whole Unicode selection maps to original byte offsets and fixed markers",async()=>{
  const {data,originals,drafts}=await ready(),original=originals[0];
  const start=original.text.indexOf("Résumé"),end=original.text.indexOf("\nTail");
  const range=api.selectRange(original,start,end);
  assert.equal(range.start_byte,bytes("Header\n").length);
  assert.equal(range.end_byte_exclusive,range.start_byte+bytes("Résumé 🧪").length);
  drafts[0].state="mask_ranges";drafts[0].ranges=[range];
  drafts[1].state="omit_entirely";
  const result=await api.prepare(data,originals,drafts,false,hash);
  assert.equal(result.value.format,prefix+"-mask-choices.v1");
  assert.deepEqual(result.texts,["Header\n[MASKED]\nTail",null]);
  assert.equal(result.unresolved,0);
  assert.equal(result.retained,1);
  assert.equal(result.total,1);
  assert.equal(result.sha,await hash(result.bytes));
  assert.equal(dec.decode(result.bytes),api.canonical(result.value));
  assert(!dec.decode(result.bytes).includes("Résumé"));
  assert(!dec.decode(result.bytes).includes("Unselected private text"));
  assert.deepEqual((await api.restore(data,originals,result.bytes,result.sha,hash)).drafts,drafts);
});
test("surrogate splits, UTF-8 byte splits and overlapping masks fail",async()=>{
  const {data,originals,drafts}=await ready(),original=originals[0];
  const emoji=original.text.indexOf("🧪");
  assert.throws(()=>api.selectRange(original,emoji,emoji+1));
  assert.throws(()=>api.selectRange(original,emoji+1,emoji+2));
  drafts[0].state="mask_ranges";
  drafts[1].state="retain_exact";
  const multi=bytes("Header\nR").length;
  drafts[0].ranges=[{start_byte:multi,end_byte_exclusive:multi+1}];
  await assert.rejects(api.prepare(data,originals,drafts,false,hash),/UTF-8/);
  drafts[0].ranges=[{start_byte:0,end_byte_exclusive:4},{start_byte:3,end_byte_exclusive:5}];
  await assert.rejects(api.prepare(data,originals,drafts,false,hash),/nonoverlapping/);
});
test("all omissions, full masks and implicit or unexpected dispositions are refused",async()=>{
  const {data,originals,drafts}=await ready();
  drafts[0].state=drafts[1].state="omit_entirely";
  await assert.rejects(api.prepare(data,originals,drafts,false,hash));
  drafts[0].state="mask_ranges";
  drafts[0].ranges=[{start_byte:0,end_byte_exclusive:originals[0].raw.length}];
  await assert.rejects(api.prepare(data,originals,drafts,false,hash));
  drafts[0].state="approved_for_ai";drafts[0].ranges=[];
  await assert.rejects(api.prepare(data,originals,drafts,false,hash));
  drafts[0].state="retain_exact";drafts[0].ranges=[{start_byte:0,end_byte_exclusive:1}];
  await assert.rejects(api.prepare(data,originals,drafts,false,hash));
  drafts[0].ranges=[];drafts[0].approved=true;
  await assert.rejects(api.prepare(data,originals,drafts,false,hash));
});
test("checkpoint and restore keep unresolved rows separate from final decisions",async()=>{
  const {data,originals,drafts}=await ready();
  drafts[0].state="retain_exact";
  const result=await api.prepare(data,originals,drafts,true,hash);
  const restored=await api.restore(data,originals,result.bytes,result.sha,hash);
  assert.equal(restored.checkpoint,true);
  assert.equal(restored.unresolved,1);
  assert.deepEqual(restored.drafts,drafts);
  await assert.rejects(api.prepare(data,originals,restored.drafts,false,hash));
  const changed=bytes(api.canonical({...result.value,unresolved_count:0}));
  await assert.rejects(api.restore(data,originals,changed,await hash(changed),hash));
  const unsafe=bytes(api.canonical({...result.value,execution_authorized:true}));
  await assert.rejects(api.restore(data,originals,unsafe,await hash(unsafe),hash));
});
test("original packet and every original excerpt are checked, including omitted ones",async()=>{
  const {data,raw,packet}=await fixture();
  const mutated=raw.slice();mutated[0]^=1;
  await assert.rejects(api.load(data,mutated,hash));
  packet.excerpts[1].text+="!";
  const changed=await rebind(data,packet);
  await assert.rejects(api.load(data,changed,hash),/digest differs/);
  const original=await ready();
  original.drafts[0].state="retain_exact";original.drafts[1].state="omit_entirely";
  original.originals[1].raw[0]^=1;
  await assert.rejects(api.prepare(original.data,original.originals,original.drafts,false,hash));
});
test("receipt flags and exact packet lineage are enforced",async()=>{
  const {data,packet}=await fixture();
  data.receipt.execution_authorized=true;
  const raw=await rebind(data,packet);
  await assert.rejects(api.load(data,raw,hash));
  const other=await fixture();
  other.packet.private_excerpt_scope_bytes_sha256=pin("c");
  const changed=await rebind(other.data,other.packet);
  await assert.rejects(api.load(other.data,changed,hash));
});
test("choices bind the exact original row order and independent file digest",async()=>{
  const {data,originals,drafts}=await ready();
  drafts[0].state="retain_exact";drafts[1].state="omit_entirely";
  const result=await api.prepare(data,originals,drafts,false,hash);
  await assert.rejects(api.restore(data,originals,result.bytes,pin("f"),hash));
  await assert.rejects(api.prepare(data,originals,[drafts[1],drafts[0]],false,hash));
  const noncanonical=bytes(JSON.stringify(result.value,null,2));
  await assert.rejects(api.restore(data,originals,noncanonical,await hash(noncanonical),hash));
  const changed=bytes(api.canonical({...result.value,branch_followup_excerpt_package_sha256:pin("e")}));
  await assert.rejects(api.restore(data,originals,changed,await hash(changed),hash));
});
test("adjacent explicit ranges remain two markers and preserve byte identity",async()=>{
  const {data,originals,drafts}=await ready();
  drafts[0].state="mask_ranges";
  drafts[0].ranges=[{start_byte:0,end_byte_exclusive:2},{start_byte:2,end_byte_exclusive:4}];
  drafts[1].state="retain_exact";
  const result=await api.prepare(data,originals,drafts,false,hash);
  assert.equal(result.texts[0],"[MASKED][MASKED]"+originals[0].text.slice(4));
  assert.equal(result.texts[1],originals[1].text);
  assert.equal(result.total,2);
});
test("byte budget and per-excerpt range cap are enforced",async()=>{
  const {data,raw}=await fixture(["a".repeat(100)]);
  const originals=await api.load(data,raw,hash),drafts=api.blank(data.receipt);
  drafts[0].state="mask_ranges";
  drafts[0].ranges=Array.from({length:33},(_,i)=>({start_byte:i,end_byte_exclusive:i+1}));
  await assert.rejects(api.prepare(data,originals,drafts,false,hash));
  drafts[0].ranges=[{start_byte:0,end_byte_exclusive:1}];
  data.maximum_choices_bytes=1;
  await assert.rejects(api.prepare(data,originals,drafts,false,hash),/budget/);
});
