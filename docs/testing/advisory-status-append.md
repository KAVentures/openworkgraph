# Append-only local status declaration authoring

Use this command after creating and independently retaining a verified
status bundle, and after independently preparing one or more exact
intake rounds against its original fixed packet rosters.

The command takes the same original descriptor, source, plan, batch and
workbench flags as the status command. Also provide the original
`--portfolio-index`, `--status-index`, `--status-bundle` and their exact
SHA-256 flags. Each explicit addition has the following form:

    --append-round PACKET_NUMBER ROUND_ID DECLARATION_PATH DECLARATION_PIN INTAKE_BUNDLE INTAKE_PIN

Repeat that flag in the intended order. Packet order comes from the
original workbench, not the command line. Additions to each packet
preserve their supplied order, after every previously declared round.

Run `preview` with `--confirm-local`. Retain its printed append receipt
digest separately. Run `export` with the same arguments plus a new
`--output` path and `--append-sha256` set to the preview digest.
The command prints the exact new status index byte digest. Use that
digest with the original status command to create a fresh independently
pinned status snapshot. Run `verify` to reproduce the authored index.

The original index, status bundle, portfolio and all source evidence
remain untouched. No round is silently discovered or fabricated.
Every retained round, including every prior declaration, is reverified.
No round can be reused across packets or appended twice. Canonical
paths, independent pins, fixed rosters and private output boundaries
are enforced. A new index cannot replace an existing index.

This only authors a local declaration. It does not register a review,
change a portfolio state, verify provider delivery, prove chronological
completeness, authorize transmission or execute anything. Missing
observations are not provider failures. Use the separate status and
timeline tools to inspect changes after authoring.
