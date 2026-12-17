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
