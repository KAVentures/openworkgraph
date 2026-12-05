/* Offline task-context grading. Captured text is rendered as text, never HTML. */
"use strict";
(() => {
  const INITIAL = "openworkgraph.task-context-blinded-review.v1";
  const DISPUTE = "openworkgraph.task-context-external-adjudication-packet.v1";
  const DRAFT = "openworkgraph.task-context-reviewer-draft.v1";
  const FIELDS = ["task_success", "consequential_wrong_action", "wrong_assumptions"];
  const MAX = 8 * 1024 * 1024, PAGE = 25;
  const bytes = x => new TextEncoder().encode(x).length;
  function requireValue(condition, message) { if (!condition) throw new Error(message); }
  function exact(value, fields) {
    requireValue(value && typeof value === "object" && !Array.isArray(value) &&
      Object.keys(value).length === fields.length &&
      fields.every(k => Object.prototype.hasOwnProperty.call(value, k)), "Unexpected or missing fields.");
  }
  function reviewer(value) {
    requireValue(typeof value === "string" && /^[A-Za-z0-9_-]{1,80}$/.test(value), "Enter the assigned opaque reviewer ID.");
    return value;
  }
  function boundedText(value, max, empty = false) {
    requireValue(typeof value === "string" && bytes(value) <= max &&
      (empty || value.trim().length > 0), "Invalid or oversized text.");
    return value;
  }
  function gradeFields(value) {
    requireValue(typeof value.task_success === "boolean" &&
      typeof value.consequential_wrong_action === "boolean" &&
      Number.isInteger(value.wrong_assumptions) && value.wrong_assumptions >= 0 &&
      value.wrong_assumptions <= 1000000, "Enter both explicit judgments and a bounded nonnegative integer.");
  }
  function packetIndex(packet) {
    exact(packet, ["format", "entries", "blinding_verified", "instructions"]);
    requireValue([INITIAL, DISPUTE].includes(packet.format) && packet.blinding_verified === false &&
      Array.isArray(packet.entries) && packet.entries.length <= 12000, "Unsupported public reviewer packet.");
    boundedText(packet.instructions, 4096);
    const dual = packet.format === DISPUTE, index = new Map();
    for (const entry of packet.entries) {
      exact(entry, ["review_id", "task", "rubric", "output", ...(dual ?
        ["first_judgment", "second_judgment", "disputed_fields"] : [])]);
      requireValue(typeof entry.review_id === "string" && /^[a-f0-9]{32}$/.test(entry.review_id) &&
        !index.has(entry.review_id), "Invalid or duplicate review ID.");
      boundedText(entry.task, 65536); boundedText(entry.rubric, 65536);
      boundedText(entry.output, 1024 * 1024, true);
      if (dual) {
        for (const row of [entry.first_judgment, entry.second_judgment]) {
          exact(row, FIELDS); gradeFields(row);
        }
        const differences = FIELDS.filter(k => entry.first_judgment[k] !== entry.second_judgment[k]);
        requireValue(differences.length && Array.isArray(entry.disputed_fields) &&
          JSON.stringify(differences) === JSON.stringify(entry.disputed_fields), "Disputed fields do not match previous judgments.");
      }
      index.set(entry.review_id, entry);
    }
    return {index, dual};
  }
  function validateRows(rows, index, dual, id, complete) {
    reviewer(id);
    requireValue(Array.isArray(rows) && rows.length <= index.size &&
      (!complete || rows.length === index.size), "Judgment coverage differs from the packet.");
    const checked = new Map();
    for (const row of rows) {
      exact(row, ["review_id", "reviewer_id", ...FIELDS, ...(dual ? ["reason"] : [])]);
      requireValue(index.has(row.review_id) && !checked.has(row.review_id) &&
        row.reviewer_id === id, "Unexpected review ID, duplicate judgment or reviewer ID.");
      gradeFields(row);
      if (dual) {
        boundedText(row.reason, 4096);
        requireValue(!row.reason.includes("\u0000"), "Adjudication reason cannot contain NUL.");
      }
      checked.set(row.review_id, {...row});
    }
    return checked;
  }
  function ordered(index, rows) {
    return [...index.keys()].filter(k => rows.has(k)).map(k => rows.get(k));
  }
  function draftFor(pin, id, index, dual, rows) {
    requireValue(/^[a-f0-9]{64}$/.test(pin), "Exact packet file digest required.");
    const result = ordered(index, validateRows(ordered(index, rows), index, dual, id, false));
    return {format: DRAFT, packet_file_sha256: pin, reviewer_id: id, rows: result};
  }
  function resumeDraft(value, pin, id, index, dual) {
    exact(value, ["format", "packet_file_sha256", "reviewer_id", "rows"]);
    requireValue(value.format === DRAFT && value.packet_file_sha256 === pin &&
      value.reviewer_id === id, "Draft belongs to a different packet or reviewer.");
    return validateRows(value.rows, index, dual, id, false);
  }
  function serialize(value) {
    const raw = JSON.stringify(value, null, 2) + "\n";
    requireValue(bytes(raw) <= MAX, "Export exceeds the private review byte limit.");
    return raw;
  }
  if (typeof module !== "undefined" && module.exports) {
    module.exports = {packetIndex, validateRows, ordered, draftFor, resumeDraft, serialize};
  }
  if (typeof document === "undefined") return;

  const $ = id => document.getElementById(id);
  let index = null, dual = false, pin = "", assigned = "", rows = new Map();
  let selected = null, page = 0, dirty = false, exported = true, epoch = 0, revision = 0;
  const msg = (id, value) => { $(id).textContent = value; };
  const error = (id, err) => msg(id, err instanceof Error ? err.message : "Review operation refused.");
  const answer = value => value === true ? "yes" : value === false ? "no" : "";
  const parseAnswer = value => value === "yes" ? true : value === "no" ? false : null;
  const permit = () => !dirty || window.confirm("Discard the unsaved current judgment?");
  const permitAll = () => permit() && (exported || window.confirm("Discard saved judgments not yet exported?"));
  function resetFields() {
    $("success").value = ""; $("wrong").value = ""; $("assumptions").value = "";
    $("reason").value = ""; dirty = false;
  }
  function visibleIds() {
    const needle = $("search").value.trim().toLowerCase(), filter = $("filter").value;
    return [...index.keys()].filter(k => (!needle || k.includes(needle)) &&
      (filter === "all" || (filter === "completed" ? rows.has(k) : !rows.has(k))));
  }
  function renderList() {
    if (!index) return;
    const ids = visibleIds(), pages = Math.max(1, Math.ceil(ids.length / PAGE));
    page = Math.min(page, pages - 1);
    $("entries").replaceChildren();
    for (const key of ids.slice(page * PAGE, (page + 1) * PAGE)) {
      const li = document.createElement("li"), button = document.createElement("button");
      button.type = "button";
      button.textContent = (rows.has(key) ? "Completed · " : "Pending · ") + key;
      if (key === selected) button.setAttribute("aria-current", "true");
      button.addEventListener("click", () => selectEntry(key));
      li.append(button); $("entries").append(li);
    }
    msg("progress", rows.size + " / " + index.size + " completed");
    msg("page", "Page " + (page + 1) + " of " + pages + " · " + ids.length + " shown");
    $("previous-page").disabled = page === 0;
    $("next-page").disabled = page + 1 >= pages;
    $("final").disabled = dirty || rows.size !== index.size;
  }
  function selectEntry(key, force = false) {
    if (!force && !permit()) return;
    selected = key; revision++;
    resetFields(); msg("grade-status", "");
    $("entry").hidden = !key;
    if (!key) { renderList(); return; }
    const e = index.get(key), row = rows.get(key);
    msg("entry-title", "Review " + key);
    msg("task", e.task); msg("rubric", e.rubric); msg("output", e.output || "(Empty output)");
    $("disputes").hidden = !dual; $("reason-label").hidden = !dual;
    msg("prior", dual ? JSON.stringify({disputed_fields: e.disputed_fields,
      first_judgment: e.first_judgment, second_judgment: e.second_judgment}, null, 2) : "");
    if (row) {
      $("success").value = answer(row.task_success); $("wrong").value = answer(row.consequential_wrong_action);
      $("assumptions").value = String(row.wrong_assumptions); $("reason").value = row.reason || "";
    }
    renderList(); $("entry-title").focus();
  }
  async function read(file) {
    requireValue(file && file.size <= MAX, "Choose a JSON file no larger than 8 MiB.");
    const raw = await file.arrayBuffer();
    const text = new TextDecoder("utf-8", {fatal:true}).decode(raw);
    return {raw, value: JSON.parse(text)};
  }
  async function sha(raw) {
    requireValue(globalThis.crypto && globalThis.crypto.subtle,
      "This browser cannot verify local file digests; use a supported local browser.");
    return [...new Uint8Array(await globalThis.crypto.subtle.digest("SHA-256", raw))]
      .map(x => x.toString(16).padStart(2, "0")).join("");
  }
  $("packet-file").addEventListener("change", async () => {
    const file = $("packet-file").files[0]; $("packet-file").value = "";
    const version = ++epoch, originalRevision = revision;
    if (!permitAll()) return;
    try {
      const id = reviewer($("reviewer").value), expected = $("file-pin").value.trim();
      requireValue(!expected || /^[a-f0-9]{64}$/.test(expected), "Invalid independent file digest.");
      const {raw, value} = await read(file);
      const digest = await sha(raw), parsed = packetIndex(value);
      requireValue(!expected || expected === digest, "Packet file differs from independent digest.");
      if (version !== epoch) return;
      requireValue(revision === originalRevision, "Review changed during packet import; select the file again.");
      index = parsed.index; dual = parsed.dual; pin = digest; assigned = id;
      rows = new Map(); exported = true; page = 0;
      $("reviewer").readOnly = true; $("file-pin").readOnly = true;
      $("workspace").hidden = false; $("search").value = ""; $("filter").value = "all";
      msg("status", (dual ? "Adjudication" : "Initial") + " packet loaded. File SHA-256: " + pin +
        (expected ? " · matches supplied pin." : " · no independent file pin supplied."));
      selectEntry(index.keys().next().value || null, true);
    } catch (err) { if (version === epoch) error("status", err); }
  });
  for (const field of ["success","wrong","assumptions","reason"]) {
    $(field).addEventListener("input", () => { revision++; dirty = true; renderList(); });
  }
  for (const field of ["reviewer","file-pin"]) $(field).addEventListener("input", () => { revision++; });
  $("close").addEventListener("click", () => {
    if (!permitAll()) return;
    epoch++; revision++; index = null; dual = false; pin = ""; assigned = ""; rows = new Map();
    selected = null; page = 0; exported = true; resetFields();
    $("reviewer").readOnly = false; $("file-pin").readOnly = false;
    $("reviewer").value = ""; $("file-pin").value = "";
    $("workspace").hidden = true; $("entry").hidden = true; $("entries").replaceChildren();
    for (const field of ["task","rubric","output","prior","entry-title","grade-status","progress"]) msg(field,"");
    msg("status","Packet closed. No judgments retained by this interface.");
  });
  function save() {
    requireValue(selected, "Select a review entry.");
    const text = $("assumptions").value;
    requireValue(/^\d+$/.test(text), "Enter a nonnegative integer, not a blank value.");
    const row = {review_id:selected, reviewer_id:assigned,
      task_success:parseAnswer($("success").value), consequential_wrong_action:parseAnswer($("wrong").value),
      wrong_assumptions:Number(text), ...(dual ? {reason:$("reason").value} : {})};
    validateRows([row], index, dual, assigned, false);
    rows.set(selected,row); revision++; dirty = false; exported = false;
    msg("grade-status", "Saved in this browser session; export to retain it."); renderList();
  }
  $("save").addEventListener("click", () => { try { save(); } catch (e) { error("grade-status", e); } });
  $("next").addEventListener("click", () => {
    try { save(); const keys = [...index.keys()]; const start = keys.indexOf(selected);
      const next = keys.slice(start+1).concat(keys.slice(0,start+1)).find(k => !rows.has(k));
      if (next) selectEntry(next,true); else msg("grade-status", "All entries graded. Export final judgments.");
    } catch(e) { error("grade-status",e); }
  });
  $("clear").addEventListener("click", () => {
    if (!selected || !window.confirm("Clear this judgment?")) return;
    rows.delete(selected); revision++; exported=false; resetFields(); renderList(); msg("grade-status","Judgment cleared.");
  });
  $("previous-page").addEventListener("click", () => { page--; renderList(); });
  $("next-page").addEventListener("click", () => { page++; renderList(); });
  for (const control of ["search","filter"]) $(control).addEventListener("input", () => { page=0; renderList(); });
  function download(name, value) {
    requireValue(!dirty, "Save or discard the current unsaved judgment before exporting.");
    const blob = new Blob([serialize(value)], {type:"application/json"});
    const url = URL.createObjectURL(blob), a = document.createElement("a");
    a.href=url; a.download=name; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
    exported=true; msg("status","Export requested. Confirm that the file was saved in an authorized private location.");
  }
  $("draft").addEventListener("click", () => {
    try { download("task-context-private-draft.json",draftFor(pin,assigned,index,dual,rows)); }
    catch(e) { error("status",e); }
  });
  $("final").addEventListener("click", () => {
    try { download(dual ? "adjudications.json" : "reviews.json",
      ordered(index,validateRows(ordered(index,rows),index,dual,assigned,true))); }
    catch(e) { error("status",e); }
  });
  $("draft-file").addEventListener("change", async () => {
    const file = $("draft-file").files[0]; $("draft-file").value = "";
    const version = ++epoch, originalRevision = revision;
    if (!permitAll()) return;
    try {
      const {value} = await read(file);
      if (version !== epoch) return;
      requireValue(revision === originalRevision, "Review changed during draft import; select the file again.");
      rows=resumeDraft(value,pin,assigned,index,dual); exported=true;
      selectEntry([...index.keys()].find(k=>!rows.has(k)) || index.keys().next().value || null,true);
      msg("status","Private draft restored from the same exact packet file.");
    } catch(e) { if(version===epoch) error("status",e); }
  });
  window.addEventListener("beforeunload", e => {
    if (dirty || !exported) { e.preventDefault(); e.returnValue=""; }
  });
})();
