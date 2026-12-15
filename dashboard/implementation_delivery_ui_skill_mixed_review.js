/* Coordinator review of exact ordered remediation plans and minimized
 * returned journal documents. The operator runs the offline commands.
 */
import * as M from './implementation_delivery_skill_mixed_review.js';
import {requireValue as need} from './implementation_delivery_study.js';
import {node,section,box,button,field,input,check,status,table,pinnedFile,downloadJson} from './implementation_delivery_ui_common.js';

const hex=v=>/^[a-f0-9]{64}$/.test(v);
export function mountMixedRemediationReview(host,{inputs,download,isCurrent=()=>true}){
  const root=section('owgNativeMixedRemediationReview-'+inputs.order.project_id,'Review ordered local skill changes and returned receipts',
    'The operator may use the existing offline mixed-remediation command after separately reviewing the exact local plan. This dashboard verifies retained plans and minimized returned journal documents; it never applies changes or reads the original project files.');
  let disposed=false,plan=null,planPin=null,returned=null,returnedPin=null,review=null,generation=0;
  const alive=()=>!disposed&&isCurrent()&&root.isConnected;
  const planHost=node('div'),result=node('div'),message=status('Load the original mixed preview and its independent retained pin.');
  function invalidateResult(){generation++;returned=null;returnedPin=null;review=null;result.replaceChildren();}
  function invalidatePlan(){plan=null;planPin=null;invalidateResult();planHost.replaceChildren();}
  const original=pinnedFile('Original exact ordered mixed remediation preview',{
    verify:async(v,h)=>{need(alive(),'Original preparation selection changed.');await M.inspectMixedPlan(v,h,inputs);},
    onLoad:(v,h)=>{if(!alive())return;invalidatePlan();plan=v;planPin=h;drawPlan();},
    onInvalidate:invalidatePlan
  });
  root.append(node('p','Operator: use python -m shared.native_skill_remediation_apply --help to preview, apply and inspect the exact prepared sequence. Retain the independent mixed plan pin before considering any local apply. Use python -m shared.native_skill_remediation_review --help to export minimized original receipt documents; do not send private journal backups.'),
    original.host,message,planHost);host.append(root);
  function drawPlan(){
    const snapshot=plan,pp=planPin,valid=()=>alive()&&plan===snapshot&&planPin===pp;
    const finalPin=input('','Optional independently retained final receipt SHA-256',64),consent=check(),
      verify=button('Recompute minimized mixed remediation return'),save=button('Download minimized mixed remediation return review'),
      local=status('A final receipt pin is optional for interrupted work, but required to match an independently retained completion receipt.'),
      holder=box('Import returned minimized original mixed journal documents');
    let documentRevision=0,busy=false;
    function refresh(){
      verify.disabled=busy||!valid()||!returned||!consent.checked||!!finalPin.value.trim()&&!hex(finalPin.value.trim());
      save.disabled=busy||!valid()||!review;
    }
    function changed(){
      documentRevision++;review=null;consent.checked=false;result.replaceChildren();refresh();
    }
    const source=pinnedFile('Original minimized mixed remediation review bundle',{
      verify:async(v,h)=>{need(valid(),'Exact mixed preview changed.');await M.inspectMixedReviewBundle(v,h,pp,inputs);},
      onLoad:(v,h)=>{if(valid()){returned=v;returnedPin=h;changed();}},
      onInvalidate:()=>{if(valid()){returned=null;returnedPin=null;changed();}}
    });
    finalPin.oninput=changed;consent.onchange=refresh;
    verify.onclick=async()=>{
      if(verify.disabled)return;
      const rev=documentRevision,v=returned,h=returnedPin,independent=finalPin.value.trim()||null;
      busy=true;review=null;refresh();
      try{
        const r=(await M.inspectMixedReviewBundle(v,h,pp,inputs,independent)).review;
        if(!valid()||rev!==documentRevision||returned!==v||!consent.checked)return;
        review=r;
        result.replaceChildren(node('h4','Exact minimized original receipt review'),
          table(['Reviewed artifact population','Count'],[['Planned ordered steps',r.planned_step_count],
            ['Exact original prepared preview pins',r.original_prepared_preview_pin_count],
            ['Exact original nested receipt artifacts',r.exact_original_nested_receipt_count],
            ['Exact original outer step receipts',r.exact_original_outer_step_receipt_count],
            ['Declared current exact selected operation files',r.current_declared_exact_selected_operation_file_count]]),
          node('p',r.original_final_receipt_recomputed?'Exact original final receipt recomputed.':'No complete original final receipt recomputed.'),
          node('p',r.independent_final_receipt_pin_matched?'Independently retained final receipt pin matched.':'No independently retained final receipt pin matched by the coordinator.'),
          node('p',r.current_declared_complete_selected_state_matches_expected_final?'Returned current audit matches the expected complete final file state.':'Returned current audit does not match the expected complete final file state.'),
          table(['Step / skills','Original before audit','Nested receipt','Original after audit','Outer receipt'],
            r.steps.map(s=>[s.ordinal+' / '+s.selected_skill_names.join(', '),s.before_audit_status,s.operation_journal_status,s.after_audit_status,s.step_receipt_status])),
          node('p','Review SHA-256: '+r.review_sha256),
          node('p','Original project files, original private backups and the Python version diff were not independently read or recomputed in this browser. Client invocation, permission enforcement, actual remediation execution, deployment and business outcomes remain unverified.'));
        local.textContent='Minimized returned artifacts independently matched against exact original reviewed preparation and ordered plan.';
      }catch(_){if(valid())local.textContent='Mixed return refused. Check exact original preparation, mixed plan, nested receipt documents, complete selected audits and retained pins.';}
      finally{busy=false;consent.checked=false;refresh();}
    };
    save.onclick=()=>{if(!save.disabled&&review)downloadJson(download,'owg-mixed-remediation-return-review.json',review);};
    holder.append(source.host,field('Optional independent final mixed receipt SHA-256',finalPin),
      field('I explicitly review the exact minimized returned artifacts without certifying execution or deployment.',consent),verify,local,result,save);
    planHost.replaceChildren(node('h4','Exact ordered local preview'),
      node('p','Mixed plan SHA-256: '+pp+' · '+snapshot.selected_operation_count+' reviewed file operations in '+snapshot.step_count+' ordered steps.'),
      table(['Order','Selected skills','Original preview pin','Expected before audit','Expected after audit'],
        snapshot.steps.map(s=>[s.ordinal+' / '+s.kind,s.operations.map(o=>o.skill_name).join(', '),s.preview_sha256,s.expected_before_audit_sha256,s.expected_after_audit_sha256])),
      node('p','Expected file audit pins are predicted states, not actual observations. Missing-only installation precedes individually reviewed upgrades. The original prepared previews remain independently required.'),holder);
    refresh();
  }
  return {clear(){disposed=true;invalidatePlan();original.clear();root.replaceChildren();}};
}
