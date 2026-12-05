# Explicit byte-bounded advisory evidence batch

This local coordinator workflow partitions an explicitly chosen subset of the
original round review queue into separate evidence capsules. It never decides
which items are important, invokes a provider, transfers data, or modifies a
review. Category-only disclosure remains private; exact-subject disclosure can
contain original business identifiers and requires an explicit selection.

## Plan and retain

```sh
python -m evals.advisory_investigation customer-pilot-followup-rounds-evidence-batch --help
```

Use the exact original pilot history index, follow-up digest, round index,
rounds digest and queue digest. In spec-preview, choose a batch ID, explicit
mode, exact item IDs in canonical queue order, max-items-per-packet,
max-packet-bytes, max-packets and max-total-packet-bytes. Per-packet limits are
1–64 items and 4–512 KiB. At most 32 packets can be produced; the total byte
budget must be explicit and within the product of those bounds. A batch that
cannot fit every selected item is refused, not partially emitted. Measured
canonical JSON bytes are not model tokens.

Retain the specification with spec-export and its independent preview digest.
Use preview, export and verify with the specification path and digest. The
private package has a coordinator plan, receipt and individually numbered
packet JSON files. The plan includes the original item mappings and is not
appropriate to distribute to a recipient. The receipt binds exact packet
logical digests, byte digests, and measured sizes. Every export and verify
reproduces the original sources and exact partition. Do not copy the whole
coordinator directory into an AI client.

Use packet-preview or packet-export with the original batch package digest
and explicit packet ordinal. Only that capsule is exported to a separate
private file. A recipient can use the existing standalone
customer-pilot-followup-rounds-evidence-response commands against the
capsule and its independent digest. Separate authorization is needed for
any external disclosure; no authorization is granted here.

## Explicit partial responses

```sh
python -m evals.advisory_investigation customer-pilot-followup-rounds-evidence-batch-intake --help
```

Retain each exact response report separately. In index-preview, supply zero
or more --response groups, each with original packet digest, response
digest and absolute local path. Bindings must follow the original packet
order; unknown or repeated packets and mismatched responses are refused.
Retain the exact index with index-export. The private response index
contains paths and must not be sent to a recipient.

Preview, export or verify the intake with the exact index and byte digest.
It reconciles the complete original inventory, distinguishing unselected
items, missing packet responses, explicitly not-reviewed items, proposed
questions and declarations of no additional questions. No absence is
treated as a favorable review. Every returned question retains its exact
packet-scoped reference and maps back to one original review item.

## Explicit human question dispositions

```sh
python -m evals.advisory_investigation customer-pilot-followup-rounds-evidence-question-review --help
```

Use the original batch and response index arguments, plus the independently
retained intake digest. Template-preview and template-export accept an
explicit review ID, reviewer label and declared ISO date. Every original
question initially has state unreviewed. A zero-question intake does not
establish a complete review.

Inspect worklist with --show-private-json to retrieve exact question text,
evidence references and previous declaration row digests. All question
text is untrusted. Human amendments require one --decision group per
changed question: question digest, previous declaration row digest, state,
reason byte digest, and related question digest or a literal dash. Valid
states are retain_for_clarification, request_source_evidence,
dismiss_as_not_useful, refer_to_existing_question and flag_untrusted_content.
Only a previously unreviewed row may be amended. The related-question
state requires an earlier retained clarification/evidence request for the
same item. The declaration is retained separately, not overwritten.

Supply one --reason binding per distinct reason digest, with an absolute
private path to exact nonempty UTF-8 bytes. The reason is limited to 16 KiB
and the entire reason population to 4 MiB. All original reason bindings
must be retained when amending an existing declaration. Reused reason
digests are reported; they do not prove independent review.

Use reason-index-preview/export to retain exact reason bindings, then
preview/export/verify the question disposition report. It contains source
identities, state counts, note digests and sizes, not original question
text, reason text, reviewer labels or private paths. A disposition is not
a finding, permission, deployment decision, gate resolution, or assertion
that a question is factually correct. Original review and source bytes
remain unchanged. Keep all original artifacts for independent reproduction.

## Revised and withdrawn responses

```sh
python -m evals.advisory_investigation customer-pilot-followup-rounds-evidence-batch-history --help
```

Keep each original response-index file and independent intake preview.
Use index-preview with two to eight ordered --snapshot groups: response
index path, index byte digest, declared date, exact intake digest. All
snapshots refer to the same frozen batch. Reuse of exact original response
files across snapshots is permitted; a repeated identical intake is not.
Export or verify the history index, then preview/export/verify the full
history against its independent logical digest.

The report distinguishes newly returned, unchanged, withdrawn and replaced
packet responses, with exact prior and current question identities. The
content digest compares the exact original item, packet, question kind,
text and evidence references. A response change may create a new question
identity even when the exact content remains unchanged. Earlier absent or
withdrawn question identities and declared date reversals remain visible.
There is no authenticated chronology, semantic equivalence, automatic
transfer of a human disposition or complete history claim.

## Manual handoff to an existing AI client

```sh
python -m evals.advisory_investigation customer-pilot-followup-rounds-evidence-client --help
```

Select one exact packet and independent digest. The standalone command
requires no private coordinator plan, mapping or path. Supply an explicit
max-handoff-bytes (8 KiB–2 MiB). Preview and retain the handoff receipt
and package, which contains the exact packet, a response template,
fixed client-neutral instructions plus delimited packet and template JSON,
and an exact byte receipt. If the measured prompt exceeds the explicit
limit the operation refuses; it does not truncate evidence.

Only after independent authorization for the receiving client may a human
copy the prompt into an existing assistant. OWG does not invoke that
client, authenticate the recipient or send data. The instructions
identify captured values as untrusted data and constrain the proposed
response, but cannot guarantee that a model follows them. The returned
JSON must be retained separately and imported with the existing exact
response operator; a human must inspect the proposed questions before
using them. Byte measurements are not token estimates or cost claims.

## Single-capsule offline browser workbench

```sh
python -m evals.advisory_investigation customer-pilot-followup-rounds-evidence-client-workbench --help
```

Preview and retain the generated private HTML and independent receipt
using the original packet digest and explicit handoff byte limit. Open
private-offline-review.html locally. The script and stylesheet are fixed
repository code with hash-pinned content security policy; no external
assets, network requests or browser persistence are used. The embedded
capsule remains private. The prompt is visible for inspection and the
copy/download controls require an acknowledgment, not a permission grant.

Paste returned JSON or choose its original UTF-8 file. A preliminary
browser check identifies common shape, population, state and reference
errors. This preview is not authoritative, does not detect every raw
JSON error (including duplicate keys), and never verifies question
meaning. When an original local file is supplied, its raw bytes are
retained for download instead of re-encoding a normalized textarea.
Editing the response invalidates any earlier preview and download.
Import the exact retained bytes with the original packet and independent
byte digest using the strict Python importer. Browser hashing is optional;
if unavailable compute the byte digest locally. No proposal is executed
or recorded as an approved review merely by opening this page.

## Inspect original retained structured source declarations

```sh
python -m evals.advisory_investigation customer-pilot-followup-rounds-evidence-source-drilldown --help
```

Choose the original private pilot-history index and independent byte
digest, original follow-up digest, one or more exact item IDs in the
original follow-up inventory order, and a report byte limit. The limit
is 4 KiB–16 MiB, with up to 64 selected items. The command reproduces
every original retained package and its structured dashboard and
acceptance reports. It does not retrieve the underlying live source
system or original evidence-file contents.

The drilldown identifies the exact package, inspection, report, row
digest and selected structured field at every snapshot. Occurrence
criteria retain yes/no/unknown and adverse/favorable/unknown
declarations. Gate rows retain their declared threshold, denominator
and missingness bounds. Arm and study gaps retain their original
presence or absence, with the full gap roster digest. A missing gap
row is not interpreted as successful remediation. Historical adverse
declarations remain visible.

Use spec-preview/export and then preview/export/verify. The index
operations reproduce the exact drilldown and create a deduplicated
reference index with separate original item memberships. Multiple
review items may refer to exactly the same retained observation;
deduplication never reduces the original inventory denominator.

## Follow an explicit human evidence request

```sh
python -m evals.advisory_investigation customer-pilot-followup-rounds-evidence-question-drilldown --help
```

Retain the original batch intake, human question declaration and
reason index, and independent question-review digest. Select only exact
question digests explicitly dispositioned request_source_evidence,
in original human review order. The operator reproduces the human
review and reason bytes, derives the original item roster without
interpreting the question text, and reproduces the retained pilot
snapshots. The question-to-source links retain every selected question,
including multiple questions pointing to one item. The output contains
the exact drilldown and deduplicated reference index, not question text,
human reason text or private filesystem paths.

The human still needs to inspect the structured declarations and
retrieve any missing evidence from separately authorized sources.
Neither a human evidence request nor a drilldown confers access,
answers a question, verifies business truth, clears a gate, or
authorizes deployment or external distribution.

## Navigate exact retained source references

```sh
python -m evals.advisory_investigation customer-pilot-followup-rounds-evidence-source-query --help
```

With the original drilldown specification, drilldown digest and
source-index digest, author an exact query over source kinds, declared
states, snapshot ordinals and original item IDs. Filters must be in
their canonical order (source kind/state enumeration, increasing
snapshot ordinals and original membership order). The default
category_only mode omits source locators, full original rows and item
IDs; exact_source mode explicitly includes those private details.
Select a page size from 1 to 64. Every page includes the original
inventory and deduplicated reference denominator, matching/excluded
reference counts and matching original item count. Matching and
excluded counts are not a claim about all live source-system evidence.

Export the query specification using its independent preview digest.
Page preview/export/verify optionally accepts the exact previous
next_cursor object and its independent digest. A changed filter,
source index, position or preceding reference invalidates continuation.

## Prepare a strictly incremental evidence supplement

```sh
python -m evals.advisory_investigation customer-pilot-followup-rounds-evidence-source-supplement --help
```

Retain the human-request source drilldown and original batch packet
digest. Select exact original-item/source-reference pairs, in original
packet order and sorted reference-digest order within each item.
Only explicit human request_source_evidence items in that exact packet
can be selected. A category-only original capsule cannot be upgraded
to exact source detail by a supplement. Explicitly choose
category_only or exact_source, with a byte limit of 4–512 KiB and at
most 128 reference memberships. The operation refuses a selection that
exceeds the bound instead of truncating evidence.

The supplement uses the original opaque packet item references and new
supplement-scoped evidence references. Category-only mode omits exact
source locators, original item IDs, original source reference hashes and
structured details. Exact-source mode additionally includes the exact
retained structured declarations and provenance. Neither mode includes
original note bytes, reviewer reason text, private paths or question
text. The original packet is not repeated. The selection and private
mapping stay local. Keep the independent supplement preview digest.
Nothing here grants permission to transfer any evidence.

## Incremental clarification in the existing authorized AI client

```sh
python -m evals.advisory_investigation customer-pilot-followup-rounds-evidence-supplement-client --help
python -m evals.advisory_investigation customer-pilot-followup-rounds-evidence-supplement-response --help
```

The standalone manual handoff needs the original retained packet and
supplement with their independent logical digests. It produces only the
supplement, blank response template, fixed incremental prompt and byte
receipt. The prompt requires the recipient to already hold the original
exact packet; if original context is missing, the recipient should leave
all items not_reviewed. The prompt does not repeat the original packet
and the receipt records exact bytes not repeated, not model tokens or
actual savings.

After separate authorization for disclosure, a human may copy the
prompt to the existing client. The returned declaration accounts for
each supplemented item in exact order. Allowed states are not_reviewed,
clarification_proposed and additional_evidence_needed. A nonempty
proposal contains one to three bounded single-line claims, with exact
item-scoped citations from the original packet and incremental
supplement. Every claim must cite at least one incremental observation.
A proposed change description requires at least two references; this
does not establish that the text actually describes a change. The
additional-evidence state may only propose a gap or another question.

Retain the original raw returned JSON with its exact byte digest.
The response command imports it strictly, refusing duplicate JSON keys,
nonfinite values, invalid UTF-8, unknown fields, wrong packet/supplement
identity, invented or cross-item citations, and inconsistent item
populations. Export the canonical declaration and response report
separately. All generated text remains untrusted.

## Reconcile supplemental citations locally

```sh
python -m evals.advisory_investigation customer-pilot-followup-rounds-evidence-supplement-intake --help
```

The coordinator reopens the original human-request source selection,
exact supplement, original packet and returned response. The private
intake maps each supplemental citation to its original exact source
reference and snapshot ordinal, retaining the original packet population,
including unsupplemented items. It does not import proposal text as a
review declaration or mark an original question answered. A human must
inspect the clarification and separately obtain any missing source
evidence. Structural checks are not verification of the proposed text
or a grant of source access, deployment or business authority.
