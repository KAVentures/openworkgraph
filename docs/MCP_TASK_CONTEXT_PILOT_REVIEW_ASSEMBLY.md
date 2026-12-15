# Coordinator-side private review bundle assembly (#1663)

This tool prepares one provider member's coordinator-only review input
for the [matched provider suite](MCP_TASK_CONTEXT_PILOT_PROVIDER_SUITE.md).
It reuses the exact original workspace review and implementation effort
accounting. It never invokes a model, calls a source provider, or grants
permission to perform business actions.

The coordinator bundle contains the opaque output packet **and the
private key**. Do not send it to any initial reviewer or adjudicator.
Use a private local directory with restricted access, not a shared
reviewer folder, sync destination or MCP-visible location.

## Generate the implementation effort template

After independently freezing the member's original private workspace:

```sh
python -m evals.task_context_pilot_review_assembly effort-template \
  --workspace private-members/provider_a/workspace \
  --workspace-sha256 "$WORKSPACE_PIN" \
  --output private-staging/effort-template.json --confirm-local
```

Complete a copy of this template using the effort conventions in the
provider-suite guide. Retain the completed canonical digest independently
of the copy used for evaluation. The printed template digest only binds
the blank template, not the later completed declarations.

## Prepare a separate coordinator staging directory

After the original workspace review packet has been prepared, independent
reviewers have submitted their judgments, and any dual-review disputes
have been adjudicated, make a private staging copy of the exact artifacts.
Do not modify original retained files. Use this exact single-review
layout:

```text
private-staging/
  reviewer/
    packet.json
    review-template.json
  coordinator/
    key.json
    session.json
  declarations/
    pins.json
    costs.json
    effort.json
    reviews.json
```

For dual mode replace `reviews.json` with `first.json`, `second.json`
and `decisions.json`, and add:

```text
  adjudicator/
    packet.json
    adjudication-template.json
  adjudication-coordinator/
    checkpoint.json
```

Copy the original unfilled templates, not the completed grades, into the
packet directories. Preserve the private key and original session
unchanged. Completed judgments go under declarations. The staging
directory is coordinator custody only; the separation within it is an
inventory convention, not a substitute for keeping original reviewer
and coordinator custody distinct during assessment.

Every staging directory must be private (mode 0700 on POSIX); every
file must be a private regular file (mode 0600 or more restrictive),
without symbolic or hard links. Additional or missing entries cause
refusal. The aggregate staging budget is 48 MiB and the assembled
canonical JSON must fit the existing 8 MiB workspace artifact budget.
Keep the staging directory separate from the workspace. A local
filesystem race cannot be excluded by these checks.

The `pins.json` declaration contains independently retained digests
from the original review and accounting workflows, not replacement
digests computed to hide an unexpected change:

```json
{
  "format": "openworkgraph.task-context-review-assembly-pins.v1",
  "workspace_sha256": "ACTUAL_WORKSPACE_DIGEST",
  "review_mode": "single",
  "key_sha256": "ACTUAL_PRIVATE_KEY_DIGEST",
  "session_sha256": "ACTUAL_SESSION_DIGEST",
  "costs_sha256": "ACTUAL_COST_SPEC_DIGEST",
  "effort_sha256": "ACTUAL_EFFORT_SPEC_DIGEST"
}
```

Use `review_mode: "dual"` and include `checkpoint_sha256` for dual mode.
Do not include any other fields. All digest values must be actual
64-character lowercase SHA-256 fingerprints of their canonical objects.

## Assemble and revalidate

```sh
python -m evals.task_context_pilot_review_assembly assemble \
  --workspace private-members/provider_a/workspace \
  --workspace-sha256 "$WORKSPACE_PIN" \
  --staging private-staging --mode single \
  --output private-members/provider_a/review.json --confirm-local
```

For dual mode specify `--mode dual`. The command validates exact
original packet templates, independent pins, grade populations, review
mode, cost provider/model/currency and complete effort declaration
shape. It recomputes the original workspace output review, including
the original quality, safety, strata and cost gates. A valid review
may have failed or unresolved criteria; assembly preserves those
outcomes rather than suppressing them. Missing effort values remain
unknown and do not become zero.

The original file inventory and workspace attempt inventory are
checked again. Output is written exclusively under a private parent
directory outside the staging and workspace directories, and the
printed digest identifies the assembled private input. This is not a
trusted timestamp or a filesystem transaction. Do not overwrite
existing output after an interrupted write.

Reproduce the exact bundle without changing it:

```sh
python -m evals.task_context_pilot_review_assembly verify-bundle \
  --workspace private-members/provider_a/workspace \
  --workspace-sha256 "$WORKSPACE_PIN" \
  --staging private-staging --mode single \
  --bundle private-members/provider_a/review.json --confirm-local
```

After assembling every member, run the original suite review command.
The suite still independently recomputes each member's review,
including required joint source-evidence gates in joint mode. The
assembly tool does not evaluate source evidence or make a suite
decision by itself. Retain the original private artifacts and
independent pins for later audit. No successful assembly proves
business outcomes, provider identity, independent human judgment,
causal improvement or deployment authorization.

## Focused regression

```sh
python -m pytest -q tests/test_task_context_pilot_review_assembly.py \
  tests/test_task_context_pilot_provider_suite.py \
  tests/test_task_context_pilot_effort.py
```
