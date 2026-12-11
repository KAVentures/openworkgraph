# Reviewed remediation follow-up and administrative closure

The existing fleet remediation workspace lets a coordinator review specific
next actions, prepare purpose-limited operator orders and reconcile returned
preparation receipts. Follow-up closes the **review** loop across subsequent
audit captures. It never certifies that a proposed installation, upgrade,
manual inspection, invocation or business action actually occurred.

## Retain the reviewed baseline

1. From the exact current private library and frozen fleet scope, calculate
   the complete declared fleet review.
2. Select reviewed remediation decisions with independent review pins.
3. Download the minimized remediation plan and, separately, explicitly
   download the **exact reviewed remediation follow-up baseline**.

The baseline contains the original exact fleet checkpoint and reviewed plan,
with the original library, scope, checkpoint, and plan pins. It does not
contain the private skill instruction files or the original full library.
It still contains sensitive project labels, reviewer identifiers, audit
references and hashes. Retain the baseline pin independently.

The browser recomputes the original plan against the exact original private
library and original fleet report, not merely its self-asserted hash. A baseline
is not an approval to execute an installation or deploy an AI workflow.

## Collect later observations

Use the existing project audit request, local read-only capture, and returned
fleet ledger workflow. Preserve the same frozen scope and original ledger
history. The current review must be an append-only extension of the original
return history; independently valid but shortened, reordered, or rewritten
histories are refused. If the assigned package or library changes, establish
a new scope and reviewed baseline instead of implicitly moving earlier tasks
to new assignments.

A later capture must be a distinct retained return and have a declared capture
minute **strictly after** the original review. Receipt time alone does not
establish observation freshness. A same-minute capture cannot establish strict
ordering. A later declared project-directory binding that differs from the
original is not evidence that the earlier project was remediated. A capture
older than the original declared maximum audit age is marked stale.

The latest retained capture is the current declared observation; an earlier
matching result cannot hide a subsequent discrepancy. The file audit remains
an operator declaration, not direct coordinator access to the project,
authenticated operator identity, or independently verified time.

## Reconcile a reviewed plan

Calculate the following fleet review. Open **Reconcile an earlier remediation
plan with later fleet audits** and import the original baseline and independently
retained pin. The workspace validates the exact same original scope, assignment
population, library, and append-only ledger history.

Optionally import the original preparation receipt and independently retained
pin for each project that had reviewed file preparation operations. The
coordinator reconstructs the exact original purpose-limited order and verifies
the receipt against it. Receipt population is explicit; duplicate or unrelated
project receipts are refused. This checks retained receipt structure and pins,
not the original preview files or live project filesystem.

The minimized report keeps three dimensions separate:

- **Original reviewed action:** every original selected action, deferment and
  unselected assignment remains in the frozen denominator.
- **Preparation evidence:** a matching operator-declared preparation receipt,
  no returned receipt, or not applicable. A preparation does not imply apply.
- **Later observation and task state:** no new capture, capture not strictly
  after review, changed binding, stale capture, newly declared exact desired
  bytes, missing or different file, unexpected or unsafe path, or unsupported
  file audit. Manual evaluation and separate invocation/outcome tasks remain
  unestablished by file audits.

An exact file match following a preview is a reason to separately review the
file evidence, not proof the preview was used, an installer ran, a client
discovered or invoked a skill, permission was enforced, or an outcome improved.
A requested fresh audit can be returned with a discrepancy; it does not imply
the discrepancy is resolved. Manual inspection, manual client evaluation and
invocation/outcome tasks are not certified by the file audit.

The report includes the original review and following checkpoint pins,
full assignment population, explicit counts, per-row capture and preparation
references, and false execution, deployment, authorization and business
outcome assertions. Filters and pagination affect only the visible rows.

## Human review dispositions

After calculating the exact follow-up report, a human reviewer can explicitly
record independent per-task dispositions:

- retain review task open;
- request independent verification;
- defer with independent review;
- close administrative review task only.

Each selected disposition binds a specific original reviewed project/skill
assignment and independent decision review pin. An overall reviewer label
and independent review record pin are required. Unselected original tasks
cannot receive dispositions. Unreviewed dispositions remain visible in the
complete denominator.

Administrative closure does not certify the underlying operational action
or authorize any client execution. Use the existing verified native
invocation, independent source-state review and company approval workflows
for those separate decisions. The disposition export can be independently
recomputed against the original exact follow-up inputs and report.

## Local boundaries and verification

All processing is browser-local. The modules introduce no mutable server
endpoints, model invocation, external sharing, project writes, database
storage, or automated remediation. The original private library is required
for exact baseline verification. A baseline cannot be silently reused with
a new library or assignment scope. The 8 MiB document budget is enforced;
oversized artifacts are refused rather than silently truncated.

Targeted regression:

~~~sh
node --test tests/js/implementation_delivery_skill_remediation.test.mjs \
  tests/js/implementation_delivery_skill_followup.test.mjs
python -m pytest -q tests/test_implementation_delivery_routes.py
~~~

The dashboard browser regression exercises the original plan, private preview
order, returned receipt, retained baseline, later audit capture, complete
follow-up report, and administrative disposition. It uses synthetic returned
artifacts, not actual customer deployment or independent source outcome proof.
