# Explicit retained investigation history

The history projection compares two to twelve explicitly ordered retained
snapshots belonging to one immutable investigation plan. Each snapshot
contains an independently verified evidence report, or a null report and
pin, and an optional independently verified acceptance report. Snapshot
labels are unique and declared dates cannot move backwards.

The report distinguishes unknown report gaps from explicit missing
artifacts and measurements. It records exact retained byte identity,
first observation, previously observed digest reappearance, replacement
and declared removal. A gap does not prove a removal or reappearance.

Numeric observations distinguish an explicit zero from missingness and
threshold regression from dependency blocking. A locally accepted report
for one task evidence digest never transfers to another digest. Repeated
identical evidence is an observation of retained bytes, not a new task
attempt.

All output counts reconcile against the original task, artifact and
criterion populations. Private notes, raw artifact contents and owner or
reviewer labels are omitted. Declared dates are not independently verified
chronology. This workflow does not establish historical completeness,
actual task execution, authenticity, measurement truth, approval or
business outcome.
