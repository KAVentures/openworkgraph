# Offline review of exact source history

This is an operator-facing companion to the source-bound history tool.
It reproduces the original history before each scope preview, package
preview, export or verification. It requires the exact independently
retained source-history reproduction digest. The HTML is static and
offline; no scripts, external resources, automatic actions or source
access are embedded.

## Explicit scope

Use the advisory investigation dispatcher route
`customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-source-history-render`
with the same original preparation and observation index arguments as
the source-history tool, plus `--reproduction-sha256`.

1. Run `scope-preview` with repeated `--transition` and `--job`
   ordinal flags, in ascending order, and explicit
   `--disclosure-mode counts_only` or `exact_identity`.
2. Run `scope-export` with the same flags, `--output` and
   `--expected-sha256` from the exact scope preview. The scope is a
   canonical private JSON declaration, not a source authorization.
3. Run `package-preview` with the retained `--scope`,
   `--scope-sha256` and explicit `--max-package-bytes`.
4. Run `package-export` with those same arguments, a new private
   output directory, and the exact package preview digest.
5. Inspect `private-history-review.html` locally. The package also
   includes a canonical summary, job CSV and exact file receipts.
   Exact-identity mode additionally includes changed claim and citation
   CSV files. A separate reproduction receipt binds the entire package
   to the original independently reproduced history.
6. Use `scope-verify` and `package-verify` with the original arguments
   and independently recorded digests to recompute and compare every
   output byte. Unexpected files or altered bytes are refused.

## Disclosure and limitations

Counts-only export omits the private stable claim, citation, item and
supplement identifiers. Exact-identity mode includes the selected claim
and citation digest identities, but still does not include free-form
captured content, proposal text, reason text, reason digests or file
paths. Stable identifiers remain private; neither mode authorizes
external distribution.

The summary retains selected and omitted job, changed claim and changed
citation observation denominators. These are occurrences across
transitions, not unique independent pieces of evidence. A narrow
selection does not imply the excluded transitions or jobs were reviewed.

Missing bindings, zero-claim reviews, changed citation states and changed
reason digests remain distinct. The exported review does not establish
reviewer identity, semantic correctness, chronology, approval,
question resolution, gate clearance, execution authority or source truth.

CSV cells accept only fixed categorical states, validated hexadecimal
identities, nonnegative integers, booleans and blanks. HTML text is
escaped and protected by a restrictive content security policy. Package
creation and verification enforce exact scope, file names, byte
receipts and an explicit total byte limit. Detail mode refuses more
than 10,000 selected changed claim and citation rows rather than
silently truncating. Use a narrower scope or counts-only mode.
