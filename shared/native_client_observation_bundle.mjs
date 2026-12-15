/* Portable minimized native-client observation envelope.
 *
 * Shape and exact-byte serialization only. The caller must independently
 * recompute the full native observation, validate the original plan/review
 * pins, and verify the envelope pin before using the data. This module does
 * not confer authenticity, approval, or permission to share.
 */
export const BUNDLE_FORMAT='openworkgraph.native-client-observation-bundle.v1';
export const MAX_BUNDLE_BYTES=16*1024*1024;
const MAX_EVENTS=2000;
const UUID=/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/;
const HEX=/^[a-f0-9]{64}$/;
const FIELDS=[
  'format','plan_sha256','review_sha256','review_file_sha256','event_count',
  'event_inventory_sha256','plan','events','review_json',
  'raw_hook_payloads_included','private_configuration_included',
  'original_business_artifacts_included','execution_authorized',
  'external_sharing_authorized'
];

function need(ok,message){
  if(!ok)throw new Error(message);
}
function pin(value){
  need(typeof value==='string'&&HEX.test(value),'Invalid native observation bundle pin.');
  return value;
}
function exact(value,fields){
  need(value!==null&&typeof value==='object'&&!Array.isArray(value)&&
    JSON.stringify(Object.keys(value).sort())===JSON.stringify(fields.slice().sort()),'Invalid native observation bundle fields.');
}
function compare(a,b){
  return a<b?-1:a>b?1:0;
}
function sortedEvents(events){
  need(Array.isArray(events)&&events.length<=MAX_EVENTS,'Native observation bundle exceeds its event budget.');
  const seen=new Set();
  for(const event of events){
    need(event&&typeof event.event_id==='string'&&UUID.test(event.event_id),'Invalid bundled event identity.');
    need(!seen.has(event.event_id),'Duplicate bundled event identity.');
    seen.add(event.event_id);
    pin(event.event_sha256);
  }
  return events.slice().sort((a,b)=>compare(a.event_id,b.event_id));
}
export function bundleBody(canonical,{plan,events,review,reviewJson,reviewFileSha}){
  need(plan?.format==='openworkgraph.native-client-observation-plan.v1'&&
    review?.format==='openworkgraph.native-client-observation-review.v1','Invalid native observation bundle lineage.');
  const planPin=pin(plan.plan_sha256),reviewPin=pin(review.review_sha256);
  need(review.plan_sha256===planPin,'Review belongs to another observation plan.');
  const ordered=sortedEvents(events);
  need(Number.isSafeInteger(review.event_count)&&review.event_count===ordered.length,'Bundled event count differs from the review.');
  need(typeof reviewJson==='string'&&reviewJson===canonical(review)+'\n','The portable bundle requires the collector’s exact canonical review JSON bytes.');
  return {
    format:BUNDLE_FORMAT,plan_sha256:planPin,review_sha256:reviewPin,
    review_file_sha256:pin(reviewFileSha),event_count:ordered.length,
    event_inventory_sha256:pin(review.event_inventory_sha256),
    plan,events:ordered,review_json:reviewJson,
    raw_hook_payloads_included:false,private_configuration_included:false,
    original_business_artifacts_included:false,execution_authorized:false,
    external_sharing_authorized:false
  };
}
export function inspectBundleShape(canonical,parseJson,bundle){
  exact(bundle,[...FIELDS,'bundle_sha256']);
  pin(bundle.bundle_sha256);
  need(typeof bundle.review_json==='string'&&bundle.review_json.length<=MAX_BUNDLE_BYTES,'Invalid bundled review text.');
  let review;
  try{review=parseJson(bundle.review_json);}
  catch(_){throw Error('Invalid bundled review JSON.');}
  const expected=bundleBody(canonical,{
    plan:bundle.plan,events:bundle.events,review,
    reviewJson:bundle.review_json,reviewFileSha:bundle.review_file_sha256
  });
  const body=Object.fromEntries(Object.entries(bundle).filter(([k])=>k!=='bundle_sha256'));
  need(canonical(body)===canonical(expected),'Bundle shape or event ordering differs.');
  return {body,review};
}
