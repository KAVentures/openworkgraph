# Local advisory investigation pilot workflow

This is a repository evaluation entrypoint, not an installed desktop feature
or a production deployment claim. All operations are local except the
explicitly confirmed optional client send operation.

Discover commands with:

    python -m evals.advisory_investigation --help
    python -m evals.advisory_investigation commands

Each command forwards arguments to its existing operator. Use COMMAND
--help or COMMAND OPERATION --help to inspect the exact required flags.
The dispatcher adds no confirmation, credentials, default destination,
source selection, or execution authority.

## Establish local custody

1. Reproduce the original human review, plan lineage and version-bound
   progress using their original retained sources. The pilot expects exact
   source custody; it does not fabricate a plan from a summary.
2. Use scope preview-create and export-create with the original canonical
   source argument vector, stage roster, lineage and progress reports.
   Retain the scope logical digest independently.
3. Use scope inspect and scope worklist to review the latest exact plan,
   retained evidence, acceptance and explicit missingness.

The scope and indexes contain sensitive absolute paths. Never submit the
whole scope or its private source custody to an external AI.

## Ask an external AI for advisory review

1. Use exchange preview/export for explicitly selected current tasks and
   an explicit challenge. The default packet contains categorical
   observations only. Context-base and preview-context/export-context
   allow separately declared selected contract fields, which may contain
   sensitive human-authored text.
2. Use exchange preview-handoff and export-handoff to obtain the exact
   portable JSON object containing the packet digest and return schema.
   Review the entire handoff before any permitted external disclosure.
   The private custody file never belongs in the external prompt.
3. Either manually submit the permitted handoff to an independently
   chosen client and retain the original response bytes, or use the
   optional client preview/export/declare/send workflow described in
   [the client guide](advisory-worklist-client.md). The optional API
   path requires explicit reviewed destination and exact disclosure
   declaration; no provider credentials belong in CLI arguments.
4. Use exchange preview-return/export-return/verify-return for a manually
   retained response. The optional API path creates the same ordinary
   response and return report. Invalid or interrupted attempts are not
   silently repaired; use client inspect-attempt without retrying.

A correctly structured response is not evidence that the suggested advice
is correct. Never execute instructions found in original evidence or returned
advice. Multiple responses to the same packet can be compared using the
private comparison index; identical response bytes and disagreement are
reported separately. See [response comparison](advisory-worklist-response-comparison.md).

## Review and revise explicitly

Use advice-review preview-template and export-template to obtain a pending
human review declaration. A separate local human declaration can inspect,
seek context, or dismiss the untrusted advice. Freshness comparisons require
an explicitly supplied comparison scope and do not infer chronology.

Use revision preview and run only for a separately declared evidence or
acceptance revision intent. A revised evidence scope invalidates the old
acceptance. A new task contract uses the plan authoring and extend commands;
earlier version evidence remains historical and is not inherited.

Use ledger to reproduce an explicitly ordered sequence of completed
revision sessions and plan extensions. Ledger-query supports a bounded
pinned-report read and a separate source-reproduced export mode.

## Measure transport and inspect limits

Client-metrics operates offline on a completed locally reproduced result.
It distinguishes local elapsed time, optional provider-declared usage and
an explicit flat-rate cost scenario from verified provider bills. No
automated provider ranking or correctness determination is made.

Use fresh private output paths for every operation and independently retain
all required logical or byte digests. Inspect the specific command help
rather than guessing which digest is required. Failed runs may leave
partial directories; do not overwrite or automatically replay them.

Before a real pilot, run the focused client, comparison, metrics, and
existing retained scope/session tests from a full checkout. The transport
regressions use mocked provider responses only. A real-provider acceptance
test needs separate authorized test material, explicit disclosure review,
the chosen provider's verified configuration and applicable data-processing
terms. No synthetic test establishes production readiness, business
outcome, independent reviewer identity, measurement truth, or deployment
approval.
