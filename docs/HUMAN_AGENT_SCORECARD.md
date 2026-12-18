# Paired human baseline and agent scorecard

The local offline scorer compares explicitly enrolled, independently reviewed
human/agent cases. It is not a replacement for the existing three-arm OWG
product-value evaluation, workflow explorer or procurement outcome review.

## Measurement protocol

Before running either arm, freeze the selected case population, exact starting
state, outcome oracle and shared measurement definitions. Use separately reset
instances of the same starting state. Define elapsed time from the same
case-ready boundary to independent outcome review, including human intervention;
errors as independently reviewed violations of the same rule set; and handoffs
as distinct transfers of responsibility under the same definition. Do not
substitute foreground activity, navigation transitions or agent tool calls for
these business measures. A timeout or failed run remains enrolled. Unknown
measurements and outcomes are null/unknown, not zero. Retain the source receipts
locally under the applicable consent and retention rules.

The JSON packet is `owg.human-agent-baseline.v1` with exactly these fields:

- `format`, `measurement_definition_sha256`, `enrolled_cases`, `reviewed_runs`.
- Each enrolled case: `case_ref`, `starting_state_sha256`,
  `outcome_definition_sha256`. All reference/digest fields are lowercase
  64-character hexadecimal strings. Use opaque locally generated reference
  hashes, not raw customer IDs. Duplicate frozen case content is refused.
- Each reviewed run: all three enrolled case fields; `arm` (human or agent),
  `run_ref`, `measurement_definition_sha256`, `reviewer_ref`,
  `executor_ref`, `review_evidence_sha256`, `outcome`
  (success/failure/unknown), `consequential_error` (true/false/null),
  and `measurements` with exactly `elapsed_ms`, `errors`, `handoffs`
  (nonnegative integers or null). Each run and slot must be unique.
  Reviewers must be distinct from declared executors. These are declarations,
  not verified identity or signatures.

Run:

    python -m evals.human_agent_scorecard --packet reviewed-pairs.private.json

Or, in the dashboard, open **Advanced → Export → Human and agent scorecard → Score a reviewed packet on this local server**
(`/human-agent-scorecard`), choose the packet and select **Score packet**. The
page needs the local dashboard session. It sends the packet only to this
computer's OpenWorkGraph service (`POST /v1/evaluations/human-agent-scorecard`),
which runs the same scorer, keeps nothing and returns the same aggregate report.
The page shows outcomes, consequential errors, missing runs, paired medians and
the limitations, and can download the report as JSON. A refused packet shows the
rule it broke, such as "reviewer must be distinct from declared executor", never
the packet's values.

The command prints aggregate JSON on stdout; no input references, text, provider calls,
writes, or automatic data sharing. Inputs are bounded to 2 MiB and 1,000 cases.
A missing arm remains in the enrolled denominator; an observed completion
is not a business success. Both-safe-success requires reviewed success and
explicit absence of a consequential error in both arms. Metric comparisons
use only pairs with both measurements present and disclose missingness.
All-reviewed-pair and both-safe-success summaries are separate. A failed
run can look faster; success-selected subsets are not causal estimates.
No composite ranking, efficacy claim or deployment decision is produced.

The Workflow Explorer's observed actor-cohort view is a separate descriptive
summary of already selected structural evidence; it never creates these
reviewed measurements or establishes pairing. Real-world scorecards need
consented cases, independent evidence capture and validated review, not merely
synthetic fixtures or self-reported model success.

## View a report in the dashboard

In a private local directory, save the aggregate output to a new file.

    python -m evals.human_agent_scorecard --packet reviewed-pairs.private.json > scorecard.json

Choose **Advanced → Export → Human and agent scorecard** and open
`scorecard.json` (maximum 32 KiB). Keep the original private case packet
separate. The viewer reads the selected file in the browser, displays only
aggregate fields and sends no file content to the server. **Clear scorecard**
removes the view. The original files remain on disk. If dashboard usage
statistics are enabled, a card interaction can increment its module counter.

The first table keeps missing runs in each arm's denominator. The next two
show all reviewed pairs and the subset where both arms succeeded safely.
A negative paired difference means the agent used less time or recorded fewer
errors or handoffs for that measure. It is the median of within-case differences,
which can differ from subtracting the two medians. Unknown values stay unknown.
The viewer checks basic numeric consistency and cannot verify evidence or
authenticate a report. Use the scorer again from trusted inputs for decisions.

Set `OWG_DISABLED_LOCAL_MODULES=human-agent-scorecard` before startup to omit
the card, page, scripts and scoring endpoint. Append the key to any existing comma-separated list.
