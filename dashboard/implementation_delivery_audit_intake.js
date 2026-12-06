/* Local evidence archive assembly for the private study audit.
 *
 * The independent pin inventory is supplied by the coordinator. Filename
 * order is irrelevant; neither embedded pins nor filenames are trusted to
 * designate a document. The original packets/keys/returns remain unchanged.
 */
import * as s from './implementation_delivery_study.js';
import * as a from './implementation_delivery_acceptance.js';
import * as n from './implementation_delivery_native_inspection.js';
import * as d from './implementation_delivery_source_inspection.js';
import {parseStrictJson} from './implementation_delivery_operator.js';
import {inspectReviewArchive,makeArchiveDocument,restoreArchiveDocument,MAX_ARCHIVES,MAX_ITEMS,MAX_BYTES} from './implementation_delivery_audit.js';

export const INVENTORY='openworkgraph.implementation-delivery-audit-input-inventory.v1';
export const MAX_FILES=1000;
const MAX_DOCUMENT=4*1024*1024;
const MAX_INVENTORY=512*1024;
const MAX_BATCH=8;
const {requireValue:need,exact,pin,ident,canonical,digest,seal,verify,equal,index}=s;
const TYPES=Object.freeze({
  [a.PACKET]:{field:'packet_sha256',type:'packet'},
  [a.KEY]:{field:'key_sha256',type:'key'},
  [a.RETURN]:{field:'return_sha256',type:'return'},
  [n.FORMAT]:{field:'inspection_sha256',type:'native'},
  [n.BINDING]:{field:'binding_sha256',type:'binding'},
  [d.FORMAT]:{field:'inspection_sha256',type:'source'},
  'openworkgraph.implementation-delivery-review-archive.v1':{field:'archive_sha256',type:'archive'}
});
const cmp=(a,b)=>a<b?-1:a>b?1:0;
const sorted=(arr,key)=>arr.slice().sort((a,b)=>cmp(key(a),key(b)));
const key=(packet,blind)=>packet+'|'+blind;
const clone=x=>JSON.parse(canonical(x));
function nullablePin(p,label){
  return p===null?null:pin(p,label);
}
function specShape(spec){
  exact(spec,['archives','custody'],'retained audit input inventory specification');
  need(Array.isArray(spec.archives)&&spec.archives.length<=MAX_ARCHIVES,'Review archive inventory exceeds budget.');
  need(Array.isArray(spec.custody)&&spec.custody.length<=MAX_ITEMS,'Custody inventory exceeds budget.');
  const packets=new Set(),refs=new Set();
  for(const entry of spec.archives){
    exact(entry,['packet_pin','key_pin','return_pin','archive_pin'],'delivery review archive inventory row');
    pin(entry.packet_pin,'review packet pin');
    nullablePin(entry.key_pin,'private mapping pin');nullablePin(entry.return_pin,'grade return pin');
    nullablePin(entry.archive_pin,'portable private archive pin');
    need((entry.archive_pin===null)===(entry.key_pin!==null),'Choose original packet/key files or one portable archive, not both.');
    if(entry.archive_pin!==null)need(entry.return_pin===null,'Portable archive already contains its exact grade return or explicit absence.');
    need(!packets.has(entry.packet_pin),'Duplicate retained review packet.');packets.add(entry.packet_pin);
    for(const p of entry.archive_pin===null?[entry.packet_pin,entry.key_pin,entry.return_pin]:[entry.archive_pin]){
      if(p===null)continue;need(!refs.has(p),'Retained document pin reused in inventory.');refs.add(p);
    }
  }
  const pairs=new Set();
  for(const entry of spec.custody){
    exact(entry,['packet_pin','blind_id','native_receipt_pin','native_binding_pin','source_receipt_pin'],'retained custody inventory row');
    pin(entry.packet_pin,'custody packet pin');ident(entry.blind_id,'blind item ID');
    need(packets.has(entry.packet_pin),'Custody inventory row has no retained packet.');
    const k=key(entry.packet_pin,entry.blind_id);
    need(!pairs.has(k),'Duplicate retained item custody.');pairs.add(k);
    nullablePin(entry.native_receipt_pin,'native observation inspection pin');
    nullablePin(entry.native_binding_pin,'native acceptance binding pin');
    nullablePin(entry.source_receipt_pin,'source inspection pin');
    need((entry.native_receipt_pin===null)===(entry.native_binding_pin===null),'Both native inspection and its exact binding are required.');
    need(entry.native_receipt_pin!==null||entry.source_receipt_pin!==null,'Empty custody row is not a retained document.');
    for(const p of [entry.native_receipt_pin,entry.native_binding_pin,entry.source_receipt_pin]){
      if(p===null)continue;need(!refs.has(p),'Retained custody pin reused in inventory.');refs.add(p);
    }
  }
  need(refs.size<=MAX_FILES,'Retained file inventory exceeds file count budget.');
  return {refs};
}
function normalized(spec){
  specShape(spec);
  return {archives:sorted(spec.archives,r=>r.packet_pin).map(clone),custody:sorted(spec.custody,r=>key(r.packet_pin,r.blind_id)).map(clone)};
}
export async function makeInventory(spec,confirmed){
  need(confirmed===true,'Explicit private retained-pin inventory confirmation required.');
  const body=normalized(spec);
  return seal(INVENTORY,{...body,contains_private_mapping_pins:true,external_sharing_authorized:false,
    execution_authorized:false},'inventory_sha256');
}
export async function inspectInventory(doc,expected){
  await verify(doc,expected,INVENTORY,'inventory_sha256');
  const rebuilt=await makeInventory({archives:doc.archives,custody:doc.custody},true);
  need(equal(rebuilt,doc),'Retained pin inventory differs from its canonical document.');
  return doc;
}
function typeOf(doc){
  need(doc&&typeof doc==='object'&&!Array.isArray(doc)&&Object.hasOwn(TYPES,doc.format),'Unexpected retained audit input format.');
  return TYPES[doc.format];
}
function docPin(doc){
  const t=typeOf(doc),p=doc[t.field];pin(p,'retained document pin');
  return p;
}
async function inspectEnvelope(doc,expected,type){
  const t=typeOf(doc);
  need(t.type===type,'Retained document has the wrong type for the independent pin inventory.');
  need(docPin(doc)===expected,'Retained document pin differs from the independent inventory.');
  await verify(doc,expected,doc.format,t.field);
  return doc;
}
async function readFile(file,max){
  need(file&&Number.isSafeInteger(file.size)&&file.size>0&&file.size<=max&&typeof file.arrayBuffer==='function','Choose a bounded local JSON artifact.');
  const bytes=await file.arrayBuffer();
  need(bytes.byteLength===file.size,'Local artifact changed during read.');
  let value;
  try{value=parseStrictJson(new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(bytes));}
  catch(_){throw Error('Invalid or ambiguous retained JSON artifact.');}
  return value;
}
export async function readInventoryFile(file,expected){
  const doc=await readFile(file,MAX_INVENTORY);
  return inspectInventory(doc,expected);
}
function budgetFiles(files){
  need(Array.isArray(files)&&files.length<=MAX_FILES,'Selected file count exceeds audit input budget.');
  let total=0;
  for(const f of files){
    need(f&&Number.isSafeInteger(f.size)&&f.size>0&&f.size<=MAX_DOCUMENT,'Invalid retained artifact file size.');
    total+=f.size;need(total<=MAX_BYTES,'Selected audit artifacts exceed the aggregate byte budget.');
  }
}
function expectedFiles(inv){
  const out=new Map();
  for(const a of inv.archives){
    if(a.archive_pin!==null){out.set(a.archive_pin,'archive');continue;}
    out.set(a.packet_pin,'packet');out.set(a.key_pin,'key');
    if(a.return_pin!==null)out.set(a.return_pin,'return');
  }
  for(const c of inv.custody){
    if(c.native_receipt_pin!==null){
      out.set(c.native_receipt_pin,'native');out.set(c.native_binding_pin,'binding');
    }
    if(c.source_receipt_pin!==null)out.set(c.source_receipt_pin,'source');
  }
  return out;
}
async function importFiles(files,expected){
  budgetFiles(files);
  need(files.length<=expected.size,'Selected file count exceeds retained inventory.');
  const found=new Map();
  for(let i=0;i<files.length;i+=MAX_BATCH){
    const part=await Promise.all(files.slice(i,i+MAX_BATCH).map(async f=>{
      const doc=await readFile(f,MAX_DOCUMENT),p=docPin(doc),type=expected.get(p);
      need(type,'Supplied document is absent from the independently retained inventory.');
      await inspectEnvelope(doc,p,type);
      return {p,doc};
    }));
    for(const {p,doc} of part){
      need(!found.has(p),'Duplicate selected retained document.');found.set(p,doc);
    }
  }
  return found;
}
function inventoryCoverage(expected,found){
  const rows=[...expected.entries()].map(([pin,type])=>({pin,type,status:found.has(pin)?'exact_document_matched':'missing_document'}));
  return sorted(rows,r=>r.pin);
}
export async function inspectFileCoverage(inv,invPin,files){
  await inspectInventory(inv,invPin);
  const expected=expectedFiles(inv),found=await importFiles(files,expected);
  const rows=inventoryCoverage(expected,found);
  return {expected_count:rows.length,matched_count:found.size,missing_count:rows.length-found.size,
    rows,all_documents_present:found.size===rows.length,authority_verified:false};
}
export async function assembleAuditInputs(inv,invPin,files,confirmed){
  need(confirmed===true,'Explicit private audit artifact assembly confirmation required.');
  await inspectInventory(inv,invPin);
  const expected=expectedFiles(inv),found=await importFiles(files,expected);
  const coverage=inventoryCoverage(expected,found);
  need(coverage.every(r=>r.status==='exact_document_matched'),'One or more independently listed original audit artifacts are missing.');
  const archives=[],byPacket=new Map();
  for(const row of inv.archives){
    let archive;
    if(row.archive_pin!==null){
      archive=await restoreArchiveDocument(found.get(row.archive_pin),row.archive_pin,true);
      need(archive.packet_pin===row.packet_pin,'Portable private archive belongs to another review packet.');
    }else{
      archive={packet:found.get(row.packet_pin),packet_pin:row.packet_pin,key:found.get(row.key_pin),key_pin:row.key_pin,
        returned:row.return_pin===null?null:found.get(row.return_pin),return_pin:row.return_pin};
      await inspectReviewArchive(archive);
    }
    archives.push(archive);byPacket.set(row.packet_pin,archive);
  }
  const custody=[];
  for(const row of inv.custody){
    const archive=byPacket.get(row.packet_pin);
    need(archive&&archive.packet.items.some(i=>i.blind_id===row.blind_id),'Retained custody item absent from exact archive.');
    let native=null,source=null;
    if(row.native_receipt_pin!==null){
      native={receipt:found.get(row.native_receipt_pin),receipt_pin:row.native_receipt_pin,
        binding:found.get(row.native_binding_pin),binding_pin:row.native_binding_pin};
      need(native.binding.blind_id===row.blind_id,'Retained native binding belongs to another item.');
      await n.inspectBinding(native.binding,native.binding_pin,native.receipt,native.receipt_pin,archive.packet,row.packet_pin);
    }
    if(row.source_receipt_pin!==null){
      source={receipt:found.get(row.source_receipt_pin),receipt_pin:row.source_receipt_pin};
      need(source.receipt.blind_id===row.blind_id,'Retained source receipt belongs to another item.');
      await d.inspectSourceInspection(source.receipt,source.receipt_pin,archive.packet,row.packet_pin);
    }
    custody.push({packet_pin:row.packet_pin,blind_id:row.blind_id,native,source});
  }
  return {archives,custody,inventory_sha256:invPin,matched_document_count:found.size,
    original_document_inventory_complete_declared:true,provider_authenticity_verified:false,execution_authorized:false};
}

/* Convert a coordinator's already validated archives to the independent
 * pin inventory without reinterpreting any acceptance grade. If the
 * portable archive is used, only its own independently retained pin is
 * listed; its internal original pins are verified on import.
 */
export async function inventoryFromArchives(archives,custody,confirmed){
  need(confirmed===true,'Explicit private audit pin inventory export confirmation required.');
  need(Array.isArray(archives)&&archives.length<=MAX_ARCHIVES,'Archive count exceeds budget.');
  need(Array.isArray(custody)&&custody.length<=MAX_ITEMS,'Custody count exceeds budget.');
  const archiveRows=[];
  for(const a of archives){
    await inspectReviewArchive(a);
    archiveRows.push({packet_pin:a.packet_pin,key_pin:a.key_pin,return_pin:a.return_pin,archive_pin:null});
  }
  const custodyRows=custody.map(c=>{
    exact(c,['packet_pin','blind_id','native','source'],'retained custody row');
    return {packet_pin:c.packet_pin,blind_id:c.blind_id,
      native_receipt_pin:c.native?.receipt_pin||null,native_binding_pin:c.native?.binding_pin||null,
      source_receipt_pin:c.source?.receipt_pin||null};
  });
  return makeInventory({archives:archiveRows,custody:custodyRows},true);
}
export async function portableArchiveFile(archive,confirmed){
  const doc=await makeArchiveDocument(archive,confirmed);
  const row={packet_pin:archive.packet_pin,key_pin:null,return_pin:null,archive_pin:doc.archive_sha256};
  return {document:doc,inventory_row:row};
}
