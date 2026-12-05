# Company-managed target file inspection

The existing OWG native skill package and installer are explicitly
shadow-only. They do not automatically become production packages
when a company release record is retained. The company manages its
actual runtime, installation, identity, permission and deployment
through its own authorized systems. This optional read-only workflow
checks whether one explicitly selected target project has the exact
reviewed shadow skill bytes and explicitly reviewed project-local
configuration expectations. It does not claim semantic suitability
for production. Any changed skill bytes require separate evaluation.

## 1. Bind an explicitly selected target directory

On the authorized target machine, use a checkout or installed
distribution containing the OWG script and its dashboard contract
modules. Use the existing supported Node runtime. Select a real
local directory, a distinct opaque target ID and a new private JSON
output path in a separate directory outside the selected target.

~~~sh
node scripts/owg_native_target_inspection.mjs bind \
  --project /company/selected-target \
  --target-id target_a \
  --out /private/target-binding.json \
  --confirm-read-only
~~~

The binding file contains a private random nonce and salted root
tag based on the canonical local path and directory device/inode
identity. It does not contain the raw local path. Keep the private
binding on the target machine. Share only the opaque target ID and
independently retained binding digest, through authorized company
channels. A binding is not authenticated target identity; it helps
detect accidentally selecting another local directory.

The command does not create, install or edit any project file. It
creates only a new exclusive private output artifact outside the
selected project. A moved or replaced target directory may require
a newly reviewed binding and inspection request.

## 2. Freeze explicit local file expectations

The company release coordinator first recomputes the complete
current company release status. Open **Inspect company-managed
target project files**. Select an assignment with a current external
release declaration. Enter the distinct opaque target ID, private
binding digest, independent target-mapping review digest,
configuration expectation review digest, coordinator label,
declared issue minute and maximum declared capture age.

The request is valid only for the exact reviewed original shadow
skill digest. It does not install or transform the artifact.
For each fixed project-local configuration slot, explicitly
declare expected absence or an independently reviewed exact
file digest and byte count:

| Slot | Selected project-relative file |
| --- | --- |
| Project settings | .claude/settings.json |
| Project-local settings | .claude/settings.local.json |
| Project MCP | .mcp.json |
| Project instructions | CLAUDE.md |
| Project Claude instructions | .claude/CLAUDE.md |
| Project-local instructions | CLAUDE.local.md |

These are six selected file names, not an exhaustive inventory of
client settings. User-level, managed, inherited and dynamically
resolved settings, credentials, tool server state, other skills,
source data and actual permission behavior are not inspected.
Review the original configuration separately; hashing a file does
not verify its semantic correctness or policy compliance.

Freeze and download the independently pinned request. It includes
the original exact assignment, skill/package, external decision,
policy and historical portfolio and decision history pins.
Its declared issue minute must be before the release validity end.
The target coordinator retains the original request and pin.

## 3. Capture read-only selected files

Transfer the request through an authorized company channel to the
target operator. The original private binding remains with that
operator. Use independent request and binding digests, the same
explicit target directory, an opaque local operator label and a new
separate output file.

~~~sh
node scripts/owg_native_target_inspection.mjs capture \
  --project /company/selected-target \
  --request /private/target-request.json \
  --request-sha256 <independently-retained-request-pin> \
  --binding /private/target-binding.json \
  --binding-sha256 <independently-retained-binding-pin> \
  --operator-id operator_a \
  --out /private/target-capture-001.json \
  --confirm-read-only
~~~

The script verifies the request and private binding shape and pins.
It checks the salted root binding and reads only the selected
skill file and six fixed project-local files. It observes whether
the selected skill directory contains exactly SKILL.md, without
exporting additional directory member names.

Reads are bounded to 8 MiB per file. Regular-file, link count,
directory identity, resolved path and pre/post metadata checks
reject unsafe or oversized paths, with no-follow and nonblocking
open flags when the platform supports them. It refuses to hash
symbolic links, multiply linked files, directories or special
files. Missing files and unsafe/unreadable states are distinct.
The selected files are never written. The collector does not run
shell commands, invoke the AI client, modify settings, contact
providers or interpret file contents. Output is exclusively created
outside the target.

The receipt contains selected slot names, presence/absence or
unsafe states, byte counts and hashes, a unique run ID, declared
local capture window and expected-match classification. It
contains no original file contents, raw root path, nonce or
private binding. Hashes and opaque labels are still sensitive
company evidence. The collector does not independently authenticate
the clock, operator, root identity or effective client settings.
Directory checks are conservative and repeated but not atomic
against an adversarial concurrent filesystem writer. Capture
only in a company-approved stable environment.

A read-only observation after the original release window can still
be retained as historical evidence. It does not renew or authorize
a release. The collector never enforces execution permission.

## 4. Review the current target and retain history

The coordinator loads each original capture with its independently
retained digest. Repeated observations retain unique run IDs and
nonoverlapping declared time windows. Duplicate or reversed
captures are refused. Recompute the company portfolio and release
status at a declared review minute at or after every capture.

The target review independently reconstructs the historical
portfolio and release-history prefixes that generated the original
request, verifies each original capture and compares the current
release decision, assignment and policy with the request. It shows
whether the latest declared capture is fresh, whether the selected
file expectations match, selected-file drift between retained
captures, and the number of historical discrepancy captures.

A matching selected observation does not resolve a stale, expired,
suspended, revoked or superseded release declaration. A fresh
capture cannot change the company decision, and a valid decision
cannot hide a file discrepancy. Matching files do not establish
client discovery, execution, effective configuration, production
artifact semantics or business outcomes.

Use the private target checkpoint to retain the exact minimized
request and all original minimized captures. Restore may extend,
not shorten or rewrite, the same request's retained history.
Keep independent checkpoint, request and capture pins; do not
upload the private binding. A different target or request requires
a separate explicitly reviewed history.

## Regression

~~~sh
node --test tests/js/implementation_delivery_skill_target_inspection.test.mjs \
  tests/js/native_target_inspection_cli.test.mjs
python -m pytest -q tests/test_implementation_delivery_routes.py
~~~

The synthetic contract tests cover historical request lineage, file
expectations, capture drift, expiry, suspension, policy changes and
exact checkpoint restoration. The CLI tests exercise actual local
filesystem paths, symbolic and hard links, oversized and missing
files, clock and binding mismatch, exclusive output and command
line execution. The dashboard browser fixture also exercises
request, receipt, checkpoint and expired release reconciliation.
These tests do not establish actual customer deployment or runtime
permission enforcement.
