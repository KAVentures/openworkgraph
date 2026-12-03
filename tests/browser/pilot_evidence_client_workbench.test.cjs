const test = require('node:test');
const assert = require('node:assert/strict');
const { previewStructure, byteCount } = require('../../evals/pilot_evidence_client_workbench.js');

function fixture() {
  const first = 'a'.repeat(64), second = 'b'.repeat(64);
  const a = 'c'.repeat(64), b = 'd'.repeat(64), c = 'e'.repeat(64);
  const pin = 'f'.repeat(64);
  const declared = {format:'test-response', packet_sha256:pin, items:[
    {item_ref:first, state:'not_reviewed', questions:[]},
    {item_ref:second, state:'not_reviewed', questions:[]}
  ]};
  const data = {
    template: JSON.stringify(declared), packet_pin:pin, max_response_bytes:524288,
    max_question_bytes:1024, states:['not_reviewed','questions_proposed','no_additional_questions_proposed'],
    question_kinds:['request_missing_evidence','review_adverse_history'],
    packet:{items:[{item_ref:first, observations:[{evidence_ref:a},{evidence_ref:b}]},
      {item_ref:second, observations:[{evidence_ref:c}]}]}
  };
  declared.items[0].state='questions_proposed';
  declared.items[0].questions=[{kind:'request_missing_evidence',question:'Which original evidence is missing?',evidence_refs:[a,b]}];
  declared.items[1].state='no_additional_questions_proposed';
  return {data,declared,a,b,c};
}

test('exact valid declaration is preliminary, not authoritative',()=>{
  const {data,declared}=fixture();
  const raw=JSON.stringify(declared,null,2);
  assert.deepEqual(previewStructure(raw,data),{ok:true,issues:[],omitted:0,authoritative:false});
  assert.equal(byteCount('å'),2);
  assert.equal(byteCount('🧪'),4);
});

test('missing, extra, reversed and stale packet or item fields fail closed',()=>{
  const changes=[
    d=>{delete d.format;},d=>{d.extra=true;},d=>{d.format='wrong';},d=>{d.packet_sha256='wrong';},
    d=>{d.items.pop();},d=>{d.items.reverse();},d=>{d.items[0].item_ref='wrong';},
    d=>{d.items[0].owner='not permitted';},d=>{d.items[0].state='approved';},
    d=>{d.items[0].state='not_reviewed';},d=>{d.items[0].questions=[];},
    d=>{d.items[0].questions={};},d=>{d.items[0].questions[0].action_authorized=true;}
  ];
  for (const change of changes) {
    const {data,declared}=fixture();
    change(declared);
    const result=previewStructure(JSON.stringify(declared),data);
    assert.equal(result.ok,false,JSON.stringify(declared));
    assert.equal(result.authoritative,false);
    assert(result.issues.length);
  }
});

test('foreign, invented, duplicated, reordered and absent evidence references fail',()=>{
  for (const make of [
    ({a,b,c})=>[c],({a,b,c})=>[a,c],({a,b,c})=>['0'.repeat(64)],
    ({a,b,c})=>[a,a],({a,b,c})=>[b,a],()=>[],()=>null
  ]) {
    const context=fixture();
    context.declared.items[0].questions[0].evidence_refs=make(context);
    const result=previewStructure(JSON.stringify(context.declared),context.data);
    assert.equal(result.ok,false);
    assert(result.issues.some(issue=>issue.includes('evidence references')));
  }
});

test('strict question bounds, duplicate questions and unsupported categories',()=>{
  for (const text of ['', ' leading', 'trailing ', 'line\nline', 'x'.repeat(1025), 'å'.repeat(513), '\u0000']) {
    const {data,declared}=fixture();
    declared.items[0].questions[0].question=text;
    assert.equal(previewStructure(JSON.stringify(declared),data).ok,false);
  }
  const {data,declared}=fixture();
  declared.items[0].questions.push(structuredClone(declared.items[0].questions[0]));
  assert(previewStructure(JSON.stringify(declared),data).issues.some(issue=>issue.includes('repeated exact question')));
  declared.items[0].questions[0].kind='execute';
  assert(previewStructure(JSON.stringify(declared),data).issues.some(issue=>issue.includes('unsupported question')));
});

test('malformed, nonobject and oversized returned JSON remains untrusted',()=>{
  const {data}=fixture();
  for (const raw of ['', '[]', 'null', 'true', 'broken', '{"items":}', 'x'.repeat(data.max_response_bytes+1)]) {
    const result=previewStructure(raw,data);
    assert.equal(result.ok,false);
    assert.equal(result.authoritative,false);
  }
});

test('browser duplicate key handling is not a strict parser claim',()=>{
  const {data,declared}=fixture();
  const raw=JSON.stringify(declared).replace('"format":"test-response"',
    '"format":"wrong","format":"test-response"');
  const result=previewStructure(raw,data);
  assert.equal(result.ok,true);
  assert.equal(result.authoritative,false);
  // The canonical Python raw importer independently refuses this duplicate.
});

test('untrusted markup remains a question string, never an executed program',()=>{
  const {data,declared}=fixture();
  declared.items[0].questions[0].question='<img src=x onerror=alert(1)> Do not execute this.';
  assert.equal(previewStructure(JSON.stringify(declared),data).ok,true);
  assert.equal(previewStructure(JSON.stringify(declared),data).authoritative,false);
});
