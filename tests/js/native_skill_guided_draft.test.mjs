import {test} from 'node:test';
import assert from 'node:assert/strict';
import {optionsFromProposal,blankDraft,readDraft,serializeDraft,draftChecklist} from '../../dashboard/native_skill_guided_draft.js';
const fixture={format:'openworkgraph.ai-implementation-proposal.v1',execution_options:[{environment:'human',description:'Review invoice',evaluation:'Test missing approvals',required_tools:['read-invoice','__proto__']},{environment:'local_model',description:'Draft only',evaluation:'Held out',required_tools:[]}]};
const options=optionsFromProposal(JSON.stringify(fixture));
test('exact option and blank human-authored spec, including unusual tool keys',()=>{const d=blankDraft(options,0);assert.equal(d.instructions,'');assert.deepEqual(Object.keys(d.tool_mappings),['read-invoice','__proto__']);assert.equal(d.tool_mappings.__proto__,'');assert.equal(draftChecklist(d).length,10);assert.deepEqual(readDraft(serializeDraft(d,options),options),d);});
test('preserve existing human entries and fill only missing mappings',()=>{const d=blankDraft(options,0);d.instructions='Human-reviewed text';delete d.tool_mappings['read-invoice'];const r=readDraft(JSON.stringify(d),options);assert.equal(r.instructions,d.instructions);assert.equal(r.tool_mappings['read-invoice'],'');assert.equal(r.tool_mappings.__proto__,'');});
test('switching option starts fresh with exact mapping requirements',()=>{const d=blankDraft(options,0);d.instructions='Previous';d.tool_mappings['read-invoice']='read only';const next=blankDraft(options,1);assert.equal(next.instructions,'');assert.deepEqual(next.tool_mappings,{});assert.equal(next.option_index,1);});
test('reject unexpected fields, wrong tools and invalid indexes',()=>{for(const modify of [d=>d.option_index=9,d=>d.tool_mappings.extra='x',d=>d.instructions='x'.repeat(16001),d=>d.permission=true,d=>d.tool_mappings=[]]){const d=blankDraft(options,0);modify(d);assert.throws(()=>readDraft(JSON.stringify(d),options));}});
test('reject malformed options and duplicate tool names',()=>{for(const modify of [p=>p.execution_options=[],p=>p.execution_options[0].required_tools=['same','same'],p=>p.execution_options[0].environment='unknown',p=>p.format='other']){const p=structuredClone(fixture);modify(p);assert.throws(()=>optionsFromProposal(JSON.stringify(p)));}});
test('names and descriptions a skill client would refuse are listed before the server review',()=>{
  const d=blankDraft(options,1);for(const k of Object.keys(d))if(d[k]==='')d[k]='Text';
  d.name='refund-triage';assert.deepEqual(draftChecklist(d),[]);
  for(const name of ['Refund triage','refund--triage','-refund','refund-','claude-refunds','a'.repeat(65)]){d.name=name;assert.match(draftChecklist(d).join(),/Skill name \(use lowercase letters/);}
  d.name='refund-triage';d.description='Refunds > 100 EUR';assert.match(draftChecklist(d).join(),/without < or >/);
});
