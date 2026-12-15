# Private frozen trial economics

Use the original frozen study, retained attempt index and trial report.
For every exact arm provide one tariff via review_client_metrics.tariff()
and trial_economics.arm_tariff(), then create the canonical roster via
trial_economics.specification(). All tariffs must bind the exact model and
endpoint and use a common explicitly declared currency. No FX conversion or
price lookup is performed. Rates are integer millionths of a currency unit
per million tokens.

Run python -m evals.advisory_investigation trial-economics --help.
Preview, export and verify independently reproduce the original trial
matrix and tariff roster. The report retains each frozen trial's scenario
state, measured subtotal, missing coverage, per-task descriptive ratios,
paired cost differences only for both measured case/replicate observations,
and distinct result/tariff subtotals separately from occurrence subtotals.

The observed subtotal divided by all planned task occurrences is explicitly
not the actual mean cost: unmeasured attempts may have incurred charges.
No full-population cost total is produced when any trial is unmeasured.
Repeated retained result digests cannot establish separate bills, and
deduplicated scenario subtotals are not verified invoices.

The calculation excludes cache/tier/region pricing, taxes, service charges
and all other costs. It establishes no actual billed cost, cost upper bound,
ROI, provider ranking, outcome or authorization. Keep reports private.
