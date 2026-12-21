# Fleet mixed remediation evidence and shadow-design worklist

The ordered local remediation tool produces a minimized journal review
bundle for a single project. The fleet return ledger retains a bounded
population of these original returns across an exact reviewed remediation
baseline. It joins them to subsequent fleet audits, with all earlier
unselected, deferred, and non-file actions preserved in the assignment
denominator.

## Exact retained inputs

Restore the original reviewed remediation follow-up baseline and exact
private library, and calculate the following fleet review against the same
frozen scope and append-only original audit history. Open **Retain mixed
remediation returns across the fleet**.

Initialize a new empty ledger or restore a previously retained ledger
with its independently retained SHA-256. A restored ledger must extend
the currently retained history exactly; it cannot shorten, reorder, or
rewrite the current ledger. The original private library is required for
verification but is not included in the exported ledger.

The eligible project population consists of original projects with
explicitly reviewed missing-install or version-upgrade preview decisions.
A project with only manual inspection, deferred, or other actions is not
eligible for a mixed return.

## Retain original returned evidence

For a selected project, import the original minimized mixed review bundle,
and retain all four independent pins:

- original minimized bundle hash;
- original mixed preview plan hash;
- original preparation receipt hash;
- optional independent final completion receipt hash.

The coordinator reconstructs the original purpose-limited order from the
exact original private library and frozen reviewed baseline. The existing
mixed return validator reconstructs the exact original ordered plan,
nested receipt artifacts and outer step receipts. A return cannot substitute
another project's order or a different prepared preview.

Declare the coordinator receipt UTC minute. This is a declared receipt
time, not a verified timestamp for an installation or invocation. The
first return must not predate the original review. Later returns for the
same project must strictly supersede its most recent retained return and
have a later declared receipt minute. No old return is deleted.

An identical original bundle may gain a separately retained independent
final receipt pin. That is the only permitted replay of an already retained
bundle, and is not a new local file observation. Repeated identical bundles
cannot inflate the number of completed operations.

The current review uses the latest retained return for each eligible
project. A subsequent incomplete or drifted return may supersede an earlier
complete one. History remains exportable and visible.

The sensitive ledger contains the original minimized documents and all
independent pins, but not raw instruction text, original private orders, or
private journal backup contents. It is bounded to 400 returns and an
8 MiB document budget. Large or over-complex inputs are refused rather
than truncated. Keep a separate reviewed baseline for other campaigns.

## Reconcile the complete frozen fleet population

Explicitly recompute the mixed fleet review at the following fleet review
minute. All retained latest returns must be declared received no later
than that review time. The ledger contributes exact original preparation
receipts; separately imported manual preparation receipts are not silently
incorporated by the dashboard into this distinct mixed review.

The review reports:

- the full original assignment and eligible project population;
- original historical project receipt evidence (no return, partial,
  all steps without a final receipt, recomputed final receipt without an
  independent pin, recomputed receipt matching an independent final pin);
- each selected assignment's nested receipt and outer step receipt state;
- the following fleet file audit and its freshness classification;
- whether the returned journal's current audit hash equals the later
  fleet audit hash;
- the next separate review requirement.

The file audit hashes may refer to different observed times. A difference
is not automatically a contradiction, and equality is not independent
proof of project identity or chronology. All actual execution, deployment,
client permissions, invocation, and business outcome claims remain false.
The review never counts multiple skills in a single batch as separate
execution receipts. Assignment counts and project counts are separate.

## Prepare a separate isolated shadow-design handoff

For a reviewed file preview assignment, the conservative design-worklist
criterion requires all of:

1. a latest exact original mixed return;
2. a recomputed exact outer step receipt for the selected skill;
3. a recomputed complete mixed receipt matching a separately retained
   independent final receipt pin;
4. a fresh following audit with exact desired file bytes, strictly later
   than the baseline, without a changed project binding;
5. the same declared current audit hash in the latest mixed return and
   following fleet audit.

These are deliberately conservative prerequisites for reviewing a further
shadow test design, not a universal deployment readiness score. A project
can still need an independent investigation even when all five hold.
Existing skills that did not have a reviewed file preview remain outside
this particular worklist and may use the separate invocation workflow.

Select one eligible project and individual exact skill assignments. Retain
a case selection review hash per assignment and an independent overall
review hash and reviewer label. The exported handoff includes selected
opaque references and required separate checks only. It contains no task
or raw evidence text, other project material, access grants, or execution
permission. A fresh exact local setup review, independent case selection,
company policy/tool-scope review, isolated native client observation, and
independent output and source-outcome review remain required.

A handoff can be recomputed against the original exact fleet report, ledger
and baseline. Any superseding return or later audit requires a new report
and explicit handoff review. No execution is authorized by the old handoff.

## Regression

~~~sh
node --test tests/js/implementation_delivery_skill_mixed_review.test.mjs \
  tests/js/implementation_delivery_skill_mixed_fleet.test.mjs
python -m pytest -q tests/test_implementation_delivery_routes.py
~~~

The browser regression additionally retains a synthetic minimized original
single-step journal, computes an empty and then complete fleet review, exports
the separate design handoff, restores the exact ledger and verifies the
recomputed report hash. No real project is modified and no AI client is
invoked by those fixtures.
