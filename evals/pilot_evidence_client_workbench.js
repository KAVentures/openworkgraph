/* Fixed, offline single-capsule client workbench. Never execute source text. */
(function (root) {
  "use strict";
  const encoder = new TextEncoder();
  const byteCount = (value) => encoder.encode(value).byteLength;
  const object = (value) => value !== null && typeof value === "object" && !Array.isArray(value);
  const keys = (value, names) => object(value) &&
    Object.keys(value).length === names.length && names.every((key) => Object.prototype.hasOwnProperty.call(value, key));
  const exactOrder = (left, right) => left.length === right.length && left.every((value, i) => value === right[i]);
  const MAX_ISSUES = 50;

  function previewStructure(raw, data) {
    const issues = [];
    let omitted = 0;
    function issue(message) {
      if (issues.length < MAX_ISSUES) issues.push(message);
      else omitted += 1;
    }
    const result = () => ({ ok: issues.length === 0, issues, omitted, authoritative: false });
    if (typeof raw !== "string" || raw.length === 0) {
      issue("Provide a nonempty returned JSON value.");
      return result();
    }
    if (byteCount(raw) > data.max_response_bytes) {
      issue("Returned response exceeds the local byte budget.");
      return result();
    }
    let parsed;
    try {
      parsed = JSON.parse(raw);
    } catch (_) {
      issue("The browser could not parse the returned JSON.");
      return result();
    }
    const template = JSON.parse(data.template);
    if (!keys(parsed, ["format", "packet_sha256", "items"])) {
      issue("The response must contain exactly format, packet_sha256 and items.");
      return result();
    }
    if (parsed.format !== template.format) issue("Response format differs from the original template.");
    if (parsed.packet_sha256 !== data.packet_pin) issue("Packet digest differs from the selected capsule.");
    if (!Array.isArray(parsed.items) || parsed.items.length !== data.packet.items.length) {
      issue("The original selected item population must be retained.");
      return result();
    }
    parsed.items.forEach((row, i) => {
      const expected = data.packet.items[i];
      const prefix = "Item " + (i + 1) + ": ";
      if (!keys(row, ["item_ref", "state", "questions"])) {
        issue(prefix + "unexpected or missing item fields.");
        return;
      }
      if (row.item_ref !== expected.item_ref) issue(prefix + "original item identity or order differs.");
      if (!data.states.includes(row.state)) issue(prefix + "unsupported declared review state.");
      if (!Array.isArray(row.questions)) {
        issue(prefix + "questions must be an array.");
        return;
      }
      if (row.state === "questions_proposed" ? row.questions.length < 1 || row.questions.length > 3 : row.questions.length !== 0) {
        issue(prefix + "question count differs from the declared state.");
        return;
      }
      const allowed = expected.observations.map((observation) => observation.evidence_ref);
      const identities = new Set();
      row.questions.forEach((question, j) => {
        const label = prefix + "question " + (j + 1) + ": ";
        if (!keys(question, ["kind", "question", "evidence_refs"])) {
          issue(label + "unexpected or missing question fields.");
          return;
        }
        if (!data.question_kinds.includes(question.kind)) issue(label + "unsupported question category.");
        const text = question.question;
        if (typeof text !== "string" || text.trim() !== text || text.length === 0 ||
            byteCount(text) > data.max_question_bytes || /[\u0000-\u001f\u007f]/u.test(text)) {
          issue(label + "use bounded nonempty single-line text.");
        }
        const refs = question.evidence_refs;
        if (!Array.isArray(refs) || !refs.length || refs.length > allowed.length ||
            !exactOrder(refs, allowed.filter((ref) => refs.includes(ref)))) {
          issue(label + "evidence references must be exact, distinct, local to the item and in original order.");
        }
        const identity = JSON.stringify([question.kind, question.question, question.evidence_refs]);
        if (identities.has(identity)) issue(label + "repeated exact question.");
        identities.add(identity);
      });
    });
    return result();
  }

  function download(name, bytes, type) {
    const blob = new Blob([bytes], { type });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = name;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  async function digestBytes(bytes) {
    if (!root.crypto || !root.crypto.subtle) return null;
    const hash = await root.crypto.subtle.digest("SHA-256", bytes);
    return Array.from(new Uint8Array(hash), (byte) => byte.toString(16).padStart(2, "0")).join("");
  }

  function start(doc) {
    const byId = (id) => doc.getElementById(id);
    const data = JSON.parse(byId("workbench-data").textContent);
    const packet = data.packet;
    const textarea = byId("response-text");
    const file = byId("response-file");
    const status = byId("response-status");
    const issues = byId("response-issues");
    const digest = byId("response-digest");
    const downloadButton = byId("download-response");
    const disclosure = byId("disclosure");
    const prompt = byId("prompt");
    const promptStatus = byId("prompt-status");
    let originalFile = null;
    let retained = null;
    let revision = 0;
    let fileRead = 0;
    prompt.value = data.prompt;
    byId("packet-pin").textContent = data.packet_pin;
    byId("prompt-pin").textContent = data.prompt_bytes_sha256;
    byId("packet-json").textContent = JSON.stringify(packet, null, 2);
    byId("template-json").textContent = JSON.stringify(JSON.parse(data.template), null, 2);
    [
      ["Original inventory", packet.frozen_inventory_count],
      ["Selected items", packet.selected_item_count],
      ["Unselected items", packet.unselected_item_count],
      ["Evidence observations", packet.evidence_count],
      ["Disclosure mode", packet.mode],
      ["Prompt UTF-8 bytes", byteCount(data.prompt)]
    ].forEach(([name, value]) => {
      const group = doc.createElement("div");
      const term = doc.createElement("dt");
      const description = doc.createElement("dd");
      term.textContent = name;
      description.textContent = String(value);
      group.append(term, description);
      byId("packet-metrics").appendChild(group);
    });
    function updateDisclosure() {
      byId("copy-prompt").disabled = !disclosure.checked;
      byId("download-prompt").disabled = !disclosure.checked;
      promptStatus.textContent = disclosure.checked ?
        "Manual handoff enabled locally; no external action was performed." : "";
    }
    disclosure.addEventListener("change", updateDisclosure);
    updateDisclosure();
    byId("copy-prompt").addEventListener("click", async () => {
      if (!disclosure.checked) return;
      try {
        if (!navigator.clipboard || !navigator.clipboard.writeText) throw Error("Clipboard unavailable");
        await navigator.clipboard.writeText(data.prompt);
        promptStatus.textContent = "Prompt copied locally. Nothing was sent by this page.";
      } catch (_) {
        prompt.focus();
        prompt.select();
        promptStatus.textContent = "Clipboard unavailable. The exact prompt is selected for manual copy.";
      }
    });
    byId("download-prompt").addEventListener("click", () => {
      if (disclosure.checked) download("manual-ai-prompt.txt", encoder.encode(data.prompt), "text/plain;charset=utf-8");
    });
    function invalidate(message) {
      revision += 1;
      retained = null;
      downloadButton.disabled = true;
      digest.textContent = "";
      issues.replaceChildren();
      status.textContent = message || "Response changed. Preview the exact current text again.";
    }
    textarea.addEventListener("input", () => {
      fileRead += 1;
      originalFile = null;
      file.value = "";
      invalidate();
    });
    file.addEventListener("change", async () => {
      const selection = file.files && file.files[0];
      const ticket = ++fileRead;
      originalFile = null;
      textarea.value = "";
      invalidate("Reading the selected local file.");
      if (!selection) {
        invalidate("No response file selected.");
        return;
      }
      if (selection.size < 1 || selection.size > data.max_response_bytes) {
        invalidate("Local response file exceeds the byte limit or is empty.");
        return;
      }
      try {
        const bytes = new Uint8Array(await selection.arrayBuffer());
        if (ticket !== fileRead) return;
        const text = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(bytes);
        // Keep the original file bytes rather than re-encoding a normalized
        // textarea value. Strict local parsing handles BOM and duplicate keys.
        originalFile = { bytes, text };
        textarea.value = text;
        invalidate("Local file loaded; preview its original bytes.");
      } catch (_) {
        if (ticket === fileRead) invalidate("Local file is not valid UTF-8.");
      }
    });
    byId("preview-response").addEventListener("click", async () => {
      const current = revision;
      const text = originalFile ? originalFile.text : textarea.value;
      const bytes = originalFile ? originalFile.bytes : encoder.encode(text);
      const result = previewStructure(text, data);
      retained = null;
      downloadButton.disabled = true;
      issues.replaceChildren();
      digest.textContent = "";
      result.issues.forEach((message) => {
        const item = doc.createElement("li");
        item.textContent = message;
        issues.appendChild(item);
      });
      if (result.omitted) {
        const item = doc.createElement("li");
        item.textContent = String(result.omitted) + " additional preview issues not displayed.";
        issues.appendChild(item);
      }
      if (!result.ok) {
        status.textContent = "Preliminary structure preview found issues. Retain the original response independently.";
        return;
      }
      status.textContent = "Preliminary structure preview passed. Strict local parsing and human review are still required.";
      let hash = null;
      try { hash = await digestBytes(bytes); } catch (_) { /* no cryptographic claim */ }
      if (revision !== current) return;
      retained = { bytes, revision: current };
      downloadButton.disabled = false;
      digest.textContent = hash ? "Retained bytes SHA-256: " + hash :
        "Browser hashing unavailable; compute the exact raw byte digest locally before importing.";
    });
    downloadButton.addEventListener("click", () => {
      if (!retained || retained.revision !== revision) return;
      download("raw-advisory-response.json", retained.bytes, "application/json");
      status.textContent = "Download requested for the retained local bytes. No review disposition was recorded.";
    });
    byId("clear-response").addEventListener("click", () => {
      fileRead += 1;
      originalFile = null;
      file.value = "";
      textarea.value = "";
      invalidate("Local response cleared.");
    });
  }

  if (typeof module !== "undefined" && module.exports) {
    module.exports = { previewStructure, byteCount, start };
  } else if (typeof document !== "undefined") {
    start(document);
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
