# Explicitly reviewed worklist API exchange

The current worklist exchange remains local by default. This optional client
supports the non-streaming Chat Completions-shaped HTTPS API contract, with
a single assistant JSON response. Provider-specific compatibility and
real-provider acceptance have not been established. No provider is selected
by default, no tools are supplied, and no response is executed.

Run:

    python -m evals.task_context_pilot_delivery_advisory_investigation_worklist_client_operator --help

1. Retain a verified current-worklist exchange using the existing exchange
   operator. The default categorical packet is recommended. Selected
   human-authored context can contain sensitive data.
2. Preview the exact outbound request with explicit scope, exchange,
   endpoint, model and token budget. Use --show-private-json to inspect
   the complete request, including the handoff contents. Export requires
   the independent preview receipt digest and a new private request root.
3. Inspect the exact retained request bytes and destination. Use declare
   with --confirm-exact-disclosure only when the actual operator has
   determined that this particular disclosure is permitted by applicable
   policies, data processing terms and laws. The declaration is not
   reviewer authentication or policy verification.
4. Only if intentionally transmitting, set the provider-specific credential
   in OWG_ADVISORY_API_KEY in the local environment and use send with
   --confirm-external-transmission, exact request and declaration digests,
   and a new private result root. There is no automatic retry, redirect,
   ambient proxy or business tool call. Use a provider-specific credential
   only with its intended endpoint. Endpoint syntax checks do not verify
   organizational ownership, data residency or DNS resolution policy.
5. The client preserves an attempt marker before the request. Any partial
   attempt must be treated as potentially transmitted. Inspect the
   directory without retrying automatically. An accepted JSON response
   is retained exactly and passed through the original worklist return
   validator. The resulting return report can enter the existing
   separate human advice review workflow.
6. Verify independently reproduces the local request, approval, response
   and return report without contacting the provider. The raw provider
   envelope is not retained; its hash is a local receipt declaration,
   not independently verified evidence of provider delivery.

Only the approved minimized handoff is transmitted, not the private
scope or mapping, but selected text can contain sensitive information.
This is not a DLP or privacy policy enforcement engine. The socket
timeout is not a guaranteed wall-clock deadline. No automatic replay,
acceptance, execution, or deployment is enabled.

Use inspect-attempt with the exact original scope, request and disclosure
pins and the existing result root to inspect an incomplete attempt. It
never contacts the provider and never resumes or repairs the attempt.
A retained response is checked for its packet binding only until the
local receipt and original return report have independently reproduced.
Even a complete local result is independently pinned only when the
operator separately supplies its final receipt digest. Missing files
never establish nontransmission. Literal and JSON-escaped echoes of the
active credential are rejected; transformed or unrelated secrets are
not generally detectable by this check.

## Local latency, usage and explicit cost scenarios

The transport receipt retains elapsed milliseconds from a local monotonic
clock around the transport call and optional provider-declared prompt,
completion and total token counts. The counts must be nonnegative bounded
integers and reconcile exactly; absent or inconsistent usage remains null.
Neither the raw provider envelope nor independent timing evidence is retained.

Run:

    python -m evals.task_context_pilot_delivery_advisory_investigation_worklist_client_metrics_operator --help

Supply the exact completed attempt and its original request, disclosure,
exchange and scope custody. Optionally supply a canonical tariff JSON
created by review_client_metrics.tariff(), with its independent byte digest.
Rates are integer millionths of a currency unit per million tokens, with
explicit model, endpoint, currency label and declared date. For example,
3000000 represents three currency units per million tokens. The scenario
uses exact rational arithmetic and does not include caching, tiering, tax,
other provider charges or current-price verification. Absent usage is not
zero cost. Completion tokens divided by whole transport time is not a
measurement of generation-only throughput.

Preview/export/verify independently reproduce the completed local result
and optional tariff without contacting the provider. No ranking or semantic
correctness is established; no billing evidence is inferred.
