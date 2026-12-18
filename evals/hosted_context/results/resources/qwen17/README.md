# Larger local model replication

Repeat the [resource selection protocol](../README.md) at 449c31c with
unsloth/Qwen3-1.7B-GGUF, Qwen3-1.7B-Q4_K_M.gguf, SHA-256
`b139949c5bd74937ad8ed8c8cf3d9ffb1e99c866c823204dc42c0d91fa181897`.
Use the same reproduction commands and a single fresh server across all
three matrices in the documented order. Score every completed matrix
separately. Primary outcome is exact success including citation or UNKNOWN.
Report decisions, letter accuracy, evidence, abstentions, token usage and
latency. Local compute cost is unknown. This exploratory replication uses
previously seen synthetic tasks. Both model size and quantization change,
so compare arms within a matrix only.

## Observations

Each row covers six tasks. Letter accuracy, citations and matching anchors
have three opportunities each. Abstentions have two and catalog success has
one. Invalid decisions count free text that failed the dispatch rule.
TRACE and GOAL count completed reads. In the fixed matrix the harness
assigned each action, so there were no model decisions. Tokens are totals
across stages and tasks. Median wall time includes local inference and any
MCP read. The two CPU threads shared the host with unrelated tests, so
timings describe this run and cannot establish speed differences.

| Run | Arm | Exact | Letter | Citation | Abstain | Catalog | Invalid | TRACE | GOAL | Anchor | Prompt | Generated | Median ms |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [free](free.jsonl) | control | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 2534 | 130 | 9930.5 |
| [free](free.jsonl) | raw | 0 | 0 | 0 | 0 | 0 | 4 | 2 | 0 | 0 | 3170 | 168 | 9873.0 |
| [free](free.jsonl) | goal | 0 | 0 | 1 | 0 | 0 | 3 | 3 | 0 | 0 | 3536 | 169 | 13184.0 |
| [structured](structured.jsonl) | control | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 2534 | 51 | 7780.0 |
| [structured](structured.jsonl) | raw | 2 | 2 | 2 | 0 | 0 | 0 | 6 | 0 | 0 | 4394 | 53 | 14890.0 |
| [structured](structured.jsonl) | goal | 2 | 2 | 2 | 0 | 0 | 0 | 5 | 1 | 0 | 4461 | 54 | 12728.0 |
| [fixed](fixed.jsonl) | control | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 1384 | 37 | 5385.0 |
| [fixed](fixed.jsonl) | raw | 2 | 2 | 2 | 0 | 0 | 0 | 6 | 0 | 0 | 3220 | 41 | 12089.5 |
| [fixed](fixed.jsonl) | goal | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 6 | 3 | 3254 | 33 | 11414.0 |

Free-form answers had no exact successes. On the sheet question the goal
arm used TRACE and returned `evt-price-001 A`. The citation was present and
correct, but the letter was last, failing the frozen format and first-letter
checks. No answers were repaired or rescored.

With structured output each history-enabled arm scored 2/6 (33%) versus
1/6 (17%) for control. Both exact successes used TRACE on the pricing sheet
and Salesforce questions. The control correctly abstained on the ambiguous
minute. Neither history-enabled arm abstained correctly on either unresolved
case. The only autonomous GOAL read was on the catalog question, which did
not need history. Every arm failed that question.

With fixed retrieval, GOAL returned the expected anchor for all three
resolvable history questions, but only the sheet answer was correct.
The model returned UNKNOWN for both timestamp questions. Raw history
again yielded two exact answers. This shows that supplying the expected
anchor did not ensure correct use. Six reused questions with one run per
arm and no independent review do not establish an OWG benefit, a reliable
difference between retrievers, or safety on real work.
