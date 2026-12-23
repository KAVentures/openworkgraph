/* Read-only offline dashboard for an exact private review ledger.
 * Metadata only; no source text, actions, provider access or automatic storage.
 * Embedded digest checks are not a substitute for authoritative local replay.
 */
(function(root){
  "use strict";
  const prefix="openworkgraph.delivery-advisory-profile-branch-review-followup-material-excerpt-mask-analysis-quote-provenance-private-review-ledger";
  const ledgerFormat=prefix+".v1",format=prefix+"-dashboard.v1";
  const ledgerPin="branch_analysis_review_ledger_sha256";
  const claimStates=["unreviewed","declined","requires_independent_verification","candidate_for_separate_human_evaluation"];
  const contextStates=["unreviewed","no_further_check_requested","requires_separate_source_check","requires_separate_claim_review","declined"];
  const quoteKinds=["copied_source_only","inserted_marker_only","mixed_copy_and_marker"];
  const modes={
    "baseline":[false,false,false],"claims":[true,false,false],
    "selection":[false,true,false],"claim-selection":[true,true,false],
    "contexts":[false,true,true],"combined":[true,true,true]
  };
  const maxBytes=4194304,maxRows=256,maxPage=100;
  const encoder=new TextEncoder();
  const pin=x=>typeof x==="string"&&/^[a-f0-9]{64}$/.test(x);
  const object=x=>x!==null&&typeof x==="object"&&Object.getPrototypeOf(x)===Object.prototype;
  const exact=(x,fields)=>object(x)&&Object.keys(x).length===fields.length&&
    fields.every(k=>Object.prototype.hasOwnProperty.call(x,k));
  const integer=(x,min=0,max=1000000)=>Number.isSafeInteger(x)&&x>=min&&x<=max;
  const ascii=x=>JSON.stringify(x).replace(/[\u007f-\uffff]/g,
    c=>"\\u"+c.charCodeAt(0).toString(16).padStart(4,"0"));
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
    return Array.from(new Uint8Array(await root.crypto.subtle.digest("SHA-256",bytes)),
      b=>b.toString(16).padStart(2,"0")).join("");
  }
  function countMap(value,states,total){
    if(!exact(value,states)||!states.every(state=>integer(value[state]))||
      states.reduce((n,state)=>n+value[state],0)!==total)
      throw Error("Exact bounded disposition denominator required");
    return value;
  }
  function requireNull(value){
    if(value!==null)throw Error("Omitted review artifact must remain unavailable");
  }
  function group(row,selected,reviewed){
    for(const key of ["citation_count","literal_occurrence_count","retained_occurrence_count","unretained_occurrence_count"])
      if(!integer(row[key]))throw Error("Exact nonnegative original group count required");
    if(row.literal_occurrence_count!==row.retained_occurrence_count+row.unretained_occurrence_count)
      throw Error("Original occurrence denominator differs");
    countMap(row.retained_occurrence_kind_counts,quoteKinds,row.retained_occurrence_count);
    if(row.occurrence_selection_artifact_supplied!==selected||row.context_review_artifact_supplied!==reviewed)
      throw Error("Original supplied-artifact flags differ");
    if(selected){
      if(!integer(row.inspection_selected_occurrence_count,0,row.retained_occurrence_count)||
        row.retained_unselected_occurrence_count!==row.retained_occurrence_count-row.inspection_selected_occurrence_count)
        throw Error("Exact selected and retained-unselected occurrence counts required");
      countMap(row.selected_occurrence_kind_counts,quoteKinds,row.inspection_selected_occurrence_count);
    }else{
      for(const key of ["inspection_selected_occurrence_count","retained_unselected_occurrence_count","selected_occurrence_kind_counts"])
        requireNull(row[key]);
    }
    if(reviewed){
      if(row.context_count!==row.inspection_selected_occurrence_count||
        !integer(row.explicitly_unreviewed_context_count,0,row.context_count)||
        row.recorded_context_disposition_count!==row.context_count-row.explicitly_unreviewed_context_count)
        throw Error("Exact original context disposition population required");
      const counts=countMap(row.context_review_disposition_counts,contextStates,row.context_count);
      if(counts.unreviewed!==row.explicitly_unreviewed_context_count)throw Error("Unreviewed context count differs");
    }else{
      for(const key of ["context_count","context_review_disposition_counts","explicitly_unreviewed_context_count","recorded_context_disposition_count"])
        requireNull(row[key]);
    }
  }
  function population(rows, count, key, prefix, digits, maximum){
    if(!Array.isArray(rows)||!integer(count,0,maximum)||rows.length!==count)
      throw Error("Exact bounded original row population required");
    for(let i=0;i<rows.length;i++){
      const expected=prefix===null?i+1:prefix+String(i+1).padStart(digits,"0");
      if(!object(rows[i])||rows[i][key]!==expected)throw Error("Original ordered private alias differs");
    }
    return rows;
  }
  function partition(rows,report,selected,reviewed){
    const keys=["citation_count","literal_occurrence_count","retained_occurrence_count","unretained_occurrence_count"];
    if(selected)keys.push("inspection_selected_occurrence_count","retained_unselected_occurrence_count");
    if(reviewed)keys.push("context_count","explicitly_unreviewed_context_count","recorded_context_disposition_count");
    for(const key of keys)
      if(rows.reduce((n,row)=>n+row[key],0)!==report[key])throw Error("Original group partition denominator differs");
  }
  function coverage(row,selected,source){
    const keys=source?["original_artifact_byte_count","selected_excerpt_source_byte_count",
      "portable_copied_source_byte_count","retained_quote_distinct_copied_source_byte_count"]:
      ["candidate_text_byte_count","retained_quote_distinct_candidate_byte_count"];
    for(let i=0;i<keys.length;i++)
      if(!integer(row[keys[i]],0,4194304)||(i>0&&row[keys[i]]>row[keys[i-1]]))
        throw Error("Exact bounded nested byte coverage required");
    const selectedKey=source?"inspection_selected_distinct_source_byte_count":"inspection_selected_distinct_candidate_byte_count";
    if(selected){
      if(!integer(row[selectedKey],0,row[keys[keys.length-1]]))throw Error("Selected distinct byte union exceeds retained coverage");
    }else requireNull(row[selectedKey]);
    if(source){
      if(row.source_bytes_outside_retained_quote_union!==row.original_artifact_byte_count-row.retained_quote_distinct_copied_source_byte_count)
        throw Error("Original source byte denominator differs");
      if(selected&&(row.original_source_bytes_outside_inspection_selection!==row.original_artifact_byte_count-row[selectedKey]||
        row.retained_quote_source_bytes_outside_inspection_selection!==row.retained_quote_distinct_copied_source_byte_count-row[selectedKey]))
        throw Error("Selected source union denominator differs");
    }else{
      if(!integer(row.retained_quote_distinct_copied_byte_count,0,row.retained_quote_distinct_candidate_byte_count)||
        !integer(row.retained_quote_distinct_marker_byte_count,0,row.retained_quote_distinct_candidate_byte_count)||
        row.retained_quote_distinct_copied_byte_count+row.retained_quote_distinct_marker_byte_count!==row.retained_quote_distinct_candidate_byte_count)
        throw Error("Original copied and marker union differs");
      if(selected&&(!integer(row.inspection_selected_distinct_copied_byte_count,0,row.retained_quote_distinct_copied_byte_count)||
        !integer(row.inspection_selected_distinct_marker_byte_count,0,row.retained_quote_distinct_marker_byte_count)||
        row.inspection_selected_distinct_copied_byte_count+row.inspection_selected_distinct_marker_byte_count!==row[selectedKey]))
        throw Error("Selected copied and marker union differs");
    }
  }
  function validateData(data){
    if(!exact(data,["format","ledger","ledger_bytes_sha256","private_metadata_embedded","execution_authorized"])||
      data.format!==format||!pin(data.ledger_bytes_sha256)||data.private_metadata_embedded!==true||data.execution_authorized!==false)
      throw Error("Exact private read-only ledger dashboard required");
    const r=data.ledger;
    if(!object(r)||r.format!==ledgerFormat||!pin(r[ledgerPin])||
      !pin(r.branch_analysis_quote_provenance_sha256)||!pin(r.branch_followup_analysis_return_sha256)||
      !pin(r.portable_request_bytes_sha256)||!pin(r.normalized_response_bytes_sha256)||
      typeof r.mode!=="string"||!Object.prototype.hasOwnProperty.call(modes,r.mode)||
      !["claims_returned","declined","insufficient_evidence"].includes(r.response_outcome)||
      r.execution_authorized!==false||r.external_distribution_authorized!==false||
      r.claim_truth_verified!==false||r.ledger_is_approved_implementation_plan!==false||
      r.ledger_is_verified_business_outcome!==false||r.automatic_followup_prioritized!==false||
      r.null_optional_counts_mean_artifact_not_supplied!==true||
      r.private_claim_quote_context_and_reason_text_excluded!==true)
      throw Error("Exact nonauthorizing private review ledger required");
    const [claimed,selected,reviewed]=modes[r.mode];
    if(r.claim_review_artifact_supplied!==claimed||r.occurrence_selection_artifact_supplied!==selected||
      r.context_review_artifact_supplied!==reviewed)throw Error("Explicit review ledger mode differs");
    for(const [active,key] of [[claimed,"branch_analysis_human_review_sha256"],
      [selected,"branch_quote_inspection_sha256"],[reviewed,"branch_quote_context_review_sha256"],
      [reviewed,"branch_quote_inspection_packet_sha256"]]){
      if(active?!pin(r[key]):r[key]!==null)throw Error("Independent supplied-artifact digest differs");
    }
    const claims=population(r.claims,r.claim_count,"claim_reference","R",3,32),
      citations=population(r.citations,r.citation_count,"citation_reference","T",4,256),
      evidence=population(r.evidence,r.selected_candidate_count,"portable_reference","A",3,64),
      sources=population(r.sources,r.original_artifact_count,"artifact_ordinal",null,0,128);
    if(!integer(r.original_candidate_count,0,64)||!integer(r.omitted_candidate_count,0,64)||
      r.original_candidate_count!==r.selected_candidate_count+r.omitted_candidate_count||
      !integer(r.cited_evidence_count,0,r.selected_candidate_count)||
      r.uncited_evidence_count!==r.selected_candidate_count-r.cited_evidence_count)
      throw Error("Exact original candidate denominator required");
    group(r,selected,reviewed);
    const claimMap=new Map(claims.map(row=>[row.claim_reference,row]));
    const evidenceMap=new Map(evidence.map(row=>[row.portable_reference,row]));
    const sourceMap=new Map(sources.map(row=>[row.artifact_ordinal,row]));
    const citationMap=new Map(citations.map(row=>[row.citation_reference,row]));
    if(claimed){
      const counts=countMap(r.claim_review_disposition_counts,claimStates,r.claim_count);
      if(counts.unreviewed!==r.explicitly_unreviewed_claim_count||
        r.recorded_claim_disposition_count!==r.claim_count-counts.unreviewed)
        throw Error("Exact claim disposition denominator required");
    }else for(const key of ["claim_review_disposition_counts","explicitly_unreviewed_claim_count","recorded_claim_disposition_count"])requireNull(r[key]);
    for(const row of claims){
      group(row,selected,reviewed);
      if(!["observation","interpretation","hypothesis"].includes(row.kind)||
        row.claim_review_artifact_supplied!==claimed||
        (claimed?!claimStates.includes(row.claim_review_state):row.claim_review_state!==null)||
        row.has_no_supplied_citations!==(row.citation_count===0))
        throw Error("Exact original claim metadata required");
    }
    if(claimed)for(const state of claimStates)
      if(claims.filter(row=>row.claim_review_state===state).length!==r.claim_review_disposition_counts[state])
        throw Error("Claim disposition population differs");
    for(const row of citations){
      group(row,selected,reviewed);
      if(row.citation_count!==1||!claimMap.has(row.claim_reference)||!evidenceMap.has(row.portable_reference)||
        !sourceMap.has(row.original_artifact_ordinal)||
        row.claim_review_state!==claimMap.get(row.claim_reference).claim_review_state||
        !integer(row.quote_byte_count,1,2000)||row.unique_literal_occurrence!==(row.literal_occurrence_count===1))
        throw Error("Exact original citation linkage required");
      if(selected){
        if(!Array.isArray(row.selected_occurrence_ordinals)||
          row.selected_occurrence_ordinals.length!==row.inspection_selected_occurrence_count||
          !row.selected_occurrence_ordinals.every((n,i,a)=>integer(n,1,row.retained_occurrence_count)&&(!i||n>a[i-1]))||
          row.occurrence_selection_state!==(row.selected_occurrence_ordinals.length?"selected_for_local_inspection":"not_selected"))
          throw Error("Exact explicit selected occurrence identity required");
      }else if(row.occurrence_selection_state!==null||row.selected_occurrence_ordinals!==null)
        throw Error("Omitted selection artifact must remain unavailable");
    }
    for(const row of evidence){group(row,selected,reviewed);coverage(row,selected,false);}
    for(const row of sources){group(row,selected,reviewed);coverage(row,selected,true);}
    for(const rows of [claims,citations,evidence,sources])partition(rows,r,selected,reviewed);
    if(claims.filter(row=>!row.citation_count).length!==r.claims_without_citations_count||
      evidence.filter(row=>row.cited_at_least_once).length!==r.cited_evidence_count)
      throw Error("Original uncited population differs");
    if(reviewed){
      const rows=population(r.contexts,r.context_count,"inspection_reference","I",4,maxRows),seen=new Set();
      for(const row of rows){
        const citation=citationMap.get(row.citation_reference);
        const identity=row.citation_reference+":"+row.selected_occurrence_ordinal;
        if(!citation||seen.has(identity)||!citation.selected_occurrence_ordinals.includes(row.selected_occurrence_ordinal)||
          row.claim_reference!==citation.claim_reference||row.portable_reference!==citation.portable_reference||
          row.original_artifact_ordinal!==citation.original_artifact_ordinal||
          row.claim_review_state!==citation.claim_review_state||!contextStates.includes(row.context_review_state)||
          !quoteKinds.includes(row.kind)||row.semantic_support_verified!==false||
          !integer(row.copied_quote_byte_count,0,citation.quote_byte_count)||
          !integer(row.inserted_marker_quote_byte_count,0,citation.quote_byte_count)||
          row.copied_quote_byte_count+row.inserted_marker_quote_byte_count!==citation.quote_byte_count)
          throw Error("Exact original selected context disposition linkage required");
        seen.add(identity);
      }
      for(const state of contextStates)
        if(rows.filter(row=>row.context_review_state===state).length!==r.context_review_disposition_counts[state])
          throw Error("Context disposition population differs");
    }else requireNull(r.contexts);
    if(claimed&&reviewed){
      if(!Array.isArray(r.claim_context_disposition_counts)||
        r.claim_context_disposition_counts.length!==claimStates.length*contextStates.length)
        throw Error("Exact original cross-tab population required");
      let i=0;
      for(const claim of claimStates)for(const context of contextStates){
        const row=r.claim_context_disposition_counts[i++];
        if(row.claim_review_state!==claim||row.context_review_state!==context||
          row.selected_context_occurrence_count!==r.contexts.filter(x=>x.claim_review_state===claim&&x.context_review_state===context).length)
          throw Error("Exact original cross-tab denominator differs");
      }
    }else requireNull(r.claim_context_disposition_counts);
    return r;
  }
  async function verified(data,hasher=digest){
    const ledger=validateData(data);
    const bytes=encoder.encode(canonical(ledger));
    if(bytes.length>maxBytes||await hasher(bytes)!==data.ledger_bytes_sha256)
      throw Error("Original private ledger bytes differ");
    const body={...ledger};delete body[ledgerPin];
    if(await hasher(encoder.encode(canonical(body)))!==ledger[ledgerPin])
      throw Error("Original private ledger report digest differs");
    return ledger;
  }

  const count=x=>x===null?"Not supplied":String(x);
  const state=x=>x===null?"Not supplied":x.replace(/_/g," ");
  const mapText=(map,states)=>map===null?"Not supplied":states.filter(s=>map[s]>0)
    .map(s=>state(s)+": "+map[s]).join("; ")||"None (0)";
  const col=(label,key,kind="count")=>({label,key,kind});
  const groups=[
    col("Citations","citation_count"),col("Literal matches","literal_occurrence_count"),
    col("Retained","retained_occurrence_count"),col("Unretained","unretained_occurrence_count"),
    col("Selected","inspection_selected_occurrence_count"),col("Retained unselected","retained_unselected_occurrence_count"),
    col("Context dispositions","context_review_disposition_counts","contextMap")
  ];
  const families={
    claims:{label:"Returned claims",columns:[col("Claim","claim_reference","alias"),col("Kind","kind","state"),
      col("Claim disposition","claim_review_state","state"),...groups]},
    citations:{label:"Literal citations",columns:[col("Citation","citation_reference","alias"),col("Claim","claim_reference","alias"),
      col("Portable evidence","portable_reference","alias"),col("Source artifact","original_artifact_ordinal"),
      col("Selection state","occurrence_selection_state","state"),...groups.slice(1)]},
    evidence:{label:"Portable evidence",columns:[col("Evidence","portable_reference","alias"),col("Candidate","candidate_reference","alias"),
      col("Excerpt","original_excerpt_reference","alias"),...groups,
      col("Candidate bytes","candidate_text_byte_count"),col("Retained distinct quoted bytes","retained_quote_distinct_candidate_byte_count"),
      col("Selected distinct bytes","inspection_selected_distinct_candidate_byte_count")]},
    sources:{label:"Retained source artifacts",columns:[col("Artifact","artifact_ordinal"),col("Request","request_reference","alias"),
      col("Original bytes","original_artifact_byte_count"),col("Excerpt bytes","selected_excerpt_source_byte_count"),
      col("Portable copied bytes","portable_copied_source_byte_count"),
      col("Retained distinct quoted bytes","retained_quote_distinct_copied_source_byte_count"),
      col("Selected distinct source bytes","inspection_selected_distinct_source_byte_count"),...groups]},
    contexts:{label:"Selected context dispositions",columns:[col("Context","inspection_reference","alias"),
      col("Claim","claim_reference","alias"),col("Citation","citation_reference","alias"),col("Evidence","portable_reference","alias"),
      col("Occurrence","selected_occurrence_ordinal"),col("Quote kind","kind","state"),
      col("Copied quote bytes","copied_quote_byte_count"),col("Marker quote bytes","inserted_marker_quote_byte_count"),
      col("Claim disposition","claim_review_state","state"),col("Context disposition","context_review_state","state")]},
    claim_context_disposition_counts:{label:"Claim/context cross-tab (occurrences)",columns:[
      col("Claim disposition","claim_review_state","state"),col("Context disposition","context_review_state","state"),
      col("Selected context occurrences","selected_context_occurrence_count")]}
  };
  function cell(row,column){
    const value=row[column.key];
    if(column.kind==="state")return state(value);
    if(column.kind==="contextMap")return mapText(value,contextStates);
    return count(value);
  }
  function available(ledger){return Object.keys(families).filter(key=>ledger[key]!==null);}
  function view(ledger,family,filter="",offset=0,limit=20){
    if(!available(ledger).includes(family)||typeof filter!=="string"||filter.length>120||
      !integer(offset,0,maxRows)||!integer(limit,1,maxPage))
      throw Error("Explicit bounded private ledger view required");
    const spec=families[family],rows=ledger[family],query=filter.trim().toLowerCase();
    const filtered=rows.filter(row=>!query||spec.columns.some(column=>cell(row,column).toLowerCase().includes(query)));
    const start=Math.min(offset,Math.max(0,filtered.length-1));
    const pageStart=filtered.length?Math.floor(start/limit)*limit:0,end=Math.min(pageStart+limit,filtered.length);
    return {family,label:spec.label,columns:spec.columns.map(c=>c.label),
      rows:filtered.slice(pageStart,end).map(row=>spec.columns.map(column=>cell(row,column))),
      originalCount:rows.length,filteredCount:filtered.length,offset:pageStart,limit,
      previousOffset:pageStart?Math.max(0,pageStart-limit):null,nextOffset:end<filtered.length?end:null};
  }
  function summary(r){
    return [
      ["Response outcome",state(r.response_outcome)],["Returned claims",count(r.claim_count)],
      ["Citations",count(r.citation_count)],["Literal occurrences",count(r.literal_occurrence_count)],
      ["Retained occurrences",count(r.retained_occurrence_count)],["Unretained occurrences",count(r.unretained_occurrence_count)],
      ["Selected occurrences",count(r.inspection_selected_occurrence_count)],
      ["Retained unselected occurrences",count(r.retained_unselected_occurrence_count)],
      ["Explicitly unreviewed claims",count(r.explicitly_unreviewed_claim_count)],
      ["Recorded claim dispositions",count(r.recorded_claim_disposition_count)],
      ["Selected contexts",count(r.context_count)],["Explicitly unreviewed contexts",count(r.explicitly_unreviewed_context_count)],
      ["Recorded context dispositions",count(r.recorded_context_disposition_count)],
      ["Original source bytes",count(r.original_material_byte_count)],
      ["Retained distinct quoted source bytes",count(r.retained_quote_distinct_copied_source_byte_count)],
      ["Selected distinct quoted source bytes",count(r.inspection_selected_distinct_source_byte_count)]
    ];
  }
  function mount(document){
    const id=x=>document.getElementById(x),status=id("status"),panel=id("panel"),
      permission=id("confirm-display"),showButton=id("show"),hideButton=id("hide"),totals=id("totals"),
      family=id("family"),query=id("query"),size=id("page-size"),previous=id("previous"),next=id("next"),
      caption=id("caption"),table=id("table"),reset=id("reset");
    let ledger=null,visible=false,offset=0,current=null;
    const show=x=>{status.textContent=x;};
    function node(tag,text){const el=document.createElement(tag);if(text!==undefined)el.textContent=text;return el;}
    function option(value,title){const el=node("option",title);el.value=value;return el;}
    function sync(){
      showButton.disabled=!ledger||!permission.checked||visible;
      hideButton.disabled=!visible;panel.hidden=!visible;
    }
    function clear(){
      visible=false;offset=0;current=null;permission.checked=false;query.value="";
      table.replaceChildren();totals.replaceChildren();caption.textContent="";sync();
    }
    function render(){
      if(!visible||!ledger)return;
      current=view(ledger,family.value,query.value,offset,Number(size.value));offset=current.offset;
      table.replaceChildren();
      const header=node("thead"),tr=node("tr");
      for(const text of current.columns){const th=node("th",text);th.scope="col";tr.append(th);}
      header.append(tr);
      const body=node("tbody");
      for(const values of current.rows){const row=node("tr");for(const value of values)row.append(node("td",value));body.append(row);}
      table.append(header,body);
      caption.textContent=current.label+" · "+current.filteredCount+" matching of "+current.originalCount+
        " original rows · "+(current.rows.length?String(current.offset+1)+"–"+String(current.offset+current.rows.length):"0")+
        ". Global totals are unchanged by this filter.";
      previous.disabled=current.previousOffset===null;next.disabled=current.nextOffset===null;
    }
    try{
      const data=JSON.parse(id("dashboard-data").textContent);
      verified(data).then(r=>{
        ledger=r;family.replaceChildren(...available(r).map(key=>option(key,families[key].label)));
        family.value=available(r)[0];size.value="20";sync();
        permission.addEventListener("change",()=>{if(!permission.checked&&visible)clear();sync();});
        showButton.addEventListener("click",()=>{
          if(!ledger||!permission.checked)return;
          visible=true;offset=0;totals.replaceChildren();
          for(const [name,value] of summary(ledger)){totals.append(node("dt",name),node("dd",value));}
          render();sync();show("Embedded private metadata verified locally. Authoritative source replay remains separate.");
        });
        hideButton.addEventListener("click",()=>{clear();show("Private metadata hidden; the local HTML still contains it.");});
        for(const [control,event] of [[family,"change"],[query,"input"],[size,"change"]])
          control.addEventListener(event,()=>{offset=0;render();});
        previous.addEventListener("click",()=>{if(current&&current.previousOffset!==null){offset=current.previousOffset;render();}});
        next.addEventListener("click",()=>{if(current&&current.nextOffset!==null){offset=current.nextOffset;render();}});
        reset.addEventListener("click",()=>{query.value="";offset=0;render();});
        show("Exact embedded ledger bytes checked. Confirm permission to display the private metadata.");
      }).catch(()=>show("Private ledger dashboard refused invalid embedded metadata."));
    }catch(_){show("Private ledger dashboard refused invalid embedded metadata.");}
  }
  const api={canonical,digest,validateData,verified,available,view,summary,mount};
  if(typeof module!=="undefined"&&module.exports)module.exports=api;
  else if(root.document)mount(root.document);
})(typeof globalThis!=="undefined"?globalThis:this);
