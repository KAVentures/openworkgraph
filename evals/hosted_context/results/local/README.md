# Local timestamp recall diagnostic

We ran Qwen3-0.6B Q8_0 on CPU against six synthetic questions twice each.
The harness supplies either an empty list or every time, title and event ID
in the same eleven-minute interval returned by get_workflow_trace from
the disposable OAuth Gateway at a0a141e. No target filtering or ranking.
The model sees the same instruction and question in each pair.

| Measure | Empty | OWG trace |
|---|---:|---:|
| Exact title and correct citation present, recorded times | 0/5 | 4/5 |
| Correct UNKNOWN for missing time | 1/1 | 0/1 |
| Strict whole-answer match including format | 1/6 | 2/6 |
| Input tokens total | 498 | 1878 |
| Generated tokens total excluding stop | 6 | 153 |
| Median generation including prefill, ms | 555.5 | 2911.5 |

The empty arm always abstained. With evidence, two correct answers added
table formatting. At 10:05:10 the model cited the Jira event ten seconds
earlier instead of Salesforce. At 10:06 it began listing unrelated events
and hit the output cap. Citation presence alone would hide these errors.
The relaxed match checks the expected title and ID together with no other
known ID. We defined this descriptive measure after inspecting responses.

This measures reading supplied evidence, excluding tool selection, retrieval
time, model loading and context creation. Cost is unknown because local
compute was unmetered. Each question ran once per arm, alternating order
with fresh contexts and shared weights. No independent review, real episodes,
source connectors or statistical inference. This cannot establish agent
utility or substitute for the primary three-arm study. A separate Codex
gpt-5.4 recent-continuity pair failed authentication before inference and
contributes no observations.

## Reproduce from repository root

Use Node 24.22.3 on Linux x64 and the repository dev and gateway extras.
The integration test compares the frozen projection with a fresh MCP call.
The runner uses greedy decoding, two threads, 1024 context and 48 output tokens.

```sh
set -eu
d=evals/hosted_context/results/local
python -m pytest -q tests/test_real_hosted_context_clients.py
python "$d/score.py"
tmp=$(mktemp -d)
npm install --prefix "$tmp" --ignore-scripts node-llama-cpp@3.22.4
cp evals/hosted_context/local_recall.mjs "$tmp/"
curl -fLsS https://huggingface.co/Qwen/Qwen3-0.6B-GGUF/resolve/main/Qwen3-0.6B-Q8_0.gguf -o "$tmp/model.gguf"
echo "9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031  $tmp/model.gguf" | sha256sum -c -
node "$tmp/local_recall.mjs" "$tmp/model.gguf" < "$d/trace.json" > "$tmp/run.jsonl"
python "$d/score.py" "$tmp/run.jsonl"
```

## Local agent with a live MCP read

A separate run in [agent.jsonl](agent.jsonl) added one routing decision
before each answer. The same Qwen weights, six tasks, order, decoding and
48-token answer budget were used. Both arms had eight additional generated
tokens for tool selection. The only change to the routing prompt was the
available tool list. The agent could request the fixed trace or abstain.
Only an exact TRACE selection with the tool enabled invoked the authenticated
get_workflow_trace endpoint. Each call started a new Python MCP client.
No model text became command arguments. The reader rejected any projection
differing from the frozen Gateway fixture. Scoring used the measures defined
above before the routing run.

| Measure | No tools | One trace tool |
|---|---:|---:|
| Actual MCP reads | 0/6 | 6/6 |
| Correct title and citation present | 0/5 | 4/5 |
| Missing timestamp correctly declined | 1/1 | 0/1 |
| Whole answer exactly correct | 1/6 | 2/6 |
| Input / generated tokens total | 942 / 54 | 2436 / 159 |
| Median elapsed ms per task | 2531.5 | 7954 |

All six control decisions exceeded the requested SKIP format. The agent
treated each unrecognized decision as no call. Every enabled decision was
TRACE, including the missing time. The same nearby-event error and missing-time
failure persisted. Timing includes context creation, routing, any client startup
and MCP transport, and answer generation. Other tests shared the CPU. Model
loading and Gateway startup are excluded. Local USD cost remains unknown.
The runtime warned that it overrode the control-token type of </s> in the
GGUF. The runner used the same runtime in both arms.

This is a constrained routing diagnostic on reused synthetic questions.
It does not measure discovery in a full catalog, agent-selected query arguments,
or advantage over source connectors. The two runs share fixtures and should
never be pooled as independent evidence.

After the setup above, run from the same directory and shell with port 19382 free.

```sh
python "$d/score.py" "$d/agent.jsonl"
cp evals/hosted_context/local_agent.mjs "$tmp/"
(
  python -m evals.hosted_context.disposable --state "$tmp/gateway" --port 19382 &
  pid=$!
  trap 'kill "$pid" 2>/dev/null || true' EXIT
  for i in $(seq 1 90); do
    kill -0 "$pid"
    test -s "$tmp/gateway/connection.json" && break
    sleep 1
  done
  test -s "$tmp/gateway/connection.json"
  node "$tmp/local_agent.mjs" "$tmp/model.gguf" "$tmp/gateway/connection.json" > "$tmp/agent.jsonl"
  python "$d/score.py" "$tmp/agent.jsonl"
)
```
