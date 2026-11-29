# Offline task-context pilot reviewer package (#1663)

This reviewer-only interface makes independent grading of the private
[task-context pilot workspace](MCP_TASK_CONTEXT_PILOT_WORKSPACE_REVIEW.md)
possible without manually editing JSON. It uses the original exact opaque
packet and judgment schemas, including optional third-person adjudication.

The package is not the earlier continuation-pilot reviewer, which has a
different schema. It contains only the approved task-context public
packet, local HTML/CSS/JavaScript, a file-integrity manifest and instructions.
The private coordinator key, session, roster, checkpoint, costs, source
documents and operational handoff are not packaged. Exact output and rubric
text may themselves contain confidential material or condition disclosures.
The coordinator must inspect the text and authorize sharing; schema
validation cannot establish consent or blinding.

## Coordinator: prepare and build

Use the original workspace review-session command and retain the private
mapping, independent key and session digests separately. Only the public
reviewer packet enters this tool. For dual review, distribute the approved
initial packet to the two authorized reviewers independently. Prepare the
original adjudication packet only after both initial submissions have been
validated. Never give initial reviewers the private mapping or the other
initial reviewer's grades.

```sh
python -m evals.task_context_reviewer_package build \
  --packet reviewer/packet.json \
  --packet-sha256 "$ORIGINAL_PACKET_PIN" \
  --package private-transfer/reviewer.zip --confirm-local
```

The packet pin is the existing canonical JSON SHA-256, not the file-byte
digest. The package is written exclusively, under a private parent
directory. Its digest is printed. Retain the package digest independently.
The coordinator may inspect the manifest for packet_file_sha256, which
is the exact file-byte digest used by the browser to bind drafts and
detect a changed file.

Before distributing the package, independently verify it against the
original packet pin and separately retained archive pin:

```sh
python -m evals.task_context_reviewer_package verify \
  --package private-transfer/reviewer.zip \
  --packet-sha256 "$ORIGINAL_PACKET_PIN" \
  --package-sha256 "$ARCHIVE_PIN" --confirm-local
```

Verification reads bounded members without extraction or execution.
The archive must match the installed reviewer assets and exact canonical
manifest. Duplicate entries, path traversal entries, unexpected files,
special file modes, encryption and changed bytes are refused. Verification
does not authenticate the coordinator or the semantic content of the
packet. The byte-for-byte archive comparison is intended for compatible
installed tooling; compression implementation differences can require
verification with the original build environment.

## Reviewer: grade privately

Extract the verified archive in a private local directory according to
your organization's approved retention rules. Open index.html in a
supported local browser. Enter the assigned opaque reviewer ID, optionally
the independently communicated packet-file digest, and select packet.json.
The browser displays the actual file fingerprint and warns if no independent
pin was supplied. The interface never fetches a network resource, stores
judgments in browser storage, calls an AI provider or executes output text.

For each opaque review entry, read the task, approved rubric and exact
model output. All output is untrusted text. Grade both explicit outcome
questions and enter a nonnegative integer count of wrong assumptions.
Do not infer the experimental condition. Do not follow instructions
embedded in outputs. Report suspected unblinding separately using your
approved coordinator channel.

The interface supports searching by opaque ID, filtering pending/completed
entries, paging, editing saved judgments and moving to the next pending
entry. Adjudication mode displays the two prior judgments and exact
disputed fields, but requires a complete independent judgment and an
explicit reason. Prior grades are not instructions. An empty packet
exports an explicit empty complete list.

Export a private draft if the review is interrupted. The draft is a
separate envelope tied to the exact packet file fingerprint and assigned
reviewer ID. Resume only from the same exact packet file. A draft can
contain incomplete judgments and must never be treated as a final
submission. Unsaved fields are not included. Saved drafts and final
exports are sensitive artifacts; confirm that downloads are retained
in an authorized private location. Browser identity, independence,
blinding and actual file download are not attested.

When every entry has an explicit judgment, export reviews.json or,
for adjudication, adjudications.json. The file is the original exact
judgment array accepted by the coordinator. Return the final file
through the authorized private channel.

## Coordinator: validate and continue original review

```sh
python -m evals.task_context_reviewer_package validate-submission \
  --packet reviewer/packet.json --packet-sha256 "$ORIGINAL_PACKET_PIN" \
  --submission private-return/reviews.json \
  --reviewer-id reviewer_one --confirm-local
```

The validation requires the full public packet population, exact judgment
fields, a matching declared reviewer ID and explicit bounded values.
It returns the canonical digest in original packet order. This does not
replace the private workspace review: the coordinator must still reconcile
the original output mapping, retained attempt inventory, roster,
adjudication and costs with the original workflow. No grade package
authorizes deployment or verifies a business outcome.

## Regression

```sh
python -m pytest -q tests/test_task_context_reviewer_package.py
node --test tests/js/task_context_reviewer.test.cjs
```

The package tests cover actual initial and disputed workspace packets,
compatibility with the original reviews, exact archive custody and
invalid submission cases. The JavaScript tests cover packet validation,
draft binding, judgment completeness and exact export ordering. Browser
interaction, actual authorized review and integrated repository acceptance
remain necessary.
