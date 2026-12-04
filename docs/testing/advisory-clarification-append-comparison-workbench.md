# Offline comparison review workbench

The comparison review CLI supports exact human dispositions, but
manually editing a choices JSON file is inconvenient for large
response populations. This local workbench is an optional browser
authoring surface for the **same existing declaration contract**.
It does not replace the independently source-bound local validators.

## Export and verify

Use the dispatcher route
`customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-compare-workbench`
with the same original append, scope, handoff, comparison index,
comparison package and byte limits used for the comparison review
route. Supply `--max-workbench-bytes` and `--confirm-local`.

Run `preview`, independently record its receipt digest, then
`export` with `--output` (exclusive new private directory) and
`--expected-sha256`. Use `verify` to reproduce the exact files.

The package contains:
- `private-comparison-review-workbench.html`: self-contained offline
  browser page with original untrusted model text, exact claim identities,
  scoped evidence alias drilldown and explicit disposition authoring.
- `private-blank-comparison-review-template.json`: the exact unchanged
  worksheet used by the existing authoritative comparison review route.
- `private-comparison-review-workbench-receipt.json`: independent
  digest and byte manifest, including the fixed script identity.

The originating comparison and each response are independently
reproduced. The page contains private model output: do not send it to
an external provider or host it on a public server. It is designed to
open locally, has a fixed hash-pinned script and restrictive content
security policy, and displays model text through text-only DOM
operations. The original model output is not treated as instructions.

## Authoring

Open the local HTML file in a compatible browser. Every claim occurrence
begins unresolved. Identical claim bytes remain separate occurrences.
Choose an explicit disposition, including unreviewed where appropriate.
Every non-unreviewed disposition requires a private bounded single-line
reason. Changing a disposition does not silently delete a reason;
clear it explicitly if marking the occurrence unreviewed.

Filters only change visible rows. All original occurrences remain
required for final choices. Evidence drilldown shows the exact local
alias's retained structured context, not external source truth.

Download the final private choices JSON when every occurrence is
explicitly dispositioned and the local checks pass. Record the
displayed SHA-256 independently. The file is canonical JSON matching
the existing `declaration-preview` / `declaration-export` inputs.
No reviewed declaration is created merely by opening the page or
downloading choices.

For long reviews, explicitly download an incomplete private checkpoint.
This separate format is not accepted as a final declaration input:
unresolved dispositions and missing reasons remain incomplete. To
resume, select the local file, enter its independently recorded digest,
verify and confirm replacement of any unsaved browser choices.
The workbench does not use browser persistence or automatically save
reason text. A compatible local browser with JavaScript and Web Crypto
SHA-256 is required; otherwise use the authoritative CLI.

The browser checks text and identity rules as a convenience, but the
local Python validation remains mandatory. Browser Unicode versions can
differ from Python, and the page cannot authenticate a human reviewer.
Never infer semantic correctness, approval or permission to act from
a disposition. No provider is contacted or original artifact modified.
