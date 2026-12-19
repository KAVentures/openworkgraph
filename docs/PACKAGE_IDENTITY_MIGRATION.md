# Python package identity migration

The root Python distribution is now `openworkgraph`; the previous
`workflow-observer` name is retained only for upgrade recognition and
version fallback. This is a package metadata migration, not a change to the
desktop app, Python import paths, MCP registration, account identity or
evidence schema.

The root project and lockfile use the same new name. The existing macOS
and Windows source/ZIP launchers inspect their own private .venv, uninstall
only the old distribution metadata/package from that environment when
present, then reinstall the new project. A mixed installation is handled by
removing the legacy distribution before reinstalling the new one. The
launchers do not delete the data/configuration/auth directories, OS app
identifiers, browser extension pairing, database filenames or the existing
WORKFLOW_OBSERVER_* compatibility environment variables. On every later
upgrade, the macOS launcher reinstalls the package into its private .venv
when pyproject.toml changed since the last successful install (it keeps a
hash in .venv/.owg-deps-stamp). New or raised dependencies therefore arrive
with the upgrade. The Windows launcher checks dependencies on every start.
Fresh bundled
runtimes use the new distribution directly. The standalone SDK has its
own identity and is unchanged.

For an existing manually managed development environment, activate the
project-specific virtual environment (not system Python), stop OWG and
run:

    python -m pip uninstall workflow-observer
    python -m pip install -e ".[dev,gateway]"

If a mixed installation already exists, reinstall the new package after
uninstalling the old one. Prefer a fresh virtual environment for production
deployments. The Gateway prefers VERSION when available, then current
distribution metadata, then legacy metadata. This migration does not
publish or reserve a public PyPI name. No PyPI publication is authorized
or performed.

Keep normal backup and upgrade checks: launch once, verify the existing
local evidence and consent settings, verify MCP discovery and restart.
Actual old-to-new installed desktop acceptance remains a release gate;
metadata and launcher tests do not establish that it succeeded on a
particular device.

## Automated upgrade acceptance

`scripts/package_migration_acceptance.py` runs the launcher's upgrade steps
end to end on the current machine:

    python scripts/package_migration_acceptance.py [--old-ref 20133e873^] [--new-ref HEAD] [--work DIR]

It installs the last pre-rename tree (`workflow-observer`) into a private
`.venv` with `uv` and records 40 events, never/always-redact settings and AI
access with that old code. It then copies the new tree over it with the
launcher's exclude rules and runs the launcher's `legacy` branch (uninstall
`workflow-observer`, reinstall `openworkgraph`). The new code must find the
same events, settings and AI access, an unchanged `config.json` and every
private data file. Finally it starts `server.enterprise_runner` and opens a
real MCP stdio session: the tool list, `openworkgraph://index`, the current
work context, and a saved-history trace that must return the evidence
recorded before the upgrade. Client configurations saved before the upgrade
are checked as well. One is the launcher file that client installers write
(`<install>/.venv/bin/python <install>/mcp_server/launcher.py`), started from
another directory. The other is the legacy `mcp_server.secure_stdio` entry
point. Each must start and return the same pre-upgrade evidence.

A second leg installs the new tree from scratch in its own directory. It
turns capture on, delivers desktop events through `POST /v1/events` as the
recorder does, and checks that AI access is off by default, independently of
capture. The API must report it off and the local MCP/API bearer must be
refused when it tries to switch it on. `get_current_work_context` must be
refused without echoing captured titles. After AI access is switched on, the
same tool must return the work captured in that run.

A last leg connects Claude Code, Codex and Cursor to the upgraded
installation in a private home directory that already holds unrelated MCP
servers and hooks, then runs `uninstall.sh --yes`. The installation and every
OpenWorkGraph entry must be gone, and the unrelated settings must be
unchanged.

It needs `git`, `uv`, network access to the package index and a free port
8787. The JSON report is written to
`<work>/report.json`.

The script runs the launcher's commands on the current operating system. It
does not execute `START_ON_MAC.command` or `START_ON_WINDOWS.ps1` themselves,
so it does not replace an installed-app check on macOS and Windows.
`tests/test_package_migration_acceptance.py` keeps its exclude list equal to
the launcher's. It also fails if a tracked file would be skipped by those
patterns: rsync applies `data/` and `config.json` at any depth, so such a
file would never reach an existing installation.

Result on Linux (x86_64, Python 3.12 private environment), 2026-12-19, from
`20133e873^` to this branch on `origin/main` at `cc02efadb`: every check passed.

- The package state went from `legacy` to `current`, with only `openworkgraph` installed and product version 0.123.1.
- All 40 events, the never/always-redact settings, the detail setting and AI access were kept. The database path, `config.json` and the private data files were unchanged.
- `server.enterprise_runner` became healthy. MCP listed 21 tools and served `openworkgraph://index`, and the saved-history trace returned the evidence recorded before the upgrade.
- Saved client configurations kept working. The launcher file listed 21 tools and the legacy `mcp_server.secure_stdio` entry point listed 24. Both returned the pre-upgrade evidence.
- A fresh install of the same tree started with AI access off while capture was recording. The API reported it off, and the local bearer was refused (403) when it tried to switch it on. `get_current_work_context` was refused with "AI access is OFF", without echoing captured titles. After AI access was switched on, the tool returned the work captured in that run.
- Uninstall removed the installation and the OpenWorkGraph entries from all three clients, and left the unrelated MCP servers, hooks and settings unchanged. Only 1 or 2 of the 4 untouched original files remained in an `*.owg-backup-*` copy, depending on timing across runs. Turning a client on often writes the same file twice within a second, and then the second backup overwrote the first. That is fixed separately (backups no longer overwrite each other, and the oldest copy is kept); with the fix applied, all 4 originals remained.
- The first `get_current_work_context` call after the upgrade was refused with "could not confirm a consistent history authorization state". The retry five seconds later succeeded. On the first start after an upgrade, stored evidence is re-protected under the new rules. The effective detail setting reports that work as in progress, and the overview fence fails closed when that changes between its reads. An agent that sees this message right after an upgrade should retry rather than reinstall. The script records the number of attempts (`current_context_attempts`).
