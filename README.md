# OpenWorkGraph

**Let your AI see how your work actually happened.**

OpenWorkGraph (OWG) runs on your computer and records which apps, pages and files you work in, in what order and for how long. You can look back at your day, find work you repeat, and let the AI apps you choose use that history.

It works without an account, and your history stays on your computer unless you choose to share it.

[![Tests](https://github.com/KAVentures/openworkgraph/actions/workflows/tests.yml/badge.svg)](https://github.com/KAVentures/openworkgraph/actions/workflows/tests.yml)
[![Latest release](https://img.shields.io/github/v/release/KAVentures/openworkgraph)](https://github.com/KAVentures/openworkgraph/releases/latest)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)

> **Status: early, and still changing.** See [what to know before you rely on it](#status-and-limits). OWG is not made for scoring how productive people are.

```text
09:02  Gmail          customer request
09:04  Salesforce     account opened
09:05  Google Sheets  pricing sheet
09:07  copy -> paste  Sheets -> Salesforce
09:10  Salesforce     update submitted
09:11  Gmail          reply sent
```

## What you can do with it

- **Pick up where you left off.** Ask your AI "What was I doing yesterday afternoon?" or "Which file did I use for this last time?"
- **Find repeated work.** See candidate workflows, compare how each run went, and turn a reviewed one into a brief for an AI agent. See [Workflow Explorer](docs/WORKFLOW_EXPLORER.md).
- **Follow your coding agents.** See the steps, tool calls, failures and timings of Claude Code, Codex, Cursor and others. See [Connecting AI apps](docs/CONNECTIONS.md).
- **Analyse business processes.** Import event logs (CSV, Excel, XES, OCEL 2.0 and more) for process maps, variants, conformance checks and simulation, all on your computer. See [Event-log workspace](docs/EVENT_LOG_WORKSPACE.md).

## From recorded work to an AI skill

OWG supplies the evidence; the AI you already use does the interpreting; you decide.

1. **Record** normal work, then open the dashboard and choose **Turn recorded work into an AI skill**.
2. **Pick a few real examples** and let OWG prepare them. It shows coverage gaps instead of filling them in.
3. **Ask your own AI** (Claude, ChatGPT or another) to propose a workflow, using the one file OWG prepares.
4. **Review the proposal** against the original evidence, then keep it as an idea or prepare a skill to try in shadow mode.

Nothing is uploaded, approved or run for you. Details: **[First workflow](docs/AI_IMPLEMENTATION_FIRST_WORKFLOW.md)** and **[tracking it to an outcome](docs/PIPELINE_JOURNEY_GUIDE.md)**.

## Install

### macOS and Windows

- **[macOS installer (.pkg)](https://github.com/KAVentures/openworkgraph/releases/latest/download/OpenWorkGraph-macOS.pkg)**: open it, then start **OpenWorkGraph** from Applications. Approve Accessibility and Input Monitoring when macOS asks.
- **[Windows installer (.exe)](https://github.com/KAVentures/openworkgraph/releases/latest/download/OpenWorkGraph-Windows-Setup.exe)**: run it, then start **OpenWorkGraph** from the Start menu.

The installers are not code-signed yet, so macOS or Windows may warn about an unknown developer. They include their own Python. OWG starts when you sign in, which you can turn off. To upgrade, run the newer installer; your data and settings are kept.

The dashboard opens in your browser. If you close it, open it again from OpenWorkGraph rather than from a bookmark: the address alone (`http://127.0.0.1:8787`) is not signed in. To tell web apps apart (Gmail from Google Sheets, for example), also add the optional [browser sensor](docs/testing/nontechnical.md#2-add-or-update-the-browser-sensor-recommended). It is not in the browser stores yet, so you load it by hand.

### Linux

The v0.123.1 source tag is older than Linux support, so install from a checkout:

```bash
git clone https://github.com/KAVentures/openworkgraph.git
cd openworkgraph
bash platform/distribution/installers/install_linux.sh --from-checkout
```

This starts a demo with made-up data. See [Linux installation](docs/LINUX_INSTALL.md) for recording real work, and for what works on X11 and Wayland.

### Let your AI install it

If your AI agent can run commands on your own Mac or Windows PC, tell it:

> Set up https://github.com/KAVentures/openworkgraph and follow AGENTS.md.

It still has to ask you for system permissions and before it turns on AI access. An agent running in the cloud can't do this, because it would record the wrong computer.

<details>
<summary>Other ways to install, and how to uninstall</summary>

ZIP bundles for manual setup and testing: [macOS ZIP](https://github.com/KAVentures/openworkgraph/releases/latest/download/OpenWorkGraph-macOS.zip) · [Windows ZIP](https://github.com/KAVentures/openworkgraph/releases/latest/download/OpenWorkGraph-Windows.zip) · [all downloads](https://github.com/KAVentures/openworkgraph/releases/latest)

From the command line, macOS:

```bash
curl -fsSL https://github.com/KAVentures/openworkgraph/releases/latest/download/install.sh | bash
```

Windows:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://github.com/KAVentures/openworkgraph/releases/latest/download/install.ps1 | iex"
```

To uninstall and delete your data, see the [uninstall check](docs/testing/nontechnical.md#uninstall-check).

</details>

## Connect an AI app

1. Open the **AI apps** tab in the dashboard and turn on **AI access**. It is off until you do.
2. Turn on **Context** for the app you use: Claude Code, Claude Desktop, Codex, Cursor, VS Code with GitHub Copilot, Windsurf, Gemini CLI, GitHub Copilot CLI, Kiro or Amazon Q Developer.
3. Restart that app and ask: *"What have I been working on today?"*

Other apps that support MCP can connect too. See [Connecting AI apps](docs/CONNECTIONS.md) and the [AI guide](docs/ai/guide.md).

**ChatGPT and Claude on the web** can't reach your computer. They use an optional hosted service that needs an account, and see only new activity you choose to sync. See [Connect Claude](docs/CLAUDE_REMOTE_CONNECTOR.md) and [Conversational clients](docs/CONVERSATIONAL_CLIENTS.md).

## What it records is your choice

| | What is recorded |
| --- | --- |
| **From the start** | Apps, window and page titles, time spent, clicks and other actions, how many keys were pressed, and that something was copied or pasted |
| **If you turn it on** | Every connected screen at full resolution, with text recognition on your computer |
| **If you turn it on** (experimental) | Visible text of web pages and some drafts |
| **If you turn it on** | Visible messages in your AI agent sessions |
| **If you turn it on** (experimental) | [Text you copy](docs/CAPTURED_CONTENT.md), encrypted on your computer |
| **If you turn it on, and only during meetings you start** (experimental) | [Written transcripts of meetings](docs/MEETING_TRANSCRIPTION.md), never the sound, encrypted on your computer |
| **Never** | Individual keystrokes and password fields. Full screen capture still saves whatever is visible, and saving copied text can include a password that is not marked or recognized as one |

In the **Privacy** tab you can also pause recording, list apps and sites that are never recorded, set how long history is kept (7 days until you choose) and delete past activity.

Recording something does not share it. AI access, cloud sync and sharing with an organization are separate choices. Names, contact details and secrets that OWG detects are replaced with tokens before anything is stored, but detection can miss some. That does not apply to screenshots, which show everything except windows on your never-record list that OWG can locate.

See [Privacy and data handling](docs/PRIVACY_AND_DATA.md), [Copied text and meeting transcripts](docs/CAPTURED_CONTENT.md) and [Interaction detail](docs/CAPTURE_DEPTH.md).

## For organizations

An organization can run its own OWG Gateway and PostgreSQL database. Employees' computers record locally first, and send only what the sharing policy allows.

```text
employee's OWG -> sharing policy -> your own Gateway and PostgreSQL -> REST and MCP
```

See [Self-hosting](docs/SELF_HOSTING.md), the [Enterprise Deployment Kit](platform/enterprise/README.md) and [Organization rollout](docs/ORGANIZATION_ROLLOUT.md).

## Status and limits

- **Its benefit is not proven yet.** The only check of whether AI answers get better is a [small synthetic one](evals/local_value/README.md), too small to settle it. No study with real users has been done.
- **OWG records what happened, not why.** Two things done close together may be unrelated, and workflows it finds are suggestions to review. A past action is never permission to repeat it.
- **Installers are not signed**, and the browser sensor is not in the stores.
- **Linux is newest.** Clicks and key counts are not recorded in desktop apps. Window titles on Wayland need extra setup, and screens can't be captured there.
- **Local does not mean protected from everything.** Other software running under your user account may be able to read the data.

Automated tests run on Linux, macOS and Windows. The exact rules for what counts as evidence are in **[SPEC.md](SPEC.md)**.

## Develop

Needs Python 3.11 or newer.

```bash
python -m venv .venv
.venv/bin/python -m pip install -e ".[gateway,dev]"
.venv/bin/python -m pytest -q
```

On Windows use `.venv\Scripts\python.exe`. The full suite takes hours, so run the test files for what you change.

| Folder | What it holds |
| --- | --- |
| `collector/`, `browser_extension/` | recording on the desktop and in the browser |
| `server/`, `dashboard/` | local API, storage, analysis and dashboard |
| `mcp_server/` | what connected AI apps can call |
| `gateway/`, `connector/` | organization and hosted server, and sync to it |
| `shared/` | privacy and evidence code used by all of them |
| `apps/`, `platform/`, `scripts/` | desktop apps, installers and deployment, release tools |
| `integrations/`, `sdk/` | [AI apps, agents and SDKs](integrations/README.md) |
| `evals/`, `tests/` | evaluations and tests |

All documentation: **[docs/README.md](docs/README.md)**. For AI agents: [AGENTS.md](AGENTS.md). Security reports: [SECURITY.md](SECURITY.md). Upgrading an old source installation: [package identity migration](docs/PACKAGE_IDENTITY_MIGRATION.md).

## License

Apache License 2.0. See [LICENSE](LICENSE).

Copyright 2026 Koyar Afrasyab (Kinvectum). The software license does not grant rights to project branding.
