# Synthetic resource selection protocol

Each question runs once per arm, in shuffled order (seed 137). Use Qwen3
0.6B Q8_0, llama.cpp b13435, no thinking, greedy sampling, identical source
catalog, two calls with 8 and 32 generated tokens, and a maximum of one
history request. A model selects SKIP or an available tool. Unsupported
decisions receive no history. The control has no history tool, raw has TRACE,
and goal has both TRACE and GOAL. The dated eleven-minute interval is fixed
before inference. GOAL uses the unmodified question and includes recent raw
rows as well as lexical anchor IDs. All evidence is synthetic.

Primary success requires exact equality after trimming whitespace, including
the citation or UNKNOWN. Also count correct resource choices and exact
event citations on the three resolvable history questions, correct abstentions
on the two unresolvable questions, and success on the catalog-only control.
Report all attempts, routing, provider token counts, median wall time including
MCP, and unknown cost. No scoring incomplete runs. No retries for wrong answers.

The fixed catalog represents a source snapshot, not a live system. Reusing the
earlier fixture, a constrained tool set, one small model and six questions
limits this to engineering diagnostics. No independent review or inference
about product impact is possible.

## Exploratory structured-output follow-up

Inspection of the first run showed free-form decisions containing descriptive
text where the dispatcher required an exact tool name. Repeat the entire
matrix separately with llama.cpp grammar constraints on both stages in every
arm. Limit decisions to SKIP and available tools. Limit answers to UNKNOWN
or a catalog letter plus SOURCE or a syntactically valid event identifier.
The grammar includes no actual event IDs, correct choices or task-specific
rules. Preserve the same prompts, model, order, budgets and scoring. This
follow-up was designed after observing format failures. Never combine the
two matrices or treat the repeat as independent confirmation.

## Observations

The primary [free-form run](free.jsonl) yielded one exact answer in each
arm. The exploratory [structured run](structured.jsonl) yielded the same
score. The only exact success in each arm was declining the ambiguous
minute. No answer cited a correct observed event. The model failed the
catalog-only control in every arm. This model and prompt combination
cannot support a product-value claim.

| Run | Arm | Exact / 6 | Right letter / 3 | Invalid decisions / 6 | TRACE / GOAL calls | Prompt / generated tokens | Median ms |
|---|---|---:|---:|---:|---:|---:|---:|
| Free | Control | 1 | 0 | 6 | 0 / 0 | 2534 / 80 | 2917.5 |
| Free | Raw | 1 | 0 | 4 | 2 / 0 | 3170 / 87 | 3902 |
| Free | Goal | 1 | 0 | 6 | 0 / 0 | 2618 / 98 | 3039.5 |
| Structured | Control | 1 | 1 | 0 | 0 / 0 | 2534 / 31 | 2601 |
| Structured | Raw | 1 | 1 | 0 | 6 / 0 | 4394 / 29 | 4311 |
| Structured | Goal | 1 | 1 | 0 | 6 / 0 | 4454 / 29 | 5019.5 |

A right letter counts the first whitespace-delimited token on a resolvable
question, even with an incorrect citation. Invalid decisions include prose
in place of SKIP. Tool availability was varied, but GOAL was never selected,
so these two runs do not measure reading goal-ranked examples. Latency
includes both generations and tool transport after server initialization.
The CPU was shared with other work. Cost is unknown because local compute
was unmetered. The model alias is operator-supplied. The fixture has no
private work, and the task truth was frozen at 019cf8c. The raw arm
projects time, title, event ID and resource reference for every returned row.

## Reproduce

Use the repository dev and gateway dependencies, the Qwen GGUF hash in
[the local diagnostic](../local/README.md), and llama.cpp b13435 on Linux
x64. The release archive llama-b13435-bin-ubuntu-x64.tar.gz had SHA-256
019514439e3397a7c83686c3529132bfe75787e6fd9893214a1416b84763f045.
With MODEL set to the GGUF path, run from the repository root in a disposable
environment. The script starts two loopback services on unused ports.

```sh
set -eu
tmp=$(mktemp -d)
llama-server -m "$MODEL" --alias owg-test --host 127.0.0.1 --port 19385 --reasoning off -t 2 -c 4096 -np 1 --cache-ram 0 &
llama=$!
python -m evals.hosted_context.disposable --state "$tmp/gateway" --port 19389 &
gateway=$!
trap 'kill "$gateway" "$llama" 2>/dev/null || true' EXIT
for i in $(seq 1 90); do
  kill -0 "$llama" "$gateway"
  test -s "$tmp/gateway/connection.json" && curl -fsS http://127.0.0.1:19385/health && break
  sleep 1
done
python -m evals.hosted_context.resource_trial "$tmp/gateway/connection.json" "$tmp/free.jsonl"
python -m evals.hosted_context.resource_trial "$tmp/gateway/connection.json" "$tmp/structured.jsonl" --structured
python -m evals.hosted_context.resource_trial "$tmp/gateway/connection.json" "$tmp/fixed.jsonl" --fixed
python -m evals.hosted_context.resource_score "$tmp/fixed.jsonl"
python -m evals.hosted_context.resource_score "$tmp/free.jsonl"
python -m evals.hosted_context.resource_score "$tmp/structured.jsonl"
```

To audit the published observations without inference, pass any committed
JSONL file to the same resource_score command.

## Fixed retrieval diagnostic protocol

Neither earlier run selected GOAL. To separate retrieval from routing, repeat
the structured answer stage once per task and arm with the same model, seed,
question order, evidence projection, grammar and 32-token answer budget.
The harness supplies no history for control, TRACE for raw and GOAL for goal.
There is no routing generation in any arm. Measure one read where applicable
and one completion together. Record the assigned action separately from model
output. Use the same exact, choice, citation, abstention and catalog metrics
and report all 18 observations, including failures. Compare within this matrix
only. This exploratory comparison measures supplied context, not autonomous
tool selection. The fixture and previous outputs were seen before this design.

### Fixed retrieval observations

The [18 recorded trials](fixed.jsonl) show a difference between retrieval
and answer quality. GOAL returned the expected event as its single anchor
on all three resolvable history questions. The model cited none of them.
The additional exact answer came from abstaining on the missing checklist.
Every arm failed the catalog-only control.

| Assigned context | Exact / 6 | Right letter / 3 | Correct citations / 3 | Correct abstentions / 2 | Prompt / generated tokens | Median ms |
|---|---:|---:|---:|---:|---:|---:|
| None | 1 | 1 | 0 | 1 | 1384 / 17 | 1746 |
| TRACE | 1 | 1 | 0 | 1 | 3220 / 17 | 4197 |
| GOAL | 2 | 1 | 0 | 2 | 3254 / 16 | 5014.5 |

The GOAL anchor also pointed at one of two records for the ambiguous
minute. A matching anchor alone cannot establish that an answer is unique.
Anchor agreement was inspected after inference as an exploratory diagnostic.
Timing includes the assigned read and one answer generation on shared CPU.
USD cost was unavailable. The fixed run used a fresh server process.
One additional correct abstention on a reused fixture is insufficient to
infer an advantage for agents or a production success rate.

## Replication

The [Qwen3 1.7B replication](qwen17/README.md) reports all 54 additional
local trials, including exact answers, abstentions, citations and tool use.
