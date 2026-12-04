/* Offline comparison review. No external resources, provider calls or model instruction execution. */
(function (root) {
  "use strict";
  const encoder = new TextEncoder();
  const pin = value => typeof value === "string" && /^[0-9a-f]{64}$/.test(value);
  const states = ["unreviewed", "rejected_for_followup", "needs_more_evidence", "candidate_for_human_followup"];
  const labels = ["Unreviewed", "Reject for follow-up", "Needs more evidence", "Candidate for human follow-up"];
  const choiceFormat = "openworkgraph.delivery-advisory-customer-pilot-clarification-append-comparison-review-choices.v1";
  const templateFormat = "openworkgraph.delivery-advisory-customer-pilot-clarification-append-comparison-review-template.v1";

  function asciiString(value) {
    return JSON.stringify(value).replace(/[\u007f-\uffff]/g,
      char => "\\u" + char.charCodeAt(0).toString(16).padStart(4, "0"));
  }
  function canonical(value) {
    if (value === null) return "null";
    if (typeof value === "string") return asciiString(value);
    if (typeof value === "boolean") return value ? "true" : "false";
    if (Number.isSafeInteger(value)) return String(value);
    if (Array.isArray(value)) return "[" + value.map(canonical).join(",") + "]";
    if (value && typeof value === "object" && Object.getPrototypeOf(value) === Object.prototype) {
      return "{" + Object.keys(value).sort().map(key => asciiString(key) + ":" + canonical(value[key])).join(",") + "}";
    }
    throw Error("Unsupported canonical JSON value");
  }
  async function digest(bytes) {
    if (!root.crypto || !root.crypto.subtle) throw Error("Local SHA-256 unavailable");
    return Array.from(new Uint8Array(await root.crypto.subtle.digest("SHA-256", bytes)),
      byte => byte.toString(16).padStart(2, "0")).join("");
  }
  function validReason(value) {
    // Match the Python reason policy as closely as the browser's Unicode
    // version permits. The authoritative local CLI independently revalidates.
    if (typeof value !== "string" || !value || value.trim() !== value) return false;
    const points = Array.from(value);
    if (points.length > 1000 || encoder.encode(value).length > 4000) return false;
    return points.every(char => char === " " || !/[\p{C}\p{Z}]/u.test(char));
  }
  function exactKeys(value, keys) {
    return value && Object.getPrototypeOf(value) === Object.prototype &&
      Object.keys(value).length === keys.length &&
      keys.every(key => Object.prototype.hasOwnProperty.call(value, key));
  }
  function validateData(data) {
    if (!data || !pin(data.template_bytes_sha256) || !pin(data.comparison_sha256) ||
        !pin(data.comparison_package_sha256) || !data.template ||
        !Array.isArray(data.claims) || data.claims.length > 1000 ||
        !Number.isSafeInteger(data.maximum_choices_bytes) || data.maximum_choices_bytes < 1 ||
        data.maximum_choices_bytes > 4194304) throw Error("Invalid original workbench bindings");
    const template = data.template;
    if (template.format !== templateFormat || template.comparison_sha256 !== data.comparison_sha256 ||
        template.original_comparison_package_sha256 !== data.comparison_package_sha256 ||
        template.original_claim_occurrence_count !== data.claims.length ||
        template.execution_authorized !== false ||
        template.explicit_occurrence_disposition_required !== true ||
        !Array.isArray(template.claims) || template.claims.length !== data.claims.length)
      throw Error("Original exact blank worksheet differs");
    const seen = new Set();
    for (let i = 0; i < data.claims.length; i++) {
      const row = data.claims[i], blank = template.claims[i];
      if (!row || !blank || !/^R\d{2}-(?:J\d{2}|X)-C\d{2}$/.test(row.claim_reference) ||
          seen.has(row.claim_reference) || !pin(row.exact_claim_sha256) ||
          blank.claim_reference !== row.claim_reference || blank.exact_claim_sha256 !== row.exact_claim_sha256 ||
          blank.disposition !== null || blank.review_reason !== null ||
          typeof row.untrusted_model_text !== "string" ||
          !Array.isArray(row.reference_aliases) || !row.reference_aliases.every(ref => typeof ref === "string"))
        throw Error("Exact original claim roster differs");
      seen.add(row.claim_reference);
    }
    return template;
  }
  async function prepare(data, drafts, hasher = digest) {
    const issues = [];
    let omitted = 0;
    function issue(message) {
      if (issues.length < 50) issues.push(message); else omitted++;
    }
    let template;
    try {
      template = validateData(data);
      if (await hasher(encoder.encode(canonical(template))) !== data.template_bytes_sha256)
        throw Error("Original blank worksheet digest differs");
    } catch (_) {
      return {ok:false, issues:["Original workbench identity or local SHA-256 could not be verified."], omitted:0};
    }
    if (!Array.isArray(drafts) || drafts.length !== template.claims.length)
      return {ok:false, issues:["Every original claim occurrence must be explicitly accounted for."], omitted:0};
    const claims = [];
    for (let i = 0; i < template.claims.length; i++) {
      const original = template.claims[i], row = drafts[i], prefix = original.claim_reference + ": ";
      if (!exactKeys(row, ["claim_reference", "exact_claim_sha256", "disposition", "review_reason"]) ||
          row.claim_reference !== original.claim_reference || row.exact_claim_sha256 !== original.exact_claim_sha256) {
        issue(prefix + "Original occurrence identity or order differs."); continue;
      }
      if (!states.includes(row.disposition)) {
        issue(prefix + "Choose an explicit disposition, including unreviewed if appropriate."); continue;
      }
      if (row.disposition === states[0] ? row.review_reason !== null : !validReason(row.review_reason)) {
        issue(prefix + "Unreviewed requires no reason; other states need a bounded single-line private reason.");
        continue;
      }
      claims.push({...row});
    }
    if (issues.length || omitted) return {ok:false, issues, omitted};
    const value = {format:choiceFormat, review_template_bytes_sha256:data.template_bytes_sha256, claims};
    const bytes = encoder.encode(canonical(value));
    if (bytes.length > data.maximum_choices_bytes)
      return {ok:false, issues:["Complete private choices file exceeds the byte limit."], omitted:0};
    let sha;
    try { sha = await hasher(bytes); } catch (_) { sha = null; }
    if (!pin(sha)) return {ok:false, issues:["Local SHA-256 failed; use the authoritative CLI."], omitted:0};
    return {ok:true, value, bytes, digest:sha, authoritative:false};
  }


  const checkpointFormat = "openworkgraph.delivery-advisory-customer-pilot-clarification-append-comparison-review-checkpoint.v1";
  async function verifiedTemplate(data, hasher) {
    const template = validateData(data);
    if (await hasher(encoder.encode(canonical(template))) !== data.template_bytes_sha256)
      throw Error("Exact original worksheet digest differs");
    return template;
  }
  function checkpointRows(template, drafts) {
    if (!Array.isArray(drafts) || drafts.length !== template.claims.length)
      throw Error("Complete original occurrence roster required");
    return drafts.map((row, i) => {
      const original = template.claims[i];
      if (!exactKeys(row, ["claim_reference", "exact_claim_sha256", "disposition", "review_reason"]) ||
          row.claim_reference !== original.claim_reference || row.exact_claim_sha256 !== original.exact_claim_sha256)
        throw Error("Exact ordered occurrence identity required");
      if (row.disposition !== "" && !states.includes(row.disposition))
        throw Error("Invalid draft disposition");
      if (row.review_reason !== null && !validReason(row.review_reason))
        throw Error("Draft reason must be bounded and single-line");
      if (row.disposition === states[0] && row.review_reason !== null)
        throw Error("Clear the reason before marking a claim unreviewed");
      return {...row};
    });
  }
  async function prepareCheckpoint(data, drafts, hasher = digest) {
    // A checkpoint is deliberately not the authoritative choices format.
    // Unresolved states and missing reasons remain incomplete.
    const template = await verifiedTemplate(data, hasher);
    const claims = checkpointRows(template, drafts);
    const value = {format:checkpointFormat, review_template_bytes_sha256:data.template_bytes_sha256,
      comparison_sha256:data.comparison_sha256, comparison_package_sha256:data.comparison_package_sha256,
      claims, incomplete_draft_not_a_declaration:true};
    const bytes = encoder.encode(canonical(value));
    if (bytes.length > data.maximum_choices_bytes) throw Error("Checkpoint exceeds byte budget");
    const sha = await hasher(bytes);
    if (!pin(sha)) throw Error("Local SHA-256 unavailable");
    return {value, bytes, digest:sha, authoritative:false};
  }
  async function restore(data, bytes, expected, hasher = digest) {
    if (!(bytes instanceof Uint8Array) || bytes.length < 1 ||
        bytes.length > data.maximum_choices_bytes || !pin(expected) ||
        await hasher(bytes) !== expected) throw Error("Exact independently recorded local file digest required");
    const text = new TextDecoder("utf-8", {fatal:true, ignoreBOM:true}).decode(bytes);
    const value = JSON.parse(text);
    // Canonical equality rejects duplicate keys, surrounding prose,
    // a BOM, extra whitespace and noncanonical JSON representation.
    if (canonical(value) !== text) throw Error("Exact canonical local file required");
    const template = await verifiedTemplate(data, hasher);
    if (value.format === choiceFormat) {
      if (!exactKeys(value, ["format", "review_template_bytes_sha256", "claims"]) ||
          value.review_template_bytes_sha256 !== data.template_bytes_sha256)
        throw Error("Choices bind a different worksheet");
      const rebuilt = await prepare(data, value.claims, hasher);
      if (!rebuilt.ok || rebuilt.digest !== expected || canonical(rebuilt.value) !== text)
        throw Error("Invalid original choices file");
      return {claims:value.claims, complete:true, digest:expected};
    }
    if (!exactKeys(value, ["format", "review_template_bytes_sha256", "comparison_sha256",
          "comparison_package_sha256", "claims", "incomplete_draft_not_a_declaration"]) ||
        value.format !== checkpointFormat || value.review_template_bytes_sha256 !== data.template_bytes_sha256 ||
        value.comparison_sha256 !== data.comparison_sha256 ||
        value.comparison_package_sha256 !== data.comparison_package_sha256 ||
        value.incomplete_draft_not_a_declaration !== true)
      throw Error("Checkpoint binds a different original workbench");
    const claims = checkpointRows(template, value.claims);
    const rebuilt = await prepareCheckpoint(data, claims, hasher);
    if (rebuilt.digest !== expected || canonical(rebuilt.value) !== text)
      throw Error("Exact checkpoint reconstruction differs");
    return {claims, complete:false, digest:expected};
  }
  function resolveReference(context, alias) {
    if (!context || !Array.isArray(context.reference_roster) || !context.reference_roster.includes(alias))
      throw Error("Evidence reference is outside this handoff");
    if (alias === "S") return {reference:"S", verification_level:context.verification_level,
      original:context.original, selected:context.selected, omitted:context.omitted,
      previous_session_count:context.previous_session_count, new_session_count:context.new_session_count,
      next_session_count:context.next_session_count,
      remaining_session_capacity_after_append:context.remaining_session_capacity_after_append};
    for (const job of context.jobs) {
      if (job.reference === alias) return job;
      for (const occurrence of job.occurrences || []) if (occurrence.reference === alias) return occurrence;
    }
    throw Error("Exact scoped evidence reference is absent");
  }

  function mount(document, data) {
    const target = document.getElementById("claims");
    const summary = document.getElementById("summary");
    const status = document.getElementById("status");
    const issueList = document.getElementById("issues");
    const filter = document.getElementById("response-filter");
    const stateFilter = document.getElementById("state-filter");
    const button = document.getElementById("download");
    const digestOutput = document.getElementById("digest");
    const evidence = document.getElementById("evidence");
    const copy = document.getElementById("copy");
    const checkpoint = document.getElementById("checkpoint");
    const restoreButton = document.getElementById("restore");
    const restoreFile = document.getElementById("restore-file");
    const restorePin = document.getElementById("restore-pin");
    function element(tag, value, parent) {
      const node = document.createElement(tag);
      if (value !== undefined) node.textContent = value;
      if (parent) parent.appendChild(node);
      return node;
    }
    try { validateData(data); }
    catch (_) { status.textContent = "Invalid workbench data. Re-export using the local CLI."; return; }
    const forms = [];
    const responses = [...new Set(data.claims.map(row => row.response_reference))];
    for (const response of responses) {
      const option = element("option", response, filter); option.value = response;
    }
    for (const row of data.claims) {
      const article = element("article", undefined, target);
      element("h3", row.claim_reference + " · " + row.claim_kind, article);
      element("p", "Evidence aliases: " + row.reference_aliases.join(", "), article);
      const references = element("details", undefined, article);
      element("summary", "Inspect referenced retained evidence", references);
      for (const alias of row.reference_aliases) {
        element("h4", alias, references);
        const pre = element("pre", undefined, references);
        try { pre.textContent = JSON.stringify(resolveReference(data.evidence_context, alias), null, 2); }
        catch (_) { pre.textContent = "Reference unavailable. Re-export the original handoff."; }
      }
      const text = element("p", row.untrusted_model_text, article); text.className = "untrusted";
      const disclosure = element("details", undefined, article);
      element("summary", "Exact claim digest and grouping", disclosure);
      element("code", row.exact_claim_sha256, disclosure);
      element("p", "Identical bytes in other responses: " + row.repeated_claim_occurrence_count, disclosure);
      const selectLabel = element("label", "Disposition for " + row.claim_reference, article);
      const select = element("select", undefined, selectLabel);
      let option = element("option", "Choose explicitly…", select); option.value = "";
      states.forEach((state, index) => {
        option = element("option", labels[index], select); option.value = state;
      });
      const reasonLabel = element("label", "Private review reason (one line, required except unreviewed)", article);
      const reason = element("textarea", undefined, reasonLabel);
      reason.rows = 2; reason.maxLength = 2000; reason.disabled = true;
      const form = {row, article, select, reason}; forms.push(form);
      select.addEventListener("change", () => {
        reason.disabled = !select.value || select.value === states[0];
        // Never silently erase a previous reason when changing a choice.
        update();
      });
      reason.addEventListener("input", update);
      const clear = element("button", "Clear private reason", article);
      clear.type = "button";
      clear.addEventListener("click", () => { reason.value = ""; update(); });
    }
    // Read-only evidence view is text, never HTML or executable markup.
    evidence.textContent = JSON.stringify(data.evidence_context, null, 2);
    function draft(form) {
      return {claim_reference:form.row.claim_reference, exact_claim_sha256:form.row.exact_claim_sha256,
        disposition:form.select.value, review_reason:form.reason.value === "" ? null : form.reason.value};
    }
    let generation = 0, lastPrepared = null;
    function update() {
      generation++;
      lastPrepared = null;
      digestOutput.textContent = "";
      copy.disabled = true;
      issueList.replaceChildren();
      let explicit = 0, reviewed = 0, visible = 0;
      for (const form of forms) {
        const value = draft(form);
        if (states.includes(value.disposition)) explicit++;
        if (value.disposition && value.disposition !== states[0]) reviewed++;
        const showResponse = !filter.value || filter.value === form.row.response_reference;
        const showState = !stateFilter.value || (stateFilter.value === "unresolved" ? !value.disposition :
          stateFilter.value === value.disposition);
        form.article.hidden = !(showResponse && showState);
        if (!form.article.hidden) visible++;
      }
      summary.textContent = explicit + " / " + forms.length + " explicitly dispositioned · " +
        reviewed + " marked for human disposition · " + visible + " visible";
      status.textContent = "Choices remain local and unsaved. Filtered claims are still required.";
      button.disabled = explicit !== forms.length;
    }
    filter.addEventListener("change", update);
    stateFilter.addEventListener("change", update);
    button.addEventListener("click", async () => {
      const current = generation;
      button.disabled = true;
      status.textContent = "Preparing local canonical choices…";
      const result = await prepare(data, forms.map(draft));
      if (current !== generation) return;
      button.disabled = false;
      issueList.replaceChildren();
      if (!result.ok) {
        for (const issue of result.issues) element("li", issue, issueList);
        if (result.omitted) element("li", result.omitted + " additional issues.", issueList);
        status.textContent = "No file generated. Resolve the listed issues.";
        return;
      }
      lastPrepared = result;
      digestOutput.textContent = result.digest;
      copy.disabled = false;
      download(result.bytes, "private-comparison-human-review-choices.json");
      status.textContent = "Download requested. Save privately, verify the SHA-256, then use declaration-export. Not an approved review.";
    });
    function download(bytes, name) {
      const url = root.URL.createObjectURL(new Blob([bytes], {type:"application/json"}));
      const link = element("a", "Download private file", document.body);
      link.href = url; link.download = name;
      link.click(); link.remove();
      root.setTimeout(() => root.URL.revokeObjectURL(url), 1000);
    }
    checkpoint.addEventListener("click", async () => {
      const current = generation;
      checkpoint.disabled = true;
      status.textContent = "Preparing a private incomplete checkpoint…";
      try {
        const result = await prepareCheckpoint(data, forms.map(draft));
        if (current !== generation) return;
        lastPrepared = result;
        digestOutput.textContent = result.digest; copy.disabled = false;
        download(result.bytes, "private-comparison-review-checkpoint.json");
        status.textContent = "Checkpoint download requested. This file is not a declaration or valid final choices.";
      } catch (_) {
        if (current === generation) status.textContent = "Checkpoint refused; check reason text and local hashing.";
      } finally { checkpoint.disabled = false; }
    });
    restoreButton.addEventListener("click", async () => {
      const file = restoreFile.files && restoreFile.files[0];
      if (!file || file.size < 1 || file.size > data.maximum_choices_bytes || !pin(restorePin.value)) {
        status.textContent = "Choose a bounded local file and enter its independently recorded SHA-256.";
        return;
      }
      const current = generation;
      restoreButton.disabled = true;
      try {
        const result = await restore(data, new Uint8Array(await file.arrayBuffer()), restorePin.value);
        if (current !== generation) return;
        if (!root.confirm("Replace all unsaved workbench choices with this verified local file?")) return;
        for (let i = 0; i < forms.length; i++) {
          const form = forms[i], row = result.claims[i];
          form.select.value = row.disposition;
          form.reason.value = row.review_reason === null ? "" : row.review_reason;
          form.reason.disabled = !row.disposition || row.disposition === states[0];
        }
        update();
        status.textContent = result.complete ? "Exact local choices loaded; no declaration has been retained." :
          "Exact incomplete checkpoint loaded; unresolved claims remain unresolved.";
      } catch (_) {
        if (current === generation) status.textContent = "Restore refused. No choices changed.";
      } finally { restoreButton.disabled = false; }
    });
    copy.addEventListener("click", async () => {
      const prepared = lastPrepared;
      if (!prepared) return;
      try {
        await root.navigator.clipboard.writeText(prepared.digest);
        if (prepared === lastPrepared) status.textContent = "Digest copied; choices remain private.";
      } catch (_) { status.textContent = "Clipboard unavailable; select and copy the displayed digest manually."; }
    });
    update();
  }
  const api = {canonical, validReason, validateData, prepare, prepareCheckpoint, restore, resolveReference, mount};
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else if (root.document) {
    try { mount(root.document, JSON.parse(root.document.getElementById("workbench-data").textContent)); }
    catch (_) { root.document.getElementById("status").textContent = "Invalid workbench. Re-export locally."; }
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
