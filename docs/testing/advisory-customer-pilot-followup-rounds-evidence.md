# Bounded local evidence handoff for advisory questions

The review-round evidence capsule helps a human inspect retained concerns
with an external assistant or another reviewer. It never calls a provider,
sends data, authenticates the recipient, or executes a proposal. Select
only information you are separately authorized to review. The capsule
remains private even in category-only mode.

## Explicit evidence selection

Use customer-pilot-followup-rounds-evidence selection-preview with the
original history, follow-up, round index, rounds digest and queue digest.
Specify an explicit capsule ID, one or more exact --item-id values in
the original queue order, --mode, and --max-packet-bytes. The byte limit
is between 4 KiB and 512 KiB; the selection may include at most 64 items.
A selection exceeding the limit is refused, not silently truncated.

Modes:

- category_only: original category, priority, retained concerns, declared
  final state and round observations; no exact structured subject/detail.
- exact_subject: additionally include original structured subject and
  detail. This may include private labels and identifiers.

Neither mode includes original note text, note digests, reason text,
owner/reviewer labels or original filesystem paths. Both retain original
population counts, omitted population count, original gate state counts
and bounded exact evidence references. Digest-based references do not
make the packet anonymous or grant access.

Use selection-export with the independent canonical selection digest,
then preview/export/verify with the selection path and digest. The packet
is independently reproduced from the original history, rounds and queue.
Default output is its logical digest.

```sh
python -m evals.advisory_investigation customer-pilot-followup-rounds-evidence --help
```

## Standalone response declaration

A recipient can use the exact retained packet and its independent logical
digest with customer-pilot-followup-rounds-evidence-response
template-preview/template-export. The template accounts for every selected
item in exact packet order. Its initial state is not_reviewed.

A structured response is a proposal for human review, never a business
decision. Every item has one explicit state:

- not_reviewed: no questions.
- questions_proposed: one to three bounded questions, each with a category
  and one or more exact evidence references from that item.
- no_additional_questions_proposed: no questions; not clearance or approval.

Each question is nonempty single-line text up to 1,024 UTF-8 bytes.
References are distinct and in original observation order. Unsupported
categories, references to another item, invented references, duplicate
questions, extra/missing items and unknown keys are refused.

If the response is ordinary JSON with whitespace, first independently
retain the exact raw byte digest. Use raw-preview/raw-export with the
original packet, raw-response path and raw-response-sha256. The operator
accepts bounded UTF-8 JSON, refuses duplicate keys, nonfinite constants
and non-object input, and authors an exact canonical declaration. It does
not repair, interpret or execute untrusted text. Keep the original raw
response separately; the receipt records its digest and canonical
declaration digest.

Use preview/export/verify with the exact canonical declaration and byte
digest. The retained response report contains proposed question text.
The standalone inspect operation reproduces it with the original packet
and independent response digest. It does not need coordinator-local paths.

```sh
python -m evals.advisory_investigation customer-pilot-followup-rounds-evidence-response --help
```

## Coordinator intake

Use intake-preview/intake-export/intake-verify on the original evidence
command with the original history, rounds, queue, selection, exact retained
packet and retained response. The coordinator reproduces all original
sources and maps every question back to its original item and supplied
evidence references. Unselected items remain in the denominator; not
reviewed, no additional questions and proposed questions are distinct.
The output does not create reviewer declarations or change an assignment.

Treat all proposal text as untrusted. It may contain unsafe or incorrect
suggestions or newly disclosed sensitive information. Structural citation
checks do not establish factual accuracy, safety, identity or independence.
A human must inspect the text before further use. No automatic provider
call, original gate resolution, permission, deployment, execution or
external distribution is established.
