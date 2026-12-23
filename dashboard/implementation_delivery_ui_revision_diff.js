/* Review exact proposal rows and record human dispositions, with no semantic
 * inference, automatic approval or provider calls. All controls local.
 */
import * as D from './implementation_delivery_revision_diff.js';
import {canonical,requireValue as need} from './implementation_delivery_study.js';
import {node,box,button,field,select,input,check,status,table,pinnedFile,downloadJson,utcLabel} from './implementation_delivery_ui_common.js';
const hex=v=>/^[a-f0-9]{64}$/.test(v);
const words=v=>String(v??'Unknown').replaceAll('_',' ');
const PAGE=20;
function minute(v){
 need(/^\d{4}-\d\d-\d\dT\d\d:\d\d$/.test(v),'Exact UTC minute required.');
 const n=Date.parse(v+'Z');need(Number.isFinite(n)&&new Date(n).toISOString().slice(0,16)===v,'Invalid declared UTC minute.');
 return n/60000;
}
function options(n,items){
 const old=n.value;n.replaceChildren();
 for(const [k,v] of items){const o=node('option',v);o.value=k;n.append(o);}
 if(items.some(([k])=>k===old))n.value=old;
}
function showContent(v){
 if(v===null)return 'Not present';
 return typeof v==='string'?v:JSON.stringify(v,null,2);
}
function details(label,content){
 const x=node('details');x.append(node('summary',label),content);return x;
}
function paging(host,rows,render){
 let page=0,all=rows;
 const previous=button('Previous page'),next=button('Next page'),body=node('div'),count=node('p');
 function draw(){
  const pages=Math.max(1,Math.ceil(all.length/PAGE));page=Math.min(page,pages-1);
  previous.disabled=page===0;next.disabled=page>=pages-1;
  count.textContent=all.length+' matching rows; page '+(page+1)+' / '+pages+'.';
  body.replaceChildren(...render(all.slice(page*PAGE,(page+1)*PAGE)));
 }
 previous.onclick=()=>{page--;draw();};next.onclick=()=>{page++;draw();};
 host.append(count,previous,next,body);draw();
 return v=>{all=v;page=0;draw();};
}
export function mountRevisionDiff(host,{args,diff,download,isCurrent=()=>true,onDisposition=()=>{}}){
 const root=box('Detailed exact revision changes and human disposition'),
  msg=status('Review the exact changes; moved rows use exact content matching, not semantic similarity.'),
  sectionPick=select([['','All proposal sections'],...D.SECTIONS.map(x=>[x,words(x)])]),
  kindPick=select([['changed','Changed occurrences only'],['','All occurrences'],...D.KINDS.map(x=>[x,words(x)])],'changed'),
  rowHost=node('div'),citationHost=node('div'),citationPick=select([['changed','Changed citation positions or counts'],['','All cited events'],
   ['newly_cited','Newly cited'],['no_longer_cited','No longer cited'],['retained_citation','Retained citation']],'changed'),
  saveDiff=button('Download detailed exact revision diff'),
  reviewer=input('','Opaque revision disposition reviewer label',96),reviewPin=input('','Independent overall disposition SHA-256',64),
  at=node('input'),confirm=check(),make=button('Record explicit human revision disposition'),save=button('Download human revision disposition'),
  resultHost=node('div'),areaHost=node('div'),removalHost=node('div');
 at.type='datetime-local';at.step='60';at.value=new Date(args[4].declared_review_minute*60000).toISOString().slice(0,16);
 let disposed=false,busy=false,revision=0,value=null;
 const valid=()=>!disposed&&root.isConnected&&isCurrent();
 const inv=D.reviewInventory(diff),candidates=D.candidateRowInventory(diff);
 const areaControls=new Map(),removalControls=new Map();
 function invalidate(){
  revision++;value=null;confirm.checked=false;resultHost.replaceChildren();onDisposition(null);
 }
 function edited(){invalidate();refresh();}
 function refresh(){
  const ready=valid()&&!busy;
  saveDiff.disabled=!ready;
  for(const a of areaControls.values()){a.disposition.disabled=a.pin.disabled=!ready;}
  for(const r of removalControls.values()){
   r.disposition.disabled=r.pin.disabled=!ready;
   r.candidate.disabled=!ready||r.disposition.value!=='addressed_in_candidate';
  }
  make.disabled=!ready||!reviewer.value.trim()||!hex(reviewPin.value.trim())||!at.value||!confirm.checked||
   [...areaControls.values()].some(x=>!x.disposition.value||!hex(x.pin.value.trim()))||
   [...removalControls.values()].some(x=>!x.disposition.value||!hex(x.pin.value.trim())||
    (x.disposition.value==='addressed_in_candidate'&&!x.candidate.value));
  save.disabled=!ready||!value;
 }
 const rows=diff.sections.flatMap(s=>s.rows);
 const setRows=paging(rowHost,rows.filter(r=>r.kind!=='unchanged'),page=>page.map(r=>{
  const x=box(words(r.section)+' · '+words(r.kind)+' · original '+(r.before_index===null?'—':r.before_index+1)+' / candidate '+(r.after_index===null?'—':r.after_index+1));
  const before=node('pre',showContent(r.before)),after=node('pre',showContent(r.after));
  for(const n of [before,after]){n.style.whiteSpace='pre-wrap';n.style.overflowWrap='anywhere';}
  x.append(node('p','Exact occurrence digest: '+r.finding_sha256),details('Original row',before),details('Candidate row',after));
  if(r.citation_counts.length)x.append(table(['Exact event citation','Original count','Candidate count'],
   r.citation_counts.map(c=>[c.value,c.before_count,c.after_count])));
  if(r.tool_counts.length)x.append(table(['Exact requested tool label','Original count','Candidate count'],
   r.tool_counts.map(c=>[c.value,c.before_count,c.after_count])));
  if(r.requires_removed_requirement_disposition)x.append(node('p','This removed occurrence requires a separate reviewed disposition below.'));
  return x;
 }));
 function filterRows(){
  setRows(rows.filter(r=>(!sectionPick.value||r.section===sectionPick.value)&&(!kindPick.value||
   (kindPick.value==='changed'?r.kind!=='unchanged':r.kind===kindPick.value))));
 }
 sectionPick.onchange=kindPick.onchange=filterRows;
 const setCitations=paging(citationHost,[],page=>[table(['Exact event reference','State','Original occurrences','Candidate occurrences',
  'Original row positions','Candidate row positions'],page.map(r=>[
   r.ref,words(r.state),r.before_occurrence_count,r.after_occurrence_count,
   r.before_positions.map(p=>words(p.section)+' '+(p.row_index+1)).join('; '),
   r.after_positions.map(p=>words(p.section)+' '+(p.row_index+1)).join('; ')
 ]))]);
 function filterCitations(){
  setCitations(diff.citation_rows.filter(r=>!citationPick.value||
   (citationPick.value==='changed'?r.state!=='retained_citation'||r.changed_occurrence_count!==0||
    canonical(r.before_positions)!==canonical(r.after_positions):r.state===citationPick.value)));
 }
 citationPick.onchange=filterCitations;filterCitations();
 for(const area of inv.areas){
  const item=box(words(area)),disposition=select([['','Select reviewed disposition'],...D.DISPOSITIONS.map(k=>[k,words(k)])]),
   pin=input('','Independent change area review SHA-256',64);
  areaControls.set(area,{disposition,pin});
  disposition.onchange=pin.oninput=edited;
  const count=diff.area_rows.find(r=>r.area===area);
  item.append(node('p',count.changed_occurrences+' changed occurrences or citation positions. Review actual content and applicable current policy.'),
   field('Reviewed change area disposition',disposition),field('Independent change area review SHA-256',pin));
  areaHost.append(item);
 }
 const candidateOptions=[['','Select exact candidate row reviewed as addressing removal'],...candidates.map(r=>[
  r.section+'|'+r.row_index,words(r.section)+' '+(r.row_index+1)+' · '+(typeof r.content==='string'?r.content:r.content.text??r.content.description??'').slice(0,100)
 ])];
 for(const row of inv.removals){
  const item=box('Removed '+words(row.section)+' occurrence '+(row.original_index+1)),
   disposition=select([['','Select reviewed disposition'],...D.REMOVAL_DISPOSITIONS.map(k=>[k,words(k)])]),
   pin=input('','Independent removed requirement review SHA-256',64),candidate=select(candidateOptions),preview=node('pre');
  preview.style.whiteSpace='pre-wrap';preview.style.overflowWrap='anywhere';
  removalControls.set(row.finding_sha256,{disposition,pin,candidate});
  disposition.onchange=()=>{if(disposition.value!=='addressed_in_candidate'){candidate.value='';preview.textContent='';}edited();};
  pin.oninput=edited;
  candidate.onchange=()=>{
   const r=candidates.find(x=>x.section+'|'+x.row_index===candidate.value);
   preview.textContent=r?showContent(r.content):'';edited();
  };
  item.append(node('p',row.text),node('p','Exact removed occurrence digest: '+row.finding_sha256),
   field('Reviewed removed requirement disposition',disposition),field('Exact candidate row reviewed as addressing removal',candidate),preview,
   field('Independent removed requirement review SHA-256',pin));
  removalHost.append(item);
 }
 function declaration(){
  return {reviewer_id:reviewer.value.trim(),review_record_sha256:reviewPin.value.trim(),declared_review_minute:minute(at.value),
   area_dispositions:[...areaControls].map(([area,x])=>({area,disposition:x.disposition.value,review_record_sha256:x.pin.value.trim()})),
   removal_dispositions:[...removalControls].map(([finding_sha256,x])=>{
    const row=x.disposition.value==='addressed_in_candidate'?candidates.find(r=>r.section+'|'+r.row_index===x.candidate.value):null;
    return {finding_sha256,disposition:x.disposition.value,review_record_sha256:x.pin.value.trim(),
     candidate_section:row?.section??null,candidate_row_index:row?.row_index??null};
   })};
 }
 function drawResult(v){
  resultHost.replaceChildren(node('p','Human revision disposition SHA-256: '+v.disposition_sha256+'. Retain independently.'),
   node('p',v.reviewed_for_ordinary_review_only?'Declared review dispositions permit selecting the candidate for fresh ordinary structural review only.':
    'One or more declared reviews require more evidence, policy review, revision or rejection. Candidate selection remains blocked here.'),
   table(['Changed area','Declared review disposition'],v.area_dispositions.map(r=>[words(r.area),words(r.disposition)])),
   table(['Removed occurrence','Declared review disposition','Exact reviewed candidate row digest'],
    v.removal_dispositions.map(r=>[r.original_section+' '+(r.original_row_index+1),words(r.disposition),r.candidate_row_sha256??'None'])),
   node('p','No semantic correctness, policy preservation or execution permission is established by these declarations.'));
 }
 reviewer.oninput=reviewPin.oninput=at.oninput=edited;confirm.onchange=refresh;
 make.onclick=async()=>{
  if(make.disabled)return;
  const rev=revision;busy=true;value=null;onDisposition(null);resultHost.replaceChildren();refresh();
  try{
   const v=await D.makeRevisionDisposition(diff,diff.diff_sha256,args,declaration(),true);
   if(!valid()||revision!==rev||!confirm.checked)return;
   value=v;drawResult(v);onDisposition(v);msg.textContent='Exact declared human disposition recorded locally.';
  }catch(_){if(valid()&&revision===rev)msg.textContent='Disposition refused. Review every exact changed area, removed occurrence and selected candidate row.';}
  finally{busy=false;confirm.checked=false;refresh();}
 };
 saveDiff.onclick=()=>{if(!saveDiff.disabled)downloadJson(download,'owg-detailed-operational-revision-diff.json',diff);};
 save.onclick=()=>{if(!save.disabled)downloadJson(download,'owg-operational-revision-human-disposition.json',value);};
 const restore=pinnedFile('Revalidate exact detailed revision disposition',{
  verify:async(v,h)=>{need(valid(),'Current candidate changed.');const rev=revision;await D.verifyRevisionDisposition(v,h,diff,diff.diff_sha256,args);
   need(valid()&&revision===rev,'Current revision disposition changed.');},
  onLoad:v=>{
   if(!valid())return;
   // Restoring exact review declarations never restores the final selection
   // checkbox, and the original ordinary proposal review remains necessary.
   reviewer.value=v.reviewer_id;reviewPin.value=v.review_record_sha256;at.value=new Date(v.declared_review_minute*60000).toISOString().slice(0,16);
   for(const a of v.area_dispositions){const x=areaControls.get(a.area);x.disposition.value=a.disposition;x.pin.value=a.review_record_sha256;}
   for(const a of v.removal_dispositions){const x=removalControls.get(a.finding_sha256);x.disposition.value=a.disposition;x.pin.value=a.review_record_sha256;
    x.candidate.value=a.candidate_section===null?'':a.candidate_section+'|'+a.candidate_row_index;}
   confirm.checked=false;value=v;drawResult(v);onDisposition(v);refresh();
   msg.textContent='Exact original disposition revalidated: '+v.disposition_sha256;
  },
  onInvalidate:()=>{}
 });
 root.append(node('p','Detailed diff SHA-256: '+diff.diff_sha256+'. This compares exact proposal content and scoped citations; it does not infer that a removal was resolved.'),
  table(['Proposal section','Original rows','Candidate rows','Unchanged','Moved','Removed','Added'],
   diff.sections.map(s=>[words(s.section),s.before_count,s.after_count,s.counts.unchanged,s.counts.moved,s.counts.removed,s.counts.added])),
  field('Filter proposal section',sectionPick),field('Filter exact occurrence changes',kindPick),rowHost,
  details('Exact event citation coverage changes',(()=>{const n=node('div');n.append(field('Filter citation changes',citationPick),citationHost);return n;})()),
  details('Requested tool and environment labels',(()=>{const n=node('div');n.append(table(['Tool label','Original occurrences','Candidate occurrences','State'],
   diff.tool_rows.map(r=>[r.tool,r.before_count,r.after_count,words(r.state)])),table(['Environment','Original occurrences','Candidate occurrences'],
   diff.environment_rows.map(r=>[r.environment,r.before_count,r.after_count])),node('p','Labels do not prove availability or permission.'));return n;})()),
  saveDiff,node('h4','Review changed areas'),areaHost,node('h4','Review removed requirements'),removalHost,
  field('Opaque revision disposition reviewer label',reviewer),field('Independent overall disposition SHA-256',reviewPin),field('Declared revision disposition UTC minute',at),
  field('I explicitly reviewed these exact changed areas and removed occurrences; ordinary review is not approval.',confirm),make,msg,resultHost,save,restore.host);
 host.append(root);refresh();return {refresh,clear(){disposed=true;revision++;value=null;onDisposition(null);root.remove();}};
}
