# Linux installation

OpenWorkGraph runs on Linux desktops from a per-user installation. No system
Python or administrator rights are needed.

## Install from a reviewed checkout

Release tags up to v0.123.1 predate Linux support. From a trusted Linux
checkout containing this installer, review the commit and run

```bash
git rev-parse HEAD
bash platform/distribution/installers/install_linux.sh --from-checkout
```

This uses Git to archive the displayed commit, excluding uncommitted changes
and untracked files. The installer script itself runs from disk, so verify it
before running. Python and dependency setup may still need network access.
The installer refuses conflicting source overrides and mismatched versions.
A matching version alone cannot authenticate an archive.

## Setup by an AI agent

An agent running on your Linux computer can follow `AGENTS.md` from a Git clone
with `integrations/agents/owg_bootstrap.sh`. It asks before recording starts,
then installs, starts OpenWorkGraph and connects itself. It installs the clone's
committed code, like the command above.

## Install from a release containing the Linux launcher

```bash
curl -fsSL https://raw.githubusercontent.com/KAVentures/openworkgraph/v<version>/platform/distribution/installers/install_linux.sh | bash
```

Use the tag of the release you want. The script is pinned to the source
archive of that same release (`RELEASE_VERSION` in the script), so it never
installs code from a moving branch. Releases tagged before the Linux installer
existed do not contain `START_ON_LINUX.sh`, and the script stops with
"Could not find the OpenWorkGraph launcher" for them.

What it does:

1. Downloads `archive/refs/tags/v<version>.tar.gz` (or uses
   `OWG_INSTALL_TARBALL_PATH` for an offline or pre-downloaded copy).
2. Runs `START_ON_LINUX.sh` once in setup-only mode. That launcher copies the
   release into `${XDG_DATA_HOME:-~/.local/share}/openworkgraph`, installs uv
   0.12.14 into the private `.runtime/` directory unless `uv` is already on
   `PATH` (or `OWG_UV_BIN` names one), creates `.venv` with a uv-managed
   Python 3.12, and installs the dependencies.
3. Only after setup succeeds, writes `~/.local/share/applications/openworkgraph.desktop`
   so OpenWorkGraph appears in the application menu. Set
   `OWG_INSTALL_NO_SHORTCUT=1` to skip it.
4. Starts the synthetic demo by default. To authorize live observation, set
   `OWG_INSTALL_MODE=observe` for the installer or pass `--mode observe` to the launcher.
   The menu entry starts the mode you installed with. Opening it while OpenWorkGraph runs in that
   mode only opens the dashboard. The terminal also shows a private link, in case no browser opens.

Choose a dedicated empty directory for a custom `OWG_LINUX_INSTALL_DIR`.
Upgrades and removal require the installation marker `.owg-linux-install`.
The launcher refuses symlink paths and unmanaged nonempty directories.

The setup log is `${XDG_STATE_HOME:-~/.local/state}/openworkgraph/setup.log`.

## Upgrade

Run the installer of the newer release. The launcher replaces the code,
removes files the new release no longer ships, and preserves:

- `data/` (live and demo databases and captured evidence),
- `config.json`,
- `.venv/` and `.runtime/`.

Dependencies are reinstalled whenever `pyproject.toml` changes (tracked by a
SHA-256 stamp in `.deps-stamp`), so an upgrade that adds a dependency never
starts with a stale environment.

## Local AI

If the installed release includes the local model readiness check, the
installer lists the models a local Ollama (`127.0.0.1:11434`) or llama.cpp
server (`127.0.0.1:8080`) offers, through
`owg_connect.py local-model --runtime ollama|llama.cpp`. By default it only reads model
lists: nothing is downloaded or probed, no captured evidence is sent and AI
access is left as it was. Set `OWG_OLLAMA_PORT` or `OWG_LLAMACPP_PORT` for other
ports, or `OWG_INSTALL_NO_LOCAL_AI=1` to skip the check. To test a specific model during installation,
run the downloaded installer with all three options, substituting an exact
catalog ID and either `ollama` or `llama.cpp`.

```bash
OWG_INSTALL_RUNTIME=ollama OWG_INSTALL_MODEL=qwen2.5:7b \
  OWG_INSTALL_CONFIRM_SYNTHETIC_PROBE=1 bash install_linux.sh
```

This checks only the selected runtime. A matching catalog entry permits one
fixed synthetic completion. The printed JSON reports compatibility or failure.
The test neither saves a model preference nor grants access to work data.
A failed probe leaves the demo available. Loopback alone cannot establish
where the server runs inference.

## Uninstall

Quit OpenWorkGraph, then run:

```bash
~/.local/share/openworkgraph/uninstall_linux.sh
```

It asks you to type `DELETE` (or pass `--yes`) and refuses while anything is
listening on port 8787. It removes only OpenWorkGraph-managed MCP connections
and hooks from Claude Code, Claude Desktop, Codex, Cursor, VS Code, Windsurf,
Gemini CLI, Copilot CLI, Kiro and Amazon Q, keeping your unrelated client
settings. If that cleanup fails, it stops and keeps the runtime so no client is
left pointing at a deleted interpreter. It then removes the menu entry (only
one this installer created), the installation, all local data and the setup
log. It refuses to delete a directory that does not contain
`START_ON_LINUX.sh`.

## Verification

`tests/test_linux_install_lifecycle.py` installs the current checkout into a
throwaway home directory with the real installer. It launches the demo and
checks `/health`, upgrades in place and checks that data and settings
survive, that removed files disappear and that dependencies are refreshed.
It connects Cursor from the installed copy next to an MCP server the person
added themselves. Last, it uninstalls and checks that nothing is left and that
only OpenWorkGraph's client entry was removed. The test runs on Linux
whenever `uv` is on `PATH` and port 8787 is free; set `OWG_SKIP_INSTALL_E2E=1`
to skip it offline.

## Capture support on Linux

Foreground-window capture uses `xdotool` on X11 sessions; install it from
your distribution, together with `xprintidle`, which measures work time (GNOME
does not need it). On Wayland, window titles need a desktop-specific reader
that you choose with `OWG_WAYLAND_BACKEND` (Hyprland, Sway, KDE Plasma or
GNOME with the Window Calls extension), and screenshots are not taken. See
`docs/LINUX_CAPTURE.md`. The dashboard says "window titles unavailable" when
this session cannot be read. This installer does not install these readers.
