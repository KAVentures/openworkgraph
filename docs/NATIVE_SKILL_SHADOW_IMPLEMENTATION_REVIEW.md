# Review implementation actions and resume private shadow evidence

This workbench stage follows the frozen case roster and native shadow-case
return reconciliation. It supports human implementation owners without
turning observed events into permissions, source truth, or deployment approval.

## Save and resume exact evidence

The coordinator can retain a private checkpoint index and separate exact
case evidence envelopes. First compute the complete frozen case report,
then explicitly prepare the private checkpoint. Download the index and
every retained case file. Retain the index and envelope pins independently.
The index contains the complete roster denominator including originally
missing cases and binds the exact report digest, roster, project bundle,
handoff, audit and each original case envelope.

Private case files contain minimized native observation events, preparation,
the returned summary and, if supplied, a blind acceptance packet, grade
return and source-inspection receipt. Blind reference descriptions may
contain private text. They are **not shareable exports**. They do not
include the original private project bundle, raw hook payloads, command,
policy, rubric or actual source/output bytes. Keep those original artifacts
under the relevant custodians' control.

To resume, restore the same exact reviewed roster and original project
bundle. Load the independently pinned checkpoint index, select all the
listed case files together, and explicitly restore into an empty current
case population. Every envelope is reconstructed against the original
project bundle, roster and audit, and the complete report is recomputed.
Missing, duplicate, foreign or mismatched files refuse restoration. The
single-case import path cannot silently replace a different retained return.

Each portable file must fit within the existing local 8 MiB JSON reader
and complexity limits. The aggregate private evidence budget is 64 MiB.
Oversized evidence is refused, not truncated. Preserve original artifacts
independently even if a portable checkpoint cannot be made. A checkpoint
is a snapshot of the reviewed population, not an immutable event log or
a proof of completeness. When revising or removing a return, preserve the
previous original evidence separately. The current review requires explicit
replacement/removal confirmation.

## Recompute an implementation action worklist

After the complete original case report is available, explicitly compute
the implementation review. This independently reconstructs the returned
evidence and preserves all frozen cases. Case states are ordered:

1. Investigate observed risk: reported deviations, a declared consequential
   wrong action, a changed source reference, a conflicting source baseline,
   or a reported positive transition in a negative control.
2. Revise and retest: declared unsuccessful task, inadequate exception
   handling or unmet source outcome, provided no higher-priority risk exists.
3. Complete missing evidence: absent return, incomplete native observation,
   missing output match, unresolved independent grade, reviewer-label
   collision, missing authorization/rollback review, source inspection or
   earlier nonexpected baseline.
4. Candidate for separate company review: all conservative positive-operation or selected-record state comparison
   evidence conditions hold. This is **not** an approval or a measured
   successful business outcome.

Multiple reason codes are retained even when a higher-priority state
dominates. Reviewer labels are only declarations; distinct labels do not
prove independence. Source receipts concern declared historical operations,
not a verified causal effect. Negative controls require a separate selected-state preservation expectation and before/after source receipts. See NATIVE_SKILL_SHADOW_PRESERVED_SOURCE.md. Matching states do not establish absence of unintended or intervening writes. Cases without a supported source check remain unresolved under this conservative rule. Retain the private source comparison files separately from case checkpoints. No new
production write path or provider execution is introduced.

Each exact selected skill inherits its highest-priority case state. The
review preserves the skill and case denominators separately, and does not
report a customer ROI, success rate or deployment recommendation.

## Freeze selected next actions

Select exact skill versions and one compatible follow-up action per skill.
Retain opaque action-owner and reviewer labels and independent review pins.
An optional declared UTC due minute is descriptive only; no task is
created in another service. An observed-risk skill must first be assigned
an investigation action. Separate company review can be selected only if
every frozen case for the exact skill is a candidate under this rule.

Export the minimized selected action handoff. It preserves every relevant
case reference and blocker for the selected skills. Later material changes
require a fresh evidence review; the old handoff is historical. Actual
company authorization, current policy, tool scope, monitoring, rollback and
source outcome review remain separate.

## Regression

Run the pure classification tests and full original-evidence fixtures:

~~~sh
node --test tests/js/implementation_delivery_skill_shadow_decision_unit.test.mjs \
  tests/js/implementation_delivery_skill_shadow_review_checkpoint.test.mjs \
  tests/js/implementation_delivery_skill_shadow_return.test.mjs
python -m pytest -q tests/test_implementation_delivery_routes.py
~~~

Synthetic fixtures cannot establish actual client or source-system behavior.
