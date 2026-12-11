# Apply one explicit local investigation revision

Run:

    python -m evals.task_context_pilot_delivery_advisory_investigation_lineage_revision_session_operator --help

The existing scope manifest and explicit revision intent are the only
inputs, with independent digests. The intent must already specify every
task edit and replacement artifact. It is not inferred from observed
behavior or an external AI response.

1. Preview using --scope, --scope-sha256, --intent, --intent-sha256,
   --session-root and --confirm-local. The root must be a new absolute
   canonical directory beneath an existing private parent. Preview
   reproduces original scope and authored patch material, assembles the
   exact prospective evidence or acceptance report, evaluates its
   declared criteria and dependencies, and computes the prospective
   new progress and scope digests. It writes nothing. The preflight
   digest binds all these identities, exact patch hashes, and the
   prospective output layout. Invalid artifact content or invalid local
   acceptance therefore fails before the session directory is created.
2. Run with the same arguments and --preflight-sha256. The operator
   independently checks the preflight, creates an exclusive private
   directory, authors the patch, verifies the complete new evidence
   or acceptance declaration, updates the latest version, and adopts
   a new distinct scope. All stages use the existing operators and
   must match the predicted revision, progress and adopted scope.
3. Retain the returned complete session digest independently. Verify
   using the same arguments, --preflight-sha256 and --expected-sha256.
   The original scope, intent, and replacement artifacts must remain
   available. Verification reproduces all stages; no write occurs.

The output directory contains preflight.json, authored/, revision/,
update/, updated-scope.json and session-receipt.json. Use the updated
scope as the input for a separate, explicitly declared next revision.
No task is executed; the session only edits and verifies local
declarations and exact retained evidence custody.

A failed run can leave a private partial directory. Do not treat it as a
completed session, use its adopted scope without verification, or
automatically delete it. The complete receipt is written only after the
new scope independently reproduces. A retry requires a different new
directory and preflight; original inputs are never overwritten.
This is not a transactional filesystem operation and does not guarantee
protection against concurrent mutation outside the retained checks.

No deployment, reviewer authentication, causal effect, business outcome
or external distribution is authorized. The scope and the artifact
indexes contain sensitive private absolute paths and are not portable.

## Inspect interrupted output

Use inspect-partial with the original scope/intent digests, session root,
preflight digest and explicit local confirmation. It checks the original
read-only prediction and independently verifies each contiguous retained
stage. It identifies the first absent or invalid stage. Later present
stages are not independently trusted after a gap, and unexpected root
entries are counted without opening them or disclosing their names.

Even a fully reproduced session checkpoint is not a substitute for verify
with an independently retained complete receipt digest. This command
never resumes the session, repairs files, deletes partial outputs, or
writes anything. A retry still requires a separate exclusive directory
and a new preflight.
