# Compare retained runtime reports across reviewed windows

In the existing target runtime link panel, collect or restore the later
reviewed runtime mapping and original snapshots. Open **Compare two
retained runtime reporting windows**. Load a previously retained earlier
mapping with its independent pin, then retain selected original earlier
snapshots with independent pins. Both mappings must identify the same
exact frozen fleet and original target request, package, decision and
binding inventory. Their reported start-time windows must be ordered
and disjoint; adjacent half-open windows are allowed. A review minute
must not precede the later mapping review.

Every selected target remains visible, including two unmapped targets,
changed deployment or expected-spec mappings, missing earlier or later
snapshots and complete zero-run windows. Missing evidence is unknown,
not zero. A remapping is visible but is not compared as if it were the
same deployment and expected specification.

The comparison reconstructs both original mapping documents and every
supplied independently pinned retained snapshot using the existing
local evidence contract. It does not reconstruct the private original
fleet scope or independently authenticate either source snapshot.
Keep the original fleet, both mappings and all private snapshots for
separate review.

The report distinguishes all reported runs from the subset reporting
the reviewed expected spec. For each comparable target, counts and
count changes are exact. Shares and later-minus-earlier differences
are rational fractions; a zero denominator yields unknown, not zero.
For unequal windows, exact counts per declared window minute and
differences are shown separately. No rates are pooled across targets.
The report displays attached-design changes and original declared
release-expiry start counts without asserting actual permission.

If a run ID or digest repeats in the same deployment across disjoint
windows, the selected target is not comparable; the collision is shown.
Collisions across deployment remappings are also shown. No original
run IDs, raw step content or source contents are exported. Retained
run populations are not independent or necessarily complete actual
execution populations, and reported outcome flags are not independently
verified business outcomes. Neither a changed report rate nor an
unchanged spec demonstrates improvement or actual execution of a
particular skill. No statistical significance or causal claim is made.

Enter an opaque reviewer label, an independently retained review digest
and declared comparison UTC minute. Explicitly compare, then download
the minimized artifact and retain its digest independently. To reproduce,
select the same original mappings and snapshot inventories and revalidate
the saved comparison. Editing either inventory invalidates the displayed
comparison. This workflow performs no provider, runtime, source or
deployment operation and cannot grant approval.

```sh
node --test tests/js/implementation_delivery_skill_runtime_comparison.test.mjs
python -m pytest -q tests/test_implementation_delivery_routes.py
```

The company release browser regression additionally collects an empty
adjacent earlier window from the actual isolated local monitoring store,
compares it with the 101-run later window, checks the unmapped target
and unknown earlier share, revalidates the artifact, and confirms that
removing the earlier snapshot invalidates the displayed comparison.
The observations are synthetic and do not establish actual deployment.

## External AI improvement companion

After comparing the windows, open **Prepare selected findings for
external AI improvement review**. Select up to ten exact target
findings, including missing and noncomparable populations if useful.
For each, choose a reviewed investigation focus and independently
retained selection review pin. Declare the overall reviewer label,
review record and minute. Explicitly freeze the minimized companion.
The original comparison and both original snapshot inventories are
revalidated; all unselected target results and deployment IDs are
omitted, including unselected sides of duplicate-report collisions.

The companion includes selected exact assignment/version lineage,
retained report counts, denominator-aware metrics, gaps and comparison
limitations. It does not contain original run identifiers, step
contents, source records or the original private proposal. It is not
a new proposal contract or observed-event evidence. Keep the original
prepared human-work evidence and reviewed implementation proposal
separately. An authorized external AI may use the companion to
investigate possible alternatives and return an existing complete
evidence-linked implementation proposal for the existing structural
and human review flow. The company must independently review any
material changes, source outcomes, policy, permissions and held-out
cases. No external AI is called or automatically given this context.

Retain the companion digest independently. Revalidation requires the
exact original comparison and snapshot population. Changing the
comparison or selected findings invalidates a prepared download.

The production browser fixture also exercises selected feedback export,
exact revalidation and removal invalidation without invoking an external AI.
