# Explicit human investigation declarations over mixed advisory returns

Use this workflow after preparing a minimized mixed review packet,
retaining a returned JSON response, and exporting its verified
private returned-advice report.

Run:

    python -m evals.task_context_pilot_delivery_advisory_mixed_human --help

Supply the original mixed context and exchange flags, exact selected
page rows, response path and pins, and the retained --return-report
and --return-report-sha256. The command recomputes the original
exchange and verifies the exact returned report before authoring
or inspecting human declarations.

Use preview-template with --reviewer-label and --confirm-local.
Export-template creates an exclusive canonical JSON declaration
template, with all original proposals marked pending. Each proposal
is bound to the exact original proposal digest and opaque references.
The local reviewer label does not authenticate a person.

Retain the template unchanged. Create a separate private canonical
JSON declaration with each proposal explicitly marked pending,
investigate, need_more_context or decline. Nonpending decisions
require a bounded nonempty note; pending decisions have a null note.
Retain the exact declaration SHA-256 digest independently.

Use preview, export and verify with the declaration path and digest.
The report retains every original proposal, including pending and
declined advice, the exact source reference mapping, and the local
declared disposition and note. An empty proposal population does not
claim completed human review.

Investigation is not approval to execute, close a gate or change
company policy. Neither the original advice nor any human declaration
establishes provider delivery, verified identity, semantic correctness,
distribution authority or actual business outcome.
