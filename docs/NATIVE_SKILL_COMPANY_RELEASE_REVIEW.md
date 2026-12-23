# Company-controlled release decision review

A candidate for separate company review is not an approved deployment.
OWG can now retain the company's reviewed release decision for an exact
skill assignment, alongside its portfolio and owner coordination
history. The customer uses its existing identity, policy, approvals,
credentials and runtime to enforce permission and deployment.

## Policy and case coverage

In the company implementation portfolio coordinator, open **Company
release decision coordination**. Load or declare the exact company
release policy. A policy document binds the independently retained
original company policy and review record, minimum case counts by
representative, exception, boundary and negative-control type, minimum
distinct declared reviewer labels, maximum declared release lifetime,
and maximum control-review age at the decision.

These thresholds are company declarations, not an OWG determination of
adequacy. Defaults are editable and must be explicitly reviewed. A
minimum of two distinct control-reviewer labels is required, together
with a separate decision-maker label. Labels do not prove identity,
independence, expertise, or authority. Keep the actual company records
and enforce organizational segregation of duties outside OWG.

Initialize an empty decision history or restore the independently
retained exact history. Select the current reviewed policy and keep
its digest independently. Policy changes append an exact reviewed
version at the current history boundary; retired exact versions cannot
be reactivated. Prior decisions remain in history but do not match a
different active policy. A new approved external decision needs a
new dossier under the current version.

## Prepare a selected release dossier

Recompute the complete portfolio. Only an assignment with the exact
candidate-for-separate-company-review stage and an explicit
prepare-company-review action can produce a dossier. Select one
assignment, a separate coordinator label, independent dossier-review
digest and declared UTC issue minute.

The dossier retains the current assignment and exact package/skill,
project-return, implementation-review, roster, case-report, audit
and capture pins. It includes the full frozen case denominator and
type counts, declared coverage deficits and every historical risk
return pin from the portfolio. It omits original private case,
source and instruction contents. It does not assert source truth or
representativeness. A central reviewer reconstructs the exact
historical portfolio ledger prefix and report before retaining a
decision. Recipient-side pin validation alone is insufficient.

## Independent control reviews

Use the **Independent company release reviewer** role to load the
original dossier and independently retained digest. For each of the
seven control domains, an authorized reviewer examines the relevant
original records in the company's authorized systems and retains an
explicit status:

- Original project evidence: reconstruct the private original project
  review, including exact native observation, independent grading,
  source evidence and the selected case denominator.
- Current policy and project: inspect current company policy, target
  project, exact skill bytes, configuration, approved environment,
  and material changes since shadow review.
- Production tool scope: inspect authorized operations, identity,
  least privilege, source access, exception handling and human
  intervention requirements in the actual runtime.
- Company authorization: independently inspect company authority and
  approval requirements, including the scope of any external decision.
- Rollback and monitoring: review actual stop/rollback procedure,
  responsible owners, monitoring and incident escalation.
- Independent source and outcome: inspect original source-based
  evaluation and known limitations; matching selected source states
  do not prove the absence of writes or other effects.
- Historical risk disposition: inspect every exact historical risk
  return named by the dossier, including those from previous reviews.

A satisfied-declared status requires at least one independently
retained evidence digest. A satisfied historical risk review must
cover every exact retained adverse return. Blocked and unresolved
statuses can be retained without pretending that missing originals
exist. Control reviewers must declare labels separate from the
coordinator, original project custodian and selected action owner.

Export each exact original control-review document and retain its pin
independently. The role itself is a local UI view, not an access check.

## Record the external company decision

The authorized company decision maker loads the same dossier and
independently pinned control documents. The review workspace
reconciles one selected document per required domain. Replacing a
draft control requires explicit removal; preserve the prior original
outside this draft. The complete decision return retains the selected
original controls and their exact pins.

A release-recorded declaration requires all seven controls to be
satisfied and within the declared age limit, sufficient distinct
reviewer labels, and no declared case coverage deficits. Its declared
validity interval must be positive and within the policy maximum.
The decision maker is separate from the coordinator, project
custodian, action owner and all selected control reviewers.

Defer or reject may be recorded despite missing controls; suspension
or revocation requires the exact preceding release or suspension
decision for the same assignment. Only a positive release record has
a validity interval. Every decision references an independently
retained actual external company decision record. OWG neither creates
that record in an external approval system nor verifies its authority.

## Retain and monitor the decision history

In the coordinator, load the independently pinned complete company
decision return. Review the original expected prior decision pin and
declared supersession. Retain the received UTC minute and explicit
confirmation. All decisions are append-only per assignment. Duplicate
returns, stale supersession, older receipt/decision times, and positive
release decisions under retired policy versions are rejected.

Restore may only extend existing exact decision and policy version
history, not rewrite previous decisions or activation boundaries.
Keep all original histories and independent pins. The local bounded
history supports up to 400 decisions and 50 exact policy versions,
subject to the document budget.

Recompute the portfolio at a declared minute at or after every
retained decision, then recompute company release status. Every
frozen assignment remains in the denominator. The report distinguishes
not-candidate, candidate without selected action, awaiting decision,
current external release declaration, expired, deferred, rejected,
suspended, revoked and stale decision. An expired record is not
current at its exact declared end minute. New project evidence,
action changes or policy changes invalidate prior decisions; they
are not silently renewed. All old records remain available for
independent review.

**Current means a declared external decision matches the exact
reviewed assignment and policy at the selected declared minute.**
It does not mean actual production access, valid authorization,
deployment, a verified business outcome, or permission to invoke
any tool. Actual enforcement, monitoring, revocation and rollback
remain with the company's existing systems. OWG does not call a
model, provider or deployment endpoint in this workflow.

## Tests

~~~sh
node --test tests/js/implementation_delivery_skill_release_review.test.mjs
python -m pytest -q tests/test_implementation_delivery_routes.py
~~~

The synthetic contract tests cover pinned scope, case coverage,
reviewer separation, missing or stale controls, exact decision
supersession, expiration, suspension, revocation, project evidence
changes and policy version changes. The production dashboard browser
exercise uses a synthetic portfolio summary and the actual workbench
roles to create, transfer, retain and expire a declared release.
Neither fixture establishes real customer outcomes or actual authority.
