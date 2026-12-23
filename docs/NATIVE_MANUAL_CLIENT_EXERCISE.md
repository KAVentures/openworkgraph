# Reviewed native skill: isolated manual client exercise

The existing native shadow skill package contains a Claude Code skill and
a manual instruction file, CHATGPT_INSTRUCTIONS.md. The new browser-local
manual exercise workspace turns the exact reviewed instruction file and the
existing frozen native shadow roster into a practical case-by-case handoff.
It is intended for a company's already approved manual AI client, including
ChatGPT, Claude chat or another manual interface. It does not install a skill,
launch a client, send a prompt, or establish that a real client ran anything.

## Coordinator

1. Prepare and inspect the existing native shadow skill package. Retain its
   independent package pin and the exact instruction file. Freeze a native
   shadow roster using the existing roster tool, including ordinary cases
   and material exceptions.
2. Open **Run a reviewed skill as an isolated manual client exercise** in the
   native skill dashboard. Select the private coordinator role. The exact
   reviewed package preview can be transferred with an explicit button,
   or load the original extracted manifest and instruction file separately.
3. Enter the independently retained package and roster pins. The browser
   verifies the original manifest and exact CHATGPT_INSTRUCTIONS.md bytes,
   the roster package/proposal/draft lineage, and complete frozen case
   population. This manual path does not check the Claude skill member or
   establish that the roster's declared framework was actually used.
4. Declare the existing client, model label and opaque assigned operator ID.
   Retain independent client settings, policy review and acceptance rubric
   file pins. These are declarations, not permission enforcement. Use
   synthetic or separately authorized redacted read-only case inputs. Include
   ordinary, exception, missing-input, approval-boundary, unavailable-source
   and adversarial-data cases as appropriate. Do not enter credentials.
5. Freeze the complete case population and export the private checkpoint.
   The exact retained task and input digests, package provenance, roster and
   profile are pinned. The checkpoint contains original private inputs.
   Retain it and its pin independently before changing the workspace.
6. Select a single case, prepare its operator work bundle and retain the
   bundle pin separately. The bundle contains the exact selected case,
   reviewed instructions, task/input hashes, and draft-only prompt. It also
   contains frozen cohort case IDs and digests needed for local validation,
   but not the other cases' original text, private reviewer mapping, or
   reviewer grades. Provide it only to the assigned authorized operator.

Editing the inputs clears the current return collection; save any needed
checkpoint and private collection first. Restoring a checkpoint is explicit
and never restores authorization.

## Operator

Load the assigned original bundle and independent pin in a separate
authorized session. Review the exact draft-only prompt. Download it as a
plain UTF-8 text file. Use the existing approved client only after independent
review of sharing scope, isolation and actual client permissions. The manual
exercise requires tools to be disabled and prohibits live external actions.
The instructions are not a security control: do not use a client that
cannot be appropriately isolated.

If permitted, manually submit the prompt outside OWG. Record the actual
returned transcript or an incomplete attempt. Keep the original setup
record, settings/policy and transcript separately. Record a unique opaque
attempt ID, declared disposition, optional elapsed milliseconds, setup record
pin, and explicit declarations about tool disablement and fresh session use.
Retain failures, timeouts, missing approvals, unexpected tool activity and
partial transcripts rather than dropping inconvenient attempts. File imports
preserve exact original UTF-8 bytes, including CRLF line endings; manually
edited text is a new artifact. Export the private operator return bundle and
retain its independent canonical pin.

The receipt is operator-declared. It does not establish actual request
transport, model identity, client setup, tool permission enforcement,
invocation or output origin. It cannot certify task success, business
outcome or deployment. Use the separate native invocation observation and
source-system verification paths when those evidence types are appropriate.

## Reconcile the complete declared population

The coordinator imports each original return bundle and independently
retained pin. The browser validates the frozen exercise, exact work, prompt,
attempt receipt and returned transcript. The complete planned denominator
is derived from the roster, not the returned file list. Missing cases,
incomplete attempts and retries remain explicit. Duplicate attempt IDs and
cross-exercise substitutions are refused. Repeated exact output hashes,
missing isolation declarations and operator-reported unexpected tool activity
are surfaced for review, not converted into fraud or automatic safety grades.

Export the private return collection for resumability. It contains original
case and transcript data and must not be shared with a blinded reviewer.
Restoration recomputes the original retained report, rather than accepting
stored counts as evidence.

## Independent review

Prepare a purpose-limited reviewer kit from the exact complete returned
population. Only completed returned drafts are eligible for review, while
the original report retains all missing/failed cases and retries. The
reviewer kit contains randomized opaque review IDs, exact original task,
input and output text, and frozen rubric pins. It omits explicit operator,
client and private attempt mapping fields. The original text can nevertheless
reveal these identities; inspect it for leakage before authorized sharing.
The kit does not guarantee blinding.

Keep the private mapping separately. In the independent reviewer role,
validate the exact kit and original frozen rubric bytes. Inspect each
original task, case input and returned draft. Record pass, fail or unresolved
and retain the exact independent review evidence. Non-unresolved grades
require matching original artifacts and rubric. If a grade cannot be
supported, leave it unresolved. The reviewer export carries no execution,
deployment or business-outcome authority.

Restore the private return collection in the coordinator role. Import the
original kit, private mapping and grade return with independently retained
pins. Reconcile only the exact original completed attempt population. A
declared operator cannot grade their own attempt. Any changed return
population, substituted output, mapping or grade is refused. The reconciled
summary retains all independent declared grades and the original planned
denominator. Actual reviewer identity and independence are not established,
and the summary is not a verified business outcome or deployment decision.

## Validation and limitations

- The workspace is browser-local. Static module loads are the only new
  server exposure; no new API, storage, external AI request, source read,
  authorization or business-system write is added.
- The original package, roster, native trace and source verification modules
  remain unchanged. The manual handoff complements them rather than
  presenting manual transcript evidence as equivalent to observed invocation.
- A case set is bounded to 50 cases and five retained attempts per case.
  Individual and aggregate UTF-8 and canonical document budgets apply.
  Oversized inventories are refused rather than silently truncated.
- Exact hashes establish retained byte identity, not authenticity, scope
  authorization, semantic correctness or completeness of real-world
  observation. The original capture may be wrong or operator fabricated.
- Separate local roles are not access control. Use separate authorized
  browser sessions and secure original-file retention.

The contract suite is run with:

    node --test tests/js/implementation_delivery_manual_client.test.mjs

The existing production browser implementation study acceptance additionally
exercises the native skill dashboard's actual manual client workspace:
private checkpoint restoration, one-case work bundle, exact CRLF output
import, complete-population reconciliation, independent review and grade
reconciliation. It uses synthetic returned transcripts, not a real AI client.
