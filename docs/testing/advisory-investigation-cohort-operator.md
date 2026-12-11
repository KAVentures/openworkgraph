# Operate a frozen matched cohort using retained source histories

Run:

    python -m evals.task_context_pilot_delivery_advisory_investigation_cohort_operator --help

Retain a canonical cohort specification from the cohort projection with
an independently recorded SHA-256 digest. The source index explicitly
declares one row for every frozen case, in its original order. Each
row either supplies complete matched outcome source custody or a null
source declaration.

For preview-index and export-index use --cohort-spec and its independent
byte digest. Repeat --case-source with the case ID and twelve fields:
baseline history index path/pin, baseline history report path/pin,
extended history index path/pin, extended history report path/pin,
matched protocol path/pin, retained outcome report path/pin. Use twelve
hyphen markers for a missing case. The index is private.

Preview, export and verify additionally require the original history
operator plan flags and the retained cohort index and independent pin.
The CLI handles a single original plan. The Python API takes an explicit
mapping of original investigation plan logical pins to the existing
history operator base tuples, including multiple distinct original plans.

Every retained outcome is recomputed from original verified baseline and
extended history artifacts and exact protocol bytes. A repeated outcome
source is reused within one pass only, and independently recomputed in
a second pass. Outputs, the roster, and its index must be outside source
custody. Incompatible reuse of source paths is refused.

The index authoring step verifies the explicit source mapping structure,
not the underlying outcome bytes; the subsequent preview verifies the
complete retained sources. Missing reports remain visible. The cohort
does not authenticate case independence, establish causal effects or
claim measured ROI.
