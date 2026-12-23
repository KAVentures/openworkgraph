/* Private source-profile difference review. No network or automatic storage. */
(function(root) {
  "use strict";
  const FORMAT = "openworkgraph.delivery-advisory-profile-branch-review";
  const scopeFormat = FORMAT + "-scope.v1";
  const choicesFormat = FORMAT + "-choices.v1";
  const checkpointFormat = FORMAT + "-checkpoint.v1";
  const dataFormat = FORMAT + "-workbench.v1";
  const states = ["unreviewed", "difference_noted", "needs_independent_source_check",
    "needs_separate_human_clarification"];
  const stateLabels = ["Explicitly unreviewed", "Difference noted",
    "Needs independent source check", "Needs separate human clarification"];
  const encoder = new TextEncoder();
  const pin = x => typeof x === "string" && /^[a-f0-9]{64}$/.test(x);
  const object = x => x !== null && typeof x === "object" &&
    Object.getPrototypeOf(x) === Object.prototype;
  const exact = (x, fields) => object(x) &&
    Object.keys(x).length === fields.length &&
    fields.every(key => Object.prototype.hasOwnProperty.call(x, key));
  const integer = (x, min, max) => Number.isSafeInteger(x) && x >= min && x <= max;
  const ref = x => typeof x === "string" && /^D[0-9]{4}$/.test(x) &&
    integer(Number(x.slice(1)), 1, 1920);
  const ascii = x => JSON.stringify(x).replace(/[\u007f-\uffff]/g,
    char => "\\u" + char.charCodeAt(0).toString(16).padStart(4, "0"));
  function canonical(x) {
    if (x === null) return "null";
    if (typeof x === "string") return ascii(x);
    if (typeof x === "boolean" || Number.isSafeInteger(x)) return String(x);
    if (Array.isArray(x)) return "[" + x.map(canonical).join(",") + "]";
    if (object(x)) return "{" + Object.keys(x).sort().map(key =>
      ascii(key) + ":" + canonical(x[key])).join(",") + "}";
    throw Error("Unsupported canonical JSON value");
  }
  async function digest(bytes) {
    if (!root.crypto || !root.crypto.subtle) throw Error("Local SHA-256 unavailable");
    const result = await root.crypto.subtle.digest("SHA-256", bytes);
    return Array.from(new Uint8Array(result), x => x.toString(16).padStart(2, "0")).join("");
  }
  function validReason(x) {
    return typeof x === "string" && x.length > 0 && x.trim() === x &&
      Array.from(x).length <= 500 &&
      Array.from(x).every(char => char === " " || !/[\p{C}\p{Z}]/u.test(char));
  }
  function orderedOrdinals(x, selected) {
    return Array.isArray(x) && x.every((v, i) =>
      selected.includes(v) && (i === 0 || v > x[i - 1]));
  }
  function validateData(data) {
    if (!exact(data, ["format", "scope", "scope_bytes_sha256",
        "maximum_choices_bytes", "execution_authorized"]) ||
      data.format !== dataFormat || !pin(data.scope_bytes_sha256) ||
      !integer(data.maximum_choices_bytes, 1, 2097152) ||
      data.execution_authorized !== false) throw Error("Invalid private workbench data");
    const scope = data.scope;
    if (!object(scope) || scope.format !== scopeFormat ||
      !pin(scope.branch_review_scope_sha256) || !pin(scope.branch_comparison_sha256) ||
      !integer(scope.original_difference_row_count, 1, 1920) ||
      !integer(scope.selected_difference_row_count, 1, 128) ||
      !integer(scope.omitted_difference_row_count, 0, 1920) ||
      scope.original_difference_row_count !== scope.selected_difference_row_count +
        scope.omitted_difference_row_count ||
      scope.explicit_selection_is_not_approval !== true ||
      scope.execution_authorized !== false || scope.binding_change_authorized !== false ||
      !Array.isArray(scope.rows) || scope.rows.length !== scope.selected_difference_row_count ||
      !Array.isArray(scope.selected_references) ||
      scope.selected_references.length !== scope.rows.length)
      throw Error("Invalid exact retained review scope");
    const selected = scope.selected_profile_ordinals;
    if (!Array.isArray(selected) || selected.length < 2 || selected.length > 16 ||
      !selected.every((x, i) => integer(x, 1, 64) && (i === 0 || x > selected[i-1])))
      throw Error("Invalid selected profile ordinals");
    let previous = "";
    for (let i = 0; i < scope.rows.length; i++) {
      const row = scope.rows[i];
      if (!exact(row, ["reference", "comparison_row_sha256", "flag", "kind",
          "present_profile_ordinals", "absent_profile_ordinals", "exact_binding_groups",
          "binding_kinds"]) || !ref(row.reference) || row.reference <= previous ||
        scope.selected_references[i] !== row.reference || !pin(row.comparison_row_sha256) ||
        typeof row.flag !== "string" || !/^--[a-z0-9-]+$/.test(row.flag) ||
        !["different", "absent", "different_and_absent"].includes(row.kind) ||
        !orderedOrdinals(row.present_profile_ordinals, selected) ||
        !orderedOrdinals(row.absent_profile_ordinals, selected) ||
        !row.present_profile_ordinals.length ||
        !Array.isArray(row.exact_binding_groups) || !row.exact_binding_groups.length ||
        !row.exact_binding_groups.every(g => g.length && orderedOrdinals(g, selected)) ||
        !Array.isArray(row.binding_kinds) || !row.binding_kinds.length ||
        !row.binding_kinds.every(k => ["path", "pin", "positive_int", "enum"].includes(k)))
        throw Error("Invalid exact difference row");
      const membership = [...row.present_profile_ordinals, ...row.absent_profile_ordinals]
        .sort((a, b) => a - b);
      const groups = row.exact_binding_groups.flat().sort((a, b) => a - b);
      if (membership.join(",") !== selected.join(",") ||
        groups.join(",") !== row.present_profile_ordinals.join(","))
        throw Error("Invalid profile membership partition");
      const different = row.exact_binding_groups.length > 1;
      const absent = row.absent_profile_ordinals.length > 0;
      const expectedKind = different && absent ? "different_and_absent" :
        different ? "different" : absent ? "absent" : null;
      if (row.kind !== expectedKind) throw Error("Difference category mismatch");
      previous = row.reference;
    }
    return scope;
  }
  async function verified(data, hasher = digest) {
    const scope = validateData(data);
    if (await hasher(encoder.encode(canonical(scope))) !== data.scope_bytes_sha256)
      throw Error("Exact retained scope bytes changed");
    const body = {...scope};
    delete body.branch_review_scope_sha256;
    if (await hasher(encoder.encode(canonical(body))) !== scope.branch_review_scope_sha256)
      throw Error("Exact retained scope report digest changed");
    return scope;
  }
  function blank(scope) {
    return scope.rows.map(row => ({reference: row.reference,
      comparison_row_sha256: row.comparison_row_sha256, state: null, private_reason: null}));
  }
  function validateDrafts(scope, drafts, incomplete = false) {
    if (!Array.isArray(drafts) || drafts.length !== scope.rows.length)
      throw Error("Every exact selected difference requires one row");
    let remaining = 0;
    for (let i = 0; i < drafts.length; i++) {
      const row = drafts[i], original = scope.rows[i];
      if (!exact(row, ["reference", "comparison_row_sha256", "state", "private_reason"]) ||
        row.reference !== original.reference ||
        row.comparison_row_sha256 !== original.comparison_row_sha256)
        throw Error("Exact selected row identity or order changed");
      if (row.state === null) {
        remaining++;
        if (!incomplete || row.private_reason !== null)
          throw Error("Every selected difference requires an explicit disposition");
      } else if (!states.includes(row.state) ||
        (row.state === "unreviewed" ? row.private_reason !== null : !validReason(row.private_reason)))
        throw Error("Invalid disposition or bounded single-line private reason");
    }
    return remaining;
  }
  async function prepare(data, drafts, checkpoint = false, hasher = digest) {
    const scope = await verified(data, hasher);
    const remaining = validateDrafts(scope, drafts, checkpoint);
    const value = {format: checkpoint ? checkpointFormat : choicesFormat,
      branch_review_scope_sha256: scope.branch_review_scope_sha256, choices: drafts.map(row => ({...row}))};
    if (checkpoint) Object.assign(value, {scope_bytes_sha256: data.scope_bytes_sha256,
      unresolved_count: remaining, execution_authorized: false});
    const bytes = encoder.encode(canonical(value));
    if (bytes.length > data.maximum_choices_bytes) throw Error("Private file exceeds byte budget");
    const sha = await hasher(bytes);
    if (!pin(sha)) throw Error("Local SHA-256 unavailable");
    return {value, bytes, sha, remaining};
  }
  async function restore(data, bytes, expected, hasher = digest) {
    const scope = await verified(data, hasher);
    if (!(bytes instanceof Uint8Array) || !integer(bytes.length, 1, data.maximum_choices_bytes) ||
      !pin(expected) || await hasher(bytes) !== expected)
      throw Error("Independently retained private input digest differs");
    const text = new TextDecoder("utf-8", {fatal:true}).decode(bytes);
    const value = JSON.parse(text);
    if (canonical(value) !== text || value.branch_review_scope_sha256 !== scope.branch_review_scope_sha256)
      throw Error("Exact canonical scope-bound private input required");
    const checkpoint = value.format === checkpointFormat;
    if (checkpoint) {
      if (!exact(value, ["format", "branch_review_scope_sha256", "choices", "scope_bytes_sha256",
          "unresolved_count", "execution_authorized"]) ||
        value.scope_bytes_sha256 !== data.scope_bytes_sha256 || value.execution_authorized !== false)
        throw Error("Exact nonauthorizing private checkpoint required");
    } else if (value.format !== choicesFormat ||
      !exact(value, ["format", "branch_review_scope_sha256", "choices"]))
      throw Error("Exact final choices or checkpoint format required");
    const remaining = validateDrafts(scope, value.choices, checkpoint);
    if (checkpoint && value.unresolved_count !== remaining)
      throw Error("Checkpoint unresolved denominator changed");
    return {drafts: value.choices.map(row => ({...row})), remaining, checkpoint};
  }
  function mount(document) {
    const byId = id => document.getElementById(id);
    const status = byId("status"), digestText = byId("digest");
    const rows = byId("review-rows"), finalButton = byId("download-final");
    const checkpointButton = byId("download-checkpoint"), restoreButton = byId("restore");
    const file = byId("restore-file"), expected = byId("restore-pin");
    const replacement = byId("confirm-replacement");
    let data, scope, drafts, controls = [], busy = false, epoch = 0;
    const show = message => { status.textContent = message; };
    function node(tag, value) {
      const element = document.createElement(tag);
      if (value !== undefined) element.textContent = value;
      return element;
    }
    function sync() {
      const unresolved = drafts.filter(row => row.state === null).length;
      finalButton.disabled = busy || unresolved > 0;
      checkpointButton.disabled = busy;
      restoreButton.disabled = busy;
      show(unresolved + " of " + drafts.length + " selected rows lack explicit disposition.");
    }
    function render() {
      rows.replaceChildren();
      controls = [];
      scope.rows.forEach((row, i) => {
        const article = node("article");
        article.append(node("h2", row.reference + " · " + row.flag));
        article.append(node("p", "Difference category: " + row.kind));
        article.append(node("p", "Present profiles: " + row.present_profile_ordinals.join(", ") +
          " · Absent profiles: " + (row.absent_profile_ordinals.join(", ") || "none")));
        article.append(node("p", "Exact equality groups: " +
          row.exact_binding_groups.map(g => "[" + g.join(", ") + "]").join(" ")));
        article.append(node("code", row.comparison_row_sha256));
        const select = node("select");
        select.id = "state-" + i;
        const stateLabel = node("label", "Explicit disposition");
        stateLabel.htmlFor = select.id;
        const none = node("option", "Choose explicitly");
        none.value = "";
        select.append(none);
        states.forEach((state, index) => {
          const option = node("option", stateLabels[index]);
          option.value = state;
          select.append(option);
        });
        select.value = drafts[i].state || "";
        const reason = node("textarea");
        reason.id = "reason-" + i;
        reason.rows = 2;
        reason.value = drafts[i].private_reason || "";
        reason.disabled = drafts[i].state === null || drafts[i].state === "unreviewed";
        const reasonLabel = node("label", "Private single-line reason (required for reviewed states)");
        reasonLabel.htmlFor = reason.id;
        select.addEventListener("change", () => {
          epoch++;
          drafts[i].state = select.value || null;
          reason.disabled = drafts[i].state === null || drafts[i].state === "unreviewed";
          if (reason.disabled) reason.value = "";
          drafts[i].private_reason = reason.disabled ? null : reason.value;
          digestText.textContent = "";
          sync();
        });
        reason.addEventListener("input", () => {
          epoch++;
          drafts[i].private_reason = reason.value;
          digestText.textContent = "";
          sync();
        });
        controls.push({select, reason});
        article.append(stateLabel, select, reasonLabel, reason);
        rows.append(article);
      });
      sync();
    }
    async function run(action) {
      if (busy) return;
      busy = true;
      sync();
      try { await action(); }
      catch (_) { show("Private operation refused. Check exact scope, choices and local digest."); }
      finally { busy = false; finalButton.disabled = drafts.some(row => row.state === null);
        checkpointButton.disabled = false; restoreButton.disabled = false; }
    }
    async function download(checkpoint) {
      const before = epoch;
      const result = await prepare(data, drafts.map(row => ({...row})), checkpoint);
      if (before !== epoch) throw Error("Draft changed during export");
      const url = root.URL.createObjectURL(new Blob([result.bytes], {type:"application/json"}));
      const link = node("a");
      link.href = url;
      link.download = checkpoint ? "private-branch-review-checkpoint.json" : "private-branch-review-choices.json";
      document.body.append(link);
      link.click();
      link.remove();
      root.setTimeout(() => root.URL.revokeObjectURL(url), 1000);
      digestText.textContent = result.sha;
      show("Record this exact private file SHA-256 independently. " +
        (checkpoint ? "Checkpoint is not final choices." : "Local CLI validation remains required."));
    }
    try {
      data = JSON.parse(byId("workbench-data").textContent);
      scope = validateData(data);
      drafts = blank(scope);
      verified(data).then(() => {
        render();
        finalButton.addEventListener("click", () => run(() => download(false)));
        checkpointButton.addEventListener("click", () => run(() => download(true)));
        restoreButton.addEventListener("click", () => run(async () => {
          if (!replacement.checked || !file.files || file.files.length !== 1 ||
            file.files[0].size > data.maximum_choices_bytes) throw Error("Explicit bounded restore required");
          const before = epoch;
          const restored = await restore(data, new Uint8Array(await file.files[0].arrayBuffer()), expected.value);
          if (before !== epoch || !replacement.checked) throw Error("Restore changed during verification");
          drafts = restored.drafts;
          epoch++;
          replacement.checked = false;
          file.value = "";
          expected.value = "";
          digestText.textContent = "";
          render();
          show("Exact private input restored; no disposition inferred.");
        }));
      }).catch(() => show("Exact retained scope verification failed."));
    } catch (_) { show("Private workbench refused invalid scope."); }
  }
  const api = {canonical, digest, validReason, validateData, verified, blank, validateDrafts,
    prepare, restore, mount};
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else if (root.document) mount(root.document);
})(typeof globalThis !== "undefined" ? globalThis : this);
