/* Offline read-only review ledger comparison. All metadata remains private.
 * The canonical-byte check is not independent source replay.
 */
(function(root){
  "use strict";
  const prefix="openworkgraph.delivery-advisory-profile-branch-review-followup-material-excerpt-mask-analysis-quote-provenance-private-review-ledger-comparison";
  const format=prefix+"-dashboard.v1",reportFormat=prefix+".v1";
  const reportPin="branch_analysis_review_ledger_comparison_sha256";
  const maxBytes=16777216,maxSnapshots=6,maxOccurrences=4096;
  const encoder=new TextEncoder();
  const pin=x=>typeof x==="string"&&/^[a-f0-9]{64}$/.test(x);
  const object=x=>x!==null&&typeof x==="object"&&Object.getPrototypeOf(x)===Object.prototype;
  const integer=(x,min=0,max=1000000)=>Number.isSafeInteger(x)&&x>=min&&x<=max;
  const exact=(x,fields)=>object(x)&&Object.keys(x).length===fields.length&&fields.every(k=>Object.prototype.hasOwnProperty.call(x,k));
  const claimLabels=["claim_review_not_supplied","unreviewed","declined","requires_independent_verification","candidate_for_separate_human_evaluation"];
  const selectionLabels=["selection_not_supplied","not_selected","selected"];
  const contextLabels=["selection_not_supplied","not_selected","context_review_not_supplied","unreviewed","no_further_check_requested","requires_separate_source_check","requires_separate_claim_review","declined"];
  const modes={baseline:[false,false,false],claims:[true,false,false],selection:[false,true,false],
    "claim-selection":[true,true,false],contexts:[false,true,true],combined:[true,true,true]};
  const artifactKeys={
    claim_review:"branch_analysis_human_review_sha256",
    occurrence_selection:"branch_quote_inspection_sha256",
    context_packet:"branch_quote_inspection_packet_sha256",
    context_review:"branch_quote_context_review_sha256"
  };
  const families=["claims","citations","occurrences","evidence","sources","artifact_identity_groups","pair_source_coverage","pair_candidate_coverage"];
  const ascii=x=>JSON.stringify(x).replace(/[\u007f-\uffff]/g,c=>"\\u"+c.charCodeAt(0).toString(16).padStart(4,"0"));
  function canonical(x){
    if(x===null)return "null";
    if(typeof x==="string")return ascii(x);
    if(typeof x==="boolean"||Number.isSafeInteger(x))return String(x);
    if(Array.isArray(x))return "["+x.map(canonical).join(",")+"]";
    if(object(x))return "{"+Object.keys(x).sort().map(k=>ascii(k)+":"+canonical(x[k])).join(",")+"}";
    throw Error("Unsupported canonical JSON value");
  }
  async function digest(bytes){
    if(!root.crypto||!root.crypto.subtle)throw Error("Local SHA-256 unavailable");
    return Array.from(new Uint8Array(await root.crypto.subtle.digest("SHA-256",bytes)),b=>b.toString(16).padStart(2,"0")).join("");
  }
  function assert(value,message){if(!value)throw Error(message);}
  function array(value,count){
    assert(Array.isArray(value)&&value.length===count,"Exact original population required");
    return value;
  }
  function labels(values,allowed,n){
    array(values,n);assert(values.every(x=>allowed.includes(x)),"Unexpected original recorded state");
    return values;
  }
  function countMap(counts,allowed,values){
    assert(exact(counts,allowed)&&allowed.every(label=>integer(counts[label],0,values.length)&&
      counts[label]===values.filter(x=>x===label).length),"Exact original state denominator required");
  }
  function crossCounts(rows,left,right,allowed){
    const expected=new Map();
    for(let i=0;i<left.length;i++){
      const key=left[i]+"\u0000"+right[i];expected.set(key,(expected.get(key)||0)+1);
    }
    assert(Array.isArray(rows)&&rows.length===expected.size,"Exact original pair population required");
    const seen=new Set();
    for(const row of rows){
      const key=row.left_label+"\u0000"+row.right_label;
      assert(allowed.includes(row.left_label)&&allowed.includes(row.right_label)&&!seen.has(key)&&
        expected.get(key)===row.count,"Exact original pair state denominator differs");
      seen.add(key);
    }
  }
  const overlapFields=["left_distinct_byte_count","right_distinct_byte_count","shared_distinct_byte_count",
    "left_only_distinct_byte_count","right_only_distinct_byte_count","union_distinct_byte_count","right_minus_left_distinct_byte_count"];
  function overlap(value,left,right){
    assert(exact(value,[...overlapFields,"exact_interval_sets_equal"]),"Exact distinct overlap metadata required");
    for(const key of overlapFields){
      const active=key==="left_distinct_byte_count"?left:key==="right_distinct_byte_count"?right:left&&right;
      assert(active?integer(value[key],key==="right_minus_left_distinct_byte_count"?-134217728:0,134217728):value[key]===null,
        "Exact overlap availability or bounded distinct byte count required");
    }
    if(left&&right){
      assert(value.shared_distinct_byte_count<=Math.min(value.left_distinct_byte_count,value.right_distinct_byte_count)&&
        value.left_only_distinct_byte_count===value.left_distinct_byte_count-value.shared_distinct_byte_count&&
        value.right_only_distinct_byte_count===value.right_distinct_byte_count-value.shared_distinct_byte_count&&
        value.union_distinct_byte_count===value.left_distinct_byte_count+value.right_distinct_byte_count-value.shared_distinct_byte_count&&
        value.right_minus_left_distinct_byte_count===value.right_distinct_byte_count-value.left_distinct_byte_count&&
        value.exact_interval_sets_equal===(value.left_only_distinct_byte_count===0&&value.right_only_distinct_byte_count===0),
        "Exact overlap distinct byte accounting differs");
    }else assert(value.exact_interval_sets_equal===null,"Unavailable overlap cannot imply equal interval sets");
  }
  function validateCoverage(report,pair){
    const l=pair.left_snapshot_ordinal,r=pair.right_snapshot_ordinal;
    const left=report.snapshots[l-1].occurrence_selection_artifact_supplied,right=report.snapshots[r-1].occurrence_selection_artifact_supplied;
    for(const [family,base,identity,keys] of [
      ["pair_source_coverage","sources","artifact_ordinal",["selected_source_overlap"]],
      ["pair_candidate_coverage","evidence","portable_reference",["selected_candidate_overlap","selected_copied_overlap","selected_marker_overlap"]]
    ]){
      const rows=report[family].filter(row=>row.left_snapshot_ordinal===l&&row.right_snapshot_ordinal===r);
      assert(rows.length===report[base].length,"Exact original pair coverage population required");
      for(let i=0;i<rows.length;i++){
        const row=rows[i];
        assert(row[identity]===report[base][i][identity]&&row.left_selection_artifact_supplied===left&&
          row.right_selection_artifact_supplied===right,"Exact pair coverage population and availability differ");
        for(const key of keys)overlap(row[key],left,right);
        if(family==="pair_candidate_coverage")for(const key of overlapFields){
          const value=row.selected_candidate_overlap[key];
          assert(value===null||value===row.selected_copied_overlap[key]+row.selected_marker_overlap[key],
            "Exact copied and marker overlap partition differs");
        }
      }
      for(const key of keys){
        overlap(pair[key],left,right);
        for(const field of overlapFields)
          if(pair[key][field]!==null)assert(pair[key][field]===rows.reduce((n,row)=>n+row[key][field],0),
            "Exact pair aggregate distinct byte count differs");
        if(left&&right)assert(pair[key].exact_interval_sets_equal===rows.every(row=>row[key].exact_interval_sets_equal),
          "Exact aggregate interval identity differs");
      }
    }
  }
  function validateData(data){
    assert(exact(data,["format","report","report_bytes_sha256","private_metadata_embedded","execution_authorized"])&&
      data.format===format&&pin(data.report_bytes_sha256)&&data.private_metadata_embedded===true&&
      data.execution_authorized===false,"Exact private comparison dashboard required");
    const r=data.report;
    assert(object(r)&&r.format===reportFormat&&pin(r[reportPin])&&
      pin(r.private_ledger_comparison_index_sha256)&&pin(r.branch_analysis_quote_provenance_sha256)&&
      pin(r.branch_followup_analysis_return_sha256)&&pin(r.portable_request_bytes_sha256)&&
      pin(r.normalized_response_bytes_sha256)&&integer(r.snapshot_count,2,maxSnapshots)&&
      r.pair_count===r.snapshot_count*(r.snapshot_count-1)/2&&
      r.execution_authorized===false&&r.external_distribution_authorized===false&&
      r.reviewer_consensus_inferred===false&&r.chronological_order_verified===false&&
      r.review_progress_inferred===false&&r.comparison_is_authorization===false&&
      r.private_claim_quote_context_reason_and_path_text_excluded===true&&
      r.comparison_requires_authoritative_source_replay===true,"Exact nonauthorizing comparison report required");
    const n=r.snapshot_count,snapshots=array(r.snapshots,n),seen=new Set();
    for(let i=0;i<n;i++){
      const s=snapshots[i],m=modes[s.mode];
      assert(s.snapshot_ordinal===i+1&&pin(s.ledger_sha256)&&!seen.has(s.ledger_sha256)&&m&&
        s.claim_review_artifact_supplied===m[0]&&s.occurrence_selection_artifact_supplied===m[1]&&
        s.context_review_artifact_supplied===m[2],"Exact distinct original snapshot identity required");
      seen.add(s.ledger_sha256);
      for(const [active,key] of [[m[0],artifactKeys.claim_review],[m[1],artifactKeys.occurrence_selection],
        [m[2],artifactKeys.context_packet],[m[2],artifactKeys.context_review]])
        assert(active?pin(s[key]):s[key]===null,"Exact artifact availability differs");
    }
    assert(integer(r.claim_count,0,32)&&integer(r.citation_count,0,256)&&
      integer(r.retained_occurrence_count,0,maxOccurrences)&&integer(r.unretained_occurrence_count)&&
      r.literal_occurrence_count===r.retained_occurrence_count+r.unretained_occurrence_count&&
      integer(r.original_artifact_count,0,128)&&integer(r.selected_candidate_count,0,64),
      "Exact original global denominators required");
    const claims=array(r.claims,r.claim_count),citations=array(r.citations,r.citation_count),
      occurrences=array(r.occurrences,r.retained_occurrence_count);
    array(r.evidence,r.selected_candidate_count);array(r.sources,r.original_artifact_count);
    for(let i=0;i<claims.length;i++){
      const row=claims[i];
      assert(row.claim_reference==="R"+String(i+1).padStart(3,"0"),"Original claim identity differs");
      labels(row.snapshot_states,claimLabels,n);
      countMap(row.state_counts,claimLabels,row.snapshot_states);
      for(let j=0;j<n;j++)
        assert((row.snapshot_states[j]!=="claim_review_not_supplied")===snapshots[j].claim_review_artifact_supplied,
          "Omitted claim review cannot imply a disposition");
    }
    const citationMap=new Map();
    for(let i=0;i<citations.length;i++){
      const row=citations[i];
      assert(row.citation_reference==="T"+String(i+1).padStart(4,"0")&&
        claims.some(c=>c.claim_reference===row.claim_reference)&&
        integer(row.retained_occurrence_count,1,16)&&integer(row.unretained_occurrence_count)&&
        row.literal_occurrence_count===row.retained_occurrence_count+row.unretained_occurrence_count,
        "Exact original citation denominator required");
      array(row.snapshot_selected_occurrence_ordinals,n);
      row.snapshot_selected_occurrence_ordinals.forEach((v,j)=>{
        if(!snapshots[j].occurrence_selection_artifact_supplied)assert(v===null,"Missing selection must remain unavailable");
        else assert(Array.isArray(v)&&v.every((x,k)=>integer(x,1,row.retained_occurrence_count)&&(!k||x>v[k-1])),
          "Exact explicit selected original ordinals required");
      });
      citationMap.set(row.citation_reference,row);
    }
    let previous=null;
    const retainedCounts=new Map();
    for(const row of occurrences){
      const citation=citationMap.get(row.citation_reference);
      assert(citation&&row.claim_reference===citation.claim_reference&&
        row.portable_reference===citation.portable_reference&&
        row.original_artifact_ordinal===citation.original_artifact_ordinal&&
        integer(row.occurrence_ordinal,1,citation.retained_occurrence_count),
        "Exact original occurrence linkage required");
      const next=(retainedCounts.get(row.citation_reference)||0)+1;
      assert(row.occurrence_ordinal===next&&(!previous||previous<=row.citation_reference),
        "Exact original retained occurrence ordering required");
      previous=row.citation_reference;retainedCounts.set(previous,next);
      labels(row.snapshot_selection_states,selectionLabels,n);
      labels(row.snapshot_context_states,contextLabels,n);
      array(row.snapshot_context_packet_sha256,n);
      countMap(row.selection_counts,selectionLabels,row.snapshot_selection_states);
      countMap(row.context_state_counts,contextLabels,row.snapshot_context_states);
      for(let j=0;j<n;j++){
        const selected=citation.snapshot_selected_occurrence_ordinals[j];
        const expected=selected===null?"selection_not_supplied":selected.includes(row.occurrence_ordinal)?"selected":"not_selected";
        const s=snapshots[j],state=row.snapshot_context_states[j],packet=row.snapshot_context_packet_sha256[j];
        assert(row.snapshot_selection_states[j]===expected,"Exact selected occurrence differs");
        if(expected!=="selected")assert(state===expected&&packet===null,"Unselected occurrence cannot have context disposition");
        else if(!s.context_review_artifact_supplied)assert(state==="context_review_not_supplied"&&packet===null,"Missing context review must remain unavailable");
        else assert(contextLabels.slice(3).includes(state)&&packet===s[artifactKeys.context_packet],
          "Exact separately supplied context packet required");
      }
    }
    assert(citations.every(row=>retainedCounts.get(row.citation_reference)===row.retained_occurrence_count),
      "Original retained occurrence population incomplete");
    for(const row of [...r.evidence,...r.sources]){
      array(row.snapshot_coverage,n);array(row.snapshot_selected_occurrence_counts,n);
      array(row.snapshot_context_disposition_counts,n);
      for(let j=0;j<n;j++){
        const s=snapshots[j],coverage=row.snapshot_coverage[j];
        assert(object(coverage)&&Object.values(coverage).every(v=>s.occurrence_selection_artifact_supplied?integer(v,0,134217728):v===null),
          "Exact optional byte coverage unavailable or bounded");
        assert(s.occurrence_selection_artifact_supplied?integer(row.snapshot_selected_occurrence_counts[j]):row.snapshot_selected_occurrence_counts[j]===null,
          "Exact optional selected occurrence denominator required");
        assert(s.context_review_artifact_supplied?object(row.snapshot_context_disposition_counts[j]):row.snapshot_context_disposition_counts[j]===null,
          "Exact optional context disposition population required");
      }
    }
    array(r.pair_source_coverage,r.pair_count*r.original_artifact_count);
    array(r.pair_candidate_coverage,r.pair_count*r.selected_candidate_count);
    let k=0;
    for(let i=0;i<n;i++)for(let j=i+1;j<n;j++){
      const pair=array(r.pairs,r.pair_count)[k++];
      assert(pair.left_snapshot_ordinal===i+1&&pair.right_snapshot_ordinal===j+1&&
        pair.original_claim_count===claims.length&&pair.original_retained_occurrence_count===occurrences.length&&
        pair.supplied_order_is_not_chronology===true&&pair.numeric_difference_is_not_progress===true,
        "Exact supplied pair identity differs");
      crossCounts(pair.claim_label_cross_counts,claims.map(row=>row.snapshot_states[i]),
        claims.map(row=>row.snapshot_states[j]),claimLabels);
      crossCounts(pair.occurrence_selection_cross_counts,occurrences.map(row=>row.snapshot_selection_states[i]),
        occurrences.map(row=>row.snapshot_selection_states[j]),selectionLabels);
      crossCounts(pair.context_label_cross_counts,occurrences.map(row=>row.snapshot_context_states[i]),
        occurrences.map(row=>row.snapshot_context_states[j]),contextLabels);
      let same=0,different=0,equalLabel=0;
      for(const row of occurrences){
        const a=row.snapshot_context_packet_sha256[i],b=row.snapshot_context_packet_sha256[j];
        if(a===null||b===null)continue;
        if(a===b){same++;if(row.snapshot_context_states[i]===row.snapshot_context_states[j])equalLabel++;}
        else different++;
      }
      assert(pair.both_context_dispositions_supplied_same_packet_count===same&&
        pair.both_context_dispositions_supplied_different_packet_count===different&&
        pair.same_packet_same_context_label_count===equalLabel&&
        pair.same_packet_different_context_label_count===same-equalLabel,
        "Exact context packet and label denominators differ");
      validateCoverage(r,pair);
    }
    assert(Array.isArray(r.artifact_identity_groups),"Exact artifact identity groups required");
    for(const [artifact,key] of Object.entries(artifactKeys)){
      const groups=r.artifact_identity_groups.filter(row=>row.artifact===artifact);
      const identities=new Set(),ordinals=new Set();
      for(const row of groups){
        assert(!identities.has(row.artifact_sha256)&&row.artifact_supplied===(row.artifact_sha256!==null)&&
          Array.isArray(row.snapshot_ordinals)&&row.snapshot_ordinals.length,"Exact artifact group required");
        identities.add(row.artifact_sha256);
        for(const ordinal of row.snapshot_ordinals){
          assert(integer(ordinal,1,n)&&!ordinals.has(ordinal)&&snapshots[ordinal-1][key]===row.artifact_sha256,
            "Exact original artifact group membership differs");
          ordinals.add(ordinal);
        }
      }
      assert(ordinals.size===n,"Incomplete original artifact groups");
    }
    return r;
  }
  async function verified(data,hasher=digest){
    const report=validateData(data),bytes=encoder.encode(canonical(report));
    assert(bytes.length<=maxBytes&&await hasher(bytes)===data.report_bytes_sha256,"Original comparison report bytes differ");
    const body={...report};delete body[reportPin];
    assert(await hasher(encoder.encode(canonical(body)))===report[reportPin],"Original comparison report digest differs");
    return report;
  }
  const label=x=>x===null?"Not supplied":String(x).replace(/_/g," ");
  const ordinals=x=>x===null?"Not supplied":x.length?x.join(", "):"Explicitly none";
  const equality=(a,b)=>a===null||b===null?"Not comparable":a===b?"Same digest":"Different digest";
  function pair(report,left,right){
    assert(integer(left,1,report.snapshot_count)&&integer(right,left+1,report.snapshot_count),"Explicit ordered pair required");
    const value=report.pairs.find(row=>row.left_snapshot_ordinal===left&&row.right_snapshot_ordinal===right);
    assert(value,"Exact supplied pair required");return value;
  }
  function rowsFor(report,family,left,right){
    pair(report,left,right);
    assert(families.includes(family),"Explicit comparison family required");
    const a=left-1,b=right-1;
    if(family==="claims")return {columns:["Claim","Kind","Citations","Left label","Right label","Label comparison"],
      rows:report.claims.map(row=>[row.claim_reference,label(row.kind),row.citation_count,label(row.snapshot_states[a]),
        label(row.snapshot_states[b]),row.snapshot_states[a]===row.snapshot_states[b]?"Same label":"Different labels"])};
    if(family==="citations")return {columns:["Citation","Claim","Evidence","Literal","Retained","Unretained","Left selected","Right selected"],
      rows:report.citations.map(row=>[row.citation_reference,row.claim_reference,row.portable_reference,row.literal_occurrence_count,
        row.retained_occurrence_count,row.unretained_occurrence_count,ordinals(row.snapshot_selected_occurrence_ordinals[a]),
        ordinals(row.snapshot_selected_occurrence_ordinals[b])])};
    if(family==="occurrences")return {columns:["Citation","Occurrence","Kind","Left selection","Right selection","Left context label","Right context label","Context packet identity"],
      rows:report.occurrences.map(row=>[row.citation_reference,row.occurrence_ordinal,label(row.kind),label(row.snapshot_selection_states[a]),
        label(row.snapshot_selection_states[b]),label(row.snapshot_context_states[a]),label(row.snapshot_context_states[b]),
        equality(row.snapshot_context_packet_sha256[a],row.snapshot_context_packet_sha256[b])])};
    if(family==="evidence"||family==="sources"){
      const key=family==="sources"?"inspection_selected_distinct_source_byte_count":"inspection_selected_distinct_candidate_byte_count";
      const identity=family==="sources"?"artifact_ordinal":"portable_reference";
      return {columns:[family==="sources"?"Artifact":"Evidence","Citations","Left selected occurrences","Right selected occurrences",
        "Left distinct selected bytes","Right distinct selected bytes","Right minus left bytes"],
        rows:report[family].map(row=>{
          const x=row.snapshot_coverage[a][key],y=row.snapshot_coverage[b][key];
          return [row[identity],row.citation_count,label(row.snapshot_selected_occurrence_counts[a]),label(row.snapshot_selected_occurrence_counts[b]),
            label(x),label(y),x===null||y===null?"Not supplied":y-x];
        })};
    }
    if(family==="pair_source_coverage"||family==="pair_candidate_coverage"){
      const source=family==="pair_source_coverage",key=source?"selected_source_overlap":"selected_candidate_overlap";
      return {columns:[source?"Artifact":"Evidence","Left selected bytes","Right selected bytes","Shared bytes",
        "Left-only bytes","Right-only bytes","Union bytes","Exact interval sets equal"],
        rows:report[family].filter(row=>row.left_snapshot_ordinal===left&&row.right_snapshot_ordinal===right).map(row=>{
          const x=row[key];
          return [source?row.artifact_ordinal:row.portable_reference,...overlapFields.slice(0,6).map(field=>label(x[field])),
            x.exact_interval_sets_equal===null?"Not comparable":x.exact_interval_sets_equal?"Yes":"No"];
        })};
    }
    return {columns:["Artifact","Supplied","Snapshot ordinals"],
      rows:report.artifact_identity_groups.map(row=>[label(row.artifact),row.artifact_supplied?"Supplied":"Not supplied",row.snapshot_ordinals.join(", ")])};
  }
  function view(report,family,left,right,filter="",offset=0,limit=20){
    assert(typeof filter==="string"&&filter.length<=120&&integer(offset,0,maxOccurrences)&&integer(limit,1,100),
      "Explicit bounded private comparison view required");
    const {columns,rows}=rowsFor(report,family,left,right),query=filter.trim().toLowerCase();
    const filtered=rows.filter(row=>!query||row.some(value=>String(value).toLowerCase().includes(query)));
    const start=filtered.length?Math.floor(Math.min(offset,filtered.length-1)/limit)*limit:0,end=Math.min(start+limit,filtered.length);
    return {family,columns,rows:filtered.slice(start,end).map(row=>row.map(String)),originalCount:rows.length,
      filteredCount:filtered.length,offset:start,limit,previousOffset:start?Math.max(0,start-limit):null,
      nextOffset:end<filtered.length?end:null};
  }
  function summary(report){
    return [["Original snapshots",report.snapshot_count],["Original claims",report.claim_count],["Original citations",report.citation_count],
      ["Literal occurrences",report.literal_occurrence_count],["Retained occurrences",report.retained_occurrence_count],
      ["Unretained occurrences",report.unretained_occurrence_count],["Original source artifacts",report.original_artifact_count],
      ["Original portable evidence candidates",report.selected_candidate_count]];
  }
  function pairSummary(report,left,right){
    const p=pair(report,left,right);
    return [["Both context dispositions supplied, same packet",p.both_context_dispositions_supplied_same_packet_count],
      ["Both context dispositions supplied, different packets",p.both_context_dispositions_supplied_different_packet_count],
      ["Same packet, same context label",p.same_packet_same_context_label_count],
      ["Same packet, different context labels",p.same_packet_different_context_label_count],
      ["Shared distinct source bytes",label(p.selected_source_overlap.shared_distinct_byte_count)],
      ["Left-only distinct source bytes",label(p.selected_source_overlap.left_only_distinct_byte_count)],
      ["Right-only distinct source bytes",label(p.selected_source_overlap.right_only_distinct_byte_count)],
      ["Union distinct source bytes",label(p.selected_source_overlap.union_distinct_byte_count)],
      ["Shared inserted marker bytes",label(p.selected_marker_overlap.shared_distinct_byte_count)],
      ...Object.entries(p.right_minus_left_counts).map(([key,value])=>["Right minus left: "+label(key),label(value)])];
  }
  function mount(document){
    const id=x=>document.getElementById(x),status=id("status"),panel=id("panel"),permission=id("confirm-display"),
      show=id("show"),hide=id("hide"),totals=id("totals"),pairTotals=id("pair-totals"),pairSelect=id("pair"),
      family=id("family"),query=id("query"),size=id("page-size"),previous=id("previous"),next=id("next"),
      caption=id("caption"),table=id("table"),reset=id("reset");
    let report=null,visible=false,offset=0,current=null;
    function node(tag,text){const el=document.createElement(tag);if(text!==undefined)el.textContent=String(text);return el;}
    function option(value,text){const el=node("option",text);el.value=value;return el;}
    function summaryNodes(target,entries){target.replaceChildren();for(const [key,value] of entries)target.append(node("dt",key),node("dd",value));}
    function sync(){show.disabled=!report||!permission.checked||visible;hide.disabled=!visible;panel.hidden=!visible;}
    function clear(){visible=false;offset=0;current=null;permission.checked=false;query.value="";
      table.replaceChildren();totals.replaceChildren();pairTotals.replaceChildren();caption.textContent="";sync();}
    function render(){
      if(!visible||!report)return;
      const [left,right]=pairSelect.value.split(":").map(Number);
      current=view(report,family.value,left,right,query.value,offset,Number(size.value));offset=current.offset;
      summaryNodes(pairTotals,pairSummary(report,left,right));
      const head=node("thead"),tr=node("tr");
      for(const text of current.columns){const th=node("th",text);th.scope="col";tr.append(th);}
      head.append(tr);const body=node("tbody");
      for(const values of current.rows){const row=node("tr");for(const value of values)row.append(node("td",value));body.append(row);}
      table.replaceChildren(head,body);
      caption.textContent=current.filteredCount+" matching of "+current.originalCount+" original rows · "+
        (current.rows.length?String(current.offset+1)+"–"+String(current.offset+current.rows.length):"0")+
        ". Global original counts are unchanged.";
      previous.disabled=current.previousOffset===null;next.disabled=current.nextOffset===null;
    }
    try{
      const data=JSON.parse(id("dashboard-data").textContent);
      verified(data).then(r=>{
        report=r;
        pairSelect.replaceChildren(...r.pairs.map(row=>{
          const a=row.left_snapshot_ordinal,b=row.right_snapshot_ordinal;
          return option(a+":"+b,"Snapshot "+a+" ("+r.snapshots[a-1].mode+") vs "+b+" ("+r.snapshots[b-1].mode+")");
        }));
        pairSelect.value="1:2";family.value="occurrences";size.value="20";sync();
        permission.addEventListener("change",()=>{if(!permission.checked&&visible)clear();sync();});
        show.addEventListener("click",()=>{if(!report||!permission.checked)return;visible=true;offset=0;
          summaryNodes(totals,summary(report));render();sync();status.textContent="Exact embedded metadata checked. Source replay remains separate.";});
        hide.addEventListener("click",()=>{clear();status.textContent="Private display hidden; the local HTML still contains the metadata.";});
        for(const [control,event] of [[pairSelect,"change"],[family,"change"],[query,"input"],[size,"change"]])
          control.addEventListener(event,()=>{offset=0;render();});
        previous.addEventListener("click",()=>{if(current&&current.previousOffset!==null){offset=current.previousOffset;render();}});
        next.addEventListener("click",()=>{if(current&&current.nextOffset!==null){offset=current.nextOffset;render();}});
        reset.addEventListener("click",()=>{query.value="";offset=0;render();});
        status.textContent="Exact embedded comparison bytes checked. Confirm permission to display.";
      }).catch(()=>{status.textContent="Private comparison dashboard refused invalid embedded metadata.";});
    }catch(_){status.textContent="Private comparison dashboard refused invalid embedded metadata.";}
  }
  const api={canonical,digest,validateData,verified,pair,view,summary,pairSummary,mount};
  if(typeof module!=="undefined"&&module.exports)module.exports=api;
  else if(root.document)mount(root.document);
})(typeof globalThis!=="undefined"?globalThis:this);
