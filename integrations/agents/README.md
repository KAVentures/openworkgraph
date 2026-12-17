# Agent connection helpers

These checkout-side helpers install/start OpenWorkGraph when appropriate and connect local or remote AI clients according to `AGENTS.md`.

Release packages retain compatibility copies of these helpers at the installed payload root so existing runtime delegation paths remain valid.

## Local-model client preflight

After installing the normal OWG Python runtime from the checkout, run:

    python -m mcp_server.readiness

This exercises the actual bundled MCP launcher using the installed MCP SDK.
It starts an isolated temporary process, checks the default tool inventory,
and reads only the static `openworkgraph://index` resource. No tools are
called, no live API is required, and no existing capture or AI access setting
is changed. The temporary process does not use real evidence or credentials.

For Ollama or llama.cpp with an already configured OpenAI-compatible IPv4
loopback endpoint, list model IDs from the local server. Choose the command
for your runtime. Defaults are port 11434 for Ollama and 8080 for llama.cpp.

    python integrations/agents/owg_connect.py local-model --runtime ollama
    python integrations/agents/owg_connect.py local-model --runtime llama.cpp

Use an exact returned ID to run a fixed synthetic completion. Add `--port`
to both commands if needed. Installed payloads can use the root copy of
`owg_connect.py`.

    python integrations/agents/owg_connect.py local-model --runtime ollama --model YOUR_LOCAL_MODEL_ID --confirm-synthetic-probe

Discovery reads only `/v1/models` on 127.0.0.1. A successful listing does
not verify inference. For `catalog_unreachable`, check the local server
and port. For `no_models` or `model_unavailable`, check installed models
and aliases. For `probe_incompatible`, check the completion format, model
identity and reasoning settings. The command never downloads models, saves
a selection, sends captured work, grants AI access or changes observation.
Loopback does not guarantee that the server itself operates offline.

For endpoints without a model catalog, independently check synthetic
completion compatibility:

    python -m shared.local_model_readiness --model YOUR_LOCAL_MODEL_ID --port YOUR_LOCAL_PORT --confirm-synthetic-probe

See [local model proposal adapter](../../docs/AI_IMPLEMENTATION_LOCAL_MODEL.md)
for the separately confirmed evidence-linked proposal flow. These two
preflights do not establish that the model can dispatch MCP tools, that a
particular third-party host is compatible, or that inference is offline.
Use the existing explicit client connection mechanism for actual evidence
access. Neither check installs or downloads a model.
