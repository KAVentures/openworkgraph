# Company target fleet inventory and drift review

Single-target inspection checks a selected company-managed Claude Code
project without invoking the client or modifying configuration. The
fleet coordinator adds an explicit inventory denominator and retained
checkpoint history across multiple selected target assignments. It does
not replace the existing R18 runtime monitoring and rollout analytics.

## Freeze the reviewed target population

In the company implementation portfolio coordinator, compute the
complete company release status. Open **Company target inventory and
drift review**. Use the existing target inspection panel to prepare
one exact reviewed target request per selected target and skill. Retain
each original request and independent digest. All requests in a fleet
must come from the same exact release-status snapshot, including its
original portfolio and company decision history prefixes.

Each target label must use the same private binding digest across
assignments. One private binding cannot be multiplied into several
labels. This checks retained declarations only, not whether two
different private bindings refer to the same physical machine. Review
actual target mappings independently.

Every assignment that has a current release in the frozen release
status must either select at least one target or declare one explicit
reviewed reason for no selected target. The remaining assignments
remain in the original fleet denominator. No-target declarations
include an independent review-record digest. Unselected target
populations are unknown, not zero.

Provide the separate inventory review record, coordinator label and
declared frozen UTC minute. The freeze must occur during the declared
validity windows of all selected requests. Download the exact
minimized fleet scope and retain its digest independently. This
scope contains the original selected requests and opaque target
binding digests, but not private binding nonces, local paths or
original file contents. Treat it as sensitive company information.

## Collect and retain target checkpoints

Use the existing read-only target inspection collector and selected
target review panel. Operators retain the exact original minimized
target checkpoint with its independently retained digest. This
includes the original request and the ordered retained capture
population. The fleet panel does not need the private target binding
file or original local file bytes.

Initialize a new empty history in the fleet panel or restore the
original independently pinned exact history. Load the selected target
checkpoint. The UI displays the prior exact checkpoint digest for
that request, or none if it is the first return. Declare its received
UTC minute and explicitly retain the selected return.

A later checkpoint for the same request must extend the previous
ordered capture population exactly and include at least one new
capture. Duplicate checkpoints, unrelated requests, rewritten
captures, duplicate run IDs across unrelated requests and
non-increasing receipt times are refused. A partial return for one
target never erases another target's retained evidence. Checkpoints
without captures are not counted as returned observations.

All original checkpoint returns are preserved in the history. The
report counts captures from the latest complete checkpoint for each
request only, so earlier checkpoint revisions do not multiply
capture counts. Restore cannot shorten or rewrite the current exact
history. Retain the old scope and history independently before
clearing the fleet panel or starting another reviewed inventory.

The local scope is bounded to 100 selected target assignments;
history to 400 checkpoint returns; each artifact is subject to the
existing JSON complexity and byte budgets. Exceeding a limit refuses
the artifact instead of truncating the population.

## Review across the entire selected fleet

Recompute the original company portfolio and release status at a
declared minute at or after the frozen inventory and all received
checkpoints. Recompute the fleet report. Original scope and request
lineage are reconstructed against exact historical portfolio and
release history prefixes, including retired policy versions.

The report includes the original complete assignment denominator and
a separate selected target-assignment denominator. Target rows show
the current release status, latest selected-file observations,
capture age, discrepancy slots, directory state and historical
discrepancy count. A missing return is not a successful inspection.

A changed or expired company decision makes the original request
noncurrent, even if its previously observed files still match. A
later matching observation does not erase historical discrepancies.
A new current release not included in the original frozen selection
is explicitly reported as requiring new target selection. Retain a
new reviewed inventory for a changed release, rather than relabeling
an old target observation as current.

Filter the target table by project and target state. The exported
report is minimized; exact captures remain in the private history.
There are no provider calls, filesystem writes, external task
creation, production permissions, or live scheduling in this panel.

**All selected targets match** only means that every selected target
assignment has a current matching read-only selected-file
observation within its declared freshness window. It does not mean
all company targets have been discovered, effective runtime settings
are known, the client loaded the skill, or an external action or
business outcome was verified.

## Regression

~~~sh
node --test tests/js/implementation_delivery_skill_target_fleet.test.mjs \
  tests/js/implementation_delivery_skill_target_inspection.test.mjs
python -m pytest -q tests/test_implementation_delivery_routes.py
~~~

The synthetic contract tests cover exact scope reconstruction,
explicit exclusions, alias and duplicate rejection, missing targets,
historical drift, stale observations, expiration, superseding
project evidence and append-only checkpoints. The production browser
exercise uses the existing company release workflow and actual
target-fleet workbench to retain a two-target inventory, observe only
one, restore history and expire the release. Synthetic evidence is
not customer deployment or outcome validation.
