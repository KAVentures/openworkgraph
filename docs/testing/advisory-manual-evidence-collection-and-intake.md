# Human-controlled manual evidence collection and return intake

The follow-up evidence-plan importer retains untrusted AI proposals.
This workflow closes the next human-controlled stage without turning
those proposals into automatic source actions or business approvals.

## Review exact original requests

Use the dispatcher route
`customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-request-review`
with the same full originating worklist and evidence-plan import bindings.
Supply the retained plan import package, its independent digest, and the
inspection byte limit. Use inspection-preview, inspection-export and
inspection-verify to obtain a static offline inspection page, blank
canonical worksheet and exact receipt.

Each original request occurrence is reviewed separately:
unreviewed, declined, defer_pending_authorization, or
manual_collection_candidate. Reviewed states require a private reason;
a manual candidate additionally requires a **new human-authored manual
request**. No model question or desired evidence is automatically copied.
The original proposed access class is not authority.

Use choices_value with the worksheet digest and ordered tuples of
request reference, untrusted request digest, disposition, private reason,
and new manual request (null unless candidate). Retain a separate
canonical declaration using declaration-preview/export/verify. The
result-preview/export/verify operations reproduce the original inspection
and plan import, retaining the private declaration separately from the
text-free disposition summary. Zero-request items are not counted as
completed human review. Repeated request bytes remain separate.

## Explicitly select a manual collection draft

Use the dispatcher route
`customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-manual-collection`.
Provide the complete originating reviewed request package bindings,
including the exact retained result. Inspect candidates; choose
one or more exact request aliases in original order using repeated
--request flags. Only manual_collection_candidate is eligible.
Use scope-preview/export/verify, then package-preview/export/verify
with the separately retained scope and independent digest.

The package includes private-manual-collection-draft.json,
a static escaped HTML inspection page and receipt. The draft includes
only explicitly selected, newly human-authored request text, original
local aliases and descriptive evidence kind, not the model questions,
original desired evidence or private review reasons. Original and
omitted proposal denominators are retained. The draft is **undispatched**
and grants no collection or distribution authority. Separately verify
appropriate company authorization, consent, recipient, purpose and
retention requirements before using it. Do not copy unnecessary
sensitive material. The CLI never contacts a source or recipient.

Use template-preview/export/verify with the exact collection package
to retain a blank return worksheet separately. Its digest binds the
original collection package and every exact selected item.

## Intake explicit human-supplied evidence

Use the dispatcher route
`customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-manual-intake`.
Supply the complete originating collection package bindings, exact
return worksheet and a canonical private artifact index. Use
artifact_index(collection_package_pin, entries), where each entry is
the independently recorded absolute canonical private local path,
SHA-256, exact byte count and explicitly declared artifact kind.
No paths are discovered, and no archive is extracted or document parsed.
The same content digest cannot be listed twice; use one artifact ordinal
for shared evidence. Up to 40 distinct nonempty artifacts, 4 MiB each
and 32 MiB aggregate, are permitted. These are bounded intake limits,
not evidence completeness claims.

Use choices_value(template_pin, choices) with ordered tuples
(collection reference, exact collection item digest, return state,
nullable private note, sorted distinct artifact ordinals). Explicit
states are not_supplied (no artifacts or note), declined or unavailable
(private note and no artifacts), and supplied_unverified (one or more
artifacts, optional private note). Every selected item must be
represented, and each artifact must be explicitly associated with at
least one item. The artifact inventory is not a classification of
its content or verification of its claimed source.

Run declaration-preview/export/verify with --return-choices and
its independent digest. Run intake-preview/export/verify using the
retained return declaration, original artifact index and
--max-intake-bytes. The retained package contains:
- exact private declaration (including notes),
- text-free intake summary and byte receipt,
- opaque evidence files named private-evidence-NNN.bin.

The source-bound operator replays original artifacts, checks private
path separation and exact digests, rejects symlinks/hard links and
nonprivate files under the existing repository primitives, and rereads
the original bytes before output. Local artifact paths are not copied
into the package. Shared artifact memberships are counted separately
from distinct bytes. A file with exact retained bytes is still
untrusted: the operator does not interpret it, open it in a browser,
authenticate the source, verify sufficiency, or share it with AI.
Do not execute the files or interpret them as commands.

No provider, source system or recipient is contacted. The package is
not proof of authorization, collection completeness, source truth,
successful business outcome or approval. Explicit source verification
and further human review are separate steps. Sequential reads are
not an atomic source snapshot.

## Optional selected returned-evidence handoff

The retained intake does not automatically disclose opaque evidence.
Use the separate dispatcher route
`customer-pilot-followup-rounds-evidence-clarification-portfolio-handoff-review-trace-lineage-append-handoff-manual-evidence-handoff`
with the original full intake bindings and independently pinned
retained intake package. Run roster --show-private-json to inspect
artifact aliases, byte counts, declared kinds and exact linked
collection memberships without showing artifact contents.

Create a canonical choices file using choices_value(intake_pin, mode,
choices). Every choice is a tuple of artifact alias, sorted explicit
collection membership aliases, start byte and exclusive end byte.
Metadata-only mode requires both offsets to be null; excerpt mode
requires exact nonempty UTF-8 ranges. Order choices by artifact and
offset. Select shared memberships together rather than duplicating or
overlapping byte ranges. At most 50 ranges, 16 KiB per range and 128 KiB
aggregate selected bytes are supported. Invalid UTF-8, split characters,
unsupported controls and all-whitespace ranges are refused. Binary
artifacts can still be selected in metadata-only mode. No document
conversion or automatic redaction is performed.

Use scope-preview/export/verify with --choices and its independent
digest, then package-preview/export/verify with --evidence-scope,
its independent digest and --max-evidence-handoff-bytes. The package
contains selected context JSON, fixed analysis instructions and receipt;
it never copies original opaque files, local paths, private notes or
manual request text. Exact excerpts are sensitive untrusted data,
possibly including prompt injection, credentials or personal data.
Human privacy review and separate appropriate authorization are
mandatory before sharing anything with an external client. Inspect
the retained text privately; do not assume selection is redaction.

The context preserves original/selected/omitted artifact and membership
denominators and exact distinct byte counts. Local Exxx aliases and
selected Mxxx memberships bind exact excerpts. The page operation
always strips excerpt text, even in excerpt mode. Byte integrity
is not source authentication, completeness, semantic relevance or
sufficiency. No AI provider is invoked by this export.
