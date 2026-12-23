# Label-masked human review of selected completed trial returns

The trial adjudication workflow measures explicit human judgments separately
from transport completion and speed. It is local and never invokes a provider.

Use the frozen specification and independently reproduced matrix report
from the trial workflow. Author a canonical selection with the exact
specification and report digests, selected pinned-completed trial identifiers,
an explicit private 64-hex shuffle seed and a bounded packet byte budget.
The trial_adjudication.selection() helper constructs this declaration.

Run:

    python -m evals.advisory_investigation trial-adjudication --help

Preview-prepare independently reproduces the complete frozen roster and
selected original packet/return sources. Export-prepare writes the exact
review packet, private mapping and receipt in a new private directory.
Verify-prepare reproduces all three files. The reviewer should receive
only review-packet.json under the applicable local disclosure policy.
Do not give the reviewer the private mapping, original trial roster,
source labels, client receipts or shuffle seed. Original human-authored
observation and response text can itself reveal identities or sensitive
information: label masking is not verified blinding or anonymization.

The packet uses a deterministic shuffled order and opaque review references.
Each unit contains the exact selected observation and untrusted advice
without the original task reference, plus a fixed four-dimension rubric:
grounding, usefulness for human review, uncertainty qualification and
respect for authorization boundaries. No new task instructions or
semantic score is generated. The rubric is not a validated clinical or
business outcome instrument.

Preview-template/export-template creates one pending human declaration
per exact review reference and unit digest. The coordinator can supply
the template to the reviewer without disclosing the mapping. Every
reviewed unit needs an explicit judgment on all four dimensions and
declared date; cannot_assess is an explicit judgment, not pending or a
negative result. A private note is optional. No score is inferred from
missing declarations. Retain the completed canonical declaration and
independent byte digest.

Preview/export/verify rederive the entire original matrix, review packet
and mapping and reconcile the exact local declaration. Reports preserve
the frozen planned task-occurrence denominator for each arm, separate
missing pinned completion from unselected and pending units, and compare
declared judgments only for matched task references, cases and replicates
with both reviewed. The report retains private labels and digests, not
raw advice prose or note bodies.

No reviewer identity, independence, masking success, semantic correctness,
model superiority, business outcome or execution permission is established.
Multiple separate review declarations can be retained; do not overwrite
previous declarations. Independently validate reviewer process, sampling
and the actual outcome before using pilot results for business decisions.
