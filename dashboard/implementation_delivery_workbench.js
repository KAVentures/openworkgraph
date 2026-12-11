/* Local study workbench: only one participant role is mounted at a time. */
import {mountStudyCoordinator} from './implementation_delivery_ui_coordinator.js';
import {mountStudyOperator} from './implementation_delivery_ui_operator.js';
import {mountStudyReviewer} from './implementation_delivery_ui_reviewer.js';
import {mountDeliveryReviewer} from './implementation_delivery_ui_acceptance.js';
import {mountNativeInspection} from './implementation_delivery_ui_native_inspection.js';
import {mountSourceInspection} from './implementation_delivery_ui_source_inspection.js';
import {mountDeliveryAudit} from './implementation_delivery_ui_audit.js';
import {mountMeasurementInspection} from './implementation_delivery_ui_measurement.js';
import {mountImplementationPortfolio} from './implementation_delivery_ui_skill_portfolio.js';
import {mountPortfolioOwner} from './implementation_delivery_ui_skill_portfolio_owner.js';
import {mountCompanyReleaseReviewer} from './implementation_delivery_ui_skill_release_review.js';
import {node,section,field,select,button,check,status} from './implementation_delivery_ui_common.js';

export function mountImplementationDeliveryStudy(host,{download}){
  const panel=section('owgImplementationDeliveryStudy','Prospective enterprise implementation pilot (#1663)',
    'Measure whether the same authorized AI delivers more independently reviewed workflow opportunities and usable skills with less human implementation labor when it has OWG evidence. All files are processed in this tab; nothing is sent to a model or source provider.');
  if(!globalThis.crypto?.subtle||!globalThis.crypto?.getRandomValues){
    panel.append(node('p','This private workbench needs a secure browser context for exact SHA-256 and random blind identifiers. Use the existing trusted localhost/HTTPS OWG dashboard. Other implementation controls remain available.'));
    host.append(panel);return null;
  }
  panel.append(node('p','Use different authorized browser sessions for the coordinator, assigned operators and independent reviewers. Selecting a role here is not an account permission check. Export your authorized artifacts before switching roles; switching clears the mounted role state.'));
  const choose=select([['','Select a role'],['coordinator','Private study coordinator'],['operator','Assigned discovery operator'],
    ['reviewer','Independent blinded discovery reviewer'],['delivery_reviewer','Independent blinded delivery reviewer'],['native_custodian','Native invocation evidence custodian (unblinded)'],['source_custodian','Source outcome evidence custodian (unblinded)'],['delivery_auditor','Private whole-study delivery evidence auditor'],['measurement_custodian','Private retained measurement evidence custodian'],['implementation_portfolio','Company implementation portfolio coordinator'],['implementation_owner','Assigned implementation review owner'],['company_release_reviewer','Independent company release reviewer']],'');
  const confirm=check(),apply=button('Open selected role'),content=node('div'),message=status('No participant role is open.');
  let current=null,currentRole='';
  const mounts={coordinator:mountStudyCoordinator,operator:mountStudyOperator,reviewer:mountStudyReviewer,delivery_reviewer:mountDeliveryReviewer,native_custodian:mountNativeInspection,source_custodian:mountSourceInspection,delivery_auditor:mountDeliveryAudit,measurement_custodian:mountMeasurementInspection,implementation_portfolio:mountImplementationPortfolio,implementation_owner:mountPortfolioOwner,company_release_reviewer:mountCompanyReleaseReviewer};
  function refresh(){
    apply.disabled=!mounts[choose.value]||choose.value===currentRole||(!!currentRole&&!confirm.checked);
    confirm.disabled=!currentRole;
  }
  function clear(){
    current?.clear();current=null;currentRole='';content.replaceChildren();choose.value='';confirm.checked=false;
    message.textContent='Role state cleared. Previously exported files remain under your control.';refresh();
  }
  choose.onchange=()=>{confirm.checked=false;refresh();};confirm.onchange=refresh;
  apply.onclick=()=>{
    if(apply.disabled)return;
    const selected=choose.value;
    current?.clear();current=null;content.replaceChildren();
    currentRole=selected;current=mounts[selected](content,{download});confirm.checked=false;
    const details=content.querySelector('details');if(details)details.open=true;message.textContent='Opened '+selected+' workspace.';refresh();
  };
  panel.append(field('Participant role',choose),field('I exported any needed artifacts and intend to clear the existing role before switching.',confirm),
    apply,message,content);host.append(panel);refresh();return {clear};
}
