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
