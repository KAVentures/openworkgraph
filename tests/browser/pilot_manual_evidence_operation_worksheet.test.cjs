/* Offline fresh operation controls: exact shape, local digest and no stored authorization. */
const test=require("node:test");
const assert=require("node:assert/strict");
const {createHash}=require("node:crypto");
const {canonical,validateWorksheet,prepare}=require("../../evals/pilot_manual_evidence_operation_worksheet.js");
const encoder=new TextEncoder();
const hash=async bytes=>createHash("sha256").update(bytes).digest("hex");
const pin=char=>char.repeat(64);
const pinField="profile_operation_worksheet_sha256";
const field=(flag,kind,required=true,choices=[])=>({flag,kind,required,choices,value:null});
async function fixture(kind="scope"){
  let fields,values,stage,operation,disclosure=false;
  if(kind==="scope"){
    stage="reviewed-evaluation-scope";operation="scope-export";
    fields=[field("--mode","enum",true,["metadata_only","claim_and_exact_quotes"]),
      field("--evaluation-task","enum",true,["identify_missing_verification","propose_independent_source_check"]),
      field("--claim","comparison_claim_aliases"),field("--output","path"),field("--expected-sha256","pin")];
    values={"--mode":"metadata_only","--evaluation-task":"identify_missing_verification",
      "--claim":"B001-Q001-C01\nB002-Q002-C05","--output":"/private/Å 🧪/out.json","--expected-sha256":pin("b")};
  }else if(kind==="page"){
    stage="reviewed-evaluation-import";operation="page";disclosure=true;
    fields=[field("--validation-sha256","pin"),field("--family","enum",true,["claims","items","exact_repeated_item_groups"]),
      field("--offset","offset",false),field("--limit","page_limit",false)];
    values={"--validation-sha256":pin("b"),"--family":"items","--offset":"0","--limit":"10"};
  }else if(kind==="empty"){
    stage="returned-comparison";operation="preview";fields=[];values={};
  }else{
    stage="request-inspection";operation="declaration-export";
    fields=[field("--choices","path"),field("--choices-sha256","pin"),
      field("--max-comparison-review-bytes","positive_int"),field("--request","request_aliases"),
      field("--question","question_aliases")];
    values={"--choices":"/private/choices.json","--choices-sha256":pin("b"),
      "--max-comparison-review-bytes":"1000000","--request":"F001-Q01\nF100-Q04","--question":"Q001\nQ050"};
  }
  const data={format:"openworkgraph.delivery-advisory-profile-operation-worksheet.v1",
    profile_bytes_sha256:pin("a"),stage,local_operation:operation,source_binding_count:60,fresh_fields:fields,
    required_fresh_field_count:fields.filter(f=>f.required).length,
    optional_fresh_field_count:fields.filter(f=>!f.required).length,
    private_json_opt_in_allowed:true,explicit_private_json_required_at_invocation:disclosure,
    maximum_input_bytes:524288,maximum_path_characters:4096,maximum_byte_limit:134217728,
    controls_input_format:"openworkgraph.delivery-advisory-profile-operation-controls.v1",
    fresh_local_confirmation_required_at_invocation:true,independent_operation_reselection_required_at_invocation:true,
    preflight_is_not_source_verification:true,source_artifacts_verified:false,operation_executed:false,
    operation_completion_verified:false,local_confirmation_stored:false,disclosure_permission_stored:false,
    execution_authorized:false,source_values_in_report:false,fresh_values_in_report:false};
  data[pinField]=await hash(encoder.encode(canonical(data)));
  return {data,values};
}
async function reseal(data){delete data[pinField];data[pinField]=await hash(encoder.encode(canonical(data)));}
test("scope input preserves exact typed aliases, operation and original worksheet identity",async()=>{
  const {data,values}=await fixture();
  const result=await prepare(data,values,hash);
  assert(result.ok);assert.equal(result.authoritative,false);
  assert.equal(result.value.profile_bytes_sha256,data.profile_bytes_sha256);
  assert.equal(result.value.worksheet_sha256,data[pinField]);
  assert.equal(result.value.local_operation,"scope-export");
  assert.deepEqual(result.value.fresh["--claim"],["B001-Q001-C01","B002-Q002-C05"]);
  assert.equal(result.value.fresh["--output"],values["--output"]);
  assert.equal(result.digest,await hash(result.bytes));
  assert.equal(new TextDecoder().decode(result.bytes),canonical(result.value));
  assert(canonical(result.value).includes("\\u00c5 \\ud83e\\uddea"));
  assert.deepEqual(Object.keys(result.value).sort(),["format","fresh","local_operation","profile_bytes_sha256","stage","worksheet_sha256"]);
});
test("optional page integers preserve explicit zero and omission",async()=>{
  const {data,values}=await fixture("page");
  let result=await prepare(data,values,hash);
  assert(result.ok);assert.equal(result.value.fresh["--offset"],0);assert.equal(result.value.fresh["--limit"],10);
  delete values["--offset"];delete values["--limit"];
  result=await prepare(data,values,hash);assert(result.ok);
  assert(!Object.hasOwn(result.value.fresh,"--offset"));assert(!Object.hasOwn(result.value.fresh,"--limit"));
  assert(!Object.hasOwn(result.value,"show_private_json"));
});
test("empty-control operations still bind exact profile and operation",async()=>{
  const {data,values}=await fixture("empty");
  const result=await prepare(data,values,hash);
  assert(result.ok);assert.deepEqual(result.value.fresh,{});
  assert.equal((await prepare(data,{"--confirm-local":"true"},hash)).ok,false);
});
test("invalid scalar values, aliases, unrecognized controls and implicit authority fail closed",async()=>{
  for(const mutate of [
    v=>delete v["--claim"],v=>v["--confirm-local"]="true",v=>v["--show-private-json"]="true",
    v=>v["--claim"]="B001-Q001-C01\nB001-Q001-C01",v=>v["--claim"]="B002-Q001-C01\nB001-Q001-C01",
    v=>v["--claim"]="B007-Q001-C01",v=>v["--claim"]="B001-Q051-C01",v=>v["--claim"]="B001-Q001-C06",
    v=>v["--claim"]="B001-Q001-C01\n",v=>v["--claim"]=["B001-Q001-C01"],
    v=>v["--output"]="relative.json",v=>v["--output"]="/",v=>v["--output"]="/private/../other",
    v=>v["--output"]="/bad\npath",v=>v["--expected-sha256"]="A".repeat(64),
    v=>v["--mode"]="approve",v=>v["--evaluation-task"]="execute",v=>v["--unknown"]="unexpected",
  ]){
    const {data,values}=await fixture();mutate(values);
    assert.equal((await prepare(data,values,hash)).ok,false);
  }
  for(const [name,value] of [["--offset","-1"],["--offset","1000001"],["--offset",0],
    ["--limit","0"],["--limit","101"],["--limit","01"],["--family","questions"]]){
    const {data,values}=await fixture("page");values[name]=value;
    assert.equal((await prepare(data,values,hash)).ok,false);
  }
});
test("all other typed scalar kinds preserve bounded values",async()=>{
  const {data,values}=await fixture("other");
  const result=await prepare(data,values,hash);assert(result.ok);
  assert.equal(result.value.fresh["--max-comparison-review-bytes"],1000000);
  assert.deepEqual(result.value.fresh["--request"],["F001-Q01","F100-Q04"]);
  assert.deepEqual(result.value.fresh["--question"],["Q001","Q050"]);
  for(const [name,value] of [["--request","F101-Q01"],["--request","F001-Q05"],["--question","Q000"],
    ["--question","Q051"],["--max-comparison-review-bytes","134217729"],
    ["--max-comparison-review-bytes","1e6"],["--max-comparison-review-bytes","0"]]){
    const {data,values}=await fixture("other");values[name]=value;
    assert.equal((await prepare(data,values,hash)).ok,false);
  }
});
test("mutated worksheet, invalid fields or stored confirmation refuse export even when resealed",async()=>{
  const mutations=[d=>d.execution_authorized=true,d=>d.local_confirmation_stored=true,
    d=>d.disclosure_permission_stored=true,d=>d.operation_executed=true,
    d=>d.fresh_fields[0].value="metadata_only",d=>d.fresh_fields[0].flag="--confirm-local",
    d=>d.fresh_fields[1].flag=d.fresh_fields[0].flag,d=>d.fresh_fields[2].kind="unknown",
    d=>d.required_fresh_field_count++,d=>d.fresh_fields[3].choices=["foreign"],
    d=>d.profile_bytes_sha256="invalid",d=>d.maximum_byte_limit=134217729];
  for(const mutate of mutations){
    const {data,values}=await fixture();mutate(data);await reseal(data);
    assert.throws(()=>validateWorksheet(data));
    assert.equal((await prepare(data,values,hash)).ok,false);
  }
  const {data,values}=await fixture();data[pinField]=pin("0");
  assert.equal((await prepare(data,values,hash)).ok,false);
});
test("canonical input byte boundary enforced independently",async()=>{
  const {data,values}=await fixture();
  const result=await prepare(data,values,hash);assert(result.ok);
  data.maximum_input_bytes=result.bytes.length;await reseal(data);
  assert((await prepare(data,values,hash)).ok);
  data.maximum_input_bytes--;await reseal(data);
  assert.equal((await prepare(data,values,hash)).ok,false);
});
