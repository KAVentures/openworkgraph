# Descriptive multi-reviewer agreement

Use a single exact retained adjudication preparation. Each reviewer supplies
a separate complete declaration, including pending and cannot-assess units.
Use the private agreement operator index() helper with the preparation digest
and ordered declaration path/byte-digest pairs. Distinct declared reviewer
labels are required but do not authenticate identities or independence.

Run python -m evals.advisory_investigation trial-agreement --help.

Preview/export/verify independently reproduce the original trial and review
preparation and each exact declaration. The report preserves planned reviewer
unit coverage, all declared-category contingency counts, assessable-only
contingency counts and exact rational observed agreement and Cohen's kappa
for every reviewer pair and dimension. Kappa is null when no paired judgments
exist or expected agreement equals one. No pending judgment is imputed.
Cannot-assess is a declared category, not a negative result.

The report contains private reviewer labels, task occurrence references and
digests, not original advice prose or note bodies. It is not anonymized.
No consensus judgment, independence, model ranking or truth is established.
