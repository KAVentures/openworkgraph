# Explicit private pilot criteria

The policy module binds an exact frozen trial specification and one ordered
criteria declaration per arm. All thresholds are integer basis points:
5000 means one half, 10000 means the entire frozen population. Transport
elapsed time uses integer milliseconds. No pricing, threshold or provider
is selected automatically.

Author with the pure trial_policy.criteria() and specification() helpers,
retain canonical JSON and an independent byte digest. For each arm explicitly
declare minimum pinned completion, minimum pinned timely completion, elapsed
limit, minimum usable declared usage coverage, minimum favorable and maximum
original adverse declaration fractions for each of the four review dimensions.
Thresholds should be retained before collecting observations; the software
does not authenticate declaration chronology.

Run python -m evals.advisory_investigation trial-policy --help. Preview,
export and verify require the original source index, frozen specification,
attempt index, trial report, selection, preparation and agreement custody.
An optional exact resolution declaration can be supplied. The operator
reproduces all original retained sources. No provider is contacted.

Transport criteria are exact retained snapshot coverage, not assertions about
whether missing attempts transmitted. The quality criteria retain the full
planned task-occurrence population: unselected, incomplete, unresolved and
cannot-assess occurrences are unknown. All declared reviewers must be
assessable and agree, or an explicit resolver declaration must exist, before
a favorable or unfavorable classification is counted. Partial agreement
remains unknown. Original adverse declarations are independently tracked;
a favorable resolution does not erase any adverse declaration. Absence of
an adverse declaration is known only if every declared reviewer assessed it.

The lower and upper fractions are deterministic missingness bounds, not
confidence intervals. A criterion meets the threshold only if the entire
possible interval meets it, does not meet it if the entire interval fails
it, and otherwise remains unresolved. Even all criteria met is not deployment
approval, provider ranking, independent correctness or business outcome.
Keep the original report and every declaration private.
