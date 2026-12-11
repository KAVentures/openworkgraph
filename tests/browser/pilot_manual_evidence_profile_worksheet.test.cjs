/* Regression tests for local source-binding authoring, no network or filesystem source access. */
const test=require("node:test");
const assert=require("node:assert/strict");
const {createHash}=require("node:crypto");
const {canonical,validateWorksheet,prepare}=require("../../evals/pilot_manual_evidence_profile_worksheet.js");
const encoder=new TextEncoder();
const hash=async bytes=>createHash("sha256").update(bytes).digest("hex");
const pin=char=>char.repeat(64);
const pinField="manual_evidence_profile_worksheet_sha256";
async function fixture(extension=false){
  const fields=[
    {flag:"--append-package",kind:"path",choices:[],value:null},
    {flag:"--append-package-sha256",kind:"pin",choices:[],value:null},
    {flag:"--max-handoff-bytes",kind:"positive_int",choices:[],value:null},
    {flag:"--kind",kind:"enum",choices:["ordinary_lineage","human_decision","refreshed_human_decision"],value:null},
  ];
  if(extension) fields.splice(3,1);
  const data={
    format:"openworkgraph.delivery-advisory-manual-evidence-profile-worksheet.v1",
    stage:"reviewed-requests",parent_stage:extension?"request-inspection":null,
    parent_profile_bytes_sha256:extension?pin("a"):null,
    inherited_source_binding_count:extension?30:0,
    total_source_binding_count:fields.length+(extension?30:0),
    new_source_binding_count:fields.length,source_fields:fields,
    maximum_input_bytes:524288,maximum_path_characters:4096,maximum_byte_limit:134217728,
    binding_input_format:"openworkgraph.delivery-advisory-manual-evidence-profile-bindings.v1",
    source_values_included:false,source_artifacts_verified:false,
    local_confirmation_stored:false,execution_authorized:false,
  };
  data[pinField]=await hash(encoder.encode(canonical(data)));
  const values={"--append-package":"/private/Å 🧪/package","--append-package-sha256":pin("b"),
    "--max-handoff-bytes":"1000000"};
  if(!extension)values["--kind"]="ordinary_lineage";
  return {data,values};
}
async function reseal(data){
  delete data[pinField];data[pinField]=await hash(encoder.encode(canonical(data)));
}
test("canonical output follows Python ASCII JSON and typed integers",async()=>{
  const {data,values}=await fixture();
  const result=await prepare(data,values,hash);
  assert(result.ok);assert.equal(result.authoritative,false);
  assert.equal(result.value.bindings["--max-handoff-bytes"],1000000);
  assert.equal(result.value.bindings["--append-package"],values["--append-package"]);
  assert.equal(result.value.stage,data.stage);
  assert.equal(result.value.format,data.binding_input_format);
  assert.equal(result.digest,await hash(result.bytes));
  assert.equal(new TextDecoder().decode(result.bytes),canonical(result.value));
  assert(canonical(result.value).includes("\\u00c5 \\ud83e\\uddea"));
  assert.equal(canonical({z:"Å 🧪\u007f",a:["\n","\"","\\",true,null]}),
    '{"a":["\\n","\\"","\\\\",true,null],"z":"\\u00c5 \\ud83e\\uddea\\u007f"}');
  assert(!Object.hasOwn(result.value,"execution_authorized"));
});
test("extension worksheet includes new fields only and no parent paths",async()=>{
  const {data,values}=await fixture(true);
  const result=await prepare(data,values,hash);
  assert(result.ok);
  assert.equal(Object.keys(result.value.bindings).length,3);
  assert(!Object.hasOwn(result.value.bindings,"--kind"));
  assert(!Object.hasOwn(result.value,"parent_profile_bytes_sha256"));
  assert.equal(data.inherited_source_binding_count,30);
});
test("source value shape, digest, decimal and enum policy fail closed",async()=>{
  const mutations=[
    v=>delete v["--append-package"],v=>v["--confirm-local"]="true",
    v=>v["--append-package"]="relative/file",v=>v["--append-package"]="/",
    v=>v["--append-package"]="/private/../other",v=>v["--append-package"]="/bad\npath",
    v=>v["--append-package"]="/"+ "x".repeat(4096),
    v=>v["--append-package-sha256"]="A".repeat(64),v=>v["--append-package-sha256"]="short",
    v=>v["--max-handoff-bytes"]="0",v=>v["--max-handoff-bytes"]="-1",
    v=>v["--max-handoff-bytes"]="1e6",v=>v["--max-handoff-bytes"]="01",
    v=>v["--max-handoff-bytes"]="134217729",v=>v["--max-handoff-bytes"]=100,
    v=>v["--kind"]="send",v=>v["--kind"]="",
  ];
  for(const mutate of mutations){
    const {data,values}=await fixture();mutate(values);
    const result=await prepare(data,values,hash);assert.equal(result.ok,false);assert(result.issues.length);
  }
});
test("worksheet refuses modified digest, controls, duplicate field and parent mismatch",async()=>{
  const mutations=[
    d=>d[pinField]=pin("0"),
    d=>d.execution_authorized=true,
    d=>d.local_confirmation_stored=true,
    d=>d.source_values_included=true,
    d=>d.source_fields[0].value="/private/path",
    d=>d.source_fields[0].flag="--output",
    d=>d.source_fields[1].flag=d.source_fields[0].flag,
    d=>d.source_fields[1].choices=["foreign"],
    d=>d.new_source_binding_count++,
    d=>d.parent_profile_bytes_sha256=pin("a"),
    d=>d.maximum_byte_limit=134217729,
  ];
  for(let i=0;i<mutations.length;i++){
    const {data,values}=await fixture();mutations[i](data);
    if(i>0)await reseal(data);
    assert.equal((await prepare(data,values,hash)).ok,false);
  }
  const {data,values}=await fixture(true);
  data.parent_profile_bytes_sha256=null;await reseal(data);
  assert.throws(()=>validateWorksheet(data));
  assert.equal((await prepare(data,values,hash)).ok,false);
});
test("exact byte budget includes complete canonical binding input",async()=>{
  const {data,values}=await fixture();
  const result=await prepare(data,values,hash);
  assert(result.ok);
  data.maximum_input_bytes=result.bytes.length;await reseal(data);
  assert((await prepare(data,values,hash)).ok);
  data.maximum_input_bytes--;await reseal(data);
  assert.equal((await prepare(data,values,hash)).ok,false);
});
test("absolute path strings are retained verbatim; authoritative platform validation remains separate",async()=>{
  const {data,values}=await fixture();
  for(const path of ["/private/source with spaces","C:\\private\\source","\\\\server\\share\\source"]){
    values["--append-package"]=path;
    const result=await prepare(data,values,hash);
    assert(result.ok);assert.equal(result.value.bindings["--append-package"],path);
    assert.equal(result.authoritative,false);
  }
});
