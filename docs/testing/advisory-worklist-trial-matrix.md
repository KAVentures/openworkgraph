# Freeze an advisory trial matrix before inspecting retained attempts

The trial matrix is a local evaluation aid, not a batch execution tool.
It never calls a model or retries a request. It accounts for every frozen
case, client configuration and replicate, including missing attempts and
incomplete or invalid local results.

## Freeze

Create the private source index using the Python helpers
case_source() and source_index() from
evals.task_context_pilot_delivery_advisory_investigation_worklist_trial_operator.
The index contains explicitly selected retained scope/exchange path-pin
pairs, declared arm labels, exact endpoint/model/token-budget configurations,
and a replicate count. The pure matrix.arm() helper constructs an arm.
The maximum is 16 cases, 8 arms, 4 replicates and 128 total slots.

Run the operator's preview-freeze command using the exact canonical
source-index byte digest and explicit local confirmation. It independently
reproduces each retained exchange and prepares (but does not transmit) each
case-arm request. Use export-freeze with the exact predicted specification
byte digest to retain the frozen specification separately. Verify-freeze
independently reproduces it. No clock or external registration service is
consulted: retaining the digest before data collection is the operator's
responsibility.

All arms share the same exact packet for a case; distinct cases cannot
repeat a packet or exchange digest. Identical configurations cannot form
distinct arms. No provider identity or independence is established.

## Explicitly account for every slot

Use matrix.trials() to enumerate the frozen trial identifiers in stable
case/arm/replicate order. The attempt_index() helper accepts one row per
slot. Use absent(trial_id) if there is no retained attempt in the declared
roster, or attempt() with the retained request directory and logical digest,
disclosure declaration path and logical digest, result directory and
independently retained complete result digest (or explicit null).

The same exact request and declaration may be referenced for separate
replicates; result directories must be distinct. This is not permission
to transmit or reuse credentials. Any actual transmission must separately
satisfy the opt-in client workflow and the operator's authorization.

Preview/export/verify independently reproduce the frozen specification and
each declared local attempt through the existing client inspector, twice.
An independently pinned completed result contributes local transport timing
and optional consistent provider-declared usage. A structurally reproduced
completion without an independent pin is counted separately and contributes
no metrics. Missing or invalid attempts remain in the denominator. The
absence of retained files cannot prove nontransmission.

The report includes exact rational completion fractions, medians and means
over observed values, and paired right-minus-left differences only for
case/replicate pairs with both pinned completions. Token differences require
usable declared usage in both results. Repeated result and response digests
are visible and are not independent evidence. These figures are descriptive;
they establish no model ranking, semantic correctness or business outcome.

The source and attempt indexes contain private absolute paths. All reports
remain private. Use separate exclusive outputs and preserve exact independent
digests. Reproduction cost can grow with the number of retained trials and
the depth of their source lineages; run a small pilot first.

## Bounded retrieval

Use the unified advisory CLI with the trials or trial-query command.
Trial-query read-pinned requires the frozen specification and an
independently pinned retained trial report. It recomputes every original
roster aggregate and row without reopening the attempt directories.
This mode explicitly marks that it has not reproduced retained attempt
custody during the current operation.

Preview/export/verify additionally require the original source index and
complete attempt index, and reproduce the full matrix before paging it.
The resulting provenance envelope has a different logical digest from
fast inspection. Only complete trial rows are returned, with independent
row and byte budgets, and filters by exact case, arm, state and replicate.
A cursor binds the exact specification, report and query; a changed query
or updated attempt roster requires a new initial page. The full frozen
trial denominator is always preserved. The envelope is separately bounded.

## Focused draft checks

The focused-advisory job in the existing draft-smoke workflow is restricted
to the advisory feature branch. It compiles the evaluation modules and runs
standalone client/trial regressions plus retained round trips for trial,
query, human adjudication, agreement and discrepancy resolution.
It uses mocked provider responses and no provider credentials. It does not
activate the full repository test matrix and does not establish real-client
acceptance or production readiness. Run the entire retained operator suites
and existing repository gates before promoting the stacked branch.
