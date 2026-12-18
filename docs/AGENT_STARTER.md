# Safe agent starter from a reviewed process proposal

This is a first step toward turning mapped processes into agent implementations
without building another entire RPA runtime inside OpenWorkGraph.

## Flow

1. Analyze an explicitly selected CSV event log locally.
2. Inspect a complete observed process variant.
3. Open the optional AS-IS/TO-BE designer and edit a proposed target process.
4. Enter the desired business outcome and confirm review.
5. Choose **Download agent starter ZIP** from the reviewed proposal.

The exporter is attached to OWG's existing locally authenticated API. It does
not save the proposal or send it to an AI service. An agent starter is a
*development scaffold*, not a deployed automation.

## ZIP contents

- `workflow.spec.json`: opaque, structured steps with no live tool bindings.
- `process.bpmn`: non-executable BPMN 2.0 sequential process model without decision branches or layout.
- `AGENTS.md`: fixed implementation safeguards; observed goals and steps are
  NEVER injected as agent instruction text.
- `README.md`: how to map source system, business policy, approvals and tools.
- `dry_run.py`: prints the step sequence without performing work.
- `tests/test_contract.py`: confirms tool bindings and permissions remain off.

The static AGENTS.md/README.md are deliberately separated from the possibly
adversarial or sensitive goal text inside the JSON data file.

## Security contract

- Export requires an explicit human-reviewed OWG proposal with all permission,
  outcome and source-ID flags set to the safe non-executable values.
- 32 KiB total HTTP request body; true streamed bound, including chunked upload.
- Max 40 steps; structural 64-character allowlist; reviewed goal max 500 chars.
- No credentials, native customer IDs, raw source events or arbitrary extra
  request fields copied to the output.
- No provider calls, background sync, AI execution, file persistence,
  "auto approve" or on-device agent installation.
- Source/tool mappings, policy, decision rules, exception branches, identity,
  approvals and independent business success receipts are explicitly unknown.
- Generated ZIP uses fixed filenames and no user-controlled archive paths.

A later, separately authorized agent-runtime integration can map this reviewed
plan to concrete provider tools, add sandbox tests, and evaluate real outcomes.
It must not infer write permission from previously observed employee clicks.

## Release gates

Unit tests cover malicious user text remaining outside AGENTS.md, disabled
execution, deterministic ZIP, safe step labels, and authenticated bounded API
responses. GitHub CI and a real local-browser download smoke test are required
before merging the integration PR.

Integration: from a reviewed AS-IS/TO-BE proposal, select **Download agent starter ZIP**. This sends only the minimized reviewed draft to the already authenticated local OWG process.

The BPMN file is only a descriptive linear model, not an executable RPA workflow. Its source labels are user-reviewed structural data; decisions, gateways, connector mappings and production authorization must be designed separately.

Integration note: the downloadable starter is based on the current merged OWG process-mining and opportunity-review stack. The generated runner still has no live actions.

The starter ZIP also includes `preflight.request.template.json`, a deliberately non-passing synthetic agent-preflight request compatible with the opt-in local Evidence → Agent plan preflight tool. All its actions are manual-only and synthetic outcomes unknown until explicitly edited and reviewed.

## Design documents and runtime starters

The ZIP also contains draft `docs/PDD.md` and `docs/SDD.md`, an inactive
credential-free `integrations/n8n.workflow.json`, a `CLAUDE.md` pointing Claude
Code at `AGENTS.md`, and `integrations/ai-sdk/`: a Vercel AI SDK TypeScript
starter (`agent.ts`, exact-pinned `package.json`, strict `tsconfig.json`). It
reads `workflow.spec.json` at runtime and exposes one placeholder tool per
reviewed step; each requires approval and refuses to execute until a human maps
it to an authorized operation. Activity labels are never placed in tool
descriptions. The `starter-runtimes` CI workflow generates a real starter,
typechecks and runs the AI SDK project against its pinned packages and loads
the n8n workflow with n8n's own workflow library.

## Reviewed SDK implementation: offline binding rehearsal

Versioned SDK projects (distinct from the linear starter above) now include
`review_bindings.py`. After verifying the exact generated release, install its
requirements in an isolated environment. Use a customer-reviewed shadow-case
suite, the existing fresh inspected tool catalog and separately reviewed
customer bindings:

```sh
python review_bindings.py --cases reviewed-cases.json --bindings bindings.json \
  --catalog tool-catalog.json --output binding-review.json --confirm-local-case-review
```

Every accepted route is passed through the existing offline execution preparation
contract. The rehearsal checks action and write-precondition tool names, exact
schema digests, required fields and known top-level types against the inspected
metadata. Unknown field types, unlisted tools/arguments, disabled mappings and
unresolved preparation requirements are blockers. It does not validate the full
JSON Schema, refresh a tool listing, call a provider, invoke a model, perform
human work or create an execution intent. Clarification-only cases are counted
but not rehearsed. Unvisited activities remain visible.

### Optional exact nested schema checks

The metadata-only catalog does not contain nested constraints. To obtain an
exact local schema bundle, explicitly inspect the same tool endpoint again:

```sh
python review_bindings.py --capture-schemas --catalog tool-catalog.json \
  --output tool-schemas.json --confirm-local-schema-capture
```

This performs one metadata listing using the existing customer credential. It
refuses changed or missing schemas and ambiguous tool names. No business tool
is called. Raw descriptions, defaults and examples can contain private data;
keep this bundle local, do not send it to a model or publish it. The known
metadata credential is refused if it appears in the captured schemas. The
bundle is bounded to 1 MiB and binds the exact catalog and specification hashes.

Add `--schemas tool-schemas.json` to the offline rehearsal. Every action and
write precondition must have a matching schema digest. The bounded draft
2020-12 structural subset checks nested properties, required fields,
additional properties, array items, scalar types, enum/const and numeric or
length constraints. Unsupported keywords (including references, regex,
formats, combinators and conditional schemas), invalid schemas, missing
bundle entries or exhausted validation work are explicit blockers. No remote
schema resolution is permitted. This is not unrestricted JSON Schema
validation or a substitute for the service's current validation. The report
includes the schema bundle digest, but never the schema or case values.

The minimized report binds specification, suite, bindings and catalog hashes;
it excludes raw case values, arguments, tool descriptions and exception text.
Treat hashes and stable IDs as potentially sensitive. It creates a new file
only. Exit codes: 0 = matching offline checks and declared activity coverage;
1 = at least one blocked route; 2 = refused inputs or output failure;
3 = incomplete coverage. No exit code grants execution authority. The new
generated synthetic suite is included in the pinned runtime acceptance command.

## Portable review instructions

The same one-click reviewed starter export now also includes:

- `prompts/review-workflow.txt`: a fixed plain-text review prompt usable with
  any assistant, with the minimized workflow spec provided separately.
- `integrations/openai-agents/agent.config.json`: an OWG-specific, tool-free
  review template (not a native OpenAI Agents SDK import format).
- `integrations/openai-agents/build_review_agent.py`: optional constructor
  for an SDK Agent, requiring an explicit model. It does not run a model,
  read the proposal, bind business tools, install dependencies, or configure
  credentials. The separate runtime-project export remains the path to a
  fuller implementation.
- `integrations/openai-agents/README.md`: manual integration and data review
  guidance, including the need to separately configure provider data handling.

All four files are included in the existing content-addressed release manifest.
The fixed review prompt and constructor cannot inherit instructions from
proposal labels or goals. The constructor rejects modified configuration or
prompt files. The reviewed proposal remains separate data, which may contain
sensitive human-entered labels: inspect before sharing it with any provider.
The generated files provide no execution authorization.
