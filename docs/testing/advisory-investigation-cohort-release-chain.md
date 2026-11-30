# Audit retained release context continuation

The chain audit accepts one to twelve explicit retained context stages
from the same independently reproduced release history. Each stage
contains its exact plan, all canonical page files, receipt and independent
receipt digest. Every stage is rebuilt before the comparison.

Only the exact unfinished query roster may continue. Query identities,
original selected populations and cursor offsets must be unchanged;
new stage page and aggregate byte budgets may differ. Completed queries
are never repeated. Missing or extra files and changed receipt bytes
are refused. Zero-page stages are visible, and identical repeated
stage receipts are rejected.

The chain maintains original query ordinals even when earlier completed
queries disappear from later plans. It reports cumulative emitted rows,
remaining rows, completion stage, and exact page references. A prefix
omitted by the initial cursor remains omitted even after all subsequent
queries finish. Different query populations can overlap.

The result is a custody report, not proof of external AI consumption,
independent cases, real-world implementation success or authority.
