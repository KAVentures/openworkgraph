# Implementation delivery measurement evidence custody

This optional, local-only workflow complements the prospective study's frozen
delivery ledger. It does not replace the original comparison, modify a grade,
or verify business value. The study protocol, independent review, and all
deployment controls remain unchanged.

## Prepare a standard inventory

In the coordinator's delivery ledger, record attempts and dispositions,
labor intervals and nonlabor costs using the existing controls. Enter dates
and actual retained source references. Close the relevant unit observation
window before preparing a unit-specific complete inventory.

The **Prepare exact measurement inventory evidence** section provides one
scope for each unit and arm's attempts, labor, and nonlabor expenses, plus one
shared nonlabor scope for each arm. Shared expenses are not duplicated by
unit. Select one scope and explicitly confirm preparation.

The coordinator validates the full current ledger draft before preparing the
selected inventory. The temporary validation copy does not require existing
completeness pins: that would prevent a new pin from being created. All retained
attempts, dispositions, intervals, costs, and references are validated by the
existing ledger validator. The actual draft is not changed by preparation.

The prepared document contains the frozen plan, protocol, review and scope
pins, exact retained row digests, and row identifiers. Attempt scopes also
include each planned reference, including absent retained opportunity rows.
A missing row is not silently discarded and is not interpreted as a success.
The inventory does not include raw labor or cost source files.

Download the PRIVATE inventory and independently retain the exact bytes and
file SHA-256. The canonical document pin and the exact downloaded file pin are
different concepts. Use the displayed exact file SHA-256 for the corresponding
ledger completeness evidence field.

After separately declaring that the selected inventory is complete and that
the exact original file has been retained, the coordinator can attach its
pin to the existing draft. Attachment verifies the prepared inventory again.
It refuses to attach after a change to the draft. It does not freeze the ledger
or authorize deployment. Repeat for the intended scopes and then explicitly
freeze the ledger using the existing workflow.

If a later edit changes the inventory's relevant retained rows, prepare a new
inventory before relying on its completeness declaration. The independent
inspection will detect a stale standard inventory pinned to changed rows.

## Inspect the frozen evidence independently

Choose the private retained measurement evidence custodian role, separately
from blinded review roles. Load the original complete private study checkpoint
and its independently retained canonical checkpoint pin. The custodian
recomputes the frozen study and the original delivery report before inspecting
the measurement evidence.

Supply any of the original inventory files and original source files retained
for labor intervals or nonlabor costs. Files are hashed from exact bytes.
Filenames are not evidence identity; reformatted JSON is not the same original
file. Duplicate selected bytes and files outside the expected frozen pins are
refused. Missing files remain missing, including when no files are supplied.

For every expected scope the inspection records exactly one disposition:

| Status | Meaning |
| --- | --- |
| not_declared_complete | The frozen ledger does not declare this scope complete. |
| original_not_supplied | Completeness was declared but its original inventory file was not selected. |
| exact_uninterpreted_inventory | Original bytes match the frozen pin, but the file is not a recognized, structurally interpretable standard inventory. |
| standard_inventory_mismatch | The recognized standard inventory differs from the recomputed retained rows or scope. |
| standard_inventory_matches | The recognized standard inventory matches the recomputed frozen rows and scope. |

The expected population is derived from the frozen study and ledger, not the
selected file list. An empty inventory does not eliminate expected scopes.
Other existing inventory formats remain usable as opaque evidence. Their
original byte identity is distinguished from a verified standard structure.

For every retained labor interval or expense row, the inspection also
distinguishes no source pin, an original not supplied, and an exact original
byte match. The counts and amounts describe **retained rows only**. They do
not estimate unobserved work or omitted expense. Billed, allocated, estimated,
and declared-zero cost bases are reported separately, in the original study
currency's minor units. Shared expenses are included once per arm.

Repeated source-file pins are grouped with their exact retained rows. Reuse
of a timesheet or invoice may be legitimate. The groups support independent
allocation review; they are not automatic duplicate-charge findings.

Inspect the aggregate tables and filter the paginated scope and source-row
tables. Export only after explicitly authorizing retention of the PRIVATE
inspection. The export recomputes the original inspection; changes to file
selections invalidate it. Clear the workspace or change roles to remove
retained browser state.

## Boundaries

* Exact byte identity is not proof of authenticity, actual work performed,
  invoice truth, allocation correctness, completeness, causation, or realized
  savings. A matching inventory cannot establish the absence of omitted work.
* The original declared economic comparison and delivery gates are unchanged.
  The inspection supplements evidence; it does not certify the comparison.
* These artifacts may disclose private identifiers, financial declarations,
  treatment assignments, and internal references. Keep them separate from
  blinded reviewers and share only with authorized custodians.
* No model, source provider, customer system, or server receives the selected
  files. No live action, approval, execution, or deployment is authorized.
* File count and byte limits apply. Oversized evidence must be handled through
  the existing authorized evidence-retention procedure, not truncated and
  declared complete.

## Validation

The dedicated JavaScript contract suite covers all standard scopes, frozen
row changes, missing and opaque files, source coverage, shared expenses,
duplicate evidence, exact byte-pin changes, and unchanged original reporting.
The production browser study regression exercises the private custodian role
with an actual frozen coordinator checkpoint and the empty-evidence boundary.
