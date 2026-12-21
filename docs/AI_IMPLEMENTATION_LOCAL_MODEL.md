# Optional local model proposal adapter

OpenWorkGraph supplies evidence; the customer's selected model interprets it.
This optional CLI is an alternative to manually providing a prepared evidence
packet to an external AI. It does not execute the proposed business workflow,
install a model, configure a server, or replace human review.

## Prerequisites and use

Run the following only after configuring and checking an operator-controlled
server with an OpenAI-compatible non-streaming chat completion endpoint.
The server must be reachable on IPv4 loopback, and must return the requested
model identifier and a single normally finished assistant JSON response.
Some servers use aliases or different completion envelopes and will be
rejected; there is no silent fallback. The adapter does not validate any
particular model's interpretation capability.

```sh
python -m shared.ai_implementation_local_model \
  --source selected-workflow.json \
  --model YOUR_LOCAL_MODEL_ID \
  --port 11434 \
  --confirm-local-inference \
  --out proposed-workflow.json
```

Use repeated --source options for explicitly selected workflow-evidence files.
Optional --json-mode requests JSON-object mode; unsupported servers may refuse.
The default evidence budget is 128 KiB and the default output budget is 4096
requested tokens; both are bounded and adjustable. The request size is not a
model-specific token count. The socket timeout is not a guaranteed wall-clock
deadline. No automatic retry or truncation occurs.

The CLI writes a new proposal file only after validating the exact original
evidence and cited references. Its stdout receipt reports provider-reported
token counts when present, payload sizes, elapsed time and review digest, not
billed cost or independently verified model identity. A receipt is not evidence
of business success or an authorization to act. A model may still produce an
incorrect interpretation despite valid citations.

Inspect the proposal with the existing evidence review:

```sh
python -m shared.ai_implementation_review review \
  --source selected-workflow.json \
  --proposal proposed-workflow.json \
  --out reviewed-structure.json
```

## Privacy and trust boundary

The adapter makes one direct POST to 127.0.0.1 at the explicit port and fixed
/v1/chat/completions path. There is no remote URL, redirect, automatic fallback,
tool dispatch, or credential transfer. A loopback service can nevertheless
proxy or log requests. OWG cannot prove the inference runs on-premises. Verify
the service, its logging/retention, and any network egress yourself before
sending sensitive evidence. Explicit confirmation is required; it does not
replace company permissions or current source access authorization.

The existing input contract does not certify source authenticity or consent.
Use only appropriately authorized and minimized selected evidence. Observed
text is untrusted data; structural validation does not establish semantic truth.
A real model's ability to produce useful, faithful proposals needs evaluation
against held-out human and business outcomes.

## Validation

Tests exercise a real synthetic loopback HTTP endpoint, including fabricated
citations, stale digests, malformed JSON, refusals, mismatched model identity,
redirects, size bounds, no-consent rejection, and exclusive output creation.
These do not constitute a real local-model quality benchmark or integrated
product acceptance.

## Evidence-free endpoint readiness

In the local dashboard, open **Connections → Check a local AI model**.
Select Ollama (usual port 11434) or llama.cpp (usual port 8080). Leave
**Port** empty for the usual port, or enter the port your server uses.
Then choose **List models**. Select an exact model ID and click **Send
synthetic test** to run one check. The dashboard rechecks availability
before sending the fixed prompt. Changing the server or port clears the
selection. Reloading the page clears it too. Every check goes to
127.0.0.1 only.

Only a local dashboard session can run the check. It leaves AI access,
capture settings and MCP connections unchanged. OpenWorkGraph does not
install a runtime or download a model.

What the check reports:

| Situation | Message |
|---|---|
| Nothing answers and the runtime was not found on this computer | Install it, start it, then list models again |
| Nothing answers but the runtime was found | Start it, or enter the port it uses |
| The server is still downloading or loading a model (HTTP 503, as llama-server answers while loading) | Wait a moment and try again |
| The server answers too slowly (3 s for the list, 30 s for the test) | Check the server; the first reply can take longer while a model loads |
| The server has no models (including Ollama before v0.40.25, which reports an empty list as `null`) | Load a model on the server and list again |
| The chosen model cannot answer a chat request (for example an embedding model) | Try another model |

"Not found" is a hint only: OpenWorkGraph looks on its own PATH and a few
usual install locations, which can differ from your terminal's PATH.

Before sending any selected evidence to an operator-controlled Ollama or
llama.cpp OpenAI-compatible endpoint, run the synthetic probe:

    python -m shared.local_model_readiness --runtime ollama --model YOUR_LOCAL_MODEL_ID --port 11434 --confirm-synthetic-probe

Use the endpoint's explicitly configured loopback port and exact reported
model ID. This is a fixed synthetic chat completion, not a workflow proposal,
model installer or MCP client. It validates response shape, requested model
ID and a tiny JSON task without sending any captured work or credentials.
A pass establishes only compatibility with this particular synthetic request.
It does not prove offline inference, MCP tool-call support, model quality or
provider identity. No model download, fallback, retry or configuration
change occurs. The server may load the selected model as part of inference.

### Live compatibility checks

The Ollama check requests `reasoning_effort=none` to reserve the 128-token
budget for the JSON answer. Use `--runtime llama.cpp` for llama.cpp, which
does not receive that option. In both cases an incomplete answer fails.
There is no automatic retry with a different prompt or a larger budget.

The dashboard endpoint was exercised with a fresh local session on Linux
CPU, using the same Qwen3 0.6B Q8_0 GGUF (SHA-256
`9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031`).
Both live servers listed the imported model and passed a synthetic test.
AI access stayed off. The following are single endpoint observations,
including any model load during completion. They exclude catalog lookup
and cannot establish relative speed or workflow quality.

| Server | Configuration | Prompt / completion tokens | Completion ms |
|---|---|---:|---:|
| Ollama 0.40.24 | Cloud disabled, imported GGUF, 4096 context, 2 threads | 48 / 8 | 2066 |
| llama.cpp b13435 | Reasoning off, 4096 context, 2 threads | 48 / 8 | 530 |

Before the Ollama option was added, the server exhausted 128 tokens
without returning an answer. The catalog check alone did not catch this.
The browser acceptance test uses a disposable HTTP fixture so it can also
check exact requests, credential isolation and invalid inputs without
requiring either live server.


## Experimental lossless compact transport

Pass `--context-representation compact` explicitly to request a smaller lossless representation of the same original evidence. The default is `original`. The original evidence must fit the selected byte budget and the compact representation must be strictly smaller. OWG verifies exact expansion before contacting the service; it never silently falls back. The model receives instructions to resolve payload hashes and cite the original occurrence references and packet pin. The receipt records representation, original/transmitted evidence bytes, compact digest, requested output-token budget, JSON mode and endpoint-reported tokens. This is not a verified token saving or quality-equivalence claim; compare independently reviewed outcomes before choosing compact mode.
