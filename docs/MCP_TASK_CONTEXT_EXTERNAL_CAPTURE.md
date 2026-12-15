# Customer-operated AI task-context evaluation (#1663)

This optional local adapter accepts retained artifacts from a company's
existing AI client. It makes no model requests, changes no deployment
settings, and executes no tool. It reuses the ablation scorer, economics
and preregistered case-level gates instead of creating a second evaluator.

Use it when the customer cannot or does not want to invoke the loopback
collector. This is **operator-declared provenance**. The importer does
not attest the actual provider, model, input transmission, execution
order, inference location, billing, reviewer independence or blinding.
An exported transcript may omit material events. A passed gate is not
evidence of independently verified real-world improvement.

## 1. Freeze plan, criteria and client profile

Use the existing task-context ablation plan and pilot criteria. Select
the same intended model and settings across the three conditions. Save
the exact planned input bytes for every arm before running the experiment.
The importer compares those bytes against the frozen request digests,
but cannot verify that an external client actually transmitted them.

Example profile for a customer-operated chat or command-line client:

~~~json
{
  "provider": "customer-ai",
  "client": "existing-cli",
  "artifact_format": "plain_utf8",
  "request_basis": "prepared_input_only",
  "response_basis": "operator_transcript"
}
~~~

For an exported OpenAI-compatible response envelope use
openai_chat_json and declared_provider_response_export. This checks
the declared model and extracts a complete no-tool assistant response
using the existing completion parser; it does not authenticate the export.
The request basis may be declared_provider_request_export only if the
operator actually retained that request export.

~~~sh
python -m evals.task_context_external_capture freeze \
  --plan plan.json --plan-sha256 "$PLAN_PIN" --spec external-profile.json \
  --output frozen-profile.json --confirm-local
~~~

Record the emitted profile pin independently, along with the pilot criteria
pin. This command does not prove prospective registration.

## 2. Import all planned attempts, including failures

Run the customer-controlled AI client separately under the company's
authorization. Use the frozen condition order and settings. Do not retry
a failed or missing attempt to improve reported results. Preserve every
attempt disposition, including timeout.

Create a new private local directory (mode 0700 on POSIX). Do not use
the loopback collector's run directory. Keep source files outside the
run directory.

~~~sh
python -m evals.task_context_external_capture record \
  --plan plan.json --plan-sha256 "$PLAN_PIN" \
  --profile frozen-profile.json --profile-sha256 "$PROFILE_PIN" \
  --directory private-external-runs --slot "$SLOT" \
  --request exact-input.txt --response retained-response.txt \
  --status completed --confirm-local
~~~

For failed or timeout dispositions the response is optional and is never
treated as a graded output. The elapsed-ms declaration is optional; missing
duration remains unknown. Each planned slot is reserved exclusively, with
no overwrite or retry. Import order does not attest execution order.
The request.json file inside the private slot directory retains the exact
input bytes and need not itself contain JSON.

## 3. Review and compare

~~~sh
python -m evals.task_context_external_capture review-template \
  --plan plan.json --plan-sha256 "$PLAN_PIN" \
  --profile frozen-profile.json --profile-sha256 "$PROFILE_PIN" \
  --directory private-external-runs --output reviews.json --confirm-local
~~~

Review each completed output against its independently approved task and
rubric. Reviewers must have a different declared identifier from the
ground-truth reviewer. The template is output-bound but is **not blind**.
Do not report reviewer independence merely because identifiers differ.

Prepare the existing economics cost specification for the declared
provider and currency. Enter actual retained cost declarations where
available. Plain transcript imports have no reported token telemetry;
unknown token and cost data remain unknown rather than being inferred
from input size.

~~~sh
python -m evals.task_context_external_capture review \
  --plan plan.json --plan-sha256 "$PLAN_PIN" \
  --profile frozen-profile.json --profile-sha256 "$PROFILE_PIN" \
  --directory private-external-runs --materials materials.json \
  --reviews reviews.json --costs cost-spec.json --costs-sha256 "$COST_PIN" \
  --criteria criteria.json --criteria-sha256 "$CRITERIA_PIN" \
  --output private-external-review.json --confirm-local
~~~

The result preserves separate external receipt pins, declared provenance,
full planned denominators, the recomputed economics report and case-level
decision. It refuses changed file content or mismatched identities and
rechecks the inventory after scoring. An interrupted or missing attempt
is not treated as a successful run. Do not mix external and loopback
provenance or share the private report without inspecting case identifiers,
cost declarations and digests.
