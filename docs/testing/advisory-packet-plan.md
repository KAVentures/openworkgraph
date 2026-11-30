# Bounded advisory packet planning

Operators can plan an explicit selection of original continuity actions
without repeatedly typing individual packet selections. The plan retains
complete, selected and omitted counts and retained concern flags. No action
is automatically selected based on an inferred severity or business value.

Use the same original registered continuity descriptor flags, source bundle
and independent source pin as the original advisory command. Choose
--ordinal repeatedly in desired order, or explicitly choose --all-actions.
The selection must fit the declared packet count, item and byte limits.
Nothing is silently truncated. A single oversized item refuses the plan.

```sh
python -m evals.task_context_pilot_delivery_advisory_packet_plan preview \
  --descriptor FIRST --descriptor-sha256 FIRST_PIN \
  --descriptor SECOND --descriptor-sha256 SECOND_PIN \
  --source REGISTERED_BUNDLE --source-sha256 SOURCE_PIN \
  --ordinal 3 --ordinal 1 --max-items 20 --confirm-local
```

Retain the printed plan digest. Replace preview with export-plan and add
--plan-sha256 PLAN_PIN --output NEW_PLAN_JSON. The local plan records
each packet's exact byte fingerprint, original ordinals and custody digest.
It is private and must not be sent to a provider.

Run export-packet with the original descriptor and source arguments,
--plan PLAN_JSON --plan-sha256 PLAN_PIN --packet-number N,
--output NEW_PRIVATE_DIRECTORY and --confirm-local. Replace export-packet
with verify-packet to independently reproduce the exact original selection
and compare both packet and custody bytes. Each exported directory is
compatible with the existing standalone advisory exchange commands.

Two packets can have identical minimized bytes while referring to different
original actions. The plan records this fact explicitly and retains distinct
private custody. Identical bytes do not establish independent advice,
semantic equivalence or permission to transfer any response. Consider only
the minimized packet for separate authorized sharing; never send custody.
No provider is contacted, no original action is closed, no distribution or
execution is authorized.
