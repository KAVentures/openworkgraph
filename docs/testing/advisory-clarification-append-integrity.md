# Artifact-only append integrity inspection

Use this route only to verify retained private append artifacts against
an independently recorded outer receipt digest when original source
reproduction is unavailable or unnecessary for an initial check.

It does **not** substitute for the ordinary lineage append, human
decision custody or refresh custody source-bound verification. It
does not authenticate a human, independently verify source truth or
latest chronology, or prove that prior sessions really were retained
as claimed. The supplied independent digest must come from an
appropriate trusted record outside the package being inspected.

## Supported packages

Use the dispatcher route
`customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-integrity`
with `--kind` set explicitly to one of:

- `ordinary_lineage`: standard multi-package trace append.
- `human_decision`: original retained human decision append custody.
- `refreshed_human_decision`: retained refresh append custody.

Supply `--package`, `--package-sha256` (the independent outer
receipt digest, not a digest read from the untrusted package),
`--max-inspection-bytes`, and `--confirm-local`.

Run `preview`, with `--show-private-json` if required. The result
contains only aggregate counts, artifact-level digests, exact
verification flags and explicit limitations. No original private
source path, stable item/claim identifier or artifact contents are
included in the report. The package itself remains private.

Use `export` with an exclusive private output path and independent
preview digest in `--expected-sha256`, then `verify` to reproduce
the summary. The output cannot be placed inside the inspected package.

## Checks

The verifier bounds the total input and each file, requires exact
fixed file names and canonical JSON bytes, matches the independent
outer receipt digest, and reproduces the nested ordinary lineage and
portfolio receipts byte-for-byte from the retained artifacts. It
validates exact selected occurrence and prepared job identities,
new coverage index session bindings and retained coverage rows,
transition order, capacity arithmetic and selected/nonselected
retention consistency. Custody packages additionally check that
the audit and outer receipt agree with the ordinary append and
each other, including deferral and outside-scope counts and fresh
decision relation counts.

The retained next coverage index contains private source path strings.
The verifier checks their shape and exact byte binding but never
resolves or opens any of those paths, or any source referenced inside
the artifacts. It rereads only the inspected package's fixed files.
A matching outer digest establishes integrity relative to that
independent digest, not the validity of the upstream human decision,
the actual pre-append source snapshot, the provenance of the digest,
or any external business outcome.

Use the original source-bound verification route for those additional
checks where applicable. Even source-bound checks do not infer
reviewer identity, semantic relevance, company approval, or execution
authorization. Sequential reads are not a transactional snapshot.
