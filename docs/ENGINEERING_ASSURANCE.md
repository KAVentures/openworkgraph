# Engineering assurance: incremental adoption

This is a development contract, complementary to the installation and evidence
semantics in AGENTS.md and SPEC.md. It does not change OWG's supported product
scope, runtime behavior, privacy policy, public API, or release acceptance.

## Development rules

- Preserve canonical evidence and the observed/inferred/user-declared distinction.
- Preserve local consent, current authorization, tenant isolation, and redaction.
  Historical activity is never authorization. New disclosure paths require negative
  tests for denied, revoked, cross-tenant and malformed inputs.
- Prefer existing domain services, app factories, routers, schemas and adapters.
  Do not add a competing implementation merely to avoid an existing seam.
- Treat generated output, fixtures and captured text as untrusted data.
- Preserve wire compatibility, durable data and migrations. If a change cannot
  preserve a contract, document the incompatibility and obtain an explicit decision.
- For each contribution, identify the affected contracts, add a reproducer or
  meaningful test, run the focused checks, and report unrun checks explicitly.
- Keep production, test and evaluation packages separate. Never use real private
  evidence in committed fixtures. Use synthetic or explicitly authorized data.
- Prefer behavior, test results and reduced debt over line-count targets.
- Do not weaken existing CI or replace full release acceptance with draft smoke.
  A green targeted test is not a full integration or production acceptance result.
- Treat automated or concurrent edits as untrusted until independently verified.
  Do not overwrite another contributor's changes or merge based on stale checks.

## Phase 1: baseline and prevent new high-confidence lint debt

The independent Python lint workflow compares Ruff diagnostics on a PR head
and its Git merge base with an isolated, pinned tool and the same narrow rules
(E902, F63, F7 and F82). It never formats or modifies files. It fails on new
diagnostic multiplicity by relative path, rule and message, independent of line
number. An existing finding removed in one file cannot compensate for a new
finding in another. Tool failure, malformed output and out-of-tree paths fail
closed. Renames can surface existing debt as new findings; review these rather
than automatically exempting them.

This initial gate is intentionally not a comprehensive linter: it does not
enforce style, identify all dead code, prove type safety, or detect substitution
of one identical diagnostic for another in the same file. It runs on Python
and workflow changes; the preexisting test and release gates remain in place.
To run locally with two distinct clean checkouts and Ruff 0.11.13 installed:

    python scripts/check_python_lint_ratchet.py --base /path/to/base --head /path/to/head
    python -m unittest discover -s tests -p test_python_lint_ratchet.py

## Protected integration: administrator follow-up

Repository rules should enforce a small set of always-produced aggregate
required checks, forbid unauthorized direct pushes, and avoid bypassing
existing exact-head review and acceptance requirements. The lint workflow
is path-filtered, so it must not be made an unconditional required check
without an always-produced aggregate check. Validate the rule configuration
against representative docs-only, Python, JS, draft and release PRs before
requiring it. Use a staged rollout and preserve an explicit audited emergency
procedure. This document and workflow do not configure branch protection.

## Subsequent stages (separate reviewable changes)

1. Frozen dependency consumption and immutable action references, validated on
   each supported platform; preserve installer/package acceptance.
2. Incremental lint, format, static type and import-boundary baselines; only
   widen enforcement after recording results and reviewing false positives.
3. Property-based and coverage-guided tests around privacy, identity,
   synchronization, pagination, replay and authorization. Measure existing
   coverage and mutation resistance before setting thresholds.
4. Typed boundary contracts, explicit state transitions, and deterministic
   fault injection. Migrate one boundary at a time with wire compatibility tests.
5. Model critical distributed transitions and policy constraints using
   targeted formal tools. Keep assumptions and counterexamples reproducible.
6. Operational tracing, reproducibility and release canaries with privacy-safe
   diagnostics, explicit success criteria and rollback.

Do not mark later stages complete merely because a plan or test fixture exists.
