# OpenWorkGraph

**Your AI remembers what you tell it. OpenWorkGraph shows it what you actually do.**

When you explain your work to an AI, you leave things out: the sheet you always check first, the step you do without thinking, the order you really do things in. OpenWorkGraph (OWG) catches those by recording how the work happens.

It runs in the background on your computer and records which apps, pages and files you work in, in what order and for how long. Connect the AI apps you choose, say yes, and they can get a short briefing on how you work. It draws on your newest work each time, so you don't have to keep writing it all down.

You can also look back at your own day and find work you repeat. OWG works without an account, and your history stays on your computer unless you choose to share it. An AI app you give access can read it and may send what it reads to its own provider.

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

Ask someone how they answer a customer request and they may say "I update Salesforce and reply". The recording also shows the pricing sheet they checked first.

## What you can do with it

- **Onboard your AI.** Ask it to "learn how I work". It gets your main apps, the jobs you repeat with their usual steps, and longer recent work, plus questions to ask you about what it can't see. See [The first-day briefing](docs/WORK_BRIEFING.md).
- **Correct it once.** Your AI can save a rule such as "check the PO number before posting", and OWG brings it up again when it fits the task, in any AI app you connect on that computer.
- **Let it earn freedom.** Your AI starts by preparing a job for your approval. After enough good results it may ask to do that one job alone, and you can take that back at any time. See [Earned freedom](docs/JOB_FREEDOM.md).
- **Pick up where you left off.** Ask your AI "What was I doing yesterday afternoon?" or "Which file did I use for this last time?"
- **Find repeated work.** See candidate workflows, compare how each run went, and turn a reviewed one into a brief for an AI agent. See [Workflow Explorer](docs/WORKFLOW_EXPLORER.md).
- **Follow your coding agents.** See the steps, tool calls, failures and timings of Claude Code, Codex, Cursor and others. See [Connecting AI apps](docs/CONNECTIONS.md).
- **Analyse business processes.** Import event logs (CSV, Excel, XES, OCEL 2.0 and more) for process maps, variants, conformance checks and simulation, all on your computer. See [Event-log workspace](docs/EVENT_LOG_WORKSPACE.md).

## Does it help?

We tested whether Claude can pick up someone's work without that person explaining it, using [public recordings of real people's work](https://zenodo.org/records/11059573).

![Bar chart. Where the person left off: 4 of 23 with only the project's name, 7 with the person's description, 21 with OpenWorkGraph, 19 with the recording as a text file. Right windows of 280: 224, 228, 271 and 273.](docs/images/real-work-test.svg)

- **With OWG, Claude knew where a project was left off for 21 of 23 projects.** With only the project's name it knew 4, and with the person's own short description 7.
- **It was better on 23 of 35 projects and worse on none** at telling which windows belong to a project, against each of those two (p < 0.001).
- **The recording is what helps.** A plain text file of the same recording did as well as OWG. What OWG adds is making that recording on your computer, letting you choose what is kept, and giving it to your AI apps.
- **In one invented workplace**, Claude planned 10 of 10 jobs fully right with OWG. Without it, with only the task and the shared files, it planned none.

These tests are small, and we ran them ourselves. The recordings were made by another program and loaded into OWG. They test knowing the work, not doing it, and a small local model failed even with OWG. See the method, every number and what did not work: [real recordings](evals/real_recordings/README.md) and [invented workplaces](evals/job_handover/README.md).

## From recorded work to an AI skill

The briefing is the quick way. This is the careful way, for one workflow you want to turn into a skill. OWG supplies the evidence; the AI you already use does the interpreting; you decide.

1. **Record** normal work, then open the dashboard, switch to **Advanced** and choose **Turn recorded work into an AI skill**.
2. **Pick a few real examples** and let OWG prepare them. It shows coverage gaps instead of filling them in.
3. **Ask your own AI** (Claude, ChatGPT or another) to propose a workflow, using the one file OWG prepares.
4. **Review the proposal** against the original evidence, then keep it as an idea or prepare a skill to try in shadow mode.

Nothing is uploaded, approved or run for you. Details: **[First workflow](docs/AI_IMPLEMENTATION_FIRST_WORKFLOW.md)** and **[tracking it to an outcome](docs/PIPELINE_JOURNEY_GUIDE.md)**.

## Install

### macOS and Windows

- **[Download for Mac (.dmg)](https://github.com/KAVentures/openworkgraph/releases/latest/download/OpenWorkGraph-macOS.dmg)**: open it, drag **OpenWorkGraph** to Applications, then start it from there. Approve Accessibility and Input Monitoring when macOS asks.
- **[Mac installer for companies (.pkg)](https://github.com/KAVentures/openworkgraph/releases/latest/download/OpenWorkGraph-macOS.pkg)**: the same app, for installing on many Macs with Jamf or a similar tool. See [organization deployment](platform/enterprise/README.md).
- **[Windows installer (.exe)](https://github.com/KAVentures/openworkgraph/releases/latest/download/OpenWorkGraph-Windows-Setup.exe)**: run it, then start **OpenWorkGraph** from the Start menu.

Both Mac downloads need Apple silicon (M1 or newer) and macOS 13 or newer.

The downloads are not code-signed yet, so Windows may warn about an unknown publisher. A Mac blocks OpenWorkGraph the first time: open **System Settings → Privacy & Security** and choose **Open Anyway**. They include their own Python. OWG can start when you sign in, which you can turn off. To upgrade, quit OpenWorkGraph and install the newer download the same way; your data and settings are kept.

The dashboard opens in your browser. If you close it, open it again from OpenWorkGraph rather than from a bookmark: the address alone (`http://127.0.0.1:8787`) is not signed in. To tell web apps apart (Gmail from Google Sheets, for example), also add the optional [browser sensor](docs/testing/nontechnical.md#2-add-or-update-the-browser-sensor-recommended). It is not in the browser stores yet, so you load it by hand.

### Linux

Install from a checkout:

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

The first time you open the dashboard, it lists the AI apps it found on your computer and asks one question. Say yes, and OWG connects the ones you ticked and lets them read your work. AI access is off until then.

- **It finds:** Claude Code, Claude Desktop, Codex, Cursor, VS Code with GitHub Copilot, Windsurf, Gemini CLI, GitHub Copilot CLI, Kiro and Amazon Q Developer.
- **Said no?** Click **Turn on AI** at the top of the dashboard, or ask your AI to turn it on.
- **Nothing goes through our cloud.** OWG and the app talk on your own computer. What an online AI reads does go to the company that runs it, so use a local model if nothing may leave your computer.

Then restart the app and tell it: *"Learn how I work."* A job shows up once OWG has seen it at least three times on two different days. Until then, try *"What have I been working on today?"*

Other apps that support MCP can connect too. See [Connecting AI apps](docs/CONNECTIONS.md) and the [AI guide](docs/ai/guide.md).

**ChatGPT and Claude on the web** can't reach your computer. They use an optional hosted service that needs an account, and see only new activity you choose to sync. See [Connect Claude](docs/CLAUDE_REMOTE_CONNECTOR.md) and [Conversational clients](docs/CONVERSATIONAL_CLIENTS.md).

**New to it?** A short introduction starts the first time, and **Help** at the top of every page answers common questions. You can also ask your connected AI how OWG works.

## What it records is your choice

| | What is recorded |
| --- | --- |
| **From the start** | Apps, window and page titles, time spent, clicks and other actions, how many keys were pressed, and that something was copied or pasted |
| **If you turn it on** | Every connected screen at full resolution, with text recognition on your computer |
| **If you turn it on** (experimental) | Visible text of web pages and some drafts |
| **If you turn it on** | Visible messages in your AI agent sessions |
| **If you turn it on** (experimental) | [Text you copy](docs/CAPTURED_CONTENT.md), encrypted on your computer |
| **If you turn it on, and only in desktop apps you tick** (experimental, Mac and Windows) | [Text shown in their windows](docs/CAPTURED_CONTENT.md#how-desktop-apps-are-read), including what is typed in fields, encrypted on your computer |
| **If you turn it on, and only for calls and meetings you say yes to, each time** (experimental) | [Written transcripts of meetings](docs/MEETING_TRANSCRIPTION.md), never the sound, encrypted on your computer |
| **Never** | Individual keystrokes and password fields. Full screen capture still saves whatever is visible, and saving copied text can include a password that is not marked or recognized as one |

You can also ask your AI app to pause recording or change these settings. Turning something off happens at once, except where that deletes saved text. Turning something on opens a yes/no page that only you answer.

In the **Privacy** tab you can also pause recording, list apps and sites that are never recorded, set how long history is kept (7 days until you choose, or 90 if you let your AI learn how you work) and delete past activity.

Recording something does not share it. AI access, cloud sync and sharing with an organization are separate choices. Names, contact details and secrets that OWG detects are replaced with tokens before anything is stored, but detection can miss some. That does not apply to screenshots, which show everything except windows on your never-record list that OWG can locate.

See [Privacy and data handling](docs/PRIVACY_AND_DATA.md), [Copied text, meeting transcripts and desktop app text](docs/CAPTURED_CONTENT.md) and [Interaction detail](docs/CAPTURE_DEPTH.md).

## For organizations

An organization can run its own OWG Gateway and PostgreSQL database. Employees' computers record locally first, and send only what the sharing policy allows.

```text
employee's OWG -> sharing policy -> your own Gateway and PostgreSQL -> REST and MCP
```

See [Self-hosting](docs/SELF_HOSTING.md), the [Enterprise Deployment Kit](platform/enterprise/README.md) and [Organization rollout](docs/ORGANIZATION_ROLLOUT.md).

## Status and limits

- **Its benefit is shown only in small tests.** See [Does it help?](#does-it-help). No study with people using OWG at work has been done yet.
- **OWG records what happened, not why.** Your explanations still matter. Two things done close together may be unrelated, and workflows it finds are suggestions to review. A past action is never permission to repeat it.
- **Earned freedom is an agreement, not a lock.** The AI is told to follow it, but OWG does not block what an AI app does. Keep that app's own permission prompts on.
- **The briefing, saved rules and earned freedom are personal.** They work on one person's computer. They are not shared through an organization's Gateway or available in the hosted ChatGPT and Claude connections.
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
