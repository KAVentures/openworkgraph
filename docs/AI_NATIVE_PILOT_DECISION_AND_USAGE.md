# Native AI pilot quality, usage and spending review

This extends the existing native shadow roster and joint native/source evidence
review. It does not replace the implementation portfolio, shadow skill package,
source-check inventory, runtime monitoring, or evaluation framework. All work
is local, explicit, read-only accounting. The server recomputes the original
joint evidence review rather than accepting a purported saved result.

## Pilot decision

In the existing project's joint shadow/source panel, select the exact original
frozen roster and its independently retained pin. Open **Compare pilot quality
and spending against a human baseline**. Freeze scope, currency, minimum quality
success, maximum consequential wrong actions, maximum cost per qualified success,
minimum cases and the independent review rubric digest. Retain the criteria pin
independently, ideally before running the pilot. OWG cannot prove when criteria
were chosen or authenticate independent reviewers.

After collecting authorized shadow observations, complete the existing joint
review using original trace, assignments and retained source documents. Use the
pilot declaration template to record every case in both arms. A reviewed row is:

```json
{
  "case_id": "case_invoice_01",
  "arm": "ai_pilot",
  "status": "reviewed",
  "output_sha256": "REPLACE_WITH_EXACT_OUTPUT_SHA256",
  "review_policy_sha256": "REPLACE_WITH_FROZEN_RUBRIC_SHA256",
  "reviewer_id": "reviewer_01",
  "task_success": true,
  "consequential_wrong_action": false,
  "human_minutes": 5
}
```

Other dispositions are not_started, failed, timeout, withdrawn and pending_review.
They require only case_id, arm and status. Missing cases remain in the denominator.
A reported success with a consequential wrong action is not qualified success.
Failures/timeouts are non-successes; whether they caused a wrong action remains
unknown until independently established. The report uses sharp lower and upper
bounds over the complete planned population, not just completed reviews. It does
not certify quality or infer that the native agent caused a source operation.

For each case and arm, costs contains the same case_id, arm, currency and four
components: model, tool, human_review (all case-specific human labor, including
manual baseline work and review), and other_runtime. Each is null (unknown) or:

```json
{"minor_units": 125, "basis": "estimated", "source_sha256": null}
```

Billed and allocated costs require an independently retained source digest
reference; declared_zero is only valid for a zero amount. Fixed costs is an
object with human_baseline and ai_pilot keys, each null or the same cost object
with currency. Include setup, maintenance, seat allocations and OWG overhead
within the declared scope once, not again per request. No allocation, currency
conversion or prices are inferred. Cost per qualified success is suppressed
when any required cost or success disposition is unknown, or there are no
qualified successes. All arithmetic is integer or exact rational. It is not
cash savings, ROI or independent billing verification.

A review may report criteria not met, additional evidence required, or declared
criteria met with review still required. Evidence coverage remains a separate
gate. An apparently successful historical source operation is not a verified
customer outcome, actual deployed artifact state, or approval to deploy.

## Usage metadata and price snapshots

Open **Reconcile model usage and cost receipts** after choosing frozen criteria.
Download the ledger template. Provide usage-only request metadata, not prompts,
response text, credentials, or raw provider account exports. No provider is
contacted. Each receipt includes receipt_id, provider, model, request_id,
case_id, arm, status, usage_format, usage, billed and source_sha256. The last
field references a retained metadata document when available; null is a
manual declaration. Unallocated receipts have both case_id and arm null.
Use unique provider request IDs and retain all retries, errors and timeouts.

Supported usage_format values:
- openai_chat: prompt_tokens, completion_tokens, optional total_tokens and
  prompt_tokens_details.cached_tokens / completion_tokens_details.reasoning_tokens.
- openai_responses: input_tokens, output_tokens, optional total_tokens,
  input_tokens_details.cached_tokens and output_tokens_details.reasoning_tokens.
- anthropic_messages: input_tokens and output_tokens plus separately reported
  cache_read_input_tokens and cache_creation_input_tokens; optional
  cache_creation.ephemeral_5m_input_tokens and ephemeral_1h_input_tokens.
- normalized: explicit six mutually exclusive buckets, reasoning_output
  (subset of output), and other_billable_usage_unknown Boolean.

OpenAI reported cache reads and reasoning are subsets, not extra tokens.
For Anthropic the reported uncached input, cache reads and cache creation
are distinct. Unknown cache detail stays unknown; nontext usage, server
tools and nonstandard pricing require separate accounting or a billed
amount. The parser is deliberately strict and only supports these declared
metadata shapes, not arbitrary future provider fields.

Each rate row identifies provider, model, currency and source_sha256,
and has minor_units_per_million with exactly these decimal-string or null
keys: uncached_input, cache_read_input, cache_write_5m, cache_write_1h,
cache_write_unspecified and output. Enter an independently retained pricing
snapshot corresponding to the actual billing scope; this is not a current
price lookup. Zero rate must be explicit. A declared billed amount, when
available, takes precedence over a token-based estimate and is not added
to it. Price arithmetic uses exact fractions; round upward once at case-arm
aggregation to currency minor units.

The ledger includes one coverage row per frozen case-arm. expected_request_count
is an integer or null, and inventory_complete_declared is initially false.
Do not declare completeness until retries, failures, unallocated requests and
missing metadata are reconciled. Model cost candidates are withheld if the
inventory is not declared complete, there are unallocated requests, the
request count is unknown or mismatched, or a request has unknown cost.

Review the returned per-case blockers. Download the exact server-generated
JSON (including full rational values), and explicitly apply eligible model
cost candidates to blank fields in the pilot declaration. An existing
different model cost is never silently overwritten; the entire transfer
is refused. Other cost components and quality grades are preserved. No
portfolio record is written. Keep the report digest and original ledger
outside the pilot report. A source digest is not evidence that the underlying
bill is genuine or that the allocation is correct.

CLI for private offline use:

```sh
python -m shared.ai_native_usage template --criteria frozen.json \
  --criteria-sha256 CRITERIA_PIN --plan roster.json --output ledger.json --confirm-local
python -m shared.ai_native_usage reconcile --criteria frozen.json \
  --criteria-sha256 CRITERIA_PIN --plan roster.json --ledger ledger.json \
  --output usage-report.json --confirm-local
python -m shared.ai_native_usage components --report usage-report.json \
  --report-sha256 REPORT_PIN --output model-costs.json --confirm-local
```

The actual enterprise customer must establish representative enrollment,
independently graded outcomes, source truth, real invoice/telemetry
coverage and client permissions. Neither the portal nor the CLI runs a
model, contacts a provider, changes a business system, verifies actual
deployment, or grants execution approval.

## Validation

Local isolated Python core: 59 tests passed (27 pilot and 32 usage cases).
The two exact uploaded JS helper test suites were exercised using a
JavaScript isolate with a minimal UTF-8 byte-count and assertion shim:
eight helper cases passed. Node/browser integration and the production
API regressions are not run locally; a full checkout is unavailable.
Require the existing full application CI and real provider/enterprise
acceptance before claiming operational readiness.

## Guided declaration editor

Open the guided editor within pilot decision review to populate case-specific
quality and cost declarations without editing JSON directly. Each planned case
and arm is retained. The editor displays missing values rather than inventing
zero costs or reviewed outcomes. A fixed cost is a single shared value per arm.
Billed and allocated costs require a source digest. Review requires an explicit
output digest, rubric binding, reviewer ID and both outcome grades. Edits are
held in a local draft until Apply; if the underlying JSON or criteria changes,
reload before applying. This does not save to the portfolio or authorize work.
The server remains authoritative for the final review. Seven pure JavaScript
helper cases passed in an isolated JavaScript execution environment; actual
browser and full application integration remain unverified.
