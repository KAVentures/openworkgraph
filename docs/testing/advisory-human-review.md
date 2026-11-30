# Independent human review of selected advisory history

This is a local review workflow, not an approval process. An external AI's
suggested step is merely advice. Each original action remains open even
when a reviewer chooses to investigate a listed step. The history must be
retained and independently pinned as in advisory-history.md.

Use the original packet, history index, and history bundle flags for all
commands. The template command recomputes all original comparisons and
retained responses. It provides exact selected item numbers, original
allowed review steps and retained concerns without emitting model rationale
or human note content. Observation counts include repeated observations,
not independent votes or evidence.

```sh
python -m evals.task_context_pilot_delivery_advisory_human_review template \
  --packet PACKET --packet-sha256 PACKET_PIN \
  --index HISTORY_INDEX --index-sha256 INDEX_PIN \
  --source HISTORY_BUNDLE --source-sha256 HISTORY_PIN \
  --output NEW_TEMPLATE_JSON --confirm-local
```

Retain the printed template digest. Replace template with declaration-template,
and add --template TEMPLATE_JSON --template-sha256 TEMPLATE_PIN, changing
--output to a new declaration path. Every item starts pending with no
synthetic review evidence. For an actual declared human review, set state
to investigate_listed_step, decline_advice, or need_more_context, supply
a declared reviewer ID, ISO calendar date, unique private note absolute
path and exact note byte SHA-256. Only investigate_listed_step allows
a selected_step, which must be one of the original template's listed steps.
Notes must be distinct private nonempty UTF-8 files, not shared across items.
The declaration JSON must be canonical, and its exact byte digest retained
independently. No reviewer identity or independence is attested.

Use preview with the original input flags and --template, --template-sha256,
--declaration, --declaration-sha256, replacing --output. Then export or
verify with --bundle NEW_PRIVATE_DIRECTORY and --bundle-sha256 PREVIEW_PIN.
All original data, notes and declaration bytes are rechecked. The private
JSON retains declared dispositions and note fingerprints, not note text;
the ordinal-only HTML excludes reviewer names, paths and model rationale.
Neither a selected step nor complete declared review establishes truth,
approval, original gate closure, or deployment authorization.
