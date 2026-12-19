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
