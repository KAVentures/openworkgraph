import {test} from 'node:test';
import assert from 'node:assert/strict';
import {webcrypto} from 'node:crypto';
import * as S from '../../dashboard/implementation_delivery_study.js';
import * as Z from '../../dashboard/implementation_delivery_skill_zip.js';
import * as L from '../../dashboard/implementation_delivery_skill_library.js';
if(!globalThis.crypto?.subtle)Object.defineProperty(globalThis,'crypto',{value:webcrypto,configurable:true});

export function libraryCases({S,Z,L,assert}){
  const p=n=>n.toString(16).repeat(64),clone=o=>JSON.parse(S.canonical(o)),enc=new TextEncoder();
  const pythonFixture={package:'a8df91ff9e2a53991b92d8b1d8ef33ede5aea9f091b82315b495eb7bc5f61573',
    archive:'f4a929e576156b13da309ef2ea1ae4995d3fb026525eba2a744272266d3577a7',
    manifest:'e2fd4246808b769b22fb745e7b8d31c60846752e57e202473a66e18dab1f2cf0',
    inspection:'77edf37ce6537d59983b3440d83d4fc169994025822c1a42cf14a943c3a07c70',bytes:1660};
  async function fixture({name='invoice-review',body='Draft only. Ä 😀\n',description='Reviewed shadow',draft=p(4),environment='local_model',proposal=p(2)}={}){
    const manual='# '+name+' — shadow evaluation only\n\n'+body,skill='---\nname: '+name+'\ndescription: '+JSON.stringify(description)+'\ndisable-model-invocation: true\n---\n\n'+manual;
    const paths={'CHATGPT_INSTRUCTIONS.md':enc.encode(manual),['claude/'+name+'/SKILL.md']:enc.encode(skill)},files={};
    for(const [path,raw] of Object.entries(paths))files[path]={sha256:await Z.hashBytes(raw),bytes:raw.length};
    const m={format:Z.PACKAGE,name,packet_sha256:p(1),proposal_sha256:proposal,structural_review_sha256:p(3),draft_sha256:draft,
      review_note_sha256:p(5),selected_option_index:0,selected_environment:environment,files,mode:'shadow_only',
      semantic_correctness_verified:false,deployment_verified:false,client_permissions_verified:false,execution_authorized:false};
    const manifest={...m,package_sha256:await S.digest(m)};
    paths['manifest.json']=enc.encode(S.canonical(manifest));
    const raw=Z.canonicalZip(paths),archivePin=await Z.hashBytes(raw),packagePin=manifest.package_sha256;
    return {raw,archivePin,packagePin,manifest,paths,manual,skill};
  }
  async function repin(doc,key,overrides){
    const body=Object.fromEntries(Object.entries(doc).filter(([k])=>k!==key)),value={...body,...overrides};
    return {...value,[key]:await S.digest(value)};
  }
  async function repack(f,change){
    const members=Object.fromEntries(Object.entries(f.paths).map(([k,v])=>[k,v.slice()]));
    const manifest=clone(f.manifest);
    await change(members,manifest);
    const body=Object.fromEntries(Object.entries(manifest).filter(([k])=>k!=='package_sha256'));
    manifest.package_sha256=await S.digest(body);
    members['manifest.json']=enc.encode(S.canonical(manifest));
    const raw=Z.canonicalZip(members);
    return {raw,archivePin:await Z.hashBytes(raw),packagePin:manifest.package_sha256};
  }
  const meta=(version='v1',family='invoice-review')=>({family_id:family,version_label:version,owner_id:'owner_a',review_note:'Private reviewed material'});
  const project=(id='project_a',client='claude_code')=>({project_id:id,owner_id:'owner_a',client,environment:'isolated_shadow',scope_note:'Synthetic isolated project'});
  const assignment=(pkg,id='project_a')=>({project_id:id,package_sha256:pkg,assigned_by:'reviewer_a',assignment_review_sha256:p(8),purpose:'isolated_shadow'});
  const edge=(a,b)=>({previous_package_sha256:a,following_package_sha256:b,reviewer_id:'reviewer_a',review_record_sha256:p(9)});
  async function library(){
    const a=await fixture(),b=await fixture({body:'Draft only. Ä 😀\nEscalate missing approval.\n',draft:p(6),environment:'cloud_model'});
    let lib=await L.emptyLibrary();
    lib=await L.addPackage(lib,lib.library_sha256,a.raw,a.archivePin,a.packagePin,meta(),true);
    lib=await L.addPackage(lib,lib.library_sha256,b.raw,b.archivePin,b.packagePin,meta('v2'),true);
    return {lib,a,b};
  }
  const cases=[
    ['byte-for-byte independent Python ZIP and inspection digest compatibility',async()=>{
      const f=await fixture(),r=await Z.inspectArchive(f.raw,f.archivePin,f.packagePin);
      assert.equal(f.packagePin,pythonFixture.package);assert.equal(f.archivePin,pythonFixture.archive);
      assert.equal(f.raw.length,pythonFixture.bytes);assert.equal(r.member_pins['manifest.json'].sha256,pythonFixture.manifest);
      assert.equal(r.inspection.inspection_sha256,pythonFixture.inspection);
      assert.equal(r.description,'Reviewed shadow');assert.equal(r.inspection.installation_performed,false);
      assert.equal(r.inspection.execution_authorized,false);
    }],
    ['standard CRC32 vector and exact central metadata reconstruction',async()=>{
      assert.equal(Z.crc32(enc.encode('123456789')),0xcbf43926);
      const f=await fixture(),members=Z.decodeCanonicalZip(f.raw);
      assert.equal(Object.keys(members).length,3);assert(Z.sameBytes(Z.canonicalZip(members),f.raw));
      assert.equal(await Z.hashBytes(members['manifest.json']),pythonFixture.manifest);
    }],
    ['wrong original archive or package pins are refused',async()=>{
      const f=await fixture();
      await assert.rejects(()=>Z.inspectArchive(f.raw,p(0),f.packagePin));
      await assert.rejects(()=>Z.inspectArchive(f.raw,f.archivePin,p(0)));
      const r=await Z.inspectArchive(f.raw,f.archivePin,f.packagePin);
      await assert.rejects(()=>Z.verifyArchiveInspection(r.inspection,p(0),f.raw,f.archivePin,f.packagePin));
    }],
    ['ZIP truncation, appended bytes and changed central metadata refused even with new byte pin',async()=>{
      const f=await fixture();
      const appended=new Uint8Array(f.raw.length+1);appended.set(f.raw);
      for(const raw of [f.raw.slice(0,-1),appended,(()=>{const a=f.raw.slice();a[a.length-3]^=1;return a;})()]){
        await assert.rejects(async()=>Z.inspectArchive(raw,await Z.hashBytes(raw),f.packagePin));
      }
    }],
    ['stored member corruption, compression, flags, size and path substitution refused',async()=>{
      const f=await fixture();
      for(const [offset,value] of [[6,8],[8,8],[18,0],[22,0],[28,1],[30,46],[60,255]]){
        const raw=f.raw.slice();raw[offset]=value;
        await assert.rejects(async()=>Z.inspectArchive(raw,await Z.hashBytes(raw),f.packagePin));
      }
      assert.throws(()=>Z.canonicalZip({...f.paths,'../escape':enc.encode('x')}));
      assert.throws(()=>Z.canonicalZip({'manifest.json':f.paths['manifest.json'],'CHATGPT_INSTRUCTIONS.md':f.paths['CHATGPT_INSTRUCTIONS.md'],'claude/../SKILL.md':enc.encode('bad')}));
    }],
    ['repinned changed manifest authority, member bytes and duplicate JSON refuse',async()=>{
      const f=await fixture();
      const a=await repack(f,(_,m)=>{m.execution_authorized=true;});
      await assert.rejects(()=>Z.inspectArchive(a.raw,a.archivePin,a.packagePin));
      const b=await repack(f,(members)=>{members['CHATGPT_INSTRUCTIONS.md']=enc.encode('changed');});
      await assert.rejects(()=>Z.inspectArchive(b.raw,b.archivePin,b.packagePin));
      const raw=Z.canonicalZip({...f.paths,'manifest.json':enc.encode('{"name":"invoice-review","name":"invoice-review"}')});
      await assert.rejects(async()=>Z.inspectArchive(raw,await Z.hashBytes(raw),f.packagePin));
    }],
    ['repinned divergent reviewed instruction or unsafe header and shell insertion refuse',async()=>{
      const f=await fixture(),path='claude/invoice-review/SKILL.md';
      const changed=await repack(f,async(members,m)=>{
        members[path]=enc.encode(f.skill.replace('Draft only.','Do something else.'));
        m.files[path]={sha256:await Z.hashBytes(members[path]),bytes:members[path].length};
      });
      await assert.rejects(()=>Z.inspectArchive(changed.raw,changed.archivePin,changed.packagePin));
      const bad=await repack(f,async(members,m)=>{
        members[path]=enc.encode(f.skill.replace('disable-model-invocation: true','allowed-tools: Bash'));
        m.files[path]={sha256:await Z.hashBytes(members[path]),bytes:members[path].length};
      });
      await assert.rejects(()=>Z.inspectArchive(bad.raw,bad.archivePin,bad.packagePin));
      const shell=await fixture({body:'Draft only.\n!'+String.fromCharCode(96)+'echo example'+String.fromCharCode(96)+'\n'});
      await assert.rejects(()=>Z.inspectArchive(shell.raw,shell.archivePin,shell.packagePin));
    }],
    ['restore archive exact original bytes, Unicode and canonical manifest',async()=>{
      const f=await fixture(),checked=await Z.inspectArchive(f.raw,f.archivePin,f.packagePin);
      const restored=await Z.restoreArchive({manifest:checked.manifest,rendered_files:checked.rendered_files},f.archivePin,f.packagePin);
      assert(Z.sameBytes(restored.bytes,f.raw));assert.equal(restored.rendered_files['CHATGPT_INSTRUCTIONS.md'],f.manual);
      await Z.verifyArchiveInspection(checked.inspection,checked.inspection.inspection_sha256,f.raw,f.archivePin,f.packagePin);
      const altered=clone(checked.rendered_files);altered['CHATGPT_INSTRUCTIONS.md']+=' ';
      await assert.rejects(()=>Z.restoreArchive({manifest:checked.manifest,rendered_files:altered},f.archivePin,f.packagePin));
    }],
    ['archive file reader rejects oversized and changed file inventory',async()=>{
      const f=await fixture();
      const raw=await Z.readArchiveFile({size:f.raw.length,arrayBuffer:async()=>f.raw.slice().buffer});
      assert(Z.sameBytes(raw,f.raw));
      await assert.rejects(()=>Z.readArchiveFile({size:Z.MAX_ARCHIVE_BYTES+1,arrayBuffer:async()=>f.raw.buffer}));
      await assert.rejects(()=>Z.readArchiveFile({size:f.raw.length+1,arrayBuffer:async()=>f.raw.slice().buffer}));
    }],
    ['empty library, explicit retention and exact immutable export',async()=>{
      const f=await fixture(),empty=await L.emptyLibrary();
      assert.equal(empty.packages.length,0);assert.equal(empty.approval_restored,false);
      await assert.rejects(()=>L.addPackage(empty,empty.library_sha256,f.raw,f.archivePin,f.packagePin,meta(),false));
      const lib=await L.addPackage(empty,empty.library_sha256,f.raw,f.archivePin,f.packagePin,meta(),true);
      assert.equal(empty.packages.length,0);assert.equal(lib.packages.length,1);
      const exported=await L.exportPackage(lib,lib.library_sha256,f.packagePin,true);
      assert(Z.sameBytes(exported.bytes,f.raw));assert.equal(exported.manifest.package_sha256,f.packagePin);
      await assert.rejects(()=>L.exportPackage(lib,lib.library_sha256,f.packagePin,false));
    }],
    ['library checkpoint recomputes exact archive and canonical package ordering',async()=>{
      const {lib}=await library();
      const rebuilt=await L.makeLibrary({packages:lib.packages.slice().reverse(),version_edges:[],projects:[],assignments:[]},true);
      assert.equal(rebuilt.library_sha256,lib.library_sha256);
      const restored=await L.inspectLibrary(lib,lib.library_sha256);
      assert.equal(restored.library_sha256,lib.library_sha256);
      await assert.rejects(()=>L.inspectLibrary(lib,p(0)));
      const forged=await repin(lib,'library_sha256',{approval_restored:true});
      await assert.rejects(()=>L.inspectLibrary(forged,forged.library_sha256));
      const packages=clone(lib.packages);packages[0].material.rendered_files['CHATGPT_INSTRUCTIONS.md']+='changed';
      const tampered=await repin(lib,'library_sha256',{packages});
      await assert.rejects(()=>L.inspectLibrary(tampered,tampered.library_sha256));
    }],
    ['duplicate package pins, version labels and cross-name family membership refuse',async()=>{
      const {lib,a}=await library();
      await assert.rejects(()=>L.addPackage(lib,lib.library_sha256,a.raw,a.archivePin,a.packagePin,meta('v3'),true));
      const c=await fixture({body:'Another reviewed version.\n',draft:p(7)});
      await assert.rejects(()=>L.addPackage(lib,lib.library_sha256,c.raw,c.archivePin,c.packagePin,meta('v2'),true));
      const d=await fixture({name:'other-skill'});
      await assert.rejects(()=>L.addPackage(lib,lib.library_sha256,d.raw,d.archivePin,d.packagePin,meta('v3'),true));
    }],
    ['metadata edit changes library pin but not archive; wrong current pin refuses',async()=>{
      const {lib,a}=await library(),next=await L.editMetadata(lib,lib.library_sha256,a.packagePin,meta('release-a'),true);
      assert(next.library_sha256!==lib.library_sha256);const exported=await L.exportPackage(next,next.library_sha256,a.packagePin,true);
      assert(Z.sameBytes(exported.bytes,a.raw));
      await assert.rejects(()=>L.editMetadata(next,lib.library_sha256,a.packagePin,meta('release-b'),true));
    }],
    ['explicit version relationships, cycle refusal and deletion protection',async()=>{
      const {lib,a,b}=await library(),next=await L.addVersionEdge(lib,lib.library_sha256,edge(a.packagePin,b.packagePin),true);
      assert.equal(next.version_edges.length,1);
      await assert.rejects(()=>L.addVersionEdge(next,next.library_sha256,edge(b.packagePin,a.packagePin),true));
      await assert.rejects(()=>L.addVersionEdge(next,next.library_sha256,edge(a.packagePin,b.packagePin),true));
      await assert.rejects(()=>L.removePackage(next,next.library_sha256,a.packagePin,true));
      await assert.rejects(()=>L.editMetadata(next,next.library_sha256,a.packagePin,meta('v1','other-family'),true));
      const without=await L.removeVersionEdge(next,next.library_sha256,a.packagePin,b.packagePin,true);
      const removed=await L.removePackage(without,without.library_sha256,a.packagePin,true);
      assert.equal(removed.packages.length,1);
    }],
    ['branching declared lineage is not a single inferred latest release',async()=>{
      const {lib,a,b}=await library(),c=await fixture({body:'Alternate version.\n',draft:p(7)});
      let next=await L.addPackage(lib,lib.library_sha256,c.raw,c.archivePin,c.packagePin,meta('alternative'),true);
      next=await L.addVersionEdge(next,next.library_sha256,edge(a.packagePin,b.packagePin),true);
      next=await L.addVersionEdge(next,next.library_sha256,edge(a.packagePin,c.packagePin),true);
      const r=await L.libraryOverview(next,next.library_sha256);
      assert.equal(r.families[0].declared_heads.length,2);
      assert(r.families[0].declared_heads.includes(b.packagePin));assert(r.families[0].declared_heads.includes(c.packagePin));
      assert.equal(r.actual_installation_inventory_verified,false);
    }],
    ['exact line comparison preserves newline and detects additions and removals',async()=>{
      const d=L.lineComparison('a\nb\nc\n','a\nreplacement\nc\nextra\n');
      assert.equal(d.added_lines,2);assert.equal(d.removed_lines,1);assert.equal(d.changes.length,2);
      assert.equal(d.changes[0].previous[0],'b\n');assert.equal(d.changes[0].following[0],'replacement\n');
      assert.equal(L.lineComparison('last\n','last').removed_lines,1);
      assert.equal(L.lineComparison('same\n','same\n').changes.length,0);
    }],
    ['oversized exact line diff explicitly unavailable rather than approximate',async()=>{
      const a=Array.from({length:600},(_,i)=>'old '+i+'\n').join(''),b=Array.from({length:600},(_,i)=>'new '+i+'\n').join('');
      const d=L.lineComparison(a,b);assert.equal(d.available,false);assert.equal(d.added_lines,null);assert.equal(d.removed_lines,null);
    }],
    ['version comparison binds exact originals and changed manifest fields',async()=>{
      const {lib,a,b}=await library(),next=await L.addVersionEdge(lib,lib.library_sha256,edge(a.packagePin,b.packagePin),true);
      const c=await L.compareVersions(next,next.library_sha256,a.packagePin,b.packagePin);
      assert.equal(c.report.manual.added_lines,1);assert.equal(c.report.manual.removed_lines,0);
      assert(c.report.changed_manifest_fields.some(r=>r.field==='selected_environment'));
      assert.equal(c.report.policy_preservation_verified,false);assert.equal(c.report.declared_relationship.review_record_sha256,p(9));
      const same=await L.verifyComparison(c.report,c.report.comparison_sha256,next,next.library_sha256);
      assert.equal(same.report.comparison_sha256,c.report.comparison_sha256);
      await assert.rejects(()=>L.compareVersions(next,next.library_sha256,a.packagePin,a.packagePin));
      const forged=await repin(c.report,'comparison_sha256',{policy_preservation_verified:true});
      await assert.rejects(()=>L.verifyComparison(forged,forged.comparison_sha256,next,next.library_sha256));
    }],
    ['declared projects and exact selection cannot silently replace old version',async()=>{
      const {lib,a,b}=await library();
      let next=await L.saveProject(lib,lib.library_sha256,project(),true);
      next=await L.selectPackage(next,next.library_sha256,assignment(a.packagePin),null,true);
      await assert.rejects(()=>L.selectPackage(next,next.library_sha256,assignment(b.packagePin),null,true));
      await assert.rejects(()=>L.selectPackage(next,next.library_sha256,assignment(b.packagePin),p(0),true));
      await assert.rejects(()=>L.removeProject(next,next.library_sha256,'project_a',true));
      await assert.rejects(()=>L.removePackage(next,next.library_sha256,a.packagePin,true));
      await assert.rejects(()=>L.saveProject(next,next.library_sha256,project('project_a','chatgpt'),true));
      const replacement=await L.selectPackage(next,next.library_sha256,assignment(b.packagePin),a.packagePin,true);
      assert.equal(replacement.assignments.length,1);assert.equal(replacement.assignments[0].package_sha256,b.packagePin);
      assert.equal(next.assignments[0].package_sha256,a.packagePin);
      const cleared=await L.unselectPackage(replacement,replacement.library_sha256,'project_a',b.packagePin,true);
      assert.equal((await L.removeProject(cleared,cleared.library_sha256,'project_a',true)).projects.length,0);
    }],
    ['one native skill name per project even across declared families',async()=>{
      const {lib,a}=await library(),c=await fixture({body:'Different family.\n',draft:p(7)});
      let next=await L.addPackage(lib,lib.library_sha256,c.raw,c.archivePin,c.packagePin,meta('v1','other-family'),true);
      next=await L.saveProject(next,next.library_sha256,project(),true);
      next=await L.selectPackage(next,next.library_sha256,assignment(a.packagePin),null,true);
      await assert.rejects(()=>L.selectPackage(next,next.library_sha256,assignment(c.packagePin),null,true));
      assert.equal(next.assignments.length,1);
    }],
    ['selected project handoff excludes private instruction contents and unrelated packages',async()=>{
      const {lib,a,b}=await library(),c=await fixture({name:'another-skill',body:'PRIVATE OTHER SKILL.\n'});
      let next=await L.addPackage(lib,lib.library_sha256,c.raw,c.archivePin,c.packagePin,meta('v1','another-skill'),true);
      next=await L.saveProject(next,next.library_sha256,project(),true);
      next=await L.saveProject(next,next.library_sha256,project('project_b','chatgpt'),true);
      next=await L.selectPackage(next,next.library_sha256,assignment(a.packagePin),null,true);
      next=await L.selectPackage(next,next.library_sha256,assignment(c.packagePin,'project_b'),null,true);
      const h=await L.makeProjectHandoff(next,next.library_sha256,'project_a',true);
      assert.equal(h.packages.length,1);assert.equal(h.packages[0].package_sha256,a.packagePin);
      assert.equal(h.packages[0].archive_file_sha256,a.archivePin);
      assert.equal(h.actual_installed_version_verified,false);assert.equal(h.original_private_package_bytes_included,false);
      const raw=S.canonical(h);assert(!raw.includes(c.packagePin));assert(!raw.includes(b.packagePin));assert(!raw.includes('PRIVATE OTHER SKILL'));
      await L.verifyHandoff(h,h.handoff_sha256,next,next.library_sha256);
      const forged=await repin(h,'handoff_sha256',{execution_authorized:true});
      await assert.rejects(()=>L.verifyHandoff(forged,forged.handoff_sha256,next,next.library_sha256));
    }],
    ['overview retains unknown actual installs and explicitly declared successor choices',async()=>{
      const {lib,a,b}=await library();
      let next=await L.addVersionEdge(lib,lib.library_sha256,edge(a.packagePin,b.packagePin),true);
      next=await L.saveProject(next,next.library_sha256,project(),true);
      next=await L.selectPackage(next,next.library_sha256,assignment(a.packagePin),null,true);
      const r=await L.libraryOverview(next,next.library_sha256);
      assert.equal(r.projects[0].selections[0].actual_installed_version,'unknown');
      assert.equal(r.projects[0].selections[0].declared_successors[0],b.packagePin);
      assert.equal(r.execution_authorized,false);assert.equal(r.deployment_verified,false);
    }]
  ];
  return cases;
}
for(const [name,fn] of libraryCases({S,Z,L,assert}))test(name,fn);
