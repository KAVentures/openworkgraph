/* Fixed offline human amendment worksheet. No captured value is executed. */
(function (root) {
  "use strict";
  const encoder = new TextEncoder();
  const pin = (value) => typeof value === "string" && /^[0-9a-f]{64}$/.test(value);
  const own = (value, key) => Object.prototype.hasOwnProperty.call(value, key);
  const labels = {
    unreviewed: "Unreviewed",
    retain_for_human_inspection: "Retain for human inspection",
    request_additional_evidence: "Request additional evidence",
    dismiss_as_not_useful: "Dismiss as not useful",
    flag_untrusted_content: "Flag untrusted content",
    declared_relevant: "Declared relevant",
    declared_insufficient: "Declared insufficient",
    declared_unrelated: "Declared unrelated",
    cannot_determine: "Cannot determine"
  };

  function asciiString(value) {
    // Match Python ensure_ascii=True for the restricted amendment schema.
    // JSON.stringify already escapes quotes, backslashes and C0 controls.
    // Escape each remaining UTF-16 code unit, including DEL, exactly.
    return JSON.stringify(value).replace(/[\u007f-\uffff]/g,
      (character) => "\\u" + character.charCodeAt(0).toString(16).padStart(4, "0"));
  }

  function canonical(value) {
    if (value === null) return "null";
    if (typeof value === "string") return asciiString(value);
    if (typeof value === "boolean") return value ? "true" : "false";
    if (Number.isSafeInteger(value)) return String(value);
    if (Array.isArray(value)) return "[" + value.map(canonical).join(",") + "]";
    if (value && typeof value === "object" && Object.getPrototypeOf(value) === Object.prototype) {
      return "{" + Object.keys(value).sort().map((key) => asciiString(key) + ":" + canonical(value[key])).join(",") + "}";
    }
    throw Error("Unsupported canonical amendment value");
  }

  async function digestBytes(bytes) {
    if (!root.crypto || !root.crypto.subtle) throw Error("Local SHA-256 is unavailable");
    const result = await root.crypto.subtle.digest("SHA-256", bytes);
    return Array.from(new Uint8Array(result), (value) => value.toString(16).padStart(2, "0")).join("");
  }

  function wellFormed(value) {
    // UTF-8 encoding must not silently replace unpaired surrogate code units.
    for (let i = 0; i < value.length; i++) {
      const current = value.charCodeAt(i);
      if (current >= 0xd800 && current <= 0xdbff) {
        const next = value.charCodeAt(++i);
        if (!(next >= 0xdc00 && next <= 0xdfff)) return false;
      } else if (current >= 0xdc00 && current <= 0xdfff) return false;
    }
    return true;
  }

  async function prepare(data, drafts, hasher = digestBytes) {
    if (!pin(data.worklist.declaration_bytes_sha256)) throw Error("Invalid original declaration identity");
    const issues = [];
    const changes = [];
    const reasons = new Map();
    const seen = new Set();
    const previous = new Set(data.previous_reason_sha256s);
    let issueCount = 0;
    function issue(message) {
      issueCount += 1;
      if (issues.length < 50) issues.push(message);
    }
    if (!Array.isArray(drafts) || drafts.length !== data.worklist.rows.length) {
      return {ok:false, issues:["The exact original worklist must be retained."], omitted:0};
    }
    for (let i = 0; i < data.worklist.rows.length; i++) {
      const original = data.worklist.rows[i];
      const draft = drafts[i];
      const prefix = "Claim " + (i + 1) + ": ";
      if (!draft || draft.claim_sha256 !== original.claim_sha256 || seen.has(draft.claim_sha256)) {
        issue(prefix + "original claim identity or order differs.");
        continue;
      }
      seen.add(draft.claim_sha256);
      if (original.declared_state !== data.states[0]) {
        if (draft.state !== original.declared_state || draft.reason !== "" ||
            draft.citations.some((state, index) => state !== original.citations[index].declared_state)) {
          issue(prefix + "an already dispositioned row cannot be amended.");
        }
        continue;
      }
      if (!data.states.includes(draft.state) || !Array.isArray(draft.citations) ||
          draft.citations.length !== original.citations.length) {
        issue(prefix + "invalid claim or citation population.");
        continue;
      }
      if (draft.state === data.states[0]) {
        if (draft.reason !== "" || draft.citations.some((state) => state !== data.citation_states[0])) {
          issue(prefix + "unreviewed rows cannot retain draft reasons or citation decisions.");
        }
        continue;
      }
      if (!pin(original.previous_declaration_row_sha256) ||
          !original.citations.every((citation) => pin(citation.citation_row_sha256))) {
        issue(prefix + "original row or citation digest is invalid.");
        continue;
      }
      if (draft.citations.some((state) => !data.citation_states.includes(state) ||
          state === data.citation_states[0])) {
        issue(prefix + "explicitly disposition every original citation.");
        continue;
      }
      if (typeof draft.reason !== "string" || !draft.reason.trim() || !wellFormed(draft.reason)) {
        issue(prefix + "provide nonempty valid UTF-8 reason text.");
        continue;
      }
      const bytes = encoder.encode(draft.reason);
      if (bytes.length > data.max_reason_bytes) {
        issue(prefix + "private reason exceeds the byte limit.");
        continue;
      }
      let reasonPin;
      try { reasonPin = await hasher(bytes); } catch (_) {
        issue(prefix + "local SHA-256 failed; use the authoritative CLI.");
        continue;
      }
      if (!pin(reasonPin)) {
        issue(prefix + "invalid local reason digest.");
        continue;
      }
      if (reasons.has(reasonPin) &&
          canonical(Array.from(reasons.get(reasonPin).bytes)) !== canonical(Array.from(bytes))) {
        issue(prefix + "same reason digest maps to different exact bytes.");
        continue;
      }
      if (!reasons.has(reasonPin)) reasons.set(reasonPin, {pin:reasonPin, bytes, reusedFromBase:previous.has(reasonPin)});
      changes.push({claim_sha256: original.claim_sha256,
        previous_declaration_row_sha256: original.previous_declaration_row_sha256,
        state: draft.state, reason_bytes_sha256: reasonPin,
        citations: original.citations.map((citation, index) => ({
          citation_row_sha256: citation.citation_row_sha256, state:draft.citations[index]}))});
    }
    if (!changes.length) issue("Select at least one previously unreviewed claim for an explicit human disposition.");
    const total = [...reasons.values()].reduce((sum, reason) => sum + reason.bytes.length, 0);
    if (total > data.max_total_reason_bytes) issue("New private reasons exceed the combined byte limit.");
    if (issueCount) return {ok:false, issues, omitted:Math.max(0, issueCount - issues.length)};
    const value = {format:data.change_format, previous_declaration_bytes_sha256:data.worklist.declaration_bytes_sha256,
      changes};
    const bytes = encoder.encode(canonical(value));
    if (bytes.length > data.max_change_bytes) return {ok:false,issues:["Amendment exceeds the byte limit."],omitted:0};
    let digest;
    try { digest = await hasher(bytes); } catch (_) {
      return {ok:false,issues:["Local SHA-256 failed; use the authoritative CLI."],omitted:0};
    }
    if (!pin(digest)) return {ok:false,issues:["Invalid local amendment digest."],omitted:0};
    return {ok:true, value, bytes, digest, reasons:[...reasons.values()].sort((a,b)=>a.pin < b.pin ? -1 : a.pin > b.pin ? 1 : 0),
      previousReasonPins:[...previous].sort(), newReasonByteCount:total, authoritative:false};
  }

  function download(name, bytes, type) {
    const blob = new Blob([bytes], {type});
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = name;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function start(doc) {
    const byId = (id) => doc.getElementById(id);
    const data = JSON.parse(byId("worksheet-data").textContent);
    const worklist = data.worklist;
    const status = byId("status");
    const output = byId("preview");
    const issueList = byId("issues");
    const reasonFiles = byId("reason-files");
    const downloadButton = byId("download");
    let revision = 0;
    let retained = null;
    const controls = [];
    byId("base-pin").textContent = worklist.declaration_bytes_sha256;
    byId("previous-reasons").textContent = String(data.previous_reason_sha256s.length) +
      " previous reason digests must remain available to the strict CLI; their bytes are not embedded here.";
    [
      ["Frozen original inventory",worklist.frozen_inventory_count],
      ["Original proposed claims",worklist.claim_count],
      ["Original citations",worklist.citation_count],
      ["Previously unreviewed claims",worklist.rows.filter(row=>row.declared_state===data.states[0]).length]
    ].forEach(([name,value])=>{
      const group=doc.createElement("div");
      const term=doc.createElement("dt");
      const description=doc.createElement("dd");
      term.textContent=name;description.textContent=String(value);
      group.append(term,description);byId("metrics").appendChild(group);
    });
    function invalidate(message) {
      revision += 1;
      retained = null;
      downloadButton.disabled = true;
      output.textContent = "";
      byId("amendment-pin").textContent = "";
      issueList.replaceChildren();
      reasonFiles.replaceChildren();
      status.textContent = message || "Draft changed. Prepare an exact preview again.";
    }
    function selectOf(states,value,disabled) {
      const select=doc.createElement("select");
      for (const state of states) {
        const option=doc.createElement("option");
        option.value=state;option.textContent=own(labels,state)?labels[state]:state;
        select.appendChild(option);
      }
      select.value=value;
      select.disabled=disabled;
      return select;
    }
    worklist.rows.forEach((row,i)=>{
      const article=doc.createElement("article");
      const heading=doc.createElement("h3");
      heading.textContent="Claim "+String(i+1)+" — "+row.kind;
      const text=doc.createElement("p");
      text.className="claim-text";
      text.textContent=row.text;
      const identity=doc.createElement("p");
      identity.className="muted";
      identity.textContent="Claim digest: "+row.claim_sha256+" · Original item: "+row.item_id;
      article.append(heading,text,identity);
      const locked=row.declared_state!==data.states[0];
      const state=selectOf(data.states,row.declared_state,locked);
      const stateLabel=doc.createElement("label");
      stateLabel.textContent="Human claim disposition ";
      stateLabel.appendChild(state);
      article.appendChild(stateLabel);
      const citations=[];
      row.citations.forEach((citation,j)=>{
        const field=doc.createElement("fieldset");
        const legend=doc.createElement("legend");
        legend.textContent="Citation "+String(j+1)+" — "+citation.kind;
        const pre=doc.createElement("pre");
        const source = Object.assign({},citation);
        delete source.declared_state;
        pre.textContent=JSON.stringify(source,null,2);
        const choice=selectOf(data.citation_states,citation.declared_state,locked);
        const label=doc.createElement("label");
        label.textContent="Human citation disposition ";
        label.appendChild(choice);
        field.append(legend,pre,label);
        article.appendChild(field);
        choice.addEventListener("change",()=>invalidate());
        citations.push(choice);
      });
      const reason=doc.createElement("textarea");
      reason.spellcheck=false;reason.disabled=locked;reason.maxLength=data.max_reason_bytes;
      const reasonLabel=doc.createElement("label");
      reasonLabel.textContent=locked?"Previously retained reason is not embedded.":"Private human reason (exact UTF-8 bytes)";
      reasonLabel.appendChild(reason);
      article.appendChild(reasonLabel);
      const count=doc.createElement("p");
      count.className="muted";
      count.textContent="0 new reason bytes";
      article.appendChild(count);
      reason.addEventListener("input",()=>{
        count.textContent=String(encoder.encode(reason.value).length)+" new reason bytes";
        invalidate();
      });
      state.addEventListener("change",()=>invalidate());
      controls.push({row,state,citations,reason,count,locked});
      byId("claims").appendChild(article);
    });
    byId("prepare").addEventListener("click",async()=>{
      const current=++revision;
      retained=null;downloadButton.disabled=true;reasonFiles.replaceChildren();issueList.replaceChildren();
      output.textContent="";byId("amendment-pin").textContent="";
      status.textContent="Preparing exact local amendment preview.";
      const drafts=controls.map(({row,state,citations,reason})=>({
        claim_sha256:row.claim_sha256,state:state.value,citations:citations.map(choice=>choice.value),reason:reason.value}));
      let result;
      try { result=await prepare(data,drafts); }
      catch (_) { result={ok:false,issues:["Local preview failed; inspect the original data using the CLI."],omitted:0}; }
      if (revision!==current) return;
      if (!result.ok) {
        status.textContent="No amendment prepared. Original declaration remains unchanged.";
        for (const message of result.issues) {
          const li=doc.createElement("li");li.textContent=message;issueList.appendChild(li);
        }
        if (result.omitted) {
          const li=doc.createElement("li");li.textContent=String(result.omitted)+" additional issues omitted.";
          issueList.appendChild(li);
        }
        return;
      }
      retained={result,revision:current};
      downloadButton.disabled=false;
      output.textContent=canonical(result.value);
      byId("amendment-pin").textContent="Exact amendment SHA-256: "+result.digest;
      status.textContent=String(result.value.changes.length)+" explicit claim dispositions prepared. Strict local CLI verification is required.";
      for (const note of result.reasons) {
        const group=doc.createElement("div");
        const detail=doc.createElement("p");
        detail.textContent=note.pin+" — "+String(note.bytes.length)+" bytes"+(note.reusedFromBase?" (already retained digest)":"");
        const button=doc.createElement("button");
        button.textContent="Download exact private reason";
        button.addEventListener("click",()=>{
          if (!retained || retained.revision!==revision) return;
          download("reason-"+note.pin+".txt",note.bytes,"text/plain;charset=utf-8");
        });
        group.append(detail,button);reasonFiles.appendChild(group);
      }
    });
    downloadButton.addEventListener("click",()=>{
      if (!retained || retained.revision!==revision) return;
      download("clarification-amendment.json",retained.result.bytes,"application/json");
      status.textContent="Local amendment download requested; no original declaration was modified.";
    });
    byId("clear").addEventListener("click",()=>{
      for (const entry of controls) {
        if (entry.locked) continue;
        entry.state.value=data.states[0];entry.reason.value="";entry.count.textContent="0 new reason bytes";
        for (const choice of entry.citations) choice.value=data.citation_states[0];
      }
      invalidate("Unsaved local draft cleared.");
    });
  }

  if (typeof module!=="undefined"&&module.exports) module.exports={canonical,wellFormed,prepare,start};
  else if (typeof document!=="undefined") start(document);
})(typeof globalThis!=="undefined"?globalThis:this);
