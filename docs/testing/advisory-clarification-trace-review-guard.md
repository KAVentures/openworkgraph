# Guarded reconciliation of traced handoff jobs

Refs #1663, #1726, #1728, #1729. The original trace package is immutable.
A later human review may no longer match the exact declaration used to
author that package. This opt-in route adds a source-bound review match
guard to the existing authoritative reconciliation and append workflow.

## Prepare and inspect

1. Retain the original prepared review package, explicit human review
   declarations, reason indices, trace selection and trace package.
2. Build the source-history observation index with the **first** supplied
   observation exactly matching the retained trace preparation. Include
   later independently retained progress observations in explicit order.
3. Reproduce the source history and retain its exact digest. The last
   supplied observation is explicit; it is not proof of actual latest
   chronology or absence of other reviews.
4. Invoke the advisory investigation dispatcher route
   `customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-guard`.
   Use the same preparation and observation index flags as the history
   route, plus the exact source-history reproduction digest,
   trace selection and package paths/digests, trace byte maximum, and
   independently current portfolio/coverage bindings.
5. Run `preview` or `candidates`. Candidate disclosure requires explicit
   private JSON. The guard distinguishes:
   - pending trace with exact matching last supplied review;
   - pending trace with missing last review binding;
   - pending trace with changed last supplied review;
   - already retained exact trace;
   - already retained different trace.
6. Only a pending trace with exact matching last review can be selected.
   Missing or changed review bindings require a new explicit review/trace
   process, not automatic adaptation of old associations. A restored
   exact match is separately disclosed with prior differing/missing
   observations; it is not automatic confirmation of chronology.

## Explicit append

Use `selection-preview` with the exact guard digest and repeated
`--job JOB GUARD_ROW_SHA256` flags in declared retained arrival order.
Export the selection with the exact preview digest. Then
`package-preview` and `package-export` with the retained guarded
selection path/digest and independent preview digest. Use new private
output paths. Verify with the same original sources and exact digests.

The resulting package includes the existing authoritative reconciliation
products and receipts, plus the guarded status, selection and separate
guard receipt. The previous index remains unchanged. The original
transition's session identity and arrival-order checks are not relaxed.

## Boundaries

The guard reproduces every observation, the retained original trace
package, and the independently current portfolio. Original observation
and trace files are reread after comparison and again after append
reproduction. Source reads are sequential, not a transaction. The
guard checks only the last explicitly supplied exact review, and cannot
rule out unobserved later reviews. It does not authenticate reviewers,
evaluate meaning, establish approval, resolve questions, modify a source
system or authorize execution.

The earlier reconciliation route remains available as an explicitly
separate unguarded operation. This route is an additional conservative
operator workflow, not an enforcement mechanism for all callers.
