import {test} from 'node:test';
import assert from 'node:assert/strict';
import * as e from '../../dashboard/implementation_delivery_ui_ledger.js';
import * as n from '../../dashboard/implementation_delivery_ui_enrollment.js';
const p=n=>n.toString(16).repeat(64);
const unit=()=>({unit_id:'u1',source_state_sha256:p(1),truth:[{truth_id:'t1',importance:'critical'}]});
const protocol={acceptance_rubric_sha256:p(2)};
const candidate={candidate_id:'c1',truth_id:'t1',output_sha256:p(3)};
test('draft enrollment adds distinct units and opportunities without replacing existing IDs',()=>{
 const d=n.newStudyDraft();n.addStudyUnit(d);n.addStudyUnit(d);
 assert.deepEqual(d.units.map(x=>x.unit_id),['unit_1','unit_2','unit_3']);
 n.removeStudyUnit(d,1);n.addStudyUnit(d);assert.deepEqual(d.units.map(x=>x.unit_id),['unit_1','unit_3','unit_2']);
 const u=d.units[0];n.addReferenceOpportunity(u);assert.equal(u.truth.length,2);
 n.removeReferenceOpportunity(u,0);assert.throws(()=>n.removeReferenceOpportunity(u,0));
});
test('UTC minute parser refuses invalid calendar rollovers and offsets',()=>{
 assert.equal(n.parseUtcMinute('2026-01-01T00:00'),Date.parse('2026-01-01T00:00Z')/60000);
 for(const v of ['2026-02-30T00:00','2026-01-01T00:00Z','2026-01-01','2026-01-01T00:00:01'])assert.throws(()=>n.parseUtcMinute(v));
});
test('candidate selection cannot discard existing attempts without explicit confirmation',()=>{
 const row=e.selectCandidate({unit_id:'u1',arm:'owg',truth_id:'t1',status:'not_started'},candidate);
 const draft={delivery:[row]},a=e.makeAttempt(draft,row,unit(),protocol);
 assert.equal(a.attempt_id,'attempt_1');assert.equal(row.status,'in_progress');
 assert.throws(()=>e.selectCandidate(row,{...candidate,candidate_id:'c2'}));
 const next=e.selectCandidate(row,{...candidate,candidate_id:'c2'},true);
 assert.equal(next.attempts.length,0);assert.equal(row.attempts.length,1);
});
test('review attempt requires explicit booleans and preserves exact source/rubric pins',()=>{
 const a=e.transitionAttempt({attempt_id:'a',started_minute:100,finished_minute:120,status:'review_pending',skill_sha256:p(1)},'reviewed',unit(),protocol);
 assert.equal(a.task_success,null);assert.equal(a.consequential_wrong_action,null);
 assert.equal(a.source_state_sha256,p(1));assert.equal(a.acceptance_rubric_sha256,p(2));
 const b=e.transitionAttempt(a,'failed',unit(),protocol);assert.equal(b.reviewer_id,undefined);
 assert.equal(b.skill_sha256,p(1));
});
test('candidate selection without an actual attempt remains unstarted on export',()=>{
 const row=e.selectCandidate({unit_id:'u1',arm:'owg',truth_id:'t1',status:'not_started'},candidate);
 const draft={delivery:[row],coverage:[],labor:[],nonlabor:[],shared_nonlabor:[],shared_coverage:{}};
 const clean=e.cleanDeliveryDraft(draft);assert.deepEqual(clean.delivery,[{unit_id:'u1',arm:'owg',truth_id:'t1',status:'not_started'}]);
 assert.equal(row.candidate_id,'c1');
});
test('labor and shared receipt IDs remain unique across arms',()=>{
 const d={labor:[],nonlabor:[],shared_nonlabor:[]},plan={currency:'SEK'};
 assert.equal(e.addLabor(d,'u1','native').interval_id,'labor_1');assert.equal(e.addLabor(d,'u1','owg').interval_id,'labor_2');
 assert.equal(e.addCost(d,plan,'u1','native').receipt_id,'expense_1');
 const shared=e.addCost(d,plan,'u1','native',true);assert.equal(shared.receipt_id,'expense_2');assert.equal(shared.unit_id,undefined);
 assert.equal(shared.minor_units,null);
});
