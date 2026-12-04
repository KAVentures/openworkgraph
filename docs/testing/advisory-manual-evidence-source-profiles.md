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


### Compare explicitly retained branches

After verifying the retained profile tree, use
`manual-evidence-profile-branch-comparison` to inspect two to sixteen
explicitly selected profile ordinals from that exact tree. Supply the
same private tree index, independently recorded index and tree report
SHA-256 digests, and repeated `--profile-ordinal` values in ascending
retained order. A profile need not be a leaf; an ancestor can be
selected for comparison with a descendant.

For example, with privately retained independent pins in environment
variables:

```sh
python -m evals.advisory_investigation manual-evidence-profile-branch-comparison preview \
  --index "$PRIVATE_TREE_INDEX" --index-sha256 "$INDEX_PIN" \
  --tree-sha256 "$TREE_PIN" --profile-ordinal 2 --profile-ordinal 3 \
  --confirm-local
```

Record the returned comparison pin independently. Use the same
arguments with `export` and `--output` (a new private file outside
the original source and profile population) and `--expected-sha256`
to retain the report. Use `verify` to reproduce and verify those exact
retained bytes. Preview and verification replay every supplied tree
edge, including unselected profiles, and reread the retained profile
files and index. These sequential reads do not constitute an atomic
snapshot.

The report shows the common ancestor, each selected lineage, exact
flag presence, groups of equal binding identities, and pairwise
contract differences. Equal values are compared in private memory;
neither source paths, raw values nor per-binding digests are emitted.
The report retains profile identities and equality memberships and is
therefore still sensitive private metadata.

For bounded inspection use `page`, `--comparison-sha256` with the
independently recorded comparison pin, `--family` (selected_profiles,
field_comparison or pair_comparison), `--offset`, `--limit` and
`--show-private-json`. Without explicit private JSON disclosure
the CLI prints only the preview or retention digest. Pages retain
selected and omitted profile denominators. A different exact binding
is not necessarily wrong; an equal binding is not proof of artifact
identity, source truth, independent generation or completion.

No branches are merged, no binding is automatically chosen, no
underlying source artifact is read, and no operator or provider is
invoked. Any subsequent use of a profile still requires the existing
operator's fresh controls, exact source replay and separate human
authorization.
