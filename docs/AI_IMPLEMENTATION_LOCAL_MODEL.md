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
capture settings and MCP connections unchanged. The check itself does not
install a runtime or download a model; **Set up local AI** (below) does,
after you confirm.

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

## One-click local AI setup

In the local dashboard, open **Connections → Set up local AI**. Ollama is
the main path. Choose **Set up**. The dashboard first lists every step it
will take and asks you to confirm. Nothing runs before you confirm.

For Ollama, setup does this in order:

1. **Detect.** It asks `http://127.0.0.1:<port>/api/version` whether
   Ollama is running (usual port 11434).
2. **Install, only if Ollama is missing.** The confirmation shows the exact
   official command, and setup runs only that command:

   | Computer | What setup offers |
   |---|---|
   | Linux | `curl -fsSL https://ollama.com/install.sh \| sh`, the official script. It needs administrator rights. Only after you confirm does setup check whether OpenWorkGraph runs as root or `sudo` works without a password (`sudo -n true`); detection never runs `sudo`. If neither works, setup stops and shows the command to run in a terminal (it asks for your password), then you choose **Set up** again. |
   | macOS with Homebrew | `brew install ollama` |
   | macOS without Homebrew | Opens the official installer download (`https://ollama.com/download/Ollama.dmg`) in a new tab. Nothing runs here. Install it, then choose **Set up** again. |
   | Windows with winget | `winget install --id Ollama.Ollama --exact --source winget --accept-package-agreements --accept-source-agreements` |
   | Windows without winget | Opens the official installer download (`https://ollama.com/download/OllamaSetup.exe`) in a new tab. Nothing runs here. |

   The server refuses an install request unless it names exactly the command
   it would run on this computer.
3. **Start.** If Ollama is installed but not answering, setup runs
   `ollama serve` with `OLLAMA_HOST=127.0.0.1:<port>`, detached, with its
   output in `ollama-serve.log` in the OpenWorkGraph data folder. It waits
   up to 60 seconds. The Linux installer and the macOS and Windows apps
   usually start Ollama themselves, so this step is often skipped.
4. **Download the model** through Ollama's `/api/pull`. The recommended
   model is `qwen3:0.6b` (about 520 MB). You can enter another Ollama
   model name. A model that is already downloaded is not downloaded again.
   The dashboard shows streamed progress and has a **Cancel** button.
   Cancel closes the download stream. Ollama keeps what it has already
   downloaded, so **Set up again** resumes. A lost connection or a stall of
   more than 120 seconds is reported the same way.
5. **Check** with the synthetic test described above (up to 120 seconds,
   because the first reply loads the model).
6. **Save** the endpoint and model only if the check passed. The setting is
   stored in `local_ai.json` in the OpenWorkGraph data folder as
   `{"runtime", "port", "base_url": "http://127.0.0.1:<port>/v1", "model",
   "checked_at"}`.

For **llama.cpp**, setup never installs anything. Start `llama-server` with
a model yourself (for example
`llama-server -hf ggml-org/Qwen3-0.6B-GGUF --port 8080`). Then choose its
model in **Set up local AI**. Setup runs the check and saves the setting.
For installation, see the llama.cpp quick start
(`https://github.com/ggml-org/llama.cpp#quick-start`).

**AI access stays off.** Setup never changes AI access. It remains a
separate switch on the Connections page, off until you turn it on. Saving
the local AI setting does not turn on grouping help (the semantic linker)
either. That has its own acknowledgement.

**Where the saved setting is used.** It is a default only; anything
explicit wins:

- Grouping help (the semantic linker) uses it when grouping help is turned
  on with no endpoint and model of its own (see `docs/SEMANTIC_LINKER.md`).
  It still sends nothing while AI access is off.
- `owg_connect.py local-model` without `--runtime` uses the saved runtime
  and port, and with `--confirm-synthetic-probe` but no `--model`, the saved
  model. `--runtime`, `--port` and `--model` override it. The JSON result
  then includes `"config_source": "saved"`.
- A saved file that is not exactly what setup writes (a
  `http://127.0.0.1:<port>/v1` base URL matching the port, a known runtime
  and a valid model ID) is ignored.

Boundaries:

- Only a local dashboard session can detect, start or cancel setup. An API
  or MCP bearer token gets HTTP 403.
- Every request goes to 127.0.0.1. The request takes only a port, never a
  host.
- Ollama model names must match
  `[namespace/]name[:tag]`: lowercase letters, digits, `.`, `_` and `-`
  (the tag may also use capitals), with no `..`, spaces or registry host.
- One setup runs at a time. A second start returns HTTP 409.
- No captured work is sent at any step.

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
