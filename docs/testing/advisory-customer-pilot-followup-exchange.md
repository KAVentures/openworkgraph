# Private reviewer exchange and coordinator intake

The follow-up exchange is a local, explicitly selected workflow for human
review of assigned items. It does not authenticate identities, grant access,
send packets to anyone, or resolve original pilot criteria. The reviewer
may return a submitted review, a dispute, a request for further information,
or an explicit pending declaration.

## 1. Freeze a reviewer selection

First retain the original follow-up inventory and assigned review using the
existing follow-up commands. The original review may already have submitted
notes on some items: those are never eligible for this exchange.

Use customer-pilot-followup-exchange selection-preview with the original
history index, follow-up digest, declaration, note index, declared inspection
date and review digest. Include an explicit exchange ID, disclosure mode,
and one --item-id per selected assigned item in original inventory order.

Two disclosure modes are supported:

- category_only: only opaque review identity, category, priority, declared
  due date and assigned reviewer label are exported.
- exact_subject_and_detail: additionally include the exact retained subject
  and structured detail. These may contain sensitive local labels.

A packet does not contain owner labels, original note text, raw customer
evidence or other recipients' assignments. The opaque identifiers are
deterministic digest-based references, not anonymity or access tokens.

Retain the preview byte digest. Use selection-export with the same arguments
and --output plus --expected-sha256. The selection binds the exact original
review, so changing a review declaration invalidates the selection.

## 2. Export a separate packet per reviewer

```sh
python -m evals.advisory_investigation customer-pilot-followup-exchange --help
```

Use preview with the original review and exact selection. The private JSON
summary provides the packet ordinal, independent logical packet digest and
count. For each selected reviewer separately use packet-export, specifying
the exact ordinal and its preview digest. Do not combine packets for
different recipients into a shared output. Packet-verify independently
reproduces exact bytes from the original local coordinator inputs.

The operator never transmits packets. Decide separately whether and how any
transfer is authorized. The packet must not be used as evidence that the
recipient actually has permission to see the underlying source records.

## 3. Prepare the independent reviewer return

The reviewer only needs the exact packet file and its independently retained
logical digest. Use customer-pilot-followup-return template-preview and
template-export to author a canonical declaration. Every packet item is
explicitly present and initially pending. Edit a private copy and retain
its new canonical byte digest.

For a submitted row use review_submitted, further_information_required,
or disputed. Supply a declared ISO review date and the independent SHA-256
of the associated UTF-8 note bytes. A pending row must not have a note or
review date. Each note must be nonempty and no larger than 64 KiB.

Use note-index-preview and note-index-export with one --note BYTES_SHA256
PATH per submitted row; the original packet and edited declaration remain
required. Do not include additional notes or repeat a note digest across
items. An all-pending return uses an empty note index.

Use preview, export and verify to retain an exact standalone return
directory. Export requires a new private absolute directory. Its fixed
report and digest-named notes are sufficient for later inspection with the
original packet; the reviewer need not expose the original local paths or
editable files. Use inspect with the original packet and return package
root/digest. Notes are not executed or interpreted.

## 4. Reconcile returns without adopting them

```sh
python -m evals.advisory_investigation customer-pilot-followup-intake --help
```

The coordinator reopens the original history, review and selection.
Use index-preview and index-export with zero or more
--return PACKET_SHA256 RETURN_SHA256 ROOT groups. Each package is checked
against the exact original selected reviewer packet. An omitted package
is not treated as an explicit pending return.

Preview, export or verify the intake with the exact return index and a
declared candidate inspection date that does not precede the original
review. Submitted review dates cannot follow the candidate inspection date.
Repeated note digests across base review or multiple returns are refused.

The candidate directory retains:

- candidate-declaration.json (complete original inventory in original order)
- candidate-note-index.json (private absolute paths to existing verified notes)
- candidate-review.json (original review model recomputed for the candidate)
- intake-report.json (missing, pending, submitted, and unselected counts)
- intake-receipt.json (exact source and byte digests)

No candidate is automatically adopted. Existing submitted reviews, unselected
assignments, pending items and absent returns remain in the candidate.
The original review declaration and source notes remain unchanged. Candidate
note bytes are not copied: the referenced original note files and return
directories must remain accessible to the authorized local operator.
The candidate declaration and note index are compatible with the original
review command if independently and explicitly chosen for later inspection.

No reviewer identity, note truth, access grant, original gate resolution,
deployment, external distribution or business outcome is established.
