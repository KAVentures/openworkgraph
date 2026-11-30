# Explicit matched investigation outcome comparison

Freeze an explicit protocol against the last snapshot of a verified
baseline investigation history. Each selected criterion refers to the
exact original task and criterion definition, with an explicit increase
or decrease direction, minimum integer improvement, and optional
requirement that the original follow-up threshold be met.

The protocol specifies a new snapshot label and ordinal. Comparison
requires an independently reproduced extended history that preserves
every original baseline header, task observation and transition. The
follow-up must match the specified label and ordinal. Earlier or changed
history cannot be silently substituted.

The output compares only explicitly selected matched criterion endpoints.
A missing report and a missing declared measurement are distinct states.
Neither is imputed as zero. Each comparable pair reports exact signed
difference and directional improvement in its original unit. Unlike
units are not aggregated. Repeated identical observation bytes are
marked explicitly rather than treated as independent measurements.

A retained protocol digest does not establish when the protocol was
created. Selection, chronology, actual task execution, measurement truth,
causal effect, business outcome and ROI all remain unverified. This
offline categorical comparison is not a real matched-arm experiment or
a deployment decision.
