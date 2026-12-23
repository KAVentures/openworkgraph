import {test} from 'node:test';
import assert from 'node:assert/strict';
import {webcrypto} from 'node:crypto';
import * as S from '../../dashboard/implementation_delivery_study.js';
import * as Z from '../../dashboard/implementation_delivery_skill_zip.js';
import * as L from '../../dashboard/implementation_delivery_skill_library.js';
import * as B from '../../dashboard/implementation_delivery_skill_bundle.js';
import * as F from '../../dashboard/implementation_delivery_skill_fleet.js';
if(!globalThis.crypto?.subtle)Object.defineProperty(globalThis,'crypto',{value:webcrypto,configurable:true});

export function inventoryCases({S,Z,L,B,F,assert,measure}){
  const p=n=>n.repeat(64),clone=o=>JSON.parse(S.canonical(o)),enc=new TextEncoder();
  async function entry(name){
    const manual='# '+name+' — shadow evaluation only\n\nDraft only. Ä 😀\n',
      skill='---\nname: '+name+'\ndescription: "Reviewed shadow"\ndisable-model-invocation: true\n---\n\n'+manual;
    const files={},members={};
    for(const [path,text] of [['CHATGPT_INSTRUCTIONS.md',manual],['claude/'+name+'/SKILL.md',skill]]){
      const raw=enc.encode(text);members[path]=raw;files[path]={sha256:await Z.hashBytes(raw),bytes:raw.length};
    }
    const manifest=await S.seal(Z.PACKAGE,{name,packet_sha256:p('1'),proposal_sha256:p('2'),structural_review_sha256:p('3'),
      draft_sha256:p('4'),review_note_sha256:p('5'),selected_option_index:0,selected_environment:'local_model',files,mode:'shadow_only',
      semantic_correctness_verified:false,deployment_verified:false,client_permissions_verified:false,execution_authorized:false},'package_sha256');
    members['manifest.json']=enc.encode(S.canonical(manifest));const bytes=Z.canonicalZip(members);
    return L.makeEntry(bytes,await Z.hashBytes(bytes),manifest.package_sha256,
      {family_id:name,version_label:'v1',owner_id:'private_owner',review_note:'PRIVATE library note'},true);
  }
  async function fixture(projectCount=6,packageCount=3,emptyLast=true){
    const packages=[];for(let i=0;i<packageCount;i++)packages.push(await entry('skill-'+i));
    const projects=Array.from({length:projectCount},(_,i)=>({project_id:'project_'+String(i).padStart(2,'0'),owner_id:'private_owner',
      client:i%2?'chatgpt':'claude_code',environment:'isolated_shadow',scope_note:'PRIVATE project note'}));
    const assignments=projects.flatMap((project,i)=>emptyLast&&i===projectCount-1?[]:packages.map(pkg=>({
      project_id:project.project_id,package_sha256:pkg.package_sha256,assigned_by:'private_reviewer',
      assignment_review_sha256:p('8'),purpose:'isolated_shadow'})));
    const inputs={packages,version_edges:[],projects,assignments};
    return {library:await L.makeLibrary(inputs,true),inputs,ids:projects.map(q=>q.project_id)};
  }
  async function individual(library,id){
    const project=library.projects.find(p=>p.project_id===id);
    if(!library.assignments.some(a=>a.project_id===id))return {project_id:id,client:project.client,bundle_sha256:null,handoff_sha256:null,intake_sha256:null,packages:[]};
    const b=await B.makeProjectBundle(library,library.library_sha256,id,true);
    const v=await B.inspectProjectBundle(b,b.bundle_sha256,b.handoff_sha256);
    return {project_id:id,client:project.client,bundle_sha256:b.bundle_sha256,handoff_sha256:b.handoff_sha256,
      intake_sha256:v.inspection.intake_sha256,packages:v.verified.map(({row,checked})=>{
        const m=checked.manifest.files['claude/'+row.skill_name+'/SKILL.md'];
        return {skill_name:row.skill_name,package_sha256:row.package_sha256,archive_file_sha256:row.archive_file_sha256,
          inspection_sha256:row.inspection_sha256,assignment_review_sha256:row.assignment_review_sha256,version_label:row.version_label,
          desired_skill_sha256:m.sha256,desired_skill_bytes:m.bytes};
      })};
  }
  const cases=[
    ['multi-project inventory equals independently rebuilt original bundles and receipts',async()=>{
      const f=await fixture(),rows=await B.makeProjectBundleInventory(f.library,f.library.library_sha256,f.ids.slice().reverse(),true);
      assert.equal(rows.length,f.ids.length);
      for(let i=0;i<rows.length;i++)assert.equal(S.canonical(rows[i]),S.canonical(await individual(f.library,f.ids[i])));
      const raw=S.canonical(rows);for(const secret of ['PRIVATE','private_owner','private_reviewer','rendered_files','manifest.json'])assert(!raw.includes(secret));
    }],
    ['empty selected projects remain visible without fabricated bundle',async()=>{
      const f=await fixture(2,2),rows=await B.makeProjectBundleInventory(f.library,f.library.library_sha256,[f.ids[1]],true);
      assert.equal(rows[0].packages.length,0);assert.equal(rows[0].bundle_sha256,null);assert.equal(rows[0].intake_sha256,null);
      await assert.rejects(()=>B.makeProjectBundle(f.library,f.library.library_sha256,f.ids[1],true));
    }],
    ['scope at maximum 50 projects and 300 assignments retains exact denominators',async()=>{
      const f=await fixture(50,6,false),scope=await F.freezeFleetScope(f.library,f.library.library_sha256,
        {scope_id:'scale_test',project_ids:f.ids,opened_minute:100,maximum_return_age_minutes:60,scope_review_sha256:p('9')},true);
      assert.equal(scope.project_count,50);assert.equal(scope.assignment_count,300);
      for(const i of [0,24,49])assert.equal(S.canonical(scope.projects[i]),S.canonical(await individual(f.library,f.ids[i])));
      assert.equal(new Set(scope.projects.map(p=>p.bundle_sha256)).size,50);
    }],
    ['one verified archive fact per distinct library package, not per assignment',async()=>{
      const f=await fixture(8,3,false),result=await L.inspectProjectHandoffPopulation(f.library,f.library.library_sha256,f.ids,true);
      assert.equal(result.archiveFacts.size,3);assert.equal(result.projects.length,8);
      for(const p of f.library.packages){
        const facts=result.archiveFacts.get(p.package_sha256),checked=await L.inspectEntry(p);
        assert.equal(facts.archive_bytes,checked.bytes.length);
        assert.equal(facts.desired_skill_sha256,checked.manifest.files['claude/'+p.skill_name+'/SKILL.md'].sha256);
      }
    }],
    ['inventory refuses invalid pins, duplicate and unknown projects and forged archive bytes',async()=>{
      const f=await fixture();
      await assert.rejects(()=>B.makeProjectBundleInventory(f.library,p('0'),f.ids,true));
      await assert.rejects(()=>B.makeProjectBundleInventory(f.library,f.library.library_sha256,[],true));
      await assert.rejects(()=>B.makeProjectBundleInventory(f.library,f.library.library_sha256,[f.ids[0],f.ids[0]],true));
      await assert.rejects(()=>B.makeProjectBundleInventory(f.library,f.library.library_sha256,['unknown'],true));
      await assert.rejects(()=>B.makeProjectBundleInventory(f.library,f.library.library_sha256,f.ids,false));
      const forged=clone(f.library);forged.packages[0].material.rendered_files['CHATGPT_INSTRUCTIONS.md']+='changed';
      const body=Object.fromEntries(Object.entries(forged).filter(([k])=>k!=='library_sha256'));
      forged.library_sha256=await S.digest(body);
      await assert.rejects(()=>B.makeProjectBundleInventory(forged,forged.library_sha256,f.ids,true));
    }],
    ['verification snapshots the caller document before asynchronous validation',async()=>{
      const f=await fixture(),original=clone(f.library),changed=await L.editMetadata(f.library,f.library.library_sha256,f.library.packages[0].package_sha256,
        {...f.library.packages[0].metadata,review_note:'different retained note'},true);
      const mutable=clone(original),pending=L.inspectLibrary(mutable,original.library_sha256);
      Object.assign(mutable,clone(changed));
      const verified=await pending;assert.equal(verified.library_sha256,original.library_sha256);
      assert.equal(S.canonical(verified),S.canonical(original));
      const ids=f.ids.slice(),task=B.makeProjectBundleInventory(original,original.library_sha256,ids,true);
      ids.splice(0,ids.length,'unknown');assert.equal((await task).length,f.ids.length);
    }],
    ['library construction and bundle inspection isolate asynchronous input mutation',async()=>{
      const f=await fixture(),inputs=clone(f.inputs),pending=L.makeLibrary(inputs,true);
      inputs.projects[0].scope_note='changed after start';inputs.packages.length=0;
      assert.equal((await pending).library_sha256,f.library.library_sha256);
      const bundle=await B.makeProjectBundle(f.library,f.library.library_sha256,f.ids[0],true),mutable=clone(bundle);
      const inspect=B.inspectProjectBundle(mutable,bundle.bundle_sha256,bundle.handoff_sha256);
      mutable.materials.length=0;
      assert.equal((await inspect).verified.length,bundle.materials.length);
    }],
    ['bounded inventory reduces repeated hash operations without changing output',async()=>{
      const f=await fixture(12,4,false);
      if(!measure)return;
      const optimized=await measure(()=>B.makeProjectBundleInventory(f.library,f.library.library_sha256,f.ids,true));
      const baseline=await measure(async()=>{const out=[];for(const id of f.ids)out.push(await individual(f.library,id));return out;});
      assert.equal(S.canonical(optimized.result),S.canonical(baseline.result));assert(optimized.calls<baseline.calls/2);
    }]
  ];
  return cases;
}
for(const [name,fn] of inventoryCases({S,Z,L,B,F,assert}))test(name,fn);
