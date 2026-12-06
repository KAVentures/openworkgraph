/* Local two-window comparison of original retained snapshots. No new read endpoint. */
import * as C from './implementation_delivery_skill_runtime_comparison.js';
import {mountJointImprovement} from './implementation_delivery_ui_skill_joint_improvement.js';
import * as L from './implementation_delivery_skill_runtime_link.js';
import {requireValue as need} from './implementation_delivery_study.js';
import {node,section,box,button,field,select,input,check,status,table,pinnedFile,downloadJson,utcLabel} from './implementation_delivery_ui_common.js';
const hex=v=>/^[a-f0-9]{64}$/.test(v);
const words=v=>String(v??'Unknown').replaceAll('_',' ');
const PAGE=20;
const exactRatio=r=>r===null?'Unknown':r.numerator+'/'+r.denominator;
function options(n,items){
  const old=n.value;n.replaceChildren();
  for(const [k,v] of items){const o=node('option',v);o.value=k;n.append(o);}
  if(items.some(([k])=>k===old))n.value=old;
}
function minute(v){
  need(/^\d{4}-\d\d-\d\dT\d\d:\d\d$/.test(v),'Enter exact UTC minute.');
  const n=Date.parse(v+'Z');need(Number.isFinite(n)&&new Date(n).toISOString().slice(0,16)===v,'Invalid declared UTC minute.');
  return n/60000;
}
function setMinute(n,m){n.value=Number.isSafeInteger(m)?new Date(m*60000).toISOString().slice(0,16):'';}
export function mountRuntimeComparison(host,{current,download,isCurrent=()=>true}){
  const root=section('owgNativeTargetRuntimeComparison','Compare two retained runtime reporting windows',
    'Use the same frozen target inventory and two disjoint reviewed start-time windows. Compare reported run counts, status and expected-spec shares. Unknown populations remain unknown. No causal, authorization or business outcome inference.');
  const msg=status('Freeze or restore a later runtime mapping first.'),
    earlierHost=node('div'),snapshotsHost=node('div'),laterHost=node('div'),resultHost=node('div'),
    removePick=select([]),removeConsent=check(),remove=button('Remove selected earlier snapshot'),
    retainConsent=check(),retain=button('Retain selected earlier snapshot'),
    reviewer=input('','Opaque comparison reviewer label',96),reviewPin=input('','Independent comparison review SHA-256',64),
    at=node('input'),confirm=check(),compute=button('Compare exact retained reporting windows'),
    save=button('Download minimized runtime window comparison'),clearConsent=check(),clear=button('Clear earlier comparison evidence');
  at.type='datetime-local';at.step='60';
  let disposed=false,busy=false,revision=0,late=null,lateInventory='',earlier=null,earlierPin=null,incoming=null,incomingPin=null,result=null,feedbackRefresh=null;
  const snapshots=new Map();
  const alive=()=>!disposed&&root.isConnected&&isCurrent();
  const currentLate=()=>current();
  const valid=()=>alive()&&currentLate().mapping===late;
  function invalidate(){revision++;result=null;feedbackRefresh=null;confirm.checked=false;resultHost.replaceChildren();}
  function edit(){invalidate();refresh();}
  function resetEarlier(){
    earlier=null;earlierPin=null;incoming=null;incomingPin=null;snapshots.clear();
    retainConsent.checked=removeConsent.checked=clearConsent.checked=false;
    invalidate();snapshotFile.clear();drawEarlier();drawSnapshots();
  }
  const mappingFile=pinnedFile('Original earlier reviewed runtime mapping',{
    verify:async(v,h)=>{
      const m=currentLate().mapping;need(m,'Freeze later runtime mapping first.');
      await C.inspectComparisonMappings(v,h,m,m.mapping_sha256);
      need(currentLate().mapping===m&&alive(),'Later mapping changed during validation.');
    },
    onLoad:(v,h)=>{resetEarlier();earlier=v;earlierPin=h;drawEarlier();drawSnapshots();refresh();},
    onInvalidate:()=>{resetEarlier();refresh();}
  });
  const snapshotFile=pinnedFile('Original independently pinned earlier runtime snapshot',{
    verify:async(v,h)=>{
      const m=earlier,p=earlierPin;need(m,'Load original earlier mapping first.');
      await L.inspectRuntimeSnapshot(m,p,v,h);
      need(earlier===m&&valid(),'Earlier or later mapping changed.');
    },
    onLoad:(v,h)=>{incoming=v;incomingPin=h;retainConsent.checked=false;refresh();},
    onInvalidate:()=>{incoming=null;incomingPin=null;retainConsent.checked=false;refresh();}
  });
  function drawEarlier(){
    earlierHost.replaceChildren();
    if(earlier)earlierHost.append(node('p','Earlier window '+utcLabel(earlier.window_from_minute)+' to '+utcLabel(earlier.window_before_minute)+' (exclusive). Exact pin '+earlierPin+'.'));
  }
  function drawSnapshots(){
    options(removePick,[['','Select earlier snapshot'],...[...snapshots.values()].map(x=>[x.snapshot.request_sha256,x.snapshot.request_sha256])]);
    snapshotsHost.replaceChildren();
    if(!earlier)return;
    snapshotsHost.append(node('p',snapshots.size+' / '+earlier.mapped_target_assignment_count+' earlier mapped targets collected. All other populations unknown.'),
      table(['Selected earlier target','Earlier snapshot','Retained reports'],earlier.rows.map(r=>{
        const s=snapshots.get(r.request_sha256)?.snapshot;
        return [r.project_id+' / '+r.skill_name+' / '+r.target_id,r.deployment_id===null?'Unmapped':s?s.snapshot_sha256:'Not collected',s?.retained_run_count??'Unknown'];
      })));
  }
  function refresh(){
    if(!alive())return;
    const c=currentLate(),m=c.mapping;
    const inv=c.retained.map(x=>x.snapshot_sha256).sort().join('|');
    if(late!==m){
      late=m;lateInventory=inv;invalidate();mappingFile.clear();setMinute(at,m?.declared_review_minute);drawLater(c);
    }else if(inv!==lateInventory){lateInventory=inv;invalidate();drawLater(c);}
    const ready=!!late&&!!earlier&&!busy&&!c.busy;
    retain.disabled=!ready||!incoming||!retainConsent.checked||snapshots.has(incoming.request_sha256);
    remove.disabled=!ready||!removeConsent.checked||!snapshots.has(removePick.value);
    compute.disabled=!ready||!confirm.checked||!reviewer.value.trim()||!hex(reviewPin.value.trim())||!at.value;
    save.disabled=!ready||!result;
    clear.disabled=busy||!clearConsent.checked||!earlier;feedbackRefresh?.();
  }
  function drawLater(c){
    laterHost.replaceChildren();
    if(c.mapping)laterHost.append(node('p','Later window '+utcLabel(c.mapping.window_from_minute)+' to '+utcLabel(c.mapping.window_before_minute)+' (exclusive). '+c.retained.length+
      ' of '+c.mapping.mapped_target_assignment_count+' mapped targets collected. Exact mapping '+c.mapping.mapping_sha256+'.'));
  }
  retainConsent.onchange=removeConsent.onchange=confirm.onchange=clearConsent.onchange=removePick.onchange=refresh;
  reviewer.oninput=reviewPin.oninput=at.oninput=edit;
  retain.onclick=()=>{
    if(retain.disabled)return;
    const n=[...snapshots.values()].reduce((s,x)=>s+x.snapshot.retained_run_count,0)+incoming.retained_run_count;
    if(n>L.MAX_TOTAL_RUNS){msg.textContent='Earlier window exceeds local retained run budget; no partial change.';return;}
    snapshots.set(incoming.request_sha256,{snapshot:incoming,snapshot_sha256:incomingPin});
    snapshotFile.clear();invalidate();drawSnapshots();refresh();
  };
  remove.onclick=()=>{
    if(remove.disabled)return;
    snapshots.delete(removePick.value);removeConsent.checked=false;invalidate();drawSnapshots();refresh();
  };
  clear.onclick=()=>{if(!clear.disabled){mappingFile.clear();refresh();msg.textContent='Earlier comparison evidence cleared from this tab.';}};
  function drawResult(v){
    const filter=select([['','All selected target states'],...C.STATES.map(k=>[k,words(k)])]),
      prev=button('Previous comparison target page'),next=button('Next comparison target page'),list=node('div'),
      selected=select([['','Select one compared target'],...v.rows.filter(r=>r.state==='compared_retained_reports').map(r=>[r.request_sha256,r.project_id+' / '+r.skill_name+' / '+r.target_id])]),
      details=node('div');let page=0;
    function draw(){
      if(result!==v||!valid())return;
      const rows=v.rows.filter(r=>!filter.value||r.state===filter.value),pages=Math.max(1,Math.ceil(rows.length/PAGE));
      page=Math.min(page,pages-1);prev.disabled=page===0;next.disabled=page>=pages-1;
      list.replaceChildren(node('p',rows.length+' displayed of '+v.selected_target_count+' frozen targets; page '+(page+1)+' / '+pages+'.'),
        table(['Target','Comparison state','Earlier / later reports','Earlier / later expected spec','Earlier / later reported outcome true'],
          rows.slice(page*PAGE,(page+1)*PAGE).map(r=>[r.project_id+' / '+r.skill_name+' / '+r.target_id,words(r.state),
            (r.earlier?.retained_run_count??'Unknown')+' / '+(r.later?.retained_run_count??'Unknown'),
            (r.earlier?.expected_spec_run_count??'Unknown')+' / '+(r.later?.expected_spec_run_count??'Unknown'),
            (r.earlier?.outcome_flag_counts.reported_true??'Unknown')+' / '+(r.later?.outcome_flag_counts.reported_true??'Unknown')])));
    }
    function drawDetails(){
      details.replaceChildren();if(result!==v||!valid())return;
      const r=v.rows.find(x=>x.request_sha256===selected.value);if(!r?.all_reported_metrics)return;
      details.append(node('p','Shares use the selected retained-run denominator. The expected-spec table uses only runs reporting the reviewed expected spec.'),
        table(['All reported runs','Earlier count','Later count','Share change','Count/minute change'],r.all_reported_metrics.map(x=>[
          words(x.metric),x.earlier_count,x.later_count,exactRatio(x.share_change),exactRatio(x.per_minute_change)])),
        table(['Expected reported spec only','Earlier count','Later count','Share change'],r.expected_spec_metrics.map(x=>[
          words(x.metric),x.earlier_count,x.later_count,exactRatio(x.share_change)])),
        node('p','Reported attached design changed: '+(r.attached_design_changed?'Yes':'No')+'.'));
    }
    filter.onchange=()=>{page=0;draw();};prev.onclick=()=>{page--;draw();};next.onclick=()=>{page++;draw();};selected.onchange=drawDetails;
    resultHost.replaceChildren(node('p','Comparison SHA-256: '+v.comparison_sha256+'. Retain independently.'),
      node('p','Earlier/later window minutes: '+v.earlier_window.duration_minutes+' / '+v.later_window.duration_minutes+
        '; gap '+v.gap_minutes+' minutes. Rates are descriptive, not quality or causal estimates.'),
      table(['Comparison state','Targets'],Object.entries(v.state_counts).map(([k,n])=>[words(k),n])),
      table(['Duplicate reported deployment references','Earlier target','Later target','Repeated run IDs','Repeated digests'],
        v.cross_window_duplicate_deployments.map(x=>[x.deployment_id,x.earlier_request_sha256,x.later_request_sha256,x.duplicate_run_id_count,x.duplicate_run_digest_count])),
      field('Filter comparison state',filter),prev,next,list,field('Inspect compared target metrics',selected),details);draw();
    mountImprovementContext(resultHost,v);
  }
  function mountImprovementContext(host,v){
    const group=box('Prepare selected findings for external AI improvement review'),
      pick=select([['','Select exact target finding'],...v.rows.map(r=>[r.request_sha256,r.project_id+' / '+r.skill_name+' / '+r.target_id+' · '+words(r.state)])]),
      focus=select(C.REVIEW_FOCUS.map(k=>[k,words(k)])),rowPin=input('','Independent finding selection review SHA-256',64),
      rowConsent=check(),add=button('Retain selected improvement finding'),removePick=select([]),remove=button('Remove selected improvement finding'),
      selectedHost=node('div'),reviewer=input('','Opaque improvement reviewer label',96),reviewPin=input('','Independent improvement context review SHA-256',64),
      at=node('input'),confirm=check(),create=button('Freeze selected runtime improvement context'),
      save=button('Download selected external AI improvement context'),msg=status('Select only findings relevant to the next independent review.');
    at.type='datetime-local';at.step='60';setMinute(at,v.declared_review_minute);
    const chosen=new Map();let value=null,version=0,working=false,joint=null;
    const validHere=()=>valid()&&result===v&&group.isConnected&&!currentLate().busy;
    function sync(){
      const ready=validHere()&&!working;
      add.disabled=!ready||!pick.value||chosen.has(pick.value)||chosen.size>=C.MAX_FEEDBACK_TARGETS||!hex(rowPin.value.trim())||!rowConsent.checked;
      remove.disabled=!ready||!chosen.has(removePick.value);
      create.disabled=!ready||chosen.size===0||!reviewer.value.trim()||!hex(reviewPin.value.trim())||!at.value||!confirm.checked;
      save.disabled=!ready||!value;joint?.refresh();
    }
    function edit(){version++;value=null;joint?.clear();joint=null;confirm.checked=false;sync();}
    function drawSelection(){
      options(removePick,[['','Select finding to remove'],...[...chosen.values()].map(s=>[s.request_sha256,s.request_sha256])]);
      selectedHost.replaceChildren(node('p',chosen.size+' / '+v.selected_target_count+' targets selected; all unselected results omitted.'),
        table(['Selected exact target','Review focus','Selection review pin'],[...chosen.values()].map(s=>[
          v.rows.find(r=>r.request_sha256===s.request_sha256).target_id,words(s.focus),s.selection_review_sha256])));
      sync();
    }
    pick.onchange=focus.onchange=rowPin.oninput=()=>{rowConsent.checked=false;sync();};
    rowConsent.onchange=removePick.onchange=confirm.onchange=sync;
    reviewer.oninput=reviewPin.oninput=at.oninput=edit;
    add.onclick=()=>{
      if(add.disabled)return;
      chosen.set(pick.value,{request_sha256:pick.value,focus:focus.value,selection_review_sha256:rowPin.value.trim()});
      rowConsent.checked=false;edit();drawSelection();
    };
    remove.onclick=()=>{if(!remove.disabled){chosen.delete(removePick.value);edit();drawSelection();}};
    function originals(){
      const c=currentLate();return {early:earlier,earlyPin:earlierPin,earlySnapshots:[...snapshots.values()],
        late:c.mapping,latePin:c.mapping.mapping_sha256,lateSnapshots:c.retained};
    }
    create.onclick=async()=>{
      if(create.disabled)return;
      const t=version,original=originals();working=true;value=null;joint?.clear();joint=null;sync();
      try{
        const out=await C.makeRuntimeImprovementContext(original,v,v.comparison_sha256,
          {reviewer_id:reviewer.value.trim(),review_record_sha256:reviewPin.value.trim(),declared_review_minute:minute(at.value),
            selections:[...chosen.values()]},true);
        if(!validHere()||version!==t||!confirm.checked)return;
        value=out;msg.textContent='Selected improvement context SHA-256: '+out.feedback_sha256+'. Keep its independent pin and inspect before authorized sharing.';
        joint=mountJointImprovement(group,{basis:original,comparison:v,runtime:out,download,isCurrent:()=>validHere()&&value===out});
      }catch(_){if(validHere()&&version===t)msg.textContent='Improvement context refused; recheck exact comparison, selected findings and review records.';}
      finally{working=false;confirm.checked=false;sync();}
    };
    save.onclick=()=>{if(!save.disabled&&validHere())downloadJson(download,'owg-company-runtime-improvement-context.json',value);};
    const restore=pinnedFile('Revalidate selected external AI improvement context',{
      verify:async(out,h)=>{
        need(validHere(),'Original comparison changed.');const t=version;
        await C.verifyRuntimeImprovementContext(out,h,originals(),v,v.comparison_sha256);
        need(validHere()&&t===version,'Selected comparison changed.');
      },
      onLoad:out=>{if(validHere())msg.textContent='Original selected improvement context matches: '+out.feedback_sha256;},
      onInvalidate:()=>{}
    });
    group.append(node('p','Keep the original human-work evidence and reviewed proposal separately. This minimized context is not new event evidence or an instruction to deploy.'),
      field('Select exact improvement target',pick),field('Reviewed investigation focus',focus),field('Independent finding selection review SHA-256',rowPin),
      field('I explicitly select this finding for external AI interpretation.',rowConsent),add,selectedHost,
      field('Selected finding to remove',removePick),remove,field('Opaque improvement reviewer label',reviewer),
      field('Independent improvement context review SHA-256',reviewPin),field('Declared improvement review UTC minute',at),
      field('I explicitly prepare this minimized context; sharing and workflow changes are separate.',confirm),create,msg,save,restore.host);
    host.append(group);feedbackRefresh=sync;drawSelection();
  }
  compute.onclick=async()=>{
    if(compute.disabled)return;
    const c=currentLate(),a=earlier,h=earlierPin,t=revision;busy=true;result=null;feedbackRefresh=null;resultHost.replaceChildren();refresh();
    try{
      const v=await C.makeRuntimeComparison(a,h,[...snapshots.values()],c.mapping,c.mapping.mapping_sha256,c.retained,
        {reviewer_id:reviewer.value.trim(),review_record_sha256:reviewPin.value.trim(),declared_review_minute:minute(at.value)},true);
      if(!valid()||t!==revision||!confirm.checked||c.retained.map(x=>x.snapshot_sha256).sort().join('|')!==currentLate().retained.map(x=>x.snapshot_sha256).sort().join('|'))return;
      result=v;drawResult(v);msg.textContent='Exact retained window comparison prepared.';
    }catch(_){if(valid()&&t===revision)msg.textContent='Comparison refused. Check original fleet lineage, ordered disjoint windows, snapshot pins and declared review minute.';}
    finally{busy=false;confirm.checked=false;refresh();}
  };
  save.onclick=()=>{if(!save.disabled&&valid())downloadJson(download,'owg-company-runtime-window-comparison.json',result);};
  const restoreReport=pinnedFile('Revalidate earlier minimized runtime window comparison',{
    verify:async(v,h)=>{
      const c=currentLate(),t=revision;need(earlier&&c.mapping&&!c.busy,'Load original comparison basis.');
      await C.verifyRuntimeComparison(v,h,earlier,earlierPin,[...snapshots.values()],c.mapping,c.mapping.mapping_sha256,c.retained);
      need(valid()&&t===revision,'Comparison basis changed.');
    },
    onLoad:v=>{if(valid())msg.textContent='Original comparison matches exact selected populations: '+v.comparison_sha256;},
    onInvalidate:()=>{}
  });
  root.append(laterHost,mappingFile.host,earlierHost,snapshotFile.host,field('I explicitly retain this original earlier runtime snapshot.',retainConsent),retain,
    snapshotsHost,field('Selected earlier snapshot to remove',removePick),field('I explicitly remove this draft snapshot and retain the original separately.',removeConsent),remove,
    field('Opaque comparison reviewer label',reviewer),field('Independent comparison review SHA-256',reviewPin),field('Declared comparison UTC minute',at),
    field('I explicitly compare the complete selected target denominator, not verified business outcomes.',confirm),compute,msg,resultHost,save,restoreReport.host,
    field('I exported any needed artifacts and explicitly clear earlier comparison evidence.',clearConsent),clear);
  host.append(root);refresh();return {refresh,clear(){disposed=true;revision++;snapshots.clear();earlier=null;result=null;root.replaceChildren();}};
}
