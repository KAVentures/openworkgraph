const test = require('node:test');
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const {canonical, wellFormed, prepare} = require('../../evals/pilot_clarification_worksheet.js');

const hash=async bytes=>createHash('sha256').update(bytes).digest('hex');
const pin=n=>n.repeat(64);
function fixture(){
  const data={worklist:{declaration_bytes_sha256:pin('a'),rows:[
    {claim_sha256:pin('b'),previous_declaration_row_sha256:pin('c'),declared_state:'unreviewed',
      citations:[{citation_row_sha256:pin('d'),declared_state:'unreviewed'},{citation_row_sha256:pin('e'),declared_state:'unreviewed'}]},
    {claim_sha256:pin('f'),previous_declaration_row_sha256:pin('1'),declared_state:'retain_for_human_inspection',
      citations:[{citation_row_sha256:pin('2'),declared_state:'declared_relevant'}]}
  ]},states:['unreviewed','retain_for_human_inspection','request_additional_evidence','dismiss_as_not_useful','flag_untrusted_content'],
  citation_states:['unreviewed','declared_relevant','declared_insufficient','declared_unrelated','cannot_determine'],
  previous_reason_sha256s:[],change_format:'openworkgraph.delivery-advisory-customer-pilot-clarification-amendment.v1',
  max_reason_bytes:16384,max_total_reason_bytes:4194304,max_change_bytes:4194304};
  const drafts=[{claim_sha256:pin('b'),state:'request_additional_evidence',citations:['declared_relevant','declared_insufficient'],reason:'Inspect retained evidence. Å 🧪\n'},
    {claim_sha256:pin('f'),state:'retain_for_human_inspection',citations:['declared_relevant'],reason:''}];
  return {data,drafts};
}
test('canonical ASCII JSON matches Python for restricted amendment values',()=>{
  assert.equal(canonical({z:'Å 🧪\u007f',a:['\n','"','\\',true,null]}),
    '{"a":["\\n","\\"","\\\\",true,null],"z":"\\u00c5 \\ud83e\\uddea\\u007f"}');
  assert.equal(wellFormed('Å 🧪'),true);
  assert.equal(wellFormed('\ud800'),false);
  assert.equal(wellFormed('\udc00'),false);
  assert.throws(()=>canonical({x:1.5}));
});
test('explicit reviewed claim and exact reason bytes produce a canonical amendment',async()=>{
  const {data,drafts}=fixture();
  const result=await prepare(data,drafts,hash);
  assert.equal(result.ok,true);
  assert.equal(result.authoritative,false);
  assert.equal(result.value.changes.length,1);
  assert.equal(result.value.changes[0].previous_declaration_row_sha256,pin('c'));
  assert.equal(result.value.changes[0].citations.length,2);
  assert.equal(result.reasons.length,1);
  assert.equal(new TextDecoder().decode(result.reasons[0].bytes),drafts[0].reason);
  assert.equal(result.reasons[0].pin,await hash(result.reasons[0].bytes));
  assert.equal(result.digest,await hash(result.bytes));
  assert.equal(new TextDecoder().decode(result.bytes),canonical(result.value));
  assert(!canonical(result.value).includes('Inspect retained evidence.'));
});
test('incomplete citation, stale identity and already reviewed rows fail closed',async()=>{
  const mutations=[
    d=>d[0].citations.pop(),d=>d[0].citations[1]='unreviewed',d=>d[0].citations[0]='verified',
    d=>d[0].claim_sha256=pin('0'),d=>d.reverse(),d=>d.pop(),d=>d[0].reason=' ',
    d=>d[0].reason='\ud800',d=>d[0].reason='x'.repeat(16385),
    d=>d[0].state='unreviewed',d=>d[0].state='approved',
    d=>d[1].state='flag_untrusted_content',d=>d[1].reason='new reason',
    d=>d[1].citations[0]='cannot_determine'
  ];
  for(const mutate of mutations){
    const {data,drafts}=fixture();mutate(drafts);
    const result=await prepare(data,drafts,hash);
    assert.equal(result.ok,false);
    assert(result.issues.length);
  }
});
test('previous reason digest is reported; byte and hashing limits enforced',async()=>{
  const {data,drafts}=fixture();
  const reason=await hash(new TextEncoder().encode(drafts[0].reason));
  data.previous_reason_sha256s=[reason];
  const result=await prepare(data,drafts,hash);
  assert.equal(result.reasons[0].reusedFromBase,true);
  assert.deepEqual(result.previousReasonPins,[reason]);
  data.max_total_reason_bytes=1;
  assert.equal((await prepare(data,drafts,hash)).ok,false);
  data.max_total_reason_bytes=4194304;
  data.max_change_bytes=1;
  assert.equal((await prepare(data,drafts,hash)).ok,false);
  data.max_change_bytes=4194304;
  assert.equal((await prepare(data,drafts,async()=>{throw Error('unavailable');})).ok,false);
});
