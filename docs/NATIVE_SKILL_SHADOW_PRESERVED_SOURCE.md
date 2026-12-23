# Selected-record source-state preservation

A successful draft-only or negative-control case may intentionally leave
one selected source record in its existing state. The original positive
operation checker cannot establish that condition. This optional workflow
compares two exact original read-only provider state receipts from the
existing source-state checker.

Before freezing the case, select the exact case ID and skill and design
a private preservation expectation in the case roster. Use a supported
opaque OWG record reference, source type, optional expected baseline
state, and independently retained source scope review digest. Download
the original expectation JSON and use its exact file SHA-256 as the
case's source-check specification. The expectation is not permission.

During the independent review, retain the original before and after
source-state receipts. The blind acceptance item must pin the before
receipt as source state and the after receipt as source check. Do not
attach a positive-operation inspection to the same preservation case.
Select those three original JSON files in the implementation review
and explicitly reconcile them with the original returned case, using a
separate reviewer label and independent review-record pin.

The comparison requires the selected record and source type to match,
both states to be available, and the declared source timestamps to
strictly bracket the single retained native session. It preserves
nanosecond precision and explicit offsets. It checks the optional
expected baseline state and whether the two reported states match.
A reported state change, inconsistent record or unexpected baseline
requires investigation even if the time window is unresolved.

Export the private evidence file separately from the native case
checkpoint. It contains original selected record references, states
and timestamps. The minimized comparison and implementation action
handoff contain no raw source-state values, timestamps or record
references. On resume, import the exact original private source evidence
against the same original returned case and independently retained pin.

Two equal states at two reported times do not establish that no writes
or intervening changes occurred, that other records were unaffected,
that the source read was authentic, or that the client caused an
outcome. This is a narrow selected-state comparison, not full audit-log
coverage or a proof of safety. A complete case may be a candidate for
separate company review only; the same independent grade and observation
requirements apply. Actual company authorization remains external.
