# Prepare an entire advisory packet plan

Instead of exporting each packet individually, the local advisory batch
command prepares all independently planned packets in one new private
directory. Supply the original registered descriptor paths and pins, the
registered source and pin, and the packet plan and pin.

```sh
python -m evals.task_context_pilot_delivery_advisory_batch preview \
  --descriptor FIRST --descriptor-sha256 FIRST_PIN \
  --descriptor SECOND --descriptor-sha256 SECOND_PIN \
  --source REGISTERED_BUNDLE --source-sha256 SOURCE_PIN \
  --plan PLAN --plan-sha256 PLAN_PIN --bundle NEW_BATCH_DIRECTORY --confirm-local
```

The digest is bound to the exact absolute destination because the initial
portfolio index uses private absolute packet paths. Retain the printed
digest, replace preview with export, and add --bundle-sha256 PREVIEW_PIN.
Use verify with the same arguments to check all exact saved bytes.

The batch contains packets/packet-NN directories, portfolio-index.json,
and batch-receipt.json. Each packet directory contains the existing
minimized packet and its private custody. The initial portfolio index
already declares all planned packets exported; use its byte digest from
the batch receipt with the existing portfolio and progress commands.

A failed export may leave a partial directory without a complete receipt.
It is not a valid batch. Retain or inspect it locally; use a fresh path for
a new export. The operation never overwrites existing files.

Do not distribute the batch, custody, index or receipt. Only separately
authorized minimized packet files may be considered for external sharing.
Local export does not establish provider delivery, human review, approval,
or permission to execute any original action.
