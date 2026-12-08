# Reusable private manual evidence source-binding profiles

The source-bound manual evidence workflow deliberately replays every
originating artifact. As the workflow grows, repeating dozens of CLI
source flags for every preview, export and verification is cumbersome.
The `manual-evidence-profile` route retains the source bindings in
one canonical private file without weakening downstream verification.

Profiles support a fixed chain of local stages, from the evidence-plan
import through request review, manual collection, opaque return intake,
selected evidence, human questions and returned analysis import.
No provider client, send operation, arbitrary module, shell, output
destination, local confirmation or disclosure permission can be stored.

## Inspect the stage contract

```sh
python -m evals.advisory_investigation manual-evidence-profile schema \
  --stage request-inspection
```

The schema lists the exact required source flags, their types and fixed
choices, and permitted operation-specific fresh controls. The source
field contract is collected from the existing operator's argument
builder, not duplicated in a second validator. A new unsupported
binding shape fails closed rather than silently accepting it.

Use the Python helper `input_value(stage, values)` to create a
canonical bindings JSON object. Its keys are complete long flags
including the leading double hyphen, and values are typed: absolute
canonical private paths, independent lowercase SHA-256 digests,
positive integer byte limits or the fixed source kind. Author the
input independently from the original source artifacts. The profile
does not inspect or authenticate the source content at authoring time.

Create the profile:

```sh
python -m evals.advisory_investigation manual-evidence-profile create-preview \
  --stage request-inspection --bindings /private/bindings.json \
  --bindings-sha256 INDEPENDENT_INPUT_SHA256 --confirm-local
```

Record the preview digest independently. Use create-export with the
same arguments plus --output and --expected-sha256. The output must
be a new private file; create-verify reproduces its exact bytes.
The describe operation shows stage, digest and binding count, never
the private binding values. Keep profiles and binding inputs private:
they contain local paths and source identities.

## Invoke one existing local operation

```sh
python -m evals.advisory_investigation manual-evidence-profile run \
  --profile /private/source-profile.json --profile-sha256 PROFILE_SHA256 \
  --local-operation inspection-preview --confirm-local
```

For inspection-export, supply a fresh --output and
--expected-sha256 from its exact preview. For declaration authoring,
supply fresh choices and inspection package bindings as listed by
schema. A profile stores no authorization. Every invocation requires
a separate explicit operation and confirmation. Private JSON output
requires an additional fresh opt-in and is refused for text-bearing
scope and declaration authoring operations. The underlying operator
still enforces its original explicit confirmations, source pins,
private file boundaries, byte budgets and output verification.

No shell is used: a fixed registry routes exactly one local operation
and each typed value is encoded as one argument. Stored source
bindings cannot be overridden by fresh controls. Source profile files
must be outside the original source/output populations. Source paths
are checked for canonical representation and nonsymlink shape, but
only the original operator verifies their contents and privacy.
Sequential reads are not atomic.

## Extend rather than retype

For the next stage, inspect its schema. Use the same input helper to
author only the additional required fields. Then use extend-preview
with --parent-profile, --parent-profile-sha256, --stage, --bindings,
--bindings-sha256 and --confirm-local. A target stage must be a strict
superset of the original source contract; all existing values remain
byte-for-byte unchanged. No source override, stage rollback or implicit
operation is accepted. Retain the new profile with extend-export and
verify it with extend-verify. Parent profile remains unchanged and
its exact digest is retained as lineage metadata, not a proof of
source truth.

These profiles improve ergonomics, not source verification speed or
authorization. They do not execute external AI, send data, choose a
business task, or infer source meaning.

## Optional offline binding authoring worksheet

Use the separate `manual-evidence-profile-worksheet` route to export
a self-contained private browser page rather than hand-edit the
canonical bindings JSON. Select the target stage, byte budget and
explicit local confirmation:

```sh
python -m evals.advisory_investigation manual-evidence-profile-worksheet preview \
  --stage request-inspection --max-worksheet-bytes 2097152 --confirm-local
```

Record the preview digest independently, then use export with a new
private --output directory and --expected-sha256. The verify operation
reproduces the exact package. For an extension, additionally provide
the exact retained --parent-profile and its independent
--parent-profile-sha256. The worksheet shows only newly required
fields, never inherited source paths or values.

Open private-source-binding-workbench.html locally in a compatible
browser. All fields begin unresolved. Enter independently recorded
paths, pins, limits and fixed source kind. Download canonical binding
input JSON and record its local SHA-256. The browser does not read the
underlying files, store confirmations, execute a command or contact a
provider. The resulting input file is accepted by the existing
create-preview or extend-preview route only after authoritative
Python validation. Local browser path checks are structural; platform
resolution and exact source verification remain separate. Keep all
downloaded binding files private. No automatic persistence is used.

## Audit a complete retained source profile history

Individual profile validation checks the exact source contract and
profile digest. It does not prove that the declared parent profile
exists or that the child preserved its inherited values. To audit the
actual extension chain, use the separate `manual-evidence-profile-history`
route.

Build a private canonical index using the history operator's
`index(entries)` helper. Each entry is an absolute canonical private
profile path and independently recorded SHA-256. List the complete
ordered population from a root with no parent through the intended
leaf. No automatic discovery is performed. A valid chain can skip a
stage when the target strictly extends the existing source contract.

Run preview with --index, --index-sha256 and --confirm-local.
Export and verify use --output and --expected-sha256. The result
reproduces each exact parent-child extension, rejects altered inherited
source values, and preserves counts of new, inherited and total
bindings. It lists compatible strict extension contracts without
choosing the next operation or claiming progress. The report contains
source flag names, profile identities and counts, not private path or
source binding values. The page operation requires fresh explicit
private JSON disclosure; select the profiles or
compatible_strict_extensions family.

This audit verifies profile lineage only. It does not replay the
underlying evidence artifacts, verify an operation was completed,
authorize disclosure, or run the workflow. Profile paths, the index
and output must be disjoint from the underlying source population.
Sequential reads are not an atomic source snapshot.

## Comparison and review profile branches

The question-package profile can extend into either
returned-analysis-import (one exact raw response) or
returned-comparison (an explicit index of two to six retained imports).
These are separate strict extension branches, not interchangeable
source bindings; create each from the shared question-package parent.
The returned-comparison profile extends to comparison-review-scope
and then comparison-review-inspection. The latter supports inspection,
declaration and result operations with fresh inspection/choices or
declaration bindings, output destination and preview pin as required.
Scope selection requires fresh ordered --question aliases.
Comparison pages use their own exact report digest and explicit
family. Private reason-bearing declarations cannot be printed through
the profile wrapper. Every operation still uses the original
source-bound verification.

The comparison-review-inspection profile also strictly extends to
comparison-review-workbench once the exact original retained inspection
and its digest and the workbench byte budget are recorded. Use that
profile's preview/export/verify operations to produce the offline
choices workbench without retyping the original source bindings.

## Audit both branches and multiple raw response imports

Use `manual-evidence-profile-tree` when a question-package parent
has several separately retained descendants, including multiple
raw response import profiles with different inputs at the same
stage. Build a canonical private index with the tree operator's
index(entries) helper, up to 64 profiles. List exactly one root first
and every retained parent before any child. Unlike a linear history,
siblings may share a stage; no source value is combined or overwritten.

Preview/export/verify take the private index and independent digest,
explicit local confirmation and independent output preview pin. The
report reproduces every supplied parent edge and unchanged inherited
binding value, describes leaves and branch points, and counts exact
binding identities separately from repeated binding memberships.
No paths, source values or per-binding digests are exposed. Compatible
extension contracts are not operation recommendations. Page families
are profiles, leaves, branch_points and stage_counts.

The tree is complete only with respect to the explicitly supplied
population; it does not rule out additional descendants or infer any
operation's completion, source truth or independence of model outputs.
No source artifact is read, and no workflow operation is run.

## Batch import and independent evaluation profiles

The common question-package profile also strictly extends to
returned-analysis-batch, with independently pinned raw response index
and aggregate budget. Its batch preview/export/verify operations
retain the original import format. Index preview/export/verify
requires the retained batch and independent receipt digest as fresh
controls. Paths in the generated comparison index cannot be printed
through the wrapper. Create a separate returned-comparison profile
from the shared question-package parent using the resulting index.

The comparison-review-inspection profile extends into
reviewed-evaluation-scope after recording the exact retained review
declaration, inspection, result package and their independent
bindings. Scope selection requires fresh mode, fixed evaluation
purpose and exact ordered claim aliases. The eligible roster requires
fresh private JSON disclosure. No prior review judgment is changed.

Extend to reviewed-evaluation-package with the exact selected
evaluation scope and then to reviewed-evaluation-import with retained
evaluation package and independently pinned raw proposal. Each
operation requires fresh confirmation; no source action, approval,
distribution or evaluator identity is inferred.

## Prepare one operation without hand-writing its fresh CLI flags

Profiles store only reusable source bindings, not a local operation
or authority. The separate `manual-evidence-profile-operation-worksheet`
route exports a blank offline authoring page for exactly one existing
operation of a pinned profile.

Preview requires --profile, --profile-sha256, --local-operation,
--max-worksheet-bytes and --confirm-local. Export/verify additionally
require a distinct --output and independently recorded --expected-sha256.
Open private-operation-controls-workbench.html locally, enter the
required controls and any optional pagination fields. Every path,
independent digest, selection alias and explicit limit must be
supplied by the operator. Nothing is selected automatically.

The page downloads canonical private-operation-controls.json and
computes its exact SHA-256. It contains the profile/worksheet identity,
operation and typed fresh controls only, no source binding values,
confirmation or disclosure preference. The Python controls helper
can produce the same file without a browser. Keep the file private.

Use `manual-evidence-profile-operation preview` with --profile,
--profile-sha256, --local-operation, --controls, --controls-sha256
and --confirm-local. It validates the exact current operation contract
and returns a preflight digest; optional --show-private-json reveals
only metadata counts and flag names. Export/verify can retain the
text-free preflight outside the source population. No evidence is
opened or operation dispatched by preflight.

When ready, explicitly select the same operation again using
`manual-evidence-profile-operation run` with those bindings,
--preflight-sha256 and fresh --confirm-local. If the original
operation requires private JSON disclosure, opt in explicitly at
this invocation. The runner reproduces the preflight, rejects
detached or overlapping files, and calls the existing source-bound
profile runner exactly once. It does not use a shell, retry, advance
to other stages, transmit data to an external provider or claim
that any operation is completed. All original source, output and
authorization checks remain authoritative. No confirmation is
persisted; a preflight is not a permission token. Browser path
checks are structural, not filesystem validation.

## Discover current source contracts and allowed operations

Use `manual-evidence-profile-catalog preview` with
--max-catalog-bytes to produce a digest of a static local package.
Export/verify require fresh local confirmation, output and the
independently recorded expected package digest. Open
private-profile-contract-catalog.html for a navigable offline
reference to every currently allowlisted stage, typed reusable source
field, operation, fresh required/optional control and disclosure policy.
The JSON also accounts for every unordered pair of stage contracts:
strict extension, identical, or incompatible. Minimal direct strict
extension means no intermediate strict binding contract exists; it
does not establish any operation dependency or actual workflow order.

The page route accepts the exact catalog digest (separate from its
package digest), family, offset and limit. Families: stages,
strict_extensions, equal_contract_pairs, incompatible_pairs,
operations. The focus route accepts a retained private profile,
its independent digest, catalog digest and fresh local confirmation
and private JSON opt-in. It lists only that stage's operations and
compatible strict extensions with required new field definitions.
No source paths or values are emitted and no underlying evidence is
opened. No preferred stage is selected, no operation is run, and
profile stage is not evidence of workflow progress or completion.
